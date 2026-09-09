"""
PyTorch LSTM Forecaster Model
Mô hình học sâu dự báo chuỗi thời gian lưu lượng mạng (Khối 2).
"""

import torch
import torch.nn as nn


class LSTMForecaster(nn.Module):
    """Mô hình LSTM đa tầng dự đoán băng thông T + horizon."""

    def __init__(self, input_size: int = 1, hidden_size: int = 64, num_layers: int = 2):
        super(LSTMForecaster, self).__init__()
        self.lstm = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True)
        self.fc = nn.Linear(hidden_size, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.lstm(x)
        return self.fc(out[:, -1, :])
