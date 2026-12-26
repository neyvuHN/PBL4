"""
SDN Controller Telemetry Monitor
Thu thập số liệu thống kê OpenFlow (Flow stats, Port stats, Byte count, Packet count) từ các Switch.
"""

import os
import json
import time
import logging
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from typing import Dict, Any, List, Optional, Tuple, Set
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

from network.dpid_utils import (
    parse_dpid,
    _PORT_CAPACITY_MAP,
    _LINK_DELAY_MAP,
    _LINK_PORTS_MAP,
)


class ControllerMonitor:
    """Module thu thập chỉ số mạng và khám phá đồ thị topology từ Ryu Controller REST API."""

    def __init__(self, ryu_base_url: str = "http://localhost:8080"):
        self.base_url = ryu_base_url
        self.session = requests.Session()
        # Tắt retry tự động ở polling đọc để tránh Retry Storm đè nghẽn WSGI đơn luồng của Ryu khi tải cao
        retries = Retry(total=0, connect=0, read=0, redirect=0)
        adapter = HTTPAdapter(max_retries=retries, pool_connections=32, pool_maxsize=32)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.ryu_request_timeout: float = 2.5
        self.prev_port_map: Dict[str, tuple] = {}  # key: "dpid_port", val: (rx_bytes, tx_bytes, time, ...)
        self.prev_loss_port_map: Dict[str, Tuple[int, int]] = {}  # key: "dpid_port", val: (packets, dropped)
        self.prev_byte_count = 0
        self.prev_timestamp = time.time()
        self.is_connected = False
        self.cached_switches: List[str] = []
        self.last_switches_fetch: float = 0.0
        self.active_dpids: List[str] = []
        self.last_full_scan: float = 0.0
        self.port_bandwidth_map: Dict[str, float] = {}  # key: "dpid_port", val: bandwidth in Mbps
        self.port_utilization_map: Dict[str, float] = {}  # key: "dpid_port", val: utilization in %
        self.port_loss_map: Dict[str, float] = {}  # key: "dpid_port", val: packet loss in %
        self.prev_flow_map: Dict[str, tuple] = {}  # key: flow_sig, val: (byte_count, packet_count, timestamp)
        self.last_top_flows: List[Dict[str, Any]] = []
        self.last_top_flows_fetch: float = 0.0

        # Cache cho Topology Discovery & Active Probe Metrics
        self._topology_lock = threading.Lock()
        self._topology_fetch_lock = threading.Lock()
        self.cached_topology: Dict[str, Any] | None = None
        self.last_topology_fetch: float = 0.0
        self.topology_cache_ttl: float = 0.8  # Cache ngắn hạn 0.8s tránh poll_once() và Frontend dội bom HTTP vào Ryu
        self._probe_lock = threading.Lock()
        self._probe_fetch_lock = threading.Lock()
        self._cached_probe_metrics: Optional[Dict[str, Any]] = None
        self._last_probe_fetch: float = 0.0
        self.probe_cache_ttl: float = 0.4  # Cache ngắn hạn 0.4s tránh lặp HTTP 33KB trong cùng 1 chu kỳ poll_once()
        self._top_flows_lock = threading.Lock()
        self.top_flows_cache_ttl: float = 1.5  # Cache TTL cho fallback /stats/flow/* tránh dội bom Ryu WSGI mỗi 0.5s

        # Feature Detection & Circuit Breaker cho High-Level Telemetry API (/v1.0/telemetry/summary - Bước 7)
        self._has_summary_api: Optional[bool] = None  # None: Chưa kiểm tra | True: Hỗ trợ | False: Không hỗ trợ (Fallback)
        self._summary_fallback_warned: bool = False   # Tránh spam warning nhiều lần, chỉ cảnh báo 1 lần khi chuyển fallback

    # Bí danh phương thức tiện ích ủy quyền sang SSOT network.dpid_utils.parse_dpid
    _parse_dpid = staticmethod(parse_dpid)

    def _parse_port(self, val: Any) -> int:
        """
        Chuẩn hóa Port sang số nguyên (xử lý cả dạng hex '00000001', decimal int, chuỗi 'LOCAL').
        Tuân thủ Nguyên tắc VIII.2 & VIII.8: Ném ValueError fail-fast khi giá trị port không hợp lệ.
        """
        if val is None:
            raise ValueError("[Port Parse Error] Giá trị port không được phép là None theo Principle VIII.2")
        if isinstance(val, int):
            return val
        s = str(val).strip()
        s_lower = s.lower()
        if s in ("LOCAL", "LOCAL_PORT") or s_lower in ("4294967294", "fffffffe", "0xfffffffe"):
            return -1
        try:
            if s.startswith("0x") or (len(s) == 8 and all(c in "0123456789abcdefABCDEF" for c in s)):
                return int(s, 16)
            return int(s)
        except (ValueError, TypeError) as e:
            err_msg = f"[Port Parse Error] Không thể parse port '{val}' sang số nguyên hợp lệ: {e}"
            logger.error(err_msg)
            raise ValueError(err_msg)

    def get_topology_switches(self) -> List[Dict[str, Any]]:
        """Lấy danh sách các Switch và Port từ endpoint /v1.0/topology/switches của ryu.app.rest_topology."""
        url = f"{self.base_url}/v1.0/topology/switches"
        try:
            res = self.session.get(url, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list) and len(data) > 0:
                    return data
        except Exception as e:
            logger.warning(f"[Telemetry Warning] Lỗi truy vấn switches từ {url}: {e}. Đang thử endpoint dự phòng...")

        # Fallback sang /stats/switches từ ofctl_rest nếu rest_topology chưa sẵn sàng
        url_stats = f"{self.base_url}/stats/switches"
        try:
            res = self.session.get(url_stats, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list) and len(data) > 0:
                    sw_list = []
                    for s in data:
                        hex_d, int_d, _ = self._parse_dpid(s)
                        sw_list.append({"dpid": hex_d, "ports": []})
                    return sw_list
        except Exception as e:
            logger.error(f"[Telemetry Error] Lỗi truy vấn switches từ endpoint dự phòng {url_stats}: {e}")

        return []

    def get_topology_links(self) -> List[Dict[str, Any]]:
        """Lấy danh sách liên kết giữa các Switch từ endpoint /v1.0/topology/links."""
        url = f"{self.base_url}/v1.0/topology/links"
        try:
            res = self.session.get(url, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list):
                    return data
        except Exception as e:
            logger.error(f"[Telemetry Error] Không thể lấy topology links từ {url}: {e}")
        return []

    def get_topology_hosts(self) -> List[Dict[str, Any]]:
        """Lấy danh sách Host từ /v1.0/topology/hosts hoặc custom ARP cache /v1.0/topology/custom_hosts."""
        hosts = []
        # 1. Thử custom ARP cache từ AutonomousSdnController
        url_custom = f"{self.base_url}/v1.0/topology/custom_hosts"
        try:
            res = self.session.get(url_custom, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list) and len(data) > 0:
                    hosts.extend(data)
        except Exception as e:
            logger.warning(f"[Telemetry Warning] Lỗi truy vấn custom_hosts từ {url_custom}: {e}")

        # 2. Thử endpoint chuẩn của ryu.app.rest_topology
        url_std = f"{self.base_url}/v1.0/topology/hosts"
        try:
            res = self.session.get(url_std, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list):
                    existing_macs = {h.get("mac") for h in hosts}
                    for h in data:
                        if h.get("mac") not in existing_macs:
                            hosts.append(h)
        except Exception as e:
            logger.warning(f"[Telemetry Warning] Lỗi truy vấn standard hosts từ {url_std}: {e}")

        return hosts

    def invalidate_topology_cache(self) -> None:
        """Xóa TTL cache topology và probe để lần đọc kế tiếp lấy ngay cấu trúc/RTT mới nhất từ Ryu."""
        with self._topology_lock:
            self.last_topology_fetch = 0.0
        with self._probe_lock:
            self._last_probe_fetch = 0.0

    def get_raw_topology(self, force_refresh: bool = False) -> Dict[str, Any]:
        """
        Khám phá đồ thị mạng thô từ Ryu REST Topology API (/v1.0/topology/switches, /v1.0/topology/links).
        Chạy song song switches/links/hosts với Single-Flight Lock và cache TTL ngắn hạn (0.8s)
        khi không force_refresh để chống Cache Stampede vào Ryu WSGI đơn luồng.
        """
        now = time.time()
        if not force_refresh:
            with self._topology_lock:
                if self.cached_topology is not None:
                    age = now - self.last_topology_fetch
                    if self.cached_topology.get("is_live_connected") and not self.cached_topology.get("is_stale") and age < self.topology_cache_ttl:
                        return dict(self.cached_topology)
                    if self.cached_topology.get("is_stale") and age < 0.5:
                        return dict(self.cached_topology)

        with self._topology_fetch_lock:
            now = time.time()
            if not force_refresh:
                with self._topology_lock:
                    if self.cached_topology is not None:
                        age = now - self.last_topology_fetch
                        if self.cached_topology.get("is_live_connected") and not self.cached_topology.get("is_stale") and age < self.topology_cache_ttl:
                            return dict(self.cached_topology)
                        if self.cached_topology.get("is_stale") and age < 0.5:
                            return dict(self.cached_topology)

            with ThreadPoolExecutor(max_workers=3) as executor:
                fut_sw = executor.submit(self.get_topology_switches)
                fut_lk = executor.submit(self.get_topology_links)
                fut_hs = executor.submit(self.get_topology_hosts)
                raw_switches = fut_sw.result()
                raw_links = fut_lk.result()
                raw_hosts = fut_hs.result()

            if raw_switches:
                self.is_connected = True
                normalized_switches = []
                for sw in raw_switches:
                    hex_dpid, int_dpid, sw_name = self._parse_dpid(sw.get("dpid"))
                    ports = []
                    for p in sw.get("ports", []):
                        p_no = self._parse_port(p.get("port_no"))
                        if p_no > 0:
                            ports.append({
                                "port_no": p_no,
                                "name": p.get("name", f"{sw_name}-eth{p_no}"),
                                "hw_addr": p.get("hw_addr", "")
                            })
                    normalized_switches.append({
                        "dpid": hex_dpid,
                        "dpid_int": int_dpid,
                        "name": sw_name,
                        "ports": ports
                    })

                # Tập hợp các cặp (src_int, dst_int) để kiểm tra tính đối xứng 2 chiều (Bidirectional Link Validation)
                link_pairs = set()
                for lk in raw_links:
                    s_d = self._parse_dpid(lk.get("src", {}).get("dpid"))[1]
                    d_d = self._parse_dpid(lk.get("dst", {}).get("dpid"))[1]
                    link_pairs.add((s_d, d_d))

                normalized_links = []
                for lk in raw_links:
                    src_obj = lk.get("src", {})
                    dst_obj = lk.get("dst", {})
                    src_hex, src_int, src_name = self._parse_dpid(src_obj.get("dpid"))
                    dst_hex, dst_int, dst_name = self._parse_dpid(dst_obj.get("dpid"))
                    src_port = self._parse_port(src_obj.get("port_no"))
                    dst_port = self._parse_port(dst_obj.get("port_no"))

                    u = min(src_int, dst_int)
                    v = max(src_int, dst_int)
                    link_id = f"link_s{src_int}_p{src_port}_s{dst_int}_p{dst_port}"
                    is_bidirectional = (dst_int, src_int) in link_pairs

                    normalized_links.append({
                        "id": link_id,
                        "pair_key": f"{u}-{v}",
                        "source": src_name,
                        "target": dst_name,
                        "src_dpid": src_hex,
                        "src_dpid_int": src_int,
                        "src_port": src_port,
                        "src_name": src_obj.get("name", f"{src_name}-eth{src_port}"),
                        "dst_dpid": dst_hex,
                        "dst_dpid_int": dst_int,
                        "dst_port": dst_port,
                        "dst_name": dst_obj.get("name", f"{dst_name}-eth{dst_port}"),
                        "is_bidirectional": is_bidirectional,
                        "discovery_status": "DISCOVERED"
                    })

                normalized_hosts = []
                seen_macs = set()
                for h in raw_hosts:
                    mac = h.get("mac", "")
                    if mac and mac in seen_macs:
                        continue
                    if mac:
                        seen_macs.add(mac)

                    ipv4 = h.get("ipv4", [])
                    p_info = h.get("port", {})
                    dp_hex, dp_int, dp_name = self._parse_dpid(p_info.get("dpid"))
                    p_no = self._parse_port(p_info.get("port_no"))

                    normalized_hosts.append({
                        "mac": mac,
                        "ipv4": ipv4,
                        "attached_switch": dp_name,
                        "attached_dpid": dp_hex,
                        "attached_dpid_int": dp_int,
                        "attached_port": p_no
                    })

                topo_data = {
                    "timestamp": now,
                    "is_live_connected": True,
                    "is_stale": False,
                    "switches": normalized_switches,
                    "links": normalized_links,
                    "hosts": normalized_hosts,
                    "raw_switches_count": len(normalized_switches),
                    "raw_links_count": len(normalized_links),
                    "raw_hosts_count": len(normalized_hosts)
                }
                with self._topology_lock:
                    self.cached_topology = topo_data
                    self.last_topology_fetch = now
                return topo_data

            # Khi Ryu Controller chưa kết nối hoặc đang quá tải/khởi động lại
            self.is_connected = False
            self.cached_switches.clear()
            self.last_switches_fetch = 0.0
            with self._topology_lock:
                self.last_topology_fetch = now
                if self.cached_topology:
                    stale_topo = dict(self.cached_topology)
                    stale_topo["is_live_connected"] = False
                    stale_topo["is_stale"] = True
                    stale_topo["timestamp"] = now
                    self.cached_topology = stale_topo
                    return stale_topo

            logger.warning(
                "[Telemetry Warning] Ryu Controller chưa kết nối và không có dữ liệu topology trong cache. "
                "Trả về đồ thị rỗng theo Principle VIII, từ chối nạp topology giả lập."
            )
            return {
                "timestamp": now,
                "is_live_connected": False,
                "is_stale": False,
                "switches": [],
                "links": [],
                "hosts": [],
                "raw_switches_count": 0,
                "raw_links_count": 0,
                "raw_hosts_count": 0,
            }

    def get_port_events(self) -> List[Dict[str, Any]]:
        """Lấy danh sách các sự kiện thay đổi trạng thái cổng (OFPT_PORT_STATUS) từ Ryu Controller."""
        url = f"{self.base_url}/v1.0/topology/port_events"
        try:
            res = self.session.get(url, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list):
                    return data
        except Exception as e:
            logger.error(f"[Telemetry Error] Không thể lấy port events từ {url}: {e}")
        return []

    def get_active_probe_metrics(self) -> Dict[str, Any]:
        """
        Lấy các chỉ số đo RTT & Loss thực tế từ Active Probing Engine (/v1.0/probe/link_metrics).
        Dùng cache TTL ngắn hạn (0.4s) tránh tải lặp JSON ~33KB nhiều lần trong cùng 1 chu kỳ poll_once().
        """
        now = time.time()
        with self._probe_lock:
            if (
                self._cached_probe_metrics is not None
                and self.probe_cache_ttl > 0.0
                and (now - self._last_probe_fetch) < self.probe_cache_ttl
            ):
                return dict(self._cached_probe_metrics)

        with self._probe_fetch_lock:
            now = time.time()
            with self._probe_lock:
                if (
                    self._cached_probe_metrics is not None
                    and self.probe_cache_ttl > 0.0
                    and (now - self._last_probe_fetch) < self.probe_cache_ttl
                ):
                    return dict(self._cached_probe_metrics)

            url = f"{self.base_url}/v1.0/probe/link_metrics"
            try:
                res = self.session.get(url, timeout=self.ryu_request_timeout)
                if res.status_code == 200:
                    data = res.json()
                    if isinstance(data, dict):
                        with self._probe_lock:
                            self._cached_probe_metrics = data
                            self._last_probe_fetch = time.time()
                        return data
            except Exception as e:
                logger.error(f"[Telemetry Error] Không thể lấy probe link metrics từ {url}: {e}")

            with self._probe_lock:
                self._cached_probe_metrics = None
                self._last_probe_fetch = 0.0
            return {"timestamp": time.time(), "total_probed_links": 0, "links": {}}

    def get_switches(self, force_refresh: bool = False) -> List[str]:
        """Lấy danh sách các DPID của Switch đang kết nối tới Ryu Controller."""
        # Thử lấy từ /v1.0/topology/switches trước
        url_topo = f"{self.base_url}/v1.0/topology/switches"
        try:
            res = self.session.get(url_topo, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                sw_list = res.json()
                if isinstance(sw_list, list) and len(sw_list) > 0:
                    dpids = []
                    for sw in sw_list:
                        _, int_id, _ = self._parse_dpid(sw.get("dpid"))
                        dpids.append(str(int_id))
                    self.is_connected = True
                    self.cached_switches = dpids
                    self.last_switches_fetch = time.time()
                    return dpids
        except Exception as e:
            logger.warning(f"[Telemetry Warning] Không thể lấy danh sách switch từ {url_topo}: {e}. Đang thử endpoint dự phòng...")

        url = f"{self.base_url}/stats/switches"
        try:
            res = self.session.get(url, timeout=1.5)
            if res.status_code == 200:
                switches = res.json()
                if isinstance(switches, list) and len(switches) > 0:
                    self.is_connected = True
                    self.cached_switches = [str(s) for s in switches]
                    self.last_switches_fetch = time.time()
                    return self.cached_switches
        except Exception as e:
            logger.error(f"[Telemetry Error] Không thể lấy danh sách switch từ endpoint dự phòng {url}: {e}")

        # Khi Controller không phản hồi hoặc mất kết nối:
        # Tuyệt đối cấm tự sinh 17 switch ảo từ metadata theo Principle II & Principle VIII
        self.is_connected = False
        self.cached_switches.clear()
        self.last_switches_fetch = 0.0
        logger.error(
            "[Telemetry Error] Không thể kết nối tới Ryu Controller (/v1.0/topology/switches và /stats/switches). "
            "Trả về danh sách rỗng [] theo Principle VIII, cấm nạp danh sách switch giả lập từ metadata."
        )
        return []

    def get_active_routes(self) -> List[Dict[str, Any]]:
        """
        Lấy danh sách các tuyến đường SDN thực tế do Ryu Controller đã cài đặt
        (Single Source of Truth: /v1.0/topology/active_routes).
        """
        url = f"{self.base_url}/v1.0/topology/active_routes"
        try:
            res = self.session.get(url, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list):
                    return data
        except Exception as e:
            logger.error(f"[Telemetry Error] Không thể lấy active routes từ {url}: {e}")
        return []

    def get_flow_stats(self, dpid: str = "1") -> List[Dict[str, Any]]:
        """
        Lấy toàn bộ Flow Table của OpenFlow Switch từ Ryu REST API (/stats/flow/<dpid>).
        Phục vụ Flow-rule-guided Path Tracing và phân tích lưu lượng theo từng flow.
        """
        # Chuẩn hóa dpid sang số nguyên cho Ryu API
        _, int_id, _ = self._parse_dpid(dpid)
        url = f"{self.base_url}/stats/flow/{int_id}"
        try:
            res = self.session.get(url, timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, dict):
                    for k in (int_id, str(int_id), f"{int_id:016d}", f"{int_id:016x}"):
                        if k in data and isinstance(data[k], list):
                            return data[k]
                    for v in data.values():
                        if isinstance(v, list):
                            return v
        except Exception as e:
            logger.error(f"[Telemetry Error] Không thể lấy flow stats cho switch {dpid} từ {url}: {e}")
        return []

    def get_port_stats(self, dpid: Any = "1") -> List[Dict[str, Any]]:
        """Lấy thông số Port Stats từ OpenFlow Switch."""
        _, int_id, _ = self._parse_dpid(dpid)
        url = f"{self.base_url}/stats/port/{int_id}"
        try:
            res = self.session.get(url, timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, dict):
                    for k in (int_id, str(int_id), f"{int_id:016d}", f"{int_id:016x}"):
                        if k in data:
                            self.is_connected = True
                            return data[k]
                    for v in data.values():
                        if isinstance(v, list):
                            self.is_connected = True
                            return v
        except Exception as e:
            logger.error(f"[Telemetry Error] Không thể lấy port stats cho switch {dpid} (int={int_id}) từ {url}: {e}")
        return []

    def get_telemetry_summary(self) -> Optional[Dict[str, Any]]:
        """
        Truy vấn REST API đo đạc bậc cao (/v1.0/telemetry/summary) từ Ryu Controller (Bước 7).
        Chỉ gửi 1 HTTP request duy nhất thay vì 17 requests quét switch.
        Trả về None nếu Controller không hỗ trợ endpoint này (để tự động fallback về get_network_telemetry).
        """
        # Nếu đã xác định Controller không hỗ trợ endpoint này (Sticky Feature Detection), bỏ qua ngay
        if self._has_summary_api is False:
            return None

        url = f"{self.base_url}/v1.0/telemetry/summary"
        try:
            res = self.session.get(url, timeout=self.ryu_request_timeout)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, dict) and data.get("is_connected"):
                    self._has_summary_api = True
                    self.is_connected = True
                    p_bw = data.get("port_bandwidth_map", {})
                    p_util = data.get("port_utilization_map", {})
                    p_loss = data.get("port_loss_map", {})
                    if p_bw:
                        self.port_bandwidth_map.update(p_bw)
                    if p_util:
                        self.port_utilization_map.update(p_util)
                    if p_loss:
                        self.port_loss_map.update(p_loss)

                    # Top heavy flows đã được Controller tính toán sẵn hoặc lấy từ data;
                    # nếu /v1.0/telemetry/summary chưa trả về top_heavy_flows thì chỉ quét các switch đang có lưu lượng > 0 Mbps
                    # theo nhịp TTL cache (1.5s) để tránh dội bom /stats/flow/* mỗi 0.5s vào Ryu WSGI đơn luồng.
                    top_flows = data.get("top_heavy_flows", [])
                    max_bw_val = float(data.get("max_bandwidth_mbps", 0.0) or 0.0)
                    if max_bw_val <= 0.0:
                        with self._top_flows_lock:
                            self.last_top_flows = []
                            self.last_top_flows_fetch = 0.0
                    elif not top_flows and p_bw and max_bw_val > 0.0:
                        now_tf = time.time()
                        with self._top_flows_lock:
                            should_refresh_tf = (
                                self.last_top_flows_fetch <= 0.0
                                or (now_tf - self.last_top_flows_fetch) >= self.top_flows_cache_ttl
                            )
                            cached_tf = list(self.last_top_flows)
                        if should_refresh_tf:
                            summary_dpids = sorted({
                                k.split("_")[0] for k, v in p_bw.items()
                                if "_" in k and k.split("_")[0].isdigit() and float(v or 0.0) > 0.0
                            })
                            if summary_dpids:
                                top_flows = self.get_top_heavy_flows(top_n=5, dpids=summary_dpids)
                                with self._top_flows_lock:
                                    self.last_top_flows = list(top_flows)
                                    self.last_top_flows_fetch = time.time()
                        else:
                            top_flows = cached_tf

                    return {
                        "max_bandwidth_mbps": float(data.get("max_bandwidth_mbps", 0.0)),
                        "active_switches": data.get("active_switches", 0),
                        "is_connected": True,
                        "packet_loss": float(data.get("packet_loss", 0.0)),
                        "port_bandwidth_map": dict(self.port_bandwidth_map),
                        "port_utilization_map": dict(self.port_utilization_map),
                        "port_loss_map": dict(self.port_loss_map),
                        "top_heavy_flows": top_flows
                    }
            elif res.status_code == 404:
                # 404 Not Found: Ryu Controller là baseline cũ hoặc không chạy module summary
                self._has_summary_api = False
                if not self._summary_fallback_warned:
                    logger.warning(
                        f"[Telemetry Architecture Notice] Ryu Controller ({self.base_url}) KHÔNG hỗ trợ endpoint bậc cao "
                        f"'/v1.0/telemetry/summary' (HTTP 404). Hệ thống tự động chuyển sang chế độ FALLBACK "
                        f"(quét per-switch port stats qua ThreadPoolExecutor). "
                        f"Lưu ý: Để tối ưu giảm 90% HTTP request và CPU, hãy khởi chạy Ryu với controller/ryu_app.py đạt chuẩn Bước 7."
                    )
                    self._summary_fallback_warned = True
                return None
            else:
                logger.warning(f"[Telemetry Warning] /v1.0/telemetry/summary trả về HTTP {res.status_code}")
                return None
        except requests.Timeout as e:
            # Timeout tạm thời: fail-fast chu kỳ này, giữ _has_summary_api=True để không dội thêm 17 request quét từng switch
            logger.warning(f"[Telemetry Summary Timeout] Ryu phản hồi chậm vượt {self.ryu_request_timeout}s ({url}): {e}")
            self.is_connected = False
            return None
        except requests.ConnectionError as e:
            # Mất kết nối TCP thực sự: có thể Ryu vừa restart, reset sticky detection để lần nối lại tự kiểm tra lại
            logger.debug(f"[Telemetry Summary Connection Error] Không thể kết nối tới Ryu ({url}): {e}")
            self.is_connected = False
            self._has_summary_api = None
            return None
        except Exception as e:
            logger.error(f"[Telemetry Summary Error] Lỗi ngoại lệ khi truy vấn /v1.0/telemetry/summary: {e}", exc_info=e)
            return None

    def get_network_telemetry(self) -> Dict[str, Any]:
        """
        Thu thập chỉ số băng thông đỉnh thực tế từ Switch (Bước 7 - Adaptive High-Level API).
        Ưu tiên gọi /v1.0/telemetry/summary (1 request duy nhất); nếu không có, tự động fallback
        về quét từng port stats qua ThreadPoolExecutor như cũ có cảnh báo rõ ràng.
        """
        # Bước 7: Ưu tiên High-Level Telemetry API từ Control Plane
        high_level_data = self.get_telemetry_summary()
        if high_level_data is not None:
            return high_level_data

        # Nếu Controller đã xác nhận dùng summary API (_has_summary_api is True) nhưng vừa timeout/sập,
        # fail-fast ngay không dội thêm 18 request quét từng switch lên Ryu đang bận.
        if self._has_summary_api is True:
            self.is_connected = False
            return {
                "max_bandwidth_mbps": 0.0,
                "active_switches": 0,
                "is_connected": False,
                "packet_loss": 0.0,
                "port_bandwidth_map": {},
                "port_utilization_map": {},
                "port_loss_map": {},
                "top_heavy_flows": []
            }

        # Fallback về quét per-switch port stats qua ThreadPoolExecutor
        now = time.time()
        if now - self.last_full_scan > 10.0 or not self.active_dpids:
            switches = self.get_switches()
            self.last_full_scan = now
        else:
            switches = self.active_dpids

        # Tránh lỗi ThreadPoolExecutor(max_workers=0) khi Controller ngắt kết nối (switches = [])
        if not switches:
            self.is_connected = False
            self.active_dpids.clear()
            self.cached_switches.clear()
            self.last_switches_fetch = 0.0
            self.port_bandwidth_map.clear()
            self.port_utilization_map.clear()
            self.port_loss_map.clear()
            self.prev_port_map.clear()
            self.prev_loss_port_map.clear()
            self.prev_flow_map.clear()
            return {
                "max_bandwidth_mbps": 0.0,
                "active_switches": 0,
                "is_connected": False,
                "packet_loss": 0.0,
                "port_bandwidth_map": {},
                "port_utilization_map": {},
                "port_loss_map": {},
                "top_heavy_flows": []
            }

        max_bw = 0.0
        active_switch_count = 0
        new_active_dpids = []

        def fetch_switch_stats(dpid_str: str):
            return dpid_str, self.get_port_stats(dpid_str)

        with ThreadPoolExecutor(max_workers=min(len(switches), 16)) as executor:
            stats_results = list(executor.map(fetch_switch_stats, switches))

        total_dropped_delta = 0
        total_packets_delta = 0
        max_active_loss = 0.0

        for dpid, port_stats in stats_results:
            if port_stats:
                active_switch_count += 1
                if dpid not in new_active_dpids:
                    new_active_dpids.append(dpid)

                for stat in port_stats:
                    raw_port_no = stat.get("port_no", "")
                    if raw_port_no is None or str(raw_port_no).strip() == "":
                        continue
                    try:
                        parsed_port = self._parse_port(raw_port_no)
                    except ValueError:
                        continue
                    if parsed_port <= 0:
                        continue
                    port_no = str(parsed_port)

                    rx_bytes = stat.get("rx_bytes", 0)
                    tx_bytes = stat.get("tx_bytes", 0)
                    rx_pkts = stat.get("rx_packets", 0)
                    tx_pkts = stat.get("tx_packets", 0)
                    rx_drop = stat.get("rx_dropped", 0) + stat.get("rx_errors", 0)
                    tx_drop = stat.get("tx_dropped", 0) + stat.get("tx_errors", 0)

                    port_key = f"{dpid}_{port_no}"

                    if port_key in self.prev_port_map:
                        prev_entry = self.prev_port_map[port_key]
                        prev_rx, prev_tx, prev_t = prev_entry[0], prev_entry[1], prev_entry[2]
                        dt = max(0.1, now - prev_t)

                        if rx_bytes >= prev_rx and tx_bytes >= prev_tx:
                            rx_delta = rx_bytes - prev_rx
                            tx_delta = tx_bytes - prev_tx
                            rx_mbps = round((rx_delta * 8.0) / (dt * 1e6), 2)
                            tx_mbps = round((tx_delta * 8.0) / (dt * 1e6), 2)
                            port_mbps = max(rx_mbps, tx_mbps)
                            self.port_bandwidth_map[port_key] = port_mbps
                            # Lưu thêm các định dạng key để tra cứu linh hoạt
                            hex_dp, int_dp, sw_name = self._parse_dpid(dpid)
                            self.port_bandwidth_map[f"{sw_name}_{port_no}"] = port_mbps
                            self.port_bandwidth_map[f"{int_dp}_{port_no}"] = port_mbps
                            self.port_bandwidth_map[f"{hex_dp}_{port_no}"] = port_mbps

                            # Tính % Utilization tức thời của port
                            try:
                                capacity_mbps = self.get_port_capacity(dpid, port_no)
                                port_util = round((port_mbps / max(0.1, capacity_mbps)) * 100.0, 2)
                                port_util = min(100.0, port_util)
                                self.port_utilization_map[port_key] = port_util
                                self.port_utilization_map[f"{sw_name}_{port_no}"] = port_util
                                self.port_utilization_map[f"{int_dp}_{port_no}"] = port_util
                                self.port_utilization_map[f"{hex_dp}_{port_no}"] = port_util
                            except KeyError as e:
                                logger.error(f"[Telemetry Error] Không thể tính port utilization cho {dpid}_{port_no}: {e}")

                            if port_mbps > max_bw:
                                max_bw = port_mbps
                        else:
                            hex_dp, int_dp, sw_name = self._parse_dpid(dpid)
                            self.port_bandwidth_map[port_key] = 0.0
                            self.port_bandwidth_map[f"{sw_name}_{port_no}"] = 0.0
                            self.port_bandwidth_map[f"{int_dp}_{port_no}"] = 0.0
                            self.port_bandwidth_map[f"{hex_dp}_{port_no}"] = 0.0
                            self.port_utilization_map[port_key] = 0.0
                            self.port_utilization_map[f"{sw_name}_{port_no}"] = 0.0
                            self.port_utilization_map[f"{int_dp}_{port_no}"] = 0.0
                            self.port_utilization_map[f"{hex_dp}_{port_no}"] = 0.0
                            self.port_loss_map[port_key] = 0.0
                            self.port_loss_map[f"{sw_name}_{port_no}"] = 0.0
                            self.port_loss_map[f"{int_dp}_{port_no}"] = 0.0
                            self.port_loss_map[f"{hex_dp}_{port_no}"] = 0.0

                        if len(prev_entry) >= 7:
                            prev_rx_pkts, prev_tx_pkts = prev_entry[3], prev_entry[4]
                            prev_rx_drop, prev_tx_drop = prev_entry[5], prev_entry[6]
                            if (
                                rx_pkts >= prev_rx_pkts
                                and tx_pkts >= prev_tx_pkts
                                and rx_drop >= prev_rx_drop
                                and tx_drop >= prev_tx_drop
                            ):
                                p_delta = (rx_pkts - prev_rx_pkts) + (tx_pkts - prev_tx_pkts)
                                d_delta = (rx_drop - prev_rx_drop) + (tx_drop - prev_tx_drop)

                                # Tính tỷ lệ mất gói tức thời trên từng cổng riêng biệt
                                port_loss = 0.0
                                if (p_delta + d_delta) > 0:
                                    port_loss = max(0.0, min(100.0, round((d_delta / float(p_delta + d_delta)) * 100.0, 2)))

                                self.port_loss_map[port_key] = port_loss
                                self.port_loss_map[f"{sw_name}_{port_no}"] = port_loss
                                self.port_loss_map[f"{int_dp}_{port_no}"] = port_loss
                                self.port_loss_map[f"{hex_dp}_{port_no}"] = port_loss

                                # Topology-Agnostic: Ghi nhận tỷ lệ rớt gói cao nhất trên các cổng có phát sinh lưu lượng (Principle VI, VIII, XI)
                                if (p_delta + d_delta) > 0 and port_loss > max_active_loss:
                                    max_active_loss = port_loss

                                total_packets_delta += max(0, p_delta)
                                total_dropped_delta += max(0, d_delta)
                            else:
                                hex_dp, int_dp, sw_name = self._parse_dpid(dpid)
                                self.port_loss_map[port_key] = 0.0
                                self.port_loss_map[f"{sw_name}_{port_no}"] = 0.0
                                self.port_loss_map[f"{int_dp}_{port_no}"] = 0.0
                                self.port_loss_map[f"{hex_dp}_{port_no}"] = 0.0
                    else:
                        # Khởi tạo snapshot lần đầu tiên cho cổng
                        hex_dp, int_dp, sw_name = self._parse_dpid(dpid)
                        self.port_bandwidth_map[port_key] = 0.0
                        self.port_bandwidth_map[f"{sw_name}_{port_no}"] = 0.0
                        self.port_bandwidth_map[f"{int_dp}_{port_no}"] = 0.0
                        self.port_bandwidth_map[f"{hex_dp}_{port_no}"] = 0.0
                        self.port_utilization_map[port_key] = 0.0
                        self.port_utilization_map[f"{sw_name}_{port_no}"] = 0.0
                        self.port_utilization_map[f"{int_dp}_{port_no}"] = 0.0
                        self.port_utilization_map[f"{hex_dp}_{port_no}"] = 0.0
                        self.port_loss_map[port_key] = 0.0
                        self.port_loss_map[f"{sw_name}_{port_no}"] = 0.0
                        self.port_loss_map[f"{int_dp}_{port_no}"] = 0.0
                        self.port_loss_map[f"{hex_dp}_{port_no}"] = 0.0

                    self.prev_port_map[port_key] = (rx_bytes, tx_bytes, now, rx_pkts, tx_pkts, rx_drop, tx_drop)

        if new_active_dpids:
            self.active_dpids = new_active_dpids
        elif active_switch_count == 0:
            self.active_dpids = []

        # Tính tỷ lệ rớt gói (%) theo Principle VI, VIII & XI (Topology-Agnostic Zero-Code-Modification):
        # 1. Khi có lưu lượng và xuất hiện rớt gói: lấy điểm nghẽn cao nhất (max_active_loss)
        #    để phản ánh trung thực mắt xích tắc nghẽn, tránh bị pha loãng bởi các cổng không nghẽn.
        # 2. Khi có lưu lượng nhưng không có cổng nào rớt gói: trả về 0.0%.
        # 3. Khi mạng IDLE (total delta = 0): trả về 0.0%, tuyệt đối không fallback về bộ đếm tích lũy lịch sử.
        if (total_packets_delta + total_dropped_delta) > 0:
            calc_loss = max_active_loss
        else:
            calc_loss = 0.0

        # Thu thập Top Heavy Flows định kỳ (chỉ quét khi có lưu lượng > 0 Mbps)
        top_flows = []
        if active_switch_count > 0 and max_bw > 0.0:
            target_flow_dpids = new_active_dpids or switches
            top_flows = self.get_top_heavy_flows(top_n=3, dpids=target_flow_dpids)

        self.is_connected = (active_switch_count > 0)
        if not self.is_connected:
            self.active_dpids.clear()
            self.cached_switches.clear()
            self.last_switches_fetch = 0.0
            self.port_bandwidth_map.clear()
            self.port_utilization_map.clear()
            self.port_loss_map.clear()
            self.prev_port_map.clear()
            self.prev_loss_port_map.clear()
            self.prev_flow_map.clear()

        return {
            "max_bandwidth_mbps": max_bw if self.is_connected else 0.0,
            "active_switches": active_switch_count,
            "is_connected": self.is_connected,
            "packet_loss": round(calc_loss, 2) if self.is_connected else 0.0,
            "port_bandwidth_map": dict(self.port_bandwidth_map) if self.is_connected else {},
            "port_utilization_map": dict(self.port_utilization_map) if self.is_connected else {},
            "port_loss_map": dict(self.port_loss_map) if self.is_connected else {},
            "top_heavy_flows": top_flows if self.is_connected else []
        }

    def get_port_capacity(self, dpid: Any, port_no: Any) -> float:
        """
        Tra cứu công suất danh định (Mbps) của một cổng switch từ topology_metadata.json.
        Tuyệt đối không hardcode, cấm silent fallback theo Principle VIII.1 & VIII.8.
        """
        hex_dp, int_dp, sw_name = self._parse_dpid(dpid)
        p_str = str(port_no)

        candidates = [
            f"{int_dp}_{p_str}",
            f"{sw_name}_{p_str}",
            f"{hex_dp}_{p_str}",
            f"{dpid}_{p_str}",
            f"{int(int_dp):016d}_{p_str}" if isinstance(int_dp, (int, str)) and str(int_dp).isdigit() else ""
        ]
        for c in candidates:
            if c and c in _PORT_CAPACITY_MAP:
                return _PORT_CAPACITY_MAP[c]

        err_msg = (
            f"[Capacity Resolution Error] Không tìm thấy công suất danh định cho switch {sw_name} "
            f"(dpid={dpid}, int={int_dp}) port {port_no} trong topology_metadata.json! "
            f"Cấm fallback hardcode theo Principle VIII.1 & VIII.8."
        )
        logger.error(err_msg)
        raise KeyError(err_msg)

    def get_port_utilization(self, dpid: Any, port_no: Any) -> float:
        """Lấy % tải (Utilization) thực tế đo được trên một cổng cụ thể của Switch."""
        _, int_dp, sw_name = self._parse_dpid(dpid)
        p_str = str(port_no)
        candidates = [
            f"{dpid}_{p_str}",
            f"{int_dp}_{p_str}",
            f"{sw_name}_{p_str}",
            f"{int(int_dp):016d}_{p_str}" if isinstance(int_dp, (int, str)) and str(int_dp).isdigit() else ""
        ]
        for c in candidates:
            if c and c in self.port_utilization_map:
                return self.port_utilization_map[c]
        return 0.0

    def get_port_loss(self, dpid: Any, port_no: Any) -> float:
        """Lấy % Packet Loss tức thời đo được trên một cổng cụ thể của Switch."""
        _, int_dp, sw_name = self._parse_dpid(dpid)
        p_str = str(port_no)
        candidates = [
            f"{dpid}_{p_str}",
            f"{int_dp}_{p_str}",
            f"{sw_name}_{p_str}",
            f"{int(int_dp):016d}_{p_str}" if isinstance(int_dp, (int, str)) and str(int_dp).isdigit() else ""
        ]
        for c in candidates:
            if c and c in self.port_loss_map:
                return self.port_loss_map[c]
        return 0.0

    def _get_flow_signature(self, dpid_int: int, match: Dict[str, Any], priority: int = 0) -> str:
        """Tạo định danh luồng duy nhất (Flow Signature) dựa trên DPID, priority và toàn bộ match fields."""
        match_items = ",".join(f"{k}={v}" for k, v in sorted(match.items()))
        return f"{dpid_int}_p{priority}_{match_items}"

    def get_top_heavy_flows(self, top_n: int = 3, dpids: Optional[List[Any]] = None) -> List[Dict[str, Any]]:
        """
        Bóc tách và xếp hạng Top Heavy Flows (luồng chiếm nhiều băng thông nhất)
        dựa trên biến thiên lưu lượng tức thời (Flow Delta Rate) giữa 2 chu kỳ đo.
        """
        now = time.time()
        target_dpids = dpids if dpids is not None else (self.active_dpids or self.get_switches())
        if not target_dpids:
            return []

        parsed_targets = []
        for dpid_raw in target_dpids:
            hex_dp, int_dp, sw_name = self._parse_dpid(dpid_raw)
            parsed_targets.append((int_dp, sw_name))

        def _fetch_entries(target: Tuple[int, str]) -> Tuple[int, str, List[Dict[str, Any]]]:
            int_dp, sw_name = target
            try:
                entries = self.get_flow_stats(str(int_dp))
            except Exception as e:
                logger.error(f"[Telemetry Error] Lỗi trích xuất flow entries cho switch {int_dp}: {e}")
                entries = []
            return int_dp, sw_name, (entries or [])

        if len(parsed_targets) == 1:
            fetched_batches = [_fetch_entries(parsed_targets[0])]
        else:
            with ThreadPoolExecutor(max_workers=min(len(parsed_targets), 4)) as executor:
                fetched_batches = list(executor.map(_fetch_entries, parsed_targets))

        active_flows = []

        for int_dp, sw_name, flow_entries in fetched_batches:
            if not flow_entries:
                continue

            for flow in flow_entries:
                priority = flow.get("priority", 0)
                # Bỏ qua Table-miss entry (priority 0) hoặc flow không có match
                if priority == 0:
                    continue

                match = flow.get("match", {})
                if not match:
                    continue

                src_ip = match.get("ipv4_src", match.get("nw_src", match.get("eth_src", match.get("dl_src"))))
                dst_ip = match.get("ipv4_dst", match.get("nw_dst", match.get("eth_dst", match.get("dl_dst"))))
                if not src_ip or not dst_ip:
                    continue

                proto_num = match.get("ip_proto", match.get("nw_proto"))
                proto_str = "TCP" if proto_num == 6 else ("UDP" if proto_num == 17 else ("ICMP" if proto_num == 1 else "IP"))
                dst_port = match.get("tcp_dst", match.get("udp_dst", match.get("tp_dst", match.get("tcp_src", match.get("udp_src", 0)))))
                in_port = match.get("in_port", 0)

                byte_count = flow.get("byte_count", 0)
                packet_count = flow.get("packet_count", 0)
                duration_sec = flow.get("duration_sec", 0)

                flow_sig = self._get_flow_signature(int_dp, match, priority=priority)

                flow_mbps = 0.0
                packet_rate = 0.0

                if flow_sig in self.prev_flow_map:
                    prev_bytes, prev_pkts, prev_t = self.prev_flow_map[flow_sig]
                    dt = max(0.1, now - prev_t)
                    if byte_count >= prev_bytes:
                        delta_bytes = byte_count - prev_bytes
                        flow_mbps = round((delta_bytes * 8.0) / (dt * 1e6), 2)
                    if packet_count >= prev_pkts:
                        delta_pkts = packet_count - prev_pkts
                        packet_rate = round(delta_pkts / dt, 1)
                elif byte_count > 0:
                    eff_duration = max(0.5, float(duration_sec))
                    flow_mbps = round((byte_count * 8.0) / (eff_duration * 1e6), 2)
                    packet_rate = round(packet_count / eff_duration, 1)

                self.prev_flow_map[flow_sig] = (byte_count, packet_count, now)

                if flow_mbps <= 0.0:
                    continue

                active_flows.append({
                    "flow_id": flow_sig,
                    "dpid": str(int_dp),
                    "switch_name": sw_name,
                    "src_ip": str(src_ip),
                    "dst_ip": str(dst_ip),
                    "protocol": proto_str,
                    "dst_port": dst_port,
                    "in_port": in_port,
                    "bandwidth_mbps": flow_mbps,
                    "packet_rate_pps": packet_rate,
                    "byte_count": byte_count,
                    "packet_count": packet_count,
                    "duration_sec": duration_sec,
                    "priority": priority,
                    "actions": flow.get("actions", [])
                })

        # Dọn dẹp cache flow cũ quá hạn (> 30s) tránh phình to bộ nhớ (Memory Leak Prevention)
        if len(self.prev_flow_map) > 200:
            cutoff_t = now - 30.0
            self.prev_flow_map = {k: v for k, v in self.prev_flow_map.items() if len(v) >= 3 and v[2] > cutoff_t}

        # Sắp xếp giảm dần theo tốc độ băng thông tức thời, ưu tiên biến thiên delta
        sorted_flows = sorted(
            active_flows,
            key=lambda f: (f["bandwidth_mbps"], f["byte_count"]),
            reverse=True
        )

        return sorted_flows[:top_n]

    def get_port_bandwidth(self, dpid: Any, port_no: Any) -> float:
        """Lấy lưu lượng (Mbps) thực tế đo được trên một cổng cụ thể của Switch."""
        _, int_dp, sw_name = self._parse_dpid(dpid)
        p_str = str(port_no)
        candidates = [
            f"{dpid}_{p_str}",
            f"{int_dp}_{p_str}",
            f"{sw_name}_{p_str}",
            f"{int(int_dp):016d}_{p_str}" if isinstance(int_dp, (int, str)) and str(int_dp).isdigit() else ""
        ]
        for c in candidates:
            if c and c in self.port_bandwidth_map:
                return self.port_bandwidth_map[c]
        return 0.0

    def _resolve_ports_for_path_links(self, path_links: Optional[List[str]]) -> Set[str]:
        """
        Trích xuất tập hợp các định danh cổng switch (port keys) thuộc danh sách liên kết.
        Tra cứu hoàn toàn từ Single Source of Truth _LINK_PORTS_MAP (Zero Hardcoding).
        """
        if not path_links:
            return set()

        target_ports: Set[str] = set()

        for lk in path_links:
            lk_str = str(lk).strip()
            if lk_str.startswith("link_"):
                lk_str = lk_str[5:].strip()

            if lk_str in _LINK_PORTS_MAP:
                target_ports.update(_LINK_PORTS_MAP[lk_str])
                continue

            u_raw, v_raw = "", ""
            if "-" in lk_str:
                parts = lk_str.split("-", 1)
                u_raw = parts[0].split(":", 1)[0].strip()
                v_raw = parts[1].split(":", 1)[0].strip()
            elif "_" in lk_str:
                parts = lk_str.split("_")
                if len(parts) >= 2:
                    u_raw = parts[0].split(":", 1)[0].strip()
                    v_raw = parts[1].split(":", 1)[0].strip()

            if u_raw and v_raw:
                try:
                    _, u_int, u_name = self._parse_dpid(u_raw)
                    _, v_int, v_name = self._parse_dpid(v_raw)
                    for ck in (
                        f"{u_int}-{v_int}",
                        f"{min(u_int, v_int)}-{max(u_int, v_int)}",
                        f"{u_name.lower()}-{v_name.lower()}",
                    ):
                        if ck in _LINK_PORTS_MAP:
                            target_ports.update(_LINK_PORTS_MAP[ck])
                            break
                except ValueError as e:
                    logger.warning(f"[Telemetry Port Warning] Không thể phân giải DPID trong link '{lk}': {e}")

        return target_ports

    def calculate_path_bandwidth(self, path_links: Optional[List[str]]) -> float:
        """
        Tính toán lưu lượng (Mbps) thực tế đo được trên các liên kết thuộc một tuyến cụ thể (Path-Scoped Bandwidth).
        Tuân thủ nghiêm ngặt:
        - Principle VI (Scoped Bottleneck Measurement): Băng thông tuyến là thông lượng cực đại
          giữa các cổng switch tham gia vào tuyến đó.
        - Principle VIII (No Silent Fallbacks & No Mock Data): Trích xuất trực tiếp từ port_bandwidth_map thực tế.
        - Principle XI (Topology-Agnostic): Tra cứu liên kết linh hoạt qua SSOT _LINK_PORTS_MAP.
        Nếu không có path_links (mạng IDLE hoặc chưa có luồng), trả về 0.0 Mbps.
        """
        target_ports = self._resolve_ports_for_path_links(path_links)
        if not target_ports:
            return 0.0

        path_bws = [self.port_bandwidth_map[p] for p in target_ports if p in self.port_bandwidth_map]
        return max(path_bws) if path_bws else 0.0

    def get_bottleneck_switch(self, path_links: Optional[List[str]]) -> Optional[str]:
        """
        Xác định Switch cổ chai (Bottleneck Switch DPID) trên tuyến đường hoạt động.
        Tìm cổng có % utilization cao nhất trên các liên kết thuộc tuyến từ port_utilization_map.
        Chỉ ghi nhận bottleneck switch khi % utilization > 0.0%.
        Nếu mạng rảnh rỗi hoặc không có cổng nào có tải > 0.0%, trả về None.
        Tuân thủ Nguyên tắc II, VI & VIII: Zero Mock, Zero Silent Fallback, Scoped Bottleneck Measurement.
        """
        target_ports = self._resolve_ports_for_path_links(path_links)
        if not target_ports:
            return None

        path_port_util = {
            p: self.port_utilization_map[p]
            for p in target_ports
            if p in self.port_utilization_map
        }
        if not path_port_util:
            return None

        highest_util_port, highest_util_val = max(path_port_util.items(), key=lambda x: x[1])
        if highest_util_val <= 0.0:
            return None

        raw_sw = str(highest_util_port).split("_")[0]
        try:
            _, int_dp, _ = self._parse_dpid(raw_sw)
            return str(int_dp)
        except ValueError:
            return str(raw_sw).lstrip("s") if str(raw_sw).startswith("s") else str(raw_sw)

    def calculate_throughput_mbps(self, current_bytes: int) -> float:
        """Tính toán băng thông tức thời Throughput (Mbps)."""
        now = time.time()
        dt = max(0.1, now - self.prev_timestamp)

        if self.prev_byte_count == 0 or current_bytes < self.prev_byte_count:
            self.prev_byte_count = current_bytes
            self.prev_timestamp = now
            return 0.0

        bytes_delta = current_bytes - self.prev_byte_count
        mbps = (bytes_delta * 8) / (dt * 1e6)
        
        self.prev_byte_count = current_bytes
        self.prev_timestamp = now
        return round(mbps, 2)

    def calculate_packet_loss(
        self,
        port_stats: List[Dict[str, Any]],
        dpid: Optional[Any] = None
    ) -> float:
        """
        Tính tỉ lệ mất gói tức thời (Packet Loss Rate %) từ OpenFlow Port Stats.
        Tuân thủ nghiêm ngặt Principle V (Observation Window & Timing Alignment) & Principle VIII.2 (No Cumulative Bias):
        - Sử dụng biến thiên delta giữa 2 chu kỳ đo đạc gần nhất thay vì số tích lũy lịch sử.
        - Công thức: delta_dropped / max(1, delta_packets + delta_dropped) * 100.0.
        - Tuyệt đối không tính trên tổng tích lũy vô hạn (tránh thiên lệch thời gian).
        """
        if not port_stats:
            return 0.0

        total_delta_pkts = 0
        total_delta_drops = 0
        has_delta = False

        for stat in port_stats:
            raw_p = stat.get("port_no", "")
            if raw_p is None or str(raw_p).strip() == "":
                continue
            try:
                parsed_p = self._parse_port(raw_p)
            except ValueError:
                continue
            if parsed_p <= 0:
                continue
            p_str = str(parsed_p)

            # Nếu dữ liệu đã được tính sẵn delta_packets và delta_dropped
            if "delta_packets" in stat or "delta_dropped" in stat:
                d_p = int(stat.get("delta_packets", 0))
                d_d = int(stat.get("delta_dropped", 0))
                total_delta_pkts += max(0, d_p)
                total_delta_drops += max(0, d_d)
                has_delta = True
                continue

            # Xác định khóa duy nhất cho cổng
            sw_id = str(dpid) if dpid is not None else str(stat.get("dpid", "sw"))
            port_key = f"{sw_id}_{p_str}"

            dropped = int(
                stat.get("rx_dropped", 0) +
                stat.get("tx_dropped", 0) +
                stat.get("rx_errors", 0) +
                stat.get("tx_errors", 0)
            )
            packets = int(
                stat.get("rx_packets", 0) +
                stat.get("tx_packets", 0)
            )

            if port_key in self.prev_loss_port_map:
                prev_pkts, prev_drops = self.prev_loss_port_map[port_key]
                if packets >= prev_pkts and dropped >= prev_drops:
                    p_delta = packets - prev_pkts
                    d_delta = dropped - prev_drops
                    total_delta_pkts += p_delta
                    total_delta_drops += d_delta
                    has_delta = True
                elif packets < prev_pkts:
                    logger.warning(
                        f"[Telemetry Warning] Phát hiện counter reset trên port {port_key}: "
                        f"pkts={packets} < prev={prev_pkts}"
                    )

            # Cập nhật snapshot cho chu kỳ kế tiếp
            self.prev_loss_port_map[port_key] = (packets, dropped)

        if has_delta and (total_delta_pkts + total_delta_drops) > 0:
            loss_percent = (total_delta_drops / float(total_delta_pkts + total_delta_drops)) * 100.0
            return round(loss_percent, 2)

        return 0.0

    def _resolve_nominal_path_latency(self, path_links: Optional[List[str]]) -> float:
        """
        Tự động tính tổng độ trễ danh định (ms) của toàn bộ các chặng trong path_links
        trực tiếp từ bảng _LINK_DELAY_MAP (nạp từ topology_metadata.json - SSOT).
        Triệt tiêu hoàn toàn việc phụ thuộc vào tham số 0.0 mặc định từ caller.
        """
        if not path_links:
            return 0.0
        total_delay = 0.0
        for lk in path_links:
            lk_str = str(lk).strip()
            if lk_str.startswith("link_"):
                lk_str = lk_str[5:].strip()

            if lk_str in _LINK_DELAY_MAP:
                total_delay += _LINK_DELAY_MAP[lk_str]
                continue

            u_raw, v_raw = "", ""
            if "-" in lk_str:
                parts = lk_str.split("-", 1)
                u_raw = parts[0].split(":", 1)[0].strip()
                v_raw = parts[1].split(":", 1)[0].strip()
            elif "_" in lk_str:
                parts = lk_str.split("_")
                if len(parts) >= 2:
                    u_raw = parts[0].split(":", 1)[0].strip()
                    v_raw = parts[1].split(":", 1)[0].strip()

            found_in_ssot = False
            if u_raw and v_raw:
                try:
                    _, u_int, u_name = self._parse_dpid(u_raw)
                    _, v_int, v_name = self._parse_dpid(v_raw)
                    for ck in (
                        f"{u_int}-{v_int}",
                        f"{min(u_int, v_int)}-{max(u_int, v_int)}",
                        f"{u_name.lower()}-{v_name.lower()}",
                    ):
                        if ck in _LINK_DELAY_MAP:
                            total_delay += _LINK_DELAY_MAP[ck]
                            found_in_ssot = True
                            break
                except ValueError as e:
                    logger.error(f"[Telemetry Latency Error] Không thể phân giải DPID trong link '{lk}': {e}")
                    raise KeyError(f"[Telemetry Latency Error] DPID không hợp lệ trong link '{lk}': {e}") from e

            if not found_in_ssot:
                err_msg = (
                    f"[Telemetry Latency Error] Liên kết '{lk}' không tồn tại trong bảng _LINK_DELAY_MAP "
                    f"(topology_metadata.json - SSOT)! Cấm fallback im lặng về 0.0 ms theo Principle VIII.2 & X."
                )
                logger.error(err_msg)
                raise KeyError(err_msg)
        return round(total_delay, 1)

    def calculate_latency_ms(
        self,
        base_latency_ms: Optional[float] = None,
        path_links: Optional[List[str]] = None
    ) -> float:
        """
        Tính toán độ trễ RTT thực tế theo từng tuyến đường (Path-Scoped RTT).
        Ưu tiên đọc số liệu RTT đo thực nghiệm từ Active Probing Engine cho các liên kết thuộc tuyến.
        Nếu truyền path_links (danh sách cặp link như ['12-16', '16-7']), tổng hợp RTT thực của các link đó.
        Nếu probe chưa sẵn sàng, sử dụng base_latency_ms hoặc tự động tra cứu tổng độ trễ danh định
        của path_links từ _LINK_DELAY_MAP (topology_metadata.json - SSOT).
        Tuyệt đối không lấy trung bình cộng toàn mạng (tránh pha loãng theo Principle II & V).
        """
        effective_base_latency = (
            float(base_latency_ms)
            if (base_latency_ms is not None and float(base_latency_ms) > 0.0)
            else self._resolve_nominal_path_latency(path_links)
        )

        # 1. Thử lấy RTT đo thực tế từ Active Probing cho các liên kết thuộc tuyến đường
        probe_data = self.get_active_probe_metrics()
        links_data = probe_data.get("links", {})
        if links_data and path_links:
            path_rtts = []
            missing_hops = []
            for lk in path_links:
                lk_str = str(lk).strip()
                if lk_str.startswith("link_"):
                    lk_str = lk_str[5:].strip()

                u_raw, v_raw = "", ""
                if "-" in lk_str:
                    parts = lk_str.split("-", 1)
                    u_raw = parts[0].split(":", 1)[0].strip()
                    v_raw = parts[1].split(":", 1)[0].strip()
                elif "_" in lk_str:
                    parts = lk_str.split("_")
                    if len(parts) >= 2:
                        u_raw = parts[0].split(":", 1)[0].strip()
                        v_raw = parts[1].split(":", 1)[0].strip()

                probe_stat = None
                if u_raw and v_raw:
                    try:
                        _, u_int, u_name = self._parse_dpid(u_raw)
                        _, v_int, v_name = self._parse_dpid(v_raw)
                        candidate_keys = [
                            f"{u_int}-{v_int}",
                            f"{min(u_int, v_int)}-{max(u_int, v_int)}",
                            f"{u_name}-{v_name}",
                            f"{v_name}-{u_name}",
                            lk_str
                        ]
                        for ck in candidate_keys:
                            if ck in links_data:
                                probe_stat = links_data[ck]
                                break
                    except ValueError as e:
                        logger.warning(f"[Telemetry Latency Warning] Không thể phân giải DPID trong liên kết '{lk}': {e}")
                        probe_stat = links_data.get(lk_str)
                else:
                    probe_stat = links_data.get(lk_str)

                if probe_stat:
                    rtt_val = probe_stat.get("avg_rtt_ms") or probe_stat.get("last_rtt_ms")
                    if rtt_val and float(rtt_val) > 0.0:
                        path_rtts.append(float(rtt_val))
                    else:
                        # NHÁNH 1: Tìm thấy bản ghi của link, NHƯNG giá trị RTT không hợp lệ (None hoặc <= 0.0)
                        missing_hops.append(str(lk))
                else:
                    # NHÁNH 2: Hoàn toàn KHÔNG tìm thấy bản ghi nào của link này trong dữ liệu probe trả về
                    missing_hops.append(str(lk))

            # Chỉ trả về tổng RTT thực nghiệm khi TẤT CẢ các hop trong path_links đều đã có số đo hợp lệ
            if path_rtts and len(path_rtts) == len(path_links):
                return round(sum(path_rtts), 1)

            # Cảnh báo tường minh khi thiếu hop thay vì fallback im lặng (Principle VIII.2, VIII.6 & VIII.8)
            logger.warning(
                f"[Telemetry Latency Warning] Tuyến {path_links} không thể đo đủ RTT thực nghiệm "
                f"(thiếu {len(missing_hops)}/{len(path_links)} hops: {missing_hops}). "
                f"Tạm thời cung cấp độ trễ danh định tĩnh ({effective_base_latency:.1f} ms) để duy trì telemetry."
            )
            return round(effective_base_latency, 1)

        # 2. Khi chưa có dữ liệu probe cho tuyến hoặc path_links rỗng
        if path_links:
            logger.warning(
                f"[Telemetry Latency Warning] Active Probing chưa sẵn sàng hoặc không có dữ liệu probe cho tuyến {path_links}. "
                f"Tạm thời cung cấp độ trễ danh định tĩnh ({effective_base_latency:.1f} ms) để duy trì telemetry."
            )
        return round(effective_base_latency, 1)


if __name__ == "__main__":
    monitor = ControllerMonitor()
    raw_topo = monitor.get_raw_topology()
    print(f"[Controller Monitor] Initialized | Live Connected: {raw_topo['is_live_connected']}")
    print(f"  Switches count: {raw_topo['raw_switches_count']}")
    print(f"  Links count: {raw_topo['raw_links_count']}")
    print(f"  Hosts count: {raw_topo['raw_hosts_count']}")

