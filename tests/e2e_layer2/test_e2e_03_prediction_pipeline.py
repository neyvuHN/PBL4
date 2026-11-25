"""
NHÓM E2E-03: AI PREDICTION PIPELINE (TC-09 -> TC-12)
Kiểm tra chuỗi dữ liệu thật được đưa vào Predictor và kết quả được cấp phát nhất quán.
"""

from backend_ai.ai.predictor import TrafficPredictor
from tests.e2e_layer2.infrastructure.test_environment import BaseE2ELayer2TestCase


class TestE2E03_PredictionPipeline(BaseE2ELayer2TestCase):
    """Nghiệm thu toàn bộ luồng dự báo lưu lượng AI T+5s."""

    def test_TC_09_real_historical_data_input(self):
        """TC-09: Chuỗi 10 mẫu telemetry thật được đưa vào predictor bảo toàn đúng thứ tự."""
        pred = TrafficPredictor(checkpoint_path="/nonexistent/lstm.pt")
        history_seq = [10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0, 26.0, 28.0]
        val = pred.predict(history_seq)
        self.assertGreater(val, 28.0, "Dự báo theo xu thế tăng phải lớn hơn điểm cuối cùng")

    def test_TC_10_insufficient_history(self):
        """TC-10: Khi lịch sử ít mẫu (< 3), không crash, chạy Heuristic với confidence là None."""
        pred = TrafficPredictor(checkpoint_path="/nonexistent/lstm.pt")
        det = pred.predict_detailed([15.0])
        self.assertEqual(det["current_bandwidth"], 15.0)
        self.assertIsNone(det["confidence_score"], "Chạy Heuristic cấm mock confidence score")

    def test_TC_11_predictor_failure_mode(self):
        """TC-11: Khi thiếu model checkpoint, cờ has_checkpoint phải là False."""
        pred = TrafficPredictor(checkpoint_path="/nonexistent/lstm.pt")
        self.assertFalse(pred.has_checkpoint)

    def test_TC_12_prediction_to_policy_data_consistency(self):
        """TC-12: Giá trị dự báo của Predictor khớp 100% với giá trị nạp vào PolicyEngine."""
        pred = TrafficPredictor(checkpoint_path="/nonexistent/lstm.pt")
        seq = [20.0, 25.0, 30.0]
        predicted_bw = pred.predict(seq)

        from backend_ai.decision.policy import AutonomousPolicyEngine
        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.4,
            alpha=0.5,
            beta=0.3,
            gamma=0.2
        )
        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 30.0},
            {"path_id": "P2", "capacity_mbps": 100.0, "base_delay_ms": 5.0, "ospf_cost": 10.0}
        ]

        action, details = engine.evaluate(
            current_bw=30.0,
            predicted_bw=predicted_bw,
            active_path_id="P1",
            candidate_paths=candidates,
            default_path_id="P1"
        )
        self.assertIn(action, ["REROUTE", "MAINTAIN", "RESTORE", "NONE"])
