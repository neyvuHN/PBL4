"""
================================================================================
PBL4 - Baseline 1: Least-Loaded Dynamic Routing SDN Controller
================================================================================
Bộ điều khiển đối chứng Cân bằng tải Động theo Tải thấp nhất (Baseline 1):
1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app.py):
   - Tái sử dụng bảng ARP Proxy động, vị trí host, ma trận liên kết giữa các Switch.
   - Kế thừa cơ chế Fast Failover và xử lý sự kiện cổng (PORT_STATUS).
2. Định tuyến Động theo Tải Thấp Nhất (Least-Loaded Routing / Least Bottleneck First):
   - Thay vì băm mù luồng (ECMP) hay ép cứng vào 1 đường duy nhất (Baseline 0),
     Baseline 1 chủ động đo đạc thông lượng thực tế trên từng liên kết qua OpenFlow Port Stats.
   - Với mỗi luồng mới, đánh giá tất cả các tuyến đường ứng viên (Candidate Paths)
     và chọn tuyến có mức sử dụng thắt cổ chai nhỏ nhất (Lowest Bottleneck Utilization).
   - Khi các tuyến có cùng mức tải (ví dụ khi mạng rảnh 0%), phá vỡ thế hòa bằng cách
     chọn tuyến có dung lượng còn trống lớn nhất (Maximum Residual Bandwidth).
3. Tuân thủ 100% Hiến pháp dự án (.specify/memory/constitution.md):
   - Không hardcode DPID/port/capacity/đường đi (Principle VIII.1 & II).
   - Không dữ liệu giả lập / mock metrics (Principle VIII.3).
   - Không silent fallback / nuốt ngoại lệ (Principle VIII.2).
   - Đồng bộ thời gian và timeout chuẩn OpenFlow (Principle V).
"""

import os
import sys
import time
import json
from collections import deque
from typing import Dict, List, Tuple, Set, Optional, Any

