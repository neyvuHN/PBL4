"""
PBL4: Multi-QoS Traffic Generator for Mininet
Tự động sinh lưu lượng thực tế cho 6 lớp QoS tương thích 100% với DPI Engine:
- Lớp 1: ICMP Ping / DNS (Độ trễ khắt khe nhất)
- Lớp 2: VoIP / SIP (UDP port 5060)
- Lớp 3: Web Browsing HTTP / HTTPS (TCP port 80, 443)
- Lớp 4: Gaming / UDP Streaming (UDP port 27015, 7777)
- Lớp 5: FTP / File Download tải nặng (TCP port 20, 21)
- Lớp 6: Unknown / Best-effort (Lưu lượng nền khác)
"""

import os
import sys
import time
import random
import argparse
from scapy.all import IP, TCP, UDP, ICMP, Ether, send, sendp, conf

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

DEFAULT_IP_TO_MAC = {
    "10.0.4.11": "00:00:00:00:04:11",
    "10.0.4.12": "00:00:00:00:04:12",
    "10.0.4.13": "00:00:00:00:04:13",
    "10.0.0.3": "00:00:00:00:00:03",
}


def generate_multi_qos_traffic(target_ip: str = "10.0.4.11", target_mac: str = None, iface: str = None, duration_sec: int = 600, burst_mode: bool = False):
    """
    Sinh lưu lượng ngẫu nhiên có tính chu kỳ và biến thiên thực tế.
    - target_ip: IP của node nhận (thường là Server h_web1 10.0.4.11)
    - target_mac: MAC của node nhận (đóng gói L2 trực tiếp để gửi tức thời)
    - duration_sec: Thời gian chạy sinh tải (mặc định 600s = 10 phút)
    - burst_mode: Kích hoạt tạo nghẽn đột ngột (Surge / Congestion)
    """
    if not target_mac:
        target_mac = DEFAULT_IP_TO_MAC.get(target_ip)

    print(f"================================================================================")
    print(f"[*] KHỞI CHẠY MULTI-QOS TRAFFIC GENERATOR TỚI: {target_ip} ({target_mac})")
    print(f"[*] Interface: {iface or 'default'} | Thời lượng: {duration_sec}s | Chế độ Burst: {burst_mode}")
    print(f"================================================================================")

    def transmit(pkt):
        if target_mac:
            sendp(Ether(dst=target_mac) / pkt, iface=iface, verbose=0)
        else:
            send(pkt, iface=iface, verbose=0)

    start_time = time.time()
    packet_count = 0

    while time.time() - start_time < duration_sec:
        elapsed = time.time() - start_time

        # Hệ số điều biến thời gian (sinusoidal pattern để tạo giờ cao điểm / thấp điểm)
        time_factor = 1.0 + 0.3 * (random.uniform(0.8, 1.2))

        # -------------------------------------------------------------
        # 1. QoS 1: ICMP Ping & DNS (Gói nhỏ, gửi đều đặn mỗi 100-200ms)
        # -------------------------------------------------------------
        if random.random() < 0.8:
            transmit(IP(dst=target_ip) / ICMP())
            # Giả lập DNS query UDP port 53
            dns_payload = b"\xaa\xbb\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01"
            transmit(IP(dst=target_ip) / UDP(sport=random.randint(1024, 65535), dport=53) / dns_payload)
            packet_count += 2

        # -------------------------------------------------------------
        # 2. QoS 2: VoIP / SIP (UDP port 5060, gói 160-240 bytes codec G.711)
        # -------------------------------------------------------------
        if random.random() < 0.7:
            voip_size = random.randint(160, 240)
            voip_data = b"\x80\x08" + os.urandom(voip_size)
            transmit(IP(dst=target_ip) / UDP(sport=5060, dport=5060) / voip_data)
            packet_count += 1

        # -------------------------------------------------------------
        # 3. QoS 3: Web HTTP/HTTPS (TCP port 80/443, payload 500 - 1400 bytes)
        # -------------------------------------------------------------
        web_requests = random.randint(1, 4)
        for _ in range(web_requests):
            web_dport = 80 if random.random() < 0.5 else 443
            web_payload = (b"GET /index.html HTTP/1.1\r\nHost: pbl4.sdn\r\nUser-Agent: MininetClient\r\n\r\n" +
                           os.urandom(random.randint(200, 1000)))
            transmit(IP(dst=target_ip) / TCP(sport=random.randint(1024, 65535), dport=web_dport) / web_payload)
            packet_count += 1

        # -------------------------------------------------------------
        # 4. QoS 4: Gaming / UDP Streaming (UDP port 27015 hoặc 7777)
        # -------------------------------------------------------------
        if random.random() < 0.6:
            game_port = 27015 if random.random() < 0.5 else 7777
            game_payload = b"\xff\xff\xff\xff\x66" + os.urandom(random.randint(80, 450))
            transmit(IP(dst=target_ip) / UDP(sport=random.randint(1024, 65535), dport=game_port) / game_payload)
            packet_count += 1

        # -------------------------------------------------------------
        # 5. QoS 5: FTP / File Download (TCP port 20/21, gói lớn MTU ~1400)
        # -------------------------------------------------------------
        ftp_burst = 6 if burst_mode else random.randint(1, 3)
        for _ in range(ftp_burst):
            ftp_port = 20 if random.random() < 0.8 else 21
            ftp_payload = os.urandom(1400)  # Max MTU payload
            transmit(IP(dst=target_ip) / TCP(sport=random.randint(1024, 65535), dport=ftp_port) / ftp_payload)
            packet_count += 1

        # -------------------------------------------------------------
        # 6. QoS 6: Best-effort / Khác (UDP port 9999, dung lượng nền)
        # -------------------------------------------------------------
        if random.random() < 0.5:
            be_payload = os.urandom(random.randint(100, 800))
            transmit(IP(dst=target_ip) / UDP(sport=9999, dport=9999) / be_payload)
            packet_count += 1

        if packet_count % 100 == 0:
            print(f"[Traffic Generator] Đã phát {packet_count} gói tin (Đã chạy {elapsed:.1f}s / {duration_sec}s)...")

        # Chu kỳ nghỉ giữa các đợt phát gói
        sleep_interval = 0.01 if burst_mode else random.uniform(0.02, 0.08)
        time.sleep(sleep_interval)

    print(f"[*] Hoàn tất sinh tải: Đã phát thành công {packet_count} gói tin cho 6 lớp QoS.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-QoS Traffic Generator for Mininet & DPI")
    parser.add_argument("--target", type=str, default="10.0.4.11", help="Target Server IP")
    parser.add_argument("--target-mac", type=str, default=None, help="Target Server MAC")
    parser.add_argument("--iface", type=str, default=None, help="Network interface")
    parser.add_argument("--duration", type=int, default=600, help="Duration in seconds (default 600s)")
    parser.add_argument("--burst", action="store_true", help="Enable high burst/congestion traffic")
    args = parser.parse_args()

    generate_multi_qos_traffic(
        target_ip=args.target,
        target_mac=args.target_mac,
        iface=args.iface,
        duration_sec=args.duration,
        burst_mode=args.burst
    )
