import time
import sqlite3
import threading
from scapy.all import sniff, IP, TCP, UDP, ICMP
import os

DB_DIR = 'data'
if not os.path.exists(DB_DIR):
    os.makedirs(DB_DIR)

DB_PATH = 'data/qos_metrics.db'
volumes = [0, 0, 0, 0, 0, 0] # qos1 to qos6

def classify_qos(pkt):
    if pkt.haslayer(ICMP) or (pkt.haslayer(UDP) and pkt[UDP].dport == 53) or (pkt.haslayer(TCP) and pkt[TCP].dport == 53):
        return 1
    elif pkt.haslayer(UDP) and pkt[UDP].dport == 5060:
        return 2
    elif pkt.haslayer(TCP) and pkt[TCP].dport in [80, 443]:
        return 3
    elif pkt.haslayer(UDP) and pkt[UDP].dport in [27015, 7777]:
        return 4
    elif pkt.haslayer(TCP) and pkt[TCP].dport in [20, 21]:
        return 5
    return 6

def process_packet(pkt):
    global volumes
    if pkt.haslayer(IP):
        qos_class = classify_qos(pkt)
        pkt_len = len(pkt)
        volumes[qos_class - 1] += pkt_len

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS qos_metrics (timestamp REAL, qos1 INT, qos2 INT, qos3 INT, qos4 INT, qos5 INT, qos6 INT)''')
    conn.commit()
    conn.close()

def save_to_db_loop():
    global volumes
    while True:
        time.sleep(10)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('INSERT INTO qos_metrics VALUES (?, ?, ?, ?, ?, ?, ?)', (time.time(), *volumes))
        conn.commit()
        conn.close()
        volumes = [0, 0, 0, 0, 0, 0] # Reset

def run_dpi():
    init_db()
    threading.Thread(target=save_to_db_loop, daemon=True).start()
    sniff(iface="h_dpi-eth0", prn=process_packet, store=0)

if __name__ == '__main__':
    run_dpi()
