"""
Service: Telemetry Service (Principle VIII, IX, X, XI Compliance)
Chịu trách nhiệm thuần túy về quan sát mạng thời gian thực:
- Vòng lặp PULL tuần tự nhịp TELEMETRY_POLL_INTERVAL_SEC (0.5s) với cơ chế Strict Sequential Execution.
- Chống chồng lấn chu kỳ (Overlapping Polling Protection) qua cờ _is_polling.
- Quản lý mảng lịch sử bằng collections.deque(maxlen=20) an toàn luồng tự nhiên.
- Nhận diện mạng rảnh rỗi (IDLE khi current_bandwidth == 0.0).
- Triệt tiêu dữ liệu đọng (Zero Stale Data) khi Controller ngắt kết nối.
- Tự động kích hoạt Clean State Recovery khi Controller kết nối lại.
- Cấp phát Clean Atomic Telemetry Snapshot cho các Consumer (WebSocket, REST Router).
- Phân định ranh giới rõ ràng: Tách biệt hoàn toàn Quan sát thực tế với Dự báo AI và Điều phối chính sách.
"""

from collections import deque
import asyncio
import logging
import os
import threading
from typing import Dict, Any, List, Optional, Callable, Awaitable, Union

from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor
from backend_ai.adapters.sdn.flow_manager import FlowManager
from backend_ai.services.topology_service import topology_service
from network.config import TELEMETRY_POLL_INTERVAL_SEC

logger = logging.getLogger("backend_ai.services.telemetry")


