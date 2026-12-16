"""
================================================================================
Test Suite: Isolated Topology & Topology-Agnostic Routing (Bước 1 Tầng 1)
================================================================================
Kiểm thử cô lập toàn diện theo Kế hoạch kiểm thử Tầng 1 (L123-L128):
- TC 1: Topo tam giác 3 switch không tiền tố 's' (DPID: 101, 202, 303).
- TC 2: Đa liên kết / Đường vòng (BFS loop-free candidate paths).
- TC 3: Tránh nút thắt cổ chai động (Least Bottleneck First).
- TC 4: Hòa tải (Tie-breaking by residual bandwidth).
- TC 5: Fail-Fast khi thiếu OSPF cost (Principle VIII & X).
- TC 6: Fail-Fast khi thiếu Link Capacity (Principle VIII & X).
- TC 7: Fail-Fast khi thiếu Link Port (Principle VIII & X).
- TC 8: Đồ thị không liên thông / Đảo cô lập (Disjoint Graph).
- TC 9: Topo bất kỳ nạp qua Topology Validator (Runtime Gatekeeper).
- TC 10: Xử lý đa hình DPID trong topology validator / metadata.
"""

import unittest
from types import SimpleNamespace
from controller.routing.dijkstra import DijkstraRoutingStrategy
from controller.routing.least_loaded import LeastLoadedRoutingStrategy
from backend_ai.utils.topology_validator import validate_topology_metadata


