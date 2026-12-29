"""
Unit tests for backend_ai/api/websocket.py
Tests realtime telemetry WebSocket feed (Principle VIII, IX, X, XI compliance).
"""

import asyncio
import unittest
from unittest.mock import AsyncMock
from fastapi import WebSocketDisconnect

from backend_ai.api.websocket import websocket_telemetry_endpoint
from backend_ai.api.routes import system_state


class TestWebSocketFeed(unittest.IsolatedAsyncioTestCase):
    """Kiểm thử luồng phát Telemetry WebSocket và quản lý kết nối."""

    def setUp(self):
        self.original_state = dict(system_state)

    def tearDown(self):
        system_state.clear()
        system_state.update(self.original_state)

    async def test_offline_zero_stale_metrics(self):
        """Principle VIII.2, VIII.3 & X: Khi Controller ngắt kết nối, không phát tán số đo đọng hay mock giả lập 0.0."""
        mock_ws = AsyncMock()
        system_state["is_controller_connected"] = False
        system_state["status"] = "controller_disconnected"
        system_state["current_bandwidth"] = 0.0
        system_state["predicted_bandwidth"] = 0.0
        system_state["latency_ms"] = None  # Phản ánh trung thực trạng thái mất kết nối
        system_state["packet_loss"] = None
        system_state["active_switches"] = 0
        system_state["top_flows"] = []
        system_state["port_events"] = []
        system_state["active_probe_links"] = {}
        system_state["surge_active"] = False

        sent_payloads = []

        async def mock_send(payload):
            sent_payloads.append(payload)
            raise WebSocketDisconnect()

        mock_ws.send_json.side_effect = mock_send

        await websocket_telemetry_endpoint(mock_ws)

        self.assertEqual(len(sent_payloads), 1)
        p = sent_payloads[0]

        # Kiểm tra triệt tiêu dữ liệu đọng và không tạo mock số đo
        self.assertFalse(p["is_controller_connected"])
        self.assertEqual(p["current_bandwidth"], 0.0)
        self.assertEqual(p["predicted_bandwidth"], 0.0)
        self.assertIsNone(p["latency_ms"])
        self.assertIsNone(p["packet_loss"])
        self.assertEqual(p["active_switches"], 0)
        self.assertEqual(p["top_flows"], [])
        self.assertEqual(p["port_events"], [])
        self.assertEqual(p["active_probe_links"], {})
        self.assertFalse(p["surge_active"])

        # Nguyên tắc XI: Không dùng active_path legacy, sử dụng active_path_id & routing_state
        self.assertIn("active_path_id", p)
        self.assertIn("routing_state", p)
        self.assertNotIn("active_path", p)

    async def test_online_telemetry_broadcast(self):
        """Kiểm thử truyền tải thông số mạng chính xác khi Controller online."""
        mock_ws = AsyncMock()
        system_state["is_controller_connected"] = True
        system_state["status"] = "online"
        system_state["current_bandwidth"] = 42.5
        system_state["predicted_bandwidth"] = 48.0
        system_state["latency_ms"] = 12.3
        system_state["packet_loss"] = 0.02
        system_state["active_switches"] = 4

        system_state["port_events"] = [{"port_no": 1, "status": "UP"}]
        system_state["active_probe_links"] = {"1-2": {"loss_pct": 0.0}}

        sent_payloads = []

        async def mock_send(payload):
            sent_payloads.append(payload)
            raise WebSocketDisconnect()

        mock_ws.send_json.side_effect = mock_send

        await websocket_telemetry_endpoint(mock_ws)

        self.assertEqual(len(sent_payloads), 1)
        p = sent_payloads[0]

        self.assertTrue(p["is_controller_connected"])
        self.assertEqual(p["current_bandwidth"], 42.5)
        self.assertEqual(p["predicted_bandwidth"], 48.0)
        self.assertEqual(p["latency_ms"], 12.3)
        self.assertEqual(p["packet_loss"], 0.02)
        self.assertEqual(p["active_switches"], 4)
        self.assertIn("active_path_capacity_mbps", p)
        self.assertIn("available_paths", p)
        self.assertIn("forecast_horizon_seconds", p)
        self.assertEqual(p["forecast_horizon_seconds"], 2)
        self.assertEqual(p["port_events"], [{"port_no": 1, "status": "UP"}])
        self.assertEqual(p["active_probe_links"], {"1-2": {"loss_pct": 0.0}})

    async def test_websocket_accept_on_connect(self):
        """Principle VII & XII: Kiểm thử websocket chấp nhận kết nối trực tiếp, không qua lớp zombie stub."""
        mock_ws = AsyncMock()
        mock_ws.receive_text.side_effect = WebSocketDisconnect()

        await websocket_telemetry_endpoint(mock_ws)
        mock_ws.accept.assert_awaited_once()

    async def test_application_error_logged_and_handled(self):
        """Kiểm thử phân tách ngoại lệ: Lỗi tầng ứng dụng được log ERROR với exc_info=True."""
        mock_ws = AsyncMock()
        with unittest.mock.patch("backend_ai.api.websocket.get_latest_telemetry_snapshot", side_effect=RuntimeError("AI Engine Crash")):
            with self.assertLogs("backend_ai.api.websocket", level="ERROR") as cm:
                await websocket_telemetry_endpoint(mock_ws)
                self.assertTrue(any("Lỗi nghiêm trọng tại tầng ứng dụng" in log for log in cm.output))

    async def test_ping_pong_heartbeat(self):
        """Kiểm thử cơ chế Heartbeat song công (Ping/Pong, Principle VII)."""
        mock_ws = AsyncMock()
        # Mock client gửi ping rồi disconnect
        call_seq = ["ping"]
        async def mock_recv():
            if call_seq:
                return call_seq.pop(0)
            raise WebSocketDisconnect()

        mock_ws.receive_text.side_effect = mock_recv
        await websocket_telemetry_endpoint(mock_ws)
        mock_ws.send_text.assert_called_with("pong")

    async def test_schema_validation_fail_fast(self):
        """Principle VIII.1 & VIII.6: Kiểm thử Fail-Fast khi telemetry payload bị thiếu trường theo schema Pydantic."""
        mock_ws = AsyncMock()
        # Mock snapshot trả về dict thiếu các trường bắt buộc của NetworkStatusResponse
        incomplete_payload = {"is_controller_connected": True}
        with unittest.mock.patch("backend_ai.api.websocket.get_latest_telemetry_snapshot", return_value=incomplete_payload):
            with self.assertLogs("backend_ai.api.websocket", level="ERROR") as cm:
                await websocket_telemetry_endpoint(mock_ws)
                self.assertTrue(any("Lỗi nghiêm trọng tại tầng ứng dụng" in log for log in cm.output))

    async def test_ping_rate_limiting_protection(self):
        """Principle VII & Performance: Kiểm thử cơ chế giới hạn tần suất Ping Flood DoS."""
        mock_ws = AsyncMock()
        # Mock client gửi liên tiếp 2 ping cực nhanh
        call_seq = ["ping", "ping"]
        async def mock_recv():
            if call_seq:
                return call_seq.pop(0)
            raise WebSocketDisconnect()

        mock_ws.receive_text.side_effect = mock_recv
        with self.assertLogs("backend_ai.api.websocket", level="WARNING") as cm:
            await websocket_telemetry_endpoint(mock_ws)
            self.assertTrue(any("WebSocket RateLimit" in log for log in cm.output))

    async def test_message_size_exceeded_close(self):
        """Principle VII: Đóng kết nối khi client gửi message vượt quá kích thước cho phép."""
        mock_ws = AsyncMock()
        oversized_message = "x" * 100
        mock_ws.receive_text.return_value = oversized_message

        await websocket_telemetry_endpoint(mock_ws)
        mock_ws.close.assert_awaited_once_with(code=1009, reason="Message too large")

    async def test_ping_flood_max_violations_disconnect(self):
        """Principle VII & Performance: Ngắt kết nối khi client vi phạm rate limit liên tiếp quá ngưỡng."""
        mock_ws = AsyncMock()
        # Gửi 7 lần ping dồn dập vượt ngưỡng 5 lần
        pings = ["ping"] * 7
        async def mock_recv():
            if pings:
                return pings.pop(0)
            raise WebSocketDisconnect()

        mock_ws.receive_text.side_effect = mock_recv
        await websocket_telemetry_endpoint(mock_ws)
        mock_ws.close.assert_awaited_once_with(code=1008, reason="Rate limit exceeded")

    async def test_unknown_message_logged_for_audit(self):
        """Principle VIII.2 & VIII.7: Ghi nhận log kiểm toán cho thông điệp không phải ping."""
        mock_ws = AsyncMock()
        call_seq = ["unknown_payload"]
        async def mock_recv():
            if call_seq:
                return call_seq.pop(0)
            raise WebSocketDisconnect()

        mock_ws.receive_text.side_effect = mock_recv
        with self.assertLogs("backend_ai.api.websocket", level="DEBUG") as cm:
            await websocket_telemetry_endpoint(mock_ws)
            self.assertTrue(any("Nhận tin nhắn không xác định" in log for log in cm.output))

    async def test_server_shutdown_cancellation_cleanup(self):
        """Principle VII & IX.4: Thu dọn 100% task con khi endpoint bị hủy từ bên ngoài."""
        mock_ws = AsyncMock()
        async def mock_recv():
            await asyncio.sleep(10.0)
            return "ping"
        mock_ws.receive_text.side_effect = mock_recv

        # Chạy endpoint và hủy sau 10ms
        endpoint_task = asyncio.create_task(websocket_telemetry_endpoint(mock_ws))
        await asyncio.sleep(0.01)
        endpoint_task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await endpoint_task

    def test_client_info_extraction(self):
        """Principle VIII.2 & VII: Kiểm thử trích xuất định danh client đa tầng."""
        from backend_ai.api.websocket import _format_client_info
        from unittest.mock import MagicMock

        # 1. Reverse proxy X-Forwarded-For (cả lowercase và Title-Case)
        ws_proxy = MagicMock()
        ws_proxy.headers = {"x-forwarded-for": "192.168.1.100, 10.0.0.1"}
        self.assertEqual(_format_client_info(ws_proxy), "192.168.1.100:proxy")

        ws_proxy_title = MagicMock()
        ws_proxy_title.headers = {"X-Forwarded-For": "10.20.30.40"}
        self.assertEqual(_format_client_info(ws_proxy_title), "10.20.30.40:proxy")

        # 2. Reverse proxy X-Real-IP (cả lowercase và Title-Case)
        ws_real_ip = MagicMock()
        ws_real_ip.headers = {"x-real-ip": "172.16.0.5"}
        self.assertEqual(_format_client_info(ws_real_ip), "172.16.0.5:proxy")

        ws_real_ip_title = MagicMock()
        ws_real_ip_title.headers = {"X-Real-IP": "172.16.0.99"}
        self.assertEqual(_format_client_info(ws_real_ip_title), "172.16.0.99:proxy")

        # 3. Direct transport client
        ws_direct = MagicMock()
        ws_direct.headers = {}
        ws_direct.client = MagicMock(host="10.0.1.50", port=54321)
        self.assertEqual(_format_client_info(ws_direct), "10.0.1.50:54321")

        # 4. Thiếu transport metadata -> sinh id phiên duy nhất
        ws_missing = MagicMock()
        ws_missing.headers = {}
        ws_missing.client = None
        ident1 = _format_client_info(ws_missing)
        ident2 = _format_client_info(ws_missing)
        self.assertTrue(ident1.startswith("unidentified_client_"))
        self.assertTrue(ident2.startswith("unidentified_client_"))
        self.assertNotEqual(ident1, ident2)  # Đảm bảo không trùng lặp session id

        # 5. Kiểm thử phòng chống CRLF Log Injection
        ws_crlf = MagicMock()
        ws_crlf.headers = {"X-Forwarded-For": "10.0.0.1\r\n[CRITICAL] Injected log"}
        client_crlf = _format_client_info(ws_crlf)
        self.assertNotIn("\r", client_crlf)
        self.assertNotIn("\n", client_crlf)

    async def test_starlette_runtime_error_handled_cleanly(self):
        """Principle IX.2: Kiểm thử ngoại lệ RuntimeError của Starlette khi socket đóng được xử lý êm thuận."""
        mock_ws = AsyncMock()
        mock_ws.receive_text.side_effect = RuntimeError('Cannot call "receive" once a disconnect message has been received.')

        # Phải thoát êm không re-raise và không ghi log [WebSocket Fatal]
        await websocket_telemetry_endpoint(mock_ws)

    async def test_handshake_disconnect_handled_cleanly(self):
        """Principle VII: Xử lý client hủy kết nối trong giai đoạn bắt tay accept()."""
        mock_ws = AsyncMock()
        mock_ws.accept.side_effect = WebSocketDisconnect()

        with self.assertLogs("backend_ai.api.websocket", level="INFO") as cm:
            await websocket_telemetry_endpoint(mock_ws)
            self.assertTrue(any("Client hủy kết nối trước khi hoàn tất bắt tay" in log for log in cm.output))

    async def test_multibyte_utf8_message_size_exceeded(self):
        """Principle VII & VIII.1: Đo lường chính xác kích thước gói tin theo UTF-8 byte length."""
        mock_ws = AsyncMock()
        # 17 emojis, mỗi emoji 4 bytes = 68 bytes (> 64 bytes), dù len(str) chỉ là 17
        multibyte_msg = "🔔" * 17
        self.assertEqual(len(multibyte_msg), 17)
        self.assertEqual(len(multibyte_msg.encode("utf-8")), 68)

        mock_ws.receive_text.return_value = multibyte_msg
        await websocket_telemetry_endpoint(mock_ws)
        mock_ws.close.assert_awaited_once_with(code=1009, reason="Message too large")

    async def test_ping_with_whitespace_and_newlines(self):
        """Principle IX.2: Xử lý chuẩn xác ping heartbeat có khoảng trắng hoặc ký tự xuống dòng."""
        mock_ws = AsyncMock()
        call_seq = ["  ping\r\n  "]
        async def mock_recv():
            if call_seq:
                return call_seq.pop(0)
            raise WebSocketDisconnect()

        mock_ws.receive_text.side_effect = mock_recv
        await websocket_telemetry_endpoint(mock_ws)
        mock_ws.send_text.assert_called_with("pong")

    async def test_app_error_sends_1011_close_frame(self):
        """Principle VII & RFC 6455: Gửi close frame 1011 khi gặp lỗi ứng dụng nghiêm trọng."""
        mock_ws = AsyncMock()
        with unittest.mock.patch("backend_ai.api.websocket.get_latest_telemetry_snapshot", side_effect=RuntimeError("AI Crash")):
            await websocket_telemetry_endpoint(mock_ws)
            mock_ws.close.assert_awaited_with(code=1011, reason="Internal server error")

    async def test_websocket_skips_duplicate_unchanged_snapshot_version(self):
        """Không gửi lặp lại frame giống hệt nhau khi snapshot_version chưa thay đổi."""
        mock_ws = AsyncMock()

        async def keep_open():
            await asyncio.sleep(5.0)
            return "ping"

        mock_ws.receive_text.side_effect = keep_open

        base_payload = {
            "status": "online",
            "is_controller_connected": True,
            "active_switches": 4,
            "mode": "AUTO_AI",
            "current_bandwidth": 50.0,
            "predicted_bandwidth": 52.0,
            "snapshot_version": 10,
            "telemetry_seq": 5,
        }
        updated_payload = {
            **base_payload,
            "current_bandwidth": 190.0,
            "predicted_bandwidth": 196.8,
            "snapshot_version": 11,
            "telemetry_seq": 6,
        }

        sent_payloads = []

        async def mock_send(payload):
            sent_payloads.append(payload)
            if len(sent_payloads) >= 2:
                raise WebSocketDisconnect()

        mock_ws.send_json.side_effect = mock_send

        wait_calls = 0

        async def mock_wait(last_ver, timeout=0.5):
            nonlocal wait_calls
            wait_calls += 1
            if wait_calls == 1:
                return last_ver  # Chu kỳ chờ đầu tiên vẫn là version 10 -> phải bỏ qua, không gửi trùng
            return 11

        snap_iter = iter([base_payload, updated_payload])

        with (
            unittest.mock.patch(
                "backend_ai.api.websocket.get_latest_telemetry_snapshot",
                side_effect=lambda: next(snap_iter),
            ),
            unittest.mock.patch(
                "backend_ai.api.websocket.telemetry_service.wait_for_snapshot_update",
                side_effect=mock_wait,
            ),
        ):
            await websocket_telemetry_endpoint(mock_ws)

        self.assertEqual(wait_calls, 2)
        self.assertEqual(len(sent_payloads), 2)
        self.assertEqual(sent_payloads[0]["snapshot_version"], 10)
        self.assertEqual(sent_payloads[1]["snapshot_version"], 11)


if __name__ == "__main__":
    unittest.main()
