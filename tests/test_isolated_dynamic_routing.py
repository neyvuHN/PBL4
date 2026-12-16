"""
================================================================================
Test Suite: Isolated Topology & Topology-Agnostic Routing (Bước 1 Tầng 1)
================================================================================
Kiểm thử cô lập toàn diện theo Kế hoạch kiểm thử Tầng 1 (L123-L128).
File này CHỈ in ra:
- Dữ liệu cấu hình đầu vào (Raw Inputs).
- Biến thực tế được runtime tính toán trả về (Runtime Outputs).
TUYỆT ĐỐI KHÔNG HARDCODE các chuỗi text kết luận 'PASS' hay 'chọn vì...' trong code.
"""

import unittest
from types import SimpleNamespace
from controller.routing.dijkstra import DijkstraRoutingStrategy
from controller.routing.least_loaded import LeastLoadedRoutingStrategy
from backend_ai.utils.topology_validator import validate_topology_metadata


def print_header(tc_id, title):
    print(f"\n{'='*80}")
    print(f"[{tc_id}] {title}")
    print(f"{'-'*80}")


class TestIsolatedTopologyRouting(unittest.TestCase):

    def setUp(self):
        self.dijkstra = DijkstraRoutingStrategy()
        self.least_loaded = LeastLoadedRoutingStrategy(max_extra_hops=2)

    def test_01_triangle_topology_arbitrary_node_names(self):
        """TC-1: Topo tam giác 3 switch không dùng tiền tố 's' (DPID: 101, 202, 303)."""
        print_header("TC-01", "Topo Tam Giác Độc Lập Nhãn Switch (Node-Agnostic Routing)")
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
        print(f"RAW_INPUT_LINKS = {context.links}")
        print(f"RAW_INPUT_COSTS = {context.link_costs}")
        print(f"SRC_DPID = 101, DST_DPID = 303")

        # Runtime tự tính toán
        actual_path = self.dijkstra.calculate_path(101, 303, context)

        print(f"ACTUAL_OUTPUT_PATH = {actual_path}")
        self.assertEqual(actual_path, [101, 202, 303])

    def test_02_loop_free_candidate_paths(self):
        """TC-2: Duyệt đường đi candidate loop-free trên đồ thị vòng 4 đỉnh (10, 20, 30, 40)."""
        print_header("TC-02", "Duyệt Đường Đi Loop-Free Trên Topo Vòng (Ring Topo)")
        links = {
            (10, 20): 1, (20, 10): 1,
            (20, 30): 2, (30, 20): 1,
            (30, 40): 2, (40, 30): 1,
            (10, 40): 2, (40, 10): 2,
        }
        print(f"RAW_INPUT_LINKS = {links}")
        print(f"SRC = 10, DST = 30, MAX_EXTRA_HOPS = 1")

        # Runtime tự tính toán
        actual_candidates = self.dijkstra.get_candidate_paths(10, 30, links, max_extra_hops=1)

        print(f"ACTUAL_OUTPUT_CANDIDATE_PATHS = {actual_candidates}")
        self.assertIn([10, 20, 30], actual_candidates)
        self.assertIn([10, 40, 30], actual_candidates)
        self.assertEqual(len(actual_candidates), 2)

    def test_03_least_loaded_bottleneck_avoidance(self):
        """TC-3: Tránh nút thắt cổ chai động (Least Bottleneck First)."""
        print_header("TC-03", "Tránh Nút Thắt Cổ Chai Động (Least-Loaded Dynamic Steering)")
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
                (1, 1): 5.0,
                (2, 2): 5.0,
                (1, 2): 90.0
            }
        )
        print(f"RAW_INPUT_CAPACITIES = {context.link_capacities}")
        print(f"RAW_INPUT_PORT_BW = {context.port_bandwidth_map}")

        # Runtime tự tính toán
        actual_path = self.least_loaded.calculate_path(1, 3, context)

        print(f"ACTUAL_OUTPUT_SELECTED_PATH = {actual_path}")
        self.assertEqual(actual_path, [1, 2, 3])

    def test_04_least_loaded_tie_breaking_by_residual_bandwidth(self):
        """TC-4: Hòa tải phân xử bằng băng thông còn trống (Tie-breaking by residual bandwidth)."""
        print_header("TC-04", "Hòa Tải Phân Xử Bằng Băng Thông Còn Trống (Tie-Breaking)")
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
                (1, 1): 10.0,
                (2, 2): 10.0,
                (1, 2): 50.0
            }
        )
        print(f"RAW_INPUT_CAPACITIES = {context.link_capacities}")
        print(f"RAW_INPUT_PORT_BW = {context.port_bandwidth_map}")

        # Runtime tự tính toán
        actual_path = self.least_loaded.calculate_path(1, 3, context)

        print(f"ACTUAL_OUTPUT_SELECTED_PATH = {actual_path}")
        self.assertEqual(actual_path, [1, 3])

    def test_05_fail_fast_missing_ospf_cost(self):
        """TC-5: Fail-Fast khi thiếu OSPF cost (Principle VIII & X)."""
        print_header("TC-05", "Fail-Fast Khi Thiếu Chi Phí OSPF (Principle VIII & X)")
        context = SimpleNamespace(
            links={(10, 20): 1, (20, 10): 1},
            link_costs={}
        )
        print(f"RAW_INPUT_LINKS = {context.links}")
        print(f"RAW_INPUT_LINK_COSTS = {context.link_costs}")

        # Runtime tự bắt ngoại lệ
        with self.assertRaises(KeyError) as ctx:
            self.dijkstra.calculate_path(10, 20, context)

        actual_exception_type = type(ctx.exception).__name__
        actual_exception_msg = str(ctx.exception)
        print(f"ACTUAL_RAISED_EXCEPTION_TYPE = {actual_exception_type}")
        print(f"ACTUAL_RAISED_EXCEPTION_MSG = {actual_exception_msg}")
        self.assertIn("Thiếu thông số OSPF Cost", actual_exception_msg)

    def test_06_fail_fast_missing_or_invalid_capacity(self):
        """TC-6: Fail-Fast khi thiếu hoặc sai dung lượng link (capacity <= 0)."""
        print_header("TC-06", "Fail-Fast Khi Dung Lượng Link <= 0 (Principle VIII & X)")
        context = SimpleNamespace(
            links={(10, 20): 1, (20, 10): 1},
            link_capacities={(10, 20): 0},
            link_costs={(10, 20): 10},
            port_bandwidth_map={(10, 1): 0.0}
        )
        print(f"RAW_INPUT_CAPACITIES = {context.link_capacities}")

        # Runtime tự bắt ngoại lệ
        with self.assertRaises(KeyError) as ctx:
            self.least_loaded.calculate_path(10, 20, context)

        actual_exception_type = type(ctx.exception).__name__
        actual_exception_msg = str(ctx.exception)
        print(f"ACTUAL_RAISED_EXCEPTION_TYPE = {actual_exception_type}")
        print(f"ACTUAL_RAISED_EXCEPTION_MSG = {actual_exception_msg}")
        self.assertIn("dung lượng băng thông", actual_exception_msg)

    def test_07_fail_fast_missing_link_port(self):
        """TC-7: Fail-Fast khi link tồn tại nhưng thiếu cổng trong context.links."""
        print_header("TC-07", "Fail-Fast Khi Thiếu Cổng Vật Lý (context.links)")
        context = SimpleNamespace(
            links={},
            link_capacities={(10, 20): 100.0},
            link_costs={(10, 20): 10},
            port_bandwidth_map={}
        )
        print(f"RAW_INPUT_LINKS = {context.links}")
        print(f"PATH_TO_EVALUATE = [10, 20]")

        # Runtime tự bắt ngoại lệ
        with self.assertRaises(KeyError) as ctx:
            self.least_loaded.evaluate_path([10, 20], context)

        actual_exception_type = type(ctx.exception).__name__
        actual_exception_msg = str(ctx.exception)
        print(f"ACTUAL_RAISED_EXCEPTION_TYPE = {actual_exception_type}")
        print(f"ACTUAL_RAISED_EXCEPTION_MSG = {actual_exception_msg}")
        self.assertIn("không tồn tại trong danh sách links", actual_exception_msg)

    def test_08_disjoint_graph_unreachable_destination(self):
        """TC-8: Đồ thị không liên thông / Đảo cô lập (Disjoint Graph)."""
        print_header("TC-08", "Xử Lý Đồ Thị Không Liên Thông (Disjoint / Unreachable)")
        context = SimpleNamespace(
            links={(1, 2): 1, (2, 1): 1, (98, 99): 1, (99, 98): 1},
            link_costs={(1, 2): 10, (2, 1): 10, (98, 99): 10, (99, 98): 10}
        )
        print(f"RAW_INPUT_LINKS = {context.links}")
        print(f"QUERY_PATH = (SRC=1, DST=99)")

        # Runtime tự tính toán
        actual_dijkstra = self.dijkstra.calculate_path(1, 99, context)
        actual_least_loaded = self.least_loaded.calculate_path(1, 99, context)

        print(f"ACTUAL_OUTPUT_DIJKSTRA = {actual_dijkstra}")
        print(f"ACTUAL_OUTPUT_LEAST_LOADED = {actual_least_loaded}")
        self.assertIsNone(actual_dijkstra)
        self.assertIsNone(actual_least_loaded)

    def test_09_runtime_gatekeeper_arbitrary_topology_validation(self):
        """TC-9: Runtime Gatekeeper xác thực topo bất kỳ 3 switch, 2 host."""
        print_header("TC-09", "Runtime Gatekeeper Xác Thực Topo Tùy Ý (Arbitrary Graph)")
        arbitrary_topo = {
            "version": "1.0.0",
            "devices": {
                "swA": {"dpid": "0000000000000101", "label": "Switch A", "sublabel": "SWA", "type": "switch", "tier": 1, "is_critical": False, "zone": "CORE"},
                "swB": {"dpid": "0000000000000202", "label": "Switch B", "sublabel": "SWB", "type": "switch", "tier": 1, "is_critical": False, "zone": "CORE"},
                "swC": {"dpid": "0000000000000303", "label": "Switch C", "sublabel": "SWC", "type": "switch", "tier": 1, "is_critical": False, "zone": "CORE"},
                "host_alpha": {"ip": "192.168.10.2/24", "mac": "00:00:00:aa:bb:01", "bandwidth": "100M", "label": "Host A", "sublabel": "HA", "type": "host", "zone": "CORE", "attached_switch": "swA", "attached_port": 1},
                "host_gamma": {"ip": "192.168.10.3/24", "mac": "00:00:00:aa:bb:02", "bandwidth": "100M", "label": "Host C", "sublabel": "HC", "type": "host", "zone": "CORE", "attached_switch": "swC", "attached_port": 1}
            },
            "links": [
                {"src": "swA", "src_port": 1, "dst": "host_alpha", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 500},
                {"src": "swA", "src_port": 2, "dst": "swB", "dst_port": 1, "capacity": "1G", "delay": "2ms", "max_queue_size": 1000},
                {"src": "swB", "src_port": 2, "dst": "swC", "dst_port": 2, "capacity": "1G", "delay": "2ms", "max_queue_size": 1000},
                {"src": "swC", "src_port": 1, "dst": "host_gamma", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 500}
            ],
            "zones": {"CORE": {"display_name": "Core Fabric", "order": 1, "color_theme": "purple", "color_hex": "#8b5cf6"}},
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60
            }
        }
        print(f"RAW_INPUT_DEVICES_COUNT = {len(arbitrary_topo['devices'])}")
        print(f"RAW_INPUT_LINKS_COUNT = {len(arbitrary_topo['links'])}")

        # Runtime tự thẩm định
        actual_is_valid, actual_errors = validate_topology_metadata(arbitrary_topo)

        print(f"ACTUAL_OUTPUT_IS_VALID = {actual_is_valid}")
        print(f"ACTUAL_OUTPUT_ERRORS = {actual_errors}")
        self.assertTrue(actual_is_valid)
        self.assertEqual(len(actual_errors), 0)

    def test_10_gatekeeper_blocks_missing_queue_or_capacity(self):
        """TC-10: Gatekeeper chặn đứng link thiếu max_queue_size hoặc capacity."""
        print_header("TC-10", "Runtime Gatekeeper Chặn Link Thiếu max_queue_size / capacity")
        invalid_topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "zone": "Z1", "label": "S1", "sublabel": "S1", "tier": 1, "is_critical": False},
                "h1": {"ip": "10.0.0.1/24", "mac": "00:00:00:00:00:01", "bandwidth": "100M", "type": "host", "zone": "Z1", "label": "H1", "sublabel": "H1", "attached_switch": "1", "attached_port": 1}
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "delay": "1ms"}
            ],
            "zones": {"Z1": {"display_name": "Z1", "order": 1, "color_theme": "blue", "color_hex": "#000000"}}
        }
        print(f"RAW_INPUT_INVALID_LINKS = {invalid_topo['links']}")

        # Runtime tự thẩm định
        actual_is_valid, actual_errors = validate_topology_metadata(invalid_topo)

        print(f"ACTUAL_OUTPUT_IS_VALID = {actual_is_valid}")
        print(f"ACTUAL_OUTPUT_ERRORS_COUNT = {len(actual_errors)}")
        print(f"ACTUAL_OUTPUT_ERRORS = {actual_errors}")
        self.assertFalse(actual_is_valid)
        self.assertTrue(any("max_queue_size" in err or "capacity" in err for err in actual_errors))


if __name__ == "__main__":
    unittest.main()
