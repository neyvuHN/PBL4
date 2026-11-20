"""
Pydantic Schemas
Chuẩn hóa dữ liệu JSON đầu vào / đầu ra cho Telemetry, Prediction, Decision và Control Requests.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


class TelemetryData(BaseModel):
    """Schema dữ liệu đo đạc telemetry gửi từ SDN Controller hoặc Simulator."""
    dpid: str = Field(default="1", description="Switch Datapath ID")
    bandwidth_mbps: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
    latency_ms: float = Field(default=12.0, description="Độ trễ phản hồi (ms)")
    packet_loss: float = Field(default=0.01, description="Tỷ lệ mất gói (0.0 - 1.0)")
    active_path_id: Optional[str] = Field(default=None, description="ID tuyến đường trung chuyển đang hoạt động")
    routing_state: Optional[str] = Field(default=None, description="Trạng thái định tuyến: 'DEFAULT' | 'STEERED' | 'IDLE'")
    # WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_UI_COMPAT]
    # Trường này chỉ giữ tạm để phục vụ Dashboard Web NOC Frontend (Phase 5 sẽ xóa bỏ hoàn toàn).
    active_path: Optional[str] = Field(default="PRIMARY", description="Legacy UI compat: Tuyến đường đang dùng (PRIMARY/BACKUP)")
    active_flows: Optional[List[Dict[str, Any]]] = Field(default=None, description="Danh sách các luồng đang hoạt động danh định")
    down_links: Optional[List[List[str]]] = Field(default=None, description="Danh sách các liên kết bị ngắt kết nối vật lý (Link Down)")
    timestamp: Optional[float] = Field(default=None, description="Unix timestamp đo đạc")


class ControlRequest(BaseModel):
    """Schema tiếp nhận yêu cầu điều khiển thủ công từ Dashboard Web NOC."""
    action: Optional[str] = Field(None, description="Tên hành động (REROUTE / RESTORE / TOGGLE_SURGE / SET_THRESHOLD)")
    target_path_id: Optional[str] = Field(None, description="ID tuyến đích muốn bẻ sang (vd: '15', '17', 's102')")
    value: Optional[bool] = Field(None, description="Giá trị bật/tắt (true/false)")
    mode: Optional[str] = Field(None, description="Chế độ vận hành (AUTO_AI / MANUAL / BASELINE_0 / BASELINE_1)")
    policy: Optional[str] = Field(None, description="Chính sách điều phối")
    surge_threshold_ratio: Optional[float] = Field(None, description="Tỷ lệ ngưỡng kích hoạt bẻ tuyến (0.1 - 1.0)")


class PathInfo(BaseModel):
    """Thông tin một tuyến đường trung chuyển được khám phá động từ đồ thị mạng (Zero Hardcoding)."""
    path_id: str = Field(..., description="ID định danh tuyến (vd: '16', '15', '17', 's101')")
    label: str = Field(..., description="Tên nhãn tuyến (vd: 'WAN2 (50 Mbps)', 'WAN1 (20 Mbps)')")
    sublabel: Optional[str] = Field(default="", description="Mô tả phụ của tuyến")
    capacity_mbps: float = Field(..., description="Băng thông thắt cổ chai danh định (Mbps)")
    base_delay_ms: float = Field(..., description="Độ trễ danh định cơ sở (ms)")
    ospf_cost: float = Field(..., description="Chi phí OSPF tĩnh chuẩn hóa")


class PredictionResponse(BaseModel):
    """Schema phản hồi kết quả dự đoán lưu lượng mạng bằng AI."""
    current_bandwidth: float
    predicted_bandwidth: float
    confidence_score: float = 0.95
    surge_risk: bool = False
    horizon_seconds: int = 5


class TopFlowInfo(BaseModel):
    """Schema thông tin luồng chiếm dụng băng thông (Top Heavy Flow)."""
    flow_id: str
    dpid: str
    switch_name: str
    src_ip: str
    dst_ip: str
    protocol: str = "TCP"
    dst_port: Optional[Any] = 0
    in_port: Optional[Any] = 0
    bandwidth_mbps: float = 0.0
    packet_rate_pps: float = 0.0
    byte_count: int = 0
    packet_count: int = 0
    duration_sec: int = 0
    priority: int = 100
    actions: List[str] = []


class NetworkStatusResponse(BaseModel):
    """Schema tổng hợp toàn bộ trạng thái hệ thống mạng và kết nối thực tế (Fail-Fast, Zero Silent Fallback)."""
    status: str = Field(..., description="Trạng thái tổng thể (online / controller_disconnected / waiting_controller)")
    is_controller_connected: bool = Field(..., description="Trạng thái kết nối trực tiếp tới Ryu Controller")
    active_switches: int = Field(..., description="Số lượng switch OpenFlow đang hoạt động")
    has_ai_checkpoint: bool = Field(..., description="Cờ trạng thái đã nạp mô hình AI PyTorch thật hay chạy Heuristic")
    current_bandwidth: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
    predicted_bandwidth: float = Field(..., description="Băng thông AI dự báo T+5s (Mbps)")
    latency_ms: float = Field(..., description="Độ trễ RTT đường truyền (ms)")
    packet_loss: float = Field(..., description="Tỷ lệ rơi gói (0.0 - 100.0%)")
    active_path_id: Optional[str] = Field(default=None, description="ID tuyến đường hoạt động động (vd: '16', '15', '17')")
    routing_state: str = Field(default="DEFAULT", description="Trạng thái định tuyến: 'DEFAULT' (tuyến chuẩn Dijkstra) | 'STEERED' (đang bẻ tuyến) | 'IDLE'")
    available_paths: List[PathInfo] = Field(default=[], description="Danh sách toàn bộ các tuyến trung chuyển khả dụng khám phá từ đồ thị")
    # WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_UI_COMPAT]
    # Giữ tạm các trường cũ để tương thích với Dashboard Web NOC trước Phase 5 (sẽ xóa ở Phase 5).
    # Tuyệt đối không gán cứng default=50.0/10.0 (vi phạm Principle VIII).
    active_path: Optional[str] = Field(default="PRIMARY", description="Tuyến đường hiện tại (PRIMARY / BACKUP / path_id)")
    primary_capacity_mbps: Optional[float] = Field(default=None, description="Dung lượng tuyến chính danh định (Mbps) - legacy UI compat")
    backup_capacity_mbps: Optional[float] = Field(default=None, description="Dung lượng tuyến thay thế danh định (Mbps) - legacy UI compat")
    mode: str = Field(..., description="Chế độ vận hành (AUTO_AI / MANUAL)")
    surge_active: bool = Field(default=False, description="Cờ trạng thái sinh tải đột biến")
    surge_threshold_ratio: float = Field(..., description="Tỷ lệ ngưỡng kích hoạt hiện tại")
    surge_threshold_mbps: float = Field(..., description="Ngưỡng băng thông kích hoạt hiện tại (Mbps)")
    top_flows: List[TopFlowInfo] = Field(default=[], description="Danh sách các luồng chiếm nhiều băng thông nhất")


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
    rtt_ms: Optional[float] = None
    loss_pct: Optional[float] = None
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
    routing_state: Optional[str] = "DEFAULT"
    active_path_id: Optional[str] = None
    path_nodes: Optional[List[str]] = None
    state: str = "NORMAL"
    highlight_color: str = "#3b82f6"
    used_flow_rules: Optional[bool] = True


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


class PortStatusEvent(BaseModel):
    """Sự kiện thay đổi trạng thái cổng OFPT_PORT_STATUS (Bắt sự kiện đứt cáp / phục hồi)."""
    timestamp: float
    dpid: int
    port_no: int
    port_name: str
    reason: str
    status: str  # UP | DOWN
    link_down: bool


class LinkProbeMetric(BaseModel):
    """Chỉ số RTT và Loss đo được từ Active Probing trên từng liên kết."""
    src_dpid: int
    dst_dpid: int
    sent: int
    recv: int
    last_rtt_ms: float
    avg_rtt_ms: float
    loss_pct: float
    last_update: float


class ActiveProbeReport(BaseModel):
    """Báo cáo toàn diện từ Active Probing Engine."""
    timestamp: float
    total_probed_links: int
    links: Dict[str, LinkProbeMetric]
