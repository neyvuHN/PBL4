"""
API Routes: Telemetry, Status & Manual Override Endpoints
Cung cấp RESTful APIs phục vụ SDN Controller và Web Dashboard Frontend Next.js.
"""

import asyncio
import time
from fastapi import APIRouter, HTTPException
from backend_ai.schemas import (
    TelemetryData,
    ControlRequest,
    NetworkStatusResponse,
    PredictionResponse,
    TopologyResponse,
    TopFlowInfo,
    PortStatusEvent,
    ActiveProbeReport,
    PathInfo
)
from backend_ai.ai.predictor import predictor_instance
from backend_ai.decision.policy import policy_engine
from backend_ai.services.topology_service import topology_service
from controller.monitor import ControllerMonitor
from typing import Optional, Dict, Any, List
from controller.flow_manager import FlowManager, invert_match_fields
from network.config import TELEMETRY_POLL_INTERVAL_SEC

router = APIRouter(prefix="/api/network", tags=["Network Telemetry & Control"])

monitor_instance = ControllerMonitor()
flow_manager_instance = FlowManager()
topology_service.monitor = monitor_instance


def extract_elephant_flow_match(top_flows: list) -> Optional[Dict[str, Any]]:
    """
    Trích xuất thông số 5-tuple của luồng nặng nhất (Elephant Flow) để cài đặt selective flow steering.
    Đảm bảo tính hạt mịn (Flow Granularity) thay vì bẻ thô toàn bộ cổng.
    """
    if not top_flows:
        return None
    elephant = top_flows[0]
    src_ip = elephant.get("src_ip")
    dst_ip = elephant.get("dst_ip")
    if not src_ip or not dst_ip:
        return None

    match: Dict[str, Any] = {
        "eth_type": 0x0800,
        "ipv4_src": str(src_ip),
        "ipv4_dst": str(dst_ip)
    }
    proto = str(elephant.get("protocol", "")).upper()
    dst_port = elephant.get("dst_port")
    if proto == "TCP":
        match["ip_proto"] = 6
        if dst_port is not None and dst_port != 0:
            try:
                match["tcp_dst"] = int(dst_port)
            except (ValueError, TypeError) as e:
                print(f"[Backend Path Steering Warning] Không thể ép kiểu dst_port '{dst_port}' cho TCP: {e}")
    elif proto == "UDP":
        match["ip_proto"] = 17
        if dst_port is not None and dst_port != 0:
            try:
                match["udp_dst"] = int(dst_port)
            except (ValueError, TypeError) as e:
                print(f"[Backend Path Steering Warning] Không thể ép kiểu dst_port '{dst_port}' cho UDP: {e}")
    return match


