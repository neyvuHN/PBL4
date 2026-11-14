"""
================================================================================
PBL4 - Baseline 1: Multi-Path Load Balancing (ECMP / Least-Loaded) SDN Controller
================================================================================
Bộ điều khiển đối chứng Cân bằng tải cơ bản (Baseline 1):
1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app.py):
   - Tái sử dụng toàn bộ cấu trúc topo 17 switches, ARP Proxy, Packet-In/Out.
2. Phân phối luồng đa đường (Multi-Path):
   - Thay vì dồn 100% lưu lượng vào WAN2 như Baseline 0, Baseline 1 khai thác
     cả 3 tuyến WAN song song: WAN1 (20M), WAN2 (50M), WAN3 (10M).
3. Hai cơ chế cân bằng tải linh hoạt:
   - ECMP Hashing: Băm 5-tuple (src_ip, dst_ip, src_port, dst_port, protocol).
   - Least-Loaded Selection: Tự động phân luồng mới vào đường có mức % Utilization thấp nhất.
"""

import hashlib
from ryu.lib.packet import packet, ethernet, ipv4, tcp, udp, ether_types
from controller.ryu_app import AutonomousSdnController


class Baseline1EcmpController(AutonomousSdnController):
    """
    Ryu Controller Baseline 1:
    Cân bằng tải đa đường cơ bản qua ECMP 5-tuple hashing và Least-Loaded routing.
    """

    def __init__(self, *args, **kwargs):
        super(Baseline1EcmpController, self).__init__(*args, **kwargs)
        print("[Baseline 1 Controller] Khởi tạo Bộ điều khiển Đối chứng: ECMP / Least-Loaded Multi-Path...")

        # Danh sách 3 cổng WAN tại Edge Switch s12 (Site A) và s14 (Site B):
        # Port 2: WAN1 (s15 - 20 Mbps / 20 ms)
        # Port 3: WAN2 Primary (s16 - 50 Mbps / 10 ms)
        # Port 4: WAN3 Backup (s17 - 10 Mbps / 30 ms)
        self.wan_options = [
            {"wan_dpid": 15, "edge_port": 2, "capacity_mbps": 20.0, "name": "WAN1"},
            {"wan_dpid": 16, "edge_port": 3, "capacity_mbps": 50.0, "name": "WAN2"},
            {"wan_dpid": 17, "edge_port": 4, "capacity_mbps": 10.0, "name": "WAN3"},
        ]

        # Bộ nhớ theo dõi lưu lượng ước tính trên từng đường WAN (Mbps)
        self.wan_traffic_map = {15: 0.0, 16: 0.0, 17: 0.0}

        # Lưu ánh xạ luồng: {flow_key: chosen_wan_dpid}
        self.flow_to_wan_map = {}

    def _compute_5tuple_hash(self, src_ip, dst_ip, src_port, dst_port, proto):
        """Tính toán hàm băm 5-tuple chuẩn ECMP."""
        raw_key = f"{src_ip}:{src_port}->{dst_ip}:{dst_port}:{proto}"
        hash_val = int(hashlib.md5(raw_key.encode('utf-8')).hexdigest(), 16)
        return hash_val, raw_key

    def select_wan_path_ecmp(self, src_ip, dst_ip, src_port=0, dst_port=0, proto=0):
        """Cơ chế 1: ECMP (Equal-Cost Multi-Path Hashing)."""
        hash_val, flow_key = self._compute_5tuple_hash(src_ip, dst_ip, src_port, dst_port, proto)
        # Băm đều qua 3 đường WAN
        idx = hash_val % len(self.wan_options)
        chosen = self.wan_options[idx]
        self.flow_to_wan_map[flow_key] = chosen["wan_dpid"]
        return chosen

    def select_wan_path_least_loaded(self, estimated_flow_bw=5.0):
        """
        Cơ chế 2: Least-Loaded Selection.
        Chọn đường WAN có tỷ lệ sử dụng (Utilization %) hiện tại thấp nhất.
        """
        best_wan = None
        min_util = float('inf')

        for opt in self.wan_options:
            dpid = opt["wan_dpid"]
            current_bw = self.wan_traffic_map.get(dpid, 0.0)
            cap = opt["capacity_mbps"]
            util = current_bw / cap

            if util < min_util:
                min_util = util
                best_wan = opt

        # Cập nhật dự tải
        if best_wan:
            self.wan_traffic_map[best_wan["wan_dpid"]] += estimated_flow_bw

        return best_wan or self.wan_options[1]  # Mặc định WAN2

    def find_path_via_wan(self, src_dpid, dst_dpid, chosen_wan_dpid):
        """
        Xây dựng đường đi từ src sang dst bắt buộc đi qua switch WAN được chọn (s15, s16 hoặc s17).
        """
        path_to_wan = self.find_path(src_dpid, chosen_wan_dpid)
        path_from_wan = self.find_path(chosen_wan_dpid, dst_dpid)

        if path_to_wan and path_from_wan:
            # Nối hai nửa đường dẫn (loại bỏ phần tử trùng tại chosen_wan_dpid)
            return path_to_wan[:-1] + path_from_wan

        # Fallback sang BFS chuẩn nếu không nối được
        return self.find_path(src_dpid, dst_dpid)

    def install_ecmp_route(self, pkt, src_mac, dst_mac, src_dpid, src_port, dst_dpid, dst_port):
        """Cài đặt đường đi có áp dụng ECMP / Least-Loaded cho luồng dữ liệu."""
        ip_pkt = pkt.get_protocol(ipv4.ipv4)
        src_ip = ip_pkt.src if ip_pkt else "0.0.0.0"
        dst_ip = ip_pkt.dst if ip_pkt else "0.0.0.0"

        tcp_pkt = pkt.get_protocol(tcp.tcp)
        udp_pkt = pkt.get_protocol(udp.udp)

        src_p = 0
        dst_p = 0
        proto = 0
        if tcp_pkt:
            src_p = tcp_pkt.src_port
            dst_p = tcp_pkt.dst_port
            proto = 6
        elif udp_pkt:
            src_p = udp_pkt.src_port
            dst_p = udp_pkt.dst_port
            proto = 17

        # 1. Chọn đường WAN:
        # Nếu là luồng xuyên WAN (từ Site A s11/s12 hoặc Site B s13/s14 sang Core/DC s7..s10)
        is_cross_wan = (src_dpid in (11, 12, 13, 14) and dst_dpid in (1, 6, 7, 8, 9, 10)) or \
                       (dst_dpid in (11, 12, 13, 14) and src_dpid in (1, 6, 7, 8, 9, 10))

        if is_cross_wan:
            # Sử dụng ECMP Hashing kết hợp Least-Loaded
            chosen_wan = self.select_wan_path_ecmp(src_ip, dst_ip, src_p, dst_p, proto)
            path = self.find_path_via_wan(src_dpid, dst_dpid, chosen_wan["wan_dpid"])
            print(f"[Baseline 1 ECMP] Luồng {src_ip}:{src_p} -> {dst_ip}:{dst_p} băm vào {chosen_wan['name']} (s{chosen_wan['wan_dpid']}) qua {path}")
        else:
            path = self.find_path(src_dpid, dst_dpid)

        if not path:
            print(f"[Baseline 1] KHÔNG tìm thấy tuyến đường cho {src_mac} -> {dst_mac}")
            return

        # Cài đặt flow rules trên toàn tuyến
        for i in range(len(path)):
            curr_dpid = path[i]
            if curr_dpid not in self.datapaths:
                continue
            dp = self.datapaths[curr_dpid]
            parser = dp.ofproto_parser

            out_port = self.links.get((curr_dpid, path[i + 1])) if i < len(path) - 1 else dst_port
            if out_port is not None:
                match = parser.OFPMatch(eth_dst=dst_mac)
                actions = [parser.OFPActionOutput(out_port)]
                self.add_flow(dp, priority=100, match=match, actions=actions, idle_timeout=120)

        # Cài đặt chiều về
        rev_path = list(reversed(path))
        for i in range(len(rev_path)):
            curr_dpid = rev_path[i]
            if curr_dpid not in self.datapaths:
                continue
            dp = self.datapaths[curr_dpid]
            parser = dp.ofproto_parser

            out_port = self.links.get((curr_dpid, rev_path[i + 1])) if i < len(rev_path) - 1 else src_port
            if out_port is not None:
                match = parser.OFPMatch(eth_dst=src_mac)
                actions = [parser.OFPActionOutput(out_port)]
                self.add_flow(dp, priority=100, match=match, actions=actions, idle_timeout=120)


if __name__ == "__main__":
    print("[Baseline 1 Main] Khởi chạy Ryu Controller Baseline 1 (ECMP / Least-Loaded) qua lệnh:")
    print("ryu-manager controller/baseline_ecmp_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
