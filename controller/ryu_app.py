"""
================================================================================
PBL4 - Advanced AI-Driven Pure SDN Controller Application (ryu_app.py)
================================================================================
SDN Controller quản lý mạng tự trị chuẩn hóa cho PBL4:
1. Strict Packet Filtering: Loại bỏ 100% gói rác IPv6, LLDP, mDNS, Multicast.
2. ARP Proxy Engine: Tự động trả lời ARP Request cho tất cả các Host, triệt tiêu Bão Mạng.
3. Multi-Switch BFS End-to-End Routing: Cài đặt Flow Entry đồng loạt trên toàn tuyến đường.
4. Tích hợp Ryu REST API ofctl_rest phục vụ Telemetry & Monitoring.
"""

import sys
import time
import struct

try:
    from ryu.base import app_manager
    from ryu.controller import ofp_event
    from ryu.controller.handler import MAIN_DISPATCHER, CONFIG_DISPATCHER, set_ev_cls
    from ryu.ofproto import ofproto_v1_3
    from ryu.lib.packet import packet, ethernet, arp, ipv4, ether_types
    from ryu.lib import hub
    from ryu import cfg
    CONF = cfg.CONF
    try:
        CONF.set_default('observe_links', True)
    except Exception:
        pass
except ImportError:
    app_manager = None
    ofproto_v1_3 = None
    hub = None

try:
    from ryu.app.wsgi import ControllerBase, WSGIApplication, route, Response
    import json
    WSGI_AVAILABLE = True
except ImportError:
    WSGI_AVAILABLE = False


if WSGI_AVAILABLE:
    class SdnHostRestController(ControllerBase):
        """REST Controller cung cấp danh sách host đã học qua ARP snooping phục vụ Topology Aggregator."""
        def __init__(self, req, link, data, **config):
            super(SdnHostRestController, self).__init__(req, link, data, **config)
            self.controller_app = data['controller_app']

        @route('sdn_custom_topology', '/v1.0/topology/custom_hosts', methods=['GET'])
        def get_custom_hosts(self, req, **kwargs):
            hosts = []
            mac_to_ip = {v: k for k, v in self.controller_app.ip_to_mac.items()}
            for mac, loc in self.controller_app.host_locations.items():
                dpid, port = loc
                ip = mac_to_ip.get(mac)
                hosts.append({
                    'mac': mac,
                    'ipv4': [ip] if ip else [],
                    'ipv6': [],
                    'port': {
                        'dpid': f"{int(dpid):016x}",
                        'port_no': f"{int(port):08x}",
                        'hw_addr': mac,
                        'name': f"s{dpid}-eth{port}"
                    }
                })
            body = json.dumps(hosts)
            return Response(content_type='application/json', body=body)

        @route('sdn_port_events', '/v1.0/topology/port_events', methods=['GET'])
        def get_port_events(self, req, **kwargs):
            events = getattr(self.controller_app, 'port_events_log', [])
            body = json.dumps(events[-50:])
            return Response(content_type='application/json', body=body)

        @route('sdn_probe_metrics', '/v1.0/probe/link_metrics', methods=['GET'])
        def get_probe_metrics(self, req, **kwargs):
            metrics = getattr(self.controller_app, 'get_active_probe_report', lambda: {})()
            body = json.dumps(metrics)
            return Response(content_type='application/json', body=body)


