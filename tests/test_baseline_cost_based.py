"""
Unit Tests for Baseline Cost-Based Dynamic Routing SDN Controller
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md)
"""

import unittest
from controller.baseline_cost_based_controller import BaselineCostBasedController


class TestBaselineCostBasedController(unittest.TestCase):
    """Bộ kiểm thử đơn vị cho Baseline Cost-Based Controller."""

    def setUp(self):
        # Khởi tạo controller (không chạy Ryu event loop ngầm trong unit test)
        self.controller = BaselineCostBasedController(alpha=0.5, beta=0.3, gamma=0.2)

    def test_01_dynamic_discovery_and_initialization(self):
        """Kiểm tra khởi tạo controller: link_delays, link_capacities và telemetry map kế thừa chính xác."""
        self.assertIsNotNone(self.controller.link_delays)
        self.assertIsNotNone(self.controller.link_capacities)
        self.assertEqual(len(self.controller.link_delays), 58)
        self.assertEqual(len(self.controller.link_capacities), 58)
        self.assertEqual(self.controller.port_bandwidth_map, {})
        self.assertEqual(self.controller.port_loss_map, {})

    def test_02_candidate_paths_generation(self):
        """Kiểm tra sinh tập đường đi ứng viên loop-free qua get_candidate_paths."""
        candidates = self.controller.get_candidate_paths(12, 7, max_extra_hops=1)
        self.assertTrue(len(candidates) >= 3)
        paths_via_wan = {tuple(p) for p in candidates if len(p) == 3}
        self.assertIn((12, 16, 7), paths_via_wan)  # WAN2
        self.assertIn((12, 15, 7), paths_via_wan)  # WAN1
        self.assertIn((12, 17, 7), paths_via_wan)  # WAN3

    def test_03_idle_network_selection(self):
        """Khi mạng hoàn toàn rảnh, chọn tuyến cân đối tối ưu giữa trễ và băng thông."""
        self.controller.port_bandwidth_map.clear()
        self.controller.port_loss_map.clear()
        best_path = self.controller.find_path(12, 7)
        self.assertIsNotNone(best_path)
        # Kiểm tra chi phí tính toán hợp lệ
        cost, u_p, d_p, l_p = self.controller.evaluate_path_metrics(best_path)
        self.assertGreaterEqual(cost, 0.0)
        self.assertEqual(u_p, 0.0)
        self.assertEqual(l_p, 0.0)

    def test_04_reroute_when_congested(self):
        """Khi tuyến WAN2 bị quá tải băng thông (90%), thuật toán tự động chuyển sang tuyến khác có cost thấp hơn."""
        port_12_16 = self.controller.links.get((12, 16))
        self.assertIsNotNone(port_12_16)

        # Đặt tải 45M trên tuyến 50M (90% util)
        self.controller.port_bandwidth_map[(12, port_12_16)] = 45.0

        best_path = self.controller.find_path(12, 7)
        self.assertNotEqual(best_path, [12, 16, 7])

    def test_05_reroute_when_high_packet_loss(self):
        """Khi tuyến WAN2 bị tỷ lệ rớt gói nghiêm trọng (trên 65% loss), chi phí mất gói vượt qua lợi thế độ trễ và chuyển tuyến."""
        port_12_16 = self.controller.links.get((12, 16))
        self.assertIsNotNone(port_12_16)

        # Mạng rảnh nhưng WAN2 bị rớt gói rất nặng (70% loss)
        self.controller.port_bandwidth_map.clear()
        self.controller.port_loss_map[(12, port_12_16)] = 0.70

        best_path = self.controller.find_path(12, 7)
        self.assertNotEqual(best_path, [12, 16, 7])
        self.assertEqual(best_path, [12, 15, 7])

    def test_06_packet_loss_percentage_format_compatibility(self):
        """Kiểm tra tương thích cả định dạng phần trăm (80.0%) từ monitor layer."""
        port_12_16 = self.controller.links.get((12, 16))
        self.controller.port_bandwidth_map.clear()
        self.controller.port_loss_map.clear()

        # Dạng phần trăm 80.0%
        self.controller.port_loss_map[(12, port_12_16)] = 80.0
        best_path = self.controller.find_path(12, 7)
        self.assertNotEqual(best_path, [12, 16, 7])
        self.assertEqual(best_path, [12, 15, 7])


if __name__ == "__main__":
    unittest.main()
