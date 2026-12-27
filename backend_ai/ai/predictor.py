"""
AI Service: Traffic Predictor & Prediction Service (Strict GRU Only - Zero Fallback)
Quản lý chuỗi thời gian dự báo lưu lượng mạng bằng mô hình GRU (hỗ trợ cả 2 chế độ
đặc trưng 'bw_only' và 'bw_delta'):
- Fail-fast tuyệt đối: Không dùng Heuristic fallback khi thiếu PyTorch, thiếu/lỗi checkpoint,
  hoặc chuỗi quan sát chưa đủ độ dài lookback (Principle VIII).
- Tách biệt hoàn toàn trạng thái: Dữ liệu dự báo được gắn timestamp, horizon_seconds, confidence_score.
- Không lưu chung đụng làm bẩn telemetry thực tế.
"""

import os
import time
import logging
import threading
from typing import List, Dict, Any, Optional, Union

import torch

from backend_ai.ai.features import (
    FEATURE_INPUT_SIZES,
    FeatureScaler,
    WindowMaxScaler,
    extract_feature_matrix,
    scaler_from_dict,
    validate_feature_mode,
    validate_scale_mode,
)
from backend_ai.ai.model import GRUForecaster

logger = logging.getLogger("backend_ai.ai.predictor")


class InsufficientHistoryError(ValueError):
    """Ngoại lệ warm-up khi chuỗi quan sát chưa tích lũy đủ độ dài lookback của GRU."""

    def __init__(self, history_len: int, lookback: int, feature_mode: str) -> None:
        self.history_len = int(history_len)
        self.lookback = int(lookback)
        self.feature_mode = str(feature_mode)
        super().__init__(
            f"[AI Predictor Warmup] Chuỗi lịch sử ({self.history_len}/{self.lookback}) "
            f"chưa đủ lookback={self.lookback} của mô hình GRU ({self.feature_mode})."
        )


