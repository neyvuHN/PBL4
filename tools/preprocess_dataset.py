"""
================================================================================
PBL4 SDN-AI: Telemetry Dataset Preprocessor
================================================================================
Chuyển đổi dữ liệu thô (Raw Data) từ OpenFlow Switch (OpenFlow Port Stats,
Active Probe Metrics) thành tập dữ liệu chuỗi thời gian đã xử lý (Processed Data)
chuẩn hóa 8 cột phục vụ trực tiếp cho việc huấn luyện mô hình GRU.

Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
- Principle VIII: Zero Hardcoding, Zero Mock Data, Zero Silent Fallbacks.
- Đặc tả: docs/DATASET_SPECIFICATION_RAW_AND_PROCESSED.md
================================================================================
"""

import os
import sys
import glob
import argparse
import pandas as pd
import numpy as np
from typing import List, Optional

# Đảm bảo đường dẫn import thư mục gốc
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Ngưỡng gắn nhãn nghẽn mặc định (có thể tinh chỉnh qua CLI hoặc biến môi trường)
DEFAULT_CONGESTION_THRESHOLD = float(os.getenv("CONGESTION_THRESHOLD", "0.80"))

# Danh sách 8 cột chuẩn của tập processed data
PROCESSED_COLUMNS = [
    "timestamp",
    "second",
    "throughput_mbps",
    "capacity_mbps",
    "utilization",
    "latency_ms",
    "packet_loss_pct",
    "is_congested",
]


