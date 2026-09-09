"""
Value Object: QoSProfile
Định nghĩa các lớp chất lượng dịch vụ cho từng loại luồng mạng.
"""

from enum import Enum


class QoSType(str, Enum):
    HARD_QOS = "HARD_QOS"          # Nhạy cảm độ trễ (VoIP, Video Streaming) -> Ưu tiên cao
    BEST_EFFORT = "BEST_EFFORT"    # Co giãn (File download, Web browsing) -> Có thể giới hạn tốc độ


class QoSProfile:
    """Hồ sơ QoS của luồng mạng."""
    def __init__(self, qos_type: QoSType = QoSType.BEST_EFFORT, min_bandwidth_mbps: float = 5.0, max_latency_ms: float = 50.0):
        self.qos_type = qos_type
        self.min_bandwidth_mbps = min_bandwidth_mbps
        self.max_latency_ms = max_latency_ms
