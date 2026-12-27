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
import time
from typing import Dict, Any, List, Optional, Callable, Awaitable, Set, Tuple, Union

from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor
from backend_ai.adapters.sdn.flow_manager import FlowManager
from backend_ai.services.experiment_recorder import experiment_recorder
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
        if "congestion_ratio" not in policy_cfg:
            raise KeyError(
                "[TelemetryService ERROR] Thiếu 'congestion_ratio' trong 'policy_thresholds' của metadata! (Principle VIII & X)"
            )
        default_ratio = float(policy_cfg["congestion_ratio"])

        raw_mode = os.getenv("BACKEND_MODE", "AUTO_AI").strip().upper() or "AUTO_AI"
        valid_modes = (
            "AUTO_AI",
            "AUTO_AI_SCALE",
            "AUTO_AI_STEER",
            "MANUAL",
            "BASELINE_0",
            "BASELINE_LEAST_LOADED",
            "BASELINE_1",
        )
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
            "is_ai_warmup": False,
            "ai_history_len": 0,
            "ai_lookback": None,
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
        self._telemetry_seq: int = 0
        self._snapshot_version: int = 0
        self._measured_at: Optional[float] = None
        self._in_poll_commit_pending: bool = False
        self._waiters: Set[Tuple[asyncio.AbstractEventLoop, asyncio.Event]] = set()

        # Hook xử lý ngoại vi (ví dụ: kích hoạt AI Predictor & Policy Engine) sau mỗi chu kỳ đo đạc
        self._on_update_hook: Optional[Callable[[Dict[str, Any]], Any]] = None
        # Không dựng snapshot ngay trong __init__ để tránh circular import với policy_engine khi nạp module;
        # bản chụp đầu tiên sẽ được khởi tạo lười trong get_latest_snapshot() / poll_once().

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

    def _notify_waiters_locked(self) -> None:
        """Đánh thức các WebSocket consumer đang chờ snapshot mới (đã giữ _state_lock)."""
        for loop, ev in list(self._waiters):
            if loop.is_closed():
                self._waiters.discard((loop, ev))
                continue
            try:
                loop.call_soon_threadsafe(ev.set)
            except RuntimeError as e:
                logger.debug(f"[TelemetryService] Bỏ qua waiter trên event loop đã đóng: {e}")
                self._waiters.discard((loop, ev))

    def get_snapshot_version(self) -> int:
        """Lấy phiên bản snapshot nguyên tử hiện tại (Thread-Safe)."""
        with self._state_lock:
            return self._snapshot_version

    async def wait_for_snapshot_update(self, last_version: int, timeout: float = 0.5) -> int:
        """Chờ tối đa `timeout` giây cho tới khi snapshot_version thay đổi so với `last_version`."""
        loop = asyncio.get_running_loop()
        ev = asyncio.Event()
        entry = (loop, ev)
        with self._state_lock:
            if self._snapshot_version != last_version:
                return self._snapshot_version
            self._waiters.add(entry)
        try:
            await asyncio.wait_for(ev.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            pass
        finally:
            with self._state_lock:
                self._waiters.discard(entry)
        with self._state_lock:
            return self._snapshot_version

    def set_predicted_bandwidth(
        self,
        predicted: float,
        history_len: Optional[int] = None,
        lookback: Optional[int] = None,
    ) -> None:
        """Cập nhật giá trị băng thông AI dự báo từ tầng Prediction độc lập."""
        with self._state_lock:
            self._state["predicted_bandwidth"] = float(predicted)
            self._state["is_ai_warmup"] = False
            if history_len is not None:
                self._state["ai_history_len"] = int(history_len)
            if lookback is not None:
                self._state["ai_lookback"] = int(lookback)
            if not self._in_poll_commit_pending and self._latest_snapshot is not None:
                self._snapshot_version += 1
                self._latest_snapshot["predicted_bandwidth"] = float(predicted)
                self._latest_snapshot["is_ai_warmup"] = False
                if history_len is not None:
                    self._latest_snapshot["ai_history_len"] = int(history_len)
                if lookback is not None:
                    self._latest_snapshot["ai_lookback"] = int(lookback)
                self._latest_snapshot["snapshot_version"] = self._snapshot_version
                self._notify_waiters_locked()

    def set_ai_warmup(self, history_len: int, lookback: int) -> None:
        """Đánh dấu trạng thái AI warm-up (chưa đủ lookback), không gán giả số dự báo (Way B)."""
        with self._state_lock:
            self._state["predicted_bandwidth"] = None
            self._state["is_ai_warmup"] = True
            self._state["ai_history_len"] = int(history_len)
            self._state["ai_lookback"] = int(lookback)
            if not self._in_poll_commit_pending and self._latest_snapshot is not None:
                self._snapshot_version += 1
                self._latest_snapshot["predicted_bandwidth"] = None
                self._latest_snapshot["is_ai_warmup"] = True
                self._latest_snapshot["ai_history_len"] = int(history_len)
                self._latest_snapshot["ai_lookback"] = int(lookback)
                self._latest_snapshot["snapshot_version"] = self._snapshot_version
                self._notify_waiters_locked()

    def set_ai_prediction_unavailable(self) -> None:
        """Xóa giá trị dự báo khi suy luận AI gặp lỗi thật, không phát tán số cũ (Principle VIII)."""
        with self._state_lock:
            self._state["predicted_bandwidth"] = None
            self._state["is_ai_warmup"] = False
            if not self._in_poll_commit_pending and self._latest_snapshot is not None:
                self._snapshot_version += 1
                self._latest_snapshot["predicted_bandwidth"] = None
                self._latest_snapshot["is_ai_warmup"] = False
                self._latest_snapshot["snapshot_version"] = self._snapshot_version
                self._notify_waiters_locked()

    def update_routing_state(
        self,
        active_path_id: Optional[str],
        routing_state: str,
        steered_match: Optional[Dict[str, Any]] = None
    ) -> None:
        """Cập nhật trạng thái điều phối tuyến an toàn luồng và tách sạch chuỗi lịch sử khi đổi tuyến."""
        with self._state_lock:
            prev_path = self._state.get("active_path_id")
            if (
                prev_path not in (None, "IDLE")
                and active_path_id not in (None, "IDLE")
                and str(prev_path) != str(active_path_id)
            ):
                # Xóa chuỗi lịch sử của tuyến cũ để tránh GRU dự báo sai trên dữ liệu trộn lẫn 2 tuyến
                self._history.clear()
                self._state["history"] = []
                self._state["predicted_bandwidth"] = None
                self._state["is_ai_warmup"] = True
                self._state["ai_history_len"] = 0
            self._state["active_path_id"] = active_path_id
            self._state["routing_state"] = routing_state
            self._state["steered_match"] = steered_match
            if not self._in_poll_commit_pending:
                self._build_atomic_snapshot_locked()

    def reset_session_state(self) -> None:
        """Reset trạng thái phiên điều phối/lịch sử khi chuyển hoặc dừng kịch bản (Clean State)."""
        try:
            transit_disc = topology_service.discover_transit_paths()
            default_path_id: Optional[str] = str(transit_disc.get("default_path_id", "")) or None
        except Exception as e:
            logger.warning(f"[TelemetryService Warning] Không thể đọc default_path_id khi reset phiên: {e}")
            default_path_id = None

        with self._state_lock:
            self._history.clear()
            self._state["history"] = []
            self._state["predicted_bandwidth"] = 0.0
            self._state["is_ai_warmup"] = False
            self._state["ai_history_len"] = 0
            self._state["active_path_id"] = default_path_id
            self._state["routing_state"] = "DEFAULT"
            self._state["steered_match"] = None
            self._state["surge_active"] = False
            self._state["down_links"] = []
            if not self._in_poll_commit_pending:
                self._build_atomic_snapshot_locked()

    def _derive_down_links(
        self,
        port_events: List[Dict[str, Any]],
        probe_links: Dict[str, Any],
    ) -> List[List[str]]:
        """Suy diễn danh sách liên kết inter-switch đang DOWN từ port_events mới nhất và probe_links."""
        latest_port_down: Dict[Tuple[str, int], bool] = {}
        for ev in (port_events or []):
            if not isinstance(ev, dict):
                continue
            dpid_raw = ev.get("dpid")
            port_raw = ev.get("port_no")
            if dpid_raw is None or port_raw is None:
                continue
            try:
                port_no = int(port_raw)
            except (TypeError, ValueError) as e:
                logger.warning(f"[TelemetryService Warning] Bỏ qua port_no không hợp lệ trong port_events: {port_raw!r} ({e})")
                continue
            parsed_dpid = topology_service._extract_switch_dpid_num(dpid_raw)
            dpid_norm = str(parsed_dpid) if parsed_dpid is not None else str(dpid_raw).strip()
            is_down = bool(ev.get("link_down")) or str(ev.get("status", "")).upper() == "DOWN"
            latest_port_down[(dpid_norm, port_no)] = is_down

        down_ports = {k for k, is_down in latest_port_down.items() if is_down}
        down_probe_pairs = {
            str(pk)
            for pk, p_info in (probe_links or {}).items()
            if isinstance(p_info, dict)
            and (bool(p_info.get("is_down")) or str(p_info.get("status", "")).upper() == "DOWN")
        }

        if not down_ports and not down_probe_pairs:
            return []

        devices = topology_service.metadata.get("devices", {})
        raw_links = topology_service.metadata.get("links", [])
        seen_pairs: Set[str] = set()
        result: List[List[str]] = []

        for lk in raw_links:
            src_raw = str(lk.get("src", "")).strip()
            dst_raw = str(lk.get("dst", "")).strip()
            if not src_raw or not dst_raw:
                continue
            u_dev = devices.get(src_raw, {})
            v_dev = devices.get(dst_raw, {})
            if ("ip" in u_dev and "mac" in u_dev) or ("ip" in v_dev and "mac" in v_dev):
                continue

            pair_key = topology_service._canonical_pair_key(src_raw, dst_raw)
            if pair_key in seen_pairs:
                continue

            u_num = topology_service._extract_switch_dpid_num(src_raw)
            v_num = topology_service._extract_switch_dpid_num(dst_raw)
            u_norm = str(u_num) if u_num is not None else src_raw
            v_norm = str(v_num) if v_num is not None else dst_raw

            src_port = lk.get("src_port")
            dst_port = lk.get("dst_port")
            try:
                src_port_int = int(src_port) if src_port is not None else -1
                dst_port_int = int(dst_port) if dst_port is not None else -1
            except (TypeError, ValueError) as e:
                logger.warning(f"[TelemetryService Warning] Cổng không hợp lệ trên link {src_raw}-{dst_raw}: {e}")
                src_port_int, dst_port_int = -1, -1

            is_link_down = (
                pair_key in down_probe_pairs
                or (u_norm, src_port_int) in down_ports
                or (v_norm, dst_port_int) in down_ports
            )
            if is_link_down:
                seen_pairs.add(pair_key)
                result.append([src_raw, dst_raw])

        return result

    def _resolve_active_capacity_and_policy_locked(
        self,
        available_paths: List[Dict[str, Any]],
        default_path_id: str,
        active_id: str,
    ) -> Tuple[float, float, Dict[str, Any]]:
        """Tính active_cap hiệu lực (kể cả scaling override), surge_ratio và scaling_state (đã giữ _state_lock)."""
        active_obj = next((p for p in available_paths if str(p.get("path_id")) == str(active_id)), None)
        if active_obj and "capacity_mbps" in active_obj:
            active_cap = float(active_obj["capacity_mbps"])
        elif str(active_id) == default_path_id:
            try:
                from backend_ai.decision.policy import policy_engine
                active_cap = float(policy_engine.capacity_mbps)
            except Exception as e:
                logger.error(
                    f"[TelemetryService ERROR] Không thể đọc capacity_mbps từ policy_engine cho default_path '{default_path_id}': {e}",
                    exc_info=True,
                )
                raise
        elif str(active_id) == "IDLE":
            active_cap = 0.0
        else:
            active_cap = 0.0

        try:
            from backend_ai.decision.policy import policy_engine
            surge_ratio = float(policy_engine.surge_threshold_ratio)
            scaling_state_snap = policy_engine.get_scaling_state_snapshot()
        except Exception as e:
            logger.error(
                f"[TelemetryService ERROR] Không thể đọc trạng thái PolicyEngine khi dựng snapshot: {e}",
                exc_info=True,
            )
            raise

        if (
            scaling_state_snap.get("is_scaled")
            and scaling_state_snap.get("scaled_path_id") == str(active_id)
            and scaling_state_snap.get("effective_capacity_mbps") is not None
        ):
            active_cap = max(active_cap, float(scaling_state_snap["effective_capacity_mbps"]))

        return active_cap, surge_ratio, scaling_state_snap

    def _update_surge_active_locked(
        self,
        available_paths: List[Dict[str, Any]],
        default_path_id: str,
    ) -> None:
        """Đồng bộ cờ surge_active từ lưu lượng hiện tại so với ngưỡng tuyến hiệu lực (đã giữ _state_lock)."""
        curr_bw = float(self._state.get("current_bandwidth") or 0.0)
        if curr_bw <= 0.0:
            self._state["surge_active"] = False
            return
        active_id = str(self._state.get("active_path_id") or default_path_id)
        active_cap, surge_ratio, _ = self._resolve_active_capacity_and_policy_locked(
            available_paths, default_path_id, active_id
        )
        self._state["surge_active"] = bool(active_cap > 0.0 and curr_bw >= active_cap * surge_ratio)

    def _compose_snapshot_locked(self, snapshot_version: int) -> Dict[str, Any]:
        """Dựng dict snapshot từ _state hiện tại (đã giữ _state_lock, không ghi đè _latest_snapshot)."""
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

        active_cap, surge_ratio, scaling_state_snap = self._resolve_active_capacity_and_policy_locked(
            available_paths, default_path_id, str(active_id)
        )

        surge_thresh_mbps = round(active_cap * surge_ratio, 2)

        # Cập nhật danh sách history trong state để người đọc trực tiếp thấy đồng bộ
        self._state["history"] = list(self._history)
        self._state["available_paths"] = available_paths

        return {
            "status": self._state["status"],
            "is_controller_connected": self._state["is_controller_connected"],
            "active_switches": self._state["active_switches"],
            "has_ai_checkpoint": False,
            "forecast_horizon_seconds": None,
            "current_bandwidth": self._state["current_bandwidth"],
            "predicted_bandwidth": self._state["predicted_bandwidth"],
            "is_ai_warmup": bool(self._state.get("is_ai_warmup", False)),
            "ai_history_len": int(self._state.get("ai_history_len", len(self._history))),
            "ai_lookback": self._state.get("ai_lookback"),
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
            "telemetry_seq": self._telemetry_seq,
            "snapshot_version": snapshot_version,
            "measured_at": self._measured_at,
        }

    def _build_atomic_snapshot_locked(self) -> None:
        """Xây dựng và công bố bản chụp nguyên tử (Atomic Snapshot) từ _state hiện tại (đã khóa _state_lock)."""
        self._snapshot_version += 1
        self._latest_snapshot = self._compose_snapshot_locked(self._snapshot_version)
        self._notify_waiters_locked()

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
                if self._in_poll_commit_pending:
                    return dict(self._latest_snapshot)
                try:
                    from backend_ai.decision.policy import policy_engine
                    curr_scaling_snap = policy_engine.get_scaling_state_snapshot()
                except Exception as e:
                    logger.error(
                        f"[TelemetryService ERROR] Không thể đọc scaling_state từ policy_engine trong get_latest_snapshot(): {e}",
                        exc_info=True,
                    )
                    raise

                if (
                    self._latest_snapshot.get("is_controller_connected") == self._state.get("is_controller_connected")
                    and self._latest_snapshot.get("status") == self._state.get("status")
                    and self._latest_snapshot.get("current_bandwidth") == self._state.get("current_bandwidth")
                    and self._latest_snapshot.get("predicted_bandwidth") == self._state.get("predicted_bandwidth")
                    and self._latest_snapshot.get("is_ai_warmup") == self._state.get("is_ai_warmup")
                    and self._latest_snapshot.get("ai_history_len") == self._state.get("ai_history_len")
                    and self._latest_snapshot.get("ai_lookback") == self._state.get("ai_lookback")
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
        t_poll_start = time.monotonic()
        try:
            telemetry = await asyncio.to_thread(self.monitor.get_network_telemetry)
            if telemetry.get("is_connected"):
                # Clean State Recovery (Principle IX - Zombie State Cleanup & Crash Recovery):
                # Nếu trước đó chưa kết nối hoặc vừa reconnect lại sau sự cố, dọn sạch flow reroute cũ
                if not self._state.get("is_controller_connected"):
                    logger.info("[TelemetryService Fail-Safe] Ryu Controller vừa kết nối/reconnect. Thực hiện dọn dẹp flow reroute cũ (Clean State)...")
                    await asyncio.to_thread(self.flow_manager.clear_all_reroute_flows)
                    try:
                        from backend_ai.decision.policy import policy_engine
                        policy_engine.reset_cooldown()
                    except Exception as e:
                        logger.warning(f"[TelemetryService Warning] Không thể reset cooldown khi reconnect: {e}")
                    with self._state_lock:
                        self._state["active_path_id"] = None
                        self._state["routing_state"] = "DEFAULT"
                        self._state["steered_match"] = None
                        self._state["surge_active"] = False
                        self._state["down_links"] = []
                        self._history.clear()
                        self._state["history"] = []

                # Truy xuất động độ trễ danh định và liên kết thuộc tuyến hoạt động chỉ với 1 lần đọc topology trên thread pool
                # Lưu ý: "IDLE" là trạng thái rảnh rỗi của hệ thống, không phải path_id vật lý
                curr_active_id = self._state.get("active_path_id")
                query_path_id = None if curr_active_id in (None, "IDLE", "DEFAULT") else curr_active_id
                base_latency, _, path_link_keys = await asyncio.to_thread(
                    topology_service.get_active_path_summary,
                    active_path_id=query_path_id,
                )

                # Principle VI: Scoped Bottleneck Measurement
                bw = self.monitor.calculate_path_bandwidth(path_links=path_link_keys)
                bottleneck_dpid = self.monitor.get_bottleneck_switch(path_links=path_link_keys)

                # Cập nhật lịch sử quan sát bằng deque an toàn luồng
                self._history.append(bw)
                self._state["ai_history_len"] = len(self._history)

                # Độ trễ và mất gói thực tế theo tuyến
                latency_ms = self.monitor.calculate_latency_ms(
                    base_latency_ms=base_latency,
                    path_links=path_link_keys
                )

                # Chạy song song các lệnh đọc độc lập để giảm tổng thời gian chu kỳ polling
                probe_data, port_events, transit_disc = await asyncio.gather(
                    asyncio.to_thread(self.monitor.get_active_probe_metrics),
                    asyncio.to_thread(self.monitor.get_port_events),
                    asyncio.to_thread(topology_service.discover_transit_paths),
                )
                probe_links = probe_data.get("links", {})
                if port_events != self._state.get("port_events") and hasattr(self.monitor, "invalidate_topology_cache"):
                    self.monitor.invalidate_topology_cache()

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
                available_paths = transit_disc.get("sorted_paths", [])
                default_path_id = str(transit_disc.get("default_path_id", ""))
                down_links = self._derive_down_links(port_events, probe_links)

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
                    self._state["down_links"] = down_links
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

                    self._update_surge_active_locked(available_paths, default_path_id)

                    # Giữ snapshot công bố ở chu kỳ hoàn tất trước đó trong lúc AI & Policy đánh giá,
                    # tránh phát tán cặp (current_bandwidth mới + predicted_bandwidth cũ).
                    self._in_poll_commit_pending = True
                    hook_snapshot = self._compose_snapshot_locked(self._snapshot_version)

                try:
                    # Gọi hook nếu đã đăng ký (AI Predictor & Autonomous Policy Engine)
                    if self._on_update_hook:
                        try:
                            res = self._on_update_hook(hook_snapshot)
                            if asyncio.iscoroutine(res):
                                await res
                        except Exception as hook_err:
                            logger.error(f"[TelemetryService Hook Error] {hook_err}", exc_info=hook_err)
                finally:
                    with self._state_lock:
                        self._in_poll_commit_pending = False
                        self._update_surge_active_locked(available_paths, default_path_id)
                        self._telemetry_seq += 1
                        self._measured_at = time.time()
                        self._build_atomic_snapshot_locked()
                        committed_snapshot = dict(self._latest_snapshot)

                poll_elapsed = time.monotonic() - t_poll_start
                if poll_elapsed > TELEMETRY_POLL_INTERVAL_SEC:
                    logger.warning(
                        f"[TelemetryService Latency] Chu kỳ poll_once() mất {poll_elapsed:.2f}s "
                        f"(> {TELEMETRY_POLL_INTERVAL_SEC:.2f}s)."
                    )

                try:
                    experiment_recorder.record_snapshot(committed_snapshot)
                except Exception as rec_err:
                    logger.error(f"[TelemetryService] Lỗi ghi experiment telemetry CSV: {rec_err}", exc_info=True)

                return committed_snapshot
            else:
                # Ryu mất kết nối: Triệt tiêu hoàn toàn Stale Data (Zero Stale Data)
                with self._state_lock:
                    self._in_poll_commit_pending = False
                    self._state["status"] = "controller_disconnected"
                    self._state["is_controller_connected"] = False
                    self._state["active_switches"] = 0
                    self._state["current_bandwidth"] = 0.0
                    self._state["predicted_bandwidth"] = 0.0
                    self._state["is_ai_warmup"] = False
                    self._state["ai_history_len"] = 0
                    self._state["latency_ms"] = None
                    self._state["packet_loss"] = None
                    self._state["bottleneck_dpid"] = None
                    self._state["active_flows"] = []
                    self._state["down_links"] = []
                    self._state["surge_active"] = False
                    self._history.clear()
                    self._state["history"] = []
                    self._state["top_flows"] = []
                    self._state["steered_match"] = None
                    self._telemetry_seq += 1
                    self._measured_at = time.time()
                    self._build_atomic_snapshot_locked()
                    disconnected_snapshot = dict(self._latest_snapshot)

                try:
                    experiment_recorder.record_snapshot(disconnected_snapshot)
                except Exception as rec_err:
                    logger.error(f"[TelemetryService] Lỗi ghi experiment telemetry CSV khi disconnect: {rec_err}", exc_info=True)

                return disconnected_snapshot
        except Exception as e:
            logger.error(f"[TelemetryService Error] Lỗi trong chu kỳ polling: {e}", exc_info=e)
            with self._state_lock:
                self._in_poll_commit_pending = False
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
            self._update_surge_active_locked(available_paths, default_path_id)

            # Đẩy vào deque lịch sử
            self._history.append(bw)
            self._state["ai_history_len"] = len(self._history)
            self._telemetry_seq += 1
            self._measured_at = time.time()
            self._build_atomic_snapshot_locked()
            external_snapshot = dict(self._latest_snapshot)

        try:
            experiment_recorder.record_snapshot(external_snapshot)
        except Exception as rec_err:
            logger.error(f"[TelemetryService] Lỗi ghi experiment telemetry CSV (external): {rec_err}", exc_info=True)

        return external_snapshot

    async def start(self, shutdown_event: Optional[asyncio.Event] = None) -> None:
        """Alias cho start_polling phục vụ điều khiển lifespan chuẩn mực (Bước 6)."""
        await self.start_polling(shutdown_event=shutdown_event)

    async def stop(self) -> None:
        """Dọn dẹp tài nguyên TelemetryService khi ứng dụng dừng (Clean Lifecycle)."""
        logger.info("[TelemetryService] Đã nhận tín hiệu dừng TelemetryService.")

    async def start_polling(self, shutdown_event: Optional[asyncio.Event] = None) -> None:
        """Khởi chạy vòng lặp polling tuần tự có điều chỉnh bù thời gian xử lý."""
        logger.info("[TelemetryService] Bắt đầu vòng lặp PULL tuần tự nhịp 0.5s...")
        while shutdown_event is None or not shutdown_event.is_set():
            t_start = time.monotonic()
            await self.poll_once()
            elapsed = time.monotonic() - t_start
            await asyncio.sleep(max(0.05, TELEMETRY_POLL_INTERVAL_SEC - elapsed))


# Singleton TelemetryService Instance
telemetry_service = TelemetryService()
