"""
Pydantic Schemas
Chuẩn hóa dữ liệu JSON đầu vào / đầu ra cho Telemetry, Prediction, Decision và Control Requests.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict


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


# ==============================================================================
# Dynamic Topology Schemas (Phase 2 - Section 5 API Contract)
# ==============================================================================

class ZoneInfo(BaseModel):
    """Thông tin phân vùng logic mạng."""
    id: str
    name: str
    order: int
    color: str
    description: Optional[str] = None


class TopologyNode(BaseModel):
    """Thông tin thiết bị mạng sau khi hợp nhất Ryu Discovery + Metadata."""
    id: str
    dpid: Optional[str] = None
    label: str
    sublabel: Optional[str] = ""
    type: str = "switch"  # host | switch | core | firewall | lb | server | wan
    zone: str = "UNASSIGNED"
    tier: Optional[int] = 1
    status: str = "online"
    ip: Optional[str] = None
    mac: Optional[str] = None
    load_percent: Optional[float] = 0.0
    is_unconfigured: bool = False
    warning_message: Optional[str] = None
    is_critical: Optional[bool] = False


class TopologyLink(BaseModel):
    """Thông tin liên kết đường truyền mạng."""
    id: str
    source: str
    target: str
    src_port: Optional[int] = None
    dst_port: Optional[int] = None
    capacity: str = "100M"
    delay: Optional[str] = "1ms"
    current_traffic_mbps: float = 0.0
    is_congested: bool = False
    is_bidirectional: bool = True
    discovery_status: str = "DISCOVERED"  # DISCOVERED | EXPECTED | DOWN | FALLBACK_DEFAULT
    is_unconfigured: bool = False
    warning_message: Optional[str] = None


class ActiveFlowPath(BaseModel):
    """Đường đi luồng lưu lượng hiện thời do AI Policy Engine điều phối."""
    flow_id: str
    source: str
    target: str
    links: List[Dict[str, str]]
    state: str = "NORMAL"
    highlight_color: str = "#3b82f6"


class TopologyResponse(BaseModel):
    """Payload đồ thị thống nhất trả về cho Frontend Web NOC (/api/network/topology)."""
    timestamp: float
    is_live_connected: bool
    is_stale: bool = False
    zones: List[ZoneInfo]
    warnings: List[str] = []
    nodes: List[TopologyNode]
    links: List[TopologyLink]
    active_flow_paths: List[ActiveFlowPath] = []
