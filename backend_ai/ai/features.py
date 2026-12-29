"""
Shared Feature Engineering & Scaling Utilities for GRU Traffic Forecasting.
Đảm bảo logic trích xuất đặc trưng và chuẩn hóa đồng nhất 100% giữa huấn luyện (train.py)
và suy luận (predictor.py), hỗ trợ cả 2 chế độ:
- 'bw_only': 1 feature [bandwidth_mbps]
- 'bw_delta': 2 features [bandwidth_mbps, delta_bw]
"""

from typing import Dict, Any, Sequence, Tuple, Union
import numpy as np

FEATURE_MODES = ("bw_only", "bw_delta")
FEATURE_INPUT_SIZES: Dict[str, int] = {
    "bw_only": 1,
    "bw_delta": 2,
}
SCALE_MODES = ("zscore", "window_max")


def validate_feature_mode(feature_mode: str) -> str:
    """Xác thực chế độ đặc trưng đầu vào hợp lệ ('bw_only' hoặc 'bw_delta')."""
    if feature_mode not in FEATURE_INPUT_SIZES:
        raise ValueError(
            f"[AI Features ERROR] feature_mode='{feature_mode}' không hợp lệ. "
            f"Chỉ hỗ trợ: {FEATURE_MODES}"
        )
    return feature_mode


def validate_scale_mode(scale_mode: str) -> str:
    """Xác thực phương pháp chuẩn hóa hợp lệ ('zscore' hoặc 'window_max')."""
    if scale_mode not in SCALE_MODES:
        raise ValueError(
            f"[AI Features ERROR] scale_mode='{scale_mode}' không hợp lệ. "
            f"Chỉ hỗ trợ: {SCALE_MODES}"
        )
    return scale_mode


def extract_feature_matrix(window: Sequence[float], feature_mode: str) -> np.ndarray:
    """
    Chuyển chuỗi băng thông 1D thành ma trận đặc trưng 2D shape (seq_len, input_size).
    Dùng chung cho cả train.py và predictor.py để triệt tiêu sai lệch train-serve.
    """
    mode = validate_feature_mode(feature_mode)
    bw = np.asarray(window, dtype=np.float32)
    if bw.ndim != 1 or bw.size == 0:
        raise ValueError(
            f"[AI Features ERROR] Chuỗi đầu vào phải là mảng 1D khác rỗng, nhận shape={bw.shape}"
        )
    if not np.all(np.isfinite(bw)):
        raise ValueError("[AI Features ERROR] Chuỗi đầu vào chứa giá trị NaN hoặc Inf.")

    if mode == "bw_only":
        return bw.reshape(-1, 1)

    # mode == "bw_delta": Sai phân bậc 1 nhân quả (delta[0] = 0.0, delta[t] = bw[t] - bw[t-1])
    delta = np.diff(bw, prepend=bw[0])
    return np.column_stack((bw, delta)).astype(np.float32)


