"""
Training & Evaluation Pipeline for GRU Traffic Forecasting Model.
Hỗ trợ nạp dữ liệu chuỗi thời gian từ bên ngoài (CSV / NPY) và huấn luyện GRUForecaster
theo 2 chế độ đặc trưng ('bw_only' hoặc 'bw_delta'), lưu checkpoint bundle đầy đủ vào
`data/checkpoints/gru_model.pt`.

Tuân thủ Principle IV (Seed tái lập), Principle VIII (Fail-fast, không dữ liệu giả lập),
và Principle X (Đóng gói cấu hình + scaler vào checkpoint).
"""

import argparse
import copy
import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pandas as pd

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset

from backend_ai.ai.features import (
    FEATURE_INPUT_SIZES,
    FEATURE_MODES,
    SCALE_MODES,
    FeatureScaler,
    WindowMaxScaler,
    validate_feature_mode,
    validate_scale_mode,
)
from backend_ai.ai.model import GRUForecaster

logger = logging.getLogger("backend_ai.ai.train")
LOSS_MODES = ("smooth_l1", "mse")
SCHEDULER_MODES = ("cosine", "plateau", "none")


def load_bandwidth_series(data_path: str, target_col: str = "bandwidth_mbps") -> np.ndarray:
    """
    Nạp chuỗi thời gian băng thông thực tế từ file CSV hoặc NPY.
    Fail-fast nếu file không tồn tại, thiếu cột hoặc chứa NaN/Inf.
    """
    if not data_path or not os.path.exists(data_path):
        raise FileNotFoundError(
            f"[AI Train ERROR] Không tìm thấy file dataset tại: '{data_path}'. "
            f"Vui lòng cung cấp dữ liệu chuỗi thời gian hợp lệ."
        )

    ext = os.path.splitext(data_path)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(data_path)
        if target_col not in df.columns:
            raise KeyError(
                f"[AI Train ERROR] Không tìm thấy cột '{target_col}' trong CSV. "
                f"Các cột hiện có: {list(df.columns)}"
            )
        series = pd.to_numeric(df[target_col], errors="coerce").to_numpy(dtype=np.float32)
    elif ext == ".npy":
        raw = np.load(data_path)
        series = np.asarray(raw, dtype=np.float32).reshape(-1)
    else:
        raise ValueError(
            f"[AI Train ERROR] Định dạng file '{ext}' chưa được hỗ trợ. Chỉ hỗ trợ .csv và .npy."
        )

    if series.size == 0:
        raise ValueError(f"[AI Train ERROR] File dataset '{data_path}' rỗng.")
    if not np.all(np.isfinite(series)):
        raise ValueError(
            f"[AI Train ERROR] Chuỗi '{target_col}' trong '{data_path}' chứa giá trị NaN hoặc Inf."
        )

    return series


