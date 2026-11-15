"""
================================================================================
Least-Loaded Dynamic Routing Strategy (Baseline 1)
================================================================================
Chiến lược định tuyến động theo tải thấp nhất (Least-Loaded / Least Bottleneck First):
- Đo đạc thông lượng thực tế (Mbps) qua OpenFlow Port Stats.
- Đánh giá tất cả các ứng viên loop-free và chọn tuyến có độ nghẽn thắt cổ chai nhỏ nhất (min max Util).
- Khi hòa nhau, chọn tuyến có băng thông còn trống lớn nhất (max residual BW).
"""

from collections import deque
from typing import List, Optional, Any, Tuple
from controller.routing.base import BaseRoutingStrategy


class LeastLoadedRoutingStrategy(BaseRoutingStrategy):
    """Chiến lược định tuyến động theo tải thắt cổ chai thấp nhất."""

    def __init__(self, max_extra_hops: int = 1):
        self.max_extra_hops = max_extra_hops

    @property
    def name(self) -> str:
        return "Least-Loaded Dynamic Routing"

    def get_candidate_paths(self, src_dpid: int, dst_dpid: int, links: dict) -> List[List[int]]:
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

    def evaluate_path(self, path: List[int], context: Any) -> Tuple[float, float, int]:
        if len(path) <= 1:
            return 0.0, float('inf'), 0

        links = getattr(context, "links", {})
        link_capacities = getattr(context, "link_capacities", {})
        port_bw_map = getattr(context, "port_bandwidth_map", {})
        link_costs = getattr(context, "link_costs", {})

        max_util = 0.0
        min_residual = float('inf')
        total_cost = 0

        for i in range(len(path) - 1):
            u = path[i]
            v = path[i + 1]
            out_port = links.get((u, v))
            cap = link_capacities.get((u, v))

            if out_port is None or cap is None or cap <= 0:
                return float('inf'), 0.0, float('inf')

            current_bw = port_bw_map.get((u, out_port), 0.0)
            util = current_bw / float(cap)
            residual = max(0.0, float(cap) - current_bw)

            if util > max_util:
                max_util = util
            if residual < min_residual:
                min_residual = residual

            total_cost += link_costs.get((u, v), 1)

        return max_util, min_residual, total_cost

    def calculate_path(self, src_dpid: int, dst_dpid: int, context: Any) -> Optional[List[int]]:
        if src_dpid == dst_dpid:
            return [src_dpid]

        links = getattr(context, "links", {})
        candidates = self.get_candidate_paths(src_dpid, dst_dpid, links)
        if not candidates:
            return None

        evaluated = []
        for p in candidates:
            max_u, min_res, cost = self.evaluate_path(p, context)
            evaluated.append((max_u, -min_res, cost, len(p), p))

        evaluated.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        return evaluated[0][4]
