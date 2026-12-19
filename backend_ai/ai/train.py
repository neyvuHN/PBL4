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
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset

from backend_ai.ai.features import (
    FEATURE_INPUT_SIZES,
    FEATURE_MODES,
    FeatureScaler,
    extract_feature_matrix,
    validate_feature_mode,
)
from backend_ai.ai.model import GRUForecaster

logger = logging.getLogger("backend_ai.ai.train")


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
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Tạo cặp dữ liệu cửa sổ trượt (X, y) từ chuỗi băng thông 1D.
    X[i] chứa `lookback` bước kết thúc tại t; y[i] là giá trị tại t + horizon_steps.
    """
    mode = validate_feature_mode(feature_mode)
    if lookback < 1 or horizon_steps < 1:
        raise ValueError(
            f"[AI Train ERROR] lookback ({lookback}) và horizon_steps ({horizon_steps}) phải >= 1."
        )

    min_len = lookback + horizon_steps
    if len(series) < min_len:
        raise ValueError(
            f"[AI Train ERROR] Độ dài chuỗi ({len(series)}) nhỏ hơn ngưỡng tối thiểu "
            f"lookback + horizon_steps = {min_len}."
        )

    num_samples = len(series) - lookback - horizon_steps + 1
    x_list = []
    y_list = []

    for idx in range(num_samples):
        window = series[idx : idx + lookback]
        target = series[idx + lookback + horizon_steps - 1]
        feat_mat = extract_feature_matrix(window, mode)
        x_list.append(feat_mat)
        y_list.append([float(target)])

    return np.asarray(x_list, dtype=np.float32), np.asarray(y_list, dtype=np.float32)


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
    scaler: FeatureScaler,
) -> float:
    """Đánh giá RMSE (đơn vị Mbps thực tế) trên tập dữ liệu."""
    model.eval()
    with torch.no_grad():
        x_tensor = torch.from_numpy(x_scaled)
        pred_scaled = model(x_tensor).cpu().numpy()
    pred_mbps = scaler.inverse_transform_target(pred_scaled)
    return compute_rmse(y_raw, pred_mbps)


def train_model(
    data_path: str,
    target_col: str = "bandwidth_mbps",
    save_path: str = "data/checkpoints/gru_model.pt",
    feature_mode: str = "bw_delta",
    lookback: int = 10,
    horizon_steps: int = 10,
    horizon_seconds: int = 5,
    hidden_size: int = 64,
    num_layers: int = 2,
    dropout: float = 0.1,
    epochs: int = 30,
    batch_size: int = 32,
    lr: float = 1e-3,
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Quy trình huấn luyện chuẩn hóa mô hình GRUForecaster trên dữ liệu chuỗi thời gian thật.
    Trả về dictionary metadata & metrics huấn luyện và lưu checkpoint bundle ra đĩa.
    """
    mode = validate_feature_mode(feature_mode)
    if epochs < 1 or batch_size < 1 or lr <= 0:
        raise ValueError("[AI Train ERROR] epochs >= 1, batch_size >= 1 và lr > 0.")

    # Principle IV: Đặt seed cố định để tái lập kết quả thực nghiệm
    np.random.seed(seed)
    torch.manual_seed(seed)

    series = load_bandwidth_series(data_path=data_path, target_col=target_col)
    train_raw, val_raw, test_raw = split_time_series(series, train_ratio=train_ratio, val_ratio=val_ratio)

    x_train_raw, y_train_raw = create_sliding_windows(train_raw, lookback, horizon_steps, mode)
    x_val_raw, y_val_raw = create_sliding_windows(val_raw, lookback, horizon_steps, mode)
    x_test_raw, y_test_raw = create_sliding_windows(test_raw, lookback, horizon_steps, mode)

    # Fit scaler duy nhất trên tập train (zero data leakage)
    scaler = FeatureScaler.fit(x_train_raw, y_train_raw)
    x_train = scaler.transform_features(x_train_raw)
    y_train = scaler.transform_target(y_train_raw)
    x_val = scaler.transform_features(x_val_raw)
    x_test = scaler.transform_features(x_test_raw)

    train_dataset = TensorDataset(torch.from_numpy(x_train), torch.from_numpy(y_train))
    train_loader = DataLoader(train_dataset, batch_size=min(batch_size, len(train_dataset)), shuffle=True)

    input_size = FEATURE_INPUT_SIZES[mode]
    model = GRUForecaster(
        input_size=input_size,
        hidden_size=hidden_size,
        num_layers=num_layers,
        dropout=dropout,
    )
    criterion = nn.MSELoss()
    optimizer = optim.Adam(model.parameters(), lr=lr)

    best_val_rmse = float("inf")
    best_state_dict = copy.deepcopy(model.state_dict())

    for epoch in range(1, epochs + 1):
        model.train()
        epoch_loss = 0.0
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad()
            preds = model(batch_x)
            loss = criterion(preds, batch_y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            epoch_loss += float(loss.item()) * batch_x.size(0)

        val_rmse = _evaluate_model(model, x_val, y_val_raw, scaler)
        if val_rmse < best_val_rmse:
            best_val_rmse = val_rmse
            best_state_dict = copy.deepcopy(model.state_dict())

        if epoch == 1 or epoch == epochs or epoch % 10 == 0:
            avg_loss = epoch_loss / len(train_dataset)
            logger.info(
                f"[AI Train] Epoch {epoch}/{epochs} | train_loss={avg_loss:.6f} | "
                f"val_rmse={val_rmse:.4f} Mbps | best_val_rmse={best_val_rmse:.4f} Mbps"
            )

    model.load_state_dict(best_state_dict)
    test_rmse = _evaluate_model(model, x_test, y_test_raw, scaler)
    test_std = float(np.std(y_test_raw))
    confidence_score = compute_confidence_score(test_rmse, test_std)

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
        },
        "data_config": {
            "feature_mode": mode,
            "lookback": lookback,
            "horizon_steps": horizon_steps,
            "horizon_seconds": horizon_seconds,
            "target_col": target_col,
        },
        "scaler": scaler.to_dict(),
        "metrics": {
            "val_rmse": round(best_val_rmse, 4),
            "test_rmse": round(test_rmse, 4),
            "confidence_score": confidence_score,
            "train_samples": int(len(x_train_raw)),
            "val_samples": int(len(x_val_raw)),
            "test_samples": int(len(x_test_raw)),
        },
    }
    torch.save(checkpoint, save_path)
    logger.info(
        f"[AI Train] Hoàn tất huấn luyện GRU ({mode}). "
        f"test_rmse={test_rmse:.4f} Mbps | confidence={confidence_score} | Checkpoint: {save_path}"
    )
    return checkpoint


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train GRU Traffic Forecasting Model")
    parser.add_argument("--data-path", required=True, help="Đường dẫn tới dataset (.csv hoặc .npy)")
    parser.add_argument("--target-col", default="bandwidth_mbps", help="Tên cột lưu lượng trong file CSV")
    parser.add_argument("--save-path", default="data/checkpoints/gru_model.pt", help="Đường dẫn lưu checkpoint")
    parser.add_argument(
        "--feature-mode",
        choices=FEATURE_MODES,
        default="bw_delta",
        help="Chế độ đặc trưng đầu vào: 'bw_only' (1 feature) hoặc 'bw_delta' (2 features)",
    )
    parser.add_argument("--lookback", type=int, default=10, help="Độ dài cửa sổ quan sát quá khứ")
    parser.add_argument("--horizon-steps", type=int, default=10, help="Số bước dự báo tương lai")
    parser.add_argument("--horizon-seconds", type=int, default=5, help="Tầm nhìn dự báo theo giây (metadata)")
    parser.add_argument("--hidden-size", type=int, default=64, help="Số hidden units của GRU")
    parser.add_argument("--num-layers", type=int, default=2, help="Số tầng GRU")
    parser.add_argument("--dropout", type=float, default=0.1, help="Tỷ lệ dropout giữa các tầng GRU")
    parser.add_argument("--epochs", type=int, default=30, help="Số epoch huấn luyện")
    parser.add_argument("--batch-size", type=int, default=32, help="Kích thước batch")
    parser.add_argument("--lr", type=float, default=1e-3, help="Learning rate Adam")
    parser.add_argument("--seed", type=int, default=42, help="Random seed tái lập kết quả")
    return parser


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    args = _build_arg_parser().parse_args()
    train_model(
        data_path=args.data_path,
        target_col=args.target_col,
        save_path=args.save_path,
        feature_mode=args.feature_mode,
        lookback=args.lookback,
        horizon_steps=args.horizon_steps,
        horizon_seconds=args.horizon_seconds,
        hidden_size=args.hidden_size,
        num_layers=args.num_layers,
        dropout=args.dropout,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        seed=args.seed,
    )
