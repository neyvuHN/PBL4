"""
Unit tests for backend_ai/services/telemetry_service.py (Step 5 Refactor Verification)
Tests strict sequential execution, overlapping polling protection, clean disconnect zeroing,
clean state recovery on reconnect, natural deque history, and atomic snapshot isolation.
"""

import asyncio
import unittest
from unittest.mock import MagicMock, AsyncMock, patch

from backend_ai.services.telemetry_service import TelemetryService
from backend_ai.schemas import TelemetryData


class TestTelemetryService(unittest.IsolatedAsyncioTestCase):
    """Kiểm thử toàn diện TelemetryService tuân thủ nghiêm ngặt Principle VIII, IX, X, XI."""

    def setUp(self):
        self.mock_monitor = MagicMock()
        self.mock_flow_manager = MagicMock()
        self.service = TelemetryService(
            monitor=self.mock_monitor,
            flow_manager=self.mock_flow_manager
        )

    def test_01_initial_clean_state(self):
        """Khởi tạo trạng thái ban đầu sạch sẽ, chưa kết nối Controller."""
        state = self.service.get_state()
        self.assertEqual(state["status"], "waiting_controller")
        self.assertFalse(state["is_controller_connected"])
        self.assertEqual(state["current_bandwidth"], 0.0)
        self.assertIsNone(state["latency_ms"])
        self.assertIsNone(state["packet_loss"])
        self.assertEqual(len(self.service.get_history()), 0)

        snapshot = self.service.get_latest_snapshot()
        self.assertEqual(snapshot["status"], "waiting_controller")
        self.assertFalse(snapshot["is_controller_connected"])

    async def test_02_sequential_polling_protection(self):
        """Chống chồng lấn chu kỳ PULL (Overlapping Polling Protection): Bỏ qua tick mới nếu tick cũ đang chạy."""
        # Giả lập cờ _is_polling đang True (do I/O chậm chưa xong)
        self.service._is_polling = True

        snapshot = await self.service.poll_once()

        # Không gọi monitor.get_network_telemetry vì chu kỳ trước chưa xong
        self.mock_monitor.get_network_telemetry.assert_not_called()
        self.assertIsNotNone(snapshot)

    async def test_03_online_polling_and_history_deque(self):
        """Khi Controller online: cập nhật chỉ số đo đạc, giới hạn history deque maxlen=20."""
        self.mock_monitor.get_network_telemetry.return_value = {
            "is_connected": True,
            "active_switches": 4,
            "packet_loss": 0.01,
            "top_heavy_flows": [{"src_ip": "10.0.0.1", "dst_ip": "10.0.0.2", "bandwidth_mbps": 15.0}]
        }
        self.mock_monitor.calculate_path_bandwidth.return_value = 25.5
        self.mock_monitor.get_bottleneck_switch.return_value = "12"
        self.mock_monitor.calculate_latency_ms.return_value = 5.2
        self.mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        self.mock_monitor.get_port_events.return_value = []

        snapshot = await self.service.poll_once()

        self.assertTrue(snapshot["is_controller_connected"])
        self.assertEqual(snapshot["status"], "online")
        self.assertEqual(snapshot["current_bandwidth"], 25.5)
        self.assertEqual(snapshot["latency_ms"], 5.2)
        self.assertEqual(snapshot["packet_loss"], 0.01)
        self.assertEqual(len(self.service.get_history()), 1)
        self.assertEqual(self.service.get_history()[0], 25.5)

        # Đẩy thêm 25 giá trị đo đạc để kiểm tra giới hạn maxlen=20
        for i in range(25):
            self.mock_monitor.calculate_path_bandwidth.return_value = float(i)
            await self.service.poll_once()

        history = self.service.get_history()
        self.assertEqual(len(history), 20)
        self.assertEqual(history[-1], 24.0)

    async def test_04_idle_state_detection(self):
        """Nhận diện mạng rảnh rỗi (IDLE khi current_bandwidth == 0.0)."""
        self.mock_monitor.get_network_telemetry.return_value = {
            "is_connected": True,
            "active_switches": 4,
            "packet_loss": 0.0,
            "top_heavy_flows": []
        }
        self.mock_monitor.calculate_path_bandwidth.return_value = 0.0
        self.mock_monitor.get_bottleneck_switch.return_value = None
        self.mock_monitor.calculate_latency_ms.return_value = 2.0
        self.mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        self.mock_monitor.get_port_events.return_value = []

        snapshot = await self.service.poll_once()

        self.assertEqual(snapshot["current_bandwidth"], 0.0)
        self.assertEqual(snapshot["active_path_id"], "IDLE")
        self.assertEqual(snapshot["routing_state"], "IDLE")
        self.assertIsNone(snapshot["latency_ms"])
        self.assertIsNone(snapshot["packet_loss"])

    async def test_05_disconnect_zero_stale_metrics(self):
        """Khi Controller ngắt kết nối: Triệt tiêu dữ liệu đọng (Zero Stale Data), trả None cho latency/loss."""
        # 1. Đưa service vào trạng thái online
        self.service._state["is_controller_connected"] = True
        self.service._state["current_bandwidth"] = 50.0
        self.service._state["latency_ms"] = 10.0
        self.service._state["packet_loss"] = 0.05
        self.service._history.append(50.0)

        # 2. Giả lập Ryu mất kết nối
        self.mock_monitor.get_network_telemetry.return_value = {"is_connected": False}

        snapshot = await self.service.poll_once()

        self.assertFalse(snapshot["is_controller_connected"])
        self.assertEqual(snapshot["status"], "controller_disconnected")
        self.assertEqual(snapshot["current_bandwidth"], 0.0)
        self.assertIsNone(snapshot["latency_ms"])
        self.assertIsNone(snapshot["packet_loss"])
        self.assertEqual(snapshot["active_switches"], 0)
        self.assertEqual(len(self.service.get_history()), 0)

    async def test_06_reconnect_clean_state_recovery(self):
        """Khi Controller phục hồi kết nối: Tự động kích hoạt Clean State Recovery và dọn dẹp reroute flows."""
        # Trạng thái trước đó là disconnected
        self.service._state["is_controller_connected"] = False
        self.service._state["active_path_id"] = "17"
        self.service._state["routing_state"] = "STEERED"

        # Giả lập Controller vừa kết nối lại
        self.mock_monitor.get_network_telemetry.return_value = {
            "is_connected": True,
            "active_switches": 4,
            "packet_loss": 0.0,
            "top_heavy_flows": []
        }
        self.mock_monitor.calculate_path_bandwidth.return_value = 10.0
        self.mock_monitor.get_bottleneck_switch.return_value = None
        self.mock_monitor.calculate_latency_ms.return_value = 3.0
        self.mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        self.mock_monitor.get_port_events.return_value = []

        await self.service.poll_once()

        # Phải gọi clear_all_reroute_flows để dọn dẹp flow table rác
        self.mock_flow_manager.clear_all_reroute_flows.assert_called_once()
        self.assertEqual(self.service._state["routing_state"], "DEFAULT")

    def test_07_ingest_external_telemetry(self):
        """Tiếp nhận đo đạc telemetry từ probe bên ngoài qua ingest_external_telemetry."""
        data = TelemetryData(
            bandwidth_mbps=45.0,
            latency_ms=8.5,
            packet_loss=0.01,
            active_path_id="16",
            dpid="12"
        )
        snapshot = self.service.ingest_external_telemetry(data)

        self.assertTrue(snapshot["is_controller_connected"])
        self.assertEqual(snapshot["status"], "online")
        self.assertEqual(snapshot["current_bandwidth"], 45.0)
        self.assertEqual(snapshot["latency_ms"], 8.5)
        self.assertEqual(snapshot["packet_loss"], 0.01)
        self.assertEqual(self.service._state["bottleneck_dpid"], "12")
        self.assertEqual(self.service.get_history()[-1], 45.0)

    async def test_08_update_hook_triggering(self):
        """Xác thực hook tự trị (AI Predictor & Policy Engine) được kích hoạt sau chu kỳ đo đạc."""
        hook_called = False
        received_bw = None

        def test_hook(snapshot):
            nonlocal hook_called, received_bw
            hook_called = True
            received_bw = snapshot["current_bandwidth"]

        self.service.set_update_hook(test_hook)

        self.mock_monitor.get_network_telemetry.return_value = {
            "is_connected": True,
            "active_switches": 4,
            "packet_loss": 0.0,
            "top_heavy_flows": []
        }
        self.mock_monitor.calculate_path_bandwidth.return_value = 18.2
        self.mock_monitor.get_bottleneck_switch.return_value = None
        self.mock_monitor.calculate_latency_ms.return_value = 2.0
        self.mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        self.mock_monitor.get_port_events.return_value = []

        await self.service.poll_once()

        self.assertTrue(hook_called)
        self.assertEqual(received_bw, 18.2)

    async def test_09_atomic_snapshot_waits_for_prediction_hook(self):
        """Không công bố cặp lệch pha (current_bandwidth mới + predicted_bandwidth cũ) khi hook AI đang chạy."""
        self.mock_monitor.get_network_telemetry.return_value = {
            "is_connected": True,
            "active_switches": 4,
            "packet_loss": 0.0,
            "top_heavy_flows": []
        }
        self.mock_monitor.calculate_path_bandwidth.return_value = 40.0
        self.mock_monitor.get_bottleneck_switch.return_value = None
        self.mock_monitor.calculate_latency_ms.return_value = 2.0
        self.mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        self.mock_monitor.get_port_events.return_value = []

        # Chu kỳ 1: ổn định ở 40.0 / 42.0
        async def hook_cycle1(_snap):
            self.service.set_predicted_bandwidth(42.0)

        self.service.set_update_hook(hook_cycle1)
        snap1 = await self.service.poll_once()
        self.assertEqual(snap1["current_bandwidth"], 40.0)
        self.assertEqual(snap1["predicted_bandwidth"], 42.0)
        self.assertEqual(snap1["telemetry_seq"], 1)

        # Chu kỳ 2: tải nhảy lên 190.0; trong lúc hook đang tính AI, reader bên ngoài chỉ thấy (40.0, 42.0)
        self.mock_monitor.calculate_path_bandwidth.return_value = 190.0
        mid_hook_snapshot = None

        async def hook_cycle2(_snap):
            nonlocal mid_hook_snapshot
            await asyncio.sleep(0.01)
            mid_hook_snapshot = self.service.get_latest_snapshot()
            self.service.set_predicted_bandwidth(196.8)

        self.service.set_update_hook(hook_cycle2)
        snap2 = await self.service.poll_once()

        self.assertEqual(mid_hook_snapshot["current_bandwidth"], 40.0)
        self.assertEqual(mid_hook_snapshot["predicted_bandwidth"], 42.0)
        self.assertEqual(snap2["current_bandwidth"], 190.0)
        self.assertEqual(snap2["predicted_bandwidth"], 196.8)
        self.assertEqual(snap2["telemetry_seq"], 2)
        self.assertGreater(snap2["snapshot_version"], snap1["snapshot_version"])
        self.assertIsNotNone(snap2["measured_at"])

    async def test_10_wait_for_snapshot_update_wakes_on_refresh(self):
        """wait_for_snapshot_update đánh thức ngay khi refresh_snapshot() hoặc poll_once() tạo version mới."""
        v0 = self.service.get_snapshot_version()

        async def trigger_refresh():
            await asyncio.sleep(0.02)
            self.service.refresh_snapshot()

        t = asyncio.create_task(trigger_refresh())
        v1 = await self.service.wait_for_snapshot_update(v0, timeout=1.0)
        await t
        self.assertGreater(v1, v0)

    async def test_11_poll_once_calls_unified_topology_at_most_once(self):
        """poll_once() chỉ gọi get_unified_topology() tối đa 1 lần qua get_active_path_summary trong thread pool."""
        from backend_ai.services.topology_service import topology_service

        self.mock_monitor.get_network_telemetry.return_value = {
            "is_connected": True,
            "active_switches": 4,
            "packet_loss": 0.0,
            "top_heavy_flows": []
        }
        self.mock_monitor.calculate_path_bandwidth.return_value = 30.0
        self.mock_monitor.get_bottleneck_switch.return_value = "12"
        self.mock_monitor.calculate_latency_ms.return_value = 4.5
        self.mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        self.mock_monitor.get_port_events.return_value = []

        with patch.object(
            topology_service,
            "get_unified_topology",
            wraps=topology_service.get_unified_topology,
        ) as spy_unified:
            await self.service.poll_once()
            self.assertEqual(spy_unified.call_count, 1)

    def test_12_fail_fast_when_policy_engine_errors(self):
        """Không nuốt lỗi hay bịa ngưỡng fallback 0.8 khi đọc policy_engine thất bại."""
        with patch("backend_ai.decision.policy.policy_engine.get_scaling_state_snapshot", side_effect=RuntimeError("Policy broken")):
            with self.assertLogs("backend_ai.services.telemetry", level="ERROR") as cm:
                with self.assertRaises(RuntimeError):
                    self.service.get_latest_snapshot(force_refresh=True)
                self.assertTrue(any("Không thể đọc trạng thái PolicyEngine" in log for log in cm.output))

    def test_13_update_routing_state_resets_history_on_physical_path_change(self):
        """Khi chuyển tuyến vật lý khác nhau, xóa _history cũ để không trộn số đo tuyến cũ cho GRU."""
        self.service._state["active_path_id"] = "16"
        self.service._state["current_bandwidth"] = 14.0
        self.service._state["predicted_bandwidth"] = 48.0
        self.service._history.extend([45.0, 47.0, 49.0])

        # Chuyển sang tuyến mới "15": phải xóa history cũ và chuyển sang trạng thái warm-up (predicted=None, is_ai_warmup=True)
        self.service.update_routing_state("15", "STEERED", {"ipv4_src": "10.0.5.10", "ipv4_dst": "10.0.4.11"})
        self.assertEqual(self.service.get_history(), [])
        self.assertIsNone(self.service._state["predicted_bandwidth"])
        self.assertTrue(self.service._state["is_ai_warmup"])
        self.assertEqual(self.service._state["ai_history_len"], 0)

        # Thêm số đo tuyến mới rồi cập nhật cùng path "15": không được xóa history
        self.service._history.append(15.5)
        self.service.update_routing_state("15", "STEERED", {"ipv4_src": "10.0.5.10", "ipv4_dst": "10.0.4.11"})
        self.assertEqual(self.service.get_history(), [15.5])

    async def test_14_poll_once_populates_down_links_and_syncs_surge_active(self):
        """poll_once() phải suy diễn down_links từ port_events/probe_links và tự đồng bộ surge_active."""
        self.mock_monitor.get_network_telemetry.return_value = {
            "is_connected": True,
            "active_switches": 4,
            "packet_loss": 0.0,
            "top_heavy_flows": [],
        }
        self.mock_monitor.calculate_path_bandwidth.return_value = 95.0
        self.mock_monitor.get_bottleneck_switch.return_value = "12"
        self.mock_monitor.calculate_latency_ms.return_value = 4.0
        self.mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        self.mock_monitor.get_port_events.return_value = [
            {"dpid": 12, "port_no": 3, "status": "DOWN", "link_down": True},
        ]

        snap_down = await self.service.poll_once()
        self.assertTrue(snap_down["surge_active"])
        self.assertEqual(self.service.get_state()["down_links"], [["12", "16"]])

        # Khi cổng phục hồi UP và tải giảm về 10 Mbps, down_links rỗng và surge_active=False
        self.mock_monitor.calculate_path_bandwidth.return_value = 10.0
        self.mock_monitor.get_port_events.return_value = [
            {"dpid": 12, "port_no": 3, "status": "DOWN", "link_down": True},
            {"dpid": 12, "port_no": 3, "status": "UP", "link_down": False},
        ]
        snap_up = await self.service.poll_once()
        self.assertFalse(snap_up["surge_active"])
        self.assertEqual(self.service.get_state()["down_links"], [])


if __name__ == "__main__":
    unittest.main()
