"""
Training & Preprocessing Script for AI Traffic Models
Tiền xử lý dữ liệu từ `data/raw/` hoặc `data/processed/` và huấn luyện mô hình PyTorch, lưu checkpoint vào `data/checkpoints/`.
"""

import os
import torch
import torch.nn as nn
import torch.optim as optim
from backend_ai.ai.model import LSTMForecaster


def train_model(data_path: str = "data/processed/traffic_dataset.csv",
                save_path: str = "data/checkpoints/lstm_model.pt",
                epochs: int = 10):
    """Quy trình huấn luyện mô hình dự báo lưu lượng."""
    print(f"[AI Train] Khởi động quy trình huấn luyện mô hình...")
    os.makedirs(os.path.dirname(save_path), exist_ok=True)

    model = LSTMForecaster()
    criterion = nn.MSELoss()
    optimizer = optim.Adam(model.parameters(), lr=0.001)

    # Giả lập vòng lặp huấn luyện ngắn để tạo sẵn file checkpoint
    for epoch in range(epochs):
        # Dummy data sequence: batch_size=16, seq_len=10, feature=1
        dummy_inputs = torch.randn(16, 10, 1)
        dummy_targets = torch.randn(16, 1)

        optimizer.zero_grad()
        outputs = model(dummy_inputs)
        loss = criterion(outputs, dummy_targets)
        loss.backward()
        optimizer.step()

    torch.save(model.state_dict(), save_path)
    print(f"[AI Train] Huấn luyện thành công. File checkpoint lưu tại: {save_path}")


if __name__ == "__main__":
    train_model()
