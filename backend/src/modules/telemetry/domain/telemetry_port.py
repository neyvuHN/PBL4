"""
Domain Port: ITelemetryCollector
Interface trừu tượng cho khối thu thập dữ liệu lưu lượng mạng (Khối 1).
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List
from ...orchestration.domain.entities.flow import FlowMetric


class ITelemetryCollector(ABC):
    """Cổng giao tiếp thu thập telemetry từ mạng."""

    @abstractmethod
    def fetch_switch_stats(self, dpid: str) -> Dict[str, Any]:
        """Lấy số liệu thống kê port/flow thô từ switch."""
        pass

    @abstractmethod
    def calculate_window_metrics(self, window_seconds: float) -> List[FlowMetric]:
        """Tính toán các chỉ số trong cửa sổ thời gian trượt."""
        pass
