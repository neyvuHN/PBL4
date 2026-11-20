"""
Training & Preprocessing Script for GRU Traffic Models
Cung cấp Dataset Loader và quy trình huấn luyện cho mô hình GRUForecaster.
Sẵn sàng để người dùng thực thi huấn luyện trên tập dữ liệu thực tế (traffic_dataset.csv hoặc pre-train dataset).
"""

import os
import sys
import json
from typing import Tuple, List, Optional
import numpy as np
import pandas as pd

try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    from torch.utils.data import Dataset, DataLoader
    TORCH_AVAILABLE = True
except ImportError:
    torch = None
    nn = object
    optim = None
    Dataset = object
    DataLoader = object
    TORCH_AVAILABLE = False

from backend_ai.ai.model import GRUForecaster


class NetworkTrafficDataset(Dataset):
    """
    Dataset chuỗi thời gian nạp từ tệp CSV lưu lượng mạng.
    Tạo các cửa sổ trượt (Sliding Windows) với:
    - lookback: số bước thời gian quan sát quá khứ (ví dụ K=10 bước)
    - horizon: khoảng cách dự báo tương lai (ví dụ H=5 bước cho T+5s)
    """

    def __init__(
        self,
        csv_path: str,
        target_column: str = "throughput_mbps",
        lookback: int = 10,
        horizon: int = 5,
        min_val: Optional[float] = None,
        max_val: Optional[float] = None
    ):
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"[Dataset Error] Không tìm thấy tệp dữ liệu: {csv_path}")

        df = pd.read_csv(csv_path)
        if target_column not in df.columns:
            raise KeyError(f"[Dataset Error] Cột '{target_column}' không tồn tại trong tệp {csv_path}. Các cột hiện có: {list(df.columns)}")

        raw_series = df[target_column].values.astype(np.float32)

        # Chuẩn hóa Min-Max Scaling [0, 1]
        self.min_val = float(raw_series.min()) if min_val is None else min_val
        self.max_val = float(raw_series.max()) if max_val is None else max_val
        denom = max(1e-6, self.max_val - self.min_val)
        norm_series = (raw_series - self.min_val) / denom

        X, y = [], []
        # Cửa sổ: [t-lookback : t] -> dự báo nhãn tại t + horizon - 1
        for i in range(len(norm_series) - lookback - horizon + 1):
            X.append(norm_series[i : i + lookback])
            y.append(norm_series[i + lookback + horizon - 1])

        self.X = torch.tensor(np.array(X), dtype=torch.float32).unsqueeze(-1)  # (N, lookback, 1)
        self.y = torch.tensor(np.array(y), dtype=torch.float32).unsqueeze(-1)  # (N, 1)

    def __len__(self) -> int:
        return len(self.X)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        return self.X[idx], self.y[idx]


def train_gru_model(
    data_path: str = "data/processed/traffic_dataset.csv",
    save_path: str = "data/checkpoints/gru_model.pt",
    scaler_save_path: str = "data/checkpoints/scaler_params.json",
    epochs: int = 30,
    batch_size: int = 16,
    lr: float = 0.002,
    hidden_size: int = 64,
    num_layers: int = 2,
    lookback: int = 10,
    horizon: int = 5
):
    """
    Khuôn mẫu huấn luyện mô hình GRUForecaster trên dữ liệu thực nghiệm.
    Người dùng có thể gọi hàm này hoặc chạy CLI: python -m backend_ai.ai.train
    """
    if not TORCH_AVAILABLE:
        print("[AI Train ERROR] PyTorch chưa được cài đặt trong môi trường hiện tại.")
        return

    print(f"[AI Train] Khởi động quy trình huấn luyện GRU...")
    print(f"  * Dữ liệu: {data_path}")
    print(f"  * Tham số: lookback={lookback}s, horizon={horizon}s, hidden_size={hidden_size}, layers={num_layers}")

    dataset = NetworkTrafficDataset(
        csv_path=data_path,
        lookback=lookback,
        horizon=horizon
    )

    if len(dataset) == 0:
        print(f"[AI Train ERROR] Tập dữ liệu quá ngắn (số mẫu < lookback + horizon). Hủy huấn luyện.")
        return

    dataloader = DataLoader(dataset, batch_size=batch_size, shuffle=True)

    model = GRUForecaster(
        input_size=1,
        hidden_size=hidden_size,
        num_layers=num_layers,
        dropout=0.1 if num_layers > 1 else 0.0
    )
    criterion = nn.MSELoss()
    optimizer = optim.Adam(model.parameters(), lr=lr)

    model.train()
    for epoch in range(1, epochs + 1):
        total_loss = 0.0
        for batch_x, batch_y in dataloader:
            optimizer.zero_grad()
            preds = model(batch_x)
            loss = criterion(preds, batch_y)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * len(batch_x)

        avg_loss = total_loss / len(dataset)
        if epoch % 5 == 0 or epoch == epochs:
            print(f"  [Epoch {epoch:02d}/{epochs:02d}] Train MSE Loss: {avg_loss:.6f}")

    # Lưu checkpoint mô hình
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    torch.save(model.state_dict(), save_path)
    print(f"[AI Train] ✅ Huấn luyện hoàn tất! File checkpoint đã lưu tại: {save_path}")

    # Lưu tham số scaler để suy luận thời gian thực
    os.makedirs(os.path.dirname(scaler_save_path), exist_ok=True)
    with open(scaler_save_path, "w", encoding="utf-8") as f:
        json.dump({"min_val": dataset.min_val, "max_val": dataset.max_val}, f, indent=2)
    print(f"[AI Train] ✅ Đã lưu tham số scaler tại: {scaler_save_path}")


if __name__ == "__main__":
    train_gru_model()