def split_time_series(
    series: np.ndarray,
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Chia chuỗi thời gian tuần tự theo trục thời gian (Train -> Val -> Test, không shuffle)."""
    if not (0.0 < train_ratio < 1.0) or not (0.0 < val_ratio < 1.0) or (train_ratio + val_ratio >= 1.0):
        raise ValueError(
            f"[AI Train ERROR] Tỷ lệ chia train_ratio={train_ratio}, val_ratio={val_ratio} không hợp lệ."
        )

    total_len = len(series)
    train_end = int(total_len * train_ratio)
    val_end = int(total_len * (train_ratio + val_ratio))

    train_series = series[:train_end]
    val_series = series[train_end:val_end]
    test_series = series[val_end:]

    if len(train_series) == 0 or len(val_series) == 0 or len(test_series) == 0:
        raise ValueError(
            f"[AI Train ERROR] Chuỗi dài {total_len} mẫu quá ngắn để chia train/val/test."
        )

    return train_series, val_series, test_series


def create_sliding_windows(
    series: np.ndarray,
    lookback: int,
    horizon_steps: int,
    feature_mode: str,
    stride: int = 1,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Tạo cặp dữ liệu cửa sổ trượt (X, y) bằng thao tác vector hóa từ chuỗi băng thông 1D.
    X[i] chứa `lookback` bước kết thúc tại t; y[i] là giá trị tại t + horizon_steps.
    """
    mode = validate_feature_mode(feature_mode)
    if lookback < 1 or horizon_steps < 1 or stride < 1:
        raise ValueError(
            f"[AI Train ERROR] lookback ({lookback}), horizon_steps ({horizon_steps}) và stride ({stride}) phải >= 1."
        )

    arr = np.asarray(series, dtype=np.float32).reshape(-1)
    min_len = lookback + horizon_steps
    if arr.size < min_len:
        raise ValueError(
            f"[AI Train ERROR] Độ dài chuỗi ({arr.size}) nhỏ hơn ngưỡng tối thiểu "
            f"lookback + horizon_steps = {min_len}."
        )

    x_bw = sliding_window_view(arr[: arr.size - horizon_steps], window_shape=lookback)[::stride]
    y = arr[lookback + horizon_steps - 1 :][::stride].reshape(-1, 1)

    if mode == "bw_only":
        x = np.ascontiguousarray(x_bw[..., None], dtype=np.float32)
    else:
        # mode == "bw_delta": Sai phân bậc 1 nhân quả (delta[0] = 0.0, delta[t] = bw[t] - bw[t-1])
        delta = np.diff(x_bw, axis=1, prepend=x_bw[:, :1])
        x = np.stack((x_bw, delta), axis=-1).astype(np.float32, copy=False)

    return x, np.ascontiguousarray(y, dtype=np.float32)


def _is_segmented_csv(data_path: str) -> bool:
    """Kiểm tra file CSV có chứa bộ cột đa đoạn ('inst_id', 'segment_id', 'id_time') hay không."""
    if os.path.splitext(data_path)[1].lower() != ".csv":
        return False
    header_cols = set(pd.read_csv(data_path, nrows=0).columns)
    return {"inst_id", "segment_id", "id_time"}.issubset(header_cols)


def _extract_windows_from_split_df(
    split_df: pd.DataFrame,
    target_col: str,
    lookback: int,
    horizon_steps: int,
    feature_mode: str,
    stride: int,
) -> Tuple[np.ndarray, np.ndarray]:
    """Cắt cửa sổ trượt độc lập trong từng đoạn liên tục (inst_id, segment_id, id_time liên tiếp)."""
    if split_df.empty:
        raise ValueError("[AI Train ERROR] Tập phân chia bị rỗng, không thể cắt cửa sổ.")

    ordered = split_df.sort_values(["inst_id", "segment_id", "id_time"], kind="mergesort")
    inst_arr = ordered["inst_id"].to_numpy()
    seg_arr = ordered["segment_id"].to_numpy(dtype=np.int64)
    time_arr = ordered["id_time"].to_numpy(dtype=np.int64)
    bw_arr = ordered[target_col].to_numpy(dtype=np.float32)

    is_boundary = (
        (inst_arr[:-1] != inst_arr[1:])
        | (seg_arr[:-1] != seg_arr[1:])
        | ((time_arr[1:] - time_arr[:-1]) != 1)
    )
    cut_indices = np.flatnonzero(is_boundary) + 1
    starts = np.concatenate(([0], cut_indices))
    ends = np.concatenate((cut_indices, [len(bw_arr)]))

    min_len = lookback + horizon_steps
    x_parts: List[np.ndarray] = []
    y_parts: List[np.ndarray] = []

    for start, end in zip(starts, ends):
        if (end - start) < min_len:
            continue
        x_seg, y_seg = create_sliding_windows(
            bw_arr[start:end],
            lookback=lookback,
            horizon_steps=horizon_steps,
            feature_mode=feature_mode,
            stride=stride,
        )
        x_parts.append(x_seg)
        y_parts.append(y_seg)

    if not x_parts:
        raise ValueError(
            f"[AI Train ERROR] Không có đoạn liên tục nào đủ dài (>= {min_len} bước) để tạo cửa sổ."
        )

    return np.concatenate(x_parts, axis=0), np.concatenate(y_parts, axis=0)


def _parse_csv_inst_ids(df: pd.DataFrame, ids: Sequence[str], split_name: str) -> List[str]:
    """Chuẩn hóa và kiểm tra danh sách inst_id cho split; fail-fast nếu rỗng hoặc thiếu trong dataset."""
    cleaned = [str(item).strip() for item in ids if str(item).strip()]
    if not cleaned:
        raise ValueError(f"[AI Train ERROR] Danh sách {split_name}_inst_ids không được rỗng.")
    available = set(df["inst_id"].unique().tolist())
    missing = [item for item in cleaned if item not in available]
    if missing:
        raise ValueError(
            f"[AI Train ERROR] Các {split_name}_inst_ids không tồn tại trong dataset: {missing}. "
            f"Hiện có: {sorted(available)}"
        )
    return cleaned


def load_segmented_splits(
    data_path: str,
    target_col: str = "bandwidth_mbps",
    lookback: int = 10,
    horizon_steps: int = 1,
    feature_mode: str = "bw_delta",
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
    stride: int = 1,
    train_inst_ids: Optional[Sequence[str]] = None,
    val_inst_ids: Optional[Sequence[str]] = None,
    test_inst_ids: Optional[Sequence[str]] = None,
) -> Tuple[
    Tuple[np.ndarray, np.ndarray],
    Tuple[np.ndarray, np.ndarray],
    Optional[Tuple[np.ndarray, np.ndarray]],
]:
    """
    Nạp dataset đa tổ chức/đa đoạn (như `all_clean_segments.csv` hoặc `mininet_finetune_segments.csv`).
    Hỗ trợ 2 chế độ chia tập:
    - Mặc định (không truyền train_inst_ids/val_inst_ids): chia Train/Val/Test theo trục `id_time`.
    - Theo danh sách `inst_id` (`train_inst_ids`, `val_inst_ids`, tùy chọn `test_inst_ids`):
      giữ trọn 100% diễn biến từng file/kịch bản và tách hoàn toàn giữa các seed.
    """
    if not data_path or not os.path.exists(data_path):
        raise FileNotFoundError(f"[AI Train ERROR] Không tìm thấy file dataset tại: '{data_path}'.")

    using_inst_split = (
        train_inst_ids is not None
        or val_inst_ids is not None
        or test_inst_ids is not None
    )
    if not using_inst_split:
        if not (0.0 < train_ratio < 1.0) or not (0.0 < val_ratio < 1.0) or (train_ratio + val_ratio >= 1.0):
            raise ValueError(f"[AI Train ERROR] Tỷ lệ chia train_ratio={train_ratio}, val_ratio={val_ratio} không hợp lệ.")

    required_cols = ["inst_id", "segment_id", "id_time", target_col]
    header_cols = list(pd.read_csv(data_path, nrows=0).columns)
    for col in required_cols:
        if col not in header_cols:
            raise KeyError(
                f"[AI Train ERROR] Thiếu cột '{col}' trong '{data_path}'. Các cột hiện có: {header_cols}"
            )

    df = pd.read_csv(
        data_path,
        usecols=required_cols,
        dtype={
            "inst_id": str,
            "segment_id": np.int64,
            "id_time": np.int64,
            target_col: np.float32,
        },
    )
    if df.empty:
        raise ValueError(f"[AI Train ERROR] File dataset '{data_path}' rỗng.")
    if not np.all(np.isfinite(df[target_col].to_numpy())):
        raise ValueError(f"[AI Train ERROR] Cột '{target_col}' trong '{data_path}' chứa NaN hoặc Inf.")

    if using_inst_split:
        if train_inst_ids is None or val_inst_ids is None:
            raise ValueError(
                "[AI Train ERROR] Khi chia theo inst_id, bắt buộc phải cung cấp cả train_inst_ids và val_inst_ids."
            )
        train_ids = _parse_csv_inst_ids(df, train_inst_ids, "train")
        val_ids = _parse_csv_inst_ids(df, val_inst_ids, "val")
        test_ids = _parse_csv_inst_ids(df, test_inst_ids, "test") if test_inst_ids else []

        overlap_tv = set(train_ids) & set(val_ids)
        overlap_tt = set(train_ids) & set(test_ids)
        overlap_vt = set(val_ids) & set(test_ids)
        if overlap_tv or overlap_tt or overlap_vt:
            raise ValueError(
                f"[AI Train ERROR] Danh sách inst_id bị trùng lặp giữa các tập: "
                f"train&val={sorted(overlap_tv)}, train&test={sorted(overlap_tt)}, val&test={sorted(overlap_vt)}"
            )

        train_df = df[df["inst_id"].isin(train_ids)]
        val_df = df[df["inst_id"].isin(val_ids)]
        train_xy = _extract_windows_from_split_df(train_df, target_col, lookback, horizon_steps, feature_mode, stride)
        val_xy = _extract_windows_from_split_df(val_df, target_col, lookback, horizon_steps, feature_mode, stride)
        test_xy: Optional[Tuple[np.ndarray, np.ndarray]] = None
        if test_ids:
            test_df = df[df["inst_id"].isin(test_ids)]
            test_xy = _extract_windows_from_split_df(test_df, target_col, lookback, horizon_steps, feature_mode, stride)
        return train_xy, val_xy, test_xy

    unique_times = np.sort(df["id_time"].unique())
    if unique_times.size < 3:
        raise ValueError(f"[AI Train ERROR] Số mốc id_time ({unique_times.size}) quá ít để chia train/val/test.")

    train_idx = max(0, int(unique_times.size * train_ratio) - 1)
    val_idx = max(train_idx + 1, int(unique_times.size * (train_ratio + val_ratio)) - 1)
    if val_idx >= unique_times.size - 1:
        val_idx = unique_times.size - 2

    t_train_end = int(unique_times[train_idx])
    t_val_end = int(unique_times[val_idx])

    train_df = df[df["id_time"] <= t_train_end]
    val_df = df[(df["id_time"] > t_train_end) & (df["id_time"] <= t_val_end)]
    test_df = df[df["id_time"] > t_val_end]

    train_xy = _extract_windows_from_split_df(train_df, target_col, lookback, horizon_steps, feature_mode, stride)
    val_xy = _extract_windows_from_split_df(val_df, target_col, lookback, horizon_steps, feature_mode, stride)
    test_xy = _extract_windows_from_split_df(test_df, target_col, lookback, horizon_steps, feature_mode, stride)
    return train_xy, val_xy, test_xy


def _resolve_device(device: str) -> torch.device:
    """Xác định thiết bị chạy PyTorch ('auto', 'cuda', hoặc 'cpu', Fail-Fast nếu yêu cầu 'cuda' mà thiếu)."""
    if device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("[AI Train ERROR] Đã chọn device='cuda' nhưng PyTorch không phát hiện GPU CUDA.")
        return torch.device("cuda")
    if device == "cpu":
        return torch.device("cpu")
    raise ValueError(f"[AI Train ERROR] device='{device}' không hợp lệ. Chỉ hỗ trợ: 'auto', 'cuda', 'cpu'.")


def _build_loss_fn(loss_fn: str) -> nn.Module:
    """Khởi tạo hàm loss hợp lệ ('smooth_l1' hoặc 'mse')."""
    if loss_fn == "smooth_l1":
        return nn.SmoothL1Loss()
    if loss_fn == "mse":
        return nn.MSELoss()
    raise ValueError(f"[AI Train ERROR] loss_fn='{loss_fn}' không hợp lệ. Chỉ hỗ trợ: {LOSS_MODES}")


def _build_scheduler(
    optimizer: optim.Optimizer,
    scheduler_mode: str,
    epochs: int,
    min_lr: float,
) -> Optional[Any]:
    """Khởi tạo Learning Rate Scheduler ('cosine', 'plateau', hoặc 'none')."""
    if min_lr < 0.0:
        raise ValueError(f"[AI Train ERROR] min_lr phải >= 0, nhận {min_lr}")
    if scheduler_mode == "none":
        return None
    if scheduler_mode == "cosine":
        return optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, epochs), eta_min=min_lr)
    if scheduler_mode == "plateau":
        return optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode="min", factor=0.5, patience=2, min_lr=min_lr
        )
    raise ValueError(
        f"[AI Train ERROR] scheduler='{scheduler_mode}' không hợp lệ. Chỉ hỗ trợ: {SCHEDULER_MODES}"
    )


