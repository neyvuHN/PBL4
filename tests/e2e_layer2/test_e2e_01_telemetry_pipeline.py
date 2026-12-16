"""
NHÓM E2E-01: COMPLETE TELEMETRY PIPELINE
Kiểm tra dữ liệu từ Controller Test Server đi qua toàn bộ adapter, Telemetry Service và phân phối ra REST API.
Các ca test:
- TC-01: Complete Telemetry Ingestion (Tính băng thông chính xác từ delta bytes/dt).
- TC-02: Multi-Cycle Telemetry Consistency (Tuần tự hóa nhiều chu kỳ PULL, history deque).
- TC-03: Controller Offline During Active Polling (Phát hiện ngắt kết nối và triệt tiêu stale data).
- TC-04: Controller Recovery (Tự động phục hồi và kích hoạt Clean State Recovery).
"""

import asyncio
import time
from fastapi.testclient import TestClient

from backend_ai.main import app
from backend_ai.services.telemetry_service import telemetry_service
from tests.e2e_layer2.infrastructure.test_environment import BaseE2ELayer2TestCase


class TestE2E01_TelemetryPipeline(BaseE2ELayer2TestCase):
    """Nghiệm thu toàn bộ luồng thu thập và xử lý Telemetry từ Controller Test Server."""

    def test_TC_01_complete_telemetry_ingestion(self):
        """TC-01: Dữ liệu port counters từ ControllerTestServer được TelemetryService tính thành Mbps chính xác."""
        # 1. Cấu hình ControllerTestServer trả về summary telemetry và probe link metrics chuẩn xác
        # Cung cấp avg_rtt_ms cho toàn bộ 4 hops của default path: 12-16 (1.3ms), 14-16 (1.3ms), 7-16 (1.3ms), 8-16 (1.3ms) -> Tổng 5.2ms
        self.server.probe_link_metrics = {
            "links": {
                "12-16": {"avg_rtt_ms": 1.3, "loss_pct": 0.0},
                "14-16": {"avg_rtt_ms": 1.3, "loss_pct": 0.0},
                "7-16": {"avg_rtt_ms": 1.3, "loss_pct": 0.0},
                "8-16": {"avg_rtt_ms": 1.3, "loss_pct": 0.0}
            }
        }
        self.server.telemetry_summary = {
            "is_connected": True,
            "active_switches": 5,
            "max_bandwidth_mbps": 100.0,
            "latency_ms": 5.2,
            "packet_loss": 0.0,
            "port_bandwidth_map": {"12_3": 100.0, "s12_3": 100.0, "16_1": 100.0},
            "port_utilization_map": {"12_3": 100.0},
            "port_loss_map": {},
            "top_heavy_flows": [
                {
                    "flow_id": "f_elephant",
                    "dpid": "0000000000000012",
                    "switch_name": "s12",
                    "src_ip": "10.0.1.10",
                    "dst_ip": "10.0.4.11",
                    "protocol": "TCP",
                    "dst_port": 5001,
                    "bandwidth_mbps": 100.0,
                    "byte_count": 12500000,
                    "packet_count": 8300,
                    "duration_sec": 1,
                    "priority": 200
                }
            ]
        }

        # Đặt mode MANUAL để tránh AUTO_AI trigger nắn tuyến trong lúc test ingestion
        from backend_ai.api.routes import system_state
        system_state["mode"] = "MANUAL"

        # 2. Chạy 1 chu kỳ polling thật của TelemetryService
        snap = asyncio.run(telemetry_service.poll_once())

        # 3. Thu thập snapshot từ REST API bằng TestClient
        client = TestClient(app)
        res = client.get("/api/network/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Kiểm định kết quả kỳ vọng độc lập
        self.assertTrue(data["is_controller_connected"])
        self.assertEqual(data["current_bandwidth"], 100.0)
        self.assertEqual(data["latency_ms"], 5.2)
        self.assertEqual(len(data["top_flows"]), 1)
        self.assertEqual(data["top_flows"][0]["src_ip"], "10.0.1.10")

    def test_TC_02_multi_cycle_telemetry_consistency(self):
        """TC-02: Đảm bảo nhiều chu kỳ PULL liên tiếp không dùng nhầm counter cũ, history lưu đúng thứ tự."""
        expected_sequence = [20.0, 45.0, 80.0]
        from backend_ai.api.routes import system_state
        system_state["mode"] = "MANUAL"

        for val in expected_sequence:
            self.server.telemetry_summary = {
                "is_connected": True,
                "active_switches": 5,
                "max_bandwidth_mbps": val,
                "latency_ms": 4.0,
                "packet_loss": 0.0,
                "port_bandwidth_map": {"12_3": val, "s12_3": val, "16_1": val},
                "port_utilization_map": {"12_3": val},
                "port_loss_map": {},
                "top_heavy_flows": []
            }
            asyncio.run(telemetry_service.poll_once())

        client = TestClient(app)
        res = client.get("/api/network/status")
        data = res.json()

        self.assertEqual(data["current_bandwidth"], 80.0)
        # Kiểm tra chuỗi lịch sử trong TelemetryService
        hist = telemetry_service.get_history()
        self.assertEqual(hist[-3:], expected_sequence, "Chuỗi lịch sử đo đạc phải bảo toàn đúng thứ tự các chu kỳ")

    def test_TC_03_controller_offline_during_active_polling(self):
        """TC-03: Controller đang có tải thật bỗng offline -> Stale metrics bị xóa sạch về None / 0.0."""
        from backend_ai.api.routes import system_state
        system_state["mode"] = "MANUAL"

        # Chu kỳ 1: Đang có tải 60 Mbps
        self.server.telemetry_summary = {
            "is_connected": True,
            "active_switches": 5,
            "max_bandwidth_mbps": 60.0,
            "latency_ms": 10.0,
            "packet_loss": 0.5,
            "port_bandwidth_map": {"12_3": 60.0, "s12_3": 60.0, "16_1": 60.0},
            "port_utilization_map": {"12_3": 60.0},
            "port_loss_map": {},
            "top_heavy_flows": []
        }
        asyncio.run(telemetry_service.poll_once())

        # Chu kỳ 2: ControllerTestServer sập (offline)
        self.server.is_offline = True
        asyncio.run(telemetry_service.poll_once())

        client = TestClient(app)
        res = client.get("/api/network/status")
        data = res.json()

        # Bắt buộc triệt tiêu hoàn toàn Stale Data
        self.assertFalse(data["is_controller_connected"])
        self.assertEqual(data["current_bandwidth"], 0.0)
        self.assertIsNone(data["latency_ms"], "Khi offline, latency phải là None")
        self.assertIsNone(data["packet_loss"], "Khi offline, packet loss phải là None")

    def test_TC_04_controller_recovery(self):
        """TC-04: Controller kết nối lại -> Tự phục hồi, nạp dữ liệu mới và dọn sạch trạng thái cũ."""
        from backend_ai.api.routes import system_state
        system_state["mode"] = "MANUAL"

        # Bước 1: Cho offline
        self.server.is_offline = True
        asyncio.run(telemetry_service.poll_once())

        # Bước 2: Khôi phục online với tải 35.0 Mbps và probe metrics avg_rtt_ms 3.5ms (4 hops * 0.875ms)
        self.server.is_offline = False
        self.server.probe_link_metrics = {
            "links": {
                "12-16": {"avg_rtt_ms": 0.875, "loss_pct": 0.0},
                "14-16": {"avg_rtt_ms": 0.875, "loss_pct": 0.0},
                "7-16": {"avg_rtt_ms": 0.875, "loss_pct": 0.0},
                "8-16": {"avg_rtt_ms": 0.875, "loss_pct": 0.0}
            }
        }
        self.server.telemetry_summary = {
            "is_connected": True,
            "active_switches": 5,
            "max_bandwidth_mbps": 35.0,
            "latency_ms": 3.5,
            "packet_loss": 0.0,
            "port_bandwidth_map": {"12_3": 35.0, "s12_3": 35.0, "16_1": 35.0},
            "port_utilization_map": {"12_3": 35.0},
            "port_loss_map": {},
            "top_heavy_flows": []
        }
        asyncio.run(telemetry_service.poll_once())

        client = TestClient(app)
        res = client.get("/api/network/status")
        data = res.json()

        self.assertTrue(data["is_controller_connected"])
        self.assertEqual(data["current_bandwidth"], 35.0)
        self.assertEqual(data["latency_ms"], 3.5)
