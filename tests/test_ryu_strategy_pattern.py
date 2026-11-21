"""
Unit Tests for Strategy Pattern SDN Controller (ryu_app.py)
Kiểm tra tính độc lập, khả năng hoán đổi Strategy runtime và tuân thủ Hiến pháp.
"""

import unittest
from controller.ryu_app import AutonomousSdnController
from controller.routing.dijkstra import DijkstraRoutingStrategy
from controller.routing.least_loaded import LeastLoadedRoutingStrategy


class TestRyuAppStrategyPattern(unittest.TestCase):
    """Kiểm tra hoạt động của Strategy Pattern trên ryu_app.py."""

    def setUp(self):
        self.controller = AutonomousSdnController()

    def test_01_default_strategy_is_dijkstra(self):
        """Mặc định controller sử dụng DijkstraRoutingStrategy."""
        self.assertIsInstance(self.controller.routing_strategy, DijkstraRoutingStrategy)
        self.assertEqual(self.controller.routing_strategy.name, "Static Dijkstra (OSPF Cost)")

        # Dijkstra luôn chọn WAN2 (s16) vì Cost nhỏ nhất (40 vs 100 vs 200)
        path = self.controller.find_path(12, 7)
        self.assertEqual(path, [12, 16, 7])

    def test_02_runtime_strategy_switch_to_least_loaded(self):
        """Kiểm tra chuyển đổi Strategy sang LeastLoadedRoutingStrategy trong runtime."""
        # Nạp link_capacities để LeastLoaded hoạt động
        import json, os
        with open("backend_ai/config/topology_metadata.json", "r") as f:
            meta = json.load(f)
        self.controller.link_capacities = {}
        link_map = {}
        for lk in meta.get("links", []):
            u, v = str(lk.get("src", "")), str(lk.get("dst", ""))
            bw_s = str(lk.get("capacity") or lk.get("bandwidth", "0")).replace("M", "").strip()
            link_map[f"{u}-{v}"] = float(bw_s)
            link_map[f"{v}-{u}"] = float(bw_s)
        for (u, v) in self.controller.links.keys():
            self.controller.link_capacities[(u, v)] = link_map.get(f"{u}-{v}", 100.0)

        self.controller.port_bandwidth_map = {}

        # Chuyển đổi strategy
        least_loaded_strategy = LeastLoadedRoutingStrategy()
        self.controller.set_routing_strategy(least_loaded_strategy)
        self.assertIs(self.controller.routing_strategy, least_loaded_strategy)

        # 1. Khi mạng rảnh: chọn WAN2 vì dung lượng khả dụng lớn nhất (50M)
        self.assertEqual(self.controller.find_path(12, 7), [12, 16, 7])

        # 2. Khi WAN2 nghẽn: bẻ luồng sang WAN1 (20M)
        port_12_16 = self.controller.links.get((12, 16))
        self.controller.port_bandwidth_map[(12, port_12_16)] = 45.0  # 90% tải
        self.assertEqual(self.controller.find_path(12, 7), [12, 15, 7])

    def test_03_switch_back_to_dijkstra(self):
        """Khi chuyển ngược lại Dijkstra, bỏ qua tắc nghẽn và tiếp tục đi đường ngắn nhất WAN2."""
        dijkstra_strategy = DijkstraRoutingStrategy()
        self.controller.set_routing_strategy(dijkstra_strategy)

        # Dù WAN2 đang nghẽn 45 Mbps, Dijkstra vẫn kiên quyết đi WAN2 (Baseline 0 behavior)
        path = self.controller.find_path(12, 7)
        self.assertEqual(path, [12, 16, 7])

    def test_04_strategy_cannot_be_none(self):
        """Triệt tiêu silent fallback: Không cho phép set routing_strategy = None."""
        with self.assertRaises(ValueError):
            self.controller.set_routing_strategy(None)

    def test_05_get_port_metric_polymorphic_and_fail_fast(self):
        """Kiểm tra BaseRoutingStrategy.get_port_metric: Tra cứu đa hình và kiểm soát fail-fast."""
        from controller.routing.base import BaseRoutingStrategy

        # 1. Tra cứu đa hình thành công
        metric_tuple = {(12, 3): 45.0}
        metric_str1 = {"12_3": 50.0}
        metric_str2 = {"s12_3": 55.0}
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_tuple, 12, 3), 45.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_str1, 12, 3), 50.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_str2, 12, 3), 55.0)

        # 2. Khi allow_fallback=True (mặc định có log warning), trả về default_val khi rỗng hoặc thiếu
        self.assertEqual(BaseRoutingStrategy.get_port_metric({}, 12, 3, default_val=0.0), 0.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(None, 12, 3, default_val=10.0), 10.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_tuple, 12, 99, default_val=0.0), 0.0)

        # 3. Khi allow_fallback=False (chế độ nghiêm ngặt fail-fast theo Principle VIII), ném KeyError
        with self.assertRaises(KeyError):
            BaseRoutingStrategy.get_port_metric({}, 12, 3, allow_fallback=False)
        with self.assertRaises(KeyError):
            BaseRoutingStrategy.get_port_metric(None, 12, 3, allow_fallback=False)
        with self.assertRaises(KeyError):
            BaseRoutingStrategy.get_port_metric(metric_tuple, 12, 99, allow_fallback=False)


if __name__ == "__main__":
    unittest.main()
