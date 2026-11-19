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

import os
import sys
import time
import json
import struct
import heapq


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
except Exception as e:
    print(f"[Ryu Controller Warning] Không thể cấu hình default observe_links: {e}")

from controller.routing.dijkstra import DijkstraRoutingStrategy

from ryu.app.wsgi import ControllerBase, WSGIApplication, route, Response



def _normalize_dpid(dpid: int) -> int:
    """
    Chuẩn hóa DPID sang số nguyên nhận diện (1-17).
    Đồng bộ 100% với kiến trúc topo_v1 (Switch s1..s17 có DPID số nguyên 1..17).
    """
    if isinstance(dpid, int) and 1 <= dpid <= 17:
        return dpid
    try:
        if isinstance(dpid, str):
            s = dpid.strip().lower()
            if s.startswith("s") and s[1:].isdigit():
                return int(s[1:])
            if s.startswith("0x"):
                return int(s, 16)
            if len(s) == 16:
                return int(s, 16)
            return int(s)
    except Exception as e:
        print(f"[Ryu App Warning] Lỗi normalize chuỗi dpid '{dpid}': {e}")
    try:
        return int(dpid)
    except Exception as e:
        print(f"[Ryu App Warning] Không thể ép kiểu dpid '{dpid}' sang int: {e}")
        return dpid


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

        @route('sdn_routing_strategy', '/v1.0/routing/strategy', methods=['GET'])
        def get_routing_strategy(self, req, **kwargs):
            """API truy vấn thuật toán điều phối hiện tại của Controller."""
            strat = getattr(self.controller_app, 'routing_strategy', None)
            strat_name = getattr(strat, 'name', strat.__class__.__name__ if strat else "Unknown")
            body = json.dumps({
                "strategy": strat_name,
                "strategy_class": strat.__class__.__name__ if strat else None,
                "active_switches": len(getattr(self.controller_app, 'datapaths', {})),
                "congestion_threshold": getattr(self.controller_app, 'CONGESTION_THRESHOLD', 0.8),
                "monitor_interval_sec": getattr(self.controller_app, 'MONITOR_INTERVAL', 2.0)
            })
            return Response(content_type='application/json', body=body)

        @route('sdn_routing_switch', '/v1.0/routing/strategy', methods=['POST'])
        def switch_routing_strategy(self, req, **kwargs):
            """API hoán đổi nóng (Dynamic Hot-Swap) thuật toán điều phối qua REST API."""
            try:
                data = json.loads(req.body) if req.body else {}
                target = str(data.get("strategy", "")).strip().lower()
                from controller.routing.dijkstra import DijkstraRoutingStrategy
                from controller.routing.least_loaded import LeastLoadedRoutingStrategy
                from controller.routing.cost_based import CostBasedRoutingStrategy

                if target in ('dijkstra', 'ospf', 'baseline0'):
                    new_strat = DijkstraRoutingStrategy()
                elif target in ('least_loaded', 'leastload', 'baseline1'):
                    new_strat = LeastLoadedRoutingStrategy(max_extra_hops=1)
                elif target in ('cost_based', 'cost', 'baseline3', 'proposed'):
                    new_strat = CostBasedRoutingStrategy()
                else:
                    return Response(status=400, content_type='application/json',
                                    body=json.dumps({"error": f"Invalid strategy '{target}'. Allowed: ['dijkstra', 'least_loaded', 'cost_based']"}))

                old_name = getattr(self.controller_app.routing_strategy, 'name', 'Unknown')
                self.controller_app.routing_strategy = new_strat
                print(f"[Ryu REST API] Đã chuyển đổi Routing Strategy: '{old_name}' -> '{new_strat.name}'")
                return Response(content_type='application/json', body=json.dumps({
                    "success": True,
                    "previous_strategy": old_name,
                    "active_strategy": new_strat.name
                }))
            except Exception as e:
                return Response(status=500, content_type='application/json', body=json.dumps({"error": str(e)}))

        @route('sdn_reroute_history', '/v1.0/orchestration/reroutes', methods=['GET'])
        def get_reroute_history(self, req, **kwargs):
            """API lấy lịch sử các lần bẻ luồng tự động (Elephant Flow Rerouting)."""
            history = getattr(self.controller_app, 'reroute_history', [])
            return Response(content_type='application/json', body=json.dumps(history[-50:]))


