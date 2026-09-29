"""
SDN Controller Telemetry Monitor
Thu thập số liệu thống kê OpenFlow (Flow stats, Port stats, Byte count, Packet count) từ các Switch.
"""

import time
import requests
from typing import Dict, Any, List


class ControllerMonitor:
    """Module thu thập chỉ số mạng từ Ryu Controller REST API."""

    def __init__(self, ryu_base_url: str = "http://localhost:8080"):
        self.base_url = ryu_base_url
        self.prev_byte_count = 0
        self.prev_timestamp = time.time()
        self.is_connected = False

    def get_port_stats(self, dpid: str = "1") -> List[Dict[str, Any]]:
        """Lấy thông số Port Stats từ OpenFlow Switch."""
        url = f"{self.base_url}/stats/port/{dpid}"
        try:
            res = requests.get(url, timeout=1.5)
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
        self.is_connected = False
        return []

    def get_flow_stats(self, dpid: str = "1") -> List[Dict[str, Any]]:
        """Lấy danh sách các Flow Rule đang hoạt động."""
        url = f"{self.base_url}/stats/flow/{dpid}"
        try:
            res = requests.get(url, timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, dict):
                    for k in (dpid, int(dpid), str(dpid), f"{int(dpid):016d}", f"{int(dpid):016x}"):
                        if k in data:
                            return data[k]
                    for v in data.values():
                        if isinstance(v, list):
                            return v
        except Exception:
            pass
        return []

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

