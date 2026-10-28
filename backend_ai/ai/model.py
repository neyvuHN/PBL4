"""
PyTorch Deep Learning Models (LSTM / GRU / XGBoost)
Định nghĩa kiến trúc mạng thần kinh dự báo chuỗi thời gian lưu lượng mạng.
"""

try:
    import torch
    import torch.nn as nn
    TORCH_AVAILABLE = True
except ImportError:
    torch = None
    nn = object
    TORCH_AVAILABLE = False


if TORCH_AVAILABLE:
    class LSTMForecaster(nn.Module):
        """Mô hình LSTM đa tầng dự đoán băng thông lưu lượng T + horizon."""

        def __init__(self, input_size: int = 1, hidden_size: int = 64, num_layers: int = 2):
            super(LSTMForecaster, self).__init__()
            self.lstm = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True)
            self.fc = nn.Linear(hidden_size, 1)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out, _ = self.lstm(x)
            return self.fc(out[:, -1, :])

    class GRUForecaster(nn.Module):
        """Mô hình GRU dự báo băng thông tức thời."""

        def __init__(self, input_size: int = 1, hidden_size: int = 64, num_layers: int = 2):
            super(GRUForecaster, self).__init__()
            self.gru = nn.GRU(input_size, hidden_size, num_layers, batch_first=True)
            self.fc = nn.Linear(hidden_size, 1)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out, _ = self.gru(x)
            return self.fc(out[:, -1, :])
else:
    class LSTMForecaster:
        """Fallback stub khi môi trường chưa cài PyTorch."""
        def __init__(self, *args, **kwargs):
            pass

        def eval(self):
            pass

        def load_state_dict(self, state_dict):
            pass

    class GRUForecaster:
        """Fallback stub khi môi trường chưa cài PyTorch."""
        def __init__(self, *args, **kwargs):
            pass

        def eval(self):
            pass
