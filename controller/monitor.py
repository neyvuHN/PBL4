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
        self.prev_bytes_map: Dict[str, int] = {}
        self.prev_time_map: Dict[str, float] = {}
        self.prev_byte_count = 0
        self.prev_timestamp = time.time()
        self.is_connected = False

    def get_switches(self) -> List[str]:
        """Lấy danh sách các DPID của Switch đang kết nối tới Ryu Controller."""
        url = f"{self.base_url}/stats/switches"
        try:
            res = requests.get(url, timeout=1.5)
            if res.status_code == 200:
                switches = res.json()
                if isinstance(switches, list) and len(switches) > 0:
                    return [str(s) for s in switches]
        except Exception:
            pass
        return [str(i) for i in range(1, 18)]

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
        return []

    def get_network_telemetry(self) -> Dict[str, Any]:
        """Thu thập chỉ số băng thông đỉnh thực tế từ tất cả các Switch trong mạng."""
        switches = self.get_switches()
        now = time.time()
        max_bw = 0.0
        active_switch_count = 0

        for dpid in switches:
            port_stats = self.get_port_stats(dpid)
            if port_stats:
                active_switch_count += 1
                total_bytes = sum(
                    stat.get("rx_bytes", 0) + stat.get("tx_bytes", 0)
                    for stat in port_stats
                    if str(stat.get("port_no")) not in ("4294967294", "LOCAL")
                )
                prev_bytes = self.prev_bytes_map.get(dpid, 0)
                prev_time = self.prev_time_map.get(dpid, now)
                dt = max(0.1, now - prev_time)

                if prev_bytes > 0 and total_bytes >= prev_bytes:
                    bytes_delta = total_bytes - prev_bytes
                    # Chia 2 vì tổng rx + tx trên cả 2 đầu liên kết
                    mbps = round(((bytes_delta * 8) / (dt * 1e6)) / 2.0, 2)
                    if mbps > max_bw:
                        max_bw = mbps

                self.prev_bytes_map[dpid] = total_bytes
                self.prev_time_map[dpid] = now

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

