"""
SDN Controller Telemetry Monitor
Thu thập số liệu thống kê OpenFlow (Flow stats, Port stats, Byte count, Packet count) từ các Switch.
"""

import time
import requests
from typing import Dict, Any, List
from concurrent.futures import ThreadPoolExecutor


class ControllerMonitor:
    """Module thu thập chỉ số mạng từ Ryu Controller REST API."""

    def __init__(self, ryu_base_url: str = "http://localhost:8080"):
        self.base_url = ryu_base_url
        self.session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=30, pool_maxsize=30, max_retries=1)
        self.session.mount("http://", adapter)
        self.prev_port_map: Dict[str, tuple] = {}  # key: "dpid_port", val: (rx_bytes, tx_bytes, time)
        self.prev_byte_count = 0
        self.prev_timestamp = time.time()
        self.is_connected = False
        self.cached_switches: List[str] = []
        self.last_switches_fetch: float = 0.0
        self.active_dpids: List[str] = []
        self.last_full_scan: float = 0.0


    def get_switches(self) -> List[str]:
        """Lấy danh sách các DPID của Switch đang kết nối tới Ryu Controller (cache 5s)."""
        now = time.time()
        if now - self.last_switches_fetch < 5.0 and self.cached_switches:
            return self.cached_switches

        url = f"{self.base_url}/stats/switches"
        try:
            res = self.session.get(url, timeout=1.5)
            if res.status_code == 200:
                switches = res.json()
                if isinstance(switches, list) and len(switches) > 0:
                    self.cached_switches = [str(s) for s in switches]
                    self.last_switches_fetch = now
                    return self.cached_switches
        except Exception:
            pass
        fallback = [str(i) for i in range(1, 18)]
        self.cached_switches = fallback
        self.last_switches_fetch = now
        return fallback

    def get_port_stats(self, dpid: str = "1") -> List[Dict[str, Any]]:
        """Lấy thông số Port Stats từ OpenFlow Switch."""
        url = f"{self.base_url}/stats/port/{dpid}"
        try:
            res = self.session.get(url, timeout=0.4)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, dict):
                    for k in (dpid, int(dpid), str(dpid), f"{int(dpid):016d}", f"{int(dpid):016x}"):
                        if k in data:
                            self.is_connected = True
                            return data[k]
                    for v in data.values():
                        if isinstance(v, list):
                            self.is_connected = True
                            return v
        except Exception:
            pass
        return []

    def get_network_telemetry(self) -> Dict[str, Any]:
        """Thu thập chỉ số băng thông đỉnh thực tế từ tất cả các Port của Switch (Per-Port Delta)."""
        now = time.time()
        if now - self.last_full_scan > 10.0 or not self.active_dpids:
            switches = self.get_switches()
            self.last_full_scan = now
        else:
            switches = self.active_dpids

        max_bw = 0.0
        active_switch_count = 0
        new_active_dpids = []

        def fetch_switch_stats(dpid_str: str):
            return dpid_str, self.get_port_stats(dpid_str)

        with ThreadPoolExecutor(max_workers=min(len(switches), 16)) as executor:
            stats_results = list(executor.map(fetch_switch_stats, switches))

        for dpid, port_stats in stats_results:
            if port_stats:
                active_switch_count += 1
                if dpid not in new_active_dpids:
                    new_active_dpids.append(dpid)

                for stat in port_stats:
                    port_no = str(stat.get("port_no", ""))
                    if port_no in ("4294967294", "LOCAL", "LOCAL_PORT", ""):
                        continue

                    rx_bytes = stat.get("rx_bytes", 0)
                    tx_bytes = stat.get("tx_bytes", 0)
                    port_key = f"{dpid}_{port_no}"

                    if port_key in self.prev_port_map:
                        prev_rx, prev_tx, prev_t = self.prev_port_map[port_key]
                        dt = max(0.1, now - prev_t)

                        if rx_bytes >= prev_rx and tx_bytes >= prev_tx:
                            rx_delta = rx_bytes - prev_rx
                            tx_delta = tx_bytes - prev_tx
                            rx_mbps = round((rx_delta * 8.0) / (dt * 1e6), 2)
                            tx_mbps = round((tx_delta * 8.0) / (dt * 1e6), 2)
                            port_mbps = max(rx_mbps, tx_mbps)

                            if port_mbps > max_bw:
                                max_bw = port_mbps

                    self.prev_port_map[port_key] = (rx_bytes, tx_bytes, now)

        if new_active_dpids:
            self.active_dpids = new_active_dpids

        self.is_connected = (active_switch_count > 0)
        return {
            "max_bandwidth_mbps": max_bw,
            "active_switches": active_switch_count,
            "is_connected": self.is_connected
        }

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

    def calculate_packet_loss(self, port_stats: List[Dict[str, Any]]) -> float:
        """Tính tỉ lệ mất gói (Packet Loss Rate) thực tế từ rx_dropped / tx_dropped của OpenFlow Port Stats."""
        if not port_stats:
            return 0.0

        total_dropped = sum(
            stat.get("rx_dropped", 0) + stat.get("tx_dropped", 0) + stat.get("rx_errors", 0) + stat.get("tx_errors", 0)
            for stat in port_stats
            if str(stat.get("port_no")) not in ("4294967294", "LOCAL")
        )
        total_packets = sum(
            stat.get("rx_packets", 0) + stat.get("tx_packets", 0)
            for stat in port_stats
            if str(stat.get("port_no")) not in ("4294967294", "LOCAL")
        )

        if total_packets + total_dropped == 0:
            return 0.0

        loss_ratio = total_dropped / float(total_packets + total_dropped)
        return round(loss_ratio, 4)

    def calculate_latency_ms(self, throughput_mbps: float, base_latency_ms: float = 5.0, link_capacity_mbps: float = 10.0) -> float:
        """Tính toán độ trễ RTT thực tế dựa trên Base Latency + Queueing Delay khi nghẽn băng thông."""
        if throughput_mbps <= 0:
            return base_latency_ms

        # Queueing delay tăng phi tuyến khi throughput tiệm cận capacity của link (M/M/1 queue model)
        utilization = min(0.99, throughput_mbps / link_capacity_mbps)
        queueing_delay = (utilization / (1.0 - utilization)) * 2.0  # ms
        total_latency = base_latency_ms + queueing_delay
        return round(total_latency, 2)


if __name__ == "__main__":
    monitor = ControllerMonitor()
    print("[Controller Monitor] Initialized:", monitor.get_port_stats())

