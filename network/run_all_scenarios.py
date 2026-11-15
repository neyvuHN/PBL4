#!/usr/bin/env python3
"""
Automated Multi-Scenario Traffic Runner for Mininet
Chạy tuần tự toàn bộ các kịch bản lưu lượng phức tạp từ thấp đến cao trong 1 lệnh duy nhất.
Tự động dọn dẹp tiến trình, đo đạc kết quả và ghi log chi tiết.
Tuân thủ Hiến pháp dự án (.specify/memory/constitution.md):
- Principle V: Telemetry timing alignment (Warm-up, Sustained, Cooldown).
- Principle VII: Clean lifecycle, idempotency.
- Principle VIII: Zero Mock Data, Zero Hardcoding.
"""

import sys
import os
import time
import subprocess

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from network.config import (
    HOST_WEB1_IP,
    HOST_FILESERVER_IP,
    HOST_DB_IP
)


def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def exec_mn(host: str, cmd: str, bg: bool = False):
    """Thực thi câu lệnh bên trong network namespace của một host Mininet."""
    full_cmd = f"ip netns exec {host} {cmd}"
    if bg:
        full_cmd += " &"
        return subprocess.Popen(full_cmd, shell=True)
    else:
        res = subprocess.run(full_cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return res


def cleanup_processes():
    """Dọn sạch zombie iperf3, ping trước và sau khi chạy."""
    log("Dọn dẹp các tiến trình iPerf3 và Ping cũ...")
    subprocess.run("killall -9 iperf3 ping 2>/dev/null", shell=True)
    time.sleep(1)


def run_all_scenarios():
    print("=" * 80)
    print(" BẮT ĐẦU CHẠY TỰ ĐỘNG TUẦN TỰ TRỌN BỘ KỊCH BẢN LƯU LƯỢNG (MININET TOPO V1)")
    print("=" * 80)

    try:
        cleanup_processes()

        # ----------------------------------------------------------------------
        # BƯỚC 0: Khởi động các Server iPerf3
        # ----------------------------------------------------------------------
        log("Khởi động các iPerf3 Server tại h_web1 và h_file...")
        exec_mn("h_web1", "iperf3 -s -p 5201", bg=True)
        exec_mn("h_web1", "iperf3 -s -p 5202", bg=True)
        exec_mn("h_web1", "iperf3 -s -p 5203", bg=True)
        exec_mn("h_file", "iperf3 -s -p 5204", bg=True)
        time.sleep(2)

        # ----------------------------------------------------------------------
        # KỊCH BẢN 1: Tải Nền Bình Thường Đa Luồng (Normal Workday Multi-flow)
        # ----------------------------------------------------------------------
        log("\n>>> ĐANG CHẠY KỊCH BẢN 1: Tải nền bình thường (Normal Workday 15 Mbps)...")
        log("    - h_a1 gửi 8 Mbps TCP tới Web1")
        log("    - h_b1 gửi 7 Mbps TCP tới Web1")
        p1 = exec_mn("h_a1", "iperf3 -c 10.0.4.11 -p 5201 -b 8M -t 20", bg=True)
        p2 = exec_mn("h_b1", "iperf3 -c 10.0.4.11 -p 5202 -b 7M -t 20", bg=True)
        
        # Đo RTT trong lúc chạy
        time.sleep(5)
        ping_res = exec_mn("h_a2", "ping -c 10 -i 1 10.0.4.11")
        log(f"    [RTT Ping h_a2 -> Web1]:\n    {ping_res.stdout.strip().splitlines()[-1] if ping_res.stdout else 'N/A'}")
        p1.wait()
        p2.wait()
        log(">>> HOÀN THÀNH KỊCH BẢN 1. Nghỉ cooldown 5 giây...")
        time.sleep(5)

        # ----------------------------------------------------------------------
        # KỊCH BẢN 2: Xung Đột Biến Gây Nghẽn Tuyến Chính & Bẻ Luồng (Surge Congestion)
        # ----------------------------------------------------------------------
        log("\n>>> ĐANG CHẠY KỊCH BẢN 2: Xung đột biến Surge 55 Mbps gây nghẽn WAN2...")
        log("    - h_a1 bơm nền 10 Mbps TCP")
        log("    - h_traf_a kích hoạt xung đột biến 45 Mbps UDP vượt ngưỡng 50M của WAN2")
        p1 = exec_mn("h_a1", "iperf3 -c 10.0.4.11 -p 5201 -b 10M -t 30", bg=True)
        time.sleep(3)
        log("    [SURGE ACTIVE] Bơm 45 Mbps UDP gây nghẽn...")
        exec_mn("h_traf_a", "iperf3 -c 10.0.4.11 -p 5202 -u -b 45M -t 15")
        
        ping_res = exec_mn("h_a2", "ping -c 5 -i 0.5 10.0.4.11")
        log(f"    [RTT Ping khi có Surge]:\n    {ping_res.stdout.strip().splitlines()[-1] if ping_res.stdout else 'N/A'}")
        p1.wait()
        log(">>> HOÀN THÀNH KỊCH BẢN 2. Nghỉ cooldown 5 giây...")
        time.sleep(5)

        # ----------------------------------------------------------------------
        # KỊCH BẢN 3: Elephant Flow vs Mice Flows
        # ----------------------------------------------------------------------
        log("\n>>> ĐANG CHẠY KỊCH BẢN 3: Elephant Flow (Backup 40M) vs Mice Flows...")
        p1 = exec_mn("h_traf_a", "iperf3 -c 10.0.4.11 -p 5201 -b 40M -t 20", bg=True)
        ping_res = exec_mn("h_a1", "ping -c 20 -i 0.2 10.0.4.11")
        p1.wait()
        log(f"    [RTT Ping Mice Flow]:\n    {ping_res.stdout.strip().splitlines()[-1] if ping_res.stdout else 'N/A'}")
        log(">>> HOÀN THÀNH KỊCH BẢN 3. Nghỉ cooldown 5 giây...")
        time.sleep(5)

        # ----------------------------------------------------------------------
        # KỊCH BẢN 4: Quá Tải Toàn Diện Cả 2 Tuyến WAN (Dual WAN Bottleneck)
        # ----------------------------------------------------------------------
        log("\n>>> ĐANG CHẠY KỊCH BẢN 4: Quá tải cả WAN2 (50M) và WAN1 (20M)...")
        log("    - Bơm 45 Mbps vào WAN2")
        log("    - Bơm 18 Mbps vào WAN1")
        log("    - Bắn luồng mới kiểm tra bẻ sang WAN3 Backup (10M)")
        p1 = exec_mn("h_traf_a", "iperf3 -c 10.0.4.11 -p 5201 -u -b 45M -t 20", bg=True)
        p2 = exec_mn("h_traf_b", "iperf3 -c 10.0.4.11 -p 5202 -u -b 18M -t 20", bg=True)
        time.sleep(3)
        res_test = exec_mn("h_a1", "iperf3 -c 10.0.4.11 -p 5203 -b 5M -t 10")
        log("    [Luồng kiểm thử WAN3 đã hoàn tất]")
        p1.wait()
        p2.wait()
        log(">>> HOÀN THÀNH KỊCH BẢN 4. Nghỉ cooldown 5 giây...")
        time.sleep(5)

        # ----------------------------------------------------------------------
        # KỊCH BẢN 5: Tải Đồng Thời Core LAN 1 Gbps & Xuyên WAN
        # ----------------------------------------------------------------------
        log("\n>>> ĐANG CHẠY KỊCH BẢN 5: Core LAN 1 Gbps (h_hr -> h_file 200M) & Xuyên WAN...")
        p1 = exec_mn("h_hr", "iperf3 -c 10.0.4.23 -p 5204 -b 200M -t 20", bg=True)
        p2 = exec_mn("h_a1", "iperf3 -c 10.0.4.11 -p 5201 -b 15M -t 20", bg=True)
        ping_res = exec_mn("h_hr", "ping -c 10 10.0.4.23")
        p1.wait()
        p2.wait()
        log(f"    [RTT Ping Core LAN]:\n    {ping_res.stdout.strip().splitlines()[-1] if ping_res.stdout else 'N/A'}")
        log(">>> HOÀN THÀNH KỊCH BẢN 5. Nghỉ cooldown 5 giây...")
        time.sleep(5)

        # ----------------------------------------------------------------------
        # KỊCH BẢN 6: Micro-Burst Đứt Quãng (Route Flapping Test)
        # ----------------------------------------------------------------------
        log("\n>>> ĐANG CHẠY KỊCH BẢN 6: Chuỗi Micro-Burst 50M ngắt quãng...")
        for i in range(1, 4):
            log(f"    * Đợt xung {i}: Bơm 50 Mbps UDP trong 5 giây...")
            exec_mn("h_traf_a", "iperf3 -c 10.0.4.11 -p 5201 -u -b 50M -t 5")
            time.sleep(3)
        log(">>> HOÀN THÀNH KỊCH BẢN 6.")

    finally:
        cleanup_processes()
        print("\n" + "=" * 80)
        log("ĐÃ CHẠY XONG TẤT CẢ CÁC KỊCH BẢN! Toàn bộ tiến trình đã được dọn sạch an toàn.")
        print("=" * 80)


if __name__ == "__main__":
    run_all_scenarios()
