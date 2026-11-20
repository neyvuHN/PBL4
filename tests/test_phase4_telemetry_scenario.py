"""
Unit Test Suite: Phase 4 Dynamic Telemetry Client & Scenario Engine Verification
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md) - Principle VIII, IX, X, XI:
1. Không hardcode PRIMARY/BACKUP trong client.py và scenario_engine.py.
2. Ánh xạ động danh sách cổng và profile theo từng path_id.
3. detect_active_path_profile() và _determine_active_path() trả về path_id thực tế trên đồ thị.
4. Chứng minh hệ thống hoạt động 100% không cần sửa code trên một Topology bất kỳ (Arbitrary Topology Proof).
"""

import os
import sys
import json
import tempfile
import unittest
from unittest.mock import MagicMock, patch

current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.abspath(os.path.join(current_dir, ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from controller.client import ControllerClient
from network.scenario_engine import ScenarioEngine
from backend_ai.schemas import TelemetryData


class TestPhase4TelemetryClient(unittest.TestCase):
    """Kiểm thử ControllerClient với kiến trúc đa đường động (Phase 4)."""

    def setUp(self):
        self.client = ControllerClient()

    def test_01_wan_profiles_dynamic_and_topology_agnostic(self):
        """Xác thực wan_profiles nạp động các tuyến trung chuyển từ đồ thị, không phụ thuộc chuỗi backup."""
        profiles = self.client.wan_profiles
        self.assertIsInstance(profiles, dict)
        self.assertGreaterEqual(len(profiles), 2, "Topology hiện tại phải có ít nhất 2 tuyến WAN/transit")
        
        # Kiểm tra các trường chuẩn hóa trong profile
        for path_id, prof in profiles.items():
            self.assertIn("path_id", prof)
            self.assertIn("bw", prof)
            self.assertIn("delay", prof)
            self.assertIn("ospf_cost", prof)
            self.assertIn("is_default", prof)
            self.assertGreater(prof["bw"], 0.0, f"Băng thông tuyến {path_id} phải > 0")

        # Xác nhận có đúng một tuyến mặc định (default path) được bầu chọn
        default_paths = [p for p in profiles.values() if p["is_default"]]
        self.assertEqual(len(default_paths), 1, "Phải có duy nhất 1 tuyến mặc định tối ưu theo Dijkstra OSPF")

    def test_02_wan_ports_mapped_by_path_id(self):
        """Xác thực wan_port_map ánh xạ động danh sách cổng switch theo từng path_id."""
        port_map = self.client.wan_port_map
        self.assertIn("path_to_ports", port_map)
        path_to_ports = port_map["path_to_ports"]

        for path_id in self.client.wan_profiles:
            self.assertIn(path_id, path_to_ports, f"path_id '{path_id}' phải có danh sách cổng trong path_to_ports")
            self.assertGreater(len(path_to_ports[path_id]), 0)

        # Kiểm tra hàm _get_ports_for_active_path
        first_path_id = list(self.client.wan_profiles.keys())[0]
        ports = self.client._get_ports_for_active_path(first_path_id, [])
        self.assertEqual(ports, path_to_ports[first_path_id])

    def test_03_detect_active_path_profile_returns_path_id(self):
        """Xác thực detect_active_path_profile() trả về path_id thực tế hoặc IDLE khi rảnh."""
        # 1. Trường hợp mạng rảnh rỗi (idle) -> IDLE
        with patch.object(self.client.monitor, "get_active_routes", return_value=[]):
            path_id, delay, bw, links = self.client.detect_active_path_profile()
            self.assertEqual(path_id, "IDLE")
            self.assertEqual(bw, 0.0)

        # 2. Trường hợp có luồng đi qua WAN2 (dpid=16)
        active_route_16 = [{
            "src_ip": "10.0.1.1",
            "dst_ip": "10.0.4.11",
            "path_dpids": [12, 16, 7]
        }]
        with patch.object(self.client.monitor, "get_active_routes", return_value=active_route_16):
            path_id, delay, bw, links = self.client.detect_active_path_profile()
            self.assertEqual(path_id, "16")
            self.assertEqual(bw, 50.0)
            self.assertEqual(delay, 10.0)
            self.assertEqual(links, ["12-16", "16-7"])

        # 3. Trường hợp có luồng đi qua WAN3 (dpid=17)
        active_route_17 = [{
            "src_ip": "10.0.1.1",
            "dst_ip": "10.0.4.11",
            "path_dpids": [12, 17, 7]
        }]
        with patch.object(self.client.monitor, "get_active_routes", return_value=active_route_17):
            path_id, delay, bw, links = self.client.detect_active_path_profile()
            self.assertEqual(path_id, "17")
            self.assertEqual(bw, 10.0)
            self.assertEqual(delay, 30.0)

    def test_04_send_telemetry_payload_schema(self):
        """Xác thực send_telemetry truyền đúng active_path_id và routing_state lên Backend."""
        with patch.object(self.client.session, "post") as mock_post:
            mock_post.return_value.status_code = 200

            success = self.client.send_telemetry(
                bandwidth_mbps=35.5,
                latency_ms=12.4,
                packet_loss=0.0,
                active_path_id="16",
                dpid="12"
            )
            self.assertTrue(success)
            mock_post.assert_called_once()
            call_kwargs = mock_post.call_args[1]
            payload = call_kwargs["json"]

            self.assertEqual(payload["active_path_id"], "16")
            self.assertEqual(payload["routing_state"], "DEFAULT")
            self.assertNotIn("active_path", payload)  # Phase 5: legacy active_path field eliminated
            self.assertEqual(payload["bandwidth_mbps"], 35.5)


class TestPhase4ScenarioEngine(unittest.TestCase):
    """Kiểm thử ScenarioEngine với cơ chế bẻ tuyến động theo đồ thị (Phase 4)."""

    def setUp(self):
        self.scenario_file = os.path.join(parent_dir, "scenarios", "scenario_5_ai_rerouting_benchmark.yaml")
        self.engine = ScenarioEngine(scenario_path=self.scenario_file, dry_run=True, time_scale=0.001)

    def test_01_scenario_engine_dynamic_paths_loaded(self):
        """Xác thực ScenarioEngine tự động khám phá transit paths mà không hardcode hằng số WAN."""
        self.assertGreater(len(self.engine.available_paths), 1)
        self.assertIn(self.engine.default_path_id, self.engine.paths_dict)
        self.assertEqual(self.engine.default_path_id, "16")

    def test_02_determine_active_path_normal_and_surge(self):
        """Xác thực _determine_active_path chọn tuyến theo ngưỡng lưu lượng động."""
        # 1. Tải thấp (20 Mbps < 50M * 0.85 = 42.5M) -> chọn default_path_id ("16")
        path_under_threshold = self.engine._determine_active_path(20.0)
        self.assertEqual(path_under_threshold, "16")

        # 2. Tải vượt ngưỡng (45 Mbps >= 42.5M) -> bẻ sang tuyến thay thế (vd "15" hoặc "17")
        path_over_threshold = self.engine._determine_active_path(45.0)
        self.assertNotEqual(path_over_threshold, "16")
        self.assertIn(path_over_threshold, self.engine.paths_dict)

    def test_03_determine_active_path_link_cut_failover(self):
        """Xác thực _determine_active_path tự động tránh đường bị cắt cáp vật lý (fault injection)."""
        # Giả lập cắt cáp trên liên kết WAN2 s16
        self.engine.modified_links = [("s12", "s16")]

        # Dù tải chỉ 5 Mbps, không được chọn 16 vì liên kết đã bị cắt
        path_after_cut = self.engine._determine_active_path(5.0)
        self.assertNotEqual(path_after_cut, "16")
        self.assertIn(path_after_cut, self.engine.paths_dict)

        # Khôi phục cáp
        self.engine.modified_links.clear()
        path_restored = self.engine._determine_active_path(5.0)
        self.assertEqual(path_restored, "16")


class TestPhase4ArbitraryTopologyProof(unittest.TestCase):
    """
    Kiểm chứng Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Proof):
    Tạo một cấu trúc Topology giả định hoàn toàn mới (3 tuyến trung chuyển s201, s202, s203),
    chứng minh ControllerClient và ScenarioEngine hoạt động chính xác 100% mà KHÔNG cần sửa bất kỳ dòng code nào.
    """

    def setUp(self):
        # Tạo metadata topology tùy ý gồm:
        # Switch biên s200 cắm vào 3 switch trung chuyển s201 (100M, 5ms), s202 (40M, 10ms), s203 (10M, 20ms)
        # rồi gom về switch đích s210
        self.custom_topo = {
            "devices": {
                "200": {"label": "Edge SW 200", "type": "switch", "dpid": "00000000000000c8"},
                "201": {"label": "Transit SW 201", "type": "wan", "dpid": "00000000000000c9"},
                "202": {"label": "Transit SW 202", "type": "wan", "dpid": "00000000000000ca"},
                "203": {"label": "Transit SW 203", "type": "wan", "dpid": "00000000000000cb"},
                "210": {"label": "Core SW 210", "type": "core", "dpid": "00000000000000d2"}
            },
            "links": [
                {"src": "200", "dst": "201", "src_port": 1, "dst_port": 1, "capacity": "100M", "delay": "5ms"},
                {"src": "201", "dst": "210", "src_port": 2, "dst_port": 1, "capacity": "100M", "delay": "5ms"},

                {"src": "200", "dst": "202", "src_port": 2, "dst_port": 1, "capacity": "40M", "delay": "10ms"},
                {"src": "202", "dst": "210", "src_port": 2, "dst_port": 2, "capacity": "40M", "delay": "10ms"},

                {"src": "200", "dst": "203", "src_port": 3, "dst_port": 1, "capacity": "10M", "delay": "20ms"},
                {"src": "203", "dst": "210", "src_port": 2, "dst_port": 3, "capacity": "10M", "delay": "20ms"}
            ],
            "link_profiles": {
                "200-201": {"bandwidth": "100M", "delay": "5ms"},
                "201-210": {"bandwidth": "100M", "delay": "5ms"},
                "200-202": {"bandwidth": "40M", "delay": "10ms"},
                "202-210": {"bandwidth": "40M", "delay": "10ms"},
                "200-203": {"bandwidth": "10M", "delay": "20ms"},
                "203-210": {"bandwidth": "10M", "delay": "20ms"}
            }
        }
        self.tmp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        json.dump(self.custom_topo, self.tmp_file)
        self.tmp_file.close()

    def tearDown(self):
        if os.path.exists(self.tmp_file.name):
            os.remove(self.tmp_file.name)

    def test_01_client_arbitrary_topology_discovery(self):
        """ControllerClient tự động nhận dạng 3 tuyến 201, 202, 203 và chọn 201 làm default path."""
        client = ControllerClient()
        client.metadata_path = self.tmp_file.name
        profiles = client._load_wan_profiles_from_metadata()
        client.wan_profiles = profiles
        port_map = client._load_wan_ports_from_metadata()

        self.assertEqual(len(profiles), 3)
        self.assertIn("201", profiles)
        self.assertIn("202", profiles)
        self.assertIn("203", profiles)

        # Tuyến 201 có OSPF Cost thấp nhất (1000/100 + 5 = 15) -> phải là default path
        self.assertTrue(profiles["201"]["is_default"])
        self.assertFalse(profiles["202"]["is_default"])
        self.assertFalse(profiles["203"]["is_default"])

        # Kiểm tra ánh xạ cổng cho các tuyến hoàn toàn mới
        self.assertIn("201", port_map["path_to_ports"])
        self.assertIn("202", port_map["path_to_ports"])
        self.assertIn("203", port_map["path_to_ports"])

    def test_02_scenario_engine_arbitrary_topology_routing(self):
        """ScenarioEngine tự động điều phối trên Topo 201/202/203 mà không cần sửa code."""
        with patch.object(ScenarioEngine, "load_scenario", return_value={"scenario_name": "arbitrary_test"}):
            engine = ScenarioEngine(scenario_path="dummy.yaml", dry_run=True)
            # Nạp TopologyService với custom metadata
            from backend_ai.services.topology_service import TopologyService
            engine.topo_service = TopologyService(metadata_path=self.tmp_file.name)
            disc = engine.topo_service.discover_transit_paths()
            engine.available_paths = disc["sorted_paths"]
            engine.default_path_id = disc["default_path_id"]
            engine.paths_dict = disc["paths"]

            # 1. Tuyến mặc định phải là 201
            self.assertEqual(engine.default_path_id, "201")

            # 2. Tải 50 Mbps (< 100M * 0.85 = 85M) -> Tuyến 201
            active_p = engine._determine_active_path(50.0)
            self.assertEqual(active_p, "201")

            # 3. Tải quá ngưỡng 90 Mbps (>= 85M) -> Reroute sang 202 (tuyến tốt thứ hai)
            active_p_surge = engine._determine_active_path(90.0)
            self.assertEqual(active_p_surge, "202")

            # 4. Khi s201 bị cắt cáp -> Tự động chuyển sang s202 dù tải nhỏ
            engine.modified_links = [("s200", "s201")]
            active_p_cut = engine._determine_active_path(10.0)
            self.assertEqual(active_p_cut, "202")


if __name__ == "__main__":
    unittest.main()
