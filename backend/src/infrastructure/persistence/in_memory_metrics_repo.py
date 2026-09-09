"""
Infrastructure Adapter: InMemoryMetricsRepository
Hiện thực IMetricsRepository bằng cấu trúc mảng trượt (Ring Buffer) trong RAM.
"""

from typing import List, Dict, Any
from ...domain.ports.repository_port import IMetricsRepository


class InMemoryMetricsRepository(IMetricsRepository):
    """Lưu trữ chuỗi thời gian telemetry trong bộ nhớ tạm."""

    def __init__(self, capacity: int = 100):
        self.capacity = capacity
        self.buffer: List[Dict[str, Any]] = []

    def save_metric_point(self, timestamp: float, bandwidth_mbps: float, latency_ms: float, loss_rate: float) -> None:
        point = {
            "timestamp": timestamp,
            "bandwidth_mbps": bandwidth_mbps,
            "latency_ms": latency_ms,
            "loss_rate": loss_rate
        }
        self.buffer.append(point)
        if len(self.buffer) > self.capacity:
            self.buffer.pop(0)

    def get_recent_history(self, limit: int = 30) -> List[Dict[str, Any]]:
        return self.buffer[-limit:]
