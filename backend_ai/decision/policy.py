"""
Decision Engine: Autonomous Policy Evaluator
Logic ra quyết định điều phối tự trị dựa trên luật (Rule-based: if-else ngưỡng 85% băng thông) và kết quả dự đoán AI.
Đồng bộ 100% với thông số WAN trong network/config.py và topo_v1.py.
Bộ ra quyết định điều phối đa mục tiêu (Multi-Objective AI Decision Engine) hoàn toàn động:
- Triệt tiêu 100% định kiến nhị phân PRIMARY / BACKUP theo Nguyên tắc XI.
- Tự động đánh giá chất lượng đường truyền đa ứng viên (Candidate Paths) theo hàm chi phí đa mục tiêu:
    Cost(p) = alpha * U_p + beta * D'_p + gamma * L_p
  Trong đó:
    U_p: Tải thắt cổ chai dự kiến (Throughput Utilization)
    D'_p: Độ trễ chuẩn hóa danh định (Normalized Delay)
    L_p: Tỷ lệ rơi gói (Packet Loss Rate)
- Tự động bẻ tuyến (REROUTE) sang tuyến có Cost nhỏ nhất khi tải vượt ngưỡng.
- Tự động phục hồi (RESTORE) về tuyến mặc định Dijkstra (default_path_id) khi tải hạ nhiệt an toàn.
"""

import sys
import os
from typing import Dict, Any, Tuple, List, Optional

# Đảm bảo nhận diện thư mục gốc của project PBL4
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend_ai.services.topology_service import topology_service