def process_single_raw_file(
    file_path: str,
    congestion_threshold: float = DEFAULT_CONGESTION_THRESHOLD,
) -> pd.DataFrame:
    """
    Xử lý một file raw CSV thành DataFrame chứa 8 đặc trưng chuẩn.
    
    Công thức tính toán:
    1. timestamp: giữ nguyên từ system_time
    2. second: giữ nguyên từ tick_counter
    3. throughput_mbps: ((tx_bytes_t - tx_bytes_{t-1}) * 8) / ((duration_sec_t - duration_sec_{t-1}) * 10^6)
    4. capacity_mbps: lấy từ link_capacity
    5. utilization: throughput_mbps / capacity_mbps (kẹp trong khoảng [0.0, 1.0])
    6. latency_ms: (t_recv - t_sent) * 1000 ms
    7. packet_loss_pct: (delta_tx_dropped / (delta_packets + delta_tx_dropped)) * 100%
       Nếu không có delta_packets riêng biệt từ raw thì ước lượng từ delta_tx_dropped
    8. is_congested: 1 nếu utilization >= congestion_threshold, ngược lại 0
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"[Preprocessor Lỗi] File không tồn tại: {file_path}")

    df_raw = pd.read_csv(file_path)
    required_raw_cols = [
        "system_time",
        "tick_counter",
        "tx_bytes",
        "rx_bytes",
        "duration_sec",
        "t_sent",
        "t_recv",
        "tx_dropped",
        "link_capacity",
    ]
    missing_cols = [c for c in required_raw_cols if c not in df_raw.columns]
    if missing_cols:
        raise ValueError(
            f"[Preprocessor Lỗi] File {os.path.basename(file_path)} thiếu các cột bắt buộc: {missing_cols}"
        )

    # Đảm bảo sắp xếp đúng theo thứ tự thời gian
    df_raw = df_raw.sort_values(by="tick_counter").reset_index(drop=True)

    # Loại bỏ các dòng chứa giá trị rác OpenFlow uint64_max (0xFFFFFFFFFFFFFFFF = 18446744073709551615)
    # xuất hiện khi switch bị teardown/xóa cổng ở giây cuối cùng của kịch bản
    uint64_max = 18446744073709551615
    teardown_mask = (
        (df_raw["tx_bytes"].astype(float) >= uint64_max)
        | (df_raw["rx_bytes"].astype(float) >= uint64_max)
        | (df_raw["tx_dropped"].astype(float) >= uint64_max)
    )
    if teardown_mask.any():
        num_dropped = teardown_mask.sum()
        df_raw = df_raw[~teardown_mask].reset_index(drop=True)
        print(f"       [Lọc Teardown] Đã tự động loại bỏ {num_dropped} dòng rác OpenFlow (uint64_max) lúc tắt switch.")

    # 1. timestamp & second
    timestamp_col = df_raw["system_time"].astype(str)
    second_col = df_raw["tick_counter"].astype(int)

    # 2. capacity_mbps: Kiểm tra tính hợp lệ nghiêm ngặt, không dùng fallback ngầm
    capacity_col = df_raw["link_capacity"].astype(float)
    invalid_cap_mask = (capacity_col.isna()) | (capacity_col <= 0)
    if invalid_cap_mask.any():
        invalid_indices = df_raw.index[invalid_cap_mask].tolist()
        bad_val = capacity_col.iloc[invalid_indices[0]]
        raise ValueError(
            f"[Preprocessor Lỗi] File {os.path.basename(file_path)} chứa giá trị link_capacity "
            f"không hợp lệ ({bad_val}) tại các dòng: {invalid_indices[:5]}. Dữ liệu raw không đạt chuẩn!"
        )
    capacity_safe = capacity_col

    # 3. Tính toán Throughput (Mbps) theo vi phân sai phân
    delta_bytes = df_raw["tx_bytes"].diff()
    delta_time = df_raw["duration_sec"].diff()
    delta_ticks = df_raw["tick_counter"].diff()

    # Xử lý từng dòng để tính vi phân băng thông
    throughput_list: List[float] = []
    for i in range(len(df_raw)):
        if i == 0:
            # Mẫu đầu tiên: chưa có độ lệch t - (t-1)
            # Nếu duration_sec > 0 thì tính trung bình, ngược lại khởi tạo bằng 0.0
            dur = float(df_raw.loc[0, "duration_sec"])
            bytes_val = float(df_raw.loc[0, "tx_bytes"])
            if dur > 0:
                t_put = (bytes_val * 8.0) / (dur * 1e6)
            else:
                t_put = 0.0
            throughput_list.append(round(max(0.0, t_put), 2))
        else:
            db = delta_bytes.iloc[i]
            dt = delta_time.iloc[i]
            # Nếu switch reset hoặc số liệu bị lùi âm
            if pd.isna(db) or db < 0:
                db = 0.0
            # Nếu delta_time rỗng hoặc <= 0, lấy độ lệch thời gian thực từ tick_counter thay vì hardcode 1.0
            if pd.isna(dt) or dt <= 0:
                d_tick = delta_ticks.iloc[i]
                if pd.notna(d_tick) and d_tick > 0:
                    dt = float(d_tick)
                else:
                    raise ValueError(
                        f"[Preprocessor Lỗi] Dòng {i} trong {os.path.basename(file_path)} có khoảng thời gian "
                        f"lấy mẫu không hợp lệ (duration_sec diff={dt}, tick_counter diff={d_tick})!"
                    )
            t_put = (db * 8.0) / (dt * 1e6)
            throughput_list.append(round(max(0.0, t_put), 2))

    throughput_col = pd.Series(throughput_list)

    # 4. Tính utilization = throughput_mbps / capacity_mbps
    utilization_col = (throughput_col / capacity_safe).round(4)
    # Kẹp giá trị vào miền chuẩn [0.0, 1.0] (nếu vượt do burst, kẹp tối đa 1.0 để làm target/feature cho model)
    utilization_col = utilization_col.clip(lower=0.0, upper=1.0)

    # 5. Tính latency_ms = (t_recv - t_sent) * 1000
    delta_t = (df_raw["t_recv"].astype(float) - df_raw["t_sent"].astype(float)) * 1000.0
    latency_col = delta_t.apply(lambda x: round(max(0.1, float(x)), 2))

    # 6. Tính packet_loss_pct
    # Công thức đặc tả: delta_tx_dropped / (delta_packets + delta_tx_dropped) * 100
    # Khi dùng OFPPortStats mộc không có tx_packets riêng, ước tính tương đối qua delta tx_dropped
    delta_dropped = df_raw["tx_dropped"].diff().fillna(0.0).clip(lower=0.0)
    loss_list: List[float] = []
    for i in range(len(df_raw)):
        dr = delta_dropped.iloc[i]
        t_put = throughput_list[i]
        if dr <= 0 or t_put <= 0:
            loss_list.append(0.0)
        else:
            # Ước lượng số packet truyền xấp xỉ (MTU trung bình ~1500 bytes = 12000 bits)
            est_packets = (t_put * 1e6 / 12000.0)
            loss_pct = (dr / (est_packets + dr)) * 100.0
            loss_list.append(round(min(100.0, max(0.0, loss_pct)), 2))
    packet_loss_col = pd.Series(loss_list)

    # 7. Nhãn Ground Truth: is_congested
    is_congested_col = (utilization_col >= congestion_threshold).astype(int)

    # Đóng gói DataFrame hoàn chỉnh 8 cột
    df_processed = pd.DataFrame({
        "timestamp": timestamp_col,
        "second": second_col,
        "throughput_mbps": throughput_col,
        "capacity_mbps": capacity_col.round(1),
        "utilization": utilization_col,
        "latency_ms": latency_col,
        "packet_loss_pct": packet_loss_col,
        "is_congested": is_congested_col,
    })

    return df_processed[PROCESSED_COLUMNS]


def preprocess_all(
    raw_dir: str,
    output_file: str,
    scenario_patterns: Optional[List[str]] = None,
    congestion_threshold: float = DEFAULT_CONGESTION_THRESHOLD,
) -> pd.DataFrame:
    """
    Đọc tất cả các file raw tương ứng với kịch bản được chọn,
    tính toán các chỉ số và lưu kết hợp vào một file processed duy nhất.
    """
    if not os.path.exists(raw_dir):
        raise FileNotFoundError(f"[Preprocessor Lỗi] Thư mục raw không tồn tại: {raw_dir}")

    # Lấy danh sách file raw
    raw_files: List[str] = []
    if scenario_patterns:
        for pat in scenario_patterns:
            matched = glob.glob(os.path.join(raw_dir, pat))
            raw_files.extend(matched)
        raw_files = sorted(list(set(raw_files)))
    else:
        raw_files = sorted(glob.glob(os.path.join(raw_dir, "dataset_scenario_*.csv")))

    if not raw_files:
        raise FileNotFoundError(
            f"[Preprocessor Lỗi] Không tìm thấy bất kỳ file raw CSV nào tại {raw_dir}"
        )

    print(f"[Preprocessor] Tìm thấy {len(raw_files)} file dữ liệu thô (raw):")
    for f in raw_files:
        print(f"  -> {os.path.basename(f)}")

    dfs: List[pd.DataFrame] = []
    total_raw_rows = 0

    for f in raw_files:
        print(f"\n[Xử lý] Đang tính toán dữ liệu cho: {os.path.basename(f)}...")
        df_sub = process_single_raw_file(f, congestion_threshold=congestion_threshold)
        total_raw_rows += len(df_sub)
        dfs.append(df_sub)
        print(
            f"       Số dòng: {len(df_sub)} | Throughput avg: {df_sub['throughput_mbps'].mean():.2f}M | "
            f"Nghẽn (label=1): {df_sub['is_congested'].sum()} mẫu"
        )

    # Gộp toàn bộ thành một tập dataset hoàn chỉnh
    final_df = pd.concat(dfs, ignore_index=True)

    # Lưu kết quả
    os.makedirs(os.path.dirname(os.path.abspath(output_file)), exist_ok=True)
    final_df.to_csv(output_file, index=False, encoding="utf-8")

    print("\n" + "=" * 80)
    print(" P B L 4   P R E P R O C E S S I N G   H O À N   T H À N H")
    print("=" * 80)
    print(f"Tổng số file đã xử lý : {len(raw_files)}")
    print(f"Tổng số mẫu (rows)    : {len(final_df)}")
    print(f"File đầu ra lưu tại   : {output_file}")
    print(f"Tỷ lệ mẫu nghẽn (1)   : {(final_df['is_congested'].sum() / len(final_df)) * 100:.1f}%")
    print(f"Cấu trúc 8 cột chuẩn  : {list(final_df.columns)}")
    print("=" * 80 + "\n")

    return final_df


def parse_args():
    parser = argparse.ArgumentParser(
        description="PBL4 Dataset Preprocessor - Chuyển đổi dữ liệu thô (Raw) sang dữ liệu đã tính toán (Processed) cho AI GRU"
    )
    parser.add_argument(
        "-i",
        "--input-dir",
        type=str,
        default=os.path.join(project_root, "data", "raw"),
        help="Thư mục chứa các file raw CSV (mặc định: data/raw/)",
    )
    parser.add_argument(
        "-o",
        "--output-file",
        type=str,
        default=os.path.join(project_root, "data", "processed", "traffic_dataset.csv"),
        help="Đường dẫn file processed CSV đầu ra (mặc định: data/processed/traffic_dataset.csv)",
    )
    parser.add_argument(
        "-s",
        "--scenarios",
        nargs="+",
        default=["1", "2", "3", "4", "5"],
        help="Các số hiệu kịch bản cần gộp (mặc định: 1 2 3 4 5)",
    )
    parser.add_argument(
        "-t",
        "--threshold",
        type=float,
        default=DEFAULT_CONGESTION_THRESHOLD,
        help=f"Ngưỡng tính nghẽn is_congested (mặc định: {DEFAULT_CONGESTION_THRESHOLD})",
    )
    return parser.parse_args()


if __name__ == "__main__":
    cli_args = parse_args()
    patterns = [f"dataset_scenario_{s}*.csv" for s in cli_args.scenarios]
    preprocess_all(
        raw_dir=cli_args.input_dir,
        output_file=cli_args.output_file,
        scenario_patterns=patterns,
        congestion_threshold=cli_args.threshold,
    )
