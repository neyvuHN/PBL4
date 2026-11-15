"""
================================================================================
PBL4 - Baseline 0: Static Dijkstra (OSPF-like) SDN Controller
================================================================================
Bộ điều khiển đối chứng mạng truyền thống (Baseline 0):
1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app.py):
   - Tái sử dụng bảng ARP Proxy động, vị trí host, ma trận liên kết giữa các Switch.
   - Kế thừa bảng trọng số OSPF Cost tính động từ topology_metadata.json:
     Cost = Reference_BW (1000M) / Link_BW (Mbps).
     * WAN2 Primary (50M) -> Cost = 20 (Tuyến ngắn nhất được ưu tiên mặc định)
     * WAN1 (20M)        -> Cost = 50
     * WAN3 Backup (10M) -> Cost = 100
     * LAN / Core (1000M) -> Cost = 1
     * Access/DMZ (100M) -> Cost = 10
2. Định tuyến tĩnh Dijkstra (Single Shortest Path):
   - Luôn luôn định tuyến theo đường có tổng chi phí OSPF tĩnh nhỏ nhất.
   - Tuyệt đối KHÔNG can thiệp bẻ luồng khi mạng xảy ra quá tải hay nghẽn (No Adaptive TE).
3. Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
   - Triệt tiêu 100% hardcode DPID/port/link_costs (Principle VIII.1 & II).
   - Triệt tiêu 100% silent fallback / nuốt ngoại lệ (Principle VIII.2).
"""

import os
import sys
import heapq
from typing import List, Optional

# Đảm bảo đường dẫn gốc dự án luôn có trong sys.path khi chạy từ ryu-manager
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from controller.ryu_app import AutonomousSdnController


class Baseline0DijkstraController(AutonomousSdnController):
    """
    Controller đối chứng Baseline 0:
    Định tuyến tĩnh Dijkstra theo trọng số OSPF Cost tiêu chuẩn.
    Trọng số đường truyền được nạp tự động từ topology_metadata.json (Zero Hardcoding).
    """

    def __init__(self, *args, **kwargs):
        super(Baseline0DijkstraController, self).__init__(*args, **kwargs)
        print(
            f"[Baseline 0 Controller] Khởi tạo thành công! "
            f"Kế thừa {len(self.link_costs)} liên kết OSPF Cost tĩnh từ topology_metadata.json "
            f"(Reference BW: {self.reference_bandwidth_mbps} Mbps). "
            f"Chế độ tĩnh: Tuyệt đối không can thiệp bẻ tuyến khi xảy ra nghẽn."
        )

    def find_path(self, src_dpid: int, dst_dpid: int) -> Optional[List[int]]:
        """
        GHI ĐÈ (OVERRIDE) hàm find_path():
        Áp dụng thuật toán Dijkstra theo OSPF Cost tĩnh nạp từ metadata.
        Đường đi cố định luôn ưu tiên tuyến có chi phí nhỏ nhất (WAN2 - s16),
        không bao giờ chuyển tuyến hay bẻ luồng khi lưu lượng nghẽn.
        """
        if src_dpid == dst_dpid:
            return [src_dpid]

        # Priority Queue: (cumulative_cost, hop_count, current_node, path)
        pq = [(0, 0, src_dpid, [src_dpid])]
        best_cost = {src_dpid: 0}

        # Danh sách kề từ các link vật lý đang UP
        adj = {}
        for (u, v) in self.links:
            if u not in adj:
                adj[u] = []
            adj[u].append(v)

        while pq:
            cost, hops, curr, path = heapq.heappop(pq)

            if curr == dst_dpid:
                print(f"[Baseline 0 Static Dijkstra] Tuyến tĩnh s{src_dpid} -> s{dst_dpid}: {path} (Tổng Cost: {cost})")
                return path

            if cost > best_cost.get(curr, float('inf')):
                continue

            for neighbor in adj.get(curr, []):
                if (curr, neighbor) not in self.links:
                    continue

                if (curr, neighbor) not in self.link_costs:
                    err_msg = (
                        f"[Baseline 0 CRITICAL ERROR] Thiếu thông số OSPF Cost cho liên kết s{curr} <-> s{neighbor}! "
                        "Hệ thống từ chối fallback giá trị mặc định để tuân thủ Nguyên tắc VIII."
                    )
                    print(err_msg)
                    raise KeyError(err_msg)

                edge_cost = self.link_costs[(curr, neighbor)]
                new_cost = cost + edge_cost

                if new_cost < best_cost.get(neighbor, float('inf')):
                    best_cost[neighbor] = new_cost
                    heapq.heappush(pq, (new_cost, hops + 1, neighbor, path + [neighbor]))

        print(f"[Baseline 0 ERROR] Không tìm thấy tuyến đường giữa s{src_dpid} và s{dst_dpid}")
        return None


if __name__ == "__main__":
    print("[Baseline 0 Main] Chạy bộ điều khiển đối chứng qua lệnh:")
    print("ryu-manager controller/baseline_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
