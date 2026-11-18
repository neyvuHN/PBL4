"""
Unit tests for Backend Topology Resolver & Metadata Engine (Phase 2).
Tests:
1. Loading and indexing metadata (zones, devices, link_profiles).
2. Merging raw topology with semantic metadata.
3. Zero-Config Fallback & Active Warning for unknown devices.
4. Active flow paths (PRIMARY / BACKUP rerouting).
5. FastAPI route get_network_topology() response schema validation.
"""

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
        self.service.monitor.get_active_routes = MagicMock(return_value=[
            {"src_mac": "00:00:00:00:05:30", "dst_mac": "00:00:00:00:04:11", "path_dpids": [11, 12, 16, 7, 9]}
        ])
        from backend_ai.services.topology_service import topology_service as global_topology_service
        self.orig_global_get_raw = getattr(global_topology_service.monitor, "get_raw_topology", None)
        self.orig_global_is_connected = getattr(global_topology_service.monitor, "is_connected", False)
        global_topology_service.monitor.get_raw_topology = MagicMock(return_value=_get_test_fixture_topology())
        global_topology_service.monitor.is_connected = True

    def tearDown(self):
        from backend_ai.services.topology_service import topology_service as global_topology_service
        if self.orig_global_get_raw:
            global_topology_service.monitor.get_raw_topology = self.orig_global_get_raw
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
        self.assertIn("12-16", self.service.link_profiles)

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

        # Kiểm tra Active Flow Paths (PRIMARY)
        self.assertEqual(len(topo["active_flow_paths"]), 1)
        flow = topo["active_flow_paths"][0]
        self.assertEqual(flow["state"], "NORMAL_PRIMARY")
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
        topo_backup = self.service.get_unified_topology(active_path="BACKUP", force_refresh=True)
        flow_backup = topo_backup["active_flow_paths"][0]
        self.assertEqual(flow_backup["state"], "REROUTED_BACKUP")
        self.assertEqual(flow_backup["highlight_color"], "#f97316")
        path_switches = [step["to"] for step in flow_backup["links"]]
        self.assertIn("s17", path_switches)  # Qua WAN3 Backup

    def test_fastapi_route_and_schema_validation(self):
        """Kiểm tra endpoint get_network_topology() trả về payload khớp chuẩn Pydantic TopologyResponse."""
        system_state["active_path"] = "PRIMARY"
        response_data = get_network_topology()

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
        self.assertEqual(flow_b["highlight_color"], "#a855f7")  # Màu tím của Remote Site B


if __name__ == "__main__":
    unittest.main()
