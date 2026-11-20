import os
import sys

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError as e:
    # WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency for lightweight execution without PyTorch
    torch = None
    TORCH_AVAILABLE = False
    sys.stderr.write(f"[AI Predictor Info] PyTorch không có sẵn trong môi trường ({e}). Hệ thống khởi động ở chế độ Heuristic.\n")
from typing import List, Optional

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception as e:
        sys.stderr.write(f"[Terminal Init Warning] Không thể cấu hình stdout UTF-8: {e}\n")

import json
import numpy as np

from backend_ai.ai.model import GRUForecaster


class TrafficPredictor:
    """Class quản lý dự đoán lưu lượng mạng thời gian thực sử dụng GRU."""

    def __init__(
        self,
        checkpoint_path: str = "data/checkpoints/gru_model.pt",
        scaler_path: str = "data/checkpoints/scaler_params.json"
    ):
        self.checkpoint_path = checkpoint_path
        self.scaler_path = scaler_path
        self.model = GRUForecaster()
        self.model.eval()
        self.has_checkpoint = False
        self.scaler_min: Optional[float] = None
        self.scaler_max: Optional[float] = None
        self._load_weights()

    def _load_weights(self):
        """Nạp trọng số mô hình GRU và tham số chuẩn hóa nếu tồn tại."""
        if self.checkpoint_path and TORCH_AVAILABLE and os.path.exists(self.checkpoint_path) and self.model is not None:
            try:
                state_dict = torch.load(self.checkpoint_path, map_location=torch.device('cpu'))
                self.model.load_state_dict(state_dict)
                self.model.eval()
                self.has_checkpoint = True
                print(f"[AI Predictor] Nạp thành công trọng số GRU từ: {self.checkpoint_path}")
            except Exception as e:
                print(f"[AI Predictor ERROR] Lỗi nạp checkpoint GRU: {e}. Chuyển sang chế độ Heuristic.")
        else:
            print(f"[AI Predictor Info] Checkpoint GRU chưa tồn tại ({self.checkpoint_path}). Hệ thống hoạt động ở chế độ Heuristic.")

        if os.path.exists(self.scaler_path):
            try:
                with open(self.scaler_path, "r", encoding="utf-8") as f:
                    params = json.load(f)
                    self.scaler_min = float(params.get("min_val", 0.0))
                    self.scaler_max = float(params.get("max_val", 100.0))
                print(f"[AI Predictor] Nạp tham số scaler: min={self.scaler_min}, max={self.scaler_max}")
            except Exception as e:
                print(f"[AI Predictor Warning] Không thể nạp scaler params: {e}")

    def predict(self, recent_sequence: List[float]) -> float:
        """Thực hiện suy luận (Inference) từ chuỗi băng thông gần nhất."""
        if not recent_sequence:
            return 0.0

        last_bw = recent_sequence[-1]

        # 1. Suy luận qua mô hình học sâu GRU (nếu đã có checkpoint được nạp)
        if self.has_checkpoint and self.model is not None and TORCH_AVAILABLE:
            try:
                raw_arr = np.array(recent_sequence, dtype=np.float32)
                if self.scaler_min is not None and self.scaler_max is not None:
                    denom = max(1e-6, self.scaler_max - self.scaler_min)
                    norm_arr = (raw_arr - self.scaler_min) / denom
                else:
                    norm_arr = raw_arr

                # Kích thước đầu vào chuẩn cho GRU: (batch_size=1, seq_len, input_size=1)
                seq_tensor = torch.tensor(norm_arr, dtype=torch.float32).unsqueeze(0).unsqueeze(-1)
                with torch.no_grad():
                    pred_norm = self.model(seq_tensor).item()

                if self.scaler_min is not None and self.scaler_max is not None:
                    pred = pred_norm * (self.scaler_max - self.scaler_min) + self.scaler_min
                else:
                    pred = pred_norm

                return max(0.0, round(float(pred), 1))
            except Exception as e:
                print(f"[AI Predictor ERROR] Suy luận GRU thất bại: {e} (sequence_len={len(recent_sequence)}). Chuyển sang fallback heuristic.")

        # 2. Heuristic Predictor (Ngoại suy xu hướng tuyến tính thuần toán học cho T+5s)
        if len(recent_sequence) >= 2:
            trend = (recent_sequence[-1] - recent_sequence[0]) / max(1, len(recent_sequence) - 1)
        else:
            trend = 0.0

        predicted = last_bw + (trend * 5.0)
        return max(0.0, round(predicted, 1))


# Singleton predictor instance
predictor_instance = TrafficPredictor()