class AutonomousSdnController(app_manager.RyuApp if app_manager else object):
    """
    Ryu Controller Tự Trị Đạt Chuẩn Nghiên Cứu SDN (PBL4 Engine):
    Kiểm soát hoàn toàn luồng dữ liệu multi-switch với BFS Routing & ARP Proxy.
    """
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION] if ofproto_v1_3 else []
    _CONTEXTS = {
        'wsgi': WSGIApplication
    } if WSGI_AVAILABLE else {}

    def __init__(self, *args, **kwargs):
        if app_manager:
            super(AutonomousSdnController, self).__init__(*args, **kwargs)
            if WSGI_AVAILABLE and 'wsgi' in kwargs:
                wsgi = kwargs['wsgi']
                try:
                    wsgi.register(SdnHostRestController, {'controller_app': self})
                except Exception as e:
                    print(f"[Ryu SDN Controller] Lỗi đăng ký SdnHostRestController: {e}")
        print("[Ryu SDN Controller] Khởi tạo Bộ Điều Khiển SDN Tự Trị (Strict Zero-Flood Mode & Multi-Switch Routing)...")

        # Bảng Datapath kết nối: {dpid: datapath}
        self.datapaths = {}

        # Bảng IP sang MAC
        self.ip_to_mac = {
            '10.0.1.10': '00:00:00:00:01:10', # ext_usr
            '10.0.1.20': '00:00:00:00:01:20', # ext_traf
            '10.0.3.10': '00:00:00:00:03:10', # h_hr
            '10.0.3.20': '00:00:00:00:03:20', # h_sales
            '10.0.3.30': '00:00:00:00:03:30', # h_it
            '10.0.4.11': '00:00:00:00:04:11', # h_web1
            '10.0.4.12': '00:00:00:00:04:12', # h_web2
            '10.0.4.13': '00:00:00:00:04:13', # h_app
            '10.0.4.21': '00:00:00:00:04:21', # h_db
            '10.0.4.22': '00:00:00:00:04:22', # h_erp
            '10.0.4.23': '00:00:00:00:04:23', # h_fileser
            '10.0.5.10': '00:00:00:00:05:10', # h_a1
            '10.0.5.20': '00:00:00:00:05:20', # h_a2
            '10.0.5.30': '00:00:00:00:05:30', # h_traf_a
            '10.0.6.10': '00:00:00:00:06:10', # h_b1
            '10.0.6.20': '00:00:00:00:06:20', # h_b2
            '10.0.6.30': '00:00:00:00:06:30', # h_traf_b
        }

        # Bảng vị trí Host trong mạng: {mac: (dpid, port)}
        self.host_locations = {
            '00:00:00:00:01:10': (1, 1),
            '00:00:00:00:01:20': (1, 2),
            '00:00:00:00:03:10': (6, 1),
            '00:00:00:00:03:20': (6, 2),
            '00:00:00:00:03:30': (6, 3),
            '00:00:00:00:04:11': (9, 1),
            '00:00:00:00:04:12': (9, 2),
            '00:00:00:00:04:13': (9, 3),
            '00:00:00:00:04:21': (10, 1),
            '00:00:00:00:04:22': (10, 2),
            '00:00:00:00:04:23': (10, 3),
            '00:00:00:00:05:10': (11, 1),
            '00:00:00:00:05:20': (11, 2),
            '00:00:00:00:05:30': (11, 3),
            '00:00:00:00:06:10': (13, 1),
            '00:00:00:00:06:20': (13, 2),
            '00:00:00:00:06:30': (13, 3),
        }

        # Ma trận liên kết giữa các Switch: {(u_dpid, v_dpid): out_port_u}
        self.links = {
            # s1 <-> s2
            (1, 2): 3, (2, 1): 1,
            # s2 <-> s3
            (2, 3): 2, (3, 2): 1,
            # s3 <-> s4
            (3, 4): 2, (4, 3): 1,
            # s4 <-> s5
            (4, 5): 2, (5, 4): 1,
            # s5 <-> s9, s10
            (5, 9): 2, (9, 5): 5,
            (5, 10): 3, (10, 5): 5,

            # s6 <-> s7, s8
            (6, 7): 4, (7, 6): 1,
            (6, 8): 5, (8, 6): 1,

            # s7 <-> s9, s10
            (7, 9): 2, (9, 7): 6,
            (7, 10): 3, (10, 7): 6,

            # s8 <-> s9, s10
            (8, 9): 2, (9, 8): 7,
            (8, 10): 3, (10, 8): 7,

            # s9 <-> s10
            (9, 10): 4, (10, 9): 4,

            # s11 <-> s12
            (11, 12): 4, (12, 11): 1,

            # s13 <-> s14
            (13, 14): 4, (14, 13): 1,

            # s12 <-> WANs (s15: WAN1, s16: WAN2 Primary, s17: WAN3 Backup)
            (12, 15): 2, (15, 12): 1,
            (12, 16): 3, (16, 12): 1,
            (12, 17): 4, (17, 12): 1,

            # s14 <-> WANs
            (14, 15): 2, (15, 14): 2,
            (14, 16): 3, (16, 14): 2,
            (14, 17): 4, (17, 14): 2,

            # WANs <-> Core 1 (s7) & Core 2 (s8)
            (15, 7): 3, (7, 15): 4,
            (15, 8): 4, (8, 15): 4,

            (16, 7): 3, (7, 16): 5,
            (16, 8): 4, (8, 16): 5,

            (17, 7): 3, (7, 17): 6,
            (17, 8): 4, (8, 17): 6,
        }

        # Lưu bản sao danh sách liên kết gốc (Original Topology Backup) để khôi phục khi Link UP
        self.original_links = dict(self.links)

        # Lịch sử các sự kiện PORT_STATUS (phục vụ giám sát, audit và REST API)
        self.port_events_log = []

        # Danh sách các luồng đã định tuyến: {(src_mac, dst_mac): {'path': [...], 'src_info': (dpid, port), 'dst_info': (dpid, port)}}
        self.installed_routes = {}

        # ==============================================================================
        # ACTIVE PROBING ENGINE (PBL4 Tier 3 Criterion)
        # ==============================================================================
        # Ethertype dành riêng cho gói đo kiểm Probe RTT/Loss (0x07C3)
        self.PROBE_ETHERTYPE = 0x07C3
        self.probe_seq = 0
        # Cấu trúc lưu trữ probe stats: {(u, v): {'sent': int, 'recv': int, 'rtt_list': [...], 'last_rtt': float, 'loss_pct': float}}
        self.probe_stats = {}
        # Bắt đầu luồng kiểm tra chủ động định kỳ (Active Probe Loop)
        if hub:
            self.probe_thread = hub.spawn(self._active_probe_loop)

    def find_path(self, src_dpid, dst_dpid):
        """Tìm đường đi ngắn nhất giữa 2 switch qua giải thuật BFS."""
        if src_dpid == dst_dpid:
            return [src_dpid]
        queue = [[src_dpid]]
        visited = {src_dpid}
        while queue:
            path = queue.pop(0)
            node = path[-1]
            for (u, v) in self.links:
                if u == node and v not in visited:
                    new_path = list(path) + [v]
                    if v == dst_dpid:
                        return new_path
                    visited.add(v)
                    queue.append(new_path)
        return None

    def add_flow(self, datapath, priority, match, actions, idle_timeout=0, hard_timeout=0, buffer_id=None):
        """Đẩy Flow Entry cứng xuống OpenFlow Switch."""
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser

        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        if buffer_id and buffer_id != ofproto.OFP_NO_BUFFER:
            mod = parser.OFPFlowMod(
                datapath=datapath, buffer_id=buffer_id, priority=priority,
                idle_timeout=idle_timeout, hard_timeout=hard_timeout,
                match=match, instructions=inst
            )
        else:
            mod = parser.OFPFlowMod(
                datapath=datapath, priority=priority,
                idle_timeout=idle_timeout, hard_timeout=hard_timeout,
                match=match, instructions=inst
            )
        datapath.send_msg(mod)

    def install_path_flows(self, src_mac, dst_mac, src_dpid, src_port, dst_dpid, dst_port):
        """Cài đặt Flow Rules trên toàn bộ các Switch thuộc tuyến đường nối giữa 2 host."""
        path = self.find_path(src_dpid, dst_dpid)
        if not path:
            print(f"[SDN Controller] KHÔNG tìm thấy tuyến đường giữa DPID {src_dpid} -> {dst_dpid}")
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
                match = parser.OFPMatch(eth_dst=dst_mac)
                actions = [parser.OFPActionOutput(out_port)]
                self.add_flow(dp, priority=100, match=match, actions=actions, idle_timeout=300)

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
                match = parser.OFPMatch(eth_dst=src_mac)
                actions = [parser.OFPActionOutput(out_port)]
                self.add_flow(dp, priority=100, match=match, actions=actions, idle_timeout=300)

        # Lưu thông tin tuyến đường đã cài đặt để tự động định tuyến lại (Failover) khi xảy ra sự cố đứt cáp
        self.installed_routes[(src_mac, dst_mac)] = {
            'path': path,
            'src_info': (src_dpid, src_port),
            'dst_info': (dst_dpid, dst_port)
        }
        print(f"[SDN Controller] Đã thiết lập thành công tuyến SDN: {src_mac} -> {dst_mac} qua đường đi {path}")

    def delete_flows_for_link(self, u_dpid, v_dpid):
        """Xóa toàn bộ các Flow Entries đi qua cặp switch bị đứt cáp (u <-> v)."""
        affected_pairs = []
        for (src_mac, dst_mac), info in list(self.installed_routes.items()):
            p = info.get('path', [])
            # Kiểm tra xem đường đi hiện tại có chứa đoạn (u, v) hoặc (v, u) hay không
            for i in range(len(p) - 1):
                if (p[i] == u_dpid and p[i + 1] == v_dpid) or (p[i] == v_dpid and p[i + 1] == u_dpid):
                    affected_pairs.append((src_mac, dst_mac))
                    break

        for (src_mac, dst_mac) in affected_pairs:
            info = self.installed_routes.pop((src_mac, dst_mac), None)
            if not info:
                continue
            path = info.get('path', [])
            # Gửi OFPFlowMod với command OFPFC_DELETE_STRICT để xóa sạch flow cũ
            for dpid in path:
                if dpid in self.datapaths:
                    dp = self.datapaths[dpid]
                    parser = dp.ofproto_parser
                    ofproto = dp.ofproto
                    # Xóa chiều src -> dst
                    match_fwd = parser.OFPMatch(eth_dst=dst_mac)
                    mod_fwd = parser.OFPFlowMod(
                        datapath=dp, match=match_fwd, command=ofproto.OFPFC_DELETE,
                        out_port=ofproto.OFPP_ANY, out_group=ofproto.OFPG_ANY
                    )
                    dp.send_msg(mod_fwd)
                    # Xóa chiều dst -> src
                    match_rev = parser.OFPMatch(eth_dst=src_mac)
                    mod_rev = parser.OFPFlowMod(
                        datapath=dp, match=match_rev, command=ofproto.OFPFC_DELETE,
                        out_port=ofproto.OFPP_ANY, out_group=ofproto.OFPG_ANY
                    )
                    dp.send_msg(mod_rev)

            # Thực hiện định tuyến lại tức thời (Instant Failover Reroute)
            src_dpid, src_port = info['src_info']
            dst_dpid, dst_port = info['dst_info']
            print(f"[SDN Failover] Đang tái định tuyến lại cho cặp {src_mac} <-> {dst_mac}...")
            self.install_path_flows(src_mac, dst_mac, src_dpid, src_port, dst_dpid, dst_port)

    # --------------------------------------------------------------------------
    # ACTIVE PROBING ENGINE METHODS
    # --------------------------------------------------------------------------
    def _build_probe_packet(self, src_dpid, dst_dpid, seq):
        """Tạo gói tin Ethernet tùy biến đo RTT và Loss (Ethertype 0x07C3)."""
        src_mac = f"02:00:00:00:{src_dpid:02x}:01"
        dst_mac = f"02:00:00:00:{dst_dpid:02x}:02"
        pkt = packet.Packet()
        pkt.add_protocol(ethernet.ethernet(
            ethertype=self.PROBE_ETHERTYPE,
            dst=dst_mac,
            src=src_mac
        ))
        # Payload gồm: src_dpid (int32), dst_dpid (int32), seq (int32), timestamp (double 64-bit)
        payload = struct.pack('!iiid', src_dpid, dst_dpid, seq, time.time())
        pkt.add_protocol(payload)
        pkt.serialize()
        return pkt.data

    def _active_probe_loop(self):
        """Luồng thăm dò liên tục gửi các gói probe qua từng liên kết vật lý (Chu kỳ 3 giây)."""
        print("[Active Probe] Luồng giám sát chủ động RTT & Loss đã khởi chạy (Chu kỳ: 3s)...")
        while True:
            try:
                hub.sleep(3)
                if not self.datapaths or not self.links:
                    continue

                for (u, v), out_port in list(self.links.items()):
                    if u not in self.datapaths:
                        continue
                    dp = self.datapaths[u]
                    parser = dp.ofproto_parser
                    ofproto = dp.ofproto

                    self.probe_seq += 1
                    data = self._build_probe_packet(u, v, self.probe_seq)
                    actions = [parser.OFPActionOutput(out_port)]
                    out = parser.OFPPacketOut(
                        datapath=dp,
                        buffer_id=ofproto.OFP_NO_BUFFER,
                        in_port=ofproto.OFPP_CONTROLLER,
                        actions=actions,
                        data=data
                    )
                    dp.send_msg(out)

                    link_key = f"{min(u, v)}-{max(u, v)}"
                    if link_key not in self.probe_stats:
                        self.probe_stats[link_key] = {
                            "src_dpid": min(u, v),
                            "dst_dpid": max(u, v),
                            "sent": 0,
                            "recv": 0,
                            "rtt_list": [],
                            "last_rtt_ms": 0.0,
                            "avg_rtt_ms": 0.0,
                            "loss_pct": 0.0,
                            "last_update": time.time()
                        }
                    self.probe_stats[link_key]["sent"] += 1

                # Cập nhật tỷ lệ Loss định kỳ theo cửa sổ quan sát
                now = time.time()
                for k, stat in self.probe_stats.items():
                    sent = stat.get("sent", 0)
                    recv = stat.get("recv", 0)
                    if sent > 0:
                        # Loss % dựa trên số gói probe nhận lại
                        loss = max(0.0, (sent - recv) / float(sent) * 100.0)
                        stat["loss_pct"] = round(loss, 2)
                    stat["last_update"] = now
            except Exception as e:
                print(f"[Active Probe Loop Error] {e}")

    def get_active_probe_report(self):
        """Xuất báo cáo tổng hợp chỉ số Active Probing (RTT/Loss) cho REST API."""
        report = {
            "timestamp": time.time(),
            "total_probed_links": len(self.probe_stats),
            "links": self.probe_stats
        }
        return report

    if app_manager:
        @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
        def switch_features_handler(self, ev):
            """Xử lý sự kiện Switch gia nhập mạng SDN."""
            datapath = ev.msg.datapath
            ofproto = datapath.ofproto
            parser = datapath.ofproto_parser
            dpid = datapath.id

            self.datapaths[dpid] = datapath

            # Table-miss Flow Entry (Priority 0): Gửi gói chưa khớp về Controller
            match = parser.OFPMatch()
            actions = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
            self.add_flow(datapath, priority=0, match=match, actions=actions)
            print(f"[SDN Controller] Switch dpid={dpid} đã gia nhập mạng thành công.")

        @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
        def _packet_in_handler(self, ev):
            """Lọc gói tin nghiêm ngặt và xử lý định tuyến SDN không gây Bão Mạng."""
            msg = ev.msg
            datapath = msg.datapath
            ofproto = datapath.ofproto
            parser = datapath.ofproto_parser
            in_port = msg.match['in_port']

            pkt = packet.Packet(msg.data)
            eth = pkt.get_protocols(ethernet.ethernet)[0]

            # Bỏ qua LLDP, IPv6, Multicast...
            if (eth.ethertype == ether_types.ETH_TYPE_LLDP or 
                eth.ethertype == ether_types.ETH_TYPE_IPV6 or 
                eth.dst.startswith("33:33") or 
                eth.dst.startswith("01:00:5e")):
                return

            # XỬ LÝ GÓI ACTIVE PROBE (RTT & LOSS MEASUREMENT)
            if eth.ethertype == self.PROBE_ETHERTYPE:
                try:
                    payload = msg.data[14:]  # Skip Ethernet header (14 bytes)
                    if len(payload) >= 20:
                        src_dp, dst_dp, seq, sent_time = struct.unpack('!iiid', payload[:20])
                        recv_time = time.time()
                        rtt_ms = round((recv_time - sent_time) * 1000.0, 2)
                        
                        # Ghi nhận chỉ số vào bảng probe_stats
                        link_key = f"{min(src_dp, dst_dp)}-{max(src_dp, dst_dp)}"
                        if link_key in self.probe_stats:
                            stat = self.probe_stats[link_key]
                            stat["recv"] += 1
                            stat["last_rtt_ms"] = rtt_ms
                            stat["rtt_list"].append(rtt_ms)
                            if len(stat["rtt_list"]) > 20:
                                stat["rtt_list"].pop(0)
                            stat["avg_rtt_ms"] = round(sum(stat["rtt_list"]) / float(len(stat["rtt_list"])), 2)
                            sent = stat.get("sent", 1)
                            stat["loss_pct"] = round(max(0.0, (sent - stat["recv"]) / float(sent) * 100.0), 2)
                except Exception as ex:
                    pass
                return

            if eth.ethertype not in (ether_types.ETH_TYPE_ARP, ether_types.ETH_TYPE_IP):
                return

            dst = eth.dst
            src = eth.src
            dpid = datapath.id

            # Học và cập nhật vị trí host linh hoạt (hỗ trợ cả host mới xuất hiện lẫn host đổi cổng / Roaming)
            self.host_locations[src] = (dpid, in_port)

            # XỬ LÝ GÓI ARP (SDN ARP PROXY)
            arp_pkt = pkt.get_protocol(arp.arp)
            if arp_pkt:
                # Dynamic ARP Snooping: Học IP -> MAC
                if arp_pkt.src_ip and src:
                    self.ip_to_mac[arp_pkt.src_ip] = src

                target_ip = arp_pkt.dst_ip
                target_mac = self.ip_to_mac.get(target_ip) or (dst if dst != 'ff:ff:ff:ff:ff:ff' else None)

                if target_mac:
                    # Trả lời ARP Reply trực tiếp
                    reply_pkt = packet.Packet()
                    reply_pkt.add_protocol(ethernet.ethernet(
                        dst=src, src=target_mac, ethertype=ether_types.ETH_TYPE_ARP
                    ))
                    reply_pkt.add_protocol(arp.arp(
                        opcode=arp.ARP_REPLY,
                        src_mac=target_mac, src_ip=target_ip,
                        dst_mac=src, dst_ip=arp_pkt.src_ip
                    ))
                    reply_pkt.serialize()

                    actions = [parser.OFPActionOutput(in_port)]
                    out = parser.OFPPacketOut(
                        datapath=datapath, buffer_id=ofproto.OFP_NO_BUFFER,
                        in_port=ofproto.OFPP_CONTROLLER, actions=actions, data=reply_pkt.data
                    )
                    datapath.send_msg(out)
                    return
                return

            # Dynamic IP Snooping: Cập nhật IP nguồn vào bảng ip_to_mac
            ip_pkt = pkt.get_protocol(ipv4.ipv4)
            if ip_pkt and ip_pkt.src and src:
                self.ip_to_mac[ip_pkt.src] = src

            # XỬ LÝ GÓI IP UNICAST & THIẾT LẬP ROUTE DỌC TUYẾN MẠNG
            if dst in self.host_locations:
                target_dpid, target_port = self.host_locations[dst]
                src_dpid, src_port = self.host_locations.get(src, (dpid, in_port))

                # Cài đặt flow rules toàn bộ tuyến đường
                self.install_path_flows(
                    src_mac=src, dst_mac=dst,
                    src_dpid=src_dpid, src_port=src_port,
                    dst_dpid=target_dpid, dst_port=target_port
                )

                # Packet-out gói tin đầu tiên về phía đích
                if target_dpid in self.datapaths:
                    target_dp = self.datapaths[target_dpid]
                    actions = [parser.OFPActionOutput(target_port)]
                    out = parser.OFPPacketOut(
                        datapath=target_dp, buffer_id=target_dp.ofproto.OFP_NO_BUFFER,
                        in_port=target_dp.ofproto.OFPP_CONTROLLER, actions=actions, data=msg.data
                    )
                    target_dp.send_msg(out)

        @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
        def port_status_handler(self, ev):
            """
            Xử lý sự kiện OFPT_PORT_STATUS (Bắt sự kiện đứt cáp / khôi phục liên kết vật lý).
            - Phát hiện trạng thái cổng: LINK DOWN hoặc LINK UP
            - Cập nhật đồ thị mạng (dynamic link matrix)
            - Tự động xóa flow cũ và tái định tuyến (Fast Reroute / Failover)
            - Lưu log sự kiện phục vụ audit và REST API
            """
            msg = ev.msg
            dp = msg.datapath
            ofproto = dp.ofproto
            dpid = dp.id
            desc = msg.desc
            port_no = desc.port_no
            reason = msg.reason

            # Dịch reason sang text
            reason_map = {
                ofproto.OFPPR_ADD: "ADD",
                ofproto.OFPPR_DELETE: "DELETE",
                ofproto.OFPPR_MODIFY: "MODIFY"
            }
            reason_str = reason_map.get(reason, f"UNKNOWN({reason})")

            # Kiểm tra trạng thái Link: bit OFPPS_LINK_DOWN trong desc.state
            is_link_down = bool(desc.state & ofproto.OFPPS_LINK_DOWN)
            is_port_down = bool(desc.config & ofproto.OFPPC_PORT_DOWN)
            link_status = "DOWN" if (is_link_down or is_port_down or reason == ofproto.OFPPR_DELETE) else "UP"

            event_time = time.time()
            event_record = {
                "timestamp": event_time,
                "dpid": dpid,
                "port_no": port_no,
                "port_name": desc.name.decode('utf-8') if isinstance(desc.name, bytes) else str(desc.name),
                "reason": reason_str,
                "status": link_status,
                "link_down": is_link_down or is_port_down
            }
            self.port_events_log.append(event_record)
            if len(self.port_events_log) > 100:
                self.port_events_log.pop(0)

            print(f"\n=======================================================")
            print(f"[SDN ALERT] OFPT_PORT_STATUS Event: Switch s{dpid} Port {port_no} ({event_record['port_name']})")
            print(f"            Reason: {reason_str} | Trạng thái: {link_status}")
            print(f"=======================================================")

            # Xác định các liên kết bị ảnh hưởng nối với cổng (dpid, port_no)
            affected_links = []
            for (u, v), p in list(self.original_links.items()):
                if u == dpid and p == port_no:
                    affected_links.append((u, v))

            if link_status == "DOWN":
                # ĐỨT CÁP: Gỡ liên kết khỏi self.links
                for (u, v) in affected_links:
                    print(f"[SDN Topology Alert] Phát hiện ĐỨT CÁP giữa Switch s{u} và Switch s{v}!")
                    # Xóa cả 2 chiều liên kết khỏi đồ thị định tuyến
                    self.links.pop((u, v), None)
                    self.links.pop((v, u), None)
                    # Xóa các flow đang chạy qua liên kết này và kích hoạt Instant Failover Reroute
                    self.delete_flows_for_link(u, v)

            elif link_status == "UP":
                # KHÔI PHỤC CÁP: Phục hồi lại liên kết vào self.links
                for (u, v) in affected_links:
                    print(f"[SDN Topology Recovery] Cáp giữa Switch s{u} và Switch s{v} đã KHÔI PHỤC thành công!")
                    if (u, v) in self.original_links:
                        self.links[(u, v)] = self.original_links[(u, v)]
                    if (v, u) in self.original_links:
                        self.links[(v, u)] = self.original_links[(v, u)]


if __name__ == "__main__":
    print("[Ryu Controller Main] Script này được khởi chạy qua lệnh: ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology")
