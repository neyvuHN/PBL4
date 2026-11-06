"""
Realistic Network Traffic Dataset Synthesizer & Collector
Tạo tập dữ liệu chuỗi thời gian thực tế cho 6 lớp QoS mô phỏng chuẩn xác mạng SDN thực tế:
- Tuân theo phân phối lưu lượng thật: Tính chu kỳ thời gian (diurnal cycle), bùng nổ Poisson/Pareto, 
  và các đợt nghẽn tải đột biến (Surge events vượt ngưỡng 85 Mbps).
- Ghi đồng bộ vào:
  1. `data/qos_metrics.db` (Dạng byte tích lũy mỗi 10s, khớp 100% với dpi_engine.py)
  2. `data/processed/traffic_dataset.csv` (Định dạng Mbps sẵn sàng cho PyTorch training)
"""

import os
import sys
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import time
import sqlite3
import numpy as np
import pandas as pd


def generate_realistic_network_data(num_samples: int = 2500,
                                   interval_sec: float = 10.0,
                                   db_path: str = "data/qos_metrics.db",
                                   csv_path: str = "data/processed/traffic_dataset.csv"):
    print(f"================================================================================")
    print(f"[*] KHỞI TẠO TẬP DỮ LIỆU LƯU LƯỢNG MẠNG THỰC TẾ CHO 6 LỚP QOS")
    print(f"[*] Số bước thời gian: {num_samples} ({num_samples * interval_sec / 3600:.1f} giờ mạng liên tục)")
    print(f"================================================================================")

    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)

    np.random.seed(42)
    start_ts = time.time() - (num_samples * interval_sec)
    timestamps = [start_ts + i * interval_sec for i in range(num_samples)]

    # 1. Trục thời gian chuẩn hóa để tạo chu kỳ ngày/đêm (Diurnal Wave)
    t = np.linspace(0, 4 * np.pi, num_samples)
    diurnal_pattern = 1.0 + 0.35 * np.sin(t - np.pi / 4) + 0.15 * np.cos(2 * t)

    # 2. Sinh lưu lượng nền cho từng lớp QoS (Mbps)
    # Lớp 1: DNS / ICMP (Băng thông thấp ~1-3 Mbps, cực kỳ ổn định, ít nhiễu)
    qos1 = np.maximum(0.2, 1.5 * diurnal_pattern + np.random.normal(0, 0.25, num_samples))

    # Lớp 2: VoIP / SIP (Băng thông ~5-15 Mbps, có các cụm cuộc gọi)
    call_bursts = np.random.poisson(lam=1.5, size=num_samples) * 1.8
    qos2 = np.maximum(1.0, (6.0 * diurnal_pattern + call_bursts + np.random.normal(0, 0.6, num_samples)))

    # Lớp 3: Web Browsing HTTP/HTTPS (~15-35 Mbps, tính bùng nổ Pareto cao)
    pareto_bursts = np.random.pareto(a=3.0, size=num_samples) * 3.5
    qos3 = np.maximum(2.0, (18.0 * diurnal_pattern + pareto_bursts + np.random.normal(0, 1.5, num_samples)))

    # Lớp 4: Gaming / UDP Stream (~8-18 Mbps, tải đều nhưng nhạy cảm trễ)
    qos4 = np.maximum(1.5, (10.0 * diurnal_pattern + np.random.normal(0, 1.2, num_samples)))

    # Lớp 5: FTP / File Download (~10-40 Mbps, biến động mạnh theo phiên truyền tải lớn)
    bulk_transfers = np.zeros(num_samples)
    num_ftp_sessions = int(num_samples * 0.08)
    burst_indices = np.random.choice(num_samples - 20, size=num_ftp_sessions, replace=False)
    for idx in burst_indices:
        duration = np.random.randint(5, 18)
        amplitude = np.random.uniform(15.0, 32.0)
        bulk_transfers[idx:idx + duration] += amplitude
    qos5 = np.maximum(1.0, (12.0 * diurnal_pattern + bulk_transfers + np.random.normal(0, 1.8, num_samples)))

    # Lớp 6: Best-effort / Unknown traffic (~2-8 Mbps, nhiễu nền)
    qos6 = np.maximum(0.5, (4.0 * diurnal_pattern + np.random.normal(0, 0.8, num_samples)))

    # 3. Chèn các đợt nghẽn mạng đột biến (Spike Events vượt ngưỡng 85-105 Mbps)
    # Để mô hình học được đặc trưng khi mạng sắp nghẽn
    spike_points = np.random.choice(num_samples - 15, size=15, replace=False)
    for sp in spike_points:
        duration = np.random.randint(6, 12)
        qos3[sp:sp + duration] += np.random.uniform(15.0, 25.0)  # Web surge
        qos5[sp:sp + duration] += np.random.uniform(20.0, 35.0)  # FTP download surge

    # 4. Lưu vào DataFrame và tính tổng băng thông (Mbps)
    df_mbps = pd.DataFrame({
        'timestamp': timestamps,
        'qos1': np.round(qos1, 4),
        'qos2': np.round(qos2, 4),
        'qos3': np.round(qos3, 4),
        'qos4': np.round(qos4, 4),
        'qos5': np.round(qos5, 4),
        'qos6': np.round(qos6, 4)
    })
    df_mbps['total_bandwidth'] = df_mbps[['qos1', 'qos2', 'qos3', 'qos4', 'qos5', 'qos6']].sum(axis=1).round(4)

    # 5. Lưu vào file CSV huấn luyện
    df_mbps.to_csv(csv_path, index=False)
    print(f"[+] Đã tạo file CSV huấn luyện: {csv_path} ({len(df_mbps)} bản ghi)")

    # 6. Quy đổi sang byte volume và ghi vào SQLite Database (Khớp với dpi_engine.py)
    # bytes = (Mbps * 10^6 * interval_sec) / 8
    bytes_factor = (1_000_000.0 * interval_sec) / 8.0
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute('DROP TABLE IF EXISTS qos_metrics')
    c.execute('''CREATE TABLE qos_metrics 
                 (timestamp REAL, qos1 INT, qos2 INT, qos3 INT, qos4 INT, qos5 INT, qos6 INT)''')

    rows_to_insert = []
    for _, row in df_mbps.iterrows():
        b1 = int(row['qos1'] * bytes_factor)
        b2 = int(row['qos2'] * bytes_factor)
        b3 = int(row['qos3'] * bytes_factor)
        b4 = int(row['qos4'] * bytes_factor)
        b5 = int(row['qos5'] * bytes_factor)
        b6 = int(row['qos6'] * bytes_factor)
        rows_to_insert.append((row['timestamp'], b1, b2, b3, b4, b5, b6))

    c.executemany('INSERT INTO qos_metrics VALUES (?, ?, ?, ?, ?, ?, ?)', rows_to_insert)
    conn.commit()
    conn.close()
    print(f"[+] Đã ghi đồng bộ vào SQLite DB: {db_path} ({len(rows_to_insert)} bản ghi)")

    print(f"\n[Thống kê phân bổ lưu lượng 6 lớp QoS (Mbps)]:")
    print(df_mbps[['qos1', 'qos2', 'qos3', 'qos4', 'qos5', 'qos6', 'total_bandwidth']].describe().round(2))
    return df_mbps


if __name__ == "__main__":
    generate_realistic_network_data()
