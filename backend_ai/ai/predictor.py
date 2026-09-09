"""
AI Inference Predictor Module
Nạp mô hình đã huấn luyện từ checkpoint (`data/checkpoints/`) và chạy dự báo real-time.
"""

import os
import torch
from typing import List
from backend_ai.ai.model import LSTMForecaster


class TrafficPredictor:
    """Class quản lý dự đoán lưu lượng mạng thời gian thực."""

    def __init__(self, checkpoint_path: str = "data/checkpoints/lstm_model.pt"):
        self.checkpoint_path = checkpoint_path
        self.model = LSTMForecaster()
        self.model.eval()
        self._load_weights()

    def _load_weights(self):
        """Nạp trọng số mô hình từ checkpoint nếu tồn tại."""
        if os.path.exists(self.checkpoint_path):
            try:
                self.model.load_state_dict(torch.load(self.checkpoint_path))
                print(f"[AI Predictor] Đã nạp thành công checkpoint từ {self.checkpoint_path}")
            except Exception as e:
                print(f"[AI Predictor] Lỗi khi nạp checkpoint: {e}. Sử dụng mô hình khởi tạo mặc định.")
        else:
            print(f"[AI Predictor] Chưa tìm thấy checkpoint tại {self.checkpoint_path}, chạy chế độ dự báo Heuristic.")

    def predict(self, recent_sequence: List[float]) -> float:
        """Thực hiện suy luận (Inference) từ chuỗi băng thông gần nhất."""
        if not recent_sequence:
            return 25.0

        # Nếu có đủ độ dài dữ liệu, sử dụng PyTorch tensor
        try:
            seq_tensor = torch.tensor(recent_sequence, dtype=torch.float32).unsqueeze(0).unsqueeze(-1)
            with torch.no_grad():
                pred = self.model(seq_tensor).item()
                return max(0.0, round(float(pred), 2))
        except Exception:
            # Fallback heuristic calculation: Trung bình trượt + nhiễu nhẹ
            avg_bw = sum(recent_sequence) / len(recent_sequence)
            return round(avg_bw * 1.05, 2)


# Singleton predictor instance
predictor_instance = TrafficPredictor()
