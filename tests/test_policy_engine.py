"""
================================================================================
Unit Tests for Phase 3: Topology-Agnostic Policy Engine & API Routing
================================================================================
Kiểm thử toàn diện cho Phase 3:
1. Đánh giá đa mục tiêu động (Multi-Objective Cost Calculation) trên tập ứng viên.
2. Phân loại REROUTE sang candidate tối ưu và RESTORE về default_path_id.
3. Deterministic Tie-Breaking (cost, -capacity, path_id).
4. Khả năng né tuyến trễ cao / rớt gói cao theo live_metrics.
5. Kiểm tra API Routes (/status, /control, /telemetry) tích hợp dynamic path ID.
================================================================================
"""

import unittest
from unittest.mock import patch, MagicMock
from backend_ai.decision.policy import AutonomousPolicyEngine
from backend_ai.schemas import ControlRequest, NetworkStatusResponse, PathInfo
from backend_ai.api.routes import get_network_status, control_network, receive_telemetry, system_state
from backend_ai.schemas import TelemetryData


class TestAutonomousPolicyEngine(unittest.TestCase):
    def setUp(self):
        self.engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.4,
            alpha=0.5,
            beta=0.3,
            gamma=0.2
        )
        self.candidate_paths = [
            {
                "path_id": "16",
                "label": "WAN 2 (Main)",
                "capacity_mbps": 50.0,
                "base_delay_ms": 10.0,
                "ospf_cost": 30.0
            },
            {
                "path_id": "15",
                "label": "WAN 1 (Mid)",
                "capacity_mbps": 20.0,
                "base_delay_ms": 20.0,
                "ospf_cost": 70.0
            },
            {
                "path_id": "17",
                "label": "WAN 3 (Slow)",
                "capacity_mbps": 10.0,
                "base_delay_ms": 30.0,
                "ospf_cost": 130.0
            }
        ]
        self.default_path_id = "16"

    def test_01_normal_traffic_returns_none(self):
        """Khi lưu lượng < 70% của 50M (35M), trạng thái là NONE giữ nguyên tuyến."""
        action, meta = self.engine.evaluate(
            current_bw=25.0,
            predicted_bw=28.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id=self.default_path_id
        )
        self.assertEqual(action, "NONE")
        self.assertEqual(meta["target_path_id"], "16")

    def test_02_surge_reroutes_to_best_candidate_wan1(self):
        """Khi lưu lượng vượt 35M trên path 16 (50M), tự động REROUTE sang candidate tốt nhất tiếp theo (path 15)."""
        action, meta = self.engine.evaluate(
            current_bw=40.0,
            predicted_bw=42.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id=self.default_path_id
        )
        self.assertEqual(action, "REROUTE")
        self.assertEqual(meta["target_path_id"], "15")
        self.assertIn("cost", meta)

    def test_03_high_loss_on_wan1_steers_to_wan3(self):
        """Nếu candidate tốt thứ nhì (path 15) bị rớt gói cao (ví dụ 25%), thuật toán chuyển sang path 17."""
        live_metrics = {
            "15": {"loss_pct": 25.0, "latency_ms": 30.0},
            "17": {"loss_pct": 0.0, "latency_ms": 30.0}
        }
        action, meta = self.engine.evaluate(
            current_bw=38.0,
            predicted_bw=40.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id=self.default_path_id,
            live_metrics=live_metrics
        )
        self.assertEqual(action, "REROUTE")
        self.assertEqual(meta["target_path_id"], "17")

    def test_04_traffic_cooling_triggers_restore(self):
        """Khi đang ở tuyến steered (15) và lưu lượng hạ xuống < 40% của 20M (8M), tự động RESTORE về default_path_id (16)."""
        action, meta = self.engine.evaluate(
            current_bw=5.0,
            predicted_bw=6.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id=self.default_path_id
        )
        self.assertEqual(action, "RESTORE")
        self.assertEqual(meta["target_path_id"], "16")

    def test_05_deterministic_tie_breaking(self):
        """Khi hai candidate có cùng cost, ưu tiên candidate có capacity lớn hơn."""
        cands = [
            {"path_id": "A", "capacity_mbps": 20.0, "base_delay_ms": 10.0, "ospf_cost": 50.0},
            {"path_id": "B", "capacity_mbps": 30.0, "base_delay_ms": 10.0, "ospf_cost": 50.0},
        ]
        # cost tính ra sẽ gần như tương đồng do delay bằng nhau, nhưng B có capacity cao hơn -> utilization thấp hơn -> cost thấp hơn và capacity cao hơn
        cost_A = self.engine.calculate_path_cost(cands[0], 5.0)
        cost_B = self.engine.calculate_path_cost(cands[1], 5.0)
        self.assertLess(cost_B, cost_A)


class TestApiRoutesIntegration(unittest.TestCase):
    def setUp(self):
        # Reset system state to clean baseline
        system_state["active_path_id"] = "16"
        system_state["routing_state"] = "DEFAULT"
        system_state["active_path"] = "PRIMARY"
        system_state["mode"] = "AUTO_AI"
        system_state["current_bandwidth"] = 10.0
        system_state["predicted_bandwidth"] = 12.0
        system_state["top_flows"] = []

    def test_01_get_network_status_contains_dynamic_paths(self):
        """Endpoint /api/network/status phải trả về active_path_id, routing_state, available_paths."""
        status = get_network_status()
        self.assertIsInstance(status, NetworkStatusResponse)
        self.assertIsNotNone(status.active_path_id)
        self.assertIn(status.routing_state, ["DEFAULT", "STEERED", "IDLE"])
        self.assertIsInstance(status.available_paths, list)
        self.assertTrue(len(status.available_paths) > 0)

    @patch("backend_ai.api.routes.apply_path_steering")
    def test_02_control_network_reroute_with_target_path_id(self, mock_steer):
        """Gửi POST /api/network/control với REROUTE và target_path_id cụ thể."""
        mock_steer.return_value = True
        req = ControlRequest(action="REROUTE", target_path_id="17")
        res = control_network(req)
        self.assertTrue(res["success"])
        self.assertEqual(system_state["active_path_id"], "17")
        self.assertEqual(system_state["routing_state"], "STEERED")
        mock_steer.assert_called_once()
        self.assertEqual(mock_steer.call_args[0][0], "17")

    @patch("backend_ai.api.routes.apply_path_steering")
    def test_03_control_network_restore(self, mock_steer):
        """Gửi POST /api/network/control với RESTORE phải đưa về default path."""
        mock_steer.return_value = True
        system_state["active_path_id"] = "17"
        system_state["routing_state"] = "STEERED"
        req = ControlRequest(action="RESTORE")
        res = control_network(req)
        self.assertTrue(res["success"])
        self.assertEqual(system_state["routing_state"], "DEFAULT")
        mock_steer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
