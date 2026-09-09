"""
Domain Port: IMetricsRepository
Interface trừu tượng lưu trữ và truy xuất chuỗi thời gian (K - Knowledge Base).
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any


class IMetricsRepository(ABC):
    """Cổng lưu trữ dữ liệu chuỗi thời gian."""

    @abstractmethod
    def save_metric_point(self, timestamp: float, bandwidth_mbps: float, latency_ms: float, loss_rate: float) -> None:
        """Lưu một điểm dữ liệu đo đạc."""
        pass

    @abstractmethod
    def get_recent_history(self, limit: int = 30) -> List[Dict[str, Any]]:
        """Lấy danh sách các điểm dữ liệu gần nhất để phục vụ AI dự đoán."""
        pass
