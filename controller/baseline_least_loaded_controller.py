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
import json
import time
from typing import Dict, Tuple, Set, List, Optional

from controller.routing.least_loaded import LeastLoadedRoutingStrategy
from controller.ryu_app import AutonomousSdnController, _normalize_dpid
from ryu.controller import ofp_event
from ryu.controller.handler import MAIN_DISPATCHER, set_ev_cls
from ryu.lib import hub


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

        # Bảng dung lượng thiết kế của từng liên kết: {(u, v): capacity_mbps}
        self.link_capacities: Dict[Tuple[int, int], float] = {}

        # Tập hợp các switch thuộc vùng WAN và switch biên nối với WAN (tự động khám phá)
        self.wan_switches: Set[int] = set()
        self.wan_edge_switches: Set[int] = set()

        # Bảng theo dõi số đo Port Stats thực tế từ OpenFlow Switch (Zero Mock Data)
        self.port_stats_history: Dict[Tuple[int, int], Tuple[int, int, float]] = {}
        self.port_bandwidth_map: Dict[Tuple[int, int], float] = {}

        # Nạp dung lượng liên kết và vùng WAN từ topology_metadata.json (Zero Hardcoding)
        self._load_capacities_and_wan_topology()

        # Chu kỳ thăm dò Port Stats định kỳ (1.0 giây/lần)
        self.STATS_INTERVAL = 1.0

        if hub:
            self.monitor_thread = hub.spawn(self._monitor_port_stats_loop)

    def _load_capacities_and_wan_topology(self) -> None:
        """
        Tự động nạp thông số dung lượng link và phát hiện các switch WAN từ topology_metadata.json.
        Triệt tiêu hoàn toàn hardcode DPID/port/capacity theo Nguyên tắc VIII.1 & II.
        Fail-Fast nếu thiếu dữ liệu, không sử dụng silent fallback (Nguyên tắc VIII.2).
        """
        metadata = None
        candidates = [
            os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "backend_ai", "config", "topology_metadata.json")),
            os.path.normpath(os.path.join(os.getcwd(), "backend_ai", "config", "topology_metadata.json")),
            os.path.normpath(os.path.join(os.path.dirname(__file__), "topology_metadata.json"))
        ]
        loaded_path = None
        for p in candidates:
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        metadata = json.load(f)
                    loaded_path = p
                    break
                except Exception as e:
                    print(f"[Baseline 1 ERROR] Lỗi phân tích cú pháp tệp JSON tại {p}: {e}")

        if not metadata or not loaded_path:
            err_msg = (
                "[Baseline 1 CRITICAL ERROR] KHÔNG tìm thấy tệp cấu hình topology_metadata.json! "
                f"Đã quét các đường dẫn: {candidates}. "
                "Hệ thống TỪ CHỐI silent fallback để đảm bảo tính minh bạch dữ liệu."
            )
            print(err_msg)
            raise FileNotFoundError(err_msg)

        # 1. Phát hiện switch WAN từ danh sách devices
        devices = metadata.get("devices", {})
        for dev_k, dev_v in devices.items():
            zone = str(dev_v.get("zone", "")).upper()
            dev_type = str(dev_v.get("type", "")).lower()
            if zone == "WAN" or dev_type == "wan":
                try:
                    sw_id = int(dev_k)
                    self.wan_switches.add(sw_id)
                except ValueError:
                    if dev_k.lower().startswith("s") and dev_k[1:].isdigit():
                        self.wan_switches.add(int(dev_k[1:]))

        if not self.wan_switches:
            err_msg = f"[Baseline 1 CRITICAL ERROR] Không tìm thấy Switch WAN nào trong {loaded_path}!"
            print(err_msg)
            raise ValueError(err_msg)

        # 2. Phát hiện các Switch biên (Edge switches) kết nối trực tiếp vào WAN
        for (u, v) in self.links.keys():
            if v in self.wan_switches and u not in self.wan_switches:
                self.wan_edge_switches.add(u)

        # 3. Trích xuất dung lượng của từng liên kết từ link_profiles
        link_profiles = metadata.get("link_profiles", {})
        for (u, v) in list(self.links.keys()):
            prof = link_profiles.get(f"{u}-{v}") or link_profiles.get(f"{v}-{u}")
            if not prof or not prof.get("bandwidth"):
                err_msg = (
                    f"[Baseline 1 CRITICAL ERROR] Liên kết Switch s{u} <-> s{v} thiếu thông số 'bandwidth' "
                    f"trong 'link_profiles' tại {loaded_path}! Hệ thống TỪ CHỐI silent fallback."
                )
                print(err_msg)
                raise ValueError(err_msg)

            bw_val = prof["bandwidth"]
            if isinstance(bw_val, (int, float)):
                cap_mbps = float(bw_val)
            else:
                bw_clean = str(bw_val).upper().replace("MBPS", "").replace("M", "").strip()
                try:
                    cap_mbps = float(bw_clean)
                except ValueError:
                    err_msg = f"[Baseline 1 CRITICAL ERROR] Giá trị bandwidth không hợp lệ '{bw_val}' cho s{u} <-> s{v}!"
                    print(err_msg)
                    raise ValueError(err_msg)

            self.link_capacities[(u, v)] = cap_mbps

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