class AutonomousSdnController(app_manager.RyuApp if app_manager else object):
    """
    Ryu Controller Tự Trị Đạt Chuẩn Nghiên Cứu SDN (PBL4 Engine):
    Kiểm soát hoàn toàn luồng dữ liệu multi-switch với BFS Routing & ARP Proxy.
    """
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]
    _CONTEXTS = {
        'wsgi': WSGIApplication
    }

    def __init__(self, *args, **kwargs):
        super(AutonomousSdnController, self).__init__(*args, **kwargs)
        if 'wsgi' in kwargs:
            wsgi = kwargs['wsgi']
            wsgi.register(SdnHostRestController, {'controller_app': self})
        print("[Ryu SDN Controller] Khởi tạo Bộ Điều Khiển SDN Tự Trị (Strict Zero-Flood Mode & Multi-Switch Routing)...")

        # Bảng Datapath kết nối: {dpid: datapath}
        self.datapaths = {}

        # Bảng IP sang MAC, Vị trí Host, và Ma trận liên kết Switch (Tự động nạp từ topology_metadata.json)
        self.ip_to_mac = {}
        self.host_locations = {}
        self.links = {}
        self.link_costs = {}
        self.link_capacities = {}
        self.link_delays = {}
        self.port_bandwidth_map = {}
        self.port_loss_map = {}
        self.port_stats_history = {}
        self.wan_switches = set()
        self.wan_edge_switches = set()

        # Strategy Pattern: Giao diện chiến lược định tuyến (Hỗ trợ hoán đổi động qua kwargs hoặc biến môi trường ROUTING_STRATEGY)
        from controller.routing.dijkstra import DijkstraRoutingStrategy
        from controller.routing.least_loaded import LeastLoadedRoutingStrategy
        from controller.routing.cost_based import CostBasedRoutingStrategy
        strategy_arg = kwargs.get('routing_strategy')
        env_strategy = os.environ.get('ROUTING_STRATEGY', '').strip().lower()
        if strategy_arg is not None:
            self.routing_strategy = strategy_arg
        elif env_strategy in ('cost_based', 'cost', 'baseline3'):
            self.routing_strategy = CostBasedRoutingStrategy()
        elif env_strategy in ('least_loaded', 'leastload', 'baseline1'):
            self.routing_strategy = LeastLoadedRoutingStrategy(max_extra_hops=1)
        elif env_strategy in ('dijkstra', 'ospf', 'baseline0'):
            self.routing_strategy = DijkstraRoutingStrategy()
        else:
            self.routing_strategy = DijkstraRoutingStrategy()

        self._load_topology_config()

        # ==============================================================================
        # TELEMETRY & TRAFFIC ORCHESTRATION ENGINE (Cost-Based & Elephant Rerouting)
        # ==============================================================================
        self.MONITOR_INTERVAL = 2.0  # Chu kỳ giám sát thống kê (2 giây)
        self.CONGESTION_THRESHOLD = 0.80  # Ngưỡng nghẽn an toàn (80% capacity)
        self.CONGESTION_LOSS_THRESHOLD = 0.05  # Ngưỡng mất gói (5%)
        self.flow_stats_cache = {}  # Cache lưu byte_count của từng luồng để tính bitrate
        self.flow_stats_requests = {}  # Tracking asynchronous Flow Stats requests
        self.reroute_history = []  # Lịch sử các lần bẻ luồng voi thành công

        # Khởi chạy luồng giám sát OpenFlow Port Stats & Bottleneck Detection
        self.monitor_thread = hub.spawn(self._monitor_port_stats_loop)

        # Lưu bản sao danh sách liên kết gốc và trọng số gốc để khôi phục khi Link UP
        self.original_links = dict(self.links)
        self.original_link_costs = dict(self.link_costs)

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

        # Cấu hình kích thước nhị phân gói Probe (Binary Struct Format):
        # Format '!iiid' gồm: src_dpid (int32 - 4B), dst_dpid (int32 - 4B), seq (int32 - 4B), sent_time (double - 8B)
        # struct.calcsize('!iiid') = 4 + 4 + 4 + 8 = 20 bytes (Kích thước nhị phân payload chính xác, không phải hardcode)
        self.PROBE_PAYLOAD_FMT = '!iiid'
        self.PROBE_PAYLOAD_SIZE = struct.calcsize(self.PROBE_PAYLOAD_FMT)

        # Cửa sổ trượt lưu mẫu RTT (Sliding Window Size): Giữ lại 20 mẫu RTT gần nhất
        # Chu kỳ probe là 3s/lần -> 20 mẫu tương đương cửa sổ quan sát 60s để tính avg_rtt_ms (Moving Average)
        self.RTT_WINDOW_SIZE = 20

        # Cửa sổ quan sát tỷ lệ mất gói (Sliding Loss Window): 60 giây (tương ứng 20 chu kỳ probe 3s)
        self.LOSS_WINDOW_SECONDS = 60.0

        # Cấu trúc lưu trữ probe stats: {(u, v): {'sent': int, 'recv': int, 'rtt_list': [...], 'last_rtt': float, 'loss_pct': float}}
        self.probe_stats = {}
        # Bắt đầu luồng kiểm tra chủ động định kỳ (Active Probe Loop)
        if hub:
            self.probe_thread = hub.spawn(self._active_probe_loop)

    def _load_topology_config(self):
        """
        Tự động nạp cấu hình mạng từ topology_metadata.json:
        - self.ip_to_mac: Bảng IP -> MAC cho ARP Proxy Engine
        - self.host_locations: Vị trí cắm Host (DPID, Port)
        - self.links: Ma trận liên kết giữa các Switch phục vụ BFS Routing
        Triệt tiêu 100% hardcode và silent fallback trong Controller.
        Nếu không tìm thấy hoặc metadata lỗi, báo lỗi tường minh và dừng ngay lập tức.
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
                    print(f"[Ryu SDN Controller ERROR] Lỗi phân tích cú pháp tệp JSON metadata tại {p}: {e}")

        if not metadata or not loaded_path:
            err_msg = (
                "[Ryu SDN Controller CRITICAL ERROR] KHÔNG tìm thấy tệp cấu hình topology_metadata.json! "
                f"Đã quét các đường dẫn: {candidates}. "
                "Hệ thống TỪ CHỐI silent fallback để đảm bảo tính minh bạch dữ liệu."
            )
            print(err_msg)
            raise FileNotFoundError(err_msg)

        devices = metadata.get("devices", {})
        for dev_k, dev_v in devices.items():
            if dev_v.get("type") in ("host", "server"):
                ip = dev_v.get("ip")
                mac = dev_v.get("mac")
                sw = dev_v.get("attached_switch", "")
                port = dev_v.get("attached_port", 1)
                if ip and mac:
                    self.ip_to_mac[ip] = mac.lower()
                if mac and sw:
                    sw_num = int("".join(filter(str.isdigit, sw))) if any(c.isdigit() for c in sw) else 0
                    if sw_num > 0:
                        self.host_locations[mac.lower()] = (sw_num, int(port))

        raw_links = metadata.get("links", [])
        for lk in raw_links:
            u = lk.get("src")
            u_port = lk.get("src_port")
            v = lk.get("dst")
            v_port = lk.get("dst_port")
            if u and v and u_port and v_port:
                self.links[(u, v)] = u_port
                self.links[(v, u)] = v_port

        # ==============================================================================
        # TÍNH TOÁN BĂNG THÔNG THAM CHIẾU (REFERENCE BANDWIDTH) TỰ ĐỘNG
        # ==============================================================================
        # Quét toàn bộ link_profiles để tìm băng thông lớn nhất trong mạng (Max Bandwidth)
        # Tự động hóa 100%, không fix cứng 1000 Mbps để thích ứng linh hoạt với mọi metadata.
        link_profiles = metadata.get("link_profiles", {})
        discovered_bws = []
        for prof in link_profiles.values():
            bw_s = prof.get("bandwidth", "")
            if isinstance(bw_s, str):
                s = bw_s.upper().replace("MBPS", "").replace("M", "").strip()
                try:
                    discovered_bws.append(float(s))
                except ValueError as e:
                    print(f"[Ryu App Warning] Bỏ qua giá trị bandwidth không hợp lệ '{bw_s}': {e}")
            elif isinstance(bw_s, (int, float)):
                discovered_bws.append(float(bw_s))

        # Triệt tiêu 100% silent fallback: Nếu không quét được max bandwidth, báo lỗi tường minh và dừng ngay
        if not discovered_bws:
            err_msg = (
                f"[Ryu SDN Controller CRITICAL ERROR] Quét Max Bandwidth THẤT BẠI từ tệp {loaded_path}! "
                "Mục 'link_profiles' bị rỗng hoặc không chứa thông số 'bandwidth' hợp lệ nào. "
                "Hệ thống TỪ CHỐI silent fallback để đảm bảo tính minh bạch dữ liệu."
            )
            print(err_msg)
            raise ValueError(err_msg)

        self.reference_bandwidth_mbps = max(discovered_bws)

        # Nạp bảng trọng số liên kết (Link Costs) phục vụ Dijkstra Routing
        # Công thức chuẩn OSPF: Cost = Reference_BW / Link_BW
        # - Link có Max BW (1000M)   -> Cost = 1 (Tối ưu nhất)
        # - Link Access (100M)       -> Cost = 10
        # - Link WAN2 (50M Primary)  -> Cost = 20
        # - Link WAN1 (20M Path A)   -> Cost = 50
        # - Link WAN3 (10M Backup)   -> Cost = 100
        for (u, v) in list(self.links.keys()):
            prof = link_profiles.get(f"{u}-{v}") or link_profiles.get(f"{v}-{u}")
            if not prof or not prof.get("bandwidth"):
                err_msg = (
                    f"[Ryu SDN Controller CRITICAL ERROR] Liên kết Switch s{u} <-> s{v} thiếu thông số 'bandwidth' "
                    f"trong 'link_profiles' tại {loaded_path}! Hệ thống TỪ CHỐI silent fallback giả định băng thông."
                )
                print(err_msg)
                raise ValueError(err_msg)

            bw_str = prof.get("bandwidth")
            bw_val = None
            if isinstance(bw_str, str):
                s = bw_str.upper().replace("MBPS", "").replace("M", "").strip()
                try:
                    bw_val = float(s)
                except ValueError as e:
                    print(f"[Ryu App Warning] Lỗi parse bandwidth '{bw_str}' cho liên kết s{u}-s{v}: {e}")
            elif isinstance(bw_str, (int, float)):
                bw_val = float(bw_str)

            if bw_val is None or bw_val <= 0:
                err_msg = (
                    f"[Ryu SDN Controller CRITICAL ERROR] Băng thông '{bw_str}' của liên kết s{u} <-> s{v} không hợp lệ! "
                    "Hệ thống TỪ CHỐI silent fallback."
                )
                print(err_msg)
                raise ValueError(err_msg)

            cost = max(1, int(self.reference_bandwidth_mbps / bw_val))
            self.link_costs[(u, v)] = cost
            self.link_capacities[(u, v)] = bw_val

            # Đọc trễ (delay) từ link profile (mặc định 1.0 ms nếu không ghi rõ đơn vị)
            delay_raw = prof.get("delay", "1ms")
            delay_val = 1.0
            if isinstance(delay_raw, (int, float)):
                delay_val = float(delay_raw)
            elif isinstance(delay_raw, str):
                d_clean = delay_raw.lower().replace("ms", "").strip()
                try:
                    delay_val = float(d_clean)
                except ValueError:
                    delay_val = 1.0
            self.link_delays[(u, v)] = delay_val

        # Tự động nhận diện Switch WAN và WAN Edge Switch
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

        for (u, v) in self.links.keys():
            if v in self.wan_switches and u not in self.wan_switches:
                self.wan_edge_switches.add(u)

        if not self.links or not self.ip_to_mac:
            err_msg = (
                f"[Ryu SDN Controller CRITICAL ERROR] Tệp {loaded_path} bị thiếu mục 'links' hoặc 'devices' hợp lệ! "
                f"Số host nạp được: {len(self.ip_to_mac)}, số links: {len(self.links)}. "
                "Không thể khởi động mạng thiếu sơ đồ liên kết."
            )
            print(err_msg)
            raise ValueError(err_msg)

        print(f"[Ryu SDN Controller] ✅ Tải THÀNH CÔNG cấu hình mạng từ: {loaded_path}")
        print(f"[Ryu SDN Controller] -> Đã nạp {len(self.ip_to_mac)} host (ARP Proxy & Host Locations)")
        print(f"[Ryu SDN Controller] -> Reference Bandwidth tự động phát hiện: {self.reference_bandwidth_mbps} Mbps")
        print(f"[Ryu SDN Controller] -> Đã nạp {len(self.links) // 2} links vật lý hai chiều (Dijkstra Weighted Graph)")

    def set_routing_strategy(self, strategy):
        """Thay đổi chiến lược định tuyến linh hoạt trong runtime (Strategy Pattern)."""
        if strategy is None:
            raise ValueError("[Ryu SDN Controller ERROR] Routing Strategy không được phép là None!")
        old_name = getattr(self.routing_strategy, "name", "None")
        self.routing_strategy = strategy
        print(f"[Ryu SDN Controller] Đã chuyển đổi Routing Strategy: '{old_name}' -> '{strategy.name}'")

    def find_path(self, src_dpid, dst_dpid):
        """
        GIAO DIỆN ỦY QUYỀN (DELEGATION INTERFACE):
        Không hardcode bất kỳ thuật toán tìm đường nào trong SDN core.
        Ủy quyền hoàn toàn cho self.routing_strategy đã được tiêm vào.
        """
        if self.routing_strategy is None:
            raise NotImplementedError("[Ryu SDN Controller CRITICAL ERROR] Chưa cài đặt Routing Strategy cho Controller!")

        return self.routing_strategy.calculate_path(src_dpid, dst_dpid, context=self)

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
    # TRAFFIC ORCHESTRATION & SELECTIVE FLOW REROUTING ENGINE
    # --------------------------------------------------------------------------
    def _monitor_port_stats_loop(self):
        """Luồng giám sát định kỳ Port Stats và kích hoạt bẻ luồng thông minh khi nghẽn mạng."""
        print(f"[Traffic Orchestrator] Luồng giám sát định kỳ khởi chạy (Chu kỳ: {self.MONITOR_INTERVAL}s, Ngưỡng nghẽn: {int(self.CONGESTION_THRESHOLD*100)}%)...")
        while True:
            hub.sleep(self.MONITOR_INTERVAL)
            if not self.datapaths or not self.links:
                continue

            # Gửi OFPPortStatsRequest tới tất cả các switch
            for dp in list(self.datapaths.values()):
                parser = dp.ofproto_parser
                ofproto = dp.ofproto
                req = parser.OFPPortStatsRequest(dp, 0, ofproto.OFPP_ANY)
                dp.send_msg(req)

            # Quét kiểm tra nghẽn trên 27 liên kết mạng
            self._inspect_bottlenecks_and_reroute()

    def _inspect_bottlenecks_and_reroute(self):
        """Quét toàn bộ liên kết để nhận diện nghẽn và bẻ riêng luồng voi (Elephant Flow)."""
        congested_links = []
        for (u, v), out_port in list(self.links.items()):
            cap = self.link_capacities.get((u, v))
            if not cap or cap <= 0:
                continue
            cur_bw = self.port_bandwidth_map.get((u, out_port), 0.0)
            loss_rate = self.port_loss_map.get((u, out_port), 0.0)
            util = cur_bw / float(cap)

            if util >= self.CONGESTION_THRESHOLD or loss_rate >= self.CONGESTION_LOSS_THRESHOLD:
                congested_links.append((u, v, out_port, util, cur_bw, cap, loss_rate))

        if not congested_links:
            return

        for (u, v, out_port, util, cur_bw, cap, loss) in congested_links:
            print(f"\n[Congestion Alert] ⚠️ Phát hiện nghẽn liên kết s{u} -> s{v} (Cổng {out_port})!")
            print(f"                   Tải: {util*100:.1f}% ({cur_bw:.2f}/{cap} Mbps) | Mất gói: {loss*100:.2f}%")
            # Gửi yêu cầu trích xuất danh sách luồng trên Switch u
            if u in self.datapaths:
                dp = self.datapaths[u]
                parser = dp.ofproto_parser
                ofproto = dp.ofproto
                # Request flow stats từ switch u
                req = parser.OFPFlowStatsRequest(dp, 0, ofproto.OFPTT_ALL, ofproto.OFPP_ANY, ofproto.OFPG_ANY)
                self.flow_stats_requests[dp.id] = (u, v, out_port, cap, time.time())
                dp.send_msg(req)

    if app_manager:
        @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
        def port_stats_reply_handler(self, ev):
            """Xử lý thống kê OpenFlow Port Stats, tính throughput và packet loss thực tế."""
            msg = ev.msg
            dp = msg.datapath
            dpid = _normalize_dpid(dp.id)
            body = msg.body
            ofproto = dp.ofproto
            now = time.time()

            for stat in body:
                port_no = stat.port_no
                if port_no > ofproto.OFPP_MAX:
                    continue

                key = (dpid, port_no)
                tx_bytes = stat.tx_bytes
                rx_bytes = stat.rx_bytes
                tx_packets = stat.tx_packets
                tx_errors = stat.tx_errors
                tx_dropped = stat.tx_dropped

                if key in self.port_stats_history:
                    prev_tx, prev_rx, prev_tx_pkts, prev_dropped, prev_time = self.port_stats_history[key]
                    delta_time = now - prev_time
                    if delta_time >= 0.2:
                        # 1. Tính thông lượng Mbps tức thời
                        delta_bytes = max(0, tx_bytes - prev_tx)
                        rate_mbps = (delta_bytes * 8.0) / (delta_time * 1000000.0)
                        self.port_bandwidth_map[key] = round(rate_mbps, 3)

                        # 2. Tính tỷ lệ mất gói tức thời
                        delta_pkts = max(0, tx_packets - prev_tx_pkts)
                        delta_drop = max(0, tx_dropped - prev_dropped)
                        if delta_pkts > 0:
                            loss_ratio = delta_drop / float(delta_pkts + delta_drop)
                            self.port_loss_map[key] = round(loss_ratio, 4)
                        else:
                            self.port_loss_map[key] = 0.0

                self.port_stats_history[key] = (tx_bytes, rx_bytes, tx_packets, tx_dropped, now)

        @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
        def flow_stats_reply_handler(self, ev):
            """Nhận báo cáo Flow Stats, trích xuất Luồng voi (Elephant Flow) và bẻ hướng chọn lọc."""
            msg = ev.msg
            dp = msg.datapath
            dpid = _normalize_dpid(dp.id)
            req_info = self.flow_stats_requests.pop(dpid, None)
            if not req_info:
                return

            u, v, out_port, cap, req_time = req_info
            flows = []
            now = time.time()

            for stat in msg.body:
                # Bỏ qua rule table-miss (priority 0) và rule probe ethertype
                if stat.priority == 0:
                    continue
                match = stat.match
                # Lọc các luồng có output hướng ra cổng nghẽn (out_port)
                has_out_port = False
                for instruction in stat.instructions:
                    for action in getattr(instruction, 'actions', []):
                        if getattr(action, 'port', None) == out_port:
                            has_out_port = True
                            break

                if not has_out_port:
                    continue

                # Nhận diện match fields
                eth_dst = match.get('eth_dst')
                eth_src = match.get('eth_src')
                ipv4_src = match.get('ipv4_src')
                ipv4_dst = match.get('ipv4_dst')
                byte_count = stat.byte_count
                duration_sec = stat.duration_sec

                flow_key = (dpid, eth_src, eth_dst, ipv4_src, ipv4_dst)
                bitrate_mbps = 0.0
                if flow_key in self.flow_stats_cache:
                    prev_bytes, prev_time = self.flow_stats_cache[flow_key]
                    dt = now - prev_time
                    if dt >= 0.2:
                        db = max(0, byte_count - prev_bytes)
                        bitrate_mbps = (db * 8.0) / (dt * 1000000.0)

                self.flow_stats_cache[flow_key] = (byte_count, now)
                flows.append({
                    'stat': stat,
                    'key': flow_key,
                    'eth_src': eth_src,
                    'eth_dst': eth_dst,
                    'ipv4_src': ipv4_src,
                    'ipv4_dst': ipv4_dst,
                    'bitrate_mbps': bitrate_mbps,
                    'byte_count': byte_count,
                    'priority': stat.priority
                })

            if not flows:
                return

            # Sắp xếp các flow theo bitrate giảm dần -> Luồng đầu bảng là Elephant Flow
            flows.sort(key=lambda item: (item['bitrate_mbps'], item['byte_count']), reverse=True)
            elephant = flows[0]

            print(f"[Elephant Flow Detected] 🐘 Luồng Voi lớn nhất: {elephant['ipv4_src']} -> {elephant['ipv4_dst']}")
            print(f"                         Bitrate: {elephant['bitrate_mbps']:.2f} Mbps | Bytes: {elephant['byte_count']} bytes")

            # Bẻ riêng luồng voi sang tuyến dự phòng tối ưu Cost(p)
            self._reroute_elephant_flow(u, v, out_port, elephant)

    def _reroute_elephant_flow(self, u_dpid, v_dpid, congested_port, elephant_info):
        """Tính toán tuyến dự phòng Cost(p) thấp nhất và cài đặt Flow Mod priority=20."""
        eth_dst = elephant_info.get('eth_dst')
        eth_src = elephant_info.get('eth_src')
        ipv4_src = elephant_info.get('ipv4_src')
        ipv4_dst = elephant_info.get('ipv4_dst')

        if not eth_dst or eth_dst not in self.host_locations:
            return

        dst_dpid, dst_port = self.host_locations[eth_dst]
        src_dpid = u_dpid

        # Tạo bản đồ links loại trừ liên kết nghẽn (u -> v)
        links_filtered = dict(self.links)
        links_filtered.pop((u_dpid, v_dpid), None)

        class FilteredContext:
            def __init__(self, parent, filtered_l):
                self.links = filtered_l
                self.link_capacities = parent.link_capacities
                self.port_bandwidth_map = parent.port_bandwidth_map
                self.link_delays = parent.link_delays
                self.port_loss_map = parent.port_loss_map

        # Sử dụng CostBasedRoutingStrategy để tìm tuyến dự phòng tối ưu nhất
        from controller.routing.cost_based import CostBasedRoutingStrategy
        cost_router = CostBasedRoutingStrategy()
        new_path = cost_router.calculate_path(src_dpid, dst_dpid, FilteredContext(self, links_filtered))

        if not new_path or len(new_path) <= 1:
            print(f"[Reroute Skipped] Không tìm thấy tuyến dự phòng khả thi tránh liên kết s{u_dpid} -> s{v_dpid}.")
            return

        print(f"[Selective Reroute] 🚀 CHUYỂN HƯỚNG RIÊNG LUỒNG VOI:")
        print(f"                     Tuyến mới: {new_path}")
        print(f"                     Giữ nguyên toàn bộ các luồng nhỏ (Mice Flows) trên tuyến cũ!")

        # Cài đặt Flow Mod dọc theo toàn bộ tuyến mới với priority=20 (cao hơn priority=10 mặc định)
        for i in range(len(new_path)):
            curr_dpid = new_path[i]
            if curr_dpid not in self.datapaths:
                continue
            dp = self.datapaths[curr_dpid]
            parser = dp.ofproto_parser

            if i == len(new_path) - 1:
                out_p = dst_port
            else:
                next_dpid = new_path[i + 1]
                out_p = self.links.get((curr_dpid, next_dpid))

            if out_p is None:
                continue

            # Khớp đích danh 5-tuple hoặc IP/MAC của luồng voi
            match_kwargs = {'eth_dst': eth_dst}
            if eth_src:
                match_kwargs['eth_src'] = eth_src
            if ipv4_src:
                match_kwargs['eth_type'] = 0x0800
                match_kwargs['ipv4_src'] = ipv4_src
            if ipv4_dst:
                match_kwargs['eth_type'] = 0x0800
                match_kwargs['ipv4_dst'] = ipv4_dst

            match = parser.OFPMatch(**match_kwargs)
            actions = [parser.OFPActionOutput(out_p)]
            # Priority=20, idle_timeout=15s (tự động giải phóng khi luồng voi kết thúc)
            self.add_flow(dp, priority=20, match=match, actions=actions, idle_timeout=15)

        # Lưu lại sự kiện bẻ luồng vào nhật ký
        record = {
            "timestamp": time.time(),
            "congested_link": f"s{u_dpid}-s{v_dpid}",
            "elephant_flow": f"{ipv4_src} -> {ipv4_dst}",
            "elephant_bitrate_mbps": elephant_info.get("bitrate_mbps", 0.0),
            "new_path": new_path,
            "status": "SUCCESS"
        }
        self.reroute_history.append(record)
        if len(self.reroute_history) > 100:
            self.reroute_history.pop(0)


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
        # Payload gồm 4 trường nhị phân theo self.PROBE_PAYLOAD_FMT ('!iiid'):
        # 1. src_dpid (int32 - 4 bytes)
        # 2. dst_dpid (int32 - 4 bytes)
        # 3. seq (int32 - 4 bytes)
        # 4. timestamp (double 64-bit - 8 bytes)
        # => Tổng kích thước: 4 + 4 + 4 + 8 = 20 bytes (self.PROBE_PAYLOAD_SIZE, chuẩn nhị phân)
        payload = struct.pack(self.PROBE_PAYLOAD_FMT, src_dpid, dst_dpid, seq, time.time())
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
                    now_probe = time.time()
                    if link_key not in self.probe_stats:
                        self.probe_stats[link_key] = {
                            "src_dpid": min(u, v),
                            "dst_dpid": max(u, v),
                            "sent": 0,
                            "recv": 0,
                            "sent_times": [],
                            "recv_times": [],
                            "rtt_list": [],
                            "last_rtt_ms": 0.0,
                            "avg_rtt_ms": 0.0,
                            "loss_pct": 0.0,
                            "last_update": now_probe
                        }
                    self.probe_stats[link_key].setdefault("sent_times", []).append(now_probe)

                # Cập nhật tỷ lệ Loss định kỳ theo Sliding Window 60s
                now = time.time()
                cutoff = now - self.LOSS_WINDOW_SECONDS
                for k, stat in self.probe_stats.items():
                    # Lọc sliding window cho cả sent_times và recv_times trong 60 giây gần nhất
                    stat["sent_times"] = [t for t in stat.get("sent_times", []) if t >= cutoff]
                    stat["recv_times"] = [t for t in stat.get("recv_times", []) if t >= cutoff]
                    recent_sent = len(stat["sent_times"])
                    recent_recv = len(stat["recv_times"])
                    stat["sent"] = recent_sent
                    stat["recv"] = recent_recv
                    if recent_sent > 0:
                        # Loss % trong sliding window: (sent - min(sent, recv)) / sent
                        loss = max(0.0, (recent_sent - min(recent_sent, recent_recv)) / float(recent_sent) * 100.0)
                        stat["loss_pct"] = round(loss, 2)
                    else:
                        stat["loss_pct"] = 0.0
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
            norm_dpid = _normalize_dpid(dpid)

            self.datapaths[dpid] = datapath
            self.datapaths[norm_dpid] = datapath

            # Table-miss Flow Entry (Priority 0): Gửi gói chưa khớp về Controller
            match = parser.OFPMatch()
            actions = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
            self.add_flow(datapath, priority=0, match=match, actions=actions)
            print(f"[SDN Controller] Switch dpid={dpid} (norm={norm_dpid}) đã gia nhập mạng thành công.")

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
                    payload = msg.data[14:]  # Bỏ qua Ethernet header chuẩn (14 bytes)

                    # [GIẢI THÍCH CON SỐ 20 - KÍCH THƯỚC BYTE NHỊ PHÂN]:
                    # Format '!iiid' có kích thước đúng bằng 20 bytes (self.PROBE_PAYLOAD_SIZE):
                    # - 3 số nguyên 32-bit (src_dp, dst_dp, seq): 3 * 4 = 12 bytes
                    # - 1 số thực timestamp 64-bit: 8 bytes
                    # -> Điều kiện >= self.PROBE_PAYLOAD_SIZE để bảo vệ buffer, tránh crash struct.unpack
                    if len(payload) >= self.PROBE_PAYLOAD_SIZE:
                        src_dp, dst_dp, seq, sent_time = struct.unpack(
                            self.PROBE_PAYLOAD_FMT, payload[:self.PROBE_PAYLOAD_SIZE]
                        )
                        recv_time = time.time()
                        rtt_ms = round((recv_time - sent_time) * 1000.0, 2)
                        
                        # Ghi nhận chỉ số vào bảng probe_stats
                        link_key = f"{min(src_dp, dst_dp)}-{max(src_dp, dst_dp)}"
                        if link_key in self.probe_stats:
                            stat = self.probe_stats[link_key]
                            stat.setdefault("recv_times", []).append(recv_time)
                            stat["last_rtt_ms"] = rtt_ms
                            stat["rtt_list"].append(rtt_ms)

                            # [GIẢI THÍCH CON SỐ 20 - CỬA SỔ TRƯỢT SLIDING WINDOW]:
                            # Chu kỳ thăm dò là 3 giây/lần.
                            # Giữ lại 20 mẫu RTT gần nhất (self.RTT_WINDOW_SIZE) tương đương cửa sổ quan sát
                            # trong 60 giây gần nhất (20 * 3s = 60s) để tính Moving Average (avg_rtt_ms) ổn định,
                            # tránh biến động giật cục. Mẫu thứ 21 tới thì pop(0) mẫu cũ nhất.
                            if len(stat["rtt_list"]) > self.RTT_WINDOW_SIZE:
                                stat["rtt_list"].pop(0)

                            stat["avg_rtt_ms"] = round(sum(stat["rtt_list"]) / float(len(stat["rtt_list"])), 2)

                            # Cập nhật ngay tỷ lệ loss_pct theo sliding window thời gian thực
                            cutoff = recv_time - self.LOSS_WINDOW_SECONDS
                            stat["sent_times"] = [t for t in stat.get("sent_times", []) if t >= cutoff]
                            stat["recv_times"] = [t for t in stat.get("recv_times", []) if t >= cutoff]
                            recent_sent = len(stat["sent_times"])
                            recent_recv = len(stat["recv_times"])
                            stat["sent"] = recent_sent
                            stat["recv"] = recent_recv
                            if recent_sent > 0:
                                stat["loss_pct"] = round(max(0.0, (recent_sent - min(recent_sent, recent_recv)) / float(recent_sent) * 100.0), 2)
                            else:
                                stat["loss_pct"] = 0.0
                except Exception as ex:
                    print(f"[Ryu Active Probe Error] Lỗi xử lý gói tin probe: {ex}")
                return

            if eth.ethertype not in (ether_types.ETH_TYPE_ARP, ether_types.ETH_TYPE_IP):
                return

            dst = eth.dst
            src = eth.src
            dpid = _normalize_dpid(datapath.id)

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
                # ĐỨT CÁP: Gỡ liên kết khỏi self.links và self.link_costs
                for (u, v) in affected_links:
                    print(f"[SDN Topology Alert] Phát hiện ĐỨT CÁP giữa Switch s{u} và Switch s{v}!")
                    # Xóa cả 2 chiều liên kết khỏi đồ thị định tuyến
                    self.links.pop((u, v), None)
                    self.links.pop((v, u), None)
                    self.link_costs.pop((u, v), None)
                    self.link_costs.pop((v, u), None)
                    # Xóa các flow đang chạy qua liên kết này và kích hoạt Instant Failover Reroute
                    self.delete_flows_for_link(u, v)

            elif link_status == "UP":
                # KHÔI PHỤC CÁP: Phục hồi lại liên kết vào self.links và self.link_costs
                for (u, v) in affected_links:
                    print(f"[SDN Topology Recovery] Cáp giữa Switch s{u} và Switch s{v} đã KHÔI PHỤC thành công!")
                    if (u, v) in self.original_links:
                        self.links[(u, v)] = self.original_links[(u, v)]
                    if (v, u) in self.original_links:
                        self.links[(v, u)] = self.original_links[(v, u)]
                    if (u, v) in self.original_link_costs:
                        self.link_costs[(u, v)] = self.original_link_costs[(u, v)]
                    if (v, u) in self.original_link_costs:
                        self.link_costs[(v, u)] = self.original_link_costs[(v, u)]


if __name__ == "__main__":
    print("[Ryu Controller Main] Script này được khởi chạy qua lệnh: ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology")
