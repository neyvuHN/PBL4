"""
Unit Tests for Baseline 1: Least-Loaded Dynamic Routing SDN Controller
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md)
"""

import unittest
import os
import json
from controller.baseline_least_loaded_controller import Baseline1LeastLoadedController


class TestBaseline1LeastLoadedController(unittest.TestCase):
    """Bộ kiểm thử đơn vị cho Baseline 1 Least-Loaded Controller."""

    def setUp(self):
        # Khởi tạo controller (không chạy Ryu event loop ngầm trong unit test)
        self.controller = Baseline1LeastLoadedController()

    def test_01_dynamic_topology_discovery_no_hardcoding(self):
        """Kiểm tra khám phá topo tự động: Link capacities và WAN switches không bị hardcode."""
        # 1. Kiểm tra tập hợp switch WAN được phát hiện đúng từ topology_metadata.json
        self.assertIn(15, self.controller.wan_switches)
        self.assertIn(16, self.controller.wan_switches)
        self.assertIn(17, self.controller.wan_switches)
        self.assertEqual(len(self.controller.wan_switches), 3)

        # 2. Kiểm tra các switch biên (Edge switches) nối với WAN
        self.assertIn(12, self.controller.wan_edge_switches)
        self.assertIn(14, self.controller.wan_edge_switches)

        # 3. Kiểm tra nạp dung lượng link_capacities khớp metadata
        self.assertEqual(self.controller.link_capacities.get((12, 16)), 50.0)
        self.assertEqual(self.controller.link_capacities.get((12, 15)), 20.0)
        self.assertEqual(self.controller.link_capacities.get((12, 17)), 10.0)

    def test_02_candidate_paths_generation(self):
        """Kiểm tra thuật toán tìm kiếm đường đi ứng viên loop-free giữa các switch."""
        # Từ Edge switch s12 sang Core switch s7
        candidates = self.controller.get_candidate_paths(12, 7, max_extra_hops=1)
        self.assertTrue(len(candidates) >= 3)

        # Xác nhận có 3 tuyến WAN chính
        paths_via_wan = {tuple(p) for p in candidates if len(p) == 3}
        self.assertIn((12, 16, 7), paths_via_wan)  # WAN2
        self.assertIn((12, 15, 7), paths_via_wan)  # WAN1
        self.assertIn((12, 17, 7), paths_via_wan)  # WAN3

    def test_03_least_loaded_idle_network_prefers_highest_residual(self):
        """Khi mạng hoàn toàn rảnh (0% tải), thuật toán chọn tuyến có dung lượng dư lớn nhất (WAN2 50M)."""
        # Đảm bảo port bandwidth map là 0
        self.controller.port_bandwidth_map.clear()

        best_path = self.controller.find_path(12, 7)
        self.assertEqual(best_path, [12, 16, 7])

    def test_04_least_loaded_reroutes_when_primary_congested(self):
        """Khi tuyến chính WAN2 bị quá tải (90%), luồng mới phải tự động chuyển sang WAN1 (20M)."""
        # Xác định port từ s12 sang s16 (WAN2)
        port_12_16 = self.controller.links.get((12, 16))
        self.assertIsNotNone(port_12_16)

        # Giả lập thông lượng thực tế trên cổng này đạt 45 Mbps (45/50 = 90% tải)
        self.controller.port_bandwidth_map[(12, port_12_16)] = 45.0

        # Khi tìm đường mới, Least-Loaded phải né WAN2 và chọn WAN1 ([12, 15, 7])
        best_path = self.controller.find_path(12, 7)
        self.assertEqual(best_path, [12, 15, 7])

    def test_05_least_loaded_routes_to_wan3_when_wan1_and_wan2_congested(self):
        """Khi cả WAN2 (50M) và WAN1 (20M) đều quá tải 90%, thuật toán phải chọn WAN3 (10M)."""
        port_12_16 = self.controller.links.get((12, 16))
        port_12_15 = self.controller.links.get((12, 15))

        # Gán tải nặng cho cả WAN2 và WAN1
        self.controller.port_bandwidth_map[(12, port_12_16)] = 45.0  # 90% của 50M
        self.controller.port_bandwidth_map[(12, port_12_15)] = 18.0  # 90% của 20M

        # Least-Loaded phải chọn WAN3 ([12, 17, 7]) vì WAN3 vẫn 0% tải
        best_path = self.controller.find_path(12, 7)
        self.assertEqual(best_path, [12, 17, 7])


if __name__ == "__main__":
    unittest.main()
