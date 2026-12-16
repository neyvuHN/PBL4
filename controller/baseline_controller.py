"""
================================================================================
PBL4 - Baseline 0: Static Dijkstra (OSPF-like) SDN Controller
================================================================================
Bộ điều khiển đối chứng mạng truyền thống (Baseline 0):
1. Kế thừa trực tiếp từ AutonomousSdnController (controller/ryu_app.py).
2. Tái sử dụng bảng ARP Proxy động, vị trí host, ma trận liên kết giữa các Switch.
3. Sử dụng Strategy Pattern qua DijkstraRoutingStrategy (controller/routing/dijkstra.py).
   - Triệt tiêu 100% trùng lặp mã nguồn (Clean Architecture - DRY Principle).
   - Tuyệt đối KHÔNG can thiệp bẻ luồng khi mạng xảy ra quá tải hay nghẽn (No Adaptive TE).
4. Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
   - Triệt tiêu 100% hardcode DPID/port/link_costs (Principle VIII.1 & II).
   - Triệt tiêu 100% silent fallback / nuốt ngoại lệ (Principle VIII.2).
================================================================================
"""

import logging
from typing import List, Optional
from controller.ryu_app import AutonomousSdnController
from controller.routing.dijkstra import DijkstraRoutingStrategy

logger = logging.getLogger("Baseline0Controller")


class Baseline0DijkstraController(AutonomousSdnController):
    """
    Controller đối chứng Baseline 0:
    Định tuyến tĩnh Dijkstra theo trọng số OSPF Cost tiêu chuẩn.
    Ủy quyền tính toán trực tiếp cho DijkstraRoutingStrategy (Không lặp code).
    """

    def __init__(self, *args, **kwargs):
        # Thiết lập chiến lược Dijkstra tĩnh OSPF
        kwargs['routing_strategy'] = DijkstraRoutingStrategy()
        super(Baseline0DijkstraController, self).__init__(*args, **kwargs)
        logger.info(
            f"[Baseline 0 Controller] Khởi tạo thành công! "
            f"Kế thừa {len(self.link_costs)} liên kết OSPF Cost tĩnh từ topology_metadata.json "
            f"(Reference BW: {self.reference_bandwidth_mbps} Mbps). "
            f"Chế độ tĩnh: Tuyệt đối không can thiệp bẻ tuyến khi xảy ra nghẽn."
        )

    def find_path(self, src_dpid: int, dst_dpid: int) -> Optional[List[int]]:
        """
        Ủy quyền tìm đường trực tiếp cho DijkstraRoutingStrategy:
        Tìm đường đi ngắn nhất dựa trên tổng chi phí OSPF Cost tối ưu trên đồ thị mạng.
        """
        path = self.routing_strategy.calculate_path(src_dpid, dst_dpid, context=self)
        if path:
            # Tính tổng cost để log nhất quán (Fail-Fast nếu thiếu link cost theo Principle VIII.2 & X.3)
            total_cost = 0
            for i in range(len(path) - 1):
                link_pair = (path[i], path[i + 1])
                if link_pair not in self.link_costs:
                    raise KeyError(f"Thiếu link cost cho cặp nút {link_pair} trong link_costs (Principle VIII.2 & X.3)!")
                total_cost += self.link_costs[link_pair]
            logger.info(f"[Baseline 0 Static Dijkstra] Tuyến tĩnh s{src_dpid} -> s{dst_dpid}: {path} (Tổng Cost: {total_cost})")
        else:
            logger.error(f"[Baseline 0 ERROR] Không tìm thấy tuyến đường giữa s{src_dpid} và s{dst_dpid}")
        return path


if __name__ == "__main__":
    logger.info("[Baseline 0 Main] Chạy bộ điều khiển đối chứng qua lệnh:")
    logger.info("ryu-manager controller/baseline_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
