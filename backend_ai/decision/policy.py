"""
Decision Engine: Autonomous Policy Evaluator
Logic ra quyết định điều phối tự trị dựa trên luật (Rule-based: if-else ngưỡng 85% băng thông) và kết quả dự đoán AI.
Đồng bộ 100% với thông số WAN trong network/config.py và topo_v1.py.
"""

import sys
import os
from typing import Dict, Any, Tuple

# Đảm bảo nhận diện thư mục gốc của project PBL4
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# Single Source of Truth: Bắt buộc import trực tiếp từ network.config, Fail-Fast nếu thiếu cấu hình
from network.config import (
    DEFAULT_LINK_BANDWIDTH_MBPS,
    SURGE_THRESHOLD_UTILIZATION,
    SURGE_TRIGGER_BW_MBPS,
    PRIMARY_PATH_PORT,
    BACKUP_PATH_PORT
)


class AutonomousPolicyEngine:
    """Khối ra quyết định điều phối lưu lượng mạng."""

    def __init__(
        self,
        capacity_mbps: float = DEFAULT_LINK_BANDWIDTH_MBPS,
        surge_threshold_ratio: float = SURGE_THRESHOLD_UTILIZATION,
        restore_ratio: float = 0.60
    ):
        self.capacity_mbps = capacity_mbps  # 50.0 Mbps (Tuyến chính WAN2 s16)
        self.surge_threshold_ratio = surge_threshold_ratio  # 0.85 (85%)
        self.surge_threshold_mbps = capacity_mbps * surge_threshold_ratio  # 42.5 Mbps
        self.restore_ratio = restore_ratio
        self.restore_threshold_mbps = capacity_mbps * restore_ratio  # 30.0 Mbps

    def set_threshold_ratio(self, ratio: float) -> None:
        """Cập nhật tỷ lệ ngưỡng kích hoạt trong runtime (Hot-Reloading)."""
        if 0.1 <= ratio <= 1.0:
            self.surge_threshold_ratio = float(ratio)
            self.surge_threshold_mbps = round(self.capacity_mbps * self.surge_threshold_ratio, 2)
            print(f"[PolicyEngine] Đã cập nhật ngưỡng kích hoạt: {self.surge_threshold_ratio * 100:.1f}% ({self.surge_threshold_mbps:.1f} Mbps)", flush=True)

    def evaluate(self, current_bw: float, predicted_bw: float, current_path: str = "PRIMARY") -> Tuple[str, Dict[str, Any]]:
        """
        Đánh giá ngưỡng tải và trả về hành động điều khiển:
        - "REROUTE": Nếu predicted_bw hoặc current_bw >= 42.5 Mbps (85% của tuyến 50M) và đang ở đường PRIMARY.
        - "RESTORE": Nếu băng thông giảm an toàn (< 30.0 Mbps) và đang ở đường BACKUP.
        - "NONE": Giữ nguyên trạng thái hiện tại.
        """
        max_bw = max(current_bw, predicted_bw)

        if max_bw >= self.surge_threshold_mbps and current_path == "PRIMARY":
            return "REROUTE", {
                "action": "REROUTE",
                "target_path": "BACKUP",
                "target_port": BACKUP_PATH_PORT,  # Cổng 4 (WAN3 s17 Backup)
                "reason": (
                    f"Dự báo băng thông ({max_bw:.1f} Mbps) vượt quá ngưỡng an toàn "
                    f"{int(self.surge_threshold_ratio * 100)}% ({self.surge_threshold_mbps:.1f} Mbps "
                    f"của tuyến chính 50M). Tự động nắn luồng sang BACKUP (Port {BACKUP_PATH_PORT})."
                )
            }

        if max_bw < self.restore_threshold_mbps and current_path == "BACKUP":
            return "RESTORE", {
                "action": "RESTORE",
                "target_path": "PRIMARY",
                "target_port": PRIMARY_PATH_PORT,  # Cổng 3 (WAN2 s16 Primary)
                "reason": (
                    f"Lưu lượng mạng đã hạ nhiệt an toàn ({max_bw:.1f} Mbps < {self.restore_threshold_mbps:.1f} Mbps). "
                    f"Khôi phục về tuyến chính PRIMARY (Port {PRIMARY_PATH_PORT})."
                )
            }

        return "NONE", {
            "action": "NONE",
            "target_path": current_path,
            "reason": f"Mạng hoạt động bình thường ({max_bw:.1f} Mbps / {self.capacity_mbps:.1f} Mbps)."
        }


policy_engine = AutonomousPolicyEngine()
