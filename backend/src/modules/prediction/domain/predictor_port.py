"""
Domain Port: ITrafficPredictor
Interface trừu tượng cho khối dự báo lưu lượng bằng AI (Khối 2).
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any


class ITrafficPredictor(ABC):
    """Cổng giao tiếp mô hình AI dự báo chuỗi thời gian."""

    @abstractmethod
    def predict_bandwidth(self, time_series_history: List[float], horizon_seconds: int = 5) -> float:
        """Dự báo nhu cầu băng thông ở thời điểm t + horizon_seconds."""
        pass

    @abstractmethod
    def evaluate_congestion_probability(self, predicted_bandwidth: float, threshold_mbps: float = 75.0) -> Dict[str, Any]:
        """Đánh giá xác suất nghẽn mạng dựa trên lưu lượng dự báo."""
        pass
