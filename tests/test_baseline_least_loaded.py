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
        """Kiểm tra khám phá topo tự động: Link capacities không bị hardcode và khớp metadata."""
        # 1. Kiểm tra nạp dung lượng link_capacities khớp metadata
        self.assertEqual(self.controller.link_capacities.get((12, 16)), 50.0)
        self.assertEqual(self.controller.link_capacities.get((12, 15)), 20.0)
        self.assertEqual(self.controller.link_capacities.get((12, 17)), 10.0)
        self.assertEqual(len(self.controller.link_capacities), 58)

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

    def test_06_update_port_bandwidth_map_polymorphic(self):
        """Kiểm tra cập nhật port_bandwidth_map qua hàm update_port_bandwidth_map với key đa hình."""
        self.controller.port_bandwidth_map.clear()
        self.controller.update_port_bandwidth_map({(12, 3): 25.0})
        self.assertEqual(self.controller.port_bandwidth_map.get((12, 3)), 25.0)
        self.assertEqual(self.controller.port_bandwidth_map.get("12_3"), 25.0)
        self.assertEqual(self.controller.port_bandwidth_map.get("s12_3"), 25.0)

        # Cập nhật bằng key chuỗi 's12_4'
        self.controller.update_port_bandwidth_map({"s12_4": 15.5})
        self.assertEqual(self.controller.port_bandwidth_map.get((12, 4)), 15.5)
        self.assertEqual(self.controller.port_bandwidth_map.get("12_4"), 15.5)
        self.assertEqual(self.controller.port_bandwidth_map.get("s12_4"), 15.5)

    def test_07_port_stats_reply_handler_bandwidth_calculation(self):
        """Kiểm tra tính toán thông lượng thực tế từ EventOFPPortStatsReply."""
        from unittest.mock import MagicMock
        import time

        mock_dp = MagicMock()
        mock_dp.id = 12

        mock_stat1 = MagicMock()
        mock_stat1.port_no = 3
        mock_stat1.rx_bytes = 1000000
        mock_stat1.tx_bytes = 2000000

        mock_ev1 = MagicMock()
        mock_ev1.msg.datapath = mock_dp
        mock_ev1.msg.body = [mock_stat1]

        # Lần 1: Khởi tạo mốc byte ban đầu
        self.controller._port_stats_reply_handler(mock_ev1)
        self.assertIn((12, 3), self.controller._prev_port_stats)

        # Lần 2: Sau 1.0 giây, truyền thêm 1,250,000 bytes (tương đương 10.0 Mbps tx)
        time.sleep(0.1)  # Đảm bảo dt > 0
        mock_stat2 = MagicMock()
        mock_stat2.port_no = 3
        mock_stat2.rx_bytes = 1000000
        # Giả lập prev_time lùi 1.0 giây để kiểm tra chính xác công thức Mbps
        prev_rx, prev_tx, prev_t = self.controller._prev_port_stats[(12, 3)]
        self.controller._prev_port_stats[(12, 3)] = (prev_rx, prev_tx, time.time() - 1.0)
        mock_stat2.tx_bytes = 2000000 + 1250000  # 1.25 MB * 8 = 10.0 Mb trong 1.0s

        mock_ev2 = MagicMock()
        mock_ev2.msg.datapath = mock_dp
        mock_ev2.msg.body = [mock_stat2]

        self.controller._port_stats_reply_handler(mock_ev2)

        # Kiểm tra port_bandwidth_map được cập nhật tự động
        bw = self.controller.port_bandwidth_map.get((12, 3))
        self.assertIsNotNone(bw)
        self.assertAlmostEqual(bw, 10.0, delta=0.5)
        self.assertAlmostEqual(self.controller.port_bandwidth_map.get("s12_3"), 10.0, delta=0.5)

    def test_08_evaluate_path_fail_fast_on_missing_metadata(self):
        """Kiểm tra LeastLoadedRoutingStrategy ném KeyError fail-fast khi thiếu link, capacity, hoặc cost."""
        # 1. Thiếu out_port trong links
        saved_links = dict(self.controller.links)
        del self.controller.links[(12, 16)]
        with self.assertRaises(KeyError):
            self.controller.evaluate_path_metrics([12, 16, 7])
        self.controller.links = saved_links

        # 2. Thiếu capacity trong link_capacities
        saved_caps = dict(self.controller.link_capacities)
        del self.controller.link_capacities[(12, 16)]
        with self.assertRaises(KeyError):
            self.controller.evaluate_path_metrics([12, 16, 7])
        self.controller.link_capacities = saved_caps

        # 3. Thiếu OSPF Cost trong link_costs (cấm tuyệt đối fallback = 1)
        saved_costs = dict(self.controller.link_costs)
        del self.controller.link_costs[(12, 16)]
        with self.assertRaises(KeyError):
            self.controller.evaluate_path_metrics([12, 16, 7])
        self.controller.link_costs = saved_costs


if __name__ == "__main__":
    unittest.main()
