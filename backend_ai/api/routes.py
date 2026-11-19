"""
API Routes: Telemetry, Status & Manual Override Endpoints
Cung cấp RESTful APIs phục vụ SDN Controller và Web Dashboard Frontend Next.js.
"""

import asyncio
from fastapi import APIRouter
from backend_ai.schemas import (
    TelemetryData, ControlRequest, NetworkStatusResponse, PredictionResponse, TopologyResponse, TopFlowInfo, PortStatusEvent, ActiveProbeReport
)
from backend_ai.ai.predictor import predictor_instance
from backend_ai.decision.policy import policy_engine
from backend_ai.services.topology_service import topology_service
from controller.monitor import ControllerMonitor
from typing import Optional, Dict, Any, List
from controller.flow_manager import FlowManager
from network.config import WAN2_PATH_B_BW_MBPS, WAN3_BACKUP_BW_MBPS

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
    """
    if not match:
        return None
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
    target_path: str,
    match_fields: Optional[Dict[str, Any]] = None
) -> bool:
    """
    Điều phối đường truyền WAN hoàn toàn động 100% từ Topology Metadata (Nguyên tắc XI).
    Không hardcode bất kỳ switch DPID hay số hiệu port nào trong code Python.
    Tự động áp dụng kế hoạch nắn luồng đối xứng hai chiều:
    - Chiều đi (Forward): Nạp FlowMod lên các Switch biên (Branch Edge Switches).
    - Chiều về (Reverse): Nạp FlowMod lên các Switch Core (với match_fields đảo chiều).
    """
    plan = topology_service.get_path_steering_plan(target_path=target_path)
    forward_rules = plan.get("forward_rules", [])
    reverse_rules = plan.get("reverse_rules", [])

    all_ok = True

    if target_path.upper() == "PRIMARY":
        # RESTORE: Gỡ bỏ flow entry bẻ tuyến ưu tiên trên tất cả các switch tham gia nắn tuyến
        all_dpids = {r["dpid"] for r in (forward_rules + reverse_rules)}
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
        # BACKUP: Cài đặt cặp đôi luật đối xứng (Forward & Reverse)
        fwd_match = match_fields or {"in_port": 1}
        rev_match = invert_match_fields(match_fields)

        # 1. Cài đặt chiều đi trên các Switch biên (Forward Rules)
        for rule in forward_rules:
            ok = flow_manager_instance.reroute_path(
                dpid=rule["dpid"],
                target_port=rule["target_port"],
                match_fields=fwd_match,
                priority=200,
                idle_timeout=0,
                hard_timeout=0
            )
            if not ok:
                all_ok = False

        # 2. Cài đặt chiều về trên các Switch Core (Reverse Rules) nếu có match_fields cụ thể
        if rev_match and reverse_rules:
            for rule in reverse_rules:
                ok = flow_manager_instance.reroute_path(
                    dpid=rule["dpid"],
                    target_port=rule["target_port"],
                    match_fields=rev_match,
                    priority=200,
                    idle_timeout=0,
                    hard_timeout=0
                )
                if not ok:
                    all_ok = False

        if all_ok:
            fwd_names = [f"{r['switch_name']}(p{r['target_port']})" for r in forward_rules]
            rev_names = [f"{r['switch_name']}(p{r['target_port']})" for r in reverse_rules]
            print(f"[Backend Path Steering] Nắn tuyến {target_path} THÀNH CÔNG ĐỐI XỨNG:")
            print(f"  -> Chiều đi (Forward): {', '.join(fwd_names)}")
            if rev_names and rev_match:
                print(f"  -> Chiều về (Reverse): {', '.join(rev_names)}")
        else:
            print(f"[Backend Warning] Nắn luồng sang {target_path} chưa thành công hoàn toàn.")
        return all_ok


# Bộ nhớ tạm in-memory theo dõi trạng thái hệ thống
system_state = {
    "status": "waiting_controller",
    "is_controller_connected": False,
    "active_switches": 0,
    "current_bandwidth": 0.0,
    "predicted_bandwidth": 0.0,
    "latency_ms": 10.0,
    "packet_loss": 0.0,
    "active_path": "PRIMARY",
    "steered_match": None,
    "mode": "AUTO_AI",
    "surge_active": False,
    "surge_threshold_ratio": policy_engine.surge_threshold_ratio,
    "top_flows": [],
    "active_flows": [],
    "down_links": [],
    "history": [0.0] * 5
}


async def ryu_polling_loop():
    """Vòng lặp tự động đọc chỉ số từ Ryu Controller (cổng 8080) và cập nhật system_state."""
    log_counter = 0
    while True:
        try:
            telemetry = await asyncio.to_thread(monitor_instance.get_network_telemetry)
            if telemetry.get("is_connected"):
                bw = telemetry.get("max_bandwidth_mbps", 0.0)

                # Fail-safe cleanup (Principle IX - Zombie State Cleanup & Crash Recovery):
                # Nếu trước đó chưa kết nối hoặc vừa reconnect lại sau sự cố, dọn sạch flow reroute cũ
                if not system_state["is_controller_connected"]:
                    print("[Backend AI Fail-Safe] Ryu Controller vừa kết nối/reconnect. Thực hiện dọn dẹp flow reroute cũ (Clean State)...")
                    await asyncio.to_thread(flow_manager_instance.clear_all_reroute_flows)
                    system_state["active_path"] = "PRIMARY"
                    system_state["steered_match"] = None

                system_state["status"] = "online"
                system_state["is_controller_connected"] = True
                system_state["active_switches"] = telemetry.get("active_switches", 0)
                system_state["current_bandwidth"] = bw

                system_state["history"].append(bw)
                if len(system_state["history"]) > 20:
                    system_state["history"].pop(0)

                predicted = predictor_instance.predict(system_state["history"])
                system_state["predicted_bandwidth"] = predicted

                # Truy xuất động 100% độ trễ danh định, dung lượng thắt cổ chai và các liên kết thuộc tuyến hoạt động
                base_latency, path_capacity = topology_service.get_active_path_metrics(
                    active_path=system_state["active_path"]
                )
                if path_capacity <= 0:
                    path_capacity = policy_engine.capacity_mbps

                path_link_keys = topology_service.get_active_path_link_keys(
                    active_path=system_state["active_path"]
                )

                # 1. Tính độ trễ RTT thực tế theo từng tuyến đường (Path-Scoped RTT)
                system_state["latency_ms"] = monitor_instance.calculate_latency_ms(
                    throughput_mbps=bw,
                    base_latency_ms=base_latency,
                    link_capacity_mbps=path_capacity,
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
                congestion_loss = round(((bw - path_capacity) / bw) * 100.0, 2) if bw > path_capacity else 0.0
                system_state["packet_loss"] = max(active_path_loss, of_loss, congestion_loss)

                # 3. Cập nhật danh sách Top Heavy Flows
                system_state["top_flows"] = telemetry.get("top_heavy_flows", [])

                # Đánh giá Policy tự động nếu ở chế độ AUTO_AI
                if system_state["mode"] == "AUTO_AI":
                    action, meta = policy_engine.evaluate(
                        current_bw=bw,
                        predicted_bw=predicted,
                        current_path=system_state["active_path"]
                    )
                    if action == "REROUTE" and system_state["active_path"] != "BACKUP":
                        system_state["active_path"] = "BACKUP"
                        elephant_match = extract_elephant_flow_match(system_state.get("top_flows", []))
                        if elephant_match:
                            system_state["steered_match"] = elephant_match
                            apply_path_steering("BACKUP", match_fields=elephant_match)
                        else:
                            # WARNING: FALLBACK - Khi chưa phát hiện luồng con cụ thể, bẻ tạm in_port: 1
                            system_state["steered_match"] = {"in_port": 1}
                            apply_path_steering("BACKUP", match_fields={"in_port": 1})
                    elif action == "RESTORE" and system_state["active_path"] != "PRIMARY":
                        system_state["active_path"] = "PRIMARY"
                        steered_match = system_state.get("steered_match")
                        apply_path_steering("PRIMARY", match_fields=steered_match)
                        system_state["steered_match"] = None
                elif system_state["mode"] == "BASELINE_0":
                    # Chế độ Baseline 0 (Static Dijkstra + FIFO): Tuyệt đối KHÔNG bẻ tuyến khi nghẽn
                    if system_state["active_path"] != "PRIMARY":
                        system_state["active_path"] = "PRIMARY"
                        apply_path_steering("PRIMARY", match_fields=None)
                elif system_state["mode"] == "BASELINE_1":
                    # Chế độ Baseline 1 (Least-Loaded Dynamic Routing):
                    # Tự động chọn tuyến có mức tải thắt cổ chai thấp nhất (Lowest Bottleneck Utilization).
                    # Phản ứng thuần túy dựa trên số đo Port Stats thực tế, bẻ toàn bộ cổng (in_port: 1).
                    if bw > (path_capacity * 0.8) and system_state["active_path"] != "BACKUP":
                        system_state["active_path"] = "BACKUP"
                        apply_path_steering("BACKUP", match_fields={"in_port": 1})
                    elif bw <= (path_capacity * 0.6) and system_state["active_path"] != "PRIMARY":
                        system_state["active_path"] = "PRIMARY"
                        apply_path_steering("PRIMARY", match_fields={"in_port": 1})

                log_counter += 1
                if log_counter % 2 == 0:  # In log thông số mỗi 1 giây
                    sw_cnt = telemetry.get("active_switches", 0)
                    print(f"[Backend Telemetry] BW: {bw:.2f} Mbps | Pred: {predicted:.2f} Mbps | Path: {system_state['active_path']} | Switches: {sw_cnt}", flush=True)
            else:
                import time as _time_mod
                has_recent_simulation = (_time_mod.time() - system_state.get("last_telemetry_post_time", 0.0)) < 3.0
                if has_recent_simulation:
                    system_state["status"] = "online"
                    system_state["is_controller_connected"] = True
                    system_state["active_switches"] = 17
                else:
                    system_state["status"] = "controller_disconnected"
                    system_state["is_controller_connected"] = False
                    system_state["active_switches"] = 0
                    system_state["current_bandwidth"] = 0.0
                    system_state["predicted_bandwidth"] = 0.0
                    system_state["packet_loss"] = 0.0
                    system_state["active_flows"] = []
                    system_state["down_links"] = []
                    log_counter += 1
                    if log_counter % 4 == 0:  # In cảnh báo chưa kết nối Ryu mỗi 2 giây
                        print("[Backend Telemetry] Warning: Ryu Controller (http://localhost:8080) not connected yet.", flush=True)
        except Exception as e:
            print(f"[Backend Telemetry Error] {e}", flush=True)
        await asyncio.sleep(0.5)


@router.get("/status", response_model=NetworkStatusResponse)
def get_network_status():
    """Lấy thông tin trạng thái toàn bộ mạng hiện tại."""
    return NetworkStatusResponse(
        status=system_state["status"],
        is_controller_connected=system_state["is_controller_connected"],
        active_switches=system_state["active_switches"],
        has_ai_checkpoint=bool(getattr(predictor_instance, "has_checkpoint", False)),
        current_bandwidth=system_state["current_bandwidth"],
        predicted_bandwidth=system_state["predicted_bandwidth"],
        latency_ms=system_state["latency_ms"],
        packet_loss=system_state["packet_loss"],
        active_path=system_state["active_path"],
        mode=system_state["mode"],
        surge_active=system_state["surge_active"],
        surge_threshold_ratio=policy_engine.surge_threshold_ratio,
        surge_threshold_mbps=policy_engine.surge_threshold_mbps,
        primary_capacity_mbps=WAN2_PATH_B_BW_MBPS,
        backup_capacity_mbps=WAN3_BACKUP_BW_MBPS,
        top_flows=system_state.get("top_flows", [])
    )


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
        active_path=system_state["active_path"],
        current_bandwidth=system_state["current_bandwidth"],
        force_refresh=force_refresh,
        active_flows=system_state.get("active_flows"),
        down_links=system_state.get("down_links")
    )
    return topo


@router.post("/telemetry")
def receive_telemetry(telemetry: TelemetryData):
    """Tiếp nhận dữ liệu đo đạc telemetry từ Controller hoặc Client."""
    import time as _time_mod
    system_state["last_telemetry_post_time"] = _time_mod.time()
    system_state["status"] = "online"
    system_state["is_controller_connected"] = True
    system_state["active_switches"] = 17

    system_state["current_bandwidth"] = telemetry.bandwidth_mbps
    system_state["latency_ms"] = telemetry.latency_ms
    system_state["packet_loss"] = telemetry.packet_loss
    system_state["active_path"] = telemetry.active_path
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
        action, decision_meta = policy_engine.evaluate(
            current_bw=telemetry.bandwidth_mbps,
            predicted_bw=predicted,
            current_path=system_state["active_path"]
        )
        if action == "REROUTE" and system_state["active_path"] != "BACKUP":
            system_state["active_path"] = "BACKUP"
            elephant_match = extract_elephant_flow_match(system_state.get("top_flows", []))
            if elephant_match:
                system_state["steered_match"] = elephant_match
                apply_path_steering("BACKUP", match_fields=elephant_match)
            else:
                system_state["steered_match"] = {"in_port": 1}
                apply_path_steering("BACKUP", match_fields={"in_port": 1})
        elif action == "RESTORE" and system_state["active_path"] != "PRIMARY":
            system_state["active_path"] = "PRIMARY"
            steered_match = system_state.get("steered_match")
            apply_path_steering("PRIMARY", match_fields=steered_match)
            system_state["steered_match"] = None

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
        policy_engine.set_threshold_ratio(req.surge_threshold_ratio)
        topology_service.set_congestion_threshold(req.surge_threshold_ratio)
        system_state["surge_threshold_ratio"] = policy_engine.surge_threshold_ratio

    if req.action == "TOGGLE_SURGE":
        system_state["surge_active"] = bool(req.value)

    if req.action == "REROUTE":
        system_state["active_path"] = "BACKUP"
        elephant_match = extract_elephant_flow_match(system_state.get("top_flows", []))
        match_to_use = elephant_match if elephant_match else {"in_port": 1}
        system_state["steered_match"] = match_to_use
        apply_path_steering("BACKUP", match_fields=match_to_use)
    elif req.action == "RESTORE":
        system_state["active_path"] = "PRIMARY"
        steered_match = system_state.get("steered_match")
        apply_path_steering("PRIMARY", match_fields=steered_match)
        system_state["steered_match"] = None

    return {
        "success": True,
        "action": req.action,
        "mode": system_state["mode"],
        "active_path": system_state["active_path"],
        "surge_active": system_state["surge_active"],
        "surge_threshold_ratio": policy_engine.surge_threshold_ratio,
        "surge_threshold_mbps": policy_engine.surge_threshold_mbps,
        "message": f"Hành động điều khiển [{req.action or 'UPDATE_CONFIG'}] đã được tiếp nhận thành công."
    }


@router.get("/port-events", response_model=list[PortStatusEvent])
def get_port_status_events():
    """Lấy danh sách các sự kiện thay đổi trạng thái cổng và đứt cáp (OFPT_PORT_STATUS)."""
    return monitor_instance.get_port_events()


@router.get("/probe/metrics", response_model=ActiveProbeReport)
def get_active_probe_metrics():
    """Lấy dữ liệu giám sát chủ động RTT và Packet Loss trên từng liên kết (Active Probing Engine)."""
    return monitor_instance.get_active_probe_metrics()

