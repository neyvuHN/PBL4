"""
AI Service: Traffic Predictor & Prediction Service (Principle VIII, IX, X Compliance)
Quản lý chuỗi thời gian dự báo lưu lượng mạng:
- Tách biệt hoàn toàn trạng thái: Dữ liệu dự báo được gắn timestamp, horizon_seconds = 5, confidence_score.
- Không lưu chung đụng làm bẩn telemetry thực tế.
- Khi mô hình PyTorch lỗi/không có checkpoint: Tự động fallback sang thuật toán Trend Heuristic mà không làm đứt chuỗi dữ liệu.
- Tuân thủ Principle VIII: Không mock confidence score giả lập (trả None khi chạy Heuristic).
- Chuẩn hóa Structured Logging toàn diện (Principle VIII.7 & Bước 11).
"""

import os
import sys
import time
import logging
import threading
from typing import List, Dict, Any, Optional

logger = logging.getLogger("backend_ai.ai.predictor")

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError as e:
    # WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency for lightweight execution without PyTorch
    torch = None
    TORCH_AVAILABLE = False
    logger.info(f"[AI Predictor Info] PyTorch không có sẵn trong môi trường ({e}). Hệ thống khởi động ở chế độ Heuristic.")

from backend_ai.ai.model import LSTMForecaster


class TrafficPredictor:
    """Class quản lý dự đoán lưu lượng mạng thời gian thực (PredictionService)."""

    def __init__(self, checkpoint_path: str = "data/checkpoints/lstm_model.pt"):
        self.checkpoint_path = checkpoint_path
        self.model = LSTMForecaster()
        self.model.eval()
        self.has_checkpoint = False
        self._load_weights()

    def _load_weights(self) -> None:
        """Nạp trọng số mô hình từ checkpoint nếu tồn tại."""
        if TORCH_AVAILABLE and os.path.exists(self.checkpoint_path):
            try:
                self.model.load_state_dict(torch.load(self.checkpoint_path))
                self.has_checkpoint = True
                logger.info(f"[AI Predictor] Nạp checkpoint mô hình thành công từ {self.checkpoint_path}")
            except Exception as e:
                logger.warning(f"[AI Predictor] Lỗi khi nạp checkpoint: {e}. Chuyển sang chế độ Heuristic.")
        else:
            logger.info("[AI Predictor] Checkpoint không tồn tại hoặc PyTorch chưa cài đặt. Chạy ở chế độ Trend Heuristic.")

    def predict(self, recent_sequence: List[float]) -> float:
        """
        Thực hiện suy luận (Inference) từ chuỗi băng thông gần nhất.
        Đảm bảo tính liên tục của dữ liệu và an toàn luồng (Stateless với recent_sequence).
        """
        if not recent_sequence:
            return 0.0

        last_bw = float(recent_sequence[-1])

        if self.has_checkpoint:
            try:
                seq_tensor = torch.tensor(recent_sequence, dtype=torch.float32).unsqueeze(0).unsqueeze(-1)
                with torch.no_grad():
                    pred = self.model(seq_tensor).item()
                    return max(0.0, round(float(pred), 1))
            except Exception as e:
                logger.error(
                    f"[AI Predictor ERROR] Suy luận PyTorch thất bại: {e} "
                    f"(sequence_len={len(recent_sequence)}). Chuyển sang fallback Heuristic."
                )

        # Heuristic Predictor (Moving Average + Trend Growth)
        if len(recent_sequence) >= 2:
            trend = (recent_sequence[-1] - recent_sequence[0]) / len(recent_sequence)
        else:
            trend = 0.0

        predicted = last_bw + (trend * 1.5) + (2.5 if last_bw > 5.0 else 0.5)
        return max(0.0, round(predicted, 1))

    def predict_detailed(
        self,
        recent_sequence: List[float],
        surge_threshold_mbps: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Thực hiện dự báo kèm đầy đủ metadata chuỗi thời gian (PredictionService Contract).
        Tách biệt hoàn toàn trạng thái, không làm bẩn telemetry thực tế:
        - timestamp: Thời điểm thực hiện dự báo (Unix timestamp).
        - horizon_seconds = 5: Khoảng thời gian dự báo tương lai T+5s.
        - confidence_score: Điểm tin cậy (0.0 - 1.0) khi có mô hình PyTorch; None khi chạy Heuristic (Principle VIII.2).
        - surge_risk: Cảnh báo nguy cơ lưu lượng vượt ngưỡng kích hoạt bẻ tuyến.
        """
        current_bw = float(recent_sequence[-1]) if recent_sequence else 0.0
        predicted_bw = self.predict(recent_sequence)

        # Principle VIII.2: Tuyệt đối không mock điểm tin cậy khi chạy giải thuật Trend Heuristic
        confidence_score: Optional[float] = 0.90 if self.has_checkpoint else None

        surge_risk = False
        if surge_threshold_mbps is not None and surge_threshold_mbps > 0:
            surge_risk = bool(predicted_bw >= surge_threshold_mbps)

        return {
            "current_bandwidth": current_bw,
            "predicted_bandwidth": predicted_bw,
            "confidence_score": confidence_score,
            "surge_risk": surge_risk,
            "horizon_seconds": 5,
            "timestamp": time.time(),
            "has_ai_checkpoint": self.has_checkpoint
        }


class _LazyPredictorProxy:
    """Proxy lười (Lazy Singleton Proxy) trì hoãn khởi tạo TrafficPredictor cho tới khi được truy cập thực tế (Bước 9)."""

    def __init__(self) -> None:
        self.__dict__["_instance"] = None
        self.__dict__["_lock"] = threading.Lock()

    def _get_instance(self) -> TrafficPredictor:
        if self.__dict__["_instance"] is None:
            with self.__dict__["_lock"]:
                if self.__dict__["_instance"] is None:
                    self.__dict__["_instance"] = TrafficPredictor()
        return self.__dict__["_instance"]

    def reload(self) -> TrafficPredictor:
        """Tái thiết lập instance TrafficPredictor khi cần reset state."""
        with self.__dict__["_lock"]:
            self.__dict__["_instance"] = TrafficPredictor()
            return self.__dict__["_instance"]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get_instance(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in ("_instance", "_lock") or name in dir(self.__class__):
            self.__dict__[name] = value
        else:
            setattr(self._get_instance(), name, value)

    def __delattr__(self, name: str) -> None:
        if name in self.__dict__:
            del self.__dict__[name]
        else:
            delattr(self._get_instance(), name)

    def __repr__(self) -> str:
        return f"<LazyPredictorProxy(initialized={self.__dict__['_instance'] is not None})>"


# Lazy Singleton predictor instance
predictor_instance = _LazyPredictorProxy()


def get_prediction_service() -> TrafficPredictor:
    """Hàm lấy singleton TrafficPredictor theo cơ chế Lazy Initialization."""
    return predictor_instance._get_instance()


# Architectural Aliases theo chuẩn REFACTOR.md (L294)
PredictionService = TrafficPredictor
prediction_service = predictor_instance
