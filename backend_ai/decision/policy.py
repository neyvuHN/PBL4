"""
Decision Engine: Autonomous Policy Evaluator
Logic ra quyết định điều phối tự trị dựa trên luật (Rule-based: if-else ngưỡng 85% băng thông) và kết quả dự đoán AI.
"""

from typing import Dict, Any, Tuple


class AutonomousPolicyEngine:
    """Khối ra quyết định điều phối lưu lượng mạng."""

    def __init__(self, capacity_mbps: float = 100.0, surge_threshold_ratio: float = 0.85):
        self.capacity_mbps = capacity_mbps
        self.surge_threshold_ratio = surge_threshold_ratio
        self.surge_threshold_mbps = capacity_mbps * surge_threshold_ratio  # 85 Mbps

    def evaluate(self, current_bw: float, predicted_bw: float, current_path: str = "PRIMARY") -> Tuple[str, Dict[str, Any]]:
        """
        Đánh giá ngưỡng tải và trả về hành động điều khiển:
        - "REROUTE": Nếu predicted_bw hoặc current_bw >= 85 Mbps và đang ở đường PRIMARY.
        - "RESTORE": Nếu băng thông giảm an toàn (< 50 Mbps) và đang ở đường BACKUP.
        - "NONE": Giữ nguyên trạng thái hiện tại.
        """
        max_bw = max(current_bw, predicted_bw)

        if max_bw >= self.surge_threshold_mbps and current_path == "PRIMARY":
            return "REROUTE", {
                "action": "REROUTE",
                "target_path": "BACKUP",
                "target_port": 3,
                "reason": f"Dự báo băng thông ({max_bw} Mbps) vượt quá ngưỡng an toàn 85% ({self.surge_threshold_mbps} Mbps)."
            }

        if max_bw < 50.0 and current_path == "BACKUP":
            return "RESTORE", {
                "action": "RESTORE",
                "target_path": "PRIMARY",
                "target_port": 2,
                "reason": f"Lưu lượng mạng đã hạ nhiệt ({max_bw} Mbps). Khôi phục về tuyến chính PRIMARY."
            }

        return "NONE", {
            "action": "NONE",
            "target_path": current_path,
            "reason": "Mạng hoạt động bình thường trong giới hạn cho phép."
        }


policy_engine = AutonomousPolicyEngine()