def invert_match_fields(match: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Đảo ngược các trường match 5-tuple (src <-> dst) phục vụ luồng chiều về (Return Traffic).
    Đảm bảo định tuyến đối xứng hai chiều (Full Symmetric Bidirectional Routing),
    triệt tiêu hoàn toàn rủi ro Asymmetric Routing theo Nguyên tắc XI.
    Nếu match là None: trả về None.
    Nếu match là {} (match-all coarse steering): chiều về cũng là {} tương ứng.
    """
    if match is None:
        return None
    if not match:
        return {}
    rev = dict(match)
    if "ipv4_src" in match and "ipv4_dst" in match:
        rev["ipv4_src"] = match["ipv4_dst"]
        rev["ipv4_dst"] = match["ipv4_src"]
    elif "ipv4_src" in match:
        rev["ipv4_dst"] = match["ipv4_src"]
        del rev["ipv4_src"]
    elif "ipv4_dst" in match:
        rev["ipv4_src"] = match["ipv4_dst"]
        del rev["ipv4_dst"]

    if "tcp_src" in match and "tcp_dst" in match:
        rev["tcp_src"] = match["tcp_dst"]
        rev["tcp_dst"] = match["tcp_src"]
    elif "tcp_dst" in match:
        rev["tcp_src"] = match["tcp_dst"]
        del rev["tcp_dst"]
    elif "tcp_src" in match:
        rev["tcp_dst"] = match["tcp_src"]
        del rev["tcp_src"]

    if "udp_src" in match and "udp_dst" in match:
        rev["udp_src"] = match["udp_dst"]
        rev["udp_dst"] = match["udp_src"]
    elif "udp_dst" in match:
        rev["udp_src"] = match["udp_dst"]
        del rev["udp_dst"]
    elif "udp_src" in match:
        rev["udp_dst"] = match["udp_src"]
        del rev["udp_src"]

    return rev


def apply_path_steering(
    target_path_id: str,
    match_fields: Optional[Dict[str, Any]] = None,
    source_id: Optional[str] = None,
    target_id: Optional[str] = None
) -> bool:
    """
    Điều phối đường truyền WAN hoàn toàn động 100% từ Topology Metadata (Nguyên tắc XI).
    Không hardcode bất kỳ switch DPID hay số hiệu port nào trong code Python.
    - target_path_id: ID tuyến đích (vd: '16', '15', '17', 's101').
      Nếu target_path_id trùng với default_path_id (hoặc chuỗi 'DEFAULT'/'RESTORE'):
      => Hành động RESTORE: Gỡ bỏ toàn bộ FlowMod bẻ tuyến ưu tiên, luồng tự động trả về tuyến mặc định Dijkstra.
      Nếu target_path_id khác default_path_id:
      => Hành động REROUTE: Cài đặt cặp đôi luật đối xứng (Forward & Reverse) dẫn luồng qua tuyến target_path_id.
    """
    src_ep = source_id or (match_fields.get("ipv4_src") if match_fields else None)
    dst_ep = target_id or (match_fields.get("ipv4_dst") if match_fields else None)

    # Nếu endpoint không thuộc topology, hủy giá trị để discover_transit_paths chạy Fabric Discovery
    res_src = src_ep if (src_ep and topology_service._resolve_switch_for_endpoint(src_ep)) else None
    res_dst = dst_ep if (dst_ep and topology_service._resolve_switch_for_endpoint(dst_ep)) else None

    transit_info = topology_service.discover_transit_paths(source_id=res_src, target_id=res_dst)
    default_path_id = str(transit_info.get("default_path_id", ""))

    target_str = str(target_path_id).strip()
    is_restore = (
        target_str.upper() in ("RESTORE", "DEFAULT") or
        (default_path_id and target_str == default_path_id)
    )

    if is_restore:
        # RESTORE: Gỡ bỏ flow entry bẻ tuyến ưu tiên (priority 200) trên các switch tham gia nắn tuyến
        all_dpids = set()
        for p in transit_info.get("sorted_paths", []):
            for r in (p.get("forward_rules", []) + p.get("reverse_rules", [])):
                all_dpids.add(r["dpid"])

        all_ok = True
        for dp in all_dpids:
            ok = flow_manager_instance.delete_reroute_path(
                dpid=dp,
                match_fields=None,
                priority=200
            )
            if not ok:
                all_ok = False
        if all_ok:
            print(f"[Backend Path Steering] RESTORE thành công đối xứng: Đã gỡ flow bẻ tuyến trên {len(all_dpids)} switch ({list(all_dpids)}).")
        else:
            print(f"[Backend Warning] RESTORE chưa hoàn tất trên một số switch.")
        return all_ok
    else:
        # REROUTE: Cài đặt cặp đôi luật đối xứng (Forward & Reverse)
        plan = topology_service.get_path_steering_plan(
            target_path_id=target_str,
            source_id=res_src,
            target_id=res_dst
        )
        forward_rules = plan.get("forward_rules", [])
        reverse_rules = plan.get("reverse_rules", [])

        if not forward_rules and not reverse_rules:
            print(f"[Backend Path Steering ERROR] Không tìm thấy quy tắc nắn luồng cho tuyến '{target_str}'.")
            return False

        fwd_match = match_fields if match_fields is not None else {}
        rev_match = invert_match_fields(fwd_match)
        all_ok = flow_manager_instance.reroute_symmetric_path(
            forward_rules=forward_rules,
            reverse_rules=reverse_rules,
            match_fields=fwd_match,
            priority=200,
            idle_timeout=0,
            hard_timeout=0
        )

        if all_ok:
            fwd_names = [f"{r['switch_name']}(p{r['target_port']})" for r in forward_rules]
            rev_names = [f"{r['switch_name']}(p{r['target_port']})" for r in reverse_rules]
            print(f"[Backend Path Steering] Nắn tuyến {target_str} THÀNH CÔNG ĐỐI XỨNG:")
            print(f"  -> Chiều đi (Forward): {', '.join(fwd_names)}")
            if rev_names and rev_match is not None:
                print(f"  -> Chiều về (Reverse): {', '.join(rev_names)}")
        else:
            print(f"[Backend Warning] Nắn luồng sang {target_str} chưa thành công hoàn toàn.")
        return all_ok


# Bộ nhớ tạm in-memory theo dõi trạng thái hệ thống
system_state = {
    "status": "waiting_controller",
    "is_controller_connected": False,
    "active_switches": 0,
    "current_bandwidth": 0.0,
    "predicted_bandwidth": 0.0,
    "latency_ms": 0.0,
    "packet_loss": 0.0,
    "active_path_id": None,          # Dynamic path ID (e.g. '16')
    "routing_state": "DEFAULT",      # 'DEFAULT' | 'STEERED' | 'IDLE'
    "available_paths": [],           # List[PathInfo]
    "steered_match": None,
    "mode": "AUTO_AI",
    "surge_active": False,
    "surge_threshold_ratio": policy_engine.surge_threshold_ratio,
    "top_flows": [],
    "active_flows": [],
    "down_links": [],
    "last_external_telemetry_time": 0.0,
    "history": []
}

# Biến lưu trữ bản chụp nguyên tử (Atomic Snapshot) được sản xuất định kỳ bởi ryu_polling_loop (Producer)
latest_telemetry_snapshot: Optional[Dict[str, Any]] = None


async def ryu_polling_loop():
    """Vòng lặp tự động đọc chỉ số từ Ryu Controller (cổng 8080) và cập nhật system_state."""
    log_counter = 0
    while True:
        try:
            # Principle I & VIII.1: Tránh xung đột cạnh tranh 2 nguồn nạp telemetry (Dual Telemetry Ingestion Race Condition)
            # Nếu daemon ngoài (controller/client.py hoặc kịch bản test) đang đẩy telemetry liên tục,
            # tự động nhường quyền (pause polling) để tránh ghi đè history và đánh giá policy lặp lại.
            now = time.time()
            if now - system_state.get("last_external_telemetry_time", 0.0) < 2.5:
                await asyncio.sleep(0.5)
                continue

            telemetry = await asyncio.to_thread(monitor_instance.get_network_telemetry)
            if telemetry.get("is_connected"):
                # Fail-safe cleanup (Principle IX - Zombie State Cleanup & Crash Recovery):
                # Nếu trước đó chưa kết nối hoặc vừa reconnect lại sau sự cố, dọn sạch flow reroute cũ
                if not system_state["is_controller_connected"]:
                    print("[Backend AI Fail-Safe] Ryu Controller vừa kết nối/reconnect. Thực hiện dọn dẹp flow reroute cũ (Clean State)...")
                    await asyncio.to_thread(flow_manager_instance.clear_all_reroute_flows)
                    system_state["active_path_id"] = None
                    system_state["routing_state"] = "DEFAULT"
                    system_state["steered_match"] = None

                system_state["status"] = "online"
                system_state["is_controller_connected"] = True
                system_state["active_switches"] = telemetry.get("active_switches", 0)

                # Truy xuất động 100% độ trễ danh định, dung lượng thắt cổ chai và các liên kết thuộc tuyến hoạt động
                base_latency, path_capacity = topology_service.get_active_path_metrics(
                    active_path_id=system_state.get("active_path_id")
                )
                if path_capacity <= 0:
                    path_capacity = policy_engine.capacity_mbps

                path_link_keys = topology_service.get_active_path_link_keys(
                    active_path_id=system_state.get("active_path_id")
                )

                # Principle VI: Scoped Bottleneck Measurement
                # Lấy lưu lượng thắt cổ chai trực tiếp trên tuyến hoạt động từ tầng Network Monitor Adapter
                bw = monitor_instance.calculate_path_bandwidth(path_links=path_link_keys)
                system_state["current_bandwidth"] = bw

                system_state["history"].append(bw)
                if len(system_state["history"]) > 20:
                    system_state["history"].pop(0)

                predicted = predictor_instance.predict(system_state["history"])
                system_state["predicted_bandwidth"] = predicted

                # 1. Tính độ trễ RTT thực tế theo từng tuyến đường (Path-Scoped RTT)
                system_state["latency_ms"] = monitor_instance.calculate_latency_ms(
                    base_latency_ms=base_latency,
                    path_links=path_link_keys
                )

                # 2. Tính tỷ lệ rớt gói (Packet Loss %) theo tuyến đường hoạt động (Path-Scoped Packet Loss)
                probe_data = monitor_instance.get_active_probe_metrics()
                probe_links = probe_data.get("links", {})
                system_state["active_probe_links"] = probe_links
                system_state["port_events"] = monitor_instance.get_port_events()

                if path_link_keys:
                    path_probe_losses = [
                        probe_links[k]["loss_pct"]
                        for k in path_link_keys
                        if k in probe_links and probe_links[k].get("loss_pct", 0.0) >= 0.0
                    ]
                else:
                    path_probe_losses = []

                # Tỷ lệ mất gói trên tuyến đường nối tiếp được xác định bởi điểm nghẽn cao nhất (bottleneck link loss)
                active_path_loss = max(path_probe_losses) if path_probe_losses else 0.0

                of_loss = telemetry.get("packet_loss", 0.0)
                # Packet loss thực tế từ Active Probing và OpenFlow switch port stats (Principle VIII.3: Không dùng công thức mock lý thuyết)
                system_state["packet_loss"] = max(active_path_loss, of_loss)

                # 3. Cập nhật danh sách Top Heavy Flows
                system_state["top_flows"] = telemetry.get("top_heavy_flows", [])

                # Khám phá cấu hình các tuyến transit động từ đồ thị
                transit_disc = topology_service.discover_transit_paths()
                available_paths = transit_disc.get("sorted_paths", [])
                default_path_id = str(transit_disc.get("default_path_id", ""))
                system_state["available_paths"] = available_paths

                if not system_state.get("active_path_id"):
                    system_state["active_path_id"] = default_path_id
                    system_state["routing_state"] = "DEFAULT"

                # Đánh giá Policy tự động nếu ở chế độ AUTO_AI
                if system_state["mode"] == "AUTO_AI":
                    action, meta = policy_engine.evaluate(
                        current_bw=bw,
                        predicted_bw=predicted,
                        active_path_id=system_state["active_path_id"],
                        candidate_paths=available_paths,
                        default_path_id=default_path_id
                    )
                    if action == "REROUTE":
                        target_p = str(meta.get("target_path_id", ""))
                        if target_p and target_p != system_state["active_path_id"]:
                            elephant_match = extract_elephant_flow_match(system_state.get("top_flows", []))
                            match_to_use = elephant_match if elephant_match is not None else {}
                            ok = apply_path_steering(target_p, match_fields=match_to_use)
                            if ok:
                                system_state["active_path_id"] = target_p
                                system_state["routing_state"] = "STEERED"
                                system_state["steered_match"] = match_to_use
                            else:
                                print(f"[Backend Path Steering ERROR] Lệnh REROUTE (AUTO_AI) sang tuyến {target_p} thất bại. Giữ nguyên trạng thái cũ.", flush=True)
                    elif action == "RESTORE":
                        if system_state["routing_state"] == "STEERED" or system_state["active_path_id"] != default_path_id:
                            steered_match = system_state.get("steered_match")
                            ok = apply_path_steering(default_path_id, match_fields=steered_match)
                            if ok:
                                system_state["active_path_id"] = default_path_id
                                system_state["routing_state"] = "DEFAULT"
                                system_state["steered_match"] = None
                            else:
                                print(f"[Backend Path Steering ERROR] Lệnh RESTORE (AUTO_AI) về tuyến mặc định {default_path_id} thất bại. Giữ nguyên trạng thái cũ.", flush=True)

                log_counter += 1
                if log_counter % 2 == 0:  # In log thông số mỗi 1 giây
                    sw_cnt = telemetry.get("active_switches", 0)
                    print(f"[Backend Telemetry] BW: {bw:.2f} Mbps | Pred: {predicted:.2f} Mbps | Path: {system_state['active_path_id']} ({system_state['routing_state']}) | Switches: {sw_cnt}", flush=True)

                # Cập nhật Atomic Snapshot cho các consumer (WebSocket NOC, Principle IX.1 & 8.11, 8.12)
                get_latest_telemetry_snapshot(force_refresh=True)
            else:
                system_state["status"] = "controller_disconnected"
                system_state["is_controller_connected"] = False
                system_state["active_switches"] = 0
                system_state["current_bandwidth"] = 0.0
                system_state["predicted_bandwidth"] = 0.0
                system_state["latency_ms"] = 0.0
                system_state["packet_loss"] = 0.0
                system_state["active_flows"] = []
                system_state["down_links"] = []
                system_state["history"].clear()
                system_state["top_flows"] = []
                system_state["steered_match"] = None
                log_counter += 1
                if log_counter % 4 == 0:  # In cảnh báo chưa kết nối Ryu mỗi 2 giây
                    print("[Backend Telemetry] Warning: Ryu Controller (http://localhost:8080) not connected yet.", flush=True)

                # Cập nhật Atomic Snapshot trạng thái ngắt kết nối
                get_latest_telemetry_snapshot(force_refresh=True)
        except Exception as e:
            print(f"[Backend Telemetry Error] {e}", flush=True)
        await asyncio.sleep(TELEMETRY_POLL_INTERVAL_SEC)


@router.get("/status", response_model=NetworkStatusResponse)
def get_network_status():
    """Lấy thông tin trạng thái toàn bộ mạng hiện tại."""
    transit_disc = topology_service.discover_transit_paths()
    available_paths = transit_disc.get("sorted_paths", [])
    default_path_id = str(transit_disc.get("default_path_id", ""))

    active_id = system_state.get("active_path_id") or default_path_id
    routing_st = system_state.get("routing_state", "DEFAULT")

    active_obj = next((p for p in available_paths if str(p.get("path_id")) == str(active_id)), None)
    if active_obj and "capacity_mbps" in active_obj:
        active_cap = float(active_obj["capacity_mbps"])
    elif str(active_id) == default_path_id:
        active_cap = float(policy_engine.capacity_mbps)
    else:
        print(f"[Backend Warning] Không tìm thấy dung lượng danh định cho tuyến hoạt động '{active_id}'. Đặt 0.0 Mbps theo Principle VIII.2 & X.", flush=True)
        active_cap = 0.0

    paths_info = [
        PathInfo(
            path_id=str(p.get("path_id")),
            label=str(p.get("label", f"Tuyến {p.get('path_id')}")),
            sublabel=str(p.get("sublabel", "")),
            capacity_mbps=float(p.get("capacity_mbps", 0.0)),
            base_delay_ms=float(p.get("base_delay_ms", 0.0)),
            ospf_cost=float(p.get("ospf_cost", 0.0))
        )
        for p in available_paths
    ]

    status_resp = NetworkStatusResponse(
        status=system_state["status"],
        is_controller_connected=system_state["is_controller_connected"],
        active_switches=system_state["active_switches"],
        has_ai_checkpoint=bool(getattr(predictor_instance, "has_checkpoint", False)),
        current_bandwidth=system_state["current_bandwidth"],
        predicted_bandwidth=system_state["predicted_bandwidth"],
        latency_ms=system_state["latency_ms"],
        packet_loss=system_state["packet_loss"],
        active_path_id=active_id,
        routing_state=routing_st,
        available_paths=paths_info,
        active_path_capacity_mbps=active_cap,
        mode=system_state["mode"],
        surge_active=system_state["surge_active"],
        surge_threshold_ratio=policy_engine.surge_threshold_ratio,
        surge_threshold_mbps=round(active_cap * policy_engine.surge_threshold_ratio, 2),
        top_flows=system_state.get("top_flows", []),
        port_events=system_state.get("port_events", []),
        active_probe_links=system_state.get("active_probe_links", {})
    )
    global latest_telemetry_snapshot
    latest_telemetry_snapshot = status_resp.model_dump()
    return status_resp


def get_latest_telemetry_snapshot(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Lấy bản chụp trạng thái mạng nguyên tử (Atomic Snapshot) phục vụ WebSocket (Producer-Consumer).
    Triệt tiêu 100% việc tính toán lặp đồ thị Dijkstra cho từng client (Principle IX.1 & Performance).
    """
    global latest_telemetry_snapshot
    if latest_telemetry_snapshot is not None and not force_refresh:
        if (
            latest_telemetry_snapshot.get("is_controller_connected") == system_state.get("is_controller_connected")
            and latest_telemetry_snapshot.get("status") == system_state.get("status")
            and latest_telemetry_snapshot.get("current_bandwidth") == system_state.get("current_bandwidth")
            and latest_telemetry_snapshot.get("active_path_id") == system_state.get("active_path_id")
        ):
            return latest_telemetry_snapshot

    status_obj = get_network_status()
    latest_telemetry_snapshot = status_obj.model_dump()
    return latest_telemetry_snapshot


@router.get("/top-flows", response_model=list[TopFlowInfo])
def get_top_heavy_flows(top_n: int = 5):
    """Lấy danh sách các luồng chiếm nhiều băng thông nhất từ OpenFlow Flow Stats."""
    return system_state.get("top_flows", [])[:top_n]


@router.get("/topology", response_model=TopologyResponse)
def get_network_topology(force_refresh: bool = False):
    """
    Lấy bức tranh đồ thị mạng động thống nhất (Unified Dynamic Topology Graph).
    Hợp nhất đồ thị vật lý thô từ Ryu LLDP/ARP với Semantic Metadata và AI Policy Engine.
    """
    topo = topology_service.get_unified_topology(
        active_path=system_state.get("active_path_id", "DEFAULT"),
        current_bandwidth=system_state["current_bandwidth"],
        force_refresh=force_refresh,
        active_flows=system_state.get("active_flows"),
        down_links=system_state.get("down_links")
    )
    return topo


@router.post("/telemetry")
def receive_telemetry(telemetry: TelemetryData):
    """Tiếp nhận dữ liệu đo đạc telemetry từ Controller hoặc Client."""
    system_state["last_external_telemetry_time"] = time.time()
    system_state["current_bandwidth"] = telemetry.bandwidth_mbps
    if telemetry.latency_ms is not None:
        system_state["latency_ms"] = telemetry.latency_ms
    if telemetry.packet_loss is not None:
        system_state["packet_loss"] = telemetry.packet_loss

    transit_disc = topology_service.discover_transit_paths()
    available_paths = transit_disc.get("sorted_paths", [])
    default_path_id = str(transit_disc.get("default_path_id", ""))
    system_state["available_paths"] = available_paths

    if telemetry.active_path_id:
        system_state["active_path_id"] = telemetry.active_path_id
        if telemetry.routing_state:
            system_state["routing_state"] = telemetry.routing_state
        else:
            system_state["routing_state"] = (
                "IDLE" if telemetry.active_path_id == "IDLE"
                else ("DEFAULT" if telemetry.active_path_id == default_path_id else "STEERED")
            )
    else:
        system_state["active_path_id"] = default_path_id
        system_state["routing_state"] = "DEFAULT"

    if telemetry.active_flows is not None:
        system_state["active_flows"] = telemetry.active_flows
    if telemetry.down_links is not None:
        system_state["down_links"] = telemetry.down_links

    # Cập nhật chuỗi lịch sử để đưa vào AI Predictor
    system_state["history"].append(telemetry.bandwidth_mbps)
    if len(system_state["history"]) > 20:
        system_state["history"].pop(0)

    # Chạy AI Predictor
    predicted = predictor_instance.predict(system_state["history"])
    system_state["predicted_bandwidth"] = predicted

    # Đánh giá Policy nếu đang ở chế độ AUTO_AI
    action, decision_meta = "NONE", {}
    if system_state["mode"] == "AUTO_AI":
        curr_path_id = system_state.get("active_path_id") or default_path_id

        action, decision_meta = policy_engine.evaluate(
            current_bw=telemetry.bandwidth_mbps,
            predicted_bw=predicted,
            active_path_id=curr_path_id,
            candidate_paths=available_paths,
            default_path_id=default_path_id
        )
        if action == "REROUTE":
            target_p = str(decision_meta.get("target_path_id", ""))
            if target_p and target_p != system_state.get("active_path_id"):
                elephant_match = extract_elephant_flow_match(system_state.get("top_flows", []))
                match_to_use = elephant_match if elephant_match is not None else {}
                ok = apply_path_steering(target_p, match_fields=match_to_use)
                if ok:
                    system_state["active_path_id"] = target_p
                    system_state["routing_state"] = "STEERED"
                    system_state["steered_match"] = match_to_use
                else:
                    print(f"[Backend Path Steering ERROR] Lệnh REROUTE (POST /telemetry) sang tuyến {target_p} thất bại. Giữ nguyên trạng thái cũ.", flush=True)
        elif action == "RESTORE":
            if system_state.get("routing_state") == "STEERED" or system_state.get("active_path_id") != default_path_id:
                steered_match = system_state.get("steered_match")
                ok = apply_path_steering(default_path_id, match_fields=steered_match)
                if ok:
                    system_state["active_path_id"] = default_path_id
                    system_state["routing_state"] = "DEFAULT"
                    system_state["steered_match"] = None
                else:
                    print(f"[Backend Path Steering ERROR] Lệnh RESTORE (POST /telemetry) về tuyến mặc định {default_path_id} thất bại. Giữ nguyên trạng thái cũ.", flush=True)

    return {
        "success": True,
        "current_bandwidth": telemetry.bandwidth_mbps,
        "predicted_bandwidth": predicted,
        "decision": action,
        "decision_details": decision_meta
    }


@router.post("/control")
def control_network(req: ControlRequest):
    """Tiếp nhận lệnh điều khiển thủ công từ Web NOC (Manual Override / Bật Tắt Surge / Đổi Chế Độ / Đổi Ngưỡng)."""
    if req.mode is not None:
        system_state["mode"] = req.mode

    if req.surge_threshold_ratio is not None:
        try:
            policy_engine.set_threshold_ratio(req.surge_threshold_ratio)
            topology_service.set_congestion_threshold(req.surge_threshold_ratio)
            system_state["surge_threshold_ratio"] = policy_engine.surge_threshold_ratio
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    if req.action == "TOGGLE_SURGE":
        system_state["surge_active"] = bool(req.value)

    transit_disc = topology_service.discover_transit_paths()
    available_paths = transit_disc.get("sorted_paths", [])
    default_path_id = str(transit_disc.get("default_path_id", ""))
    system_state["available_paths"] = available_paths

    steering_ok = True
    if req.action == "REROUTE":
        # Xác định target_path_id động: nếu caller không truyền, chọn tuyến thay thế đầu tiên khác default_path_id
        target_p = req.target_path_id
        if not target_p:
            alt_cands = [p for p in available_paths if str(p.get("path_id")) != default_path_id]
            target_p = str(alt_cands[0]["path_id"]) if alt_cands else default_path_id
        else:
            target_p = str(target_p)

        elephant_match = extract_elephant_flow_match(system_state.get("top_flows", []))
        match_to_use = elephant_match if elephant_match is not None else {}
        steering_ok = apply_path_steering(target_p, match_fields=match_to_use)
        if steering_ok:
            system_state["active_path_id"] = target_p
            system_state["routing_state"] = "STEERED" if target_p != default_path_id else "DEFAULT"
            system_state["steered_match"] = match_to_use
        else:
            print(f"[Backend Path Steering ERROR] Lệnh REROUTE sang tuyến {target_p} thất bại. Giữ nguyên trạng thái cũ.", flush=True)

    elif req.action == "RESTORE":
        steered_match = system_state.get("steered_match")
        steering_ok = apply_path_steering(default_path_id, match_fields=steered_match)
        if steering_ok:
            system_state["active_path_id"] = default_path_id
            system_state["routing_state"] = "DEFAULT"
            system_state["steered_match"] = None
        else:
            print(f"[Backend Path Steering ERROR] Lệnh RESTORE về tuyến mặc định {default_path_id} thất bại. Giữ nguyên trạng thái cũ.", flush=True)

    curr_p_id = str(system_state.get("active_path_id") or default_path_id)
    curr_path_obj = next((p for p in available_paths if str(p.get("path_id")) == curr_p_id), None)
    if curr_path_obj and "capacity_mbps" in curr_path_obj:
        curr_cap = float(curr_path_obj["capacity_mbps"])
    elif curr_p_id == default_path_id:
        curr_cap = float(policy_engine.capacity_mbps)
    else:
        print(f"[Backend Warning] Không tìm thấy dung lượng danh định cho tuyến '{curr_p_id}'. Đặt 0.0 Mbps theo Principle VIII.2 & X.", flush=True)
        curr_cap = 0.0

    msg = (
        f"Hành động điều khiển [{req.action or 'UPDATE_CONFIG'}] đã được tiếp nhận thành công."
        if steering_ok
        else f"Hành động điều khiển [{req.action}] THẤT BẠI: Không thể cài đặt FlowMod xuống Ryu Controller."
    )

    return {
        "success": steering_ok,
        "action": req.action,
        "mode": system_state["mode"],
        "active_path_id": system_state["active_path_id"],
        "routing_state": system_state["routing_state"],
        "surge_active": system_state["surge_active"],
        "surge_threshold_ratio": policy_engine.surge_threshold_ratio,
        "surge_threshold_mbps": round(curr_cap * policy_engine.surge_threshold_ratio, 2),
        "message": msg
    }


@router.get("/port-events", response_model=list[PortStatusEvent])
def get_port_status_events():
    """Lấy danh sách các sự kiện thay đổi trạng thái cổng và đứt cáp (OFPT_PORT_STATUS)."""
    return monitor_instance.get_port_events()


@router.get("/probe/metrics", response_model=ActiveProbeReport)
def get_active_probe_metrics():
    """Lấy dữ liệu giám sát chủ động RTT và Packet Loss trên từng liên kết (Active Probing Engine)."""
    return monitor_instance.get_active_probe_metrics()

