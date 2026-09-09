"""
MAPE-K Phase: [P - PLAN]
Use Case: AllocateResourcesUseCase
Quyết định hành động phân bổ tài nguyên dựa trên State Space: S = [Trạng thái hiện tại + Dự báo tương lai].
Sử dụng DQN Agent hoặc Hàm Utility (Hard QoS vs Best Effort).
"""

from typing import Dict, Any


class AllocateResourcesUseCase:
    """Use Case lập kế hoạch điều phối tài nguyên (Planning)."""

    def __init__(self):
        pass

    def execute(self, state_space: Dict[str, Any]) -> Dict[str, Any]:
        """
        Input: State Space S gồm (current_load, predicted_bandwidth, link_capacities, active_path).
        Output: Action A (ví dụ: 'REROUTE_TO_BACKUP', 'RATE_LIMIT_BEST_EFFORT', 'NORMAL').
        """
        predicted_bw = state_space.get("predicted_bandwidth", 0.0)
        current_path = state_space.get("active_path", "PRIMARY")

        action = "NORMAL"
        target_path = current_path
        reason = "Lưu lượng trong giới hạn an toàn."

        if predicted_bw > 75.0 and current_path == "PRIMARY":
            action = "REROUTE"
            target_path = "BACKUP"
            reason = f"AI phát hiện nguy cơ nghẽn mạng ({predicted_bw:.1f} Mbps > 75 Mbps). Bẻ luồng sang đường dự phòng."
        elif predicted_bw <= 50.0 and current_path == "BACKUP":
            action = "RESTORE"
            target_path = "PRIMARY"
            reason = f"Lưu lượng đã hạ nhiệt ({predicted_bw:.1f} Mbps <= 50 Mbps). Khôi phục tuyến chính."

        return {
            "action": action,
            "target_path": target_path,
            "reason": reason
        }
