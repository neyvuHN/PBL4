"""
SDN Controller Telemetry Client
Vòng lặp gửi số liệu telemetry thu thập từ Switch lên Backend API (`http://127.0.0.1:8000/api/network/telemetry`).
"""

import time
import requests
from controller.monitor import ControllerMonitor


class ControllerClient:
    """Client định kỳ gửi telemetry data từ Controller lên FastAPI Backend."""

    def __init__(self, backend_url: str = "http://127.0.0.1:8000", interval_sec: float = 1.0):
        self.backend_url = backend_url
        self.interval_sec = interval_sec
        self.monitor = ControllerMonitor()

    def send_telemetry(self, bandwidth_mbps: float, latency_ms: float = 12.0, packet_loss: float = 0.01):
        """Gửi gói dữ liệu telemetry JSON lên REST API."""
        url = f"{self.backend_url}/api/network/telemetry"
        payload = {
            "dpid": "1",
            "bandwidth_mbps": bandwidth_mbps,
            "latency_ms": latency_ms,
            "packet_loss": packet_loss,
            "active_path": "PRIMARY",
            "timestamp": time.time()
        }
        try:
            res = requests.post(url, json=payload, timeout=1.0)
            return res.status_code == 200
        except Exception:
            return False

    def run_loop(self):
        """Chạy vòng lặp đẩy dữ liệu liên tục."""
        print(f"[Controller Client] Bắt đầu vòng lặp telemetry tới {self.backend_url}...")
        while True:
            port_stats = self.monitor.get_port_stats(dpid="1")
            if self.monitor.is_connected and port_stats:
                total_bytes = sum(
                    stat.get("rx_bytes", 0)
                    for stat in port_stats
                    if str(stat.get("port_no")) not in ("4294967294", "LOCAL")
                )
                bw = self.monitor.calculate_throughput_mbps(total_bytes)
                effective_bw = bw
            else:
                effective_bw = 0.0

            success = self.send_telemetry(bandwidth_mbps=effective_bw)
            status_str = "SUCCESS" if success else "FAILED (Waiting for Backend...)"
            print(f"[Controller Client] Telemetry ({effective_bw} Mbps) -> Backend: {status_str}")
            time.sleep(self.interval_sec)


if __name__ == "__main__":
    client = ControllerClient()
    client.run_loop()


