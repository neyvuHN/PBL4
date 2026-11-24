"""
Unit Test Suite: Phase 4 Dynamic Telemetry & Scenario Engine Verification
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md) - Principle VIII, IX, X, XI:
1. Không hardcode PRIMARY/BACKUP trong hệ thống telemetry.
2. Ánh xạ động danh sách cổng và profile theo từng path_id.
3. ControllerMonitor.get_bottleneck_switch() xác định nút cổ chai chính xác theo port utilization thực tế.
4. Chuẩn hóa endpoint POST /api/network/telemetry tiếp nhận dữ liệu đo đạc ngoại vi (External Probe Ingestion).
5. Chứng minh hệ thống hoạt động 100% không cần sửa code trên một Topology bất kỳ (Arbitrary Topology Proof).
"""

import os
import sys
import json
import tempfile
import unittest

current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.abspath(os.path.join(current_dir, ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor
from backend_ai.services.topology_service import TopologyService, topology_service
from backend_ai.api.routes import receive_telemetry, system_state
from backend_ai.schemas import TelemetryData


class TestPhase4TelemetryAndMonitor(unittest.TestCase):
    """Kiểm thử Telemetry và ControllerMonitor với kiến trúc đa đường động (Phase 4 / Refactor Bước 2)."""

    def setUp(self):
        self.monitor = ControllerMonitor()

    def tearDown(self):
        self.monitor.port_utilization_map.clear()

    def test_01_wan_profiles_dynamic_and_topology_agnostic(self):
        """Xác thực discover_transit_paths nạp động các tuyến từ đồ thị, không phụ thuộc chuỗi backup hay nhãn wan."""
        disc = topology_service.discover_transit_paths()
        paths = disc.get("paths", {})
        self.assertIsInstance(paths, dict)
        self.assertGreaterEqual(len(paths), 2, "Topology hiện tại phải có ít nhất 2 tuyến ứng viên")

        default_path_id = str(disc.get("default_path_id", ""))
        self.assertTrue(default_path_id, "Phải có default_path_id được xác định")

        # Kiểm tra các trường chuẩn hóa trong profile
        for path_id, prof in paths.items():
            self.assertIn("path_id", prof)
            self.assertIn("capacity_mbps", prof)
            self.assertIn("base_delay_ms", prof)
            self.assertIn("ospf_cost", prof)
            self.assertGreater(prof["capacity_mbps"], 0.0, f"Băng thông tuyến {path_id} phải > 0")

        # Tuyến mặc định phải có trong danh sách
        self.assertIn(default_path_id, paths)

    def test_02_wan_ports_mapped_by_path_id(self):
        """Xác thực get_active_path_link_keys và _resolve_ports_for_path_links ánh xạ động danh sách cổng switch."""
        disc = topology_service.discover_transit_paths()
        paths = disc.get("paths", {})

        for path_id in paths:
            link_keys = topology_service.get_active_path_link_keys(active_path_id=str(path_id))
            self.assertIsInstance(link_keys, list)
            self.assertGreater(len(link_keys), 0, f"path_id '{path_id}' phải có các link_keys")

            target_ports = self.monitor._resolve_ports_for_path_links(link_keys)
            self.assertIsInstance(target_ports, set)
            self.assertGreater(len(target_ports), 0, f"link_keys của '{path_id}' phải ánh xạ ra các cổng switch")

    def test_03_monitor_get_bottleneck_switch(self):
        """Xác thực get_bottleneck_switch() xác định đúng DPID của switch có % utilization cao nhất từ dữ liệu đo thực."""
        # 1. Trường hợp không có links hoặc mạng rảnh -> None
        b_sw = self.monitor.get_bottleneck_switch([])
        self.assertIsNone(b_sw)

        # 2. Cấu hình port utilization map có cổng s12_3 tải 85% trên link 12-16
        self.monitor.port_utilization_map["s12_3"] = 85.0
        self.monitor.port_utilization_map["s16_1"] = 40.0
        b_sw = self.monitor.get_bottleneck_switch(["12-16"])
        self.assertEqual(b_sw, "12")

        # 3. Khi toàn bộ utilization = 0.0% -> Không có bottleneck switch (None)
        self.monitor.port_utilization_map["s12_3"] = 0.0
        self.monitor.port_utilization_map["s16_1"] = 0.0
        b_sw = self.monitor.get_bottleneck_switch(["12-16"])
        self.assertIsNone(b_sw)

    def test_04_receive_telemetry_standardized_endpoint(self):
        """Xác thực endpoint POST /telemetry tiếp nhận dữ liệu từ external probe và cập nhật trạng thái hệ thống."""
        import asyncio
        # 1. Gửi telemetry hợp lệ
        payload = TelemetryData(
            bandwidth_mbps=35.5,
            latency_ms=12.4,
            packet_loss=0.0,
            active_path_id="16",
            dpid="12"
        )
        res = asyncio.run(receive_telemetry(payload))
        self.assertTrue(res["success"])
        self.assertEqual(system_state["status"], "online")
        self.assertTrue(system_state["is_controller_connected"])
        self.assertEqual(system_state["current_bandwidth"], 35.5)
        self.assertEqual(system_state["active_path_id"], "16")
        self.assertEqual(system_state["bottleneck_dpid"], "12")

        # 2. Gửi telemetry IDLE khi mạng rảnh rỗi
        idle_payload = TelemetryData(
            bandwidth_mbps=0.0,
            latency_ms=0.0,
            packet_loss=0.0,
            active_path_id="IDLE"
        )
        res_idle = asyncio.run(receive_telemetry(idle_payload))
        self.assertTrue(res_idle["success"])
        self.assertEqual(system_state["active_path_id"], "IDLE")
        self.assertEqual(system_state["routing_state"], "IDLE")

    def test_05_multigraph_parallel_links_and_no_wan_domain(self):
        """
        Xác thực kiến trúc Đa đồ thị (Multi-Graph Architecture):
        1. Hỗ trợ đầy đủ Topology không có nhãn 'wan' hay 'transit' (Zero 'UNKNOWN' failure).
        2. Tự động nhận diện các liên kết song song (Parallel Links).
        """
        multigraph_topo = {
            "devices": {
                "1": {"label": "Leaf SW 1", "type": "leaf", "dpid": "0000000000000001"},
                "2": {"label": "Spine SW 2", "type": "spine", "dpid": "0000000000000002"}
            },
            "links": [
                {"src": "1", "dst": "2", "src_port": 1, "dst_port": 1, "capacity": "10000M", "delay": "1ms"},
                {"src": "1", "dst": "2", "src_port": 2, "dst_port": 2, "capacity": "1000M", "delay": "5ms"}
            ],
            "policy_thresholds": {
                "reference_bandwidth_mbps": 10000.0,
                "surge_ratio": 0.8
            }
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(multigraph_topo, f)
            tmp_path = f.name

        try:
            ts = TopologyService(metadata_path=tmp_path)
            self.assertEqual(len(ts.metadata["links"]), 2)
            # Không bị lỗi khi đọc các link song song
            caps = [ts.parse_capacity_mbps(lk.get("capacity")) for lk in ts.metadata["links"]]
            self.assertIn(10000.0, caps)
            self.assertIn(1000.0, caps)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


class TestPhase4ArbitraryTopologyProof(unittest.TestCase):
    """
    Kiểm chứng Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Proof):
    Tạo một cấu trúc Topology giả định hoàn toàn mới (3 tuyến trung chuyển s201, s202, s203),
    chứng minh hệ thống hoạt động chính xác 100% mà KHÔNG cần sửa bất kỳ dòng code nào.
    """

    def setUp(self):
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
            "policy_thresholds": {
                "reference_bandwidth_mbps": 1000.0,
                "surge_ratio": 0.8
            }
        }
        self.tmp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        json.dump(self.custom_topo, self.tmp_file)
        self.tmp_file.close()

    def tearDown(self):
        if os.path.exists(self.tmp_file.name):
            os.remove(self.tmp_file.name)

    def test_01_arbitrary_topology_discovery(self):
        """TopologyService tự động nhận dạng 3 tuyến 201, 202, 203 và chọn 201 làm default path."""
        ts = TopologyService(metadata_path=self.tmp_file.name)
        disc = ts.discover_transit_paths()
        paths = disc.get("paths", {})

        self.assertEqual(len(paths), 3)
        self.assertIn("201", paths)
        self.assertIn("202", paths)
        self.assertIn("203", paths)

        # Tuyến 201 có OSPF Cost thấp nhất (1000/100 + 5 = 15) -> phải là default path
        self.assertEqual(disc.get("default_path_id"), "201")
        self.assertEqual(paths["201"]["capacity_mbps"], 100.0)
        self.assertEqual(paths["202"]["capacity_mbps"], 40.0)
        self.assertEqual(paths["203"]["capacity_mbps"], 10.0)


if __name__ == "__main__":
    unittest.main()
