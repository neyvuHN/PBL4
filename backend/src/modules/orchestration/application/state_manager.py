"""
MAPE-K Component: [K - KNOWLEDGE]
Service: StateManager
Quản trị toàn bộ không gian trạng thái (State Space) của mạng SDN và lịch sử lưu lượng.
"""

from typing import Dict, Any, List


class StateManager:
    """Kho tri thức và trạng thái tập trung của hệ thống tự trị."""

    def __init__(self):
        self.active_path: str = "PRIMARY"
        self.control_mode: str = "AUTO_AI"  # 'AUTO_AI' | 'MANUAL'
        self.current_bandwidth: float = 24.5
        self.predicted_bandwidth: float = 26.0
        self.latency_ms: float = 12.0
        self.packet_loss: float = 0.05
        self.bandwidth_history: List[float] = [20.0, 22.0, 25.0, 24.5]
        self.logs: List[Dict[str, Any]] = []

    def get_state_space(self) -> Dict[str, Any]:
        """Trả về State Space S cho thuật toán Plan (DQN/Utility)."""
        return {
            "current_bandwidth": self.current_bandwidth,
            "predicted_bandwidth": self.predicted_bandwidth,
            "latency_ms": self.latency_ms,
            "packet_loss": self.packet_loss,
            "active_path": self.active_path,
            "control_mode": self.control_mode
        }

    def add_log(self, log_type: str, message: str) -> None:
        """Ghi nhận nhật ký sự kiện hệ thống."""
        import time
        self.logs.append({
            "timestamp": time.time(),
            "type": log_type,
            "message": message
        })
        if len(self.logs) > 100:
            self.logs.pop(0)
