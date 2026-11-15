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
        self.session = requests.Session()

    def send_telemetry(self, bandwidth_mbps: float, latency_ms: float, packet_loss: float):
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
            res = self.session.post(url, json=payload, timeout=1.0)
            return res.status_code == 200
        except Exception:
            return False

    def run_loop(self):
        """Chạy vòng lặp đẩy dữ liệu liên tục."""
        print(f"[Controller Client] Bắt đầu vòng lặp telemetry tới {self.backend_url}...")
        while True:
            telemetry = self.monitor.get_network_telemetry()
            if telemetry.get("is_connected"):
                effective_bw = telemetry.get("max_bandwidth_mbps", 0.0)
                port_stats = self.monitor.get_port_stats(dpid="12") or self.monitor.get_port_stats(dpid="1")
                packet_loss = self.monitor.calculate_packet_loss(port_stats)
                latency = self.monitor.calculate_latency_ms(throughput_mbps=effective_bw, base_latency_ms=5.0, link_capacity_mbps=50.0)
            else:
                effective_bw = 0.0
                packet_loss = 0.0
                latency = 0.0

            success = self.send_telemetry(bandwidth_mbps=effective_bw, latency_ms=latency, packet_loss=packet_loss)
            status_str = "SUCCESS" if success else "FAILED (Waiting for Backend...)"
            print(f"[Controller Client] Telemetry ({effective_bw} Mbps, {latency} ms, loss={packet_loss}) -> Backend: {status_str}")
            time.sleep(self.interval_sec)


if __name__ == "__main__":
    client = ControllerClient()
    client.run_loop()


