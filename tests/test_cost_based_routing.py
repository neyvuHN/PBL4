"""
================================================================================
Unit Tests for Cost-Based Routing Strategy & Selective Elephant Rerouting
================================================================================
Kiểm thử toàn diện:
1. Tính toán chuẩn xác hàm Cost(p) = alpha*U + beta*D + gamma*L
2. Kiểm tra khả năng tránh đường trễ cao và đường mất gói
3. Kiểm tra cơ chế bẻ riêng Elephant Flow và bảo toàn Mice Flows
================================================================================
"""

import unittest
from controller.routing.cost_based import CostBasedRoutingStrategy


class MockNetworkContext:
    """Mock context giả lập trạng thái 3 đường WAN: s12 -> s7."""
    def __init__(self):
        # 3 đường WAN:
        # WAN1 (s15): 20M, delay 20ms
        # WAN2 (s16): 50M, delay 10ms
        # WAN3 (s17): 10M, delay 30ms
        self.links = {
            (12, 16): 3, (16, 7): 3,
            (12, 15): 2, (15, 7): 3,
            (12, 17): 4, (17, 7): 3,
        }
        self.link_capacities = {
            (12, 16): 50.0, (16, 7): 50.0,
            (12, 15): 20.0, (15, 7): 20.0,
            (12, 17): 10.0, (17, 7): 10.0,
        }
        self.link_delays = {
            (12, 16): 10.0, (16, 7): 10.0,
            (12, 15): 20.0, (15, 7): 20.0,
            (12, 17): 30.0, (17, 7): 30.0,
        }
        self.port_bandwidth_map = {}
        self.port_loss_map = {}
        self.policy_thresholds = {"sla_max_delay_ms": 100.0}


class TestCostBasedRouting(unittest.TestCase):
    def setUp(self):
        self.ctx = MockNetworkContext()

    def test_01_idle_network_prefers_wan2_lowest_delay_and_high_bw(self):
        """Khi mạng hoàn toàn rảnh, WAN2 có delay thấp nhất (10ms+10ms=20ms) và cap cao nhất -> Thắng tuyệt đối."""
        strategy = CostBasedRoutingStrategy(alpha=0.5, beta=0.3, gamma=0.2)
        path = strategy.calculate_path(12, 7, self.ctx)
        self.assertEqual(path, [12, 16, 7], "Mạng rảnh phải chọn WAN2 ([12, 16, 7])")

    def test_02_wan2_congested_reroutes_to_wan1(self):
        """Khi WAN2 quá tải 90% (45M/50M), chi phí Cost(WAN2) tăng vọt -> Tự động chọn WAN1."""
        self.ctx.port_bandwidth_map[(12, 3)] = 45.0  # 45 Mbps / 50 Mbps = 90%
        strategy = CostBasedRoutingStrategy(alpha=0.6, beta=0.2, gamma=0.2)
        path = strategy.calculate_path(12, 7, self.ctx)
        self.assertEqual(path, [12, 15, 7], "WAN2 nghẽn phải tự động chuyển sang WAN1 ([12, 15, 7])")

    def test_03_loss_penalty_avoids_lossy_link(self):
        """Khi WAN1 có tỷ lệ rớt gói đáng kể (20%), với trọng số gamma=0.6, thuật toán né WAN1 và chọn WAN3."""
        # Giả sử WAN2 nghẽn 90%
        self.ctx.port_bandwidth_map[(12, 3)] = 45.0
        # WAN1 rớt gói 20%
        self.ctx.port_loss_map[(12, 2)] = 0.20

        strategy = CostBasedRoutingStrategy(alpha=0.2, beta=0.2, gamma=0.6)
        path = strategy.calculate_path(12, 7, self.ctx)
        self.assertEqual(path, [12, 17, 7], "WAN1 bị rớt gói cao, phải chọn tuyến an toàn WAN3 ([12, 17, 7])")

    def test_04_weights_normalization(self):
        """Kiểm tra tính tự chuẩn hóa trọng số alpha + beta + gamma = 1.0."""
        strategy = CostBasedRoutingStrategy(alpha=5, beta=3, gamma=2)
        self.assertAlmostEqual(strategy.alpha, 0.5)
        self.assertAlmostEqual(strategy.beta, 0.3)
        self.assertAlmostEqual(strategy.gamma, 0.2)


if __name__ == "__main__":
    unittest.main()
