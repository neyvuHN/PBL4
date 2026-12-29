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
import logging

logger = logging.getLogger("AutonomousSdnController")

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
    logger.warning(f"[Ryu Controller Warning] Không thể cấu hình default observe_links: {e}")

from ryu.app.wsgi import ControllerBase, WSGIApplication, route, Response
WSGI_AVAILABLE = True

from controller.routing.dijkstra import DijkstraRoutingStrategy
from network.dpid_utils import parse_dpid as _parse_dpid

def _normalize_dpid(dpid) -> int:
    """
    Chuẩn hóa DPID sang số nguyên dương nhận diện (Topology-Agnostic).
    Hỗ trợ int, hex string ('000000000000000c', '0x0c'), switch name ('s12', 'sw_spine_1', 'leaf1').
    Tra cứu động từ topology_metadata.json qua _parse_dpid, từ chối dữ liệu không hợp lệ
    (Fail-Fast theo Principle VIII & XI, cấm tuyệt đối except: pass).
    """
    if isinstance(dpid, int) and dpid > 0:
        return dpid

    if dpid is not None:
        try:
            _, int_val, _ = _parse_dpid(dpid)
            if int_val > 0:
                return int_val
        except ValueError as e:
            logger.debug(f"[Ryu App Debug] _parse_dpid không tìm thấy '{dpid}' trong metadata: {e}")

    if isinstance(dpid, str):
        s = dpid.strip().lower()
        try:
            if s.startswith("s") and s[1:].isdigit():
                val = int(s[1:])
            elif s.startswith("0x"):
                val = int(s, 16)
            elif len(s) == 16:
                val = int(s, 16)
            else:
                val = int(s)
            if val > 0:
                return val
            logger.warning(f"[Ryu App Warning] DPID chuỗi '{dpid}' được parse ra số không dương: {val}")
        except ValueError as e:
            logger.warning(f"[Ryu App Warning] Không thể parse chuỗi dpid '{dpid}' sang int: {e}")

    try:
        val = int(dpid)
        if val > 0:
            return val
        logger.warning(f"[Ryu App Warning] DPID ép kiểu '{dpid}' ra số không dương: {val}")
    except (ValueError, TypeError) as e:
        logger.warning(f"[Ryu App Warning] Lỗi ép kiểu dpid '{dpid}' sang int: {e}")

    # FAIL-FAST: Ném ngoại lệ, từ chối silent fallback trả về dữ liệu rác
    raise ValueError(f"[DPID Parse Error] Không thể chuẩn hóa DPID hợp lệ từ giá trị: {dpid!r}")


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

        @route('sdn_active_routes', '/v1.0/topology/active_routes', methods=['GET'])
        def get_active_routes(self, req, **kwargs):
            """Xuất các tuyến đường SDN thực tế đang hoạt động trực tiếp từ Controller (Single Source of Truth)."""
            routes = getattr(self.controller_app, 'get_installed_routes_report', lambda: [])()
            body = json.dumps(routes)
            return Response(content_type='application/json', body=body)

        @route('sdn_telemetry_summary', '/v1.0/telemetry/summary', methods=['GET'])
        def get_telemetry_summary(self, req, **kwargs):
            """
            REST API đo đạc bậc cao tập trung (High-Level Telemetry API - Bước 7).
            Cung cấp sẵn thông lượng per-port delta, metrics theo tuyến (path bandwidth, RTT, loss, bottleneck)
            trực tiếp từ Control Plane trong 1 request duy nhất thay vì quét 17 Switch riêng lẻ.
            """
            summary = getattr(self.controller_app, 'get_telemetry_summary_report', lambda: {})()
            body = json.dumps(summary)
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
                    self.logger.error(f"[Ryu SDN Controller] Lỗi đăng ký SdnHostRestController: {e}", exc_info=True)
        self.logger.info("[Ryu SDN Controller] Khởi tạo Bộ Điều Khiển SDN Tự Trị (Strict Zero-Flood Mode & Multi-Switch Routing)...")

        # Bảng Datapath kết nối: {dpid: datapath}
        self.datapaths = {}

        # Bảng IP sang MAC, Vị trí Host, và Ma trận liên kết Switch (Tự động nạp từ topology_metadata.json)
        self.ip_to_mac = {}
        self.host_locations = {}
        self.links = {}
        self.link_costs = {}
        self.link_capacities = {}
        self.port_capacities = {}
        self.link_delays = {}
        self._warned_unknown_ports = set()

        # Strategy Pattern: Giao diện chiến lược định tuyến (Mặc định: DijkstraRoutingStrategy)
        self.routing_strategy = kwargs.get('routing_strategy', DijkstraRoutingStrategy())

        self._load_topology_config()

        # Lưu bản sao danh sách liên kết gốc và trọng số gốc để khôi phục khi Link UP
        self.original_links = dict(self.links)
        self.original_link_costs = dict(self.link_costs)
        self.original_link_capacities = dict(self.link_capacities)
        self.original_link_delays = dict(self.link_delays)
        # Tập cổng liên kết giữa các switch (Topology-Agnostic, Principle XI):
        # Dùng để chặn PacketIn từ switch trung chuyển ghi đè nhầm vị trí host biên.
        self.inter_switch_ports = {
            (u, int(port)) for (u, _v), port in self.original_links.items()
        }

        # Lịch sử các sự kiện PORT_STATUS (phục vụ giám sát, audit và REST API)
        self.port_events_log = []
        # Generation token theo (dpid, port_no) để debounce Link-UP chống port bounce flapping
        self._port_link_epoch = {}

        # Danh sách các luồng đã định tuyến: {(src_mac, dst_mac): {'path': [...], 'src_info': (dpid, port), 'dst_info': (dpid, port)}}
        self.installed_routes = {}

        # ==============================================================================
        # ACTIVE PROBING ENGINE (PBL4 Tier 3 Criterion)
        # ==============================================================================
        # Ethertype dành riêng cho gói đo kiểm Probe RTT/Loss (0x07C3)
        self.PROBE_ETHERTYPE = 0x07C3 # header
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

        # ==============================================================================
        # CONTROL PLANE HIGH-LEVEL TELEMETRY ENGINE (BƯỚC 7)
        # ==============================================================================
        # Lưu trữ delta throughput tức thời: {dpid: {port_no: {'bandwidth_mbps': float, 'utilization_pct': float, 'loss_pct': float}}}
        self.port_throughput_map = {}
        self.prev_port_stats = {}  # {f"{dpid}_{port_no}": (rx_bytes, tx_bytes, time, rx_pkts, tx_pkts, rx_drop, tx_drop)}
        self.telemetry_summary_cache = {
            "timestamp": time.time(),
            "is_connected": True,
            "active_switches": 0,
            "max_bandwidth_mbps": 0.0,
            "packet_loss": 0.0,
            "port_bandwidth_map": {},
            "port_utilization_map": {},
            "port_loss_map": {},
            "top_heavy_flows": []
        }
        if hub:
            self.telemetry_thread = hub.spawn(self._telemetry_monitor_loop)

    @staticmethod
    def _parse_bandwidth_mbps(raw_bw):
        """Parse bandwidth string/number from metadata to Mbps float, or return None if invalid."""
        if isinstance(raw_bw, bool):
            return None
        if isinstance(raw_bw, (int, float)):
            val = float(raw_bw)
            return val if val > 0 else None
        if isinstance(raw_bw, str):
            s = raw_bw.upper().strip()
            try:
                if s.endswith("GBPS") or s.endswith("G"):
                    num = s.replace("GBPS", "").replace("G", "").strip()
                    val = float(num) * 1000.0
                elif s.endswith("MBPS") or s.endswith("M"):
                    num = s.replace("MBPS", "").replace("M", "").strip()
                    val = float(num)
                else:
                    val = float(s)
                return val if val > 0 else None
            except ValueError:
                return None
        return None

    def _load_topology_config(self):
        """
        Tự động nạp cấu hình mạng từ TOPOLOGY_METADATA_PATH hoặc topology_metadata.json:
        - self.ip_to_mac: Bảng IP -> MAC cho ARP Proxy Engine
        - self.host_locations: Vị trí cắm Host (DPID, Port)
        - self.links: Ma trận liên kết giữa các Switch phục vụ BFS Routing
        Triệt tiêu 100% hardcode và silent fallback trong Controller.
        Nếu không tìm thấy hoặc metadata lỗi, báo lỗi tường minh và dừng ngay lập tức.
        """
        metadata = None
        env_meta_path = os.getenv("TOPOLOGY_METADATA_PATH", "").strip()
        if env_meta_path:
            candidates = [os.path.abspath(env_meta_path)]
        else:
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
                    self.logger.error(f"[Ryu SDN Controller ERROR] Lỗi phân tích cú pháp tệp JSON metadata tại {p}: {e}", exc_info=True)

        if not metadata or not loaded_path:
            err_msg = (
                "[Ryu SDN Controller CRITICAL ERROR] KHÔNG tìm thấy tệp cấu hình topology_metadata.json! "
                f"Đã quét các đường dẫn: {candidates}. "
                "Hệ thống TỪ CHỐI silent fallback để đảm bảo tính minh bạch dữ liệu."
            )
            self.logger.critical(err_msg)
            raise FileNotFoundError(err_msg)

        devices = metadata.get("devices", {})
        for dev_k, dev_v in devices.items():
            # Nhận diện Host dựa trên Năng lực kỹ thuật (Capability Duck-Typing)
            # Không phụ thuộc vào chuỗi nhãn type ("host", "server", "cloud", "traffic_gen")
            if "ip" in dev_v and "mac" in dev_v and "dpid" not in dev_v:
                ip = str(dev_v.get("ip", "")).strip()
                mac = str(dev_v.get("mac", "")).strip()
                sw = dev_v.get("attached_switch", "")
                if "attached_port" not in dev_v:
                    raise KeyError(f"Thiết bị endpoint '{dev_k}' thiếu thuộc tính bắt buộc 'attached_port' trong metadata (Principle VIII.1 & X.3)!")
                port = int(dev_v["attached_port"])
                if ip and mac:
                    clean_ip = ip.split("/")[0]
                    self.ip_to_mac[clean_ip] = mac.lower()
                    self.ip_to_mac[ip] = mac.lower()
                if mac and sw:
                    try:
                        sw_num = _normalize_dpid(sw)
                        self.host_locations[mac.lower()] = (sw_num, port)
                        raw_host_bw = dev_v.get("bandwidth")
                        if raw_host_bw is not None:
                            host_bw = self._parse_bandwidth_mbps(raw_host_bw)
                            if host_bw is not None:
                                self.port_capacities[(sw_num, port)] = host_bw
                            else:
                                self.logger.warning(f"[Ryu App Warning] Băng thông '{raw_host_bw}' của endpoint '{dev_k}' không hợp lệ.")
                    except ValueError as e:
                        self.logger.warning(f"[Ryu App Warning] Bỏ qua host location do DPID không hợp lệ: {e}")
            elif "dpid" in dev_v:
                # Đăng ký Gateway IP của switch cho SDN Distributed Gateway ARP Proxy
                gw_ip = dev_v.get("gateway_ip")
                if gw_ip:
                    clean_gw = str(gw_ip).strip().split("/")[0]
                    try:
                        sw_num = _normalize_dpid(dev_k)
                        sw_int = int(sw_num)
                        # Ưu tiên đọc gateway_mac trực tiếp từ metadata (SSOT - Principle X).
                        # Nếu metadata không khai báo gateway_mac, sinh MAC chuẩn 6-octet theo DPID
                        configured_gw_mac = dev_v.get("gateway_mac")
                        if configured_gw_mac:
                            gw_mac = str(configured_gw_mac).strip().lower()
                        else:
                            gw_mac = f"00:00:{(sw_int >> 16) & 0xff:02x}:{(sw_int >> 8) & 0xff:02x}:{sw_int & 0xff:02x}:fe"
                        self.ip_to_mac[clean_gw] = gw_mac
                        self.ip_to_mac[str(gw_ip).strip()] = gw_mac
                    except ValueError as e:
                        self.logger.warning(f"[Ryu App Warning] Bỏ qua gateway_ip của switch do DPID không hợp lệ: {e}")

        raw_links = metadata.get("links", [])
        for lk in raw_links:
            raw_u = str(lk.get("src", "")).strip()
            raw_v = str(lk.get("dst", "")).strip()
            u_port = lk.get("src_port")
            v_port = lk.get("dst_port")
            if raw_u and raw_v and u_port is not None and v_port is not None:
                u_dev = devices.get(raw_u, {})
                v_dev = devices.get(raw_v, {})
                # Bỏ qua liên kết đầu cuối cắm vào Host (chỉ quản lý switch fabric links trong self.links)
                if ("ip" in u_dev and "mac" in u_dev) or ("ip" in v_dev and "mac" in v_dev):
                    continue
                try:
                    u = _normalize_dpid(raw_u)
                    v = _normalize_dpid(raw_v)
                    self.links[(u, v)] = int(u_port)
                    self.links[(v, u)] = int(v_port)
                except (ValueError, KeyError) as e:
                    self.logger.error(f"[Ryu App ERROR] Không thể chuẩn hóa DPID cho liên kết switch {raw_u}:{u_port} <-> {raw_v}:{v_port}: {e}")

        # ==============================================================================
        # TÍNH TOÁN BĂNG THÔNG THAM CHIẾU (REFERENCE BANDWIDTH) TỰ ĐỘNG
        # ==============================================================================
        # Quét toàn bộ mảng links (Single Source of Truth) để tìm băng thông lớn nhất trong mạng (Max Bandwidth)
        discovered_bws = []
        for lk in raw_links:
            raw_bw = lk.get("capacity") or lk.get("bandwidth")
            if not raw_bw:
                err_msg = (
                    f"[Ryu SDN Controller CRITICAL ERROR] Liên kết {lk.get('src')}-{lk.get('dst')} "
                    f"thiếu thông số 'capacity'/'bandwidth' trong metadata (Principle VIII.1 & X.3)!"
                )
                self.logger.critical(err_msg)
                raise KeyError(err_msg)

            bw_parsed = self._parse_bandwidth_mbps(raw_bw)
            if bw_parsed is not None:
                discovered_bws.append(bw_parsed)
            else:
                self.logger.warning(f"[Ryu App Warning] Bỏ qua giá trị bandwidth không hợp lệ '{raw_bw}'")

        # Triệt tiêu 100% silent fallback: Nếu không quét được max bandwidth, báo lỗi tường minh và dừng ngay
        if not discovered_bws:
            err_msg = (
                f"[Ryu SDN Controller CRITICAL ERROR] Quét Max Bandwidth THẤT BẠI từ tệp {loaded_path}! "
                "Mục 'links' bị rỗng hoặc không chứa thông số 'capacity'/'bandwidth' hợp lệ nào. "
                "Hệ thống TỪ CHỐI silent fallback để đảm bảo tính minh bạch dữ liệu."
            )
            self.logger.critical(err_msg)
            raise ValueError(err_msg)

        self.reference_bandwidth_mbps = max(discovered_bws)

        # Nạp bảng trọng số liên kết (Link Costs) phục vụ Dijkstra Routing trực tiếp từ 'links' (SSOT)
        # Công thức chuẩn OSPF: Cost = Reference_BW / Link_BW
        for lk in raw_links:
            raw_u = str(lk.get("src", "")).strip()
            raw_v = str(lk.get("dst", "")).strip()
            u_port = lk.get("src_port")
            v_port = lk.get("dst_port")
            if not (raw_u and raw_v and u_port is not None and v_port is not None):
                continue
            u_dev = devices.get(raw_u, {})
            v_dev = devices.get(raw_v, {})
            is_u_host = ("ip" in u_dev and "mac" in u_dev)
            is_v_host = ("ip" in v_dev and "mac" in v_dev)
            # Nạp port_capacities cho cổng switch nối với host nếu link được khai báo trong metadata
            if is_u_host or is_v_host:
                link_bw = self._parse_bandwidth_mbps(lk.get("capacity") or lk.get("bandwidth"))
                if link_bw is not None:
                    try:
                        if not is_u_host and "dpid" in u_dev:
                            self.port_capacities[(_normalize_dpid(raw_u), int(u_port))] = link_bw
                        if not is_v_host and "dpid" in v_dev:
                            self.port_capacities[(_normalize_dpid(raw_v), int(v_port))] = link_bw
                    except (ValueError, KeyError) as e:
                        self.logger.warning(f"[Ryu App Warning] Không thể nạp port_capacities cho host link {raw_u}:{u_port} <-> {raw_v}:{v_port}: {e}")
                continue

            try:
                u = _normalize_dpid(raw_u)
                v = _normalize_dpid(raw_v)
            except (ValueError, KeyError) as e:
                self.logger.error(f"[Ryu App ERROR] Không thể chuẩn hóa DPID cho liên kết switch {raw_u}:{u_port} <-> {raw_v}:{v_port}: {e}")
                continue

            bw_str = lk.get("capacity") or lk.get("bandwidth")
            if not bw_str:
                err_msg = (
                    f"[Ryu SDN Controller CRITICAL ERROR] Liên kết Switch s{u} <-> s{v} thiếu thông số 'capacity'/'bandwidth' "
                    f"trong 'links' tại {loaded_path}! Hệ thống TỪ CHỐI silent fallback giả định băng thông."
                )
                self.logger.critical(err_msg)
                raise ValueError(err_msg)

            bw_val = self._parse_bandwidth_mbps(bw_str)

            if bw_val is None or bw_val <= 0:
                err_msg = (
                    f"[Ryu SDN Controller CRITICAL ERROR] Băng thông '{bw_str}' của liên kết s{u} <-> s{v} không hợp lệ! "
                    "Hệ thống TỪ CHỐI silent fallback."
                )
                self.logger.critical(err_msg)
                raise ValueError(err_msg)

            delay_raw = lk.get("delay")
            if delay_raw is None:
                err_msg = (
                    f"[Ryu SDN Controller CRITICAL ERROR] Liên kết Switch s{u} <-> s{v} thiếu thông số 'delay' "
                    f"trong 'links' tại {loaded_path}! Hệ thống TỪ CHỐI silent fallback."
                )
                self.logger.critical(err_msg)
                raise ValueError(err_msg)

            delay_val = None
            if isinstance(delay_raw, (int, float)):
                delay_val = float(delay_raw)
            elif isinstance(delay_raw, str):
                d_clean = delay_raw.lower().replace("ms", "").replace("s", "").strip()
                try:
                    delay_val = float(d_clean)
                    if delay_raw.lower().endswith("s") and not delay_raw.lower().endswith("ms"):
                        delay_val *= 1000.0
                except ValueError as e:
                    self.logger.warning(f"[Ryu App Warning] Lỗi parse delay '{delay_raw}' cho s{u}-s{v}: {e}")

            if delay_val is None or delay_val < 0:
                err_msg = (
                    f"[Ryu SDN Controller CRITICAL ERROR] Độ trễ '{delay_raw}' của liên kết s{u} <-> s{v} không hợp lệ! "
                    "Hệ thống TỪ CHỐI silent fallback."
                )
                self.logger.critical(err_msg)
                raise ValueError(err_msg)

            cost = max(1, int(self.reference_bandwidth_mbps / bw_val))
            self.link_costs[(u, v)] = cost
            self.link_costs[(v, u)] = cost
            self.link_capacities[(u, v)] = bw_val
            self.link_capacities[(v, u)] = bw_val
            self.port_capacities[(u, int(u_port))] = bw_val
            self.port_capacities[(v, int(v_port))] = bw_val
            self.link_delays[(u, v)] = delay_val
            self.link_delays[(v, u)] = delay_val

        if not self.links or not self.ip_to_mac:
            err_msg = (
                f"[Ryu SDN Controller CRITICAL ERROR] Tệp {loaded_path} bị thiếu mục 'links' hoặc 'devices' hợp lệ! "
                f"Số host nạp được: {len(self.ip_to_mac)}, số links: {len(self.links)}. "
                "Không thể khởi động mạng thiếu sơ đồ liên kết."
            )
            self.logger.critical(err_msg)
            raise ValueError(err_msg)

        # Nạp các ngưỡng chính sách điều phối từ metadata (SSOT Principle X)
        self.policy_thresholds = dict(metadata.get("policy_thresholds", {}))
        raw_hold = self.policy_thresholds.get("link_up_hold_sec", 0.0)
        if isinstance(raw_hold, bool):
            raise ValueError(f"[Ryu SDN Controller ERROR] link_up_hold_sec không thể là boolean: {raw_hold!r}")
        self.link_up_hold_sec = float(raw_hold)
        if self.link_up_hold_sec < 0.0:
            raise ValueError(f"[Ryu SDN Controller ERROR] link_up_hold_sec phải >= 0.0, nhận: {self.link_up_hold_sec}")

        self.logger.info(f"[Ryu SDN Controller] ✅ Tải THÀNH CÔNG cấu hình mạng từ: {loaded_path}")
        self.logger.info(f"[Ryu SDN Controller] -> Đã nạp {len(self.ip_to_mac)} host (ARP Proxy & Host Locations)")
        self.logger.info(f"[Ryu SDN Controller] -> Reference Bandwidth tự động phát hiện: {self.reference_bandwidth_mbps} Mbps")
        self.logger.info(f"[Ryu SDN Controller] -> Đã nạp {len(self.links) // 2} links vật lý hai chiều (Dijkstra Weighted Graph)")

    def set_routing_strategy(self, strategy):
        """Thay đổi chiến lược định tuyến linh hoạt trong runtime (Strategy Pattern)."""
        if strategy is None:
            raise ValueError("[Ryu SDN Controller ERROR] Routing Strategy không được phép là None!")
        old_name = getattr(self.routing_strategy, "name", "None")
        self.routing_strategy = strategy
        self.logger.info(f"[Ryu SDN Controller] Đã chuyển đổi Routing Strategy: '{old_name}' -> '{strategy.name}'")

    def find_path(self, src_dpid, dst_dpid):
        """
        GIAO DIỆN ỦY QUYỀN (DELEGATION INTERFACE):
        Không hardcode bất kỳ thuật toán tìm đường nào trong SDN core.
        Ủy quyền hoàn toàn cho self.routing_strategy (chuẩn hóa tái sử dụng controller/routing/).
        """
        if self.routing_strategy is None:
            raise NotImplementedError("[Ryu SDN Controller CRITICAL ERROR] Chưa cài đặt Routing Strategy cho Controller!")

        return self.routing_strategy.calculate_path(src_dpid, dst_dpid, context=self)

    def add_flow(self, datapath, priority, match, actions, idle_timeout=0, hard_timeout=0, buffer_id=None, flags=0):
        """Đẩy Flow Entry cứng xuống OpenFlow Switch."""
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser

        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        if buffer_id and buffer_id != ofproto.OFP_NO_BUFFER:
            mod = parser.OFPFlowMod(
                datapath=datapath, buffer_id=buffer_id, priority=priority,
                idle_timeout=idle_timeout, hard_timeout=hard_timeout,
                flags=flags, match=match, instructions=inst
            )
        else:
            mod = parser.OFPFlowMod(
                datapath=datapath, priority=priority,
                idle_timeout=idle_timeout, hard_timeout=hard_timeout,
                flags=flags, match=match, instructions=inst
            )
        datapath.send_msg(mod)

    def install_path_flows(self, src_mac, dst_mac, src_dpid, src_port, dst_dpid, dst_port):
        """Cài đặt Flow Rules trên toàn bộ các Switch thuộc tuyến đường nối giữa 2 host."""
        path = self.find_path(src_dpid, dst_dpid)
        if not path:
            self.logger.warning(f"[SDN Controller] KHÔNG tìm thấy tuyến đường giữa DPID {src_dpid} -> {dst_dpid}")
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
                self.add_flow(
                    dp, priority=100, match=match, actions=actions,
                    idle_timeout=300, flags=dp.ofproto.OFPFF_SEND_FLOW_REM
                )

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
                self.add_flow(
                    dp, priority=100, match=match, actions=actions,
                    idle_timeout=300, flags=dp.ofproto.OFPFF_SEND_FLOW_REM
                )

        # Lưu thông tin tuyến đường đã cài đặt để tự động định tuyến lại (Failover) khi xảy ra sự cố đứt cáp
        self.installed_routes[(src_mac, dst_mac)] = {
            'path': path,
            'src_info': (src_dpid, src_port),
            'dst_info': (dst_dpid, dst_port)
        }
        self.logger.info(f"[SDN Controller] Đã thiết lập thành công tuyến SDN: {src_mac} -> {dst_mac} qua đường đi {path}")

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
                    match_fwd = parser.OFPMatch(eth_src=src_mac, eth_dst=dst_mac)
                    mod_fwd = parser.OFPFlowMod(
                        datapath=dp, match=match_fwd, command=ofproto.OFPFC_DELETE,
                        out_port=ofproto.OFPP_ANY, out_group=ofproto.OFPG_ANY
                    )
                    dp.send_msg(mod_fwd)
                    # Xóa chiều dst -> src
                    match_rev = parser.OFPMatch(eth_src=dst_mac, eth_dst=src_mac)
                    mod_rev = parser.OFPFlowMod(
                        datapath=dp, match=match_rev, command=ofproto.OFPFC_DELETE,
                        out_port=ofproto.OFPP_ANY, out_group=ofproto.OFPG_ANY
                    )
                    dp.send_msg(mod_rev)

            # Thực hiện định tuyến lại tức thời (Instant Failover Reroute)
            src_dpid, src_port = info['src_info']
            dst_dpid, dst_port = info['dst_info']
            self.logger.info(f"[SDN Failover] Đang tái định tuyến lại cho cặp {src_mac} <-> {dst_mac}...")
            self.install_path_flows(src_mac, dst_mac, src_dpid, src_port, dst_dpid, dst_port)

    # --------------------------------------------------------------------------
    # ACTIVE PROBING ENGINE METHODS
    # --------------------------------------------------------------------------
    def _build_probe_packet(self, src_dpid, dst_dpid, seq):
        """Tạo gói tin Ethernet tùy biến đo RTT và Loss (Ethertype 0x07C3)."""
        # Format MAC 6-octet an toàn hỗ trợ DPID vượt quá 255 (Principle XI)
        src_mac = f"02:00:{(src_dpid >> 16) & 0xff:02x}:{(src_dpid >> 8) & 0xff:02x}:{src_dpid & 0xff:02x}:01"
        dst_mac = f"02:00:{(dst_dpid >> 16) & 0xff:02x}:{(dst_dpid >> 8) & 0xff:02x}:{dst_dpid & 0xff:02x}:02"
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
        self.logger.info("[Active Probe] Luồng giám sát chủ động RTT & Loss đã khởi chạy (Chu kỳ: 3s)...")
        while True:
            try:
                hub.sleep(3)
                if not self.datapaths or not self.links:
                    continue

                # Đảm bảo mỗi liên kết vật lý chỉ gửi và ghi nhận 1 gói probe trong chu kỳ 3s (chuẩn hóa u < v)
                # Tránh tình trạng đếm đôi sent_times (gấp đôi số gói gửi thực tế) làm sai lệch tỷ lệ Packet Loss
                for (u, v), out_port in list(self.links.items()):
                    if u >= v:
                        continue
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
                # Tuân thủ Principle VIII.2 (No Silent Fallback & Log with Context):
                # Báo cáo chi tiết ngoại lệ kèm traceback và trạng thái hoạt động của loop
                self.logger.error(
                    f"[Active Probe Loop Error] Lỗi trong chu kỳ thăm dò chủ động RTT & Loss: {type(e).__name__}: {e} "
                    f"(Context: datapaths={len(self.datapaths)}, links={len(self.links)})",
                    exc_info=True
                )

    def get_active_probe_report(self):
        """Xuất báo cáo tổng hợp chỉ số Active Probing (RTT/Loss) cho REST API."""
        report = {
            "timestamp": time.time(),
            "total_probed_links": len(self.probe_stats),
            "links": self.probe_stats
        }
        return report

    def get_installed_routes_report(self):
        """
        Xuất danh sách các tuyến đường SDN thực tế đã được cài đặt xuống Switch (Single Source of Truth).
        Đảm bảo Dashboard đọc trực tiếp từ Controller, triệt tiêu hoàn toàn nhu cầu dò ngược hop-by-hop.
        """
        mac_to_ip = {v: k for k, v in self.ip_to_mac.items()}
        routes_list = []
        for (src_mac, dst_mac), info in list(self.installed_routes.items()):
            path = info.get('path', [])
            src_info = info.get('src_info', (None, None))
            dst_info = info.get('dst_info', (None, None))
            routes_list.append({
                'src_mac': src_mac,
                'dst_mac': dst_mac,
                'src_ip': mac_to_ip.get(src_mac.lower()),
                'dst_ip': mac_to_ip.get(dst_mac.lower()),
                'path_dpids': path,
                'path_switches': [f"s{d}" for d in path],
                'src_dpid': src_info[0],
                'src_port': src_info[1],
                'dst_dpid': dst_info[0],
                'dst_port': dst_info[1]
            })
        return routes_list

    def _telemetry_monitor_loop(self):
        """
        Background GreenThread Timer bên trong Control Plane (Bước 7):
        Định kỳ gửi OFPPortStatsRequest tới các Switch đã kết nối để tự động tính toán
        chu kỳ delta d_bytes / dt trực tiếp tại Controller, loại bỏ việc Backend phải tự polling 17 lần.
        """
        self.logger.info("[Telemetry Monitor] Luồng giám sát Port Throughput Control Plane đã khởi chạy (Chu kỳ: 0.5s)...")
        while True:
            try:
                hub.sleep(0.5)
                if not self.datapaths:
                    continue

                # Gửi PortStatsRequest tới từng Switch
                for dpid, dp in list(self.datapaths.items()):
                    # Chỉ gửi cho dpid kiểu int để tránh gửi 2 lần nếu lưu cả norm_dpid
                    if not isinstance(dpid, int) or dpid <= 0:
                        continue
                    parser = getattr(dp, 'ofproto_parser', None)
                    ofproto = getattr(dp, 'ofproto', None)
                    if parser and ofproto and hasattr(parser, 'OFPPortStatsRequest'):
                        req = parser.OFPPortStatsRequest(dp, 0, ofproto.OFPP_ANY)
                        dp.send_msg(req)
            except Exception as e:
                self.logger.error(
                    f"[Telemetry Monitor Error] Lỗi trong chu kỳ polling port stats: {type(e).__name__}: {e}",
                    exc_info=True
                )

    def get_telemetry_summary_report(self):
        """
        Xuất báo cáo tổng hợp đo đạc mạng bậc cao (High-Level Telemetry API - Bước 7).
        Cung cấp trực tiếp số liệu đã tính delta từ Controller: max_bandwidth_mbps, packet_loss,
        port_bandwidth_map, port_utilization_map, port_loss_map.
        """
        active_cnt = len([dp for dp in self.datapaths.keys() if isinstance(dp, int) and dp > 0])
        self.telemetry_summary_cache["active_switches"] = active_cnt
        self.telemetry_summary_cache["is_connected"] = (active_cnt > 0)
        self.telemetry_summary_cache["timestamp"] = time.time()
        return self.telemetry_summary_cache

    def _apply_link_up_recovery(self, affected_links):
        """Khôi phục liên kết vào đồ thị định tuyến và thực hiện Revertive Failover cho các luồng mặc định."""
        for (u, v) in affected_links:
            self.logger.info(f"[SDN Topology Recovery] Cáp giữa Switch s{u} và Switch s{v} đã KHÔI PHỤC thành công!")
            if (u, v) in self.original_links:
                self.links[(u, v)] = self.original_links[(u, v)]
            if (v, u) in self.original_links:
                self.links[(v, u)] = self.original_links[(v, u)]
            if (u, v) in self.original_link_costs:
                self.link_costs[(u, v)] = self.original_link_costs[(u, v)]
            if (v, u) in self.original_link_costs:
                self.link_costs[(v, u)] = self.original_link_costs[(v, u)]
            if (u, v) in self.original_link_capacities:
                self.link_capacities[(u, v)] = self.original_link_capacities[(u, v)]
            if (v, u) in self.original_link_capacities:
                self.link_capacities[(v, u)] = self.original_link_capacities[(v, u)]
            if (u, v) in self.original_link_delays:
                self.link_delays[(u, v)] = self.original_link_delays[(u, v)]
            if (v, u) in self.original_link_delays:
                self.link_delays[(v, u)] = self.original_link_delays[(v, u)]
            # Reset sliding window Active Probe trên link vừa hồi phục để xóa loss giả từ lúc đứt cáp
            link_key = f"{min(u, v)}-{max(u, v)}"
            if link_key in self.probe_stats:
                stat = self.probe_stats[link_key]
                stat["sent_times"] = []
                stat["recv_times"] = []
                stat["sent"] = 0
                stat["recv"] = 0
                stat["loss_pct"] = 0.0
                stat["rtt_list"] = []
                stat["last_rtt_ms"] = 0.0
                stat["avg_rtt_ms"] = 0.0
                stat["last_update"] = time.time()

        # TỰ ĐỘNG KHÔI PHỤC TUYẾN CHÍNH (REVERTIVE FAILOVER)
        for (src_mac, dst_mac), info in list(self.installed_routes.items()):
            src_dpid, src_port = info['src_info']
            dst_dpid, dst_port = info['dst_info']
            optimal_path = self.find_path(src_dpid, dst_dpid)
            current_path = info.get('path', [])
            if optimal_path != current_path:
                self.logger.info(f"[SDN Revertive Failover] Tuyến tối ưu đã phục hồi! Đang chuyển luồng {src_mac} <-> {dst_mac} từ {current_path} -> {optimal_path}...")
                for sw_dpid in current_path:
                    if sw_dpid in self.datapaths:
                        sw_dp = self.datapaths[sw_dpid]
                        parser = sw_dp.ofproto_parser
                        ofproto = sw_dp.ofproto
                        mod_fwd = parser.OFPFlowMod(
                            datapath=sw_dp, match=parser.OFPMatch(eth_src=src_mac, eth_dst=dst_mac),
                            command=ofproto.OFPFC_DELETE, out_port=ofproto.OFPP_ANY, out_group=ofproto.OFPG_ANY
                        )
                        sw_dp.send_msg(mod_fwd)
                        mod_rev = parser.OFPFlowMod(
                            datapath=sw_dp, match=parser.OFPMatch(eth_src=dst_mac, eth_dst=src_mac),
                            command=ofproto.OFPFC_DELETE, out_port=ofproto.OFPP_ANY, out_group=ofproto.OFPG_ANY
                        )
                        sw_dp.send_msg(mod_rev)
                self.install_path_flows(src_mac, dst_mac, src_dpid, src_port, dst_dpid, dst_port)

    def _delayed_link_up_recovery(self, dpid, port_no, affected_links, expected_epoch, hold_sec):
        """Chờ hold-down trước khi khôi phục tuyến khi Link UP để chống port bounce flapping."""
        hub.sleep(hold_sec)
        if self._port_link_epoch.get((dpid, port_no)) != expected_epoch:
            self.logger.info(
                f"[SDN Link-Up Debounce] Hủy khôi phục cổng s{dpid}:{port_no} vì trạng thái đã thay đổi trong lúc chờ {hold_sec:.1f}s."
            )
            return
        self._apply_link_up_recovery(affected_links)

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
            self.logger.info(f"[SDN Controller] Switch dpid={dpid} (norm={norm_dpid}) đã gia nhập mạng thành công.")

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
                    # Tuân thủ Principle VIII.2 (No Silent Fallback & Log with Context):
                    # Báo cáo chi tiết ngoại lệ kèm thông tin gói probe nhận được
                    self.logger.error(
                        f"[Ryu Active Probe Error] Lỗi giải mã hoặc cập nhật mẫu RTT probe từ Switch s{dpid} "
                        f"(payload_len={len(msg.data) if hasattr(msg, 'data') else 'N/A'}): {type(ex).__name__}: {ex}",
                        exc_info=True
                    )
                return

            if eth.ethertype not in (ether_types.ETH_TYPE_ARP, ether_types.ETH_TYPE_IP):
                return

            dst = eth.dst
            src = eth.src
            dpid = _normalize_dpid(datapath.id)

            # Chỉ học/cập nhật vị trí host khi gói tin đi vào từ cổng truy cập biên (không phải cổng liên kết giữa các switch).
            # Tránh lỗi PacketIn tại switch trung chuyển (sau khi xóa flow) ghi đè nhầm host_locations sang switch giữa đường.
            inter_switch_ports = getattr(self, "inter_switch_ports", None)
            if inter_switch_ports is None:
                inter_switch_ports = {
                    (u, int(p)) for (u, _v), p in getattr(self, "original_links", {}).items()
                }
            if (dpid, int(in_port)) not in inter_switch_ports:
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
            target_mac = dst
            is_routed_via_gw = False
            if dst not in self.host_locations and ip_pkt and ip_pkt.dst:
                resolved_mac = self.ip_to_mac.get(ip_pkt.dst)
                if resolved_mac and resolved_mac in self.host_locations:
                    target_mac = resolved_mac
                    is_routed_via_gw = True

            if target_mac in self.host_locations:
                target_dpid, target_port = self.host_locations[target_mac]
                src_dpid, src_port = self.host_locations.get(src, (dpid, in_port))

                # Cài đặt flow rules toàn bộ tuyến đường
                self.install_path_flows(
                    src_mac=src, dst_mac=target_mac,
                    src_dpid=src_dpid, src_port=src_port,
                    dst_dpid=target_dpid, dst_port=target_port
                )

                # Packet-out gói tin đầu tiên tại đúng switch `dpid` (nơi phát sinh PacketIn)
                # Đẩy gói đi tiếp dọc tuyến đường tới `target_dpid`, triệt tiêu race condition làm rơi hoặc lặp gói
                out_port = None
                if dpid == target_dpid:
                    out_port = target_port
                else:
                    pkt_path = self.find_path(dpid, target_dpid)
                    if pkt_path and len(pkt_path) > 1:
                        out_port = self.links.get((dpid, pkt_path[1]))

                if out_port is not None and datapath:
                    actions = []
                    if is_routed_via_gw:
                        # Thêm flow entry ưu tiên cao hơn trên switch ingress để rewrite eth_dst cho các gói tiếp theo
                        gw_match = parser.OFPMatch(eth_src=src, eth_dst=dst, eth_type=0x0800, ipv4_dst=ip_pkt.dst)
                        gw_actions = [parser.OFPActionSetField(eth_dst=target_mac), parser.OFPActionOutput(out_port)]
                        self.add_flow(datapath, priority=110, match=gw_match, actions=gw_actions, idle_timeout=300)
                        actions.append(parser.OFPActionSetField(eth_dst=target_mac))

                    actions.append(parser.OFPActionOutput(out_port))
                    out = parser.OFPPacketOut(
                        datapath=datapath, buffer_id=ofproto.OFP_NO_BUFFER,
                        in_port=in_port, actions=actions, data=msg.data
                    )
                    datapath.send_msg(out)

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

            self.logger.warning(
                f"[SDN ALERT] OFPT_PORT_STATUS Event: Switch s{dpid} Port {port_no} ({event_record['port_name']}) "
                f"Reason: {reason_str} | Trạng thái: {link_status}"
            )

            # Xác định các liên kết bị ảnh hưởng nối với cổng (dpid, port_no)
            affected_links = []
            for (u, v), p in list(self.original_links.items()):
                if u == dpid and p == port_no:
                    affected_links.append((u, v))

            port_key = (dpid, port_no)
            next_epoch = self._port_link_epoch.get(port_key, 0) + 1
            self._port_link_epoch[port_key] = next_epoch

            if link_status == "DOWN":
                # ĐỨT CÁP: Gỡ liên kết khỏi self.links, self.link_costs, self.link_capacities, self.link_delays
                for (u, v) in affected_links:
                    self.logger.warning(f"[SDN Topology Alert] Phát hiện ĐỨT CÁP giữa Switch s{u} và Switch s{v}!")
                    # Xóa cả 2 chiều liên kết khỏi đồ thị định tuyến
                    self.links.pop((u, v), None)
                    self.links.pop((v, u), None)
                    self.link_costs.pop((u, v), None)
                    self.link_costs.pop((v, u), None)
                    self.link_capacities.pop((u, v), None)
                    self.link_capacities.pop((v, u), None)
                    self.link_delays.pop((u, v), None)
                    self.link_delays.pop((v, u), None)
                    # Xóa các flow đang chạy qua liên kết này và kích hoạt Instant Failover Reroute
                    self.delete_flows_for_link(u, v)

            elif link_status == "UP":
                hold_sec = getattr(self, "link_up_hold_sec", 0.0)
                if hold_sec > 0.0 and hub:
                    self.logger.info(
                        f"[SDN Link-Up Debounce] Cổng s{dpid}:{port_no} vừa UP; chờ ổn định {hold_sec:.1f}s trước khi khôi phục tuyến."
                    )
                    hub.spawn(self._delayed_link_up_recovery, dpid, port_no, affected_links, next_epoch, hold_sec)
                else:
                    self._apply_link_up_recovery(affected_links)

        @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
        def port_stats_reply_handler(self, ev):
            """
            Xử lý phản hồi OFPPortStatsReply từ các Switch (Bước 7):
            Tự động tính toán delta throughput Mbps, % utilization, và packet loss trên từng cổng.
            Cập nhật kết quả vào telemetry_summary_cache để REST API /v1.0/telemetry/summary trả về tức thì.
            """
            body = ev.msg.body
            dpid = ev.msg.datapath.id
            now = time.time()

            for stat in body:
                raw_port_no = getattr(stat, 'port_no', None)
                if raw_port_no is None:
                    continue
                try:
                    port_no_int = int(raw_port_no)
                except (ValueError, TypeError):
                    continue
                # Bỏ qua cổng controller / local nếu > 0xffffff00
                if port_no_int <= 0 or port_no_int > 0xffffff00:
                    continue
                port_no = str(port_no_int)

                rx_bytes = getattr(stat, 'rx_bytes', 0)
                tx_bytes = getattr(stat, 'tx_bytes', 0)
                rx_pkts = getattr(stat, 'rx_packets', 0)
                tx_pkts = getattr(stat, 'tx_packets', 0)
                rx_drop = getattr(stat, 'rx_dropped', 0) + getattr(stat, 'rx_errors', 0)
                tx_drop = getattr(stat, 'tx_dropped', 0) + getattr(stat, 'tx_errors', 0)

                port_key = f"{dpid}_{port_no}"

                if port_key in self.prev_port_stats:
                    prev_entry = self.prev_port_stats[port_key]
                    prev_rx, prev_tx, prev_t = prev_entry[0], prev_entry[1], prev_entry[2]
                    dt = max(0.1, now - prev_t)

                    if rx_bytes >= prev_rx and tx_bytes >= prev_tx:
                        rx_delta = rx_bytes - prev_rx
                        tx_delta = tx_bytes - prev_tx
                        rx_mbps = round((rx_delta * 8.0) / (dt * 1e6), 2)
                        tx_mbps = round((tx_delta * 8.0) / (dt * 1e6), 2)
                        port_mbps = max(rx_mbps, tx_mbps)

                        self.telemetry_summary_cache["port_bandwidth_map"][port_key] = port_mbps
                        self.telemetry_summary_cache["port_bandwidth_map"][f"s{dpid}_{port_no}"] = port_mbps

                        # Tính utilization dựa trên port_capacities từ topology_metadata.json (SSOT)
                        cap = self.port_capacities.get((dpid, port_no_int))
                        if cap is not None and cap > 0:
                            port_util = round((port_mbps / cap) * 100.0, 2)
                            self.telemetry_summary_cache["port_utilization_map"][port_key] = min(100.0, port_util)
                            self.telemetry_summary_cache["port_utilization_map"][f"s{dpid}_{port_no}"] = min(100.0, port_util)
                        else:
                            if (dpid, port_no_int) not in self._warned_unknown_ports:
                                self._warned_unknown_ports.add((dpid, port_no_int))
                                self.logger.warning(
                                    f"[Ryu Telemetry Warning] Cổng s{dpid}:{port_no_int} chưa có capacity trong "
                                    f"topology_metadata.json (port_capacities={len(self.port_capacities)})."
                                )
                            self.telemetry_summary_cache["port_utilization_map"][port_key] = 0.0
                            self.telemetry_summary_cache["port_utilization_map"][f"s{dpid}_{port_no}"] = 0.0
                    else:
                        self.telemetry_summary_cache["port_bandwidth_map"][port_key] = 0.0
                        self.telemetry_summary_cache["port_bandwidth_map"][f"s{dpid}_{port_no}"] = 0.0
                        self.telemetry_summary_cache["port_utilization_map"][port_key] = 0.0
                        self.telemetry_summary_cache["port_utilization_map"][f"s{dpid}_{port_no}"] = 0.0

                    if len(prev_entry) >= 7:
                        prev_rx_pkts, prev_tx_pkts = prev_entry[3], prev_entry[4]
                        prev_rx_drop, prev_tx_drop = prev_entry[5], prev_entry[6]
                        if rx_pkts >= prev_rx_pkts and tx_pkts >= prev_tx_pkts:
                            p_delta = (rx_pkts - prev_rx_pkts) + (tx_pkts - prev_tx_pkts)
                            d_delta = (rx_drop - prev_rx_drop) + (tx_drop - prev_tx_drop)

                            port_loss = 0.0
                            if (p_delta + d_delta) > 0:
                                port_loss = max(0.0, min(100.0, round((d_delta / float(p_delta + d_delta)) * 100.0, 2)))

                            self.telemetry_summary_cache["port_loss_map"][port_key] = port_loss
                            self.telemetry_summary_cache["port_loss_map"][f"s{dpid}_{port_no}"] = port_loss
                else:
                    self.telemetry_summary_cache["port_bandwidth_map"][port_key] = 0.0
                    self.telemetry_summary_cache["port_bandwidth_map"][f"s{dpid}_{port_no}"] = 0.0
                    self.telemetry_summary_cache["port_utilization_map"][port_key] = 0.0
                    self.telemetry_summary_cache["port_utilization_map"][f"s{dpid}_{port_no}"] = 0.0
                    self.telemetry_summary_cache["port_loss_map"][port_key] = 0.0
                    self.telemetry_summary_cache["port_loss_map"][f"s{dpid}_{port_no}"] = 0.0

                self.prev_port_stats[port_key] = (rx_bytes, tx_bytes, now, rx_pkts, tx_pkts, rx_drop, tx_drop)

            bw_vals = self.telemetry_summary_cache["port_bandwidth_map"].values()
            self.telemetry_summary_cache["max_bandwidth_mbps"] = max(bw_vals) if bw_vals else 0.0
            loss_vals = self.telemetry_summary_cache["port_loss_map"].values()
            self.telemetry_summary_cache["packet_loss"] = round(max(loss_vals), 2) if loss_vals else 0.0

        @set_ev_cls(ofp_event.EventOFPFlowRemoved, MAIN_DISPATCHER)
        def flow_removed_handler(self, ev):
            """Dọn các tuyến cookie=0 đã hết hạn (idle/hard timeout) khỏi installed_routes."""
            msg = ev.msg
            dp = msg.datapath
            ofproto = dp.ofproto
            if msg.reason not in (ofproto.OFPRR_IDLE_TIMEOUT, ofproto.OFPRR_HARD_TIMEOUT):
                return
            if getattr(msg, "cookie", 0) != 0:
                return
            match = msg.match
            eth_src = match.get("eth_src") if hasattr(match, "get") else None
            eth_dst = match.get("eth_dst") if hasattr(match, "get") else None
            if not eth_src or not eth_dst:
                return
            key = (eth_src, eth_dst)
            info = self.installed_routes.get(key)
            if info and dp.id in info.get("path", []):
                self.installed_routes.pop(key, None)
                self.logger.info(f"[SDN Controller] Đã xóa tuyến hết hạn khỏi installed_routes: {eth_src} -> {eth_dst}")


if __name__ == "__main__":
    logger.info("[Ryu Controller Main] Script này được khởi chạy qua lệnh: ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology")
