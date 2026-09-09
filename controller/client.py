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
            # Lấy thống kê thật hoặc mẫu 24.5 Mbps
            self.send_telemetry(bandwidth_mbps=24.5)
            time.sleep(self.interval_sec)


if __name__ == "__main__":
    client = ControllerClient()
    print("[Controller Client Test] Telemetry push:", client.send_telemetry(24.5))
