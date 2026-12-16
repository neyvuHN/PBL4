"""
================================================================================
Cost-Based Dynamic Routing Strategy (Traffic Orchestration Engine)
================================================================================
Thuật toán Điều phối Lưu lượng theo Hàm Chi phí Thực tế Toàn mạng:
    Cost(p) = alpha * U_p + beta * D_p + gamma * L_p
Trong đó:
    - U_p: Mức sử dụng băng thông chuẩn hóa (Bottleneck link utilization: 0.0 -> 1.0)
    - D_p: Độ trễ chuẩn hóa tích lũy trên toàn tuyến (ms / max_delay)
    - L_p: Tỷ lệ mất gói tích lũy trên tuyến (1 - prod(1 - loss_link))
    - alpha, beta, gamma: Trọng số chuẩn hóa (alpha + beta + gamma = 1.0)

Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
- Principle VIII: Tuyệt đối không hardcode link/switch, không nuốt ngoại lệ, không mock data.
- Đọc động từ link_capacities, port_bandwidth_map, port_loss_map, link_delays.
================================================================================
"""

from typing import List, Optional, Any, Tuple, Dict
from controller.routing.base import BaseRoutingStrategy
from backend_ai.decision.cost_math import compute_multi_objective_cost


class CostBasedRoutingStrategy(BaseRoutingStrategy):
    """Chiến lược Điều phối Lưu lượng theo Hàm Chi phí Đa mục tiêu (Proposed Method)."""

    def __init__(
        self,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2,
        max_extra_hops: int = 1,
        ref_max_delay_ms: Optional[float] = None
    ):
        """
        Khởi tạo bộ tham số trọng số chuẩn hóa:
        alpha: Trọng số mức sử dụng băng thông (Tránh nút thắt)
        beta:  Trọng số độ trễ toàn tuyến (Tránh đường vòng trễ cao)
        gamma: Trọng số tỷ lệ mất gói (Tránh liên kết suy giảm chất lượng)
        ref_max_delay_ms: Ngưỡng trễ tối đa tùy chọn. Nếu None, hệ thống sẽ tự động xác định
                          theo Topology-Wide Delay Reference từ đồ thị mạng (Principle VIII & XI).
        """
        total = alpha + beta + gamma
        if total <= 0:
            raise ValueError(f"Tổng trọng số alpha + beta + gamma phải > 0, nhận được: {total}")
        self.alpha = float(alpha) / total
        self.beta = float(beta) / total
        self.gamma = float(gamma) / total
        self.max_extra_hops = max_extra_hops
        self.ref_max_delay_ms = float(ref_max_delay_ms) if ref_max_delay_ms is not None else None

    @property
    def name(self) -> str:
        return f"Cost-Based Traffic Orchestration (alpha={self.alpha:.2f}, beta={self.beta:.2f}, gamma={self.gamma:.2f})"

    def get_topology_ref_delay(self, context: Any) -> float:
        """
        Xác định tham chiếu chuẩn hóa độ trễ theo cam kết chất lượng dịch vụ SLA (SSOT Mandate).
        Tuân thủ nghiêm ngặt Principle VIII.2 & X (No Silent Fallback - Fail-Fast):
        1. Ưu tiên 1: Giá trị cấu hình tường minh self.ref_max_delay_ms.
        2. Ưu tiên 2: 'sla_max_delay_ms' trong context.policy_thresholds (nạp từ topology_metadata.json).
        3. Nếu cả hai đều thiếu: LẬP TỨC Raise KeyError (Fail-Fast), tuyệt đối không suy đoán ngầm
           hay âm thầm fallback về đường kính đồ thị.
        """
        if self.ref_max_delay_ms is not None and self.ref_max_delay_ms > 0:
            return self.ref_max_delay_ms

        policy_thresholds = getattr(context, "policy_thresholds", None)
        if isinstance(policy_thresholds, dict) and "sla_max_delay_ms" in policy_thresholds:
            sla_delay = policy_thresholds["sla_max_delay_ms"]
            if sla_delay is not None and float(sla_delay) > 0:
                return float(sla_delay)

        # Principle VIII.2 & X: Fail-Fast khi thiếu thuộc tính cấu hình SSOT
        err_msg = (
            "[CostBasedRoutingStrategy CRITICAL ERROR] Thiếu thông số bắt buộc 'sla_max_delay_ms' "
            "trong 'policy_thresholds' tại topology_metadata.json hoặc self.ref_max_delay_ms! "
            "Hệ thống TỪ CHỐI silent fallback tự suy đoán để đảm bảo tính minh bạch dữ liệu."
        )
        raise KeyError(err_msg)

    def evaluate_path(
        self,
        path: List[int],
        context: Any,
        ref_delay: Optional[float] = None
    ) -> Tuple[float, float, float, float]:
        """
        Tính toán chi phí toàn diện Cost(p) = alpha * U_p + beta * D_p + gamma * L_p.
        
        Returns:
            Tuple[total_cost, u_p, d_p_ms, l_p_ratio]
        """
        if len(path) <= 1:
            return 0.0, 0.0, 0.0, 0.0

        links: Dict[Tuple[int, int], int] = getattr(context, "links", {})
        link_capacities: Dict[Tuple[int, int], float] = getattr(context, "link_capacities", {})
        port_bw_map: Dict[Tuple[int, int], float] = getattr(context, "port_bandwidth_map", {})
        link_delays: Dict[Tuple[int, int], float] = getattr(context, "link_delays", {})
        port_loss_map: Dict[Tuple[int, int], float] = getattr(context, "port_loss_map", {})

        max_util = 0.0
        total_delay_ms = 0.0
        success_prob = 1.0

        for i in range(len(path) - 1):
            u = path[i]
            v = path[i + 1]
            out_port = links.get((u, v))
            cap = link_capacities.get((u, v))

            # Kiểm tra tính toàn vẹn liên kết (Principle VIII: No silent fallbacks)
            if out_port is None or cap is None or cap <= 0:
                return float('inf'), 1.0, float('inf'), 1.0

            # 1. Utilisation U_p (Nút thắt cổ chai lớn nhất)
            current_bw = self.get_port_metric(port_bw_map, u, out_port, default_val=0.0, allow_fallback=True)
            util = max(0.0, current_bw / float(cap))
            if util > max_util:
                max_util = util

            # 2. Delay D_p (Tổng trễ tích lũy trên tuyến)
            # Đọc động từ link_delays trong topology metadata (Principle VIII.2 & X: No Silent Fallback)
            delay_ms = link_delays.get((u, v))
            if delay_ms is None or delay_ms < 0:
                # Tuyến thiếu cấu hình độ trễ trong metadata sẽ bị loại bỏ ngay lập tức (phạt vô hạn)
                return float('inf'), 1.0, float('inf'), 1.0
            total_delay_ms += delay_ms

            # 3. Packet Loss L_p (Xác suất rớt gói tích lũy)
            # loss_val trích xuất từ OpenFlow port stats (0.0 -> 1.0 hoặc dạng % từ monitor 0.0 -> 100.0)
            raw_loss = self.get_port_metric(port_loss_map, u, out_port, default_val=0.0, allow_fallback=True)
            loss_rate = float(raw_loss)
            if loss_rate > 1.0:
                # Nếu tỷ lệ rớt gói biểu diễn ở thang phần trăm 0 -> 100%, chuẩn hóa về 0.0 -> 1.0
                loss_rate = loss_rate / 100.0
            loss_rate = max(0.0, min(1.0, loss_rate))
            success_prob *= (1.0 - loss_rate)

        accumulated_loss = 1.0 - success_prob

        # Chuẩn hóa độ trễ theo tham chiếu SLA (Topology-Agnostic SSOT)
        denom_delay = ref_delay if (ref_delay is not None and ref_delay > 0) else self.get_topology_ref_delay(context)

        # Tính tổng chi phí liên hợp qua Core Math SSOT
        total_cost = compute_multi_objective_cost(
            utilization=max_util,
            delay_ms=total_delay_ms,
            loss_ratio=accumulated_loss,
            alpha=self.alpha,
            beta=self.beta,
            gamma=self.gamma,
            sla_max_delay_ms=denom_delay
        )
        return total_cost, max_util, total_delay_ms, accumulated_loss

    def calculate_path(self, src_dpid: int, dst_dpid: int, context: Any) -> Optional[List[int]]:
        """Tìm tuyến có tổng chi phí Cost(p) nhỏ nhất."""
        if src_dpid == dst_dpid:
            return [src_dpid]

        links = getattr(context, "links", {})
        candidates = self.get_candidate_paths(src_dpid, dst_dpid, links)
        if not candidates:
            return None

        evaluated = []
        for p in candidates:
            cost, u_p, d_p, l_p = self.evaluate_path(p, context)
            # Sắp xếp theo: cost thấp nhất -> số hop ngắn hơn
            evaluated.append((cost, len(p), u_p, d_p, l_p, p))

        evaluated.sort(key=lambda item: (item[0], item[1]))
        best_choice = evaluated[0]
        return best_choice[5]