class TrafficPredictor:
    """Class quản lý dự đoán lưu lượng mạng thời gian thực dùng GRU thuần túy (PredictionService)."""

    DEFAULT_CHECKPOINT_PATH = "data/checkpoints/gru_model_finetuned.pt"

    def __init__(self, checkpoint_path: Optional[str] = None):
        self.checkpoint_path = (
            checkpoint_path
            if checkpoint_path is not None
            else os.getenv("AI_GRU_CHECKPOINT_PATH", self.DEFAULT_CHECKPOINT_PATH)
        )
        self.feature_mode: str
        self.scale_mode: str
        self.lookback: int
        self.horizon_seconds: int
        self.scaler: Union[FeatureScaler, WindowMaxScaler]
        self.checkpoint_confidence_score: Optional[float]
        self.model: GRUForecaster
        self.has_checkpoint = False
        self._load_weights()

    def _load_weights(self) -> None:
        """Nạp trọng số mô hình GRU, cấu hình đặc trưng và scaler từ checkpoint bundle (Fail-Fast)."""
        if not os.path.exists(self.checkpoint_path):
            msg = f"[AI Predictor ERROR] Không tìm thấy checkpoint GRU tại: '{self.checkpoint_path}'."
            logger.error(msg)
            raise FileNotFoundError(msg)

        try:
            checkpoint = torch.load(self.checkpoint_path, map_location="cpu", weights_only=True)
            if not isinstance(checkpoint, dict):
                raise ValueError("Checkpoint phải là dictionary bundle chứa model_config, data_config và scaler.")

            model_type = checkpoint.get("model_type")
            if model_type != "GRU":
                raise ValueError(f"Checkpoint không phải kiến trúc GRU (nhận model_type={model_type!r}).")

            model_config = checkpoint["model_config"]
            data_config = checkpoint["data_config"]
            scaler_dict = checkpoint["scaler"]
            state_dict = checkpoint["model_state_dict"]

            loaded_mode = validate_feature_mode(str(data_config["feature_mode"]))
            loaded_scale_mode = validate_scale_mode(str(data_config.get("scale_mode", "zscore")))
            expected_input_size = FEATURE_INPUT_SIZES[loaded_mode]
            if int(model_config["input_size"]) != expected_input_size:
                raise ValueError(
                    f"Không khớp input_size={model_config['input_size']} với feature_mode='{loaded_mode}' "
                    f"(yêu cầu {expected_input_size})."
                )

            loaded_lookback = int(data_config["lookback"])
            if loaded_lookback < 1:
                raise ValueError(f"lookback trong checkpoint không hợp lệ: {loaded_lookback}")

            loaded_scaler = scaler_from_dict(scaler_dict)
            if (loaded_scale_mode == "window_max") != isinstance(loaded_scaler, WindowMaxScaler):
                raise ValueError(
                    f"Không khớp scale_mode='{loaded_scale_mode}' với scaler '{type(loaded_scaler).__name__}'."
                )
            loaded_model = GRUForecaster(
                input_size=int(model_config["input_size"]),
                hidden_size=int(model_config["hidden_size"]),
                num_layers=int(model_config["num_layers"]),
                dropout=float(model_config.get("dropout", 0.0)),
                residual=bool(model_config.get("residual", False)),
            )
            loaded_model.load_state_dict(state_dict)
            loaded_model.eval()

            metrics = checkpoint.get("metrics") or {}
            raw_conf = metrics.get("confidence_score")
            conf_score: Optional[float] = float(raw_conf) if raw_conf is not None else None

            self.model = loaded_model
            self.feature_mode = loaded_mode
            self.scale_mode = loaded_scale_mode
            self.lookback = loaded_lookback
            self.horizon_seconds = int(data_config.get("horizon_seconds", 5))
            self.scaler = loaded_scaler
            self.checkpoint_confidence_score = conf_score
            self.has_checkpoint = True

            logger.info(
                f"[AI Predictor] Nạp checkpoint GRU thành công từ {self.checkpoint_path} "
                f"(feature_mode={self.feature_mode}, scale_mode={self.scale_mode}, "
                f"lookback={self.lookback}, confidence={conf_score})"
            )
        except Exception as e:
            self.has_checkpoint = False
            logger.error(
                f"[AI Predictor ERROR] Lỗi khi nạp checkpoint GRU '{self.checkpoint_path}': {e}",
                exc_info=True,
            )
            raise

    def predict(self, recent_sequence: List[float]) -> float:
        """
        Thực hiện suy luận GRU thuần túy từ chuỗi băng thông gần nhất (Fail-Fast).
        """
        if not recent_sequence:
            raise InsufficientHistoryError(0, self.lookback, self.feature_mode)

        if len(recent_sequence) < self.lookback:
            raise InsufficientHistoryError(len(recent_sequence), self.lookback, self.feature_mode)

        try:
            window = recent_sequence[-self.lookback :]
            feat_matrix = extract_feature_matrix(window, self.feature_mode)
            if isinstance(self.scaler, WindowMaxScaler):
                scaled_features, window_scale = self.scaler.transform_single_window(feat_matrix)
                if window_scale <= 0.0:
                    return 0.0
                seq_tensor = torch.from_numpy(scaled_features).unsqueeze(0)
                with torch.no_grad():
                    scaled_pred = float(self.model(seq_tensor).item())
                pred_mbps = float(self.scaler.inverse_transform_target(scaled_pred, window_scale))
            else:
                scaled_features = self.scaler.transform_features(feat_matrix)
                seq_tensor = torch.from_numpy(scaled_features).unsqueeze(0)
                with torch.no_grad():
                    scaled_pred = float(self.model(seq_tensor).item())
                pred_mbps = float(self.scaler.inverse_transform_target(scaled_pred))
            return max(0.0, round(pred_mbps, 1))
        except Exception as e:
            logger.error(
                f"[AI Predictor ERROR] Suy luận GRU thất bại: {e} "
                f"(sequence_len={len(recent_sequence)}, feature_mode={self.feature_mode}).",
                exc_info=True,
            )
            raise

    def predict_detailed(
        self,
        recent_sequence: List[float],
        surge_threshold_mbps: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Thực hiện dự báo GRU kèm đầy đủ metadata chuỗi thời gian (PredictionService Contract).
        """
        predicted_bw = self.predict(recent_sequence)
        current_bw = float(recent_sequence[-1])

        surge_risk = False
        if surge_threshold_mbps is not None and surge_threshold_mbps > 0:
            surge_risk = bool(predicted_bw >= surge_threshold_mbps)

        return {
            "current_bandwidth": current_bw,
            "predicted_bandwidth": predicted_bw,
            "confidence_score": self.checkpoint_confidence_score,
            "surge_risk": surge_risk,
            "horizon_seconds": self.horizon_seconds,
            "timestamp": time.time(),
            "has_ai_checkpoint": self.has_checkpoint,
            "model_type": "GRU",
            "feature_mode": self.feature_mode,
            "scale_mode": self.scale_mode,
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
