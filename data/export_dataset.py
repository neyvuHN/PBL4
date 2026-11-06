"""
Export Dataset Utility: Chuyển đổi dữ liệu đo từ SQLite sang file CSV huấn luyện
Đọc dữ liệu từ data/qos_metrics.db (do dpi_engine ghi lại), chuyển đổi Bytes sang Mbps,
và xuất ra data/processed/traffic_dataset.csv.
"""

import os
import sys
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import sqlite3
import pandas as pd


def export_sqlite_to_csv(db_path: str = "data/qos_metrics.db",
                         csv_path: str = "data/processed/traffic_dataset.csv",
                         interval_seconds: float = 10.0):
    if not os.path.exists(db_path):
        print(f"[Export Error] Không tìm thấy database tại '{db_path}'.")
        print("Vui lòng chạy Mininet với DPI Engine hoặc chạy script 'generate_dataset.py' trước.")
        return False

    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    conn = sqlite3.connect(db_path)

    query = """
    SELECT timestamp, qos1, qos2, qos3, qos4, qos5, qos6
    FROM qos_metrics
    ORDER BY timestamp ASC
    """

    df = pd.read_sql_query(query, conn)
    conn.close()

    if len(df) == 0:
        print(f"[Export Warning] Database '{db_path}' chưa có bản ghi nào!")
        return False

    print(f"[*] Đã đọc {len(df)} bản ghi từ '{db_path}'.")

    if len(df) > 1:
        diffs = df['timestamp'].diff().dropna()
        med = diffs.median()
        if med and med > 0.5:
            interval_seconds = float(med)
            print(f"[*] Tự động nhận diện chu kỳ lấy mẫu từ database: {interval_seconds:.2f}s")

    # Chuyển đổi từ tổng byte trong interval sang băng thông trung bình (Mbps):
    # Mbps = (Bytes * 8) / (interval_sec * 10^6)
    factor = 8.0 / (interval_seconds * 1_000_000.0)
    for col in ['qos1', 'qos2', 'qos3', 'qos4', 'qos5', 'qos6']:
        df[col] = (df[col] * factor).round(4)

    # Thêm cột tổng băng thông (total_bandwidth)
    df['total_bandwidth'] = df[['qos1', 'qos2', 'qos3', 'qos4', 'qos5', 'qos6']].sum(axis=1).round(4)

    # Loại bỏ các cửa sổ rỗng ở biên khi tiến trình bắt đầu / kết thúc
    df = df[df['total_bandwidth'] > 0.0001].reset_index(drop=True)

    df.to_csv(csv_path, index=False)
    print(f"[Export Success] Đã xuất thành công {len(df)} dòng dữ liệu chuẩn hóa sang: {csv_path}")
    print("\nThống kê mô tả (Mbps):")
    print(df[['qos1', 'qos2', 'qos3', 'qos4', 'qos5', 'qos6', 'total_bandwidth']].describe().round(2))
    return True


if __name__ == "__main__":
    export_sqlite_to_csv()
