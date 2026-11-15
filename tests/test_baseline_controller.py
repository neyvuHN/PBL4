"""
Unit Tests for Baseline 0: Static Dijkstra (OSPF-like) SDN Controller
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md)
"""

import unittest
from controller.baseline_controller import Baseline0DijkstraController


class TestBaseline0DijkstraController(unittest.TestCase):
    """Bộ kiểm thử đơn vị cho Baseline 0 Dijkstra Controller."""

    def setUp(self):
        self.controller = Baseline0DijkstraController()

    def test_01_dynamic_link_costs_no_hardcoding(self):
        """Kiểm tra trọng số OSPF Cost được nạp tự động từ topology_metadata.json (Zero Hardcoding)."""
        # Kiểm tra reference bandwidth
        self.assertEqual(self.controller.reference_bandwidth_mbps, 1000.0)

        # Kiểm tra chi phí OSPF chuẩn: Cost = Ref_BW / Link_BW
        # WAN2 Primary (50M) -> Cost = 1000 / 50 = 20
        self.assertEqual(self.controller.link_costs.get((12, 16)), 20)
        self.assertEqual(self.controller.link_costs.get((16, 7)), 20)

        # WAN1 (20M) -> Cost = 1000 / 20 = 50
        self.assertEqual(self.controller.link_costs.get((12, 15)), 50)
        self.assertEqual(self.controller.link_costs.get((15, 7)), 50)

        # WAN3 Backup (10M) -> Cost = 1000 / 10 = 100
        self.assertEqual(self.controller.link_costs.get((12, 17)), 100)
        self.assertEqual(self.controller.link_costs.get((17, 7)), 100)

        # Core LAN (1000M) -> Cost = 1
        self.assertEqual(self.controller.link_costs.get((5, 9)), 1)

    def test_02_static_dijkstra_always_picks_wan2(self):
        """Dijkstra tĩnh luôn chọn tuyến WAN2 (s16) vì có tổng chi phí nhỏ nhất (40 vs 100 vs 200)."""
        path = self.controller.find_path(12, 7)
        self.assertEqual(path, [12, 16, 7])

    def test_03_no_silent_fallback_on_missing_link_cost(self):
        """Kiểm tra triệt tiêu silent fallback: Nếu link thiếu cost trong self.link_costs, phải ném KeyError."""
        # Giả lập xóa chi phí của một link
        del self.controller.link_costs[(12, 16)]
        with self.assertRaises(KeyError):
            self.controller.find_path(12, 7)


if __name__ == "__main__":
    unittest.main()
