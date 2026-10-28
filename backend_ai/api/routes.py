"""
API Routes: Telemetry, Status & Manual Override Endpoints
Cung cấp RESTful APIs phục vụ SDN Controller và Web Dashboard Frontend Next.js.
"""

import asyncio
from fastapi import APIRouter
from backend_ai.schemas import (
    TelemetryData, ControlRequest, NetworkStatusResponse, PredictionResponse, TopologyResponse
)
from backend_ai.ai.predictor import predictor_instance
from backend_ai.decision.policy import policy_engine
from backend_ai.services.topology_service import topology_service
from controller.monitor import ControllerMonitor
from controller.flow_manager import FlowManager

router = APIRouter(prefix="/api/network", tags=["Network Telemetry & Control"])

monitor_instance = ControllerMonitor()
flow_manager_instance = FlowManager()
topology_service.monitor = monitor_instance

# Bộ nhớ tạm in-memory theo dõi trạng thái hệ thống
system_state = {
    "status": "online",
    "current_bandwidth": 0.0,
    "predicted_bandwidth": 0.0,
    "latency_ms": 10.0,
    "packet_loss": 0.0,
    "active_path": "PRIMARY",
    "mode": "AUTO_AI",
    "surge_active": False,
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
                system_state["current_bandwidth"] = bw

                system_state["history"].append(bw)
                if len(system_state["history"]) > 20:
                    system_state["history"].pop(0)

                predicted = predictor_instance.predict(system_state["history"])
                system_state["predicted_bandwidth"] = predicted

                # Tính latency và packet loss dựa trên băng thông thật
                system_state["latency_ms"] = round(10.0 + (bw / 100.0) ** 2 * 40.0, 1)
                system_state["packet_loss"] = round((bw - 85.0) * 0.1, 2) if bw > 85 else 0.0

                # Đánh giá Policy tự động nếu ở chế độ AUTO_AI
                if system_state["mode"] == "AUTO_AI":
                    action, meta = policy_engine.evaluate(
                        current_bw=bw,
                        predicted_bw=predicted,
                        current_path=system_state["active_path"]
                    )
                    if action == "REROUTE" and system_state["active_path"] != "BACKUP":
                        system_state["active_path"] = "BACKUP"
                        flow_manager_instance.reroute_path(dpid="1", target_port=3)
                        flow_manager_instance.reroute_path(dpid="12", target_port=3)
                    elif action == "RESTORE" and system_state["active_path"] != "PRIMARY":
                        system_state["active_path"] = "PRIMARY"
                        flow_manager_instance.reroute_path(dpid="1", target_port=2)
                        flow_manager_instance.reroute_path(dpid="12", target_port=2)

                log_counter += 1
                if log_counter % 2 == 0:  # In log thông số mỗi 1 giây
                    sw_cnt = telemetry.get("active_switches", 0)
                    print(f"[Backend Telemetry] BW: {bw:.2f} Mbps | Pred: {predicted:.2f} Mbps | Path: {system_state['active_path']} | Switches: {sw_cnt}", flush=True)
            else:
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
        current_bandwidth=system_state["current_bandwidth"],
        predicted_bandwidth=system_state["predicted_bandwidth"],
        latency_ms=system_state["latency_ms"],
        packet_loss=system_state["packet_loss"],
        active_path=system_state["active_path"],
        mode=system_state["mode"],
        surge_active=system_state["surge_active"]
    )


@router.get("/topology", response_model=TopologyResponse)
def get_network_topology(force_refresh: bool = False):
    """
    Lấy bức tranh đồ thị mạng động thống nhất (Unified Dynamic Topology Graph).
    Hợp nhất đồ thị vật lý thô từ Ryu LLDP/ARP với Semantic Metadata và AI Policy Engine.
    """
    topo = topology_service.get_unified_topology(
        active_path=system_state["active_path"],
        current_bandwidth=system_state["current_bandwidth"],
        force_refresh=force_refresh
    )
    return topo


@router.post("/telemetry")
def receive_telemetry(telemetry: TelemetryData):
    """Tiếp nhận dữ liệu đo đạc telemetry từ Controller hoặc Client."""
    system_state["current_bandwidth"] = telemetry.bandwidth_mbps
    system_state["latency_ms"] = telemetry.latency_ms
    system_state["packet_loss"] = telemetry.packet_loss
    system_state["active_path"] = telemetry.active_path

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
            flow_manager_instance.reroute_path(dpid="1", target_port=3)
        elif action == "RESTORE" and system_state["active_path"] != "PRIMARY":
            system_state["active_path"] = "PRIMARY"
            flow_manager_instance.reroute_path(dpid="1", target_port=2)

    return {
        "success": True,
        "current_bandwidth": telemetry.bandwidth_mbps,
        "predicted_bandwidth": predicted,
        "decision": action,
        "decision_details": decision_meta
    }


@router.post("/control")
def control_network(req: ControlRequest):
    """Tiếp nhận lệnh điều khiển thủ công từ Web NOC (Manual Override / Bật Tắt Surge / Đổi Chế Độ)."""
    if req.mode is not None:
        system_state["mode"] = req.mode

    if req.action == "TOGGLE_SURGE":
        system_state["surge_active"] = bool(req.value)

    if req.action == "REROUTE":
        system_state["active_path"] = "BACKUP"
        flow_manager_instance.reroute_path(dpid="1", target_port=3)
    elif req.action == "RESTORE":
        system_state["active_path"] = "PRIMARY"
        flow_manager_instance.reroute_path(dpid="1", target_port=2)

    return {
        "success": True,
        "action": req.action,
        "mode": system_state["mode"],
        "active_path": system_state["active_path"],
        "surge_active": system_state["surge_active"],
        "message": f"Hành động điều khiển [{req.action or 'UPDATE_MODE'}] đã được tiếp nhận thành công."
    }

