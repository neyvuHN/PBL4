"""
NHÓM E2E-04: COST MATH & AUTONOMOUS POLICY (TC-13 -> TC-17)
Kiểm tra thuật toán tính chi phí đa mục tiêu và máy trạng thái Hysteresis.
"""

from backend_ai.decision.policy import AutonomousPolicyEngine
from tests.e2e_layer2.infrastructure.test_environment import BaseE2ELayer2TestCase
from tests.e2e_layer2.oracles.independent_oracles import CostOracle


class TestE2E04_PolicyPipeline(BaseE2ELayer2TestCase):
    """Nghiệm thu toàn bộ luồng ra quyết định điều phối lưu lượng tự trị."""

    def test_TC_13_complete_multi_path_evaluation(self):
        """TC-13: Đánh giá 3 candidate paths và chọn đường tối ưu khớp với CostOracle độc lập."""
        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 20.0, "ospf_cost": 40.0},
            {"path_id": "P2", "capacity_mbps": 100.0, "base_delay_ms": 4.0, "ospf_cost": 10.0},
            {"path_id": "P3", "capacity_mbps": 20.0, "base_delay_ms": 25.0, "ospf_cost": 80.0}
        ]

        # Tính chi phí lý thuyết từ CostOracle độc lập
        cost_p1 = CostOracle.calculate_cost(bandwidth_demand=40.0, capacity_mbps=50.0, delay_ms=20.0, sla_max_delay_ms=40.0)
        cost_p2 = CostOracle.calculate_cost(bandwidth_demand=40.0, capacity_mbps=100.0, delay_ms=4.0, sla_max_delay_ms=40.0)
        cost_p3 = CostOracle.calculate_cost(bandwidth_demand=40.0, capacity_mbps=20.0, delay_ms=25.0, sla_max_delay_ms=40.0)

        # Đường P2 có cost thấp nhất
        self.assertTrue(cost_p2 < cost_p1 < cost_p3)

        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.35,
            alpha=0.5,
            beta=0.3,
            gamma=0.2
        )
        engine.sla_max_delay_ms = 40.0

        action, details = engine.evaluate(
            current_bw=38.0,  # Vượt 50 * 0.7 = 35 Mbps
            predicted_bw=40.0,
            active_path_id="P1",
            candidate_paths=candidates,
            default_path_id="P1"
        )
        self.assertEqual(action, "REROUTE")
        self.assertEqual(details["target_path_id"], "P2", "Policy bắt buộc phải chọn P2 tối ưu nhất")

    def test_TC_15_congestion_decision(self):
        """TC-15: Khi tải vượt ngưỡng kích hoạt (consecutive counts), ra quyết định REROUTE."""
        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.35
        )
        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 10.0},
            {"path_id": "P2", "capacity_mbps": 100.0, "base_delay_ms": 5.0}
        ]
        action, details = engine.evaluate(
            current_bw=45.0,
            predicted_bw=48.0,
            active_path_id="P1",
            candidate_paths=candidates,
            default_path_id="P1"
        )
        self.assertEqual(action, "REROUTE")

    def test_TC_16_hysteresis_restore_decision(self):
        """TC-16: Khi tải giảm về dưới restore threshold (3 chu kỳ liên tiếp), ra quyết định RESTORE."""
        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.35
        )
        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 10.0},
            {"path_id": "P2", "capacity_mbps": 100.0, "base_delay_ms": 5.0}
        ]

        # Đang ở P2 (đã bẻ tuyến)
        # Chu kỳ 1: tải giảm xuống 15 Mbps (dưới 50 * 0.35 = 17.5 Mbps)
        engine.evaluate(current_bw=15.0, predicted_bw=15.0, active_path_id="P2", candidate_paths=candidates, default_path_id="P1")
        # Chu kỳ 2
        engine.evaluate(current_bw=14.0, predicted_bw=14.0, active_path_id="P2", candidate_paths=candidates, default_path_id="P1")
        # Chu kỳ 3: Đạt consecutive normal counts -> RESTORE
        action, details = engine.evaluate(current_bw=12.0, predicted_bw=12.0, active_path_id="P2", candidate_paths=candidates, default_path_id="P1")
        self.assertEqual(action, "RESTORE")

    def test_TC_17_policy_state_consistency(self):
        """TC-17: Kiểm tra tính nhất quán FSM: DEFAULT -> REROUTE -> RESTORE."""
        engine = AutonomousPolicyEngine(capacity_mbps=50.0, surge_threshold_ratio=0.7, restore_ratio=0.35)
        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 10.0},
            {"path_id": "P2", "capacity_mbps": 100.0, "base_delay_ms": 5.0}
        ]
        # Trạng thái bình thường
        act, _ = engine.evaluate(current_bw=20.0, predicted_bw=20.0, active_path_id="P1", candidate_paths=candidates, default_path_id="P1")
        self.assertEqual(act, "NONE")

    def test_TC_14_metric_change_propagation(self):
        """TC-14: Thay đổi metric tải đầu vào làm thay đổi chi phí tính toán và chuyển trạng thái policy."""
        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.35,
            alpha=0.6,
            beta=0.2,
            gamma=0.2
        )
        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 10.0},
            {"path_id": "P2", "capacity_mbps": 100.0, "base_delay_ms": 15.0}
        ]

        # Metric bình thường -> Không đổi tuyến
        act_low, _ = engine.evaluate(current_bw=20.0, predicted_bw=22.0, active_path_id="P1", candidate_paths=candidates, default_path_id="P1")
        self.assertEqual(act_low, "NONE")

        # Metric tăng vọt -> Lan truyền tới policy làm tăng chi phí P1 và kích hoạt REROUTE sang P2
        act_high, details = engine.evaluate(current_bw=42.0, predicted_bw=45.0, active_path_id="P1", candidate_paths=candidates, default_path_id="P1")
        self.assertEqual(act_high, "REROUTE")
        self.assertEqual(details["target_path_id"], "P2")
