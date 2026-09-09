"""
Traffic Generator Script (iPerf3 / Scapy)
Sinh tải lưu lượng bình thường (Normal ~25 Mbps) và tải đột biến (Surge ~100 Mbps).
"""

import time
from network.config import HOST_H3_IP, NORMAL_TRAFFIC_RATE_MBPS, SURGE_TRAFFIC_RATE_MBPS


def generate_normal_traffic(target_ip: str = HOST_H3_IP, duration_sec: int = 60):
    """Sinh tải bình thường 25 Mbps qua iPerf3."""
    print(f"[Traffic Generator] Bắt đầu sinh tải bình thường tới {target_ip} ({NORMAL_TRAFFIC_RATE_MBPS} Mbps)...")
    # Lệnh iperf3 tương ứng khi chạy trên host h1: iperf3 -c 10.0.0.3 -b 25M -t 60
    return f"iperf3 -c {target_ip} -b {int(NORMAL_TRAFFIC_RATE_MBPS)}M -t {duration_sec}"


def generate_surge_traffic(target_ip: str = HOST_H3_IP, duration_sec: int = 30):
    """Kích hoạt tải đột biến 100 Mbps gây nghẽn mạng để thử nghiệm AI."""
    print(f"[Traffic Generator] CẢNH BÁO: Kích hoạt tải đột biến tới {target_ip} ({SURGE_TRAFFIC_RATE_MBPS} Mbps)...")
    # Lệnh iperf3 tương ứng khi chạy trên host h2: iperf3 -c 10.0.0.3 -b 100M -t 30
    return f"iperf3 -c {target_ip} -b {int(SURGE_TRAFFIC_RATE_MBPS)}M -t {duration_sec}"


if __name__ == "__main__":
    cmd = generate_normal_traffic()
    print(f"[Traffic Generator Executed] Command: {cmd}")
