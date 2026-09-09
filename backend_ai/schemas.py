"""
Pydantic Schemas
Chuẩn hóa dữ liệu JSON đầu vào / đầu ra cho Telemetry, Prediction, Decision và Control Requests.
"""

from pydantic import BaseModel, Field
from typing import Optional, List


class TelemetryData(BaseModel):
    """Schema dữ liệu đo đạc telemetry gửi từ SDN Controller hoặc Simulator."""
    dpid: str = Field(default="1", description="Switch Datapath ID")
    bandwidth_mbps: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
    latency_ms: float = Field(default=12.0, description="Độ trễ phản hồi (ms)")
    packet_loss: float = Field(default=0.01, description="Tỷ lệ mất gói (0.0 - 1.0)")
    active_path: str = Field(default="PRIMARY", description="Tuyến đường đang dùng (PRIMARY/BACKUP)")
    timestamp: Optional[float] = Field(default=None, description="Unix timestamp đo đạc")


class ControlRequest(BaseModel):
    """Schema tiếp nhận yêu cầu điều khiển thủ công từ Dashboard Web NOC."""
    action: Optional[str] = Field(None, description="Tên hành động (REROUTE / RESTORE / TOGGLE_SURGE)")
    value: Optional[bool] = Field(None, description="Giá trị bật/tắt (true/false)")
    mode: Optional[str] = Field(None, description="Chế độ vận hành (AUTO_AI / MANUAL)")
    policy: Optional[str] = Field(None, description="Chính sách điều phối")


class PredictionResponse(BaseModel):
    """Schema phản hồi kết quả dự đoán lưu lượng mạng bằng AI."""
    current_bandwidth: float
    predicted_bandwidth: float
    confidence_score: float = 0.95
    surge_risk: bool = False
    horizon_seconds: int = 5


class NetworkStatusResponse(BaseModel):
    """Schema tổng hợp toàn bộ trạng thái hệ thống mạng."""
    status: str = "online"
    current_bandwidth: float
    predicted_bandwidth: float
    latency_ms: float
    packet_loss: float
    active_path: str
    mode: str
    surge_active: bool = False
