"""
================================================================================
Dijkstra Static OSPF Routing Strategy (Baseline 0)
================================================================================
Chiến lược định tuyến tĩnh Dijkstra dựa trên chi phí OSPF Cost:
- Cost = Reference_BW (1000M) / Link_BW (Mbps).
- Không thích ứng với tải hay nghẽn (Zero Adaptive Traffic Engineering).
- Phù hợp làm baseline truyền thống (Baseline 0).
Tìm đường đi tối ưu nhất giữa 2 switch qua giải thuật Dijkstra có trọng số băng thông.
        Trọng số link: Cost = Ref_BW (1000M) / Link_BW.
        - WAN2 (s16 - 50M) có Cost = 20 (Được ưu tiên chọn làm Tuyến chính Primary Path B)
        - WAN1 (s15 - 20M) có Cost = 50 (Tuyến phụ Path A)
        - WAN3 (s17 - 10M) có Cost = 100 (Tuyến dự phòng Backup Path)
        Triệt tiêu 100% hiện tượng chọn nhầm WAN1 do BFS unweighted.
"""

import heapq
from typing import List, Optional, Any
from controller.routing.base import BaseRoutingStrategy


class DijkstraRoutingStrategy(BaseRoutingStrategy):
    """Chiến lược Dijkstra tĩnh OSPF tiêu chuẩn."""

    @property
    def name(self) -> str:
        return "Static Dijkstra (OSPF Cost)"

    def calculate_path(self, src_dpid: int, dst_dpid: int, context: Any) -> Optional[List[int]]:
        if src_dpid == dst_dpid:
            return [src_dpid]

        links = getattr(context, "links", {})
        link_costs = getattr(context, "link_costs", {})

        pq = [(0, 0, src_dpid, [src_dpid])]
        best_cost = {src_dpid: 0}

        adj = {}
        for (u, v) in links:
            if u not in adj:
                adj[u] = []
            adj[u].append(v)

        while pq:
            cost, hops, curr, path = heapq.heappop(pq)

            if curr == dst_dpid:
                return path

            if cost > best_cost.get(curr, float('inf')):
                continue

            for neighbor in adj.get(curr, []):
                if (curr, neighbor) not in links:
                    continue

                if (curr, neighbor) not in link_costs:
                    err_msg = (
                        f"[DijkstraStrategy CRITICAL ERROR] Thiếu thông số OSPF Cost cho link s{curr} <-> s{neighbor}! "
                        "Hệ thống từ chối fallback để tuân thủ Nguyên tắc VIII."
                    )
                    raise KeyError(err_msg)

                edge_cost = link_costs[(curr, neighbor)]
                new_cost = cost + edge_cost

                if new_cost < best_cost.get(neighbor, float('inf')):
                    best_cost[neighbor] = new_cost
                    heapq.heappush(pq, (new_cost, hops + 1, neighbor, path + [neighbor]))

        return None
