"""
Tiền xử lý & Resample đều 0.5s cho 7 file log Mininet kịch bản (1, 2, 3, 5)
để tạo dataset 4 cột chuẩn `data/processed/mininet_finetune_segments.csv` phục vụ finetune GRU.

Quy trình chuẩn (Fail-Fast, không dữ liệu giả lập):
1. Chỉ đọc đúng 7 file kịch bản được chỉ định.
2. Lọc bỏ phần 0.0 Mbps dư ở đầu/cuối (giữ buffer 5 mẫu mỗi đầu để giữ pha tăng/giảm).
3. Gộp các điểm ghi đúp / catch-up quá gần nhau (dt < dup_dt_sec = 0.05s).
4. Kiểm tra và tách đoạn nếu có nhịp trễ >= max_gap_sec (5.0s); nội suy tuyến tính đều 0.5s qua các nhịp trễ < 5.0s.
5. Xuất 4 cột: inst_id, segment_id, id_time, bandwidth_mbps.
"""

import argparse
import os
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

SCENARIO_LOG_SOURCES: Tuple[Tuple[str, str], ...] = (
    ("s1_seed101", "data/processed/mininet_scenario1_seed101.csv"),
    ("s2_seed102", "data/processed/mininet_scenario2_seed102.csv"),
    ("s2_seed202", "data/processed/mininet_scenario2_seed202.csv"),
    ("s3_seed103", "data/processed/mininet_scenario3_seed103.csv"),
    ("s3_seed203", "data/processed/mininet_scenario3_seed203.csv"),
    ("s5_seed105", "data/processed/mininet_scenario5_seed105.csv"),
    ("s5_seed205", "data/processed/mininet_scenario5_seed205.csv"),
)


def _collapse_near_duplicate_ticks(
    timestamps: np.ndarray,
    bandwidths: np.ndarray,
    dup_dt_sec: float = 0.05,
) -> Tuple[np.ndarray, np.ndarray, int]:
    """Gộp các mẫu ghi đúp/catch-up liên tiếp có khoảng cách < dup_dt_sec."""
    if timestamps.size == 0:
        raise ValueError("Chuỗi timestamp rỗng khi gộp mẫu trùng.")

    merged_t: List[float] = []
    merged_bw: List[float] = []
    group_t: List[float] = [float(timestamps[0])]
    group_bw: List[float] = [float(bandwidths[0])]
    collapsed_count = 0

    for t_val, bw_val in zip(timestamps[1:], bandwidths[1:]):
        if float(t_val) - group_t[-1] < dup_dt_sec:
            group_t.append(float(t_val))
            group_bw.append(float(bw_val))
            collapsed_count += 1
        else:
            merged_t.append(float(group_t[-1]))
            merged_bw.append(float(np.mean(group_bw)))
            group_t = [float(t_val)]
            group_bw = [float(bw_val)]

    merged_t.append(float(group_t[-1]))
    merged_bw.append(float(np.mean(group_bw)))
    return np.asarray(merged_t, dtype=np.float64), np.asarray(merged_bw, dtype=np.float32), collapsed_count


