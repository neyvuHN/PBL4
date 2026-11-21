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

from collections import deque
from typing import List, Optional, Any, Tuple, Dict
from controller.routing.base import BaseRoutingStrategy


class CostBasedRoutingStrategy(BaseRoutingStrategy):
    """Chiến lược Điều phối Lưu lượng theo Hàm Chi phí Đa mục tiêu (Proposed Method)."""

    def __init__(
        self,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2,
        max_extra_hops: int = 1,
        ref_max_delay_ms: float = 50.0
    ):
        """
        Khởi tạo bộ tham số trọng số chuẩn hóa:
        alpha: Trọng số mức sử dụng băng thông (Tránh nút thắt)
        beta:  Trọng số độ trễ toàn tuyến (Tránh đường vòng trễ cao)
        gamma: Trọng số tỷ lệ mất gói (Tránh liên kết suy giảm chất lượng)
        """
        total = alpha + beta + gamma
        if total <= 0:
            raise ValueError(f"Tổng trọng số alpha + beta + gamma phải > 0, nhận được: {total}")
        self.alpha = float(alpha) / total
        self.beta = float(beta) / total
        self.gamma = float(gamma) / total
        self.max_extra_hops = max_extra_hops
        self.ref_max_delay_ms = max(1.0, float(ref_max_delay_ms))

    @property
    def name(self) -> str:
        return f"Cost-Based Traffic Orchestration (alpha={self.alpha:.2f}, beta={self.beta:.2f}, gamma={self.gamma:.2f})"

    def get_candidate_paths(self, src_dpid: int, dst_dpid: int, links: dict) -> List[List[int]]:
        """Tìm kiếm toàn bộ các đường đi loop-free trong phạm vi (shortest + max_extra_hops)."""
        if src_dpid == dst_dpid:
            return [[src_dpid]]

        adj = {}
        for (u, v) in links.keys():
            if u not in adj:
                adj[u] = []
            adj[u].append(v)

        queue = deque([[src_dpid]])
        shortest_len = None
        candidates = []

        while queue:
            path = queue.popleft()
            curr = path[-1]

            if shortest_len is not None and len(path) > shortest_len + self.max_extra_hops:
                continue

            if curr == dst_dpid:
                if shortest_len is None:
                    shortest_len = len(path)
                candidates.append(path)
                continue

            for nxt in adj.get(curr, []):
                if nxt not in path:
                    queue.append(path + [nxt])

        return candidates

    def evaluate_path(self, path: List[int], context: Any) -> Tuple[float, float, float, float]:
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
            current_bw = port_bw_map.get((u, out_port), 0.0)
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
            # loss_rate trích xuất từ OpenFlow port stats (tx_dropped / tx_packets)
            loss_rate = port_loss_map.get((u, out_port), 0.0)
            loss_rate = max(0.0, min(1.0, loss_rate))
            success_prob *= (1.0 - loss_rate)

        accumulated_loss = 1.0 - success_prob

        # Chuẩn hóa các đại lượng về miền [0.0, 1.0]
        # Băng thông U_p: nếu vượt 100%, util > 1.0 sẽ bị phạt chi phí rất cao
        norm_u = max_util
        # Độ trễ D_p: chuẩn hóa theo ref_max_delay_ms
        norm_d = total_delay_ms / self.ref_max_delay_ms
        # Tỷ lệ rớt gói L_p: đã nằm trong [0.0, 1.0]
        norm_l = accumulated_loss

        total_cost = (self.alpha * norm_u) + (self.beta * norm_d) + (self.gamma * norm_l)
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
