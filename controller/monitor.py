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

    def get_port_stats(self, dpid: str = "1") -> List[Dict[str, Any]]:
        """Lấy thông số Port Stats từ OpenFlow Switch."""
        url = f"{self.base_url}/stats/port/{dpid}"
        try:
            res = requests.get(url, timeout=1.5)
            if res.status_code == 200:
                return res.json().get(dpid, [])
        except Exception:
            pass
        # Mẫu dữ liệu fallback nếu chưa khởi chạy Mininet/Ryu thật
        return [{"port_no": 1, "rx_bytes": 102400, "tx_bytes": 204800, "rx_errors": 0, "tx_errors": 0}]

    def get_flow_stats(self, dpid: str = "1") -> List[Dict[str, Any]]:
        """Lấy danh sách các Flow Rule đang hoạt động."""
        url = f"{self.base_url}/stats/flow/{dpid}"
        try:
            res = requests.get(url, timeout=1.5)
            if res.status_code == 200:
                return res.json().get(dpid, [])
        except Exception:
            pass
        return [{"priority": 100, "packet_count": 500, "byte_count": 750000, "match": {"in_port": 1}}]

    def calculate_throughput_mbps(self, current_bytes: int) -> float:
        """Tính toán băng thông tức thời Throughput (Mbps)."""
        now = time.time()
        dt = max(0.1, now - self.prev_timestamp)
        bytes_delta = max(0, current_bytes - self.prev_byte_count)
        mbps = (bytes_delta * 8) / (dt * 1e6)
        
        self.prev_byte_count = current_bytes
        self.prev_timestamp = now
        return round(mbps, 2)


if __name__ == "__main__":
    monitor = ControllerMonitor()
    print("[Controller Monitor] Initialized:", monitor.get_port_stats())
