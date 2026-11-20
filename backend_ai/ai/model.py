"""
PyTorch Deep Learning Models (GRU Time-Series Forecaster)
Định nghĩa kiến trúc mạng Gated Recurrent Unit (GRU) dự báo chuỗi thời gian lưu lượng mạng.
"""

import sys

try:
    import torch
    import torch.nn as nn
    TORCH_AVAILABLE = True
except ImportError as e:
    # WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency for lightweight execution without PyTorch
    torch = None
    nn = object
    TORCH_AVAILABLE = False
    sys.stderr.write(f"[AI Model Info] PyTorch không có sẵn trong môi trường ({e}). Model AI tắt, chuyển sang Heuristic.\n")


if TORCH_AVAILABLE:
    class GRUForecaster(nn.Module):
        """
        Mô hình GRU đa tầng (Stacked GRU) dự báo băng thông mạng tại thời điểm tương lai (T + Horizon).
        
        Kích thước tensor:
        - Input x:  (batch_size, seq_len, input_size) - ví dụ (B, 10, 1)
        - Output y: (batch_size, 1) - giá trị băng thông dự báo (Mbps)
        """

        def __init__(
            self,
            input_size: int = 1,
            hidden_size: int = 64,
            num_layers: int = 2,
            dropout: float = 0.1
        ):
            super(GRUForecaster, self).__init__()
            self.input_size = input_size
            self.hidden_size = hidden_size
            self.num_layers = num_layers

            self.gru = nn.GRU(
                input_size=input_size,
                hidden_size=hidden_size,
                num_layers=num_layers,
                batch_first=True,
                dropout=dropout if num_layers > 1 else 0.0
            )
            self.fc = nn.Linear(hidden_size, 1)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            out, _ = self.gru(x)
            # Lấy vector đặc trưng tại bước thời gian cuối cùng của sequence: out[:, -1, :]
            return self.fc(out[:, -1, :])
else:
    class GRUForecaster:
        """Fallback stub khi môi trường chưa cài PyTorch."""
        def __init__(self, *args, **kwargs):
            pass

        def eval(self):
            return self

        def load_state_dict(self, state_dict):
            pass

        def __call__(self, *args, **kwargs):
            return None