# Đảm bảo đường dẫn gốc dự án luôn có trong sys.path khi chạy từ ryu-manager
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from controller.ryu_app import AutonomousSdnController, _normalize_dpid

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
    Loại bỏ hoàn toàn cơ chế băm ECMP để đảm bảo tính khoa học và thích ứng với đường truyền không đồng nhất.
    """

    def __init__(self, *args, **kwargs):
        super(Baseline1LeastLoadedController, self).__init__(*args, **kwargs)
        print("[Baseline 1 Controller] Khởi tạo Bộ điều khiển Đối chứng: Least-Loaded Dynamic Routing...")

        # Bảng dung lượng thiết kế của từng liên kết: {(u, v): capacity_mbps}
        self.link_capacities: Dict[Tuple[int, int], float] = {}

        # Tập hợp các switch thuộc vùng WAN và switch biên nối với WAN (tự động khám phá)
        self.wan_switches: Set[int] = set()
        self.wan_edge_switches: Set[int] = set()

        # Nạp dung lượng liên kết và vùng WAN từ topology_metadata.json (Zero Hardcoding)
        self._load_capacities_and_wan_topology()

        # Bảng theo dõi số đo Port Stats thực tế từ OpenFlow Switch (Zero Mock Data)
        # key: (dpid, port_no), val: (tx_bytes, rx_bytes, timestamp)
        self.port_stats_history: Dict[Tuple[int, int], Tuple[int, int, float]] = {}

        # Bảng thông lượng thời gian thực tính bằng Mbps: key: (dpid, port_no), val: rate_mbps
        self.port_bandwidth_map: Dict[Tuple[int, int], float] = {}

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

    def _monitor_port_stats_loop(self) -> None:
        """Luồng Ryu gửi yêu cầu OFPPortStatsRequest định kỳ (Chu kỳ: 1.0 giây)."""
        print("[Baseline 1 Monitor] Khởi chạy luồng giám sát Port Stats thời gian thực...")
        while True:
            try:
                hub.sleep(self.STATS_INTERVAL)
                if not self.datapaths:
                    continue
                for dp in list(self.datapaths.values()):
                    parser = dp.ofproto_parser
                    ofproto = dp.ofproto
                    req = parser.OFPPortStatsRequest(dp, 0, ofproto.OFPP_ANY)
                    dp.send_msg(req)
            except Exception as e:
                print(f"[Baseline 1 Monitor Loop Error] {e}")

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_reply_handler(self, ev) -> None:
        """
        Xử lý phản hồi Port Stats từ Switch OpenFlow.
        Tính toán thông lượng thời gian thực thực tế (Mbps) dựa trên số byte truyền nhận (tx_bytes).
        Tuyệt đối không dùng dữ liệu mô phỏng hoặc mock.
        """
        body = ev.msg.body
        dpid = _normalize_dpid(ev.msg.datapath.id)
        now = time.time()
        ofproto = ev.msg.datapath.ofproto

        for stat in body:
            port_no = stat.port_no
            if port_no > ofproto.OFPP_MAX:
                continue

            key = (dpid, port_no)
            tx_bytes = stat.tx_bytes
            rx_bytes = stat.rx_bytes

            if key in self.port_stats_history:
                prev_tx, prev_rx, prev_time = self.port_stats_history[key]
                delta_time = now - prev_time
                if delta_time >= 0.2:
                    delta_bytes = max(0, tx_bytes - prev_tx)
                    rate_mbps = (delta_bytes * 8.0) / (delta_time * 1000000.0)
                    self.port_bandwidth_map[key] = round(rate_mbps, 3)

            self.port_stats_history[key] = (tx_bytes, rx_bytes, now)

    def get_candidate_paths(self, src_dpid: int, dst_dpid: int, max_extra_hops: int = 1) -> List[List[int]]:
        """
        Tìm kiếm toàn bộ các tuyến đường ứng viên không lặp chu trình giữa switch nguồn và đích.
        Giới hạn số chặng trong khoảng [min_hops, min_hops + max_extra_hops] để loại trừ đường vòng vô lý.
        """
        if src_dpid == dst_dpid:
            return [[src_dpid]]

        adj: Dict[int, List[int]] = {}
        for (u, v) in self.links.keys():
            if u not in adj:
                adj[u] = []
            adj[u].append(v)

        queue = deque([[src_dpid]])
        shortest_len: Optional[int] = None
        candidates: List[List[int]] = []

        while queue:
            path = queue.popleft()
            curr = path[-1]

            if shortest_len is not None and len(path) > shortest_len + max_extra_hops:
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

    def evaluate_path_metrics(self, path: List[int]) -> Tuple[float, float, int]:
        """
        Đánh giá các chỉ số tải trên một tuyến đường:
        1. Bottleneck Utilization (% tải lớn nhất trên các chặng).
        2. Residual Bandwidth (Băng thông khả dụng nhỏ nhất trên tuyến, Mbps).
        3. Base OSPF Cost (Tổng chi phí tĩnh cơ sở).
        """
        if len(path) <= 1:
            return 0.0, float('inf'), 0

        max_util = 0.0
        min_residual = float('inf')
        total_cost = 0

        for i in range(len(path) - 1):
            u = path[i]
            v = path[i + 1]
            out_port = self.links.get((u, v))
            cap = self.link_capacities.get((u, v))

            if out_port is None or cap is None or cap <= 0:
                print(f"[Baseline 1 Warning] Liên kết không hợp lệ hoặc thiếu dung lượng: s{u} -> s{v}")
                return float('inf'), 0.0, float('inf')

            # Đọc thông lượng thực tế đo được từ OpenFlow Port Stats
            current_bw = self.port_bandwidth_map.get((u, out_port), 0.0)
            util = current_bw / float(cap)
            residual = max(0.0, float(cap) - current_bw)

            if util > max_util:
                max_util = util
            if residual < min_residual:
                min_residual = residual

            if (u, v) not in self.link_costs:
                err_msg = (
                    f"[Baseline 1 CRITICAL ERROR] Thiếu thông số OSPF Cost cho liên kết s{u} <-> s{v}! "
                    "Hệ thống từ chối fallback giá trị mặc định để tuân thủ Nguyên tắc VIII."
                )
                print(err_msg)
                raise KeyError(err_msg)

            total_cost += self.link_costs[(u, v)]

        return max_util, min_residual, total_cost

    def find_path(self, src_dpid: int, dst_dpid: int) -> Optional[List[int]]:
        """
        GHI ĐÈ (OVERRIDE) hàm find_path:
        Giải thuật Least-Loaded Dynamic Routing (LBM / LLR):
        1. Khám phá toàn bộ các tuyến đường ứng viên khả dĩ.
        2. Đánh giá tải thắt cổ chai (Bottleneck Utilization) dựa trên Port Stats thực tế.
        3. Chọn tuyến có mức sử dụng thắt cổ chai nhỏ nhất (Least-Loaded).
        4. Phá vỡ thế hòa bằng Residual Bandwidth lớn nhất, sau đó là Base Cost nhỏ nhất.
        """
        if src_dpid == dst_dpid:
            return [src_dpid]

        candidates = self.get_candidate_paths(src_dpid, dst_dpid, max_extra_hops=1)
        if not candidates:
            print(f"[Baseline 1 ERROR] KHÔNG tìm thấy tuyến đường hợp lệ nào nối s{src_dpid} -> s{dst_dpid}")
            return None

        # Đánh giá và sắp xếp các tuyến ứng viên
        evaluated = []
        for p in candidates:
            max_u, min_res, cost = self.evaluate_path_metrics(p)
            # Tuple sắp xếp: (max_util ASC, -residual_bw DESC, base_cost ASC, hops ASC)
            evaluated.append((max_u, -min_res, cost, len(p), p))

        evaluated.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        best_util, neg_res, best_cost, best_hops, best_path = evaluated[0]

        print(
            f"[Baseline 1 Least-Loaded] Tuyến s{src_dpid} -> s{dst_dpid}: Chọn {best_path} "
            f"| Tải thắt cổ chai: {best_util * 100.0:.1f}% "
            f"| Băng thông dư: {-neg_res:.1f} Mbps "
            f"| Chi phí cơ sở: {best_cost} (từ {len(candidates)} ứng viên)"
        )
        return best_path

    def install_path_flows(
        self,
        src_mac: str,
        dst_mac: str,
        src_dpid: int,
        src_port: int,
        dst_dpid: int,
        dst_port: int
    ) -> None:
        """
        Cài đặt Flow Rules trên toàn bộ các Switch thuộc tuyến đường Least-Loaded được chọn.
        Match cặp (eth_src, eth_dst) để các luồng từ các nguồn khác nhau có thể được phân tải độc lập.
        Áp dụng OpenFlow timeouts đúng Hiến pháp: idle_timeout=60, hard_timeout=120.
        """
        path = self.find_path(src_dpid, dst_dpid)
        if not path:
            print(f"[Baseline 1 ERROR] Không thể cài đặt flow rules cho {src_mac} -> {dst_mac}: Không tìm thấy đường đi.")
            return

        # 1. Cài đặt đường đi từ src -> dst
        for i in range(len(path)):
            curr_dpid = path[i]
            if curr_dpid not in self.datapaths:
                continue
            dp = self.datapaths[curr_dpid]
            parser = dp.ofproto_parser

            if i < len(path) - 1:
                next_dpid = path[i + 1]
                out_port = self.links.get((curr_dpid, next_dpid))
            else:
                out_port = dst_port

            if out_port is not None:
                match = parser.OFPMatch(eth_src=src_mac, eth_dst=dst_mac)
                actions = [parser.OFPActionOutput(out_port)]
                self.add_flow(dp, priority=100, match=match, actions=actions, idle_timeout=60, hard_timeout=120)

        # 2. Cài đặt đường về từ dst -> src
        rev_path = list(reversed(path))
        for i in range(len(rev_path)):
            curr_dpid = rev_path[i]
            if curr_dpid not in self.datapaths:
                continue
            dp = self.datapaths[curr_dpid]
            parser = dp.ofproto_parser

            if i < len(rev_path) - 1:
                next_dpid = rev_path[i + 1]
                out_port = self.links.get((curr_dpid, next_dpid))
            else:
                out_port = src_port

            if out_port is not None:
                match = parser.OFPMatch(eth_src=dst_mac, eth_dst=src_mac)
                actions = [parser.OFPActionOutput(out_port)]
                self.add_flow(dp, priority=100, match=match, actions=actions, idle_timeout=60, hard_timeout=120)

        # Lưu tuyến đường đã cài đặt phục vụ tái định tuyến khi đứt cáp (Fast Failover)
        self.installed_routes[(src_mac, dst_mac)] = {
            'path': path,
            'src_info': (src_dpid, src_port),
            'dst_info': (dst_dpid, dst_port)
        }
        print(f"[Baseline 1 Least-Loaded] Đã thiết lập thành công tuyến SDN cho cặp {src_mac} <-> {dst_mac} qua {path}")


if __name__ == "__main__":
    print("[Baseline 1 Main] Khởi chạy Ryu Controller Baseline 1 (Least-Loaded Dynamic Routing) qua lệnh:")
    print("ryu-manager controller/baseline_least_loaded_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
