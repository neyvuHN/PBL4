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
from controller.flow_manager import FlowManager
from network.config import PRIMARY_PATH_PORT, BACKUP_PATH_PORT, WAN2_PATH_B_BW_MBPS, WAN3_BACKUP_BW_MBPS

router = APIRouter(prefix="/api/network", tags=["Network Telemetry & Control"])

monitor_instance = ControllerMonitor()
flow_manager_instance = FlowManager()
topology_service.monitor = monitor_instance


def apply_path_steering(target_path: str) -> None:
    """
    Điều phối đường truyền WAN cho các switch biên chi nhánh s12 (Site A) và s14 (Site B).
    - PRIMARY: Cổng 3 (WAN2 s16 - 50M)
    - BACKUP: Cổng 4 (WAN3 s17 - 10M)
    """
    target_port = BACKUP_PATH_PORT if target_path == "BACKUP" else PRIMARY_PATH_PORT
    ok_a = flow_manager_instance.reroute_path(dpid="12", target_port=target_port)
    ok_b = flow_manager_instance.reroute_path(dpid="14", target_port=target_port)
    if not (ok_a and ok_b):
        print(f"[Backend Warning] Nắn luồng sang {target_path} (port {target_port}) tới s12/s14 chưa thành công hoàn toàn.")
    else:
        print(f"[Backend Path Steering] Đã nắn thành công toàn bộ Edge Switch (s12 & s14) sang {target_path} (port {target_port}).")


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
                        apply_path_steering("BACKUP")
                    elif action == "RESTORE" and system_state["active_path"] != "PRIMARY":
                        system_state["active_path"] = "PRIMARY"
                        apply_path_steering("PRIMARY")
                elif system_state["mode"] == "BASELINE_0":
                    # Chế độ Baseline 0 (Static Dijkstra + FIFO): Tuyệt đối KHÔNG bẻ tuyến khi nghẽn
                    if system_state["active_path"] != "PRIMARY":
                        system_state["active_path"] = "PRIMARY"
                        apply_path_steering("PRIMARY")
                elif system_state["mode"] == "BASELINE_1":
                    # Chế độ Baseline 1 (Least-Loaded Dynamic Routing):
                    # Tự động chọn tuyến có mức tải thắt cổ chai thấp nhất (Lowest Bottleneck Utilization).
                    # Phản ứng thuần túy dựa trên số đo Port Stats thực tế, không can thiệp dự đoán AI.
                    if bw > (path_capacity * 0.8) and system_state["active_path"] != "BACKUP":
                        system_state["active_path"] = "BACKUP"
                        apply_path_steering("BACKUP")
                    elif bw <= (path_capacity * 0.6) and system_state["active_path"] != "PRIMARY":
                        system_state["active_path"] = "PRIMARY"
                        apply_path_steering("PRIMARY")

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
            apply_path_steering("BACKUP")
        elif action == "RESTORE" and system_state["active_path"] != "PRIMARY":
            system_state["active_path"] = "PRIMARY"
            apply_path_steering("PRIMARY")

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
        apply_path_steering("BACKUP")
    elif req.action == "RESTORE":
        system_state["active_path"] = "PRIMARY"
        apply_path_steering("PRIMARY")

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

