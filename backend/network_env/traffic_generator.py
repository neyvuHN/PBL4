"""
Traffic Generator Script (iPerf3 / Scapy)
Sinh tải lưu lượng bình thường (Normal ~25 Mbps) và tải đột biến (Surge ~100 Mbps).
"""

import time


def generate_normal_traffic(target_ip: str = "10.0.0.3"):
    """Sinh tải bình thường 25 Mbps qua iPerf3."""
    print(f"[Traffic Generator] Bắt đầu sinh tải bình thường tới {target_ip} (25 Mbps)...")
    # Lệnh chạy trên host h1: iperf3 -c 10.0.0.3 -b 25M -t 60


def generate_surge_traffic(target_ip: str = "10.0.0.3"):
    """Kích hoạt tải đột biến 100 Mbps gây nghẽn mạng để thử nghiệm AI."""
    print(f"[Traffic Generator] CẢNH BÁO: Kích hoạt tải đột biến tới {target_ip} (100 Mbps)...")
    # Lệnh chạy trên host h2: iperf3 -c 10.0.0.3 -b 100M -t 30


if __name__ == "__main__":
    generate_normal_traffic()
