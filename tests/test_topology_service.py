"""
Unit tests for Backend Topology Resolver & Metadata Engine (Phase 2).
Tests:
1. Loading and indexing metadata (zones, devices, links).
2. Merging raw topology with semantic metadata.
3. Zero-Config Fallback & Active Warning for unknown devices.
4. Active flow paths (PRIMARY / BACKUP rerouting).
5. FastAPI route get_network_topology() response schema validation.
"""

import os
import json
import unittest
from unittest.mock import MagicMock
from backend_ai.services.topology_service import TopologyService
from backend_ai.api.routes import get_network_topology, system_state
from backend_ai.schemas import TopologyResponse


# WARNING: HARDCODED / MOCK / FALLBACK - [TEST_FIXTURE_TOPOLOGY]
def _get_test_fixture_topology():
    """Tạo dữ liệu Topology giả lập dành riêng cho môi trường unit test."""
    switches = [{"dpid": f"{i:016x}", "dpid_int": i, "name": f"s{i}", "ports": []} for i in range(1, 18)]
    raw_links_spec = [
        (1, 3, 2, 1), (2, 2, 3, 1), (3, 2, 4, 1), (4, 2, 5, 1),
        (4, 3, 7, 7), (4, 4, 8, 7),
        (5, 2, 9, 5), (5, 3, 10, 5), (6, 4, 7, 1), (6, 5, 8, 1),
        (7, 2, 9, 6), (7, 3, 10, 6), (8, 2, 9, 7), (8, 3, 10, 7),
        (9, 4, 10, 4), (11, 4, 12, 1), (13, 4, 14, 1),
        (12, 2, 15, 1), (12, 3, 16, 1), (12, 4, 17, 1),
        (14, 2, 15, 2), (14, 3, 16, 2), (14, 4, 17, 2),
        (15, 3, 7, 4), (15, 4, 8, 4),
        (16, 3, 7, 5), (16, 4, 8, 5),
        (17, 3, 7, 6), (17, 4, 8, 6),
    ]
    links = [{
        "id": f"link_s{u}_p{u_port}_s{v}_p{v_port}",
        "pair_key": f"{min(u, v)}-{max(u, v)}",
        "source": f"s{u}", "target": f"s{v}",
        "src_dpid": f"{u:016x}", "src_dpid_int": u, "src_port": u_port, "src_name": f"s{u}-eth{u_port}",
        "dst_dpid": f"{v:016x}", "dst_dpid_int": v, "dst_port": v_port, "dst_name": f"s{v}-eth{v_port}",
        "is_bidirectional": True, "discovery_status": "EXPECTED"
    } for u, u_port, v, v_port in raw_links_spec]
    hosts_spec = [
        ("00:00:00:00:01:10", ["10.0.1.10"], 1, 1),
        ("00:00:00:00:01:20", ["10.0.1.20"], 1, 2),
        ("00:00:00:00:01:30", ["10.0.1.30"], 1, 4),
        ("00:00:00:00:03:10", ["10.0.3.10"], 6, 1),
        ("00:00:00:00:03:20", ["10.0.3.20"], 6, 2),
        ("00:00:00:00:03:30", ["10.0.3.30"], 6, 3),
        ("00:00:00:00:04:11", ["10.0.4.11"], 9, 1),
        ("00:00:00:00:04:12", ["10.0.4.12"], 9, 2),
        ("00:00:00:00:04:13", ["10.0.4.13"], 9, 3),
        ("00:00:00:00:04:21", ["10.0.4.21"], 10, 1),
        ("00:00:00:00:04:22", ["10.0.4.22"], 10, 2),
        ("00:00:00:00:04:23", ["10.0.4.23"], 10, 3),
        ("00:00:00:00:05:10", ["10.0.5.10"], 11, 1),
        ("00:00:00:00:05:20", ["10.0.5.20"], 11, 2),
        ("00:00:00:00:05:30", ["10.0.5.30"], 11, 3),
        ("00:00:00:00:06:10", ["10.0.6.10"], 13, 1),
        ("00:00:00:00:06:20", ["10.0.6.20"], 13, 2),
        ("00:00:00:00:06:30", ["10.0.6.30"], 13, 3),
    ]
    hosts = [{
        "mac": mac, "ipv4": ips,
        "attached_switch": f"s{dp_int}", "attached_dpid": f"{dp_int:016x}",
        "attached_dpid_int": dp_int, "attached_port": port_no
    } for mac, ips, dp_int, port_no in hosts_spec]
    return {
        "timestamp": 123456.0,
        "is_live_connected": True,
        "is_stale": False,
        "switches": switches,
        "links": links,
        "hosts": hosts,
        "raw_switches_count": len(switches),
        "raw_links_count": len(links),
        "raw_hosts_count": len(hosts)
    }


