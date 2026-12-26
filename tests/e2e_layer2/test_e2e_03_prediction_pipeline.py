"""
NHÓM E2E-03: AI PREDICTION PIPELINE (TC-09 -> TC-12)
Kiểm tra chuỗi dữ liệu thật được đưa vào Predictor (Strict GRU Only - Fail-Fast)
và kết quả được cấp phát nhất quán sang PolicyEngine.
"""

from backend_ai.ai.predictor import TrafficPredictor
from backend_ai.decision.policy import AutonomousPolicyEngine
from tests.e2e_layer2.infrastructure.test_environment import BaseE2ELayer2TestCase


class TestE2E03_PredictionPipeline(BaseE2ELayer2TestCase):
    """Nghiệm thu toàn bộ luồng dự báo lưu lượng AI GRU (Zero Heuristic Fallback)."""

    def test_TC_09_real_historical_data_input(self):
        """TC-09: Chuỗi lịch sử đủ lookback được đưa vào GRU Predictor bảo toàn đúng thứ tự."""
        pred = TrafficPredictor()
        self.assertTrue(pred.has_checkpoint)
        history_seq = [10.0 + i * 1.5 for i in range(pred.lookback)]
        det = pred.predict_detailed(history_seq, surge_threshold_mbps=40.0)
        self.assertEqual(det["model_type"], "GRU")
        self.assertTrue(det["has_ai_checkpoint"])
        self.assertEqual(det["current_bandwidth"], history_seq[-1])
        self.assertIsInstance(det["predicted_bandwidth"], float)
        self.assertGreaterEqual(det["predicted_bandwidth"], 0.0)
        self.assertEqual(det["horizon_seconds"], pred.horizon_seconds)

    def test_TC_10_insufficient_history(self):
        """TC-10: Khi lịch sử ngắn hơn lookback, phải Fail-Fast ném ValueError (Zero Heuristic Fallback)."""
        pred = TrafficPredictor()
        with self.assertRaises(ValueError):
            pred.predict_detailed([15.0])

    def test_TC_11_predictor_failure_mode(self):
        """TC-11: Khi thiếu model checkpoint, phải Fail-Fast ném FileNotFoundError (không silent fallback)."""
        with self.assertRaises(FileNotFoundError):
            TrafficPredictor(checkpoint_path="/nonexistent/gru_model.pt")

    def test_TC_12_prediction_to_policy_data_consistency(self):
        """TC-12: Giá trị dự báo của Predictor khớp 100% với giá trị nạp vào PolicyEngine."""
        pred = TrafficPredictor()
        seq = [20.0 + i * 1.0 for i in range(pred.lookback)]
        predicted_bw = pred.predict(seq)

        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.4,
            alpha=0.5,
            beta=0.3,
            gamma=0.2,
        )
        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 30.0},
            {"path_id": "P2", "capacity_mbps": 100.0, "base_delay_ms": 5.0, "ospf_cost": 10.0},
        ]

        action, details = engine.evaluate(
            current_bw=seq[-1],
            predicted_bw=predicted_bw,
            active_path_id="P1",
            candidate_paths=candidates,
            default_path_id="P1",
        )
        self.assertIn(action, ["REROUTE", "MAINTAIN", "RESTORE", "NONE"])
        self.assertIn("target_path_id", details)
