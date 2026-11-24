"""
================================================================================
PBL4 - Baseline 2 / Proposed: Cost-Based Dynamic Traffic Orchestration SDN Controller
================================================================================
Bộ điều khiển đề xuất điều phối lưu lượng đa mục tiêu (Cost-Based Dynamic Routing):
1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app.py).
2. Tái sử dụng bảng ARP Proxy động, vị trí host, ma trận liên kết, dung lượng và độ trễ từ SSOT metadata.
3. Sử dụng Strategy Pattern qua CostBasedRoutingStrategy (controller/routing/cost_based.py):
   - Triệt tiêu 100% trùng lặp thuật toán duyệt candidate paths (DRY Principle).
   - Hàm chi phí toàn diện: Cost(p) = alpha * U_p + beta * D_p + gamma * L_p
     + U_p: Tải thắt cổ chai lớn nhất trên tuyến (chuẩn hóa 0.0 -> 1.0)
     + D_p: Tổng trễ tích lũy trên tuyến (chuẩn hóa ms)
     + L_p: Tỷ lệ mất gói tích lũy trên tuyến (1 - prod(1 - loss))
   - Tiếp nhận số liệu telemetry thực tế từ ControllerMonitor / OpenFlow Stats qua port_bandwidth_map và port_loss_map.
4. Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
   - Triệt tiêu 100% hardcode DPID/port/link attributes (Principle VIII.1 & II).
   - Triệt tiêu 100% silent fallback / nuốt ngoại lệ (Principle VIII.2).
   - Triệt tiêu hoàn toàn mock data và giả định nhãn topology (Principle VIII & XI).
================================================================================
"""

import logging
from typing import Dict, Tuple, List, Optional, Any

from controller.routing.cost_based import CostBasedRoutingStrategy
from controller.ryu_app import AutonomousSdnController

logger = logging.getLogger("BaselineCostBasedController")


class BaselineCostBasedController(AutonomousSdnController):
    """
    Ryu Controller Baseline 2 / Proposed:
    Định tuyến động đa mục tiêu tối ưu hóa hàm chi phí Cost(p) = alpha*U + beta*D + gamma*L.
    Ủy quyền tính toán tuyến đường cho CostBasedRoutingStrategy (Không lặp code).
    """

    def __init__(
        self,
        *args,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2,
        max_extra_hops: int = 1,
        ref_max_delay_ms: Optional[float] = None,
        **kwargs
    ):
        # Tiêm chiến lược Cost-Based vào Controller Core
        self.strategy_instance = CostBasedRoutingStrategy(
            alpha=alpha,
            beta=beta,
            gamma=gamma,
            max_extra_hops=max_extra_hops,
            ref_max_delay_ms=ref_max_delay_ms
        )
        kwargs['routing_strategy'] = self.strategy_instance
        super(BaselineCostBasedController, self).__init__(*args, **kwargs)
        self.logger.info(
            f"[Baseline Cost-Based Controller] Khởi tạo Bộ điều khiển Đề xuất: Cost-Based Dynamic Routing "
            f"(alpha={self.strategy_instance.alpha:.2f}, beta={self.strategy_instance.beta:.2f}, "
            f"gamma={self.strategy_instance.gamma:.2f}, max_extra_hops={max_extra_hops})..."
        )

        # Bảng theo dõi số đo thực tế từ Telemetry Layer (Zero Mock Data)
        self.port_bandwidth_map: Dict[Any, float] = {}
        self.port_loss_map: Dict[Any, float] = {}

    def get_candidate_paths(self, src_dpid: int, dst_dpid: int, max_extra_hops: int = 1) -> List[List[int]]:
        """Ủy quyền tìm kiếm candidate paths cho CostBasedRoutingStrategy."""
        strategy: CostBasedRoutingStrategy = self.routing_strategy
        strategy.max_extra_hops = max_extra_hops
        return strategy.get_candidate_paths(src_dpid, dst_dpid, self.links)

    def evaluate_path_metrics(self, path: List[int], ref_delay: Optional[float] = None) -> Tuple[float, float, float, float]:
        """
        Ủy quyền đánh giá các chỉ số (Cost, Util, Delay, Loss) cho CostBasedRoutingStrategy.
        Returns: Tuple[total_cost, max_util, total_delay_ms, accumulated_loss]
        """
        strategy: CostBasedRoutingStrategy = self.routing_strategy
        return strategy.evaluate_path(path, context=self, ref_delay=ref_delay)

    def find_path(self, src_dpid: int, dst_dpid: int) -> Optional[List[int]]:
        """
        Ủy quyền tìm đường tối ưu chi phí cho self.routing_strategy (CostBasedRoutingStrategy).
        In nhật ký quyết định nhất quán với format đồ án.
        """
        if src_dpid == dst_dpid:
            return [src_dpid]

        best_path = self.routing_strategy.calculate_path(src_dpid, dst_dpid, context=self)
        if best_path:
            cost, u_p, d_p, l_p = self.evaluate_path_metrics(best_path)
            candidates = self.get_candidate_paths(src_dpid, dst_dpid, max_extra_hops=self.strategy_instance.max_extra_hops)
            self.logger.info(
                f"[Proposed Cost-Based] Tuyến s{src_dpid} -> s{dst_dpid}: Chọn {best_path} "
                f"| Cost: {cost:.4f} "
                f"| Tải thắt cổ chai: {u_p * 100.0:.1f}% "
                f"| Trễ: {d_p:.1f}ms "
                f"| Mất gói: {l_p * 100.0:.2f}% "
                f"(từ {len(candidates)} ứng viên)"
            )
        else:
            self.logger.error(f"[Proposed Cost-Based ERROR] Không tìm thấy tuyến đường giữa s{src_dpid} và s{dst_dpid}")
        return best_path


if __name__ == "__main__":
    logger.info("[Baseline Cost-Based Main] Khởi chạy Ryu Controller Cost-Based qua lệnh:")
    logger.info("ryu-manager controller/baseline_cost_based_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