def compute_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Tính Root Mean Square Error (RMSE) ở đơn vị Mbps thực tế."""
    diff = np.asarray(y_true, dtype=np.float64).reshape(-1) - np.asarray(y_pred, dtype=np.float64).reshape(-1)
    return float(np.sqrt(np.mean(diff ** 2)))


def compute_confidence_score(rmse: float, target_std: float) -> Optional[float]:
    """
    Ước lượng điểm tin cậy [0.0, 1.0] dựa trên tỷ lệ sai số RMSE so với độ lệch chuẩn tập kiểm thử.
    Trả về None nếu tập kiểm thử có phương sai ~0.
    """
    if target_std <= 1e-6:
        return None
    score = 1.0 - (rmse / target_std)
    return round(float(max(0.0, min(1.0, score))), 4)


def _evaluate_model(
    model: "GRUForecaster",
    x_scaled: np.ndarray,
    y_raw: np.ndarray,
    scaler: Union[FeatureScaler, WindowMaxScaler],
    device: torch.device,
    eval_batch_size: int = 4096,
    scales: Optional[np.ndarray] = None,
) -> float:
    """Đánh giá RMSE (đơn vị Mbps thực tế) theo batch trên GPU/CPU để tránh quá tải VRAM."""
    model.eval()
    sq_err_sum = 0.0
    total_count = 0
    n_samples = len(x_scaled)

    with torch.no_grad():
        for start in range(0, n_samples, eval_batch_size):
            end = min(start + eval_batch_size, n_samples)
            x_batch = torch.from_numpy(x_scaled[start:end]).to(device, non_blocking=True)
            pred_scaled = model(x_batch).cpu().numpy()

            if isinstance(scaler, WindowMaxScaler):
                if scales is None:
                    raise ValueError("[AI Train ERROR] Thiếu vector scales khi đánh giá WindowMaxScaler.")
                pred_mbps = scaler.inverse_transform_target(pred_scaled, scales[start:end].reshape(-1, 1))
            else:
                pred_mbps = scaler.inverse_transform_target(pred_scaled)

            diff = y_raw[start:end].astype(np.float64) - np.asarray(pred_mbps, dtype=np.float64)
            sq_err_sum += float(np.sum(diff ** 2))
            total_count += (end - start)

    return float(np.sqrt(sq_err_sum / max(1, total_count)))


def _load_pretrained_gru_weights(
    pretrained_path: str,
    model: GRUForecaster,
    feature_mode: str,
    scale_mode: str,
    residual: bool,
) -> Dict[str, Any]:
    """Nạp trọng số từ checkpoint GRU pretrained để finetune (Fail-Fast nếu lệch kiến trúc)."""
    if not os.path.exists(pretrained_path):
        raise FileNotFoundError(
            f"[AI Train ERROR] Không tìm thấy checkpoint pretrained tại: '{pretrained_path}'."
        )

    ckpt = torch.load(pretrained_path, map_location="cpu", weights_only=True)
    if not isinstance(ckpt, dict) or ckpt.get("model_type") != "GRU":
        raise ValueError(
            f"[AI Train ERROR] Checkpoint pretrained '{pretrained_path}' không phải kiến trúc GRU hợp lệ."
        )

    mc = ckpt.get("model_config") or {}
    dc = ckpt.get("data_config") or {}

    if int(mc.get("input_size", -1)) != model.input_size:
        raise ValueError(
            f"[AI Train ERROR] Pretrained input_size={mc.get('input_size')} không khớp với "
            f"feature_mode='{feature_mode}' (yêu cầu {model.input_size})."
        )
    if int(mc.get("hidden_size", -1)) != model.hidden_size or int(mc.get("num_layers", -1)) != model.num_layers:
        raise ValueError(
            f"[AI Train ERROR] Kiến trúc pretrained (hidden={mc.get('hidden_size')}, layers={mc.get('num_layers')}) "
            f"không khớp cấu hình finetune (hidden={model.hidden_size}, layers={model.num_layers})."
        )
    if bool(mc.get("residual", False)) != bool(residual):
        raise ValueError(
            f"[AI Train ERROR] Pretrained residual={mc.get('residual')} không khớp với residual={residual}."
        )
    pretrained_scale_mode = str(dc.get("scale_mode", "zscore"))
    if pretrained_scale_mode != scale_mode:
        raise ValueError(
            f"[AI Train ERROR] Pretrained scale_mode='{pretrained_scale_mode}' không khớp với '{scale_mode}'."
        )

    model.load_state_dict(ckpt["model_state_dict"])
    return ckpt


def train_model(
    data_path: str,
    target_col: str = "bandwidth_mbps",
    save_path: str = "data/checkpoints/gru_model.pt",
    pretrained_path: Optional[str] = None,
    feature_mode: str = "bw_delta",
    scale_mode: Optional[str] = None,
    min_window_scale: float = 0.05,
    loss_fn: str = "smooth_l1",
    residual: bool = True,
    scheduler: str = "cosine",
    min_lr: float = 1e-5,
    lookback: int = 10,
    horizon_steps: int = 10,
    horizon_seconds: int = 5,
    stride: int = 1,
    hidden_size: int = 64,
    num_layers: int = 2,
    dropout: float = 0.1,
    epochs: int = 30,
    batch_size: int = 32,
    lr: float = 1e-3,
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
    train_inst_ids: Optional[Sequence[str]] = None,
    val_inst_ids: Optional[Sequence[str]] = None,
    test_inst_ids: Optional[Sequence[str]] = None,
    device: str = "auto",
    seed: int = 42,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """
    Quy trình huấn luyện / finetune chuẩn hóa mô hình GRUForecaster trên dữ liệu chuỗi thời gian thật.
    Hỗ trợ cả dataset chuỗi đơn lẫn dataset đa đoạn (`all_clean_segments.csv`, `mininet_finetune_segments.csv`),
    chia tập theo `id_time` hoặc theo danh sách `inst_id`, nạp trọng số pretrained để finetune,
    chạy GPU CUDA hoặc CPU, tích hợp Residual Prediction và LR Scheduler (`cosine` / `plateau`).
    """
    mode = validate_feature_mode(feature_mode)
    if epochs < 1 or batch_size < 1 or lr <= 0:
        raise ValueError("[AI Train ERROR] epochs >= 1, batch_size >= 1 và lr > 0.")

    target_device = _resolve_device(device)
    criterion = _build_loss_fn(loss_fn)

    # Principle IV: Đặt seed cố định để tái lập kết quả thực nghiệm
    np.random.seed(seed)
    torch.manual_seed(seed)
    if target_device.type == "cuda":
        torch.cuda.manual_seed_all(seed)

    is_segmented = _is_segmented_csv(data_path)
    if (train_inst_ids is not None or val_inst_ids is not None or test_inst_ids is not None) and not is_segmented:
        raise ValueError(
            "[AI Train ERROR] Chia tập theo inst_id chỉ áp dụng cho dataset đa đoạn có cột inst_id, segment_id, id_time."
        )

    resolved_scale_mode = validate_scale_mode(
        scale_mode if scale_mode is not None else ("window_max" if is_segmented else "zscore")
    )

    test_xy: Optional[Tuple[np.ndarray, np.ndarray]]
    if is_segmented:
        (x_train_raw, y_train_raw), (x_val_raw, y_val_raw), test_xy = load_segmented_splits(
            data_path=data_path,
            target_col=target_col,
            lookback=lookback,
            horizon_steps=horizon_steps,
            feature_mode=mode,
            train_ratio=train_ratio,
            val_ratio=val_ratio,
            stride=stride,
            train_inst_ids=train_inst_ids,
            val_inst_ids=val_inst_ids,
            test_inst_ids=test_inst_ids,
        )
    else:
        series = load_bandwidth_series(data_path=data_path, target_col=target_col)
        train_raw, val_raw, test_raw = split_time_series(series, train_ratio=train_ratio, val_ratio=val_ratio)
        x_train_raw, y_train_raw = create_sliding_windows(train_raw, lookback, horizon_steps, mode, stride=stride)
        x_val_raw, y_val_raw = create_sliding_windows(val_raw, lookback, horizon_steps, mode, stride=stride)
        test_xy = create_sliding_windows(test_raw, lookback, horizon_steps, mode, stride=stride)

    scaler: Union[FeatureScaler, WindowMaxScaler]
    val_scales: Optional[np.ndarray] = None
    test_scales: Optional[np.ndarray] = None
    x_test: Optional[np.ndarray] = None
    x_test_raw: Optional[np.ndarray] = None
    y_test_raw: Optional[np.ndarray] = None

    if resolved_scale_mode == "window_max":
        scaler = WindowMaxScaler(min_window_scale=min_window_scale)
        x_train_raw, y_train_raw, train_scales = scaler.filter_valid_windows(x_train_raw, y_train_raw)
        x_val_raw, y_val_raw, val_scales = scaler.filter_valid_windows(x_val_raw, y_val_raw)

        x_train = scaler.transform_features_batch(x_train_raw, train_scales)
        y_train = scaler.transform_target_batch(y_train_raw, train_scales)
        x_val = scaler.transform_features_batch(x_val_raw, val_scales)
        if test_xy is not None:
            x_test_raw, y_test_raw = test_xy
            x_test_raw, y_test_raw, test_scales = scaler.filter_valid_windows(x_test_raw, y_test_raw)
            x_test = scaler.transform_features_batch(x_test_raw, test_scales)
    else:
        # Fit Z-score scaler duy nhất trên tập train (zero data leakage)
        scaler = FeatureScaler.fit(x_train_raw, y_train_raw)
        x_train = scaler.transform_features(x_train_raw)
        y_train = scaler.transform_target(y_train_raw)
        x_val = scaler.transform_features(x_val_raw)
        if test_xy is not None:
            x_test_raw, y_test_raw = test_xy
            x_test = scaler.transform_features(x_test_raw)

    train_dataset = TensorDataset(torch.from_numpy(x_train), torch.from_numpy(y_train))
    train_loader = DataLoader(
        train_dataset,
        batch_size=min(batch_size, len(train_dataset)),
        shuffle=True,
        pin_memory=(target_device.type == "cuda"),
    )

    input_size = FEATURE_INPUT_SIZES[mode]
    model = GRUForecaster(
        input_size=input_size,
        hidden_size=hidden_size,
        num_layers=num_layers,
        dropout=dropout,
        residual=residual,
    )
    if pretrained_path:
        _load_pretrained_gru_weights(
            pretrained_path=pretrained_path,
            model=model,
            feature_mode=mode,
            scale_mode=resolved_scale_mode,
            residual=residual,
        )
    model = model.to(target_device)

    optimizer = optim.Adam(model.parameters(), lr=lr)
    lr_scheduler = _build_scheduler(optimizer, scheduler_mode=scheduler, epochs=epochs, min_lr=min_lr)

    best_val_rmse = float("inf")
    best_state_dict = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    history: List[Dict[str, Any]] = []

    action_label = f"finetune từ '{pretrained_path}'" if pretrained_path else "train mới"
    test_count = len(x_test) if x_test is not None else 0
    logger.info(
        f"[AI Train] Bắt đầu {action_label} GRU ({mode}, {resolved_scale_mode}, residual={residual}, "
        f"lookback={lookback}, horizon_steps={horizon_steps}, scheduler={scheduler}, loss={loss_fn}) trên {target_device} | "
        f"train={len(x_train):,}, val={len(x_val):,}, test={test_count:,}"
    )

    for epoch in range(1, epochs + 1):
        t0 = time.perf_counter()
        current_lr = float(optimizer.param_groups[0]["lr"])
        model.train()
        epoch_loss = 0.0
        for batch_x, batch_y in train_loader:
            batch_x = batch_x.to(target_device, non_blocking=True)
            batch_y = batch_y.to(target_device, non_blocking=True)
            optimizer.zero_grad()
            preds = model(batch_x)
            loss = criterion(preds, batch_y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            epoch_loss += float(loss.item()) * batch_x.size(0)

        avg_loss = epoch_loss / len(train_dataset)
        val_rmse = _evaluate_model(
            model, x_val, y_val_raw, scaler, device=target_device,
            eval_batch_size=max(batch_size, 4096), scales=val_scales,
        )
        if val_rmse < best_val_rmse:
            best_val_rmse = val_rmse
            best_state_dict = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

        if lr_scheduler is not None:
            if scheduler == "plateau":
                lr_scheduler.step(val_rmse)
            else:
                lr_scheduler.step()

        epoch_sec = time.perf_counter() - t0
        epoch_record = {
            "epoch": epoch,
            "epochs": epochs,
            "lr": current_lr,
            "train_loss": round(avg_loss, 6),
            "val_rmse": round(val_rmse, 4),
            "best_val_rmse": round(best_val_rmse, 4),
            "epoch_sec": round(epoch_sec, 2),
        }
        history.append(epoch_record)

        if progress_callback is not None:
            progress_callback(epoch_record)

        if epoch == 1 or epoch == epochs or epoch % 5 == 0:
            logger.info(
                f"[AI Train] Epoch {epoch}/{epochs} ({epoch_sec:.1f}s) | lr={current_lr:.2e} | "
                f"train_loss={avg_loss:.6f} | val_rmse={val_rmse:.4f} Mbps | best={best_val_rmse:.4f} Mbps"
            )

    model.load_state_dict(best_state_dict)
    model.to(target_device)
    if x_test is not None and y_test_raw is not None:
        test_rmse: Optional[float] = _evaluate_model(
            model, x_test, y_test_raw, scaler, device=target_device,
            eval_batch_size=max(batch_size, 4096), scales=test_scales,
        )
        conf_target_std = float(np.std(y_test_raw))
        confidence_score = compute_confidence_score(test_rmse, conf_target_std)
    else:
        test_rmse = None
        conf_target_std = float(np.std(y_val_raw))
        confidence_score = compute_confidence_score(best_val_rmse, conf_target_std)

    save_dir = os.path.dirname(save_path)
    if save_dir:
        os.makedirs(save_dir, exist_ok=True)

    checkpoint = {
        "model_type": "GRU",
        "model_state_dict": best_state_dict,
        "model_config": {
            "input_size": input_size,
            "hidden_size": hidden_size,
            "num_layers": num_layers,
            "dropout": dropout,
            "residual": bool(residual),
        },
        "data_config": {
            "feature_mode": mode,
            "scale_mode": resolved_scale_mode,
            "loss_fn": loss_fn,
            "scheduler": scheduler,
            "min_lr": float(min_lr),
            "lookback": lookback,
            "horizon_steps": horizon_steps,
            "horizon_seconds": horizon_seconds,
            "stride": stride,
            "target_col": target_col,
            "pretrained_path": pretrained_path,
            "train_inst_ids": list(train_inst_ids) if train_inst_ids is not None else None,
            "val_inst_ids": list(val_inst_ids) if val_inst_ids is not None else None,
            "test_inst_ids": list(test_inst_ids) if test_inst_ids is not None else None,
        },
        "scaler": scaler.to_dict(),
        "metrics": {
            "val_rmse": round(best_val_rmse, 4),
            "test_rmse": round(test_rmse, 4) if test_rmse is not None else None,
            "confidence_score": confidence_score,
            "train_samples": int(len(x_train_raw)),
            "val_samples": int(len(x_val_raw)),
            "test_samples": int(len(x_test_raw)) if x_test_raw is not None else 0,
        },
        "history": history,
    }
    torch.save(checkpoint, save_path)
    rmse_summary = f"test_rmse={test_rmse:.4f} Mbps" if test_rmse is not None else f"best_val_rmse={best_val_rmse:.4f} Mbps"
    logger.info(
        f"[AI Train] Hoàn tất huấn luyện GRU ({mode}, {resolved_scale_mode}, residual={residual}). "
        f"{rmse_summary} | confidence={confidence_score} | Checkpoint: {save_path}"
    )
    return checkpoint


def _split_csv_arg(raw: Optional[str]) -> Optional[List[str]]:
    if not raw:
        return None
    return [item.strip() for item in raw.split(",") if item.strip()]


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train or Finetune GRU Traffic Forecasting Model")
    parser.add_argument("--data-path", required=True, help="Đường dẫn tới dataset (.csv hoặc .npy)")
    parser.add_argument("--target-col", default="bandwidth_mbps", help="Tên cột lưu lượng trong file CSV")
    parser.add_argument("--save-path", default="data/checkpoints/gru_model.pt", help="Đường dẫn lưu checkpoint")
    parser.add_argument("--pretrained-path", default=None, help="Checkpoint GRU pretrained để finetune (tùy chọn)")
    parser.add_argument("--train-inst-ids", default=None, help="Danh sách inst_id cho tập Train (phân tách dấu phẩy)")
    parser.add_argument("--val-inst-ids", default=None, help="Danh sách inst_id cho tập Validation (phân tách dấu phẩy)")
    parser.add_argument("--test-inst-ids", default=None, help="Danh sách inst_id cho tập Test (phân tách dấu phẩy)")
    parser.add_argument(
        "--feature-mode",
        choices=FEATURE_MODES,
        default="bw_delta",
        help="Chế độ đặc trưng đầu vào: 'bw_only' (1 feature) hoặc 'bw_delta' (2 features)",
    )
    parser.add_argument(
        "--scale-mode",
        choices=SCALE_MODES,
        default=None,
        help="Phương pháp chuẩn hóa ('zscore' hoặc 'window_max'; mặc định tự chọn theo dataset)",
    )
    parser.add_argument("--min-window-scale", type=float, default=0.05, help="Ngưỡng max(Mbps) tối thiểu cho window_max")
    parser.add_argument("--loss-fn", choices=LOSS_MODES, default="smooth_l1", help="Hàm loss huấn luyện")
    parser.add_argument("--no-residual", action="store_true", help="Tắt skip-connection Residual Prediction")
    parser.add_argument("--scheduler", choices=SCHEDULER_MODES, default="cosine", help="Learning rate scheduler")
    parser.add_argument("--min-lr", type=float, default=1e-5, help="Learning rate tối thiểu cho scheduler")
    parser.add_argument("--lookback", type=int, default=10, help="Độ dài cửa sổ quan sát quá khứ")
    parser.add_argument("--horizon-steps", type=int, default=10, help="Số bước dự báo tương lai")
    parser.add_argument("--horizon-seconds", type=int, default=5, help="Tầm nhìn dự báo theo giây (metadata)")
    parser.add_argument("--stride", type=int, default=1, help="Bước nhảy khi cắt sliding window")
    parser.add_argument("--hidden-size", type=int, default=64, help="Số hidden units của GRU")
    parser.add_argument("--num-layers", type=int, default=2, help="Số tầng GRU")
    parser.add_argument("--dropout", type=float, default=0.1, help="Tỷ lệ dropout giữa các tầng GRU")
    parser.add_argument("--epochs", type=int, default=30, help="Số epoch huấn luyện")
    parser.add_argument("--batch-size", type=int, default=32, help="Kích thước batch")
    parser.add_argument("--lr", type=float, default=1e-3, help="Learning rate Adam")
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "cpu"), help="Thiết bị huấn luyện")
    parser.add_argument("--seed", type=int, default=42, help="Random seed tái lập kết quả")
    return parser


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    args = _build_arg_parser().parse_args()
    train_model(
        data_path=args.data_path,
        target_col=args.target_col,
        save_path=args.save_path,
        pretrained_path=args.pretrained_path,
        feature_mode=args.feature_mode,
        scale_mode=args.scale_mode,
        min_window_scale=args.min_window_scale,
        loss_fn=args.loss_fn,
        residual=not args.no_residual,
        scheduler=args.scheduler,
        min_lr=args.min_lr,
        lookback=args.lookback,
        horizon_steps=args.horizon_steps,
        horizon_seconds=args.horizon_seconds,
        stride=args.stride,
        hidden_size=args.hidden_size,
        num_layers=args.num_layers,
        dropout=args.dropout,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        train_inst_ids=_split_csv_arg(args.train_inst_ids),
        val_inst_ids=_split_csv_arg(args.val_inst_ids),
        test_inst_ids=_split_csv_arg(args.test_inst_ids),
        device=args.device,
        seed=args.seed,
    )
