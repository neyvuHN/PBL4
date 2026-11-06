"""
PBL4: DPI Engine (Deep Packet Inspection)
Bắt gói tin mạng thời gian thực, bóc tách header L4-L7 để phân loại thành 6 lớp QoS,
tích lũy dung lượng và lưu vào SQLite database data/qos_metrics.db mỗi 10 giây.
"""

import os
import sys
import time
import sqlite3
import threading
import argparse
from scapy.all import sniff, IP, TCP, UDP, ICMP, conf

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

DB_DIR = 'data'
if not os.path.exists(DB_DIR):
    os.makedirs(DB_DIR)

DB_PATH = os.path.join(DB_DIR, 'qos_metrics.db')
volumes = [0, 0, 0, 0, 0, 0]  # Byte count for qos1 -> qos6 in the current window
packet_counts = [0, 0, 0, 0, 0, 0]
lock = threading.Lock()


def classify_qos(pkt):
    """
    Phân loại gói tin IP thành 1 trong 6 lớp QoS:
    1: ICMP, DNS (Độ trễ khắt khe nhất)
    2: VoIP / SIP (Nhạy cảm mất gói & jitter)
    3: Web Browsing HTTP / HTTPS
    4: Gaming / UDP Streaming
    5: FTP / File Download (Lưu lượng tải nặng)
    6: Unknown / Best-Effort (Lưu lượng nền khác)
    """
    # Lớp 1: ICMP hoặc DNS (dport 53)
    if pkt.haslayer(ICMP) or (pkt.haslayer(UDP) and pkt[UDP].dport == 53) or (pkt.haslayer(TCP) and pkt[TCP].dport == 53):
        return 1

    # Lớp 2: VoIP / SIP (dport 5060)
    elif pkt.haslayer(UDP) and pkt[UDP].dport == 5060:
        return 2

    # Lớp 3: Web Browsing HTTP / HTTPS (dport 80, 443)
    elif pkt.haslayer(TCP) and pkt[TCP].dport in [80, 443]:
        return 3

    # Lớp 4: Gaming / UDP Streaming (dport 27015, 7777)
    elif pkt.haslayer(UDP) and pkt[UDP].dport in [27015, 7777]:
        return 4

    # Lớp 5: FTP / File Download tải nặng (dport 20, 21)
    elif pkt.haslayer(TCP) and pkt[TCP].dport in [20, 21]:
        return 5

    # Lớp 6: Best-effort / Không xác định
    return 6


def process_packet(pkt):
    """Callback xử lý từng gói tin bắt được."""
    global volumes, packet_counts
    if pkt.haslayer(IP):
        qos_class = classify_qos(pkt)
        pkt_len = len(pkt)
        with lock:
            volumes[qos_class - 1] += pkt_len
            packet_counts[qos_class - 1] += 1


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS qos_metrics 
                 (timestamp REAL, qos1 INT, qos2 INT, qos3 INT, qos4 INT, qos5 INT, qos6 INT)''')
    conn.commit()
    conn.close()


def save_to_db_loop(interval_sec: float = 10.0):
    """Ghi nhận dữ liệu thực tế vào SQLite mỗi interval_sec giây."""
    global volumes, packet_counts
    while True:
        time.sleep(interval_sec)
        with lock:
            current_vols = list(volumes)
            current_pkts = list(packet_counts)
            volumes = [0, 0, 0, 0, 0, 0]
            packet_counts = [0, 0, 0, 0, 0, 0]

        ts = time.time()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('INSERT INTO qos_metrics VALUES (?, ?, ?, ?, ?, ?, ?)', (ts, *current_vols))
        conn.commit()
        conn.close()

        total_bytes = sum(current_vols)
        total_mbps = (total_bytes * 8.0) / (interval_sec * 1_000_000.0)
        total_packets = sum(current_pkts)

        print(f"[DPI Engine] Đã ghi nhận window {interval_sec}s: {total_packets} gói ({total_bytes} bytes ~ {total_mbps:.3f} Mbps)")
        if total_packets > 0:
            print(f"             QoS1={current_vols[0]}B | QoS2={current_vols[1]}B | QoS3={current_vols[2]}B | "
                  f"QoS4={current_vols[3]}B | QoS5={current_vols[4]}B | QoS6={current_vols[5]}B")


def run_dpi(iface: str = None, interval: float = 10.0):
    init_db()

    # Tự động chọn card mạng phù hợp:
    # 1. Nếu có chỉ định qua param hoặc biến môi trường
    target_iface = iface or os.environ.get("DPI_IFACE")

    # 2. Nếu không chỉ định, thử h_dpi-eth0 (khi chạy trong Mininet)
    if not target_iface:
        target_iface = "h_dpi-eth0"

    print("=" * 80)
    print(f"[*] KHỞI CHẠY DPI ENGINE (BẮT GÓI TIN THỰC TẾ)")
    print(f"[*] SQLite Database: {DB_PATH} | Chu kỳ lưu: {interval}s")

    # Kiểm tra card mạng có khả dụng không
    try:
        print(f"[*] Đang lắng nghe trên interface: '{target_iface}'...")
        threading.Thread(target=save_to_db_loop, args=(interval,), daemon=True).start()
        sniff(iface=target_iface, prn=process_packet, store=0)
    except Exception as e:
        print(f"[!] Không thể lắng nghe trên '{target_iface}': {e}")
        fallback_iface = conf.iface
        print(f"[*] Tự động chuyển sang card mạng mặc định của hệ thống: '{fallback_iface}'...")
        threading.Thread(target=save_to_db_loop, args=(interval,), daemon=True).start()
        sniff(iface=fallback_iface, prn=process_packet, store=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="PBL4 Real-Time DPI Engine")
    parser.add_argument("--iface", type=str, default=None, help="Network interface to sniff (e.g. h_dpi-eth0 or eth0)")
    parser.add_argument("--interval", type=float, default=10.0, help="DB save interval in seconds (default: 10s)")
    args = parser.parse_args()

    run_dpi(iface=args.iface, interval=args.interval)
