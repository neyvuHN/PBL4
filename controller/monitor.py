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


if __name__ == "__main__":
    monitor = ControllerMonitor()
    print("[Controller Monitor] Initialized:", monitor.get_port_stats())

