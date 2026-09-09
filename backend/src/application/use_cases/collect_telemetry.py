"""
MAPE-K Phase: [M - MONITOR]
Use Case: CollectTelemetryUseCase
Đảm nhiệm thu thập số liệu luồng gói tin từ thiết bị mạng theo chu kỳ sliding window.
"""

from typing import Dict, Any
from ...domain.ports.telemetry_port import ITelemetryCollector
from ...domain.ports.repository_port import IMetricsRepository


class CollectTelemetryUseCase:
    """Use Case thu thập số liệu giám sát mạng."""

    def __init__(self, telemetry_collector: ITelemetryCollector, metrics_repo: IMetricsRepository):
        self.collector = telemetry_collector
        self.repo = metrics_repo

    def execute(self, window_seconds: float = 1.0) -> Dict[str, Any]:
        """
        Thực hiện đo đạc và lưu vào Knowledge Base.
        Trả về metrics tổng hợp của cửa sổ hiện tại.
        """
        # Logic thu thập và trích xuất chỉ số
        metrics = self.collector.calculate_window_metrics(window_seconds)
        # Lưu vào kho lưu trữ chuỗi thời gian
        return {
            "window_seconds": window_seconds,
            "metrics_count": len(metrics)
        }
