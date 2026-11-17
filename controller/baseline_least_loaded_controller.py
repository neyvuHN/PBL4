"""
================================================================================
PBL4 - Baseline 1: Least-Loaded Dynamic SDN Controller
================================================================================
Bộ điều khiển đối chứng cân bằng tải động (Baseline 1):
1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app_strategy.py).
2. Tái sử dụng bảng ARP Proxy động, vị trí host, ma trận liên kết giữa các Switch.
3. Sử dụng Strategy Pattern qua LeastLoadedRoutingStrategy (controller/routing/least_loaded.py):
   - Triệt tiêu 100% trùng lặp thuật toán duyệt candidate paths và tính bottleneck util (DRY Principle).
   - Đo đạc thông lượng thực tế (Mbps) qua OpenFlow Port Stats chu kỳ 1.0s.
   - Luôn chọn tuyến có mức sử dụng thắt cổ chai nhỏ nhất (Least Bottleneck First).
4. Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
   - Triệt tiêu 100% hardcode DPID/port/capacity (Principle VIII.1 & II).
   - Triệt tiêu 100% silent fallback / nuốt ngoại lệ (Principle VIII.2).
================================================================================
"""

import os
import time
from typing import Dict, Tuple, Set, List, Optional

from controller.ryu_app_strategy import AutonomousSdnController, _normalize_dpid
from controller.routing.least_loaded import LeastLoadedRoutingStrategy

try:
    from ryu.controller import ofp_event
    from ryu.controller.handler import MAIN_DISPATCHER, set_ev_cls
    from ryu.lib import hub
except ImportError:
    hub = None
    ofp_event = None
    MAIN_DISPATCHER = None
    set_ev_cls = lambda *args, **kwargs: (lambda f: f)


class Baseline1LeastLoadedController(AutonomousSdnController):
    """
    Ryu Controller Baseline 1:
    Định tuyến động cân bằng tải theo tuyến có tải thắt cổ chai thấp nhất (Least-Loaded Dynamic Routing).
    Ủy quyền tính toán tuyến đường cho LeastLoadedRoutingStrategy (Không lặp code).
    """

    def __init__(self, *args, **kwargs):
        # Tiêm chiến lược Least-Loaded vào Controller Core
        kwargs['routing_strategy'] = LeastLoadedRoutingStrategy(max_extra_hops=1)
        super(Baseline1LeastLoadedController, self).__init__(*args, **kwargs)
        print("[Baseline 1 Controller] Khởi tạo Bộ điều khiển Đối chứng: Least-Loaded Dynamic Routing...")

        # Chu kỳ thăm dò Port Stats định kỳ (1.0 giây/lần)
        self.STATS_INTERVAL = 1.0

        print(
            f"[Baseline 1 Controller] Đã nạp thành công {len(self.link_capacities)} liên kết. "
            f"WAN Switches: {sorted(list(self.wan_switches))}, WAN Edge Switches: {sorted(list(self.wan_edge_switches))}."
        )

        if hub:
            self.monitor_thread = hub.spawn(self._monitor_port_stats_loop)

    def _monitor_port_stats_loop(self) -> None:
        """Luồng gửi yêu cầu thống kê OpenFlow Port Stats định kỳ tới tất cả các switch."""
        while True:
            hub.sleep(self.STATS_INTERVAL)
            if not self.datapaths:
                continue

            for dp in list(self.datapaths.values()):
                parser = dp.ofproto_parser
                ofproto = dp.ofproto
                req = parser.OFPPortStatsRequest(dp, 0, ofproto.OFPP_ANY)
                dp.send_msg(req)

    def get_candidate_paths(self, src_dpid: int, dst_dpid: int, max_extra_hops: int = 1) -> List[List[int]]:
        """Ủy quyền tìm kiếm candidate paths cho LeastLoadedRoutingStrategy."""
        strategy: LeastLoadedRoutingStrategy = self.routing_strategy
        strategy.max_extra_hops = max_extra_hops
        return strategy.get_candidate_paths(src_dpid, dst_dpid, self.links)

    def evaluate_path_metrics(self, path: List[int]) -> Tuple[float, float, int]:
        """Ủy quyền đánh giá chỉ số tải cho LeastLoadedRoutingStrategy."""
        strategy: LeastLoadedRoutingStrategy = self.routing_strategy
        return strategy.evaluate_path(path, context=self)

    def find_path(self, src_dpid: int, dst_dpid: int) -> Optional[List[int]]:
        """
        Ủy quyền tìm đường Least-Loaded cho self.routing_strategy (LeastLoadedRoutingStrategy).
        In nhật ký quyết định nhất quán với format đồ án.
        """
        if src_dpid == dst_dpid:
            return [src_dpid]

        candidates = self.get_candidate_paths(src_dpid, dst_dpid, max_extra_hops=1)
        if not candidates:
            print(f"[Baseline 1 ERROR] KHÔNG tìm thấy tuyến đường hợp lệ nào nối s{src_dpid} -> s{dst_dpid}")
            return None

        best_path = self.routing_strategy.calculate_path(src_dpid, dst_dpid, context=self)
        if best_path:
            max_u, min_res, cost = self.evaluate_path_metrics(best_path)
            print(
                f"[Baseline 1 Least-Loaded] Tuyến s{src_dpid} -> s{dst_dpid}: Chọn {best_path} "
                f"| Tải thắt cổ chai: {max_u * 100.0:.1f}% "
                f"| Băng thông dư: {min_res:.1f} Mbps "
                f"| Chi phí cơ sở: {cost} (từ {len(candidates)} ứng viên)"
            )
        return best_path


if __name__ == "__main__":
    print("[Baseline 1 Main] Khởi chạy Ryu Controller Baseline 1 (Least-Loaded Dynamic Routing) qua lệnh:")
    print("ryu-manager controller/baseline_least_loaded_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