class AutonomousPolicyEngine:
    """Khối ra quyết định điều phối lưu lượng mạng đa mục tiêu, độc lập cấu trúc topology."""

    def __init__(
        self,
        capacity_mbps: Optional[float] = None,
        surge_threshold_ratio: Optional[float] = None,
        restore_ratio: Optional[float] = None,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2
    ):
        if surge_threshold_ratio is not None:
            self.surge_threshold_ratio = float(surge_threshold_ratio)
        else:
            policy_cfg = getattr(topology_service, "metadata", {}).get("policy_thresholds", {})
            if "congestion_ratio" not in policy_cfg:
                raise KeyError("[PolicyEngine ERROR] Thiếu 'congestion_ratio' trong 'policy_thresholds' của metadata! (Principle X)")
            self.surge_threshold_ratio = float(policy_cfg["congestion_ratio"])

        if restore_ratio is not None:
            self.restore_ratio = float(restore_ratio)
        else:
            policy_cfg = getattr(topology_service, "metadata", {}).get("policy_thresholds", {})
            if "restore_ratio" not in policy_cfg:
                raise KeyError("[PolicyEngine ERROR] Thiếu 'restore_ratio' trong 'policy_thresholds' của metadata! (Principle X)")
            self.restore_ratio = float(policy_cfg["restore_ratio"])
        self.capacity_mbps = float(capacity_mbps) if capacity_mbps is not None else None
        self.surge_threshold_mbps = (
            round(self.capacity_mbps * self.surge_threshold_ratio, 2) if self.capacity_mbps else 0.0
        )
        self.restore_threshold_mbps = (
            round(self.capacity_mbps * self.restore_ratio, 2) if self.capacity_mbps else 0.0
        )
        
        # Trọng số hàm chi phí đa mục tiêu: Cost(p) = alpha*U + beta*D + gamma*L
        # Tự động chuẩn hóa tổng trọng số về 1.0 nếu caller truyền giá trị tùy biến
        total_w = alpha + beta + gamma
        if total_w > 0:
            self.alpha = alpha / total_w
            self.beta = beta / total_w
            self.gamma = gamma / total_w
        else:
            self.alpha, self.beta, self.gamma = 0.5, 0.3, 0.2

    def set_threshold_ratio(self, ratio: float) -> None:
        """Cập nhật tỷ lệ ngưỡng kích hoạt trong runtime (Hot-Reloading)."""
        if 0.1 <= ratio <= 1.0:
            self.surge_threshold_ratio = float(ratio)
            if self.capacity_mbps is not None:
                self.surge_threshold_mbps = round(self.capacity_mbps * self.surge_threshold_ratio, 2)
            print(f"[PolicyEngine] Đã cập nhật ngưỡng kích hoạt: {self.surge_threshold_ratio * 100:.1f}%", flush=True)

    def calculate_path_cost(
        self,
        candidate: Dict[str, Any],
        traffic_demand_mbps: float,
        live_metrics: Optional[Dict[str, Any]] = None
    ) -> float:
        """
        Tính toán hàm chi phí tổng hợp đa mục tiêu (Multi-Objective Cost):
        Cost(p) = alpha * U_p + beta * D'_p + gamma * L_p
        """
        cap = float(candidate.get("capacity_mbps", 1.0))
        if cap <= 0:
            return 9999.0

        # 1. Thành phần tải U_p (Utilization ước tính khi dồn luồng sang tuyến này)
        utilization = min(1.0, max(0.0, traffic_demand_mbps / cap))

        # 2. Thành phần trễ chuẩn hóa D'_p (quy đổi về thang [0, 1] trên mốc 100ms)
        base_delay = float(candidate.get("base_delay_ms", 0.0))
        norm_delay = min(1.0, base_delay / 100.0)

        # 3. Thành phần mất gói L_p (từ live probe telemetry nếu có)
        path_id = str(candidate.get("path_id", ""))
        loss_pct = 0.0
        if live_metrics and path_id in live_metrics:
            loss_pct = float(live_metrics[path_id].get("loss_pct", 0.0))
        norm_loss = min(1.0, loss_pct / 100.0)

        cost = (self.alpha * utilization) + (self.beta * norm_delay) + (self.gamma * norm_loss)
        return round(cost, 4)

    def evaluate(
        self,
        current_bw: float,
        predicted_bw: float,
        active_path_id: Optional[str] = None,
        candidate_paths: Optional[List[Dict[str, Any]]] = None,
        default_path_id: Optional[str] = None,
        live_metrics: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Đánh giá ngưỡng tải và chọn tuyến điều khiển tối ưu:
        - "REROUTE": Nếu predicted_bw hoặc current_bw >= ngưỡng kích hoạt của tuyến hiện tại.
          Tự động chấm điểm toàn bộ candidate_paths và chọn tuyến thay thế có Cost(p) nhỏ nhất.
        - "RESTORE": Nếu băng thông giảm an toàn dưới ngưỡng phục hồi và đang không ở tuyến mặc định.
          Tự động đưa luồng trở về tuyến mặc định (default_path_id).
        - "NONE": Giữ nguyên trạng thái hiện tại.
        """
        # 1. Khám phá danh sách các tuyến khả dụng từ TopologyService nếu chưa được truyền vào
        if candidate_paths is None or default_path_id is None:
            try:
                transit_discovery = topology_service.discover_transit_paths()
                candidate_paths = candidate_paths or transit_discovery.get("sorted_paths", [])
                default_path_id = default_path_id or str(transit_discovery.get("default_path_id", ""))
            except Exception as e:
                print(f"[PolicyEngine WARNING] Không thể nạp transit paths từ topology_service: {e}", flush=True)
                candidate_paths = candidate_paths or []
                default_path_id = default_path_id or "DEFAULT"

        # 2. Định danh tuyến hiện tại (active_path_id)
        curr_path = str(active_path_id or default_path_id).strip()

        # 3. Xác định dung lượng của tuyến hiện tại để tính ngưỡng động
        curr_obj = next((p for p in candidate_paths if str(p.get("path_id")) == curr_path), None)
        if curr_obj and "capacity_mbps" in curr_obj:
            active_capacity = float(curr_obj["capacity_mbps"])
        elif self.capacity_mbps is not None:
            active_capacity = float(self.capacity_mbps)
        elif candidate_paths and "capacity_mbps" in candidate_paths[0]:
            active_capacity = float(candidate_paths[0]["capacity_mbps"])
        else:
            raise KeyError(
                f"[PolicyEngine ERROR] Tuyến '{curr_path}' không tồn tại hoặc thiếu 'capacity_mbps' trên đồ thị mạng! "
                f"Fail-Fast theo Principle VIII & X."
            )
        
        surge_trigger_bw = round(active_capacity * self.surge_threshold_ratio, 2)
        restore_trigger_bw = round(active_capacity * self.restore_ratio, 2)

        max_bw = max(current_bw, predicted_bw)

        # 4. KỊCH BẢN REROUTE: Tải vượt ngưỡng kích hoạt
        if max_bw >= surge_trigger_bw:
            # Lọc bỏ tuyến đang nghẽn ra khỏi tập ứng viên
            alt_candidates = [
                p for p in candidate_paths
                if str(p.get("path_id")) != curr_path and float(p.get("capacity_mbps", 0)) > 0
            ]

            if not alt_candidates:
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": curr_path,
                    "target_path": curr_path,
                    "reason": (
                        f"Tải cao ({max_bw:.1f} Mbps >= {surge_trigger_bw:.1f} Mbps) nhưng "
                        f"không có tuyến ứng viên thay thế nào khả dụng trên đồ thị."
                    )
                }

            # Chấm điểm toàn bộ các tuyến thay thế theo hàm Cost đa mục tiêu
            scored_candidates = []
            for cand in alt_candidates:
                cost_val = self.calculate_path_cost(cand, max_bw, live_metrics)
                scored_candidates.append({
                    "candidate": cand,
                    "cost": cost_val,
                    "capacity_mbps": float(cand.get("capacity_mbps", 0)),
                    "path_id": str(cand.get("path_id"))
                })

            # Sắp xếp theo: 1. Cost nhỏ nhất -> 2. Capacity lớn nhất -> 3. Path ID tất định
            scored_candidates.sort(key=lambda x: (x["cost"], -x["capacity_mbps"], x["path_id"]))
            best_candidate = scored_candidates[0]["candidate"]
            best_path_id = str(best_candidate.get("path_id"))
            best_cost = scored_candidates[0]["cost"]

            return "REROUTE", {
                "action": "REROUTE",
                "target_path_id": best_path_id,
                "target_capacity_mbps": float(best_candidate.get("capacity_mbps", 0)),
                "cost": best_cost,
                "reason": (
                    f"Lưu lượng dự báo ({max_bw:.1f} Mbps) vượt quá ngưỡng an toàn "
                    f"{int(self.surge_threshold_ratio * 100)}% ({surge_trigger_bw:.1f} Mbps của tuyến {curr_path}). "
                    f"Tự động nắn luồng sang tuyến tối ưu {best_path_id} (Cost={best_cost:.3f}, "
                    f"Cap={best_candidate.get('capacity_mbps')}M, Delay={best_candidate.get('base_delay_ms')}ms)."
                )
            }

        # 5. KỊCH BẢN RESTORE: Lưu lượng hạ nhiệt an toàn và đang ở tuyến bị bẻ (khác default_path_id)
        if max_bw < restore_trigger_bw and default_path_id and curr_path != str(default_path_id):
            return "RESTORE", {
                "action": "RESTORE",
                "target_path_id": str(default_path_id),
                "reason": (
                    f"Lưu lượng mạng đã hạ nhiệt an toàn ({max_bw:.1f} Mbps < {restore_trigger_bw:.1f} Mbps). "
                    f"Tự động khôi phục về tuyến mặc định {default_path_id} (OSPF Shortest Path)."
                )
            }

        # 6. KỊCH BẢN NONE: Hoạt động bình thường
        return "NONE", {
            "action": "NONE",
            "target_path_id": curr_path,
            "reason": f"Mạng hoạt động bình thường trên tuyến {curr_path} ({max_bw:.1f} Mbps / {active_capacity:.1f} Mbps)."
        }


policy_engine = AutonomousPolicyEngine()

