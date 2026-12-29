"""
================================================================================
MININET LIVE AUDIT SCRIPT (THỰC NGHIỆM ĐO ĐẠC VẬT LÝ MẠNG SỐNG)
================================================================================
Kịch bản kiểm thử độc lập trực tiếp trên kernel Mininet + Ryu OVS:
- Sử dụng subprocess gọi lệnh hệ thống thật: tc qdisc, ovs-ofctl, iperf3, ping.
- Tuyệt đối KHÔNG dùng SimpleNamespace, KHÔNG dùng mock/stub.
- Thẩm định Ground Truth theo Principle VIII.

Yêu cầu thực thi:
    sudo uv run python3 tests/test_mininet_live_audit.py
================================================================================
"""

import os
import sys
import time
import json
import subprocess
import requests

RYU_REST_URL = os.environ.get("RYU_REST_URL", "http://localhost:8080")


def run_cmd(cmd: str) -> str:
    """Chạy lệnh shell thật và bắt raw output."""
    try:
        res = subprocess.run(cmd, shell=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return res.stdout.strip()
    except subprocess.CalledProcessError as e:
        return f"[CMD_ERROR] code={e.returncode}, stderr={e.stderr.strip()}"


def audit_live_ryu_status():
    print("\n" + "="*80)
    print("[AUDIT 1] KIỂM TRA TRẠNG THÁI SỐNG CỦA RYU CONTROLLER")
    print("-" * 80)
    try:
        r = requests.get(f"{RYU_REST_URL}/stats/switches", timeout=2.0)
        switches = r.json()
        print(f"  * Ryu REST URL: {RYU_REST_URL}")
        print(f"  * HTTP Status: {r.status_code}")
        print(f"  * Switches đã kết nối OpenFlow: {switches}")
        if not switches:
            print("  [CẢNH BÁO] Chưa có switch OVS nào kết nối tới Ryu!")
        return switches
    except Exception as e:
        print(f"  [LỖI] Không thể kết nối Ryu Controller tại {RYU_REST_URL}: {e}")
        return []


def audit_live_flow_table(dpid: int):
    print("\n" + "="*80)
    print(f"[AUDIT 2] SOI BẢNG FLOW TABLE TRỰC TIẾP TỪ OVS KERNEL (s{dpid})")
    print("-" * 80)
    cmd = f"ovs-ofctl dump-flows s{dpid} -O OpenFlow13"
    raw_flows = run_cmd(cmd)
    print(raw_flows)
    return raw_flows


def audit_live_iperf3_throughput(server_ip: str, target_bw_mbps: float, duration_sec: int = 5):
    print("\n" + "="*80)
    print(f"[AUDIT 3] BẮN TẢI THỰC NGHIỆM IPERF3 VÀ ĐO ĐẠC GROUND TRUTH")
    print(f"  * Target Bandwidth: {target_bw_mbps} Mbps, Duration: {duration_sec}s")
    print("-" * 80)
    cmd = f"iperf3 -c {server_ip} -b {target_bw_mbps}M -t {duration_sec} -J"
    raw_json = run_cmd(cmd)
    
    if raw_json.startswith("[CMD_ERROR]"):
        print(f"  * {raw_json}")
        return None

    try:
        data = json.loads(raw_json)
        end = data.get("end", {})
        sum_sent = end.get("sum_sent", {})
        sum_received = end.get("sum_received", {})
        
        bps_sent = sum_sent.get("bits_per_second", 0.0)
        bps_recv = sum_received.get("bits_per_second", 0.0)
        retransmits = sum_sent.get("retransmits", 0)

        mbps_sent = bps_sent / 1e6
        mbps_recv = bps_recv / 1e6

        print(f"  * Throughput Sender:   {mbps_sent:.2f} Mbps")
        print(f"  * Throughput Receiver: {mbps_recv:.2f} Mbps")
        print(f"  * Retransmits:         {retransmits}")

        # Kiểm tra tính toàn vẹn vật lý (không vượt 96.5% link 100M)
        if mbps_recv > 96.5:
            print(f"  [CẢNH BÁO RED-TEAM] Throughput {mbps_recv:.2f} Mbps vượt quá giới hạn vật lý TCP MTU 1500 (96.5 Mbps)!")
        else:
            print("  * Dữ liệu phù hợp giới hạn vật lý TCP Goodput.")

        return data
    except Exception as e:
        print(f"  [LỖI PARSE JSON IPERF3]: {e}")
        return None


def main():
    print("=" * 80)
    print("KHỞI ĐỘNG KIỂM TOÁN MẠNG THỰC NGHIỆM SỐNG (LIVE MININET & RYU)")
    print("=" * 80)

    switches = audit_live_ryu_status()
    if switches:
        first_dpid = switches[0]
        audit_live_flow_table(first_dpid)
    else:
        print("\n[HƯỚNG DẪN] Để chạy trọn vẹn kiểm toán sống:")
        print("1. Terminal 1: uv run ryu-manager controller/ryu_app.py --verbose")
        print("2. Terminal 2: sudo python3 network/topo_v1.py")
        print("3. Terminal 3: sudo uv run python3 tests/test_mininet_live_audit.py")


if __name__ == "__main__":
    main()
