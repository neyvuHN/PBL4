"""
PyTorch Deep Learning Model (GRU Forecaster)
Định nghĩa kiến trúc mạng thần kinh GRU dự báo chuỗi thời gian lưu lượng mạng.
"""

import torch
import torch.nn as nn


class GRUForecaster(nn.Module):
    """Mô hình GRU đa tầng dự báo băng thông lưu lượng T + horizon."""

    def __init__(
        self,
        input_size: int = 1,
        hidden_size: int = 64,
        num_layers: int = 2,
        dropout: float = 0.1,
        residual: bool = False,
    ):
        super(GRUForecaster, self).__init__()
        if input_size < 1:
            raise ValueError(f"input_size phải >= 1, nhận {input_size}")
        if hidden_size < 1:
            raise ValueError(f"hidden_size phải >= 1, nhận {hidden_size}")
        if num_layers < 1:
            raise ValueError(f"num_layers phải >= 1, nhận {num_layers}")
        if not (0.0 <= dropout < 1.0):
            raise ValueError(f"dropout phải nằm trong [0.0, 1.0), nhận {dropout}")

        self.input_size = input_size
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout if num_layers > 1 else 0.0
        self.residual = bool(residual)

        self.gru = nn.GRU(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=self.dropout,
        )
        self.fc = nn.Linear(hidden_size, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.gru(x)
        pred = self.fc(out[:, -1, :])
        if self.residual:
            # Skip-connection: cộng phần dư dự báo vào bandwidth đã chuẩn hóa ở bước cuối cùng
            return x[:, -1, 0:1] + pred
        return pred