class TestTopologyService(unittest.TestCase):

    def setUp(self):
        self.service = TopologyService()
        self.service.monitor.get_raw_topology = MagicMock(return_value=_get_test_fixture_topology())
        self.service.monitor.is_connected = True
        self.service.monitor.get_active_probe_metrics = MagicMock(return_value={"links": {}})
        self.service.monitor.get_active_routes = MagicMock(return_value=[
            {"src_mac": "00:00:00:00:05:30", "dst_mac": "00:00:00:00:04:11", "path_dpids": [11, 12, 16, 7, 9]}
        ])
        from backend_ai.services.topology_service import topology_service as global_topology_service
        self.orig_global_get_raw = getattr(global_topology_service.monitor, "get_raw_topology", None)
        self.orig_global_is_connected = getattr(global_topology_service.monitor, "is_connected", False)
        self.orig_global_get_probe = getattr(global_topology_service.monitor, "get_active_probe_metrics", None)
        global_topology_service.monitor.get_raw_topology = MagicMock(return_value=_get_test_fixture_topology())
        global_topology_service.monitor.is_connected = True
        global_topology_service.monitor.get_active_probe_metrics = MagicMock(return_value={"links": {}})

    def tearDown(self):
        from backend_ai.services.topology_service import topology_service as global_topology_service
        if self.orig_global_get_raw:
            global_topology_service.monitor.get_raw_topology = self.orig_global_get_raw
        if self.orig_global_get_probe:
            global_topology_service.monitor.get_active_probe_metrics = self.orig_global_get_probe
        global_topology_service.monitor.is_connected = self.orig_global_is_connected

    def test_metadata_loaded(self):
        """Kiểm tra tệp topology_metadata.json được nạp đầy đủ."""
        self.assertGreater(len(self.service.zones_dict), 0)
        self.assertIn("DMZ", self.service.zones_dict)
        self.assertIn("DATA_CENTER", self.service.zones_dict)
        self.assertIn("WAN", self.service.zones_dict)

        # Kiểm tra chỉ mục tra cứu O(1)
        self.assertIn("s1", self.service.devices_by_id)
        self.assertIn("s12", self.service.devices_by_id)
        self.assertIn("h_web1", self.service.devices_by_id)
        self.assertIn("12-16", self.service.links_by_pair)

    def test_unified_topology_fallback_matching(self):
        """Kiểm tra hợp nhất topology mặc định với metadata chuẩn."""
        topo = self.service.get_unified_topology(active_path="PRIMARY", force_refresh=True)

        # Kiểm tra zones
        zone_ids = [z["id"] for z in topo["zones"]]
        self.assertIn("DMZ", zone_ids)
        self.assertIn("DATA_CENTER", zone_ids)
        self.assertIn("WAN", zone_ids)

        # Kiểm tra node s16 (WAN2)
        s16 = next((n for n in topo["nodes"] if n["id"] == "s16"), None)
        self.assertIsNotNone(s16)
        self.assertEqual(s16["zone"], "WAN")
        self.assertEqual(s16["type"], "wan")
        self.assertFalse(s16["is_unconfigured"])

        # Kiểm tra node s7 (Core)
        s7 = next((n for n in topo["nodes"] if n["id"] == "s7"), None)
        self.assertIsNotNone(s7)
        self.assertEqual(s7["zone"], "MAIN_OFFICE")
        self.assertEqual(s7["type"], "core")
        self.assertTrue(s7.get("is_critical"))

        # Kiểm tra host h_web1 (Server)
        web1 = next((n for n in topo["nodes"] if n["id"] == "h_web1"), None)
        self.assertIsNotNone(web1)
        self.assertEqual(web1["zone"], "DATA_CENTER")
        self.assertEqual(web1["type"], "server")

        # Kiểm tra link profile 12-16
        link_wan = next((l for l in topo["links"] if l["source"] == "s12" and l["target"] == "s16"), None)
        self.assertIsNotNone(link_wan)
        self.assertEqual(link_wan["capacity"], "50M")
        self.assertEqual(link_wan["delay"], "10ms")

        # Kiểm tra Active Flow Paths (DEFAULT_PATH)
        self.assertEqual(len(topo["active_flow_paths"]), 1)
        flow = topo["active_flow_paths"][0]
        self.assertEqual(flow["state"], "DEFAULT_PATH")
        path_switches = [step["to"] for step in flow["links"]]
        self.assertIn("s16", path_switches)

    def test_zero_config_fallback_and_warnings(self):
        """Kiểm tra luật Zero-Config Fallback & Cảnh báo chủ động khi có thiết bị chưa khai báo."""
        # Giả lập Controller phát hiện switch s99 lạ và host lạ
        mock_raw_topo = {
            "timestamp": 1234567.89,
            "is_live_connected": True,
            "is_stale": False,
            "switches": [
                {
                    "dpid": "0000000000000099",
                    "dpid_int": 99,
                    "name": "s99",
                    "ports": [{"port_no": 1, "name": "s99-eth1", "hw_addr": "00:00:00:00:00:99"}]
                }
            ],
            "links": [],
            "hosts": [
                {
                    "mac": "aa:bb:cc:dd:ee:ff",
                    "ipv4": ["192.168.99.10"],
                    "attached_switch": "s99",
                    "attached_port": 1
                }
            ],
            "raw_switches_count": 1,
            "raw_links_count": 0,
            "raw_hosts_count": 1
        }

        mock_monitor = MagicMock()
        mock_monitor.get_raw_topology.return_value = mock_raw_topo

        custom_service = TopologyService(monitor=mock_monitor)
        topo = custom_service.get_unified_topology(force_refresh=True)

        # Kiểm tra cảnh báo (warnings)
        self.assertGreaterEqual(len(topo["warnings"]), 1)
        self.assertTrue(any("s99" in w for w in topo["warnings"]))

        # Kiểm tra node s99 được fallback về UNASSIGNED và có viền cảnh báo
        s99 = next((n for n in topo["nodes"] if n["id"] == "s99"), None)
        self.assertIsNotNone(s99)
        self.assertTrue(s99["is_unconfigured"])
        self.assertEqual(s99["zone"], "UNASSIGNED")
        self.assertEqual(s99["label"], "Switch-99")
        self.assertIsNotNone(s99.get("warning_message"))

        # Kiểm tra host lạ
        unknown_host = next((n for n in topo["nodes"] if n.get("mac") == "aa:bb:cc:dd:ee:ff"), None)
        self.assertIsNotNone(unknown_host)
        self.assertTrue(unknown_host["is_unconfigured"])
        self.assertEqual(unknown_host["zone"], "UNASSIGNED")

    def test_active_flow_paths_rerouting(self):
        """Kiểm tra thay đổi luồng chuyển động khi AI chuyển sang tuyến BACKUP."""
        # Chế độ BACKUP: SDN Controller chuyển luồng qua switch s17 (WAN3 Backup)
        self.service.monitor.get_active_routes = MagicMock(return_value=[
            {"src_mac": "00:00:00:00:05:30", "dst_mac": "00:00:00:00:04:11", "path_dpids": [11, 12, 17, 7, 9]}
        ])
        topo_backup = self.service.get_unified_topology(active_path="17", force_refresh=True)
        flow_backup = topo_backup["active_flow_paths"][0]
        self.assertEqual(flow_backup["routing_state"], "STEERED")
        self.assertEqual(flow_backup["state"], "STEERED_PATH")
        self.assertIsNone(flow_backup["highlight_color"])
        path_switches = [step["to"] for step in flow_backup["links"]]
        self.assertIn("s17", path_switches)  # Qua WAN3

    def test_fastapi_route_and_schema_validation(self):
        """Kiểm tra endpoint get_network_topology() trả về payload khớp chuẩn Pydantic TopologyResponse."""
        import asyncio
        system_state["active_path_id"] = "16"
        system_state["routing_state"] = "DEFAULT"
        response_data = asyncio.run(get_network_topology())

        # Kiểm tra validate thành công qua Pydantic schema
        validated_response = TopologyResponse(**response_data)
        self.assertIsInstance(validated_response, TopologyResponse)
        self.assertGreater(len(validated_response.nodes), 0)
        self.assertGreater(len(validated_response.links), 0)
        self.assertGreater(len(validated_response.zones), 0)

    def test_multi_flow_path_tracing_when_remote_site_b_active(self):
        """Kiểm tra khi có lưu lượng thực tế tại Remote Site B (h_b1 -> s13), hệ thống tự động sinh active_flow_b màu tím."""
        # Giả lập monitor đo được traffic trên port của switch s13 và controller ghi nhận 2 route
        mock_monitor = MagicMock()
        mock_monitor.get_raw_topology.return_value = _get_test_fixture_topology()
        mock_monitor.get_active_routes.return_value = [
            {"src_mac": "00:00:00:00:05:30", "dst_mac": "00:00:00:00:04:11", "path_dpids": [11, 12, 16, 7, 9]},
            {"src_mac": "00:00:00:00:06:10", "dst_mac": "00:00:00:00:04:11", "path_dpids": [13, 14, 16, 7, 9]}
        ]
        mock_monitor.get_network_telemetry.return_value = {
            "max_bandwidth_mbps": 40.0,
            "active_switches": 17,
            "is_connected": True,
            "packet_loss": 0.0,
            "port_bandwidth_map": {
                "s13_1": 40.0,
                "s13_4": 40.0,
                "s14_1": 40.0
            }
        }
        mock_monitor.get_port_bandwidth.side_effect = lambda dpid, port: 40.0 if any(k in str(dpid).lower() for k in ("13", "14", "s13", "s14", "000d", "000e")) else 0.0

        custom_service = TopologyService(monitor=mock_monitor)
        topo = custom_service.get_unified_topology(force_refresh=True)

        # Kiểm tra có 2 active flow: Site A và Site B
        self.assertEqual(len(topo["active_flow_paths"]), 2)
        flow_ids = [f["flow_id"] for f in topo["active_flow_paths"]]
        self.assertIn("flow_h_traf_a_to_h_web1", flow_ids)
        self.assertIn("flow_h_b1_to_h_web1", flow_ids)

        flow_b = next(f for f in topo["active_flow_paths"] if f["source"] == "h_b1")
        self.assertEqual(flow_b["routing_state"], "DEFAULT")
        self.assertEqual(flow_b["state"], "DEFAULT_PATH")
        self.assertIsNone(flow_b["highlight_color"])  # Không trộn màu Zone REMOTE_B lên trạng thái đường đi

    def test_dynamic_transit_path_discovery(self):
        """Phase 2: Kiểm tra discover_transit_paths() tự động tìm ra 3 tuyến WAN và default_path_id từ đồ thị."""
        discovery = self.service.discover_transit_paths()
        paths = discovery["paths"]
        sorted_paths = discovery["sorted_paths"]
        default_path_id = discovery["default_path_id"]

        # Kiểm tra tìm thấy 3 transit switch (15, 16, 17)
        self.assertEqual(len(paths), 3)
        self.assertIn("15", paths)
        self.assertIn("16", paths)
        self.assertIn("17", paths)

        # Kiểm tra default_path_id tự động được chọn là tuyến có OSPF cost thấp nhất (switch 16: 50M, 10ms)
        self.assertEqual(default_path_id, "16")
        self.assertEqual(sorted_paths[0]["path_id"], "16")
        self.assertLess(paths["16"]["ospf_cost"], paths["15"]["ospf_cost"])
        self.assertLess(paths["15"]["ospf_cost"], paths["17"]["ospf_cost"])

        # Kiểm tra get_path_steering_plan trả về rules đối xứng 2 chiều
        # (1 forward rule tại Edge SW A s12, 2 reverse rules tại Core s7 và s8)
        plan_default = self.service.get_path_steering_plan(default_path_id)
        self.assertEqual(plan_default["path_id"], "16")
        self.assertEqual(len(plan_default["forward_rules"]), 1)
        self.assertEqual(plan_default["forward_rules"][0]["dpid"], "12")
        self.assertEqual(len(plan_default["reverse_rules"]), 2)
        rev_dpids = {r["dpid"] for r in plan_default["reverse_rules"]}
        self.assertEqual(rev_dpids, {"7", "8"})

        plan_17 = self.service.get_path_steering_plan("17")
        self.assertEqual(plan_17["path_id"], "17")
        self.assertEqual(len(plan_17["forward_rules"]), 1)
        self.assertEqual(plan_17["forward_rules"][0]["dpid"], "12")
        self.assertEqual(len(plan_17["reverse_rules"]), 2)

        plan_15 = self.service.get_path_steering_plan("15")
        self.assertEqual(plan_15["path_id"], "15")

    def test_arbitrary_topology_dynamic_discovery_zero_hardcoding(self):
        """
        Principle XI & Phase 2: Kiểm chứng tính tổng quát trên Topology tùy ý (Zero-Code-Modification).
        Tạo một topology mới hoàn toàn với các switch mang ID lạ (s50, s60, s101, s102, s103)
        và chứng minh hệ thống tự động tìm đúng default_path_id và steering rules mà không cần sửa code.
        """
        import tempfile
        arbitrary_metadata = {
            "devices": {
                "50": {"dpid": "0000000000000032", "label": "Edge SW Alpha", "type": "switch", "zone": "BRANCH"},
                "60": {"dpid": "000000000000003c", "label": "Core SW Beta", "type": "core", "zone": "HQ"},
                "101": {"dpid": "0000000000000065", "label": "WAN HighSpeed", "type": "wan", "zone": "WAN"},
                "102": {"dpid": "0000000000000066", "label": "WAN Standard", "type": "wan", "zone": "WAN"},
                "103": {"dpid": "0000000000000067", "label": "WAN Slow", "type": "wan", "zone": "WAN"}
            },
            "links": [
                {"src": 50, "src_port": 1, "dst": 101, "dst_port": 1, "capacity": "100M", "delay": "5ms"},
                {"src": 101, "src_port": 2, "dst": 60, "dst_port": 1, "capacity": "100M", "delay": "5ms"},
                {"src": 50, "src_port": 2, "dst": 102, "dst_port": 1, "capacity": "40M", "delay": "10ms"},
                {"src": 102, "src_port": 2, "dst": 60, "dst_port": 2, "capacity": "40M", "delay": "10ms"},
                {"src": 50, "src_port": 3, "dst": 103, "dst_port": 1, "capacity": "10M", "delay": "50ms"},
                {"src": 103, "src_port": 2, "dst": 60, "dst_port": 3, "capacity": "10M", "delay": "50ms"}
            ],
            "zones": {}
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
            json.dump(arbitrary_metadata, tf)
            temp_path = tf.name

        try:
            arb_service = TopologyService(metadata_path=temp_path)
            discovery = arb_service.discover_transit_paths()

            # Phải tự động tìm ra 3 transit switches (101, 102, 103)
            self.assertEqual(len(discovery["paths"]), 3)
            self.assertIn("101", discovery["paths"])
            self.assertIn("102", discovery["paths"])
            self.assertIn("103", discovery["paths"])

            # Tuyến default_path_id BẮT BUỘC phải là switch 101 (100M, 5ms -> OSPF cost thấp nhất)
            self.assertEqual(discovery["default_path_id"], "101")

            # Tuyến nắn luồng sang 102 giữa Edge SW 50 và Core SW 60:
            # forward_rules phải ra switch 50 port 2, reverse_rules ra switch 60 port 2
            plan_102 = arb_service.get_path_steering_plan("102", source_id="50", target_id="60")
            self.assertEqual(plan_102["path_id"], "102")
            self.assertEqual(plan_102["forward_rules"][0]["dpid"], "50")
            self.assertEqual(plan_102["forward_rules"][0]["target_port"], 2)
            self.assertEqual(plan_102["reverse_rules"][0]["dpid"], "60")
            self.assertEqual(plan_102["reverse_rules"][0]["target_port"], 2)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_downstream_and_interbranch_steering_rules(self):
        """
        Principle XI & Phase 2: Kiểm chứng luồng đi ngược chiều (Downstream: DC -> Branch)
        và luồng đi ngang (Inter-branch: Branch A -> Branch B).
        Chứng minh:
        - Downstream (DC -> Branch): Forward rules tự động ở Core, Reverse rules tự động ở Edge.
        - Inter-branch (Branch A -> Branch B): Forward rules ở Edge A, Reverse rules ở Edge B (không qua Core).
        """
        # 1. Downstream (DC h_web1 -> Branch h_traf_a)
        plan_downstream = self.service.get_path_steering_plan(
            target_path="17",
            source_id="h_web1",
            target_id="h_traf_a"
        )
        forward_dpids = {r["dpid"] for r in plan_downstream["forward_rules"]}
        reverse_dpids = {r["dpid"] for r in plan_downstream["reverse_rules"]}

        # Chiều đi xuất phát từ DC: forward rules BẮT BUỘC nằm ở Core (7 hoặc 8)
        self.assertTrue(any(dp in ("7", "8") for dp in forward_dpids))
        # Chiều về đích đến là Branch: reverse rules BẮT BUỘC nằm ở Edge (12 hoặc 11)
        self.assertTrue(any(dp in ("12", "11") for dp in reverse_dpids))

        # 2. Inter-branch (Branch A h_traf_a -> Branch B h_b1)
        plan_interbranch = self.service.get_path_steering_plan(
            target_path="17",
            source_id="h_traf_a",
            target_id="h_b1"
        )
        fwd_branch_dpids = {r["dpid"] for r in plan_interbranch["forward_rules"]}
        rev_branch_dpids = {r["dpid"] for r in plan_interbranch["reverse_rules"]}

        # Chiều đi từ Branch A: forward rules nằm ở Edge A (12)
        self.assertIn("12", fwd_branch_dpids)
        # Chiều về từ Branch B: reverse rules nằm ở Edge B (14)
        self.assertIn("14", rev_branch_dpids)
        # Core (7, 8) TUYỆT ĐỐI không bị gán nhầm vào inter-branch
        self.assertNotIn("7", fwd_branch_dpids)
        self.assertNotIn("7", rev_branch_dpids)

    def test_ecmp_deterministic_tie_breaker(self):
        """
        Nguy cơ 1: Kiểm chứng cơ chế phá vỡ thế hòa (Tie-breaker) tất định khi 2 path
        có cùng OSPF cost và cùng capacity, tránh hiện tượng route flapping.
        """
        import tempfile
        ecmp_metadata = {
            "devices": {
                "1": {"dpid": "0000000000000001", "label": "Edge SW", "type": "switch"},
                "2": {"dpid": "0000000000000002", "label": "Core SW", "type": "core"},
                "20": {"dpid": "0000000000000014", "label": "WAN Path Z", "type": "wan"},
                "10": {"dpid": "000000000000000a", "label": "WAN Path A", "type": "wan"}
            },
            "links": [
                {"src": 1, "src_port": 1, "dst": 10, "dst_port": 1, "capacity": "50M", "delay": "10ms"},
                {"src": 10, "src_port": 2, "dst": 2, "dst_port": 1, "capacity": "50M", "delay": "10ms"},
                {"src": 1, "src_port": 2, "dst": 20, "dst_port": 1, "capacity": "50M", "delay": "10ms"},
                {"src": 20, "src_port": 2, "dst": 2, "dst_port": 2, "capacity": "50M", "delay": "10ms"}
            ],
            "zones": {}
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
            json.dump(ecmp_metadata, tf)
            temp_path = tf.name

        try:
            ecmp_service = TopologyService(metadata_path=temp_path)
            disc = ecmp_service.discover_transit_paths(source_id="1", target_id="2")
            # Cả 2 path 10 và 20 có cost và capacity y hệt nhau -> Tie-breaker theo str(path_id)
            # '10' < '20' theo thứ tự từ điển chuỗi
            self.assertEqual(disc["default_path_id"], "10")
            self.assertEqual(disc["sorted_paths"][0]["path_id"], "10")
            self.assertEqual(disc["sorted_paths"][1]["path_id"], "20")
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_network_partition_guard(self):
        """
        Nguy cơ 3: Kiểm chứng xử lý an toàn khi đồ thị bị phân mảnh/chia cắt (Network Partition).
        Không tìm thấy đường đi giữa src và dst, default_path_id phải là None và không gây crash.
        """
        import tempfile
        partition_metadata = {
            "devices": {
                "1": {"dpid": "0000000000000001", "label": "Island SW A", "type": "switch"},
                "2": {"dpid": "0000000000000002", "label": "Island SW B", "type": "switch"}
            },
            "links": [],  # Không có liên kết nào giữa 1 và 2
            "zones": {}
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
            json.dump(partition_metadata, tf)
            temp_path = tf.name

        try:
            part_service = TopologyService(metadata_path=temp_path)
            disc = part_service.discover_transit_paths(source_id="1", target_id="2")
            self.assertIsNone(disc["default_path_id"])
            self.assertEqual(len(disc["sorted_paths"]), 0)

            plan = part_service.get_path_steering_plan(target_path_id="10", source_id="1", target_id="2")
            self.assertEqual(plan["forward_rules"], [])
            self.assertEqual(plan["reverse_rules"], [])
            self.assertIsNone(plan["path_id"])
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_get_active_path_metrics_live_and_idle(self):
        """
        Kiểm tra get_active_path_metrics tính toán động chính xác:
        1. Chế độ Live Flow: tính từ OpenFlow rules của Ryu Monitor.
        2. Chế độ Idle / Offline: tính từ đồ thị transit metadata (discover_transit_paths).
        """
        # 1. Chế độ Live Flow qua WAN2 (s16)
        self.service.monitor.get_active_routes = MagicMock(return_value=[
            {"src_mac": "00:00:00:00:05:30", "dst_mac": "00:00:00:00:04:11", "path_dpids": [11, 12, 16, 7, 9]}
        ])
        latency, cap = self.service.get_active_path_metrics(active_path_id="16")
        self.assertGreater(cap, 0.0)
        self.assertGreater(latency, 0.0)

        # 2. Chế độ Idle (chưa có flow trong OpenFlow table)
        self.service.monitor.get_active_routes = MagicMock(return_value=[])
        # Truy vấn tuyến 17 (WAN3) khi idle
        idle_latency_17, idle_cap_17 = self.service.get_active_path_metrics(active_path_id="17")
        self.assertGreater(idle_cap_17, 0.0)
        self.assertGreater(idle_latency_17, 0.0)

        # Truy vấn tuyến mặc định (default_path_id) khi không truyền path_id
        idle_latency_def, idle_cap_def = self.service.get_active_path_metrics()
        self.assertGreater(idle_cap_def, 0.0)
        self.assertGreater(idle_latency_def, 0.0)

    def test_get_active_path_link_keys_polymorphic_dpid(self):
        """
        Kiểm tra get_active_path_link_keys trích xuất link keys chuẩn:
        - Xử lý được DPID đa hình ('s12', '16', 7, '0x09')
        - Tự động fallback sang transit graph khi không có live flow
        """
        # 1. Chế độ Live Flow
        self.service.monitor.get_active_routes = MagicMock(return_value=[
            {"src_mac": "00:00:00:00:05:30", "dst_mac": "00:00:00:00:04:11", "path_dpids": [11, 12, 16, 7, 9]}
        ])
        keys = self.service.get_active_path_link_keys(active_path_id="16")
        self.assertIn("12-16", keys)
        self.assertIn("7-16", keys)
        self.assertNotIn("7-9", keys)
        self.assertNotIn("11-12", keys)

        # 2. Chế độ Idle Fallback
        self.service.monitor.get_active_routes = MagicMock(return_value=[])
        idle_keys = self.service.get_active_path_link_keys(active_path_id="17")
        self.assertTrue(len(idle_keys) > 0)
        # Các key phải có dạng 'X-Y' với X < Y
        for k in idle_keys:
            parts = k.split("-")
            self.assertEqual(len(parts), 2)
            self.assertTrue(int(parts[0]) <= int(parts[1]))

    def test_node_load_percent_uses_max_incident_link_utilization(self):
        """
        Kiểm tra node['load_percent'] phải bằng max(traffic_i / capacity_i) * 100% trên các link kề,
        không bị pha loãng khi node nối cả link 1000M (0 Mbps) lẫn link 50M (45 Mbps -> 90.0%).
        """
        import tempfile
        hetero_metadata = {
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.6},
            "zones": {
                "Z1": {"display_name": "Zone 1", "order": 1, "color_hex": "#3b82f6"}
            },
            "devices": {
                "1": {"dpid": "0000000000000001", "label": "SW1", "type": "switch", "zone": "Z1", "tier": 1},
                "2": {"dpid": "0000000000000002", "label": "SW2", "type": "switch", "zone": "Z1", "tier": 2},
                "3": {"dpid": "0000000000000003", "label": "SW3", "type": "switch", "zone": "Z1", "tier": 3}
            },
            "links": [
                {"src": "1", "dst": "2", "src_port": 1, "dst_port": 1, "capacity": "1000M", "delay": "1ms"},
                {"src": "2", "dst": "3", "src_port": 2, "dst_port": 1, "capacity": "50M", "delay": "10ms"}
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
            json.dump(hetero_metadata, tf)
            temp_path = tf.name

        try:
            svc = TopologyService(metadata_path=temp_path)
            svc.monitor = MagicMock()
            svc.monitor.is_connected = True
            svc.monitor.get_raw_topology.return_value = {
                "is_live_connected": True,
                "switches": [
                    {"name": "s1", "dpid": "0000000000000001", "dpid_int": 1},
                    {"name": "s2", "dpid": "0000000000000002", "dpid_int": 2},
                    {"name": "s3", "dpid": "0000000000000003", "dpid_int": 3},
                ],
                "links": [
                    {"source": "s1", "target": "s2", "src_dpid": "0000000000000001", "dst_dpid": "0000000000000002", "src_dpid_int": 1, "dst_dpid_int": 2, "src_port": 1, "dst_port": 1},
                    {"source": "s2", "target": "s3", "src_dpid": "0000000000000002", "dst_dpid": "0000000000000003", "src_dpid_int": 2, "dst_dpid_int": 3, "src_port": 2, "dst_port": 1},
                ],
                "hosts": []
            }
            svc.monitor.get_active_routes.return_value = []
            svc.monitor.get_active_probe_metrics.return_value = {"links": {}}
            svc.monitor.get_port_bandwidth.side_effect = (
                lambda dpid, port: 45.0 if (str(dpid).endswith("2") and int(port) == 2) else 0.0
            )
            svc.monitor.get_port_utilization.side_effect = (
                lambda dpid, port: 90.0 if (str(dpid).endswith("2") and int(port) == 2) else 0.0
            )

            topo = svc.get_unified_topology()
            nodes_by_id = {n["id"]: n for n in topo["nodes"]}
            self.assertEqual(nodes_by_id["s1"]["load_percent"], 0.0)
            self.assertEqual(nodes_by_id["s2"]["load_percent"], 90.0)
            self.assertEqual(nodes_by_id["s3"]["load_percent"], 90.0)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_host_to_switch_links_match_canonical_switch_node_ids(self):
        """Regression test (Lỗi #1): 100% host-to-switch link targets must match switch node IDs."""
        topo = self.service.get_unified_topology()
        node_ids = {n["id"] for n in topo["nodes"]}
        host_links = [lk for lk in topo["links"] if lk["discovery_status"] == "CONFIGURED"]
        self.assertGreater(len(host_links), 0)
        for lk in host_links:
            self.assertIn(lk["source"], node_ids, f"Link source '{lk['source']}' not found in nodes")
            self.assertIn(lk["target"], node_ids, f"Link target '{lk['target']}' not found in nodes")

    def test_get_unified_topology_fetches_probe_metrics_once_per_call(self):
        """get_unified_topology() chỉ gọi get_active_probe_metrics() đúng 1 lần dù có nhiều links."""
        self.service.monitor.get_active_probe_metrics.reset_mock()
        self.service.get_unified_topology()
        self.assertEqual(self.service.monitor.get_active_probe_metrics.call_count, 1)

    def test_get_active_path_link_keys_collects_multi_branch_transit_flows(self):
        """Khi nhiều chi nhánh cùng đi qua tuyến 16, gom đủ toàn bộ link của 16 mà không lấy link access."""
        self.service.monitor.get_active_routes = MagicMock(return_value=[
            {"src_mac": "00:00:00:00:05:10", "dst_mac": "00:00:00:00:04:11", "path_dpids": [11, 12, 16, 7, 9]},
            {"src_mac": "00:00:00:00:06:10", "dst_mac": "00:00:00:00:04:22", "path_dpids": [13, 14, 16, 8, 10]},
        ])
        keys = self.service.get_active_path_link_keys(active_path_id="16")
        self.assertEqual(set(keys), {"12-16", "7-16", "14-16", "8-16"})

    def test_down_links_preserved_when_absent_from_lldp_and_steered_overlay(self):
        """Bảo toàn link DOWN khi LLDP đã xóa, overlay STEERED path, và is_congested dùng scaled cap."""
        # Xóa link 12-16 khỏi raw_topo để giả lập LLDP đã hết hạn giữ link đứt
        raw_base = self.service.monitor.get_raw_topology.return_value
        raw_without_12_16 = dict(raw_base)
        raw_without_12_16["links"] = [
            lk for lk in raw_base["links"]
            if {str(lk.get("src_dpid_int")), str(lk.get("dst_dpid_int"))} != {"12", "16"}
        ]
        self.service.monitor.get_raw_topology.return_value = raw_without_12_16

        # Áp dụng runtime scaled capacity 75M lên s12-s17 trong khi port_utilization bị stale > 85%
        self.service.apply_scaled_link_capacities([
            {"pair_key": "12-17", "src": "s12", "src_port": 5, "dst": "s17", "dst_port": 2, "rate_mbps": 75.0, "baseline_capacity_mbps": 35.0}
        ])
        self.service.monitor.get_port_bandwidth = MagicMock(
            side_effect=lambda dpid, port: 48.0 if str(dpid).endswith("12") and int(port) == 5 else 0.0
        )
        self.service.monitor.get_port_utilization = MagicMock(
            side_effect=lambda dpid, port: 96.0 if str(dpid).endswith("12") and int(port) == 5 else 0.0
        )
        try:
            topo = self.service.get_unified_topology(
                active_path="17",
                routing_state="STEERED",
                steered_match={"ipv4_src": "10.0.5.30", "ipv4_dst": "10.0.4.11"},
                down_links=[["s12", "s16"]],
            )
            down_12_16 = [
                lk for lk in topo["links"]
                if {lk["source"], lk["target"]} == {"s12", "s16"}
            ]
            self.assertEqual(len(down_12_16), 1)
            self.assertEqual(down_12_16[0]["discovery_status"], "DOWN")
            self.assertEqual(down_12_16[0]["current_traffic_mbps"], 0.0)

            link_12_17 = next(lk for lk in topo["links"] if {lk["source"], lk["target"]} == {"s12", "s17"})
            self.assertEqual(link_12_17["capacity"], "75M")
            self.assertFalse(link_12_17["is_congested"])

            self.assertEqual(len(topo["active_flow_paths"]), 1)
            steered_flow = topo["active_flow_paths"][0]
            self.assertEqual(steered_flow["routing_state"], "STEERED")
            self.assertEqual(steered_flow["active_path_id"], "17")
            self.assertIn("s17", steered_flow["path_nodes"])
        finally:
            self.service.clear_scaled_link_capacities()

    def test_ospf_cost_uses_ssot_reference_bandwidth_and_rejects_invalid_capacity(self):
        """Kiểm chứng TopologyService dùng reference_bandwidth_mbps từ metadata (không hardcode 1000.0) và fail-fast nếu link <= 0M."""
        import tempfile
        custom_meta = {
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60,
                "reference_bandwidth_mbps": 200.0,
            },
            "devices": {
                "1": {"dpid": "0000000000000001", "label": "SW1", "type": "switch"},
                "2": {"dpid": "0000000000000002", "label": "SW2", "type": "wan"},
                "3": {"dpid": "0000000000000003", "label": "SW3", "type": "switch"},
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "2", "dst_port": 1, "capacity": "100M", "delay": "5ms"},
                {"src": "2", "src_port": 2, "dst": "3", "dst_port": 1, "capacity": "100M", "delay": "5ms"},
            ],
            "zones": {},
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
            json.dump(custom_meta, tf)
            tmp_path = tf.name
        try:
            svc = TopologyService(metadata_path=tmp_path)
            disc = svc.discover_transit_paths(source_id="1", target_id="3")
            # Mỗi chặng: (200.0 / 100.0) + 5.0 = 7.0 -> 2 chặng = 14.0
            self.assertEqual(disc["paths"]["2"]["ospf_cost"], 14.0)

            bad_meta = json.loads(json.dumps(custom_meta))
            bad_meta["links"][0]["capacity"] = "0M"
            svc.metadata = bad_meta
            with self.assertRaises(ValueError):
                svc.discover_transit_paths(source_id="1", target_id="3")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


if __name__ == "__main__":
    unittest.main()