class TelemetryService:
    """Service quan sát mạng thời gian thực tập trung, triệt tiêu Data Race và đảm bảo tuần tự nghiêm ngặt."""

    def __init__(
        self,
        monitor: Optional[ControllerMonitor] = None,
        flow_manager: Optional[FlowManager] = None
    ):
        self.monitor = monitor or ControllerMonitor()
        self.flow_manager = flow_manager or FlowManager()

        # Bảo vệ tuần tự nghiêm ngặt chống chồng lấn chu kỳ PULL (Overlapping Polling Protection)
        self._is_polling = False
        self._poll_lock = asyncio.Lock()

        # Quản lý lịch sử băng thông bằng deque giới hạn 20 phần tử, an toàn luồng
        self._history: deque = deque(maxlen=20)

        # Khóa an toàn luồng cho trạng thái in-memory và Atomic Snapshot
        self._state_lock = threading.Lock()

        policy_cfg = (getattr(topology_service, "metadata", None) or {}).get("policy_thresholds", {})
        default_ratio = float(policy_cfg.get("congestion_ratio", 0.8))

        raw_mode = os.getenv("BACKEND_MODE", "AUTO_AI").strip().upper() or "AUTO_AI"
        valid_modes = ("AUTO_AI", "MANUAL", "BASELINE_0", "BASELINE_1")
        if raw_mode not in valid_modes:
            raise ValueError(
                f"[TelemetryService ERROR] BACKEND_MODE='{raw_mode}' không hợp lệ! "
                f"Giá trị cho phép: {valid_modes}."
            )

        # Trạng thái ban đầu chuẩn tắc (Baseline Clean State)
        self._state: Dict[str, Any] = {
            "status": "waiting_controller",
            "is_controller_connected": False,
            "active_switches": 0,
            "current_bandwidth": 0.0,
            "predicted_bandwidth": 0.0,
            "latency_ms": None,
            "packet_loss": None,
            "active_path_id": None,          # Dynamic path ID (e.g. '16', '17', 'IDLE')
            "routing_state": "DEFAULT",      # 'DEFAULT' | 'STEERED' | 'IDLE'
            "available_paths": [],           # List[Dict]
            "steered_match": None,
            "bottleneck_dpid": None,         # Scoped Bottleneck Switch DPID (e.g. '12')
            "mode": raw_mode,
            "surge_active": False,
            "surge_threshold_ratio": default_ratio,
            "top_flows": [],
            "active_flows": [],
            "down_links": [],
            "port_events": [],
            "active_probe_links": {},
            "history": []
        }

        # Bản chụp nguyên tử (Clean Atomic Snapshot) phục vụ các consumer đọc an toàn
        self._latest_snapshot: Optional[Dict[str, Any]] = None

        # Hook xử lý ngoại vi (ví dụ: kích hoạt AI Predictor & Policy Engine) sau mỗi chu kỳ đo đạc
        self._on_update_hook: Optional[Callable[[Dict[str, Any]], Any]] = None

        # Khởi tạo bản chụp đầu tiên
        with self._state_lock:
            self._build_atomic_snapshot_locked()

    def set_update_hook(self, hook: Callable[[Dict[str, Any]], Any]) -> None:
        """Đăng ký hook xử lý sau khi hoàn thành chu kỳ nạp số đo mới (Decoupling Observer - Decision)."""
        self._on_update_hook = hook

    def get_state(self) -> Dict[str, Any]:
        """Truy xuất tham chiếu trạng thái in-memory (Dùng tương thích ngược với routes.py)."""
        return self._state

    def get_history(self) -> List[float]:
        """Lấy bản sao chuỗi lịch sử băng thông thực tế (Thread-Safe)."""
        with self._state_lock:
            return list(self._history)

    def set_predicted_bandwidth(self, predicted: float) -> None:
        """Cập nhật giá trị băng thông AI dự báo từ tầng Prediction độc lập."""
        with self._state_lock:
            self._state["predicted_bandwidth"] = float(predicted)
            if self._latest_snapshot is not None:
                self._latest_snapshot["predicted_bandwidth"] = float(predicted)

    def update_routing_state(
        self,
        active_path_id: Optional[str],
        routing_state: str,
        steered_match: Optional[Dict[str, Any]] = None
    ) -> None:
        """Cập nhật trạng thái điều phối tuyến an toàn luồng."""
        with self._state_lock:
            self._state["active_path_id"] = active_path_id
            self._state["routing_state"] = routing_state
            self._state["steered_match"] = steered_match
            self._build_atomic_snapshot_locked()

    def _build_atomic_snapshot_locked(self) -> None:
        """Xây dựng bản chụp nguyên tử (Atomic Snapshot) từ dữ liệu _state hiện tại (đã khóa _state_lock)."""
        try:
            transit_disc = topology_service.discover_transit_paths()
            available_paths = transit_disc.get("sorted_paths", [])
            default_path_id = str(transit_disc.get("default_path_id", ""))
        except Exception as e:
            logger.warning(f"[TelemetryService] Lỗi khi khám phá transit paths: {e}")
            available_paths = []
            default_path_id = ""

        active_id = self._state.get("active_path_id") or default_path_id
        routing_st = self._state.get("routing_state", "DEFAULT")

        active_obj = next((p for p in available_paths if str(p.get("path_id")) == str(active_id)), None)
        if active_obj and "capacity_mbps" in active_obj:
            active_cap = float(active_obj["capacity_mbps"])
        elif str(active_id) == default_path_id:
            try:
                from backend_ai.decision.policy import policy_engine
                active_cap = float(policy_engine.capacity_mbps)
            except Exception:
                active_cap = 0.0
        elif str(active_id) == "IDLE":
            active_cap = 0.0
        else:
            active_cap = 0.0

        paths_info = []
        for p in available_paths:
            try:
                sc_cost, sc_tiers = topology_service.get_path_scaling_summary(p)
            except (AttributeError, KeyError, ValueError, TypeError) as sc_err:
                logger.warning(f"[TelemetryService] Không thể đọc thông tin scaling của tuyến '{p.get('path_id')}': {sc_err}")
                sc_cost, sc_tiers = None, []
            paths_info.append(
                {
                    "path_id": str(p.get("path_id")),
                    "label": str(p.get("label", f"Tuyến {p.get('path_id')}")),
                    "sublabel": str(p.get("sublabel", "")),
                    "capacity_mbps": float(p.get("capacity_mbps", 0.0)),
                    "base_delay_ms": float(p.get("base_delay_ms", 0.0)),
                    "ospf_cost": float(p.get("ospf_cost", 0.0)),
                    "scaling_cost_per_mbps": sc_cost,
                    "scaling_tiers_mbps": sc_tiers,
                }
            )

        try:
            from backend_ai.decision.policy import policy_engine
            surge_ratio = float(policy_engine.surge_threshold_ratio)
            scaling_state_snap = policy_engine.get_scaling_state_snapshot()
        except Exception:
            surge_ratio = float(self._state.get("surge_threshold_ratio", 0.8))
            scaling_state_snap = {
                "is_scaled": False,
                "scaled_path_id": None,
                "baseline_capacity_mbps": None,
                "effective_capacity_mbps": None,
                "scale_down_hold_sec": 0.0,
                "scale_down_elapsed_sec": 0.0,
                "last_scaling_action": "NONE",
                "last_scaling_reason": "",
                "last_scaling_error": None,
            }

        if (
            scaling_state_snap.get("is_scaled")
            and scaling_state_snap.get("scaled_path_id") == str(active_id)
            and scaling_state_snap.get("effective_capacity_mbps") is not None
        ):
            active_cap = max(active_cap, float(scaling_state_snap["effective_capacity_mbps"]))

        surge_thresh_mbps = round(active_cap * surge_ratio, 2)

        # Cập nhật danh sách history trong state để người đọc trực tiếp thấy đồng bộ
        self._state["history"] = list(self._history)
        self._state["available_paths"] = available_paths

        self._latest_snapshot = {
            "status": self._state["status"],
            "is_controller_connected": self._state["is_controller_connected"],
            "active_switches": self._state["active_switches"],
            "has_ai_checkpoint": False,
            "current_bandwidth": self._state["current_bandwidth"],
            "predicted_bandwidth": self._state["predicted_bandwidth"],
            "latency_ms": self._state["latency_ms"],
            "packet_loss": self._state["packet_loss"],
            "active_path_id": active_id,
            "routing_state": routing_st,
            "available_paths": paths_info,
            "active_path_capacity_mbps": active_cap,
            "mode": self._state["mode"],
            "surge_active": self._state["surge_active"],
            "surge_threshold_ratio": surge_ratio,
            "surge_threshold_mbps": surge_thresh_mbps,
            "top_flows": list(self._state.get("top_flows", [])),
            "port_events": list(self._state.get("port_events", [])),
            "active_probe_links": dict(self._state.get("active_probe_links", {})),
            "scaling_state": scaling_state_snap,
        }

    def refresh_snapshot(self) -> Dict[str, Any]:
        """Dựng lại bản chụp nguyên tử ngay lập tức sau khi cập nhật cấu hình nóng."""
        with self._state_lock:
            self._build_atomic_snapshot_locked()
            return dict(self._latest_snapshot)

    def get_latest_snapshot(self, force_refresh: bool = False) -> Dict[str, Any]:
        """
        Lấy bản chụp trạng thái mạng nguyên tử (Atomic Snapshot) phục vụ WebSocket và REST API.
        Triệt tiêu Data Race và tránh tính lặp đồ thị Dijkstra cho từng client.
        """
        with self._state_lock:
            if self._latest_snapshot is not None and not force_refresh:
                try:
                    from backend_ai.decision.policy import policy_engine
                    curr_scaling_snap = policy_engine.get_scaling_state_snapshot()
                except Exception:
                    curr_scaling_snap = self._latest_snapshot.get("scaling_state")

                if (
                    self._latest_snapshot.get("is_controller_connected") == self._state.get("is_controller_connected")
                    and self._latest_snapshot.get("status") == self._state.get("status")
                    and self._latest_snapshot.get("current_bandwidth") == self._state.get("current_bandwidth")
                    and self._latest_snapshot.get("predicted_bandwidth") == self._state.get("predicted_bandwidth")
                    and self._latest_snapshot.get("active_path_id") == self._state.get("active_path_id")
                    and self._latest_snapshot.get("routing_state") == self._state.get("routing_state")
                    and self._latest_snapshot.get("latency_ms") == self._state.get("latency_ms")
                    and self._latest_snapshot.get("packet_loss") == self._state.get("packet_loss")
                    and self._latest_snapshot.get("mode") == self._state.get("mode")
                    and self._latest_snapshot.get("surge_active") == self._state.get("surge_active")
                    and self._latest_snapshot.get("surge_threshold_ratio") == self._state.get("surge_threshold_ratio")
                    and self._latest_snapshot.get("scaling_state") == curr_scaling_snap
                ):
                    return dict(self._latest_snapshot)

            self._build_atomic_snapshot_locked()
            return dict(self._latest_snapshot)

    async def poll_once(self) -> Dict[str, Any]:
        """
        Thực hiện một chu kỳ quan sát đo đạc mạng duy nhất từ Ryu Controller.
        Đảm bảo Strict Sequential Execution: Nếu chu kỳ trước chưa xong, bỏ qua chu kỳ này (skip tick).
        """
        if self._is_polling:
            logger.debug("[TelemetryService] Bỏ qua chu kỳ PULL mới vì chu kỳ trước chưa hoàn tất (Sequential Protection).")
            return self.get_latest_snapshot()

        self._is_polling = True
        try:
            telemetry = await asyncio.to_thread(self.monitor.get_network_telemetry)
            if telemetry.get("is_connected"):
                # Clean State Recovery (Principle IX - Zombie State Cleanup & Crash Recovery):
                # Nếu trước đó chưa kết nối hoặc vừa reconnect lại sau sự cố, dọn sạch flow reroute cũ
                if not self._state.get("is_controller_connected"):
                    logger.info("[TelemetryService Fail-Safe] Ryu Controller vừa kết nối/reconnect. Thực hiện dọn dẹp flow reroute cũ (Clean State)...")
                    await asyncio.to_thread(self.flow_manager.clear_all_reroute_flows)
                    with self._state_lock:
                        self._state["active_path_id"] = None
                        self._state["routing_state"] = "DEFAULT"
                        self._state["steered_match"] = None
                        self._history.clear()
                        self._state["history"] = []

                # Truy xuất động độ trễ danh định và liên kết thuộc tuyến hoạt động
                # Lưu ý: "IDLE" là trạng thái rảnh rỗi của hệ thống, không phải path_id vật lý
                curr_active_id = self._state.get("active_path_id")
                query_path_id = None if curr_active_id in (None, "IDLE", "DEFAULT") else curr_active_id
                base_latency, _ = topology_service.get_active_path_metrics(
                    active_path_id=query_path_id
                )
                path_link_keys = topology_service.get_active_path_link_keys(
                    active_path_id=query_path_id
                )

                # Principle VI: Scoped Bottleneck Measurement
                bw = self.monitor.calculate_path_bandwidth(path_links=path_link_keys)
                bottleneck_dpid = self.monitor.get_bottleneck_switch(path_links=path_link_keys)

                # Cập nhật lịch sử quan sát bằng deque an toàn luồng
                self._history.append(bw)

                # Độ trễ và mất gói thực tế theo tuyến
                latency_ms = self.monitor.calculate_latency_ms(
                    base_latency_ms=base_latency,
                    path_links=path_link_keys
                )

                probe_data = await asyncio.to_thread(self.monitor.get_active_probe_metrics)
                probe_links = probe_data.get("links", {})
                port_events = await asyncio.to_thread(self.monitor.get_port_events)

                if path_link_keys:
                    path_probe_losses = [
                        probe_links[k]["loss_pct"]
                        for k in path_link_keys
                        if k in probe_links and probe_links[k].get("loss_pct", 0.0) >= 0.0
                    ]
                else:
                    path_probe_losses = []

                active_path_loss = max(path_probe_losses) if path_probe_losses else 0.0
                of_loss = telemetry.get("packet_loss", 0.0)
                packet_loss = max(active_path_loss, of_loss)

                top_flows = telemetry.get("top_heavy_flows", [])

                transit_disc = await asyncio.to_thread(topology_service.discover_transit_paths)
                available_paths = transit_disc.get("sorted_paths", [])
                default_path_id = str(transit_disc.get("default_path_id", ""))

                with self._state_lock:
                    self._state["status"] = "online"
                    self._state["is_controller_connected"] = True
                    self._state["active_switches"] = telemetry.get("active_switches", 0)
                    self._state["current_bandwidth"] = bw
                    self._state["bottleneck_dpid"] = bottleneck_dpid
                    self._state["latency_ms"] = latency_ms
                    self._state["packet_loss"] = packet_loss
                    self._state["active_probe_links"] = probe_links
                    self._state["port_events"] = port_events
                    self._state["top_flows"] = top_flows
                    self._state["available_paths"] = available_paths

                    # Nhận diện mạng rảnh rỗi (IDLE) theo Principle II & VIII
                    if bw == 0.0:
                        if self._state.get("routing_state") != "STEERED":
                            self._state["active_path_id"] = "IDLE"
                            self._state["routing_state"] = "IDLE"
                            self._state["bottleneck_dpid"] = None
                            self._state["latency_ms"] = None
                            self._state["packet_loss"] = None
                    else:
                        if self._state.get("active_path_id") in (None, "IDLE"):
                            self._state["active_path_id"] = default_path_id
                            self._state["routing_state"] = "DEFAULT"

                    self._build_atomic_snapshot_locked()

                snapshot = self.get_latest_snapshot()

                # Gọi hook nếu đã đăng ký (AI Predictor & Autonomous Policy Engine)
                if self._on_update_hook:
                    try:
                        res = self._on_update_hook(snapshot)
                        if asyncio.iscoroutine(res):
                            await res
                    except Exception as hook_err:
                        logger.error(f"[TelemetryService Hook Error] {hook_err}", exc_info=hook_err)

                return snapshot
            else:
                # Ryu mất kết nối: Triệt tiêu hoàn toàn Stale Data (Zero Stale Data)
                with self._state_lock:
                    self._state["status"] = "controller_disconnected"
                    self._state["is_controller_connected"] = False
                    self._state["active_switches"] = 0
                    self._state["current_bandwidth"] = 0.0
                    self._state["predicted_bandwidth"] = 0.0
                    self._state["latency_ms"] = None
                    self._state["packet_loss"] = None
                    self._state["bottleneck_dpid"] = None
                    self._state["active_flows"] = []
                    self._state["down_links"] = []
                    self._history.clear()
                    self._state["history"] = []
                    self._state["top_flows"] = []
                    self._state["steered_match"] = None
                    self._build_atomic_snapshot_locked()

                return self.get_latest_snapshot()
        except Exception as e:
            logger.error(f"[TelemetryService Error] Lỗi trong chu kỳ polling: {e}", exc_info=e)
            return self.get_latest_snapshot()
        finally:
            self._is_polling = False

    def ingest_external_telemetry(self, telemetry: Any) -> Dict[str, Any]:
        """
        Tiếp nhận dữ liệu đo đạc telemetry từ probe bên ngoài (POST /telemetry).
        Cập nhật sạch sẽ vào hệ thống và kích hoạt snapshot mới.
        """
        bw = float(getattr(telemetry, "bandwidth_mbps", 0.0))
        dpid = getattr(telemetry, "dpid", None)
        latency_ms = getattr(telemetry, "latency_ms", None)
        packet_loss = getattr(telemetry, "packet_loss", None)
        active_path_id = getattr(telemetry, "active_path_id", None)
        routing_state = getattr(telemetry, "routing_state", None)
        active_flows = getattr(telemetry, "active_flows", None)
        down_links = getattr(telemetry, "down_links", None)

        transit_disc = topology_service.discover_transit_paths()
        available_paths = transit_disc.get("sorted_paths", [])
        default_path_id = str(transit_disc.get("default_path_id", ""))

        with self._state_lock:
            self._state["status"] = "online"
            self._state["is_controller_connected"] = True
            self._state["current_bandwidth"] = bw
            if dpid:
                self._state["bottleneck_dpid"] = dpid
            if latency_ms is not None:
                self._state["latency_ms"] = latency_ms
            if packet_loss is not None:
                self._state["packet_loss"] = packet_loss

            if active_path_id:
                self._state["active_path_id"] = active_path_id
                if routing_state:
                    self._state["routing_state"] = routing_state
                else:
                    self._state["routing_state"] = (
                        "IDLE" if active_path_id == "IDLE"
                        else ("DEFAULT" if active_path_id == default_path_id else "STEERED")
                    )
            else:
                self._state["active_path_id"] = default_path_id
                self._state["routing_state"] = "DEFAULT"

            if active_flows is not None:
                self._state["active_flows"] = active_flows
            if down_links is not None:
                self._state["down_links"] = down_links

            self._state["available_paths"] = available_paths

            # Đẩy vào deque lịch sử
            self._history.append(bw)
            self._build_atomic_snapshot_locked()

        return self.get_latest_snapshot()

    async def start(self, shutdown_event: Optional[asyncio.Event] = None) -> None:
        """Alias cho start_polling phục vụ điều khiển lifespan chuẩn mực (Bước 6)."""
        await self.start_polling(shutdown_event=shutdown_event)

    async def stop(self) -> None:
        """Dọn dẹp tài nguyên TelemetryService khi ứng dụng dừng (Clean Lifecycle)."""
        logger.info("[TelemetryService] Đã nhận tín hiệu dừng TelemetryService.")

    async def start_polling(self, shutdown_event: Optional[asyncio.Event] = None) -> None:
        """Khởi chạy vòng lặp polling tuần tự có giám sát."""
        logger.info("[TelemetryService] Bắt đầu vòng lặp PULL tuần tự nhịp 0.5s...")
        while shutdown_event is None or not shutdown_event.is_set():
            await self.poll_once()
            await asyncio.sleep(TELEMETRY_POLL_INTERVAL_SEC)


# Singleton TelemetryService Instance
telemetry_service = TelemetryService()
