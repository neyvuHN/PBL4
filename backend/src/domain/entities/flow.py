"""
Core Domain Entity: Flow
Đại diện cho một luồng lưu lượng (flow) được nhận diện và giám sát trong mạng SDN.
"""

from dataclasses import dataclass
from typing import Optional
from ..value_objects.five_tuple import FiveTuple
from ..value_objects.qos_profile import QoSProfile


@dataclass
class FlowMetric:
    """Chỉ số đo lường lưu lượng tức thời của một Flow."""
    packet_count: int = 0
    byte_count: int = 0
    bandwidth_mbps: float = 0.0
    latency_ms: float = 0.0
    packet_loss_rate: float = 0.0
    timestamp: float = 0.0


@dataclass
class Flow:
    """Thực thể Flow trong mạng."""
    flow_id: str
    five_tuple: FiveTuple
    qos_profile: QoSProfile
    current_metrics: FlowMetric
    assigned_path: Optional[str] = None
