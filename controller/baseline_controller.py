"""
================================================================================
PBL4 - Baseline 0: Static Dijkstra (OSPF-like) SDN Controller
================================================================================
Bộ điều khiển đối chứng mạng truyền thống (Baseline 0):
1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app.py):
   - Tái sử dụng 100% bảng self.ip_to_mac, self.host_locations, self.links.
   - Tái sử dụng toàn bộ ARP Proxy, Strict Packet Filtering và OpenFlow Event Handlers.
2. Ghi đè (Override) hàm find_path():
   - Áp dụng giải thuật Dijkstra theo chi phí OSPF Cost tĩnh (WAN2 Cost=2, WAN1 Cost=5, WAN3 Cost=10, LAN Cost=1).
   - Tuyệt đối không can thiệp bẻ luồng khi mạng xảy ra quá tải hay nghẽn.
"""

import heapq
from controller.ryu_app import AutonomousSdnController


class Baseline0DijkstraController(AutonomousSdnController):
    """
    Controller đối chứng Baseline 0:
    Kế thừa toàn bộ hạ tầng mạng từ ryu_app.py,
    chỉ thay thế hàm tìm đường find_path() bằng giải thuật Dijkstra OSPF Cost tĩnh.
    """

    def __init__(self, *args, **kwargs):
        super(Baseline0DijkstraController, self).__init__(*args, **kwargs)
        print("[Baseline 0 Controller] Đã kế thừa thành công Topology & ARP Proxy từ ryu_app.py!")

        # Khởi tạo bảng chi phí tĩnh OSPF Cost (Cost = 100 / Capacity_Mbps):
        # - WAN2 Primary (50M) -> Cost = 2 (Tuyến ngắn nhất được ưu tiên mặc định)
        # - WAN1 (20M) -> Cost = 5
        # - WAN3 Backup (10M) -> Cost = 10 (Chi phí cao nhất, không được chọn khi mạng bình thường)
        # - LAN / Core nội bộ (100M) -> Cost = 1
        self.link_costs = {}
        for (u, v) in self.links:
            if (u in (12, 14) and v == 16) or (u == 16 and v in (12, 14, 7, 8)):
                self.link_costs[(u, v)] = 2
            elif (u in (12, 14) and v == 15) or (u == 15 and v in (12, 14, 7, 8)):
                self.link_costs[(u, v)] = 5
            elif (u in (12, 14) and v == 17) or (u == 17 and v in (12, 14, 7, 8)):
                self.link_costs[(u, v)] = 10
            else:
                self.link_costs[(u, v)] = 1

    def find_path(self, src_dpid, dst_dpid):
        """
        GHI ĐÈ (OVERRIDE) hàm tìm đường find_path():
        Áp dụng thuật toán Dijkstra theo OSPF Cost tĩnh thay vì BFS thông thường.
        Đường đi cố định luôn ưu tiên WAN2 (s16), không bao giờ bẻ tuyến khi xảy ra nghẽn.
        """
        if src_dpid == dst_dpid:
            return [src_dpid]

        distances = {src_dpid: 0}
        pq = [(0, src_dpid, [src_dpid])]
        visited = set()

        while pq:
            cost, u, path = heapq.heappop(pq)
            if u in visited:
                continue
            visited.add(u)

            if u == dst_dpid:
                return path

            for (curr, nxt), out_p in self.links.items():
                if curr == u and nxt not in visited:
                    edge_cost = self.link_costs.get((u, nxt), 1)
                    new_dist = cost + edge_cost
                    if new_dist < distances.get(nxt, float('inf')):
                        distances[nxt] = new_dist
                        heapq.heappush(pq, (new_dist, nxt, path + [nxt]))

        return None


if __name__ == "__main__":
    print("[Baseline 0 Main] Chạy bộ điều khiển đối chứng qua lệnh:")
    print("ryu-manager controller/baseline_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
