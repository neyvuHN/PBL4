"""
API Routes: Telemetry, Status & Manual Override Endpoints
Cung cấp RESTful APIs phục vụ SDN Controller và Web Dashboard Frontend Next.js.
"""

from fastapi import APIRouter
from typing import Dict, Any, List
from backend_ai.schemas import TelemetryData, ControlRequest, NetworkStatusResponse, PredictionResponse
from backend_ai.ai.predictor import predictor_instance
from backend_ai.decision.policy import policy_engine

router = APIRouter(prefix="/api/network", tags=["Network Telemetry & Control"])

# Bộ nhớ tạm in-memory theo dõi trạng thái hệ thống
system_state = {
    "status": "online",
    "current_bandwidth": 24.5,
    "predicted_bandwidth": 26.0,
    "latency_ms": 12.0,
    "packet_loss": 0.05,
    "active_path": "PRIMARY",
    "mode": "AUTO_AI",
    "surge_active": False,
    "history": [24.5, 25.0, 24.8, 25.2, 24.5]
}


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
    """Tiếp nhận dữ liệu đo đạc telemetry từ Controller hoặc Simulator."""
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
        if action == "REROUTE":
            system_state["active_path"] = "BACKUP"
        elif action == "RESTORE":
            system_state["active_path"] = "PRIMARY"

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
        if system_state["surge_active"]:
            system_state["current_bandwidth"] = 95.0
        else:
            system_state["current_bandwidth"] = 24.5

    if req.action == "REROUTE":
        system_state["active_path"] = "BACKUP"
    elif req.action == "RESTORE":
        system_state["active_path"] = "PRIMARY"

    return {
        "success": True,
        "action": req.action,
        "mode": system_state["mode"],
        "active_path": system_state["active_path"],
        "surge_active": system_state["surge_active"],
        "message": f"Hành phối điều khiển [{req.action or 'UPDATE_MODE'}] đã được tiếp nhận thành công."
    }
