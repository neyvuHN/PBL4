"""
Traffic Generator Script (iPerf3 / Scapy)
Sinh lệnh tạo tải lưu lượng nền bình thường (Normal) và tải đột biến (Surge)
phục vụ thử nghiệm hệ thống giám sát và điều phối SDN + AI.
Đồng bộ với topo_v1.py (Host đích: h_web1 - 10.0.4.11).
"""

import sys
import os

# Đảm bảo import được network package dù chạy từ thư mục nào
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.abspath(os.path.join(current_dir, ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Đảm bảo in Tiếng Việt trên Windows console không bị lỗi mã hóa UTF-8
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

from network.config import (
    DEFAULT_TARGET_SERVER_IP,
    HOST_WEB1_IP,
    HOST_CLOUD_IP,
    DEFAULT_NORMAL_USER_IP,
    DEFAULT_SURGE_HOST_IP,
    NORMAL_TRAFFIC_RATE_MBPS,
    SURGE_TRAFFIC_RATE_MBPS,
)


def get_iperf_server_cmd(port: int = 5201) -> str:
    """Lệnh khởi chạy iPerf3 Server tại host đích (ví dụ: h_web1)."""
    return f"iperf3 -s -p {port} &"


def generate_normal_traffic(
    target_ip: str = DEFAULT_TARGET_SERVER_IP,
    rate_mbps: float = NORMAL_TRAFFIC_RATE_MBPS,
    duration_sec: int = 60,
    port: int = 5201
) -> str:
    """
    Sinh lệnh tạo tải bình thường (ví dụ: 15 Mbps từ h_a1 tới h_web1).
    Mininet CLI mẫu: h_a1 iperf3 -c 10.0.4.11 -b 15M -t 60
    """
    return f"iperf3 -c {target_ip} -p {port} -b {int(rate_mbps)}M -t {duration_sec}"


def generate_surge_traffic(
    target_ip: str = DEFAULT_TARGET_SERVER_IP,
    rate_mbps: float = SURGE_TRAFFIC_RATE_MBPS,
    duration_sec: int = 30,
    port: int = 5201
) -> str:
    """
    Kích hoạt tải đột biến gây nghẽn mạng để thử nghiệm phản ứng của AI & Ryu Controller
    (ví dụ: 65 Mbps UDP từ h_traf_a tới h_web1 để vượt ngưỡng 50M của Path B).
    Mininet CLI mẫu: h_traf_a iperf3 -c 10.0.4.11 -u -b 65M -t 30
    """
    return f"iperf3 -c {target_ip} -p {port} -u -b {int(rate_mbps)}M -t {duration_sec}"


def generate_cloud_traffic(
    target_ip: str = HOST_CLOUD_IP,
    rate_mbps: float = 20.0,
    duration_sec: int = 60,
    port: int = 5201
) -> str:
    """
    Sinh lệnh tạo tải truy cập Cloud Service từ nhân viên nội bộ (ví dụ: 20 Mbps từ h_it tới h_cloud).
    Mininet CLI mẫu: h_it iperf3 -c 10.0.1.30 -b 20M -t 60
    """
    return f"iperf3 -c {target_ip} -p {port} -b {int(rate_mbps)}M -t {duration_sec}"


if __name__ == "__main__":
    print("=== HƯỚNG DẪN SINH LƯU LƯỢNG CHO MININET CLI (TOPO V1) ===")
    print("1. Khởi chạy Server trên máy chủ đích Web1 (10.0.4.11) hoặc Cloud (10.0.1.30):")
    print(f"   mininet> h_web1 {get_iperf_server_cmd()}")
    print(f"   mininet> h_cloud {get_iperf_server_cmd()}")
    print("\n2. Sinh tải thông thường từ chi nhánh A (h_a1 -> h_web1):")
    print(f"   mininet> h_a1 {generate_normal_traffic()}")
    print("\n3. Sinh tải Outbound truy cập Cloud từ nhân viên IT (h_it -> h_cloud):")
    print(f"   mininet> h_it {generate_cloud_traffic()}")
    print("\n4. Kích hoạt tải đột biến gây nghẽn từ máy phát tải (h_traf_a -> h_web1):")
    print(f"   mininet> h_traf_a {generate_surge_traffic()}")
