"""
Domain Port: ISdnDriver
Interface trừu tượng điều khiển hạ tầng mạng (Khối 3 -> Data Plane).
"""

from abc import ABC, abstractmethod
from typing import Dict, Any


class ISdnDriver(ABC):
    """Cổng giao tiếp đẩy luật OpenFlow / QoS xuống thiết bị mạng."""

    @abstractmethod
    def reroute_flow(self, dpid: str, match_fields: Dict[str, Any], new_out_port: int) -> bool:
        """Chuyển hướng luồng dữ liệu sang cổng/đường truyền mới (Auto-Reroute)."""
        pass

    @abstractmethod
    def apply_rate_limit(self, dpid: str, meter_id: int, rate_mbps: float) -> bool:
        """Cấu hình OpenFlow Meter Table để giới hạn tốc độ (Rate Limiting)."""
        pass

    @abstractmethod
    def apply_qos_queue(self, interface: str, class_id: str, bandwidth_mbps: float) -> bool:
        """Cấu hình hàng đợi Linux tc QoS."""
        pass