class TestIsolatedTopologyRouting(unittest.TestCase):

    def setUp(self):
        self.dijkstra = DijkstraRoutingStrategy()
        self.least_loaded = LeastLoadedRoutingStrategy(max_extra_hops=2)

    def test_01_triangle_topology_arbitrary_node_names(self):
        """
        TC-1: Topo tam giác 3 switch không dùng tiền tố 's' (DPID: 101, 202, 303).
        Đường trực tiếp 101 -> 303 có cost = 50.
        Đường vòng 101 -> 202 -> 303 có cost = 10 + 10 = 20.
        Dijkstra phải chọn [101, 202, 303].
        """
        context = SimpleNamespace(
            links={
                (101, 202): 1, (202, 101): 1,
                (202, 303): 2, (303, 202): 1,
                (101, 303): 2, (303, 101): 2
            },
            link_costs={
                (101, 202): 10, (202, 101): 10,
                (202, 303): 10, (303, 202): 10,
                (101, 303): 50, (303, 101): 50
            }
        )
        path = self.dijkstra.calculate_path(101, 303, context)
        self.assertEqual(path, [101, 202, 303], "Dijkstra phải chọn tuyến có tổng cost thấp nhất (20 < 50)")

    def test_02_loop_free_candidate_paths(self):
        """
        TC-2: Kiểm tra thuật toán tìm đường candidate loop-free trên đồ thị vòng 4 đỉnh (10, 20, 30, 40).
        """
        links = {
            (10, 20): 1, (20, 10): 1,
            (20, 30): 2, (30, 20): 1,
            (30, 40): 2, (40, 30): 1,
            (10, 40): 2, (40, 10): 2,
        }
        candidates = self.dijkstra.get_candidate_paths(10, 30, links, max_extra_hops=1)
        # 10 -> 20 -> 30 (len 3) và 10 -> 40 -> 30 (len 3)
        self.assertIn([10, 20, 30], candidates)
        self.assertIn([10, 40, 30], candidates)
        self.assertEqual(len(candidates), 2)

    def test_03_least_loaded_bottleneck_avoidance(self):
        """
        TC-3: Tránh nút thắt cổ chai động (Least Bottleneck First).
        Tuyến trực tiếp 1 -> 3: Dung lượng 100M, tải 90M (Util = 90%).
        Tuyến vòng 1 -> 2 -> 3: Dung lượng 50M, tải 5M (Util = 10%).
        LeastLoadedRoutingStrategy phải chọn [1, 2, 3].
        """
        context = SimpleNamespace(
            links={
                (1, 2): 1, (2, 1): 1,
                (2, 3): 2, (3, 2): 1,
                (1, 3): 2, (3, 1): 2
            },
            link_capacities={
                (1, 2): 50.0, (2, 1): 50.0,
                (2, 3): 50.0, (3, 2): 50.0,
                (1, 3): 100.0, (3, 1): 100.0
            },
            link_costs={
                (1, 2): 20, (2, 1): 20,
                (2, 3): 20, (3, 2): 20,
                (1, 3): 10, (3, 1): 10
            },
            port_bandwidth_map={
                (1, 1): 5.0,  # port to switch 2
                (2, 2): 5.0,  # port to switch 3
                (1, 2): 90.0  # port to switch 3
            }
        )
        selected_path = self.least_loaded.calculate_path(1, 3, context)
        self.assertEqual(selected_path, [1, 2, 3], "Least-Loaded phải né đường nghẽn 90% để chọn đường 10%")

    def test_04_least_loaded_tie_breaking_by_residual_bandwidth(self):
        """
        TC-4: Hòa tải (Tie-breaking by residual bandwidth).
        Hai tuyến đều có max-util = 50%:
        - Tuyến 1 -> 3: Cap 100M, Tải 50M -> Dư 50M.
        - Tuyến 1 -> 2 -> 3: Cap 20M, Tải 10M -> Dư 10M.
        LeastLoadedRoutingStrategy phải ưu tiên Tuyến [1, 3] vì min_residual_bw (50M > 10M).
        """
        context = SimpleNamespace(
            links={
                (1, 2): 1, (2, 1): 1,
                (2, 3): 2, (3, 2): 1,
                (1, 3): 2, (3, 1): 2
            },
            link_capacities={
                (1, 2): 20.0, (2, 1): 20.0,
                (2, 3): 20.0, (3, 2): 20.0,
                (1, 3): 100.0, (3, 1): 100.0
            },
            link_costs={
                (1, 2): 10, (2, 1): 10,
                (2, 3): 10, (3, 2): 10,
                (1, 3): 10, (3, 1): 10
            },
            port_bandwidth_map={
                (1, 1): 10.0,  # 50% util
                (2, 2): 10.0,  # 50% util
                (1, 2): 50.0   # 50% util
            }
        )
        selected_path = self.least_loaded.calculate_path(1, 3, context)
        self.assertEqual(selected_path, [1, 3], "Hòa Util 50% -> Phải chọn tuyến có băng thông còn trống lớn hơn (50M > 10M)")

    def test_05_fail_fast_missing_ospf_cost(self):
        """
        TC-5: Fail-Fast khi thiếu OSPF cost (Principle VIII & X).
        Cố tình xóa link_costs của 1 link -> Bắt buộc phải raise KeyError, cấm fallback cost=1.
        """
        context = SimpleNamespace(
            links={(10, 20): 1, (20, 10): 1},
            link_costs={}  # Thiếu cấu hình cost
        )
        with self.assertRaises(KeyError) as ctx:
            self.dijkstra.calculate_path(10, 20, context)
        self.assertIn("Thiếu thông số OSPF Cost", str(ctx.exception))

    def test_06_fail_fast_missing_or_invalid_capacity(self):
        """
        TC-6: Fail-Fast khi thiếu dung lượng link trong LeastLoaded (Principle VIII & X).
        """
        context = SimpleNamespace(
            links={(10, 20): 1, (20, 10): 1},
            link_capacities={(10, 20): 0},  # Dung lượng không hợp lệ <= 0
            link_costs={(10, 20): 10},
            port_bandwidth_map={(10, 1): 0.0}
        )
        with self.assertRaises(KeyError) as ctx:
            self.least_loaded.calculate_path(10, 20, context)
        self.assertIn("dung lượng băng thông", str(ctx.exception))

    def test_07_fail_fast_missing_link_port(self):
        """
        TC-7: Fail-Fast khi link tồn tại trong candidate path nhưng thiếu trong context.links.
        """
        context = SimpleNamespace(
            links={},  # Rỗng
            link_capacities={(10, 20): 100.0},
            link_costs={(10, 20): 10},
            port_bandwidth_map={}
        )
        with self.assertRaises(KeyError):
            self.least_loaded.evaluate_path([10, 20], context)

    def test_08_disjoint_graph_unreachable_destination(self):
        """
        TC-8: Đồ thị không liên thông / Đảo cô lập (Disjoint Graph).
        Switch 1 và Switch 99 không có đường nối -> Phải trả về None, không crash.
        """
        context = SimpleNamespace(
            links={(1, 2): 1, (2, 1): 1, (98, 99): 1, (99, 98): 1},
            link_costs={(1, 2): 10, (2, 1): 10, (98, 99): 10, (99, 98): 10}
        )
        dijkstra_path = self.dijkstra.calculate_path(1, 99, context)
        self.assertIsNone(dijkstra_path, "Đích không thể tới được -> Dijkstra phải trả về None")

        ll_path = self.least_loaded.calculate_path(1, 99, context)
        self.assertIsNone(ll_path, "Đích không thể tới được -> Least-Loaded phải trả về None")

    def test_09_runtime_gatekeeper_arbitrary_topology_validation(self):
        """
        TC-9: Kiểm tra Runtime Gatekeeper trên topo bất kỳ (3 switch swA, swB, swC + 2 host).
        Không có chữ 's1'..'s17', không theo cấu trúc cố định.
        """
        arbitrary_topo = {
            "version": "1.0.0",
            "devices": {
                "swA": {
                    "dpid": "0000000000000101",
                    "label": "Switch Alpha",
                    "sublabel": "Access A",
                    "type": "switch",
                    "tier": 1,
                    "is_critical": False,
                    "zone": "CORE"
                },
                "swB": {
                    "dpid": "0000000000000202",
                    "label": "Switch Beta",
                    "sublabel": "Access B",
                    "type": "switch",
                    "tier": 1,
                    "is_critical": False,
                    "zone": "CORE"
                },
                "swC": {
                    "dpid": "0000000000000303",
                    "label": "Switch Gamma",
                    "sublabel": "Access C",
                    "type": "switch",
                    "tier": 1,
                    "is_critical": False,
                    "zone": "CORE"
                },
                "host_alpha": {
                    "ip": "192.168.10.2/24",
                    "mac": "00:00:00:aa:bb:01",
                    "bandwidth": "100M",
                    "label": "Host Alpha",
                    "sublabel": "Client A",
                    "type": "host",
                    "zone": "CORE",
                    "attached_switch": "swA",
                    "attached_port": 1
                },
                "host_gamma": {
                    "ip": "192.168.10.3/24",
                    "mac": "00:00:00:aa:bb:02",
                    "bandwidth": "100M",
                    "label": "Host Gamma",
                    "sublabel": "Client C",
                    "type": "host",
                    "zone": "CORE",
                    "attached_switch": "swC",
                    "attached_port": 1
                }
            },
            "links": [
                {"src": "swA", "src_port": 1, "dst": "host_alpha", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 500},
                {"src": "swA", "src_port": 2, "dst": "swB", "dst_port": 1, "capacity": "1G", "delay": "2ms", "max_queue_size": 1000},
                {"src": "swB", "src_port": 2, "dst": "swC", "dst_port": 2, "capacity": "1G", "delay": "2ms", "max_queue_size": 1000},
                {"src": "swC", "src_port": 1, "dst": "host_gamma", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 500}
            ],
            "zones": {
                "CORE": {
                    "display_name": "Core Fabric",
                    "order": 1,
                    "color_theme": "purple",
                    "color_hex": "#8b5cf6"
                }
            },
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60
            }
        }
        is_valid, errors = validate_topology_metadata(arbitrary_topo)
        self.assertTrue(is_valid, f"Topo tùy ý hợp lệ phải pass validation, errors: {errors}")
        self.assertEqual(len(errors), 0)

    def test_10_gatekeeper_blocks_missing_queue_or_capacity(self):
        """
        TC-10: Runtime Gatekeeper phải chặn đứng nếu link thiếu max_queue_size hoặc capacity.
        """
        invalid_topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "zone": "Z1", "label": "S1", "sublabel": "S1", "tier": 1, "is_critical": False},
                "h1": {"ip": "10.0.0.1/24", "mac": "00:00:00:00:00:01", "bandwidth": "100M", "type": "host", "zone": "Z1", "label": "H1", "sublabel": "H1", "attached_switch": "1", "attached_port": 1}
            },
            "links": [
                # Thiếu trường max_queue_size và capacity
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "delay": "1ms"}
            ],
            "zones": {"Z1": {"display_name": "Z1", "order": 1, "color_theme": "blue", "color_hex": "#000"}}
        }
        is_valid, errors = validate_topology_metadata(invalid_topo)
        self.assertFalse(is_valid, "Phải reject topo thiếu capacity và max_queue_size")
        self.assertTrue(any("max_queue_size" in err or "capacity" in err for err in errors))


if __name__ == "__main__":
    unittest.main()
