"""
API Routes: Telemetry, Status & Manual Override Endpoints
Cung cấp RESTful APIs phục vụ SDN Controller và Web Dashboard Frontend Next.js.
"""

import asyncio
from fastapi import APIRouter
from typing import Dict, Any, List
from backend_ai.schemas import TelemetryData, ControlRequest, NetworkStatusResponse, PredictionResponse
from backend_ai.ai.predictor import predictor_instance
from backend_ai.decision.policy import policy_engine
from controller.monitor import ControllerMonitor
from controller.flow_manager import FlowManager

router = APIRouter(prefix="/api/network", tags=["Network Telemetry & Control"])

monitor_instance = ControllerMonitor()
flow_manager_instance = FlowManager()

# Bộ nhớ tạm in-memory theo dõi trạng thái hệ thống (Pure Real Data Mode)
system_state = {
    "status": "waiting_for_controller",
    "current_bandwidth": 0.0,
    "predicted_bandwidth": 0.0,
    "latency_ms": 0.0,
    "packet_loss": 0.0,
    "active_path": "PRIMARY",
    "mode": "AUTO_AI",
    "surge_active": False,
    "history": []
}


async def ryu_polling_loop():
    """Vòng lặp tự động đọc chỉ số từ Ryu Controller (cổng 8080) và cập nhật system_state."""
    while True:
        try:
            telemetry = monitor_instance.get_network_telemetry()
            if telemetry.get("is_connected"):
                bw = telemetry.get("max_bandwidth_mbps", 0.0)
                port_stats = monitor_instance.get_port_stats("12") or monitor_instance.get_port_stats("1")
                real_loss = monitor_instance.calculate_packet_loss(port_stats)
                real_latency = monitor_instance.calculate_latency_ms(throughput_mbps=bw, base_latency_ms=5.0, link_capacity_mbps=50.0)

                system_state["status"] = "online"
                system_state["current_bandwidth"] = bw
                system_state["latency_ms"] = real_latency
                system_state["packet_loss"] = real_loss

                system_state["history"].append(bw)
                if len(system_state["history"]) > 20:
                    system_state["history"].pop(0)

                predicted = predictor_instance.predict(system_state["history"])
                system_state["predicted_bandwidth"] = predicted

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
            else:
                # Khi Ryu Controller chưa bật, không tự bịa số liệu:
                system_state["status"] = "waiting_for_controller"
                system_state["current_bandwidth"] = 0.0
                system_state["predicted_bandwidth"] = 0.0
                system_state["latency_ms"] = 0.0
                system_state["packet_loss"] = 0.0
        except Exception:
            pass
        await asyncio.sleep(1.0)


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

