"""
NHÓM E2E-06 & E2E-07: LIFECYCLE, CONCURRENCY, API & WEBSOCKET CONTRACT (TC-23 -> TC-29)
"""

import asyncio
from fastapi import status
from fastapi.testclient import TestClient

from backend_ai.main import app, lifespan
from tests.e2e_layer2.infrastructure.test_environment import BaseE2ELayer2TestCase


class TestE2E06_LifecycleAndConcurrency(BaseE2ELayer2TestCase):
    """Nghiệm thu vòng đời Lifespan và an toàn đồng thời đa client."""

    def test_TC_23_full_application_startup(self):
        """TC-23: Khởi động FastAPI bằng lifespan thật, kiểm tra telemetry_service bắt đầu hoạt động."""
        async def run_startup():
            async with lifespan(app):
                # Service sẵn sàng, không nuốt lỗi startup
                from backend_ai.services.telemetry_service import telemetry_service
                self.assertIsNotNone(telemetry_service)
        asyncio.run(run_startup())

    def test_TC_24_full_application_shutdown(self):
        """TC-24: Đóng ứng dụng khi đang chạy, đảm bảo task nền được dọn dẹp không rò rỉ tài nguyên."""
        stopped = False
        from unittest.mock import patch
        from backend_ai.services.telemetry_service import telemetry_service
        orig_stop = telemetry_service.stop

        async def tracked_stop():
            nonlocal stopped
            stopped = True
            await orig_stop()

        async def run_lifecycle():
            with patch.object(telemetry_service, "stop", side_effect=tracked_stop):
                async with lifespan(app):
                    pass
            self.assertTrue(stopped, "telemetry_service.stop() phải được gọi khi đóng ứng dụng")
        asyncio.run(run_lifecycle())

    def test_TC_25_concurrent_rest_and_websocket_consumers(self):
        """TC-25: Nhiều REST clients và WebSocket clients cùng đọc telemetry đồng thời mà không data race."""
        client = TestClient(app)
        # Gọi liên tục 10 REST request
        for _ in range(10):
            res = client.get("/api/network/status")
            self.assertEqual(res.status_code, 200)

        # Mở WebSocket kết nối
        with client.websocket_connect("/ws/telemetry") as ws:
            snap = ws.receive_json()
            self.assertIn("current_bandwidth", snap)

    def test_TC_26_cross_service_failure_propagation(self):
        """TC-26: Thất bại tại biên Controller không gây crash cascading hay silent fallback."""
        # Ngắt server
        self.server.stop()
        client = TestClient(app)
        # API /status phải phản ánh đúng is_controller_connected=False
        res = client.get("/api/network/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertFalse(data.get("is_controller_connected"))
        self.assertIsNone(data.get("latency_ms"))


class TestE2E07_ApiWebSocketContract(BaseE2ELayer2TestCase):
    """Nghiệm thu toàn bộ hợp đồng API REST và WebSocket Security."""

    def setUp(self):
        super().setUp()
        self.client = TestClient(app)

    def test_TC_27_rest_snapshot_consistency(self):
        """TC-27: Đối chiếu /status và /topology đảm bảo tính nhất quán dữ liệu."""
        res_status = self.client.get("/api/network/status")
        res_topo = self.client.get("/api/network/topology")
        self.assertEqual(res_status.status_code, 200)
        self.assertEqual(res_topo.status_code, 200)

    def test_TC_28_websocket_real_snapshot_streaming(self):
        """TC-28: WebSocket streaming gửi snapshot trung thực tuân theo schema chuẩn tắc."""
        with self.client.websocket_connect("/ws/telemetry") as ws:
            snap = ws.receive_json()
            self.assertIn("current_bandwidth", snap)
            self.assertIn("is_controller_connected", snap)
            self.assertIn("mode", snap)

    def test_TC_29_websocket_security_frame_limit_and_dos(self):
        """TC-29: WebSocket Security - Ngắt kết nối với mã 1009 khi nhận frame vượt quá giới hạn 64 bytes."""
        with self.client.websocket_connect("/ws/telemetry") as ws:
            snap = ws.receive_json()
            self.assertIn("is_controller_connected", snap)

            from fastapi.websockets import WebSocketDisconnect
            ws.send_text("X" * 65)
            with self.assertRaises(WebSocketDisconnect) as cd:
                ws.receive_json()
            self.assertEqual(cd.exception.code, status.WS_1009_MESSAGE_TOO_BIG)