class FeatureScaler:
    """
    Bộ chuẩn hóa Z-score độc lập cho từng kênh feature và target.
    Tuần tự hóa hoàn toàn bằng Python dict thuần (không phụ thuộc pickle sklearn),
    tương thích với torch.load(..., weights_only=True).
    """

    def __init__(
        self,
        feature_mean: Sequence[float],
        feature_std: Sequence[float],
        target_mean: float,
        target_std: float,
    ) -> None:
        self.feature_mean = np.asarray(feature_mean, dtype=np.float32)
        self.feature_std = np.asarray(feature_std, dtype=np.float32)
        self.target_mean = float(target_mean)
        self.target_std = float(target_std)

        if self.feature_mean.shape != self.feature_std.shape or self.feature_mean.ndim != 1:
            raise ValueError("[FeatureScaler ERROR] feature_mean và feature_std phải là vector 1D cùng kích thước.")
        if np.any(self.feature_std <= 0.0) or self.target_std <= 0.0:
            raise ValueError("[FeatureScaler ERROR] Độ lệch chuẩn (std) phải > 0.")

    @classmethod
    def fit(cls, x_train: np.ndarray, y_train: np.ndarray) -> "FeatureScaler":
        """Fit tham số chuẩn hóa duy nhất trên tập train (ngăn rò rỉ dữ liệu val/test)."""
        if x_train.ndim != 3 or x_train.shape[0] == 0:
            raise ValueError(f"[FeatureScaler ERROR] x_train phải có shape (N, seq_len, feat), nhận {x_train.shape}")
        if y_train.ndim < 1 or y_train.shape[0] != x_train.shape[0]:
            raise ValueError("[FeatureScaler ERROR] y_train không khớp số lượng mẫu với x_train.")

        flat_x = x_train.reshape(-1, x_train.shape[-1])
        f_mean = flat_x.mean(axis=0)
        f_std = np.where(flat_x.std(axis=0) < 1e-6, 1.0, flat_x.std(axis=0))

        y_flat = y_train.reshape(-1)
        t_mean = float(y_flat.mean())
        t_std_raw = float(y_flat.std())
        t_std = 1.0 if t_std_raw < 1e-6 else t_std_raw

        return cls(
            feature_mean=f_mean.tolist(),
            feature_std=f_std.tolist(),
            target_mean=t_mean,
            target_std=t_std,
        )

    def transform_features(self, features: np.ndarray) -> np.ndarray:
        """Chuẩn hóa ma trận feature (seq_len, feat) hoặc batch (N, seq_len, feat)."""
        arr = np.asarray(features, dtype=np.float32)
        if arr.shape[-1] != self.feature_mean.shape[0]:
            raise ValueError(
                f"[FeatureScaler ERROR] Số feature đầu vào ({arr.shape[-1]}) "
                f"không khớp với scaler ({self.feature_mean.shape[0]})."
            )
        return (arr - self.feature_mean) / self.feature_std

    def transform_target(self, target: np.ndarray) -> np.ndarray:
        """Chuẩn hóa nhãn mục tiêu về thang Z-score."""
        arr = np.asarray(target, dtype=np.float32)
        return (arr - self.target_mean) / self.target_std

    def inverse_transform_target(self, scaled_target: Any) -> Any:
        """Khôi phục giá trị dự báo từ thang chuẩn hóa về đơn vị Mbps thực tế."""
        return scaled_target * self.target_std + self.target_mean

    def to_dict(self) -> Dict[str, Any]:
        """Xuất cấu hình scaler ra dictionary thuần Python để nhúng vào checkpoint."""
        return {
            "method": "zscore",
            "feature_mean": [float(v) for v in self.feature_mean.tolist()],
            "feature_std": [float(v) for v in self.feature_std.tolist()],
            "target_mean": float(self.target_mean),
            "target_std": float(self.target_std),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FeatureScaler":
        """Khôi phục FeatureScaler từ dictionary lưu trong checkpoint."""
        required = ("feature_mean", "feature_std", "target_mean", "target_std")
        for key in required:
            if key not in data:
                raise KeyError(f"[FeatureScaler ERROR] Thiếu khóa '{key}' trong dữ liệu scaler của checkpoint.")
        return cls(
            feature_mean=data["feature_mean"],
            feature_std=data["feature_std"],
            target_mean=float(data["target_mean"]),
            target_std=float(data["target_std"]),
        )


class WindowMaxScaler:
    """
    Bộ chuẩn hóa theo giá trị cực đại của từng cửa sổ quan sát (Per-Window Max Scaling).
    Giúp mô hình GRU bất biến theo thang đo băng thông khi huấn luyện trên nhiều tổ chức
    có dải lưu lượng chênh lệch lớn (từ vài Mbps tới hàng trăm/nghìn Mbps).
    """

    def __init__(self, min_window_scale: float = 0.05) -> None:
        if min_window_scale <= 0.0:
            raise ValueError(f"[WindowMaxScaler ERROR] min_window_scale phải > 0, nhận {min_window_scale}")
        self.min_window_scale = float(min_window_scale)

    @staticmethod
    def compute_scales(x_windows: np.ndarray) -> np.ndarray:
        """Tính scale = max(bandwidth_mbps) cho mỗi cửa sổ (N, seq_len, feat) hoặc (seq_len, feat)."""
        arr = np.asarray(x_windows, dtype=np.float32)
        if arr.ndim not in (2, 3):
            raise ValueError(f"[WindowMaxScaler ERROR] Expected 2D/3D array, nhận shape={arr.shape}")
        return np.max(arr[..., 0], axis=-1).astype(np.float32)

    def filter_valid_windows(
        self, x_windows: np.ndarray, y_windows: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Lọc bỏ các cửa sổ có đỉnh băng thông < min_window_scale để tránh nhiễu vùng 0 khi train."""
        scales = self.compute_scales(x_windows)
        mask = scales >= self.min_window_scale
        if not np.any(mask):
            raise ValueError(
                f"[WindowMaxScaler ERROR] Không có cửa sổ nào có scale >= {self.min_window_scale} Mbps."
            )
        return x_windows[mask], y_windows[mask], scales[mask]

    def transform_features_batch(self, x_windows: np.ndarray, scales: np.ndarray) -> np.ndarray:
        """Chuẩn hóa batch (N, seq_len, feat) bằng cách chia cho scale của từng cửa sổ."""
        arr = np.asarray(x_windows, dtype=np.float32)
        sc = np.asarray(scales, dtype=np.float32).reshape(-1, 1, 1)
        if np.any(sc <= 0.0):
            raise ValueError("[WindowMaxScaler ERROR] Scale của cửa sổ phải > 0.")
        return arr / sc

    def transform_target_batch(self, y_windows: np.ndarray, scales: np.ndarray) -> np.ndarray:
        """Chuẩn hóa nhãn mục tiêu (N, 1) theo đúng scale của cửa sổ tương ứng."""
        arr = np.asarray(y_windows, dtype=np.float32)
        sc = np.asarray(scales, dtype=np.float32).reshape(-1, 1)
        if np.any(sc <= 0.0):
            raise ValueError("[WindowMaxScaler ERROR] Scale của cửa sổ phải > 0.")
        return arr / sc

    def transform_single_window(self, feat_matrix: np.ndarray) -> Tuple[np.ndarray, float]:
        """Chuẩn hóa 1 cửa sổ (seq_len, feat) lúc suy luận, trả về (ma trận đã chuẩn hóa, scale)."""
        arr = np.asarray(feat_matrix, dtype=np.float32)
        if arr.ndim != 2:
            raise ValueError(f"[WindowMaxScaler ERROR] Expected 2D window, nhận shape={arr.shape}")
        scale = float(np.max(arr[:, 0]))
        if scale <= 0.0:
            return np.zeros_like(arr, dtype=np.float32), 0.0
        return (arr / scale).astype(np.float32), scale

    @staticmethod
    def inverse_transform_target(scaled_target: Any, scale: Any) -> Any:
        """Khôi phục giá trị dự báo từ tỷ lệ chuẩn hóa về đơn vị Mbps thực tế."""
        return scaled_target * scale

    def to_dict(self) -> Dict[str, Any]:
        """Xuất cấu hình scaler ra dictionary thuần Python để nhúng vào checkpoint."""
        return {
            "method": "window_max",
            "min_window_scale": float(self.min_window_scale),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WindowMaxScaler":
        """Khôi phục WindowMaxScaler từ dictionary lưu trong checkpoint."""
        if "min_window_scale" not in data:
            raise KeyError("[WindowMaxScaler ERROR] Thiếu khóa 'min_window_scale' trong checkpoint.")
        return cls(min_window_scale=float(data["min_window_scale"]))


def scaler_from_dict(data: Dict[str, Any]) -> Union[FeatureScaler, WindowMaxScaler]:
    """Khôi phục đúng loại Scaler dựa trên trường 'method' trong checkpoint."""
    if not isinstance(data, dict):
        raise ValueError("[AI Features ERROR] Dữ liệu scaler trong checkpoint phải là dict.")
    method = str(data.get("method", "zscore"))
    validate_scale_mode(method)
    if method == "window_max":
        return WindowMaxScaler.from_dict(data)
    return FeatureScaler.from_dict(data)
