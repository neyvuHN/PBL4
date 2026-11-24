"""
Unit tests for backend_ai/ai/predictor.py (PredictionService Contract Verification)
Tests heuristic inference fallback, predict_detailed metadata contract,
confidence score handling without mock data (Principle VIII.2), and horizon_seconds=5.
"""

import time
import unittest
from backend_ai.ai.predictor import TrafficPredictor, PredictionService
from backend_ai.schemas import PredictionResponse


class TestPredictionService(unittest.TestCase):
    """Kiểm thử toàn diện PredictionService tuân thủ Principle VIII, IX, X."""

    def setUp(self):
        # Khởi tạo predictor trỏ tới non-existent checkpoint để kiểm tra Heuristic Fallback
        self.predictor = TrafficPredictor(checkpoint_path="non_existent_model.pt")

    def test_01_empty_sequence_prediction(self):
        """Khi chuỗi quan sát rỗng, trả về 0.0 an toàn."""
        self.assertEqual(self.predictor.predict([]), 0.0)
        detailed = self.predictor.predict_detailed([])
        self.assertEqual(detailed["current_bandwidth"], 0.0)
        self.assertEqual(detailed["predicted_bandwidth"], 0.0)
        self.assertEqual(detailed["horizon_seconds"], 5)
        self.assertIsNone(detailed["confidence_score"])
        self.assertFalse(detailed["surge_risk"])

    def test_02_heuristic_prediction_calculation(self):
        """Kiểm thử thuật toán Trend Heuristic khi không có PyTorch checkpoint."""
        seq = [10.0, 15.0, 20.0]
        predicted = self.predictor.predict(seq)
        self.assertIsInstance(predicted, float)
        self.assertGreater(predicted, 20.0)

    def test_03_predict_detailed_contract(self):
        """Xác thực contract chi tiết của predict_detailed theo chuẩn REFACTOR.md (L295)."""
        seq = [20.0, 25.0, 30.0]
        now_before = time.time()
        detailed = self.predictor.predict_detailed(seq, surge_threshold_mbps=32.0)
        now_after = time.time()

        self.assertEqual(detailed["current_bandwidth"], 30.0)
        self.assertIsInstance(detailed["predicted_bandwidth"], float)
        self.assertEqual(detailed["horizon_seconds"], 5)
        self.assertTrue(now_before <= detailed["timestamp"] <= now_after)

        # Principle VIII.2: Khi chạy Heuristic (không có checkpoint thật), confidence_score phải là None
        self.assertIsNone(detailed["confidence_score"])

        # Kiểm tra tính tương thích với Pydantic schema PredictionResponse
        resp = PredictionResponse(
            current_bandwidth=detailed["current_bandwidth"],
            predicted_bandwidth=detailed["predicted_bandwidth"],
            confidence_score=detailed["confidence_score"],
            surge_risk=detailed["surge_risk"],
            horizon_seconds=detailed["horizon_seconds"]
        )
        self.assertEqual(resp.current_bandwidth, 30.0)
        self.assertEqual(resp.horizon_seconds, 5)

    def test_04_surge_risk_flag(self):
        """Kiểm thử cờ cảnh báo surge_risk khi predicted_bandwidth vượt ngưỡng."""
        seq = [50.0, 70.0, 90.0]
        # Ngưỡng thấp hơn predicted -> surge_risk phải là True
        detailed_high = self.predictor.predict_detailed(seq, surge_threshold_mbps=80.0)
        self.assertTrue(detailed_high["surge_risk"])

        # Ngưỡng cao hơn predicted -> surge_risk phải là False
        detailed_low = self.predictor.predict_detailed(seq, surge_threshold_mbps=200.0)
        self.assertFalse(detailed_low["surge_risk"])

    def test_05_alias_consistency(self):
        """Xác thực PredictionService là alias của TrafficPredictor."""
        self.assertIs(PredictionService, TrafficPredictor)


if __name__ == "__main__":
    unittest.main()
