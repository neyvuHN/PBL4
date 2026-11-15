#!/usr/bin/env python3
"""
Interactive Traffic Generation Runner for Mininet Topo V1
Hỗ trợ bắn các kịch bản lưu lượng phức tạp trực tiếp từ Terminal.
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md).
"""

import sys
import os
import time

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from network.config import (
    HOST_WEB1_IP,
    HOST_FILESERVER_IP,
    HOST_DB_IP,
    WAN2_PATH_B_BW_MBPS,
    WAN1_PATH_A_BW_MBPS
)

SCENARIOS = {
    "1": {
        "title": "Kịch bản 1: Tải Nền Bình Thường Đa Luồng (Normal Workday Multi-flow)",
        "desc": "h_a1 (TCP 8M) + h_b1 (TCP 7M) -> h_web1. Tổng tải 15 Mbps (WAN2 50M thông thoáng).",
        "commands": [
            "h_web1 iperf3 -s -p 5201 &",
            "h_web1 iperf3 -s -p 5202 &",
            "h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 8M -t 60 &",
            "h_b1 iperf3 -c 10.0.4.11 -p 5202 -b 7M -t 60 &",
            "h_a2 ping -c 30 -i 1 10.0.4.11"
        ]
    },
    "2": {
        "title": "Kịch bản 2: Xung Đột Biến Gây Nghẽn Tuyến Chính & Bẻ Luồng (Surge Congestion)",
        "desc": "h_a1 (10M nền) + h_traf_a (UDP 45M đột biến) -> h_web1. Tổng tải 55M vượt ngưỡng 50M của WAN2.",
        "commands": [
            "h_web1 iperf3 -s -p 5201 &",
            "h_web1 iperf3 -s -p 5202 &",
            "h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 10M -t 120 &",
            "h_traf_a iperf3 -c 10.0.4.11 -p 5202 -u -b 45M -t 30",
            "h_a2 ping -c 20 -i 0.5 10.0.4.11"
        ]
    },
    "3": {
        "title": "Kịch bản 3: Elephant Flow vs Mice Flows (Sao Lưu Nặng & Gói Web Nhỏ)",
        "desc": "h_traf_a (Elephant Backup 40M) + h_a1 (Mice ping tần số cao) -> h_web1.",
        "commands": [
            "h_web1 iperf3 -s -p 5201 &",
            "h_traf_a iperf3 -c 10.0.4.11 -p 5201 -b 40M -t 60 &",
            "h_a1 ping -c 100 -i 0.2 10.0.4.11"
        ]
    },
    "4": {
        "title": "Kịch bản 4: Quá Tải Kép WAN2 & WAN1 (Thử Thách Tuyến Dự Phòng WAN3)",
        "desc": "h_traf_a (45M) ngập WAN2 + h_traf_b (18M) ngập WAN1. Luồng h_a1 buộc phải đi WAN3 Backup (10M).",
        "commands": [
            "h_web1 iperf3 -s -p 5201 &",
            "h_web1 iperf3 -s -p 5202 &",
            "h_web1 iperf3 -s -p 5203 &",
            "h_traf_a iperf3 -c 10.0.4.11 -p 5201 -u -b 45M -t 60 &",
            "h_traf_b iperf3 -c 10.0.4.11 -p 5202 -u -b 18M -t 60 &",
            "h_a1 iperf3 -c 10.0.4.11 -p 5203 -b 5M -t 30"
        ]
    },
    "5": {
        "title": "Kịch bản 5: Tải Đồng Thời Core LAN 1 Gbps & Xuyên WAN (Scoped Bottleneck)",
        "desc": "h_hr tải File nội bộ 200M (Core 1 Gbps) đồng thời h_a1 chạy xuyên WAN 15M (Tuân thủ Principle VI).",
        "commands": [
            "h_file iperf3 -s -p 5204 &",
            "h_web1 iperf3 -s -p 5201 &",
            "h_hr iperf3 -c 10.0.4.23 -p 5204 -b 200M -t 60 &",
            "h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 15M -t 60 &",
            "h_hr ping -c 10 10.0.4.23"
        ]
    },
    "6": {
        "title": "Kịch bản 6: Micro-Burst Đứt Quãng & Kiểm Tra Flapping (Route Flapping Stress)",
        "desc": "Bơm chuỗi 4 đợt xung 50M ngắt quãng (5s chạy, 5s nghỉ) để kiểm tra độ ổn định bẻ tuyến.",
        "commands": [
            "h_web1 iperf3 -s -p 5201 &",
            "h_traf_a bash -c \"for i in {1..4}; do echo '--- Đợt xung $i ---'; iperf3 -c 10.0.4.11 -p 5201 -u -b 50M -t 5; sleep 5; done\""
        ]
    }
}


def print_menu():
    print("=" * 80)
    print(" DANH SÁCH CÁC KỊCH BẢN BẮN GÓI TIN MININET TOPO V1 (TERMINAL RUNNER)")
    print("=" * 80)
    for k, sc in SCENARIOS.items():
        print(f"[{k}] {sc['title']}")
        print(f"    -> {sc['desc']}")
    print("[0] Thoát")
    print("=" * 80)


def show_scenario(choice: str):
    sc = SCENARIOS.get(choice)
    if not sc:
        print("Lựa chọn không hợp lệ!")
        return

    print("\n" + "#" * 80)
    print(f"### {sc['title']}")
    print(f"### Mô tả: {sc['desc']}")
    print("#" * 80)
    print("\n👉 CÁC CÂU LỆNH COPY VÀO MININET CLI (`mininet>`):")
    for cmd in sc["commands"]:
        print(f"mininet> {cmd}")

    print("\n👉 HOẶC NẾU CHẠY TỪ BASH TERMINAL BÊN NGOÀI (SUDO):")
    for cmd in sc["commands"]:
        # Chuyển đổi 'h_xx cmd' thành 'sudo ip netns exec h_xx cmd'
        parts = cmd.split(" ", 1)
        host = parts[0]
        subcmd = parts[1] if len(parts) > 1 else ""
        print(f"sudo ip netns exec {host} {subcmd}")
    print("\n" + "-" * 80)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        choice = sys.argv[1].strip()
        show_scenario(choice)
    else:
        print_menu()
        c = input("\nNhập số thứ tự kịch bản bạn muốn lấy lệnh (1-6): ").strip()
        if c in SCENARIOS:
            show_scenario(c)