def resample_mininet_csv(
    csv_path: Path,
    inst_id: str,
    step_sec: float = 0.5,
    max_gap_sec: float = 5.0,
    dup_dt_sec: float = 0.05,
    head_zero_buffer: int = 5,
    tail_zero_buffer: int = 0,
    active_threshold_mbps: float = 0.1,
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """Đọc 1 file log Mininet, lọc phần đầu dư & đoạn đuôi tắt hẳn về 0.0, xử lý điểm ghi đúp và resample đều theo step_sec."""
    if not csv_path.exists():
        raise FileNotFoundError(f"[Preprocess ERROR] Không tìm thấy file log Mininet: '{csv_path}'.")
    if step_sec <= 0.0 or max_gap_sec <= step_sec:
        raise ValueError(f"[Preprocess ERROR] Tham số step_sec={step_sec}, max_gap_sec={max_gap_sec} không hợp lệ.")

    df = pd.read_csv(csv_path)
    required_cols = ("timestamp", "current_bandwidth")
    for col in required_cols:
        if col not in df.columns:
            raise KeyError(f"[Preprocess ERROR] Thiếu cột '{col}' trong '{csv_path}'.")

    if df.empty:
        raise ValueError(f"[Preprocess ERROR] File '{csv_path}' rỗng.")

    ts = pd.to_numeric(df["timestamp"], errors="coerce").to_numpy(dtype=np.float64)
    bw = pd.to_numeric(df["current_bandwidth"], errors="coerce").to_numpy(dtype=np.float32)

    if not np.all(np.isfinite(ts)) or not np.all(np.isfinite(bw)):
        raise ValueError(f"[Preprocess ERROR] File '{csv_path}' chứa giá trị NaN hoặc Inf.")

    if np.any(np.diff(ts) < 0.0):
        raise ValueError(f"[Preprocess ERROR] Cột timestamp trong '{csv_path}' không tăng đơn điệu.")

    # Lọc bỏ 0.0 Mbps dư ở đầu (giữ head_zero_buffer) và cắt đoạn đuôi tắt hẳn về ~0.0 khi kịch bản kết thúc
    nonzero_idx = np.flatnonzero(bw > active_threshold_mbps)
    if nonzero_idx.size == 0:
        raise ValueError(
            f"[Preprocess ERROR] File '{csv_path}' không có mẫu current_bandwidth > {active_threshold_mbps} Mbps."
        )

    trim_start = max(0, int(nonzero_idx[0]) - max(0, head_zero_buffer))
    trim_end = min(len(df), int(nonzero_idx[-1]) + max(0, tail_zero_buffer) + 1)
    ts_trim = ts[trim_start:trim_end]
    bw_trim = bw[trim_start:trim_end]

    ts_clean, bw_clean, collapsed_dups = _collapse_near_duplicate_ticks(ts_trim, bw_trim, dup_dt_sec=dup_dt_sec)
    dts = np.diff(ts_clean)
    dt_max = float(np.max(dts)) if dts.size > 0 else 0.0
    dt_med = float(np.median(dts)) if dts.size > 0 else 0.0

    # Tách đoạn tại các khoảng trễ >= max_gap_sec để tránh nội suy qua khoảng mất dữ liệu lớn
    split_indices = np.flatnonzero(dts >= max_gap_sec) + 1
    seg_starts = np.concatenate(([0], split_indices))
    seg_ends = np.concatenate((split_indices, [len(ts_clean)]))

    out_frames: List[pd.DataFrame] = []
    for seg_id, (s_idx, e_idx) in enumerate(zip(seg_starts, seg_ends)):
        t_seg = ts_clean[s_idx:e_idx]
        b_seg = bw_clean[s_idx:e_idx]
        if t_seg.size < 2 or (t_seg[-1] - t_seg[0]) < step_sec:
            continue

        n_steps = int(np.floor((t_seg[-1] - t_seg[0]) / step_sec + 1e-9)) + 1
        t_grid = t_seg[0] + np.arange(n_steps, dtype=np.float64) * step_sec
        b_interp = np.interp(t_grid, t_seg, b_seg)
        b_interp = np.clip(np.round(b_interp, 4), 0.0, None).astype(np.float32)

        out_frames.append(
            pd.DataFrame(
                {
                    "inst_id": inst_id,
                    "segment_id": np.int64(seg_id),
                    "id_time": np.arange(n_steps, dtype=np.int64),
                    "bandwidth_mbps": b_interp,
                }
            )
        )

    if not out_frames:
        raise ValueError(f"[Preprocess ERROR] File '{csv_path}' không tạo được đoạn dữ liệu hợp lệ nào sau resample.")

    seg_df = pd.concat(out_frames, ignore_index=True)
    stats = {
        "raw_rows": int(len(df)),
        "trimmed_rows": int(len(ts_trim)),
        "collapsed_dups": int(collapsed_dups),
        "dt_median": round(dt_med, 4),
        "dt_max": round(dt_max, 4),
        "segments": int(len(out_frames)),
        "resampled_rows": int(len(seg_df)),
        "max_bw": round(float(seg_df["bandwidth_mbps"].max()), 2),
    }
    return seg_df, stats


def build_finetune_segments_dataset(
    root_dir: Path,
    sources: Sequence[Tuple[str, str]] = SCENARIO_LOG_SOURCES,
    output_path: Path = Path("data/processed/mininet_finetune_segments.csv"),
    step_sec: float = 0.5,
    max_gap_sec: float = 5.0,
) -> Tuple[pd.DataFrame, List[Dict[str, object]]]:
    """Tổng hợp 7 file log kịch bản Mininet đã resample 0.5s thành dataset đa đoạn chuẩn."""
    all_frames: List[pd.DataFrame] = []
    report: List[Dict[str, object]] = []

    for inst_id, rel_path in sources:
        src_path = root_dir / rel_path
        seg_df, stats = resample_mininet_csv(
            csv_path=src_path,
            inst_id=inst_id,
            step_sec=step_sec,
            max_gap_sec=max_gap_sec,
        )
        all_frames.append(seg_df)
        report.append({"inst_id": inst_id, "source": rel_path, **stats})

    combined = pd.concat(all_frames, ignore_index=True)
    resolved_out = output_path if output_path.is_absolute() else (root_dir / output_path)
    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(resolved_out, index=False)
    return combined, report


def main() -> None:
    parser = argparse.ArgumentParser(description="Preprocess & Resample 7 Mininet scenario logs to 0.5s grid")
    parser.add_argument("--output", default="data/processed/mininet_finetune_segments.csv", help="Output CSV path")
    parser.add_argument("--step-sec", type=float, default=0.5, help="Target uniform sampling interval in seconds")
    parser.add_argument("--max-gap-sec", type=float, default=5.0, help="Split segment if timestamp gap >= max_gap_sec")
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent
    combined, report = build_finetune_segments_dataset(
        root_dir=root_dir,
        output_path=Path(args.output),
        step_sec=args.step_sec,
        max_gap_sec=args.max_gap_sec,
    )

    print(f"Đã xuất dataset finetune: {args.output} (tổng {len(combined)} bước đều {args.step_sec}s)")
    print(f"{'inst_id':<12} | {'raw':>4} | {'trim':>4} | {'dups':>4} | {'dt_med':>6} | {'dt_max':>6} | {'segs':>4} | {'out':>4} | {'max_bw':>7}")
    print("-" * 76)
    for row in report:
        print(
            f"{row['inst_id']:<12} | {row['raw_rows']:>4} | {row['trimmed_rows']:>4} | "
            f"{row['collapsed_dups']:>4} | {row['dt_median']:>6.3f} | {row['dt_max']:>6.3f} | "
            f"{row['segments']:>4} | {row['resampled_rows']:>4} | {row['max_bw']:>7.2f}"
        )


if __name__ == "__main__":
    main()
