"""
API Routes: Telemetry & Control Endpoints
Cung cấp REST API cho Dashboard Frontend Next.js.
"""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/api/network", tags=["Network Telemetry"])


class ControlRequest(BaseModel):
    action: Optional[str] = None
    value: Optional[bool] = None
    mode: Optional[str] = None
    policy: Optional[str] = None


@router.get("/status")
def get_network_status():
    """Lấy toàn bộ trạng thái mạng hiện tại."""
    return {
        "status": "online",
        "current_bandwidth": 24.5,
        "predicted_bandwidth": 26.0,
        "latency_ms": 12.0,
        "packet_loss": 0.05,
        "active_path": "PRIMARY",
        "mode": "AUTO_AI"
    }


@router.post("/control")
def control_network(req: ControlRequest):
    """Tiếp nhận lệnh điều khiển từ Web NOC (đổi mode, kích hoạt surge)."""
    return {
        "success": True,
        "action": req.action,
        "message": "Action received."
    }
