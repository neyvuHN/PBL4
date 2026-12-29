"""
Pydantic Schemas
Chuẩn hóa dữ liệu JSON đầu vào / đầu ra cho Telemetry, Prediction, Decision và Control Requests.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


class TelemetryData(BaseModel):
    """Schema dữ liệu đo đạc telemetry gửi từ SDN Controller hoặc Simulator (Zero Silent Fallback)."""
    dpid: Optional[str] = Field(default=None, description="Switch Datapath ID")
    bandwidth_mbps: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
    latency_ms: Optional[float] = Field(default=None, description="Độ trễ phản hồi đo đạc thực tế (ms)")
    packet_loss: Optional[float] = Field(default=None, description="Tỷ lệ mất gói đo đạc thực tế (0.0 - 1.0)")
    active_path_id: Optional[str] = Field(default=None, description="ID tuyến đường trung chuyển đang hoạt động")
    routing_state: Optional[str] = Field(default=None, description="Trạng thái định tuyến: 'DEFAULT' | 'STEERED' | 'IDLE'")
    active_flows: Optional[List[Dict[str, Any]]] = Field(default=None, description="Danh sách các luồng đang hoạt động danh định")
    down_links: Optional[List[List[str]]] = Field(default=None, description="Danh sách các liên kết bị ngắt kết nối vật lý (Link Down)")
    timestamp: Optional[float] = Field(default=None, description="Unix timestamp đo đạc")


class ControlRequest(BaseModel):
    """Schema tiếp nhận yêu cầu điều khiển thủ công từ Dashboard Web NOC."""
    action: Optional[str] = Field(None, description="Tên hành động (REROUTE / RESTORE / TOGGLE_SURGE / SET_THRESHOLD / SET_SCALING_COSTS)")
    target_path_id: Optional[str] = Field(None, description="ID tuyến đích muốn bẻ sang (vd: '15', '17', 's102')")
    value: Optional[bool] = Field(None, description="Giá trị bật/tắt (true/false)")
    mode: Optional[str] = Field(None, description="Chế độ vận hành (MANUAL / BASELINE_0 / BASELINE_LEAST_LOADED / BASELINE_1 / AUTO_AI_STEER / AUTO_AI_SCALE / AUTO_AI)")
    policy: Optional[str] = Field(None, description="Chính sách điều phối")
    surge_threshold_ratio: Optional[float] = Field(None, description="Tỷ lệ ngưỡng kích hoạt bẻ tuyến (0.1 - 1.0)")
    scaling_costs: Optional[Dict[str, float]] = Field(None, description="Bản đồ {path_id: scaling_cost_per_mbps} để cập nhật đơn giá mở rộng động")
    match_fields: Optional[Dict[str, Any]] = Field(None, description="5-tuple match fields tường minh cho nắn tuyến (Principle XI.3)")


class PathInfo(BaseModel):
    """Thông tin một tuyến đường trung chuyển được khám phá động từ đồ thị mạng (Zero Hardcoding)."""
    path_id: str = Field(..., description="ID định danh tuyến (vd: '16', '15', '17', 's101')")
    label: str = Field(..., description="Tên nhãn tuyến (vd: 'WAN2 (50 Mbps)', 'WAN1 (20 Mbps)')")
    sublabel: Optional[str] = Field(default="", description="Mô tả phụ của tuyến")
    capacity_mbps: float = Field(..., description="Băng thông thắt cổ chai danh định (Mbps)")
    base_delay_ms: float = Field(..., description="Độ trễ danh định cơ sở (ms)")
    ospf_cost: float = Field(..., description="Chi phí OSPF tĩnh chuẩn hóa")
    scaling_cost_per_mbps: Optional[float] = Field(default=None, description="Đơn giá mở rộng băng thông theo Mbps trên tuyến")
    scaling_tiers_mbps: List[float] = Field(default=[], description="Các bậc băng thông hỗ trợ mở rộng (Mbps)")


class PredictionResponse(BaseModel):
    """Schema phản hồi kết quả dự đoán lưu lượng mạng bằng AI (Zero Mock Confidence)."""
    current_bandwidth: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
    predicted_bandwidth: float = Field(..., description="Băng thông dự báo tương lai (Mbps)")
    confidence_score: Optional[float] = Field(default=None, description="Điểm tin cậy thuật toán (0.0 - 1.0), None khi chạy Heuristic")
    surge_risk: bool = Field(default=False, description="Cờ cảnh báo nguy cơ bùng phát lưu lượng vượt ngưỡng")
    horizon_seconds: int = Field(default=5, description="Khoảng thời gian dự báo (giây)")


class TopFlowInfo(BaseModel):
    """Schema thông tin luồng chiếm dụng băng thông (Top Heavy Flow - Zero Heuristic Defaults)."""
    flow_id: str = Field(..., description="Định danh luồng flow signature")
    dpid: str = Field(..., description="DPID của switch ghi nhận luồng")
    switch_name: str = Field(..., description="Tên định danh switch")
    src_ip: str = Field(..., description="Địa chỉ IP nguồn")
    dst_ip: str = Field(..., description="Địa chỉ IP đích")
    protocol: str = Field(..., description="Giao thức vận chuyển L4 (TCP | UDP | ICMP | IP)")
    dst_port: Optional[Any] = Field(default=None, description="Cổng đích L4 (None nếu ICMP/không có port)")
    in_port: Optional[Any] = Field(default=None, description="Cổng ingress switch")
    bandwidth_mbps: float = Field(default=0.0, description="Băng thông tức thời của luồng (Mbps)")
    packet_rate_pps: float = Field(default=0.0, description="Tốc độ gói tin (pps)")
    byte_count: int = Field(..., description="Tổng số byte tích lũy")
    packet_count: int = Field(..., description="Tổng số gói tin tích lũy")
    duration_sec: int = Field(..., description="Thời gian luồng tồn tại (giây)")
    priority: int = Field(..., description="Độ ưu tiên OpenFlow flow rule")
    actions: List[str] = Field(default=[], description="Danh sách actions chuyển tiếp của flow rule")


class ScaledPathDetail(BaseModel):
    """Thông tin mở rộng băng thông của một tuyến cụ thể trong chế độ Multi-WAN Scaling."""
    path_id: str = Field(..., description="ID tuyến đang mở rộng")
    baseline_capacity_mbps: float = Field(..., description="Dung lượng gốc trước khi mở rộng (Mbps)")
    effective_capacity_mbps: float = Field(..., description="Dung lượng hiệu lực sau mở rộng (Mbps)")
    scale_down_elapsed_sec: float = Field(default=0.0, description="Thời gian giữ tải thấp tích lũy (giây)")


class ScalingStateInfo(BaseModel):
    """Trạng thái chỉ đọc của Dynamic Bandwidth Scaling phát qua telemetry (FR-009)."""
    is_scaled: bool = Field(default=False, description="Đang có tuyến được mở rộng băng thông hay không")
    scaled_path_id: Optional[str] = Field(default=None, description="ID tuyến đang mở rộng băng thông")
    baseline_capacity_mbps: Optional[float] = Field(default=None, description="Dung lượng gốc trước khi mở rộng (Mbps)")
    effective_capacity_mbps: Optional[float] = Field(default=None, description="Dung lượng hiệu lực hiện tại sau mở rộng (Mbps)")
    scale_down_hold_sec: float = Field(default=0.0, description="Thời gian giữ an toàn trước khi hạ băng thông (giây)")
    scale_down_elapsed_sec: float = Field(default=0.0, description="Thời gian tích lũy lưu lượng < 60% dung lượng gốc (giây)")
    scaled_paths: List[ScaledPathDetail] = Field(default=[], description="Danh sách tất cả các tuyến đang mở rộng đồng thời")
    last_scaling_action: str = Field(default="NONE", description="Hành động scaling gần nhất: NONE | SCALE_UP | SCALE_DOWN | ERROR")
    last_scaling_path_id: Optional[str] = Field(default=None, description="ID tuyến vừa thực hiện hành động scaling gần nhất")
    last_scaling_reason: str = Field(default="", description="Lý do quyết định hoặc trạng thái scaling gần nhất")
    last_scaling_error: Optional[str] = Field(default=None, description="Thông báo lỗi thực thi tầng dữ liệu nếu có")


class NetworkStatusResponse(BaseModel):
    """Schema tổng hợp toàn bộ trạng thái hệ thống mạng và kết nối thực tế (Fail-Fast, Zero Silent Fallback)."""
    status: str = Field(..., description="Trạng thái tổng thể (online / controller_disconnected / waiting_controller)")
    is_controller_connected: bool = Field(..., description="Trạng thái kết nối trực tiếp tới Ryu Controller")
    active_switches: int = Field(..., description="Số lượng switch OpenFlow đang hoạt động")
    has_ai_checkpoint: bool = Field(..., description="Cờ trạng thái đã nạp mô hình AI PyTorch thật hay chạy Heuristic")
    forecast_horizon_seconds: Optional[int] = Field(default=None, description="Chân trời dự báo của mô hình AI đang nạp (giây)")
    current_bandwidth: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
    predicted_bandwidth: Optional[float] = Field(default=None, description="Băng thông AI dự báo (Mbps), None khi đang warm-up chưa đủ lookback")
    is_ai_warmup: bool = Field(default=False, description="True khi mô hình AI đang tích lũy chuỗi lịch sử chưa đủ lookback")
    ai_history_len: int = Field(default=0, description="Số mẫu quan sát hiện tại trong bộ đệm lịch sử AI")
    ai_lookback: Optional[int] = Field(default=None, description="Số mẫu lookback tối thiểu của mô hình AI đang nạp")
    latency_ms: Optional[float] = Field(default=None, description="Độ trễ RTT đường truyền (ms), None khi ngắt kết nối")
    packet_loss: Optional[float] = Field(default=None, description="Tỷ lệ rơi gói (0.0 - 100.0%), None khi ngắt kết nối")
    active_path_id: Optional[str] = Field(default=None, description="ID tuyến đường hoạt động động (vd: '16', '15', '17')")
    routing_state: str = Field(default="DEFAULT", description="Trạng thái định tuyến: 'DEFAULT' (tuyến chuẩn Dijkstra) | 'STEERED' (đang bẻ tuyến) | 'IDLE'")
    available_paths: List[PathInfo] = Field(default=[], description="Danh sách toàn bộ các tuyến trung chuyển khả dụng khám phá từ đồ thị")
    active_path_capacity_mbps: Optional[float] = Field(default=None, description="Dung lượng tuyến đang hoạt động danh định (Mbps)")
    mode: str = Field(..., description="Chế độ vận hành (AUTO_AI / MANUAL)")
    surge_active: bool = Field(default=False, description="Cờ trạng thái sinh tải đột biến")
    surge_threshold_ratio: float = Field(..., description="Tỷ lệ ngưỡng kích hoạt hiện tại")
    surge_threshold_mbps: float = Field(..., description="Ngưỡng băng thông kích hoạt hiện tại (Mbps)")
    top_flows: List[TopFlowInfo] = Field(default=[], description="Danh sách các luồng chiếm nhiều băng thông nhất")
    port_events: List[Dict[str, Any]] = Field(default=[], description="Danh sách các sự kiện cổng OpenFlow gần nhất")
    active_probe_links: Dict[str, Any] = Field(default={}, description="Báo cáo trạng thái Active Probing trên các link")
    scaling_state: ScalingStateInfo = Field(default_factory=ScalingStateInfo, description="Trạng thái chỉ đọc của Dynamic Bandwidth Scaling (FR-009)")
    telemetry_seq: int = Field(default=0, description="Bộ đếm chu kỳ đo telemetry thực tế tăng đơn điệu")
    snapshot_version: int = Field(default=0, description="Phiên bản snapshot nguyên tử (tăng khi đo mới hoặc cấu hình đổi)")
    measured_at: Optional[float] = Field(default=None, description="Thời điểm epoch (s) hoàn tất chu kỳ đo thực tế")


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
    """Thông tin thiết bị mạng sau khi hợp nhất Ryu Discovery + Metadata (SSOT)."""
    id: str = Field(..., description="ID định danh thiết bị")
    dpid: Optional[str] = Field(default=None, description="Datapath ID nếu là switch")
    label: str = Field(..., description="Tên nhãn hiển thị")
    sublabel: Optional[str] = Field(default="", description="Nhãn phụ")
    type: str = Field(..., description="Kiểu thiết bị từ SSOT metadata: host | switch | server | firewall | lb")
    zone: str = Field(..., description="Phân vùng mạng từ SSOT metadata")
    tier: Optional[int] = Field(default=None, description="Cấp phân tầng mạng")
    status: str = Field(..., description="Trạng thái thiết bị: online | offline | unconfigured")
    ip: Optional[str] = Field(default=None, description="Địa chỉ IP thiết bị")
    mac: Optional[str] = Field(default=None, description="Địa chỉ MAC thiết bị")
    load_percent: Optional[float] = Field(default=0.0, description="Tải tài nguyên (%)")
    is_unconfigured: bool = Field(default=False, description="Cờ cảnh báo thiết bị chưa cấu hình trong metadata")
    warning_message: Optional[str] = Field(default=None, description="Thông báo cảnh báo nếu có")
    is_critical: Optional[bool] = Field(default=False, description="Thiết bị hạ tầng trọng yếu")


class TopologyLink(BaseModel):
    """Thông tin liên kết đường truyền mạng (Khám phá thực tế + Metadata SSOT)."""
    id: str
    source: str
    target: str
    src_port: Optional[int] = None
    dst_port: Optional[int] = None
    capacity: str = Field(..., description="Dung lượng danh định link từ metadata (vd: '50M', '1G')")
    delay: Optional[str] = Field(default=None, description="Độ trễ danh định cơ sở link")
    current_traffic_mbps: float = 0.0
    rtt_ms: Optional[float] = None
    loss_pct: Optional[float] = None
    is_congested: bool = False
    is_bidirectional: bool = True
    discovery_status: str = "DISCOVERED"  # DISCOVERED | EXPECTED | DOWN | FALLBACK_DEFAULT
    is_unconfigured: bool = False
    warning_message: Optional[str] = None


class ActiveFlowPath(BaseModel):
    """Đường đi luồng lưu lượng hiện thời do AI Policy Engine điều phối (Zero Silent Fallback)."""
    flow_id: str = Field(..., description="Định danh luồng dữ liệu")
    source: str = Field(..., description="ID thiết bị nguồn")
    target: str = Field(..., description="ID thiết bị đích")
    links: List[Dict[str, str]] = Field(..., description="Danh sách các liên kết bước nhảy của luồng")
    routing_state: Optional[str] = Field(default=None, description="Trạng thái định tuyến: 'DEFAULT' | 'STEERED' | 'IDLE'")
    active_path_id: Optional[str] = Field(default=None, description="ID tuyến đường trung chuyển hoạt động")
    path_nodes: Optional[List[str]] = Field(default=None, description="Danh sách thứ tự các node mà luồng đi qua")
    state: Optional[str] = Field(default=None, description="Trạng thái hiển thị luồng: 'DEFAULT_PATH' | 'STEERED_PATH' | 'IDLE'")
    highlight_color: Optional[str] = Field(default=None, description="Mã màu tuyến lấy từ metadata zone")
    used_flow_rules: Optional[bool] = Field(default=True, description="Cờ xác nhận luồng chạy trên OpenFlow rule thực tế")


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


class ScenarioMetadata(BaseModel):
    """Thông tin kịch bản YAML được quét động từ thư mục scenarios/."""
    scenario_file: str
    scenario_name: str
    description: str
    seed: Optional[int] = None
    total_duration_sec: int
    events_count: int


class ScenarioRuntimeStatus(BaseModel):
    """Trạng thái thực thi trực tiếp từ ScenarioEngine trên Mininet."""
    running: bool
    state: str
    scenario_file: Optional[str] = None
    scenario_name: Optional[str] = None
    description: Optional[str] = None
    seed: Optional[int] = None
    elapsed_sec: int = 0
    total_duration_sec: int = 0
    last_error: Optional[str] = None


class ScenarioCatalogResponse(BaseModel):
    """Danh sách kịch bản và trạng thái kết nối Mininet Runner."""
    scenarios: List[ScenarioMetadata]
    runtime_status: Optional[ScenarioRuntimeStatus] = None
    runner_connected: bool
    runner_error: Optional[str] = None


class ScenarioRunRequest(BaseModel):
    """Yêu cầu chạy một kịch bản YAML trên Mininet."""
    scenario_file: str = Field(..., description="Tên file YAML trong thư mục scenarios/")
    seed: Optional[int] = Field(None, description="Ghi đè random seed (tùy chọn)")


class LinkStatusControlRequest(BaseModel):
    """Yêu cầu ngắt hoặc nối lại liên kết vật lý trên Mininet."""
    node1: str = Field(..., description="ID node đầu mút 1 (vd: 's12')")
    node2: str = Field(..., description="ID node đầu mút 2 (vd: 's16')")
    action: str = Field(..., description="Trạng thái mong muốn: 'down' hoặc 'up'")
