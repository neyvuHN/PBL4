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
from typing import List

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception as e:
        sys.stderr.write(f"[Terminal Init Warning] Không thể cấu hình stdout UTF-8: {e}\n")

from backend_ai.ai.model import LSTMForecaster


class TrafficPredictor:
    """Class quản lý dự đoán lưu lượng mạng thời gian thực."""

    def __init__(self, checkpoint_path: str = "data/checkpoints/lstm_model.pt"):
        self.checkpoint_path = checkpoint_path
        self.model = LSTMForecaster()
        self.model.eval()
        self.has_checkpoint = False
        self._load_weights()

    def _load_weights(self):
        """Nạp trọng số mô hình từ checkpoint nếu tồn tại."""
        if TORCH_AVAILABLE and os.path.exists(self.checkpoint_path):
            try:
                self.model.load_state_dict(torch.load(self.checkpoint_path))
                self.has_checkpoint = True
                print(f"[AI Predictor] Loaded checkpoint from {self.checkpoint_path}")
            except Exception as e:
                print(f"[AI Predictor] Error loading checkpoint: {e}. Using heuristic mode.")
        else:
            print(f"[AI Predictor] Checkpoint not found or PyTorch unavailable, running in Heuristic mode.")

    def predict(self, recent_sequence: List[float]) -> float:
        """Thực hiện suy luận (Inference) từ chuỗi băng thông gần nhất."""
        if not recent_sequence:
            return 0.0

        last_bw = recent_sequence[-1]

        if self.has_checkpoint:
            try:
                seq_tensor = torch.tensor(recent_sequence, dtype=torch.float32).unsqueeze(0).unsqueeze(-1)
                with torch.no_grad():
                    pred = self.model(seq_tensor).item()
                    return max(0.0, round(float(pred), 1))
            except Exception as e:
                print(f"[AI Predictor ERROR] Suy luận PyTorch thất bại: {e} (sequence_len={len(recent_sequence)}). Chuyển sang fallback heuristic.")

        # Heuristic Predictor (Moving Average + Trend Growth)
        if len(recent_sequence) >= 2:
            trend = (recent_sequence[-1] - recent_sequence[0]) / len(recent_sequence)
        else:
            trend = 0.0

        predicted = last_bw + (trend * 1.5) + (2.5 if last_bw > 5.0 else 0.5)
        return max(0.0, round(predicted, 1))


# Singleton predictor instance
predictor_instance = TrafficPredictor()
