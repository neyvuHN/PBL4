"""
MAPE-K Phase: [A - ANALYZE]
Use Case: PredictTrafficUseCase
Đảm nhiệm phân tích chuỗi thời gian, gọi mô hình AI dự báo lưu lượng tương lai T+Δt.
"""

from typing import Dict, Any, List
from ...domain.ports.predictor_port import ITrafficPredictor


class PredictTrafficUseCase:
    """Use Case dự báo lưu lượng và đánh giá nguy cơ tắc nghẽn."""

    def __init__(self, predictor: ITrafficPredictor):
        self.predictor = predictor

    def execute(self, history_series: List[float], horizon_seconds: int = 5) -> Dict[str, Any]:
        """
        Dự báo băng thông ở mốc t + horizon_seconds.
        Trả về kết quả dự báo và cờ cảnh báo tắc nghẽn.
        """
        predicted_bw = self.predictor.predict_bandwidth(history_series, horizon_seconds)
        eval_result = self.predictor.evaluate_congestion_probability(predicted_bw)

        return {
            "predicted_bandwidth_mbps": predicted_bw,
            "horizon_seconds": horizon_seconds,
            "is_surge_predicted": eval_result.get("is_surge", False),
            "congestion_probability": eval_result.get("probability", 0.0)
        }
