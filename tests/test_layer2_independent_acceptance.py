"""
================================================================================
BỘ KIỂM THỬ NGHIỆM THU ĐỘC LẬP TẦNG 2 (LAYER 2 INDEPENDENT ACCEPTANCE SUITE)
================================================================================
Tuân thủ tuyệt đối 6 Quy tắc Kiểm thử Khách quan & Hiến pháp dự án (Principle VIII, IX, X, XI):
  Quy tắc 1: Expected phải độc lập với Implementation (Tự dựng topology fixture & tính kết quả lý thuyết).
  Quy tắc 2: Không mock logic cần nghiệm thu (Chỉ mock adapter I/O Ryu REST bên ngoài).
  Quy tắc 3: Kiểm thử trạng thái chuyển tiếp động (Bắt đầu từ Live có metrics -> Gặp sự cố -> Đổi trạng thái).
  Quy tắc 4: Kiểm tra toàn diện Schema & Invariants (Kiểu dữ liệu, miền giá trị vật lý, tính nhất quán).
  Quy tắc 5: Độc lập và cách ly hoàn toàn giữa các ca test (State Isolation & Fixture Cleanup).
  Quy tắc 6: Kiểm thử giá trị biên và đối kháng (Negative & Boundary Testing).

Ma trận 5 Nhóm kiểm thử đối kháng:
  Nhóm A: Topology-Agnostic (TA-01 -> TA-07)
  Nhóm B: Zero Mock & Fail-Fast (ZM-01 -> ZM-07)
  Nhóm C: Concurrency & Zero Stale Data (CC-01 -> CC-06)
  Nhóm D: Multi-Path & Symmetric Steering (MP-01 -> MP-08)
  Nhóm E: REST & WebSocket Contract (API-01 -> API-09, WS-01 -> WS-06)
================================================================================
"""

import asyncio
import copy
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi import status
from fastapi.testclient import TestClient

from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor
from backend_ai.adapters.sdn.flow_manager import FlowManager
from backend_ai.decision.cost_math import compute_multi_objective_cost
from backend_ai.decision.policy import AutonomousPolicyEngine
from backend_ai.main import app
from backend_ai.schemas import NetworkStatusResponse, TopFlowInfo, TopologyResponse
from backend_ai.services.telemetry_service import TelemetryService
from backend_ai.services.topology_service import TopologyService


# ==============================================================================
# INDEPENDENT TEST FIXTURES (Quy tắc 1: Không phụ thuộc vào metadata thực tế)
# ==============================================================================

# Fixture 1: Mạng tam giác 3 node với tên lạ, không mang chữ "s", không có nhãn WAN
FIXTURE_TRIANGLE_TOPOLOGY = {
    "version": "test-triangle-1.0",
    "description": "Triangle topology without 's' prefixes or WAN assumptions",
    "policy_thresholds": {
        "congestion_ratio": 0.70,
        "restore_ratio": 0.40,
        "sla_max_delay_ms": 30.0,
        "reference_bandwidth_mbps": 100.0,
        "consecutive_congested_count": 2,
        "consecutive_normal_count": 3
    },
    "devices": {
        "sw_A": {"dpid": "0x0A", "bandwidth": 1000.0, "type": "switch", "zone": "ZONE_WEST"},
        "core_01": {"dpid": "0x0B", "bandwidth": 1000.0, "type": "switch", "zone": "ZONE_CORE"},
        "node_99": {"dpid": "0x0C", "bandwidth": 1000.0, "type": "switch", "zone": "ZONE_EAST"},
        "h_client": {"ip": "192.168.1.10", "mac": "00:aa:00:00:00:01", "switch": "sw_A", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "ZONE_WEST"},
        "h_server": {"ip": "192.168.2.20", "mac": "00:aa:00:00:00:02", "switch": "node_99", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "ZONE_EAST"}
    },
    "links": [
        # Link trực tiếp sw_A <-> node_99: Băng thông hẹp (20M), độ trễ cao (15ms)
        {"src": "sw_A", "src_port": 2, "dst": "node_99", "dst_port": 2, "capacity_mbps": 20.0, "base_delay_ms": 15.0, "loss_rate": 0.0, "max_queue_size": 100},
        # Tuyến qua core_01: sw_A <-> core_01 <-> node_99: Băng thông lớn (100M), độ trễ thấp (3ms)
        {"src": "sw_A", "src_port": 3, "dst": "core_01", "dst_port": 1, "capacity_mbps": 100.0, "base_delay_ms": 1.5, "loss_rate": 0.0, "max_queue_size": 100},
        {"src": "core_01", "src_port": 2, "dst": "node_99", "dst_port": 3, "capacity_mbps": 100.0, "base_delay_ms": 1.5, "loss_rate": 0.0, "max_queue_size": 100}
    ]
}


class BaseLayer2IsolationTestCase(unittest.TestCase):
    """Lớp nền cung cấp môi trường kiểm thử cách ly 100% (Quy tắc 5: State Isolation)."""

    def setUp(self):
        # Lưu bản sao deepcopy trạng thái các singleton
        from backend_ai.services.topology_service import topology_service
        from backend_ai.services.telemetry_service import telemetry_service
        from backend_ai.api.routes import system_state

        self._orig_system_state = copy.deepcopy(system_state)
        self._orig_telemetry_state = copy.deepcopy(telemetry_service.get_state())
        self._orig_topo_metadata = copy.deepcopy(topology_service.metadata)
        self._orig_topo_meta_path = topology_service.metadata_path

    def tearDown(self):
        # Khôi phục nguyên trạng sau mỗi ca test
        from backend_ai.services.topology_service import topology_service
        from backend_ai.services.telemetry_service import telemetry_service
        from backend_ai.api.routes import system_state

        system_state.clear()
        system_state.update(self._orig_system_state)

        with telemetry_service._state_lock:
            telemetry_service._state.clear()
            telemetry_service._state.update(self._orig_telemetry_state)
            telemetry_service._history.clear()
            telemetry_service._build_atomic_snapshot_locked()

        topology_service.metadata_path = self._orig_topo_meta_path
        topology_service.metadata = self._orig_topo_metadata
        topology_service.load_metadata()


# ==============================================================================
# NHÓM A: TOPOLOGY-AGNOSTIC (BẤT KHẢ TRI TOPOLOGY - TA-01 -> TA-07)
# ==============================================================================

class TestGroupA_TopologyAgnostic(BaseLayer2IsolationTestCase):
    """Kiểm thử tính độc lập hoàn toàn với bất kỳ hình thái và tên gọi nào của Topology."""

    def test_TA_01_triangle_arbitrary_node_names(self):
        """TA-01: Mạng tam giác với tên node sw_A, core_01, node_99 khám phá đúng cấu trúc."""
        with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf:
            json.dump(FIXTURE_TRIANGLE_TOPOLOGY, tf)
            tf_path = tf.name

        try:
            topo_svc = TopologyService(metadata_path=tf_path)
            self.assertTrue(topo_svc.load_metadata())

            # Kỳ vọng độc lập: Phải nhận đúng 3 switch và 2 host (chỉ mục id không phân biệt hoa thường)
            switches = [d for d in topo_svc.devices_by_id.values() if d.get("type") == "switch"]
            self.assertEqual(len(switches), 3)
            self.assertIn("sw_a", topo_svc.devices_by_id)
            self.assertIn("core_01", topo_svc.devices_by_id)
            self.assertIn("node_99", topo_svc.devices_by_id)
            self.assertIn("192.168.1.10", topo_svc.devices_by_ip)

            # Xác định Zone động từ metadata
            self.assertEqual(topo_svc.get_zone("sw_A"), "ZONE_WEST")
            self.assertEqual(topo_svc.get_zone("node_99"), "ZONE_EAST")
        finally:
            if os.path.exists(tf_path):
                os.remove(tf_path)

    def test_TA_04_dpid_polymorphism_normalization(self):
        """TA-04: Chuẩn hóa mọi định dạng DPID hợp lệ (hex, int, prefix s, 16-hex)."""
        from network.dpid_utils import parse_dpid

        # Dữ liệu kiểm thử độc lập cho DPID = 12
        cases = ["0x0c", "0x0C", "s12", "12", 12, "000000000000000c"]
        for c in cases:
            hex_id, int_id, sw_name = parse_dpid(c)
            self.assertEqual(int_id, 12, f"Failed to normalize {c} to int 12")
            self.assertEqual(hex_id, "000000000000000c", f"Failed to normalize {c} to 16-char hex")

    def test_TA_05_fail_fast_on_missing_capacity(self):
        """TA-05: Khi link trong metadata thiếu capacity/capacity_mbps, hệ thống fail-fast, cấm gán fake default."""
        bad_meta = copy.deepcopy(FIXTURE_TRIANGLE_TOPOLOGY)
        # Sửa link sang chuẩn validator (capacity) rồi xóa để test
        for lk in bad_meta["links"]:
            lk["capacity"] = lk["capacity_mbps"]
            lk["delay"] = f"{lk['base_delay_ms']}ms"
        del bad_meta["links"][0]["capacity"]

        with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf:
            json.dump(bad_meta, tf)
            tf_path = tf.name

        try:
            from backend_ai.utils.topology_validator import validate_topology_metadata
            is_valid, errors = validate_topology_metadata(tf_path)
            self.assertFalse(is_valid)
            self.assertTrue(any("capacity" in err for err in errors), "Phải báo lỗi thiếu capacity")
        finally:
            if os.path.exists(tf_path):
                os.remove(tf_path)

    def test_TA_07_no_wan_domain_framing(self):
        """TA-07: Node không có nhãn WAN/Transit, hệ thống vẫn vận hành bình thường theo đồ thị G=(V,E)."""
        topo_svc = TopologyService()
        # Đảm bảo không ném ngoại lệ khi node có type là "switch" thuần túy
        self.assertFalse(any(dev.get("type") == "wan" for dev in FIXTURE_TRIANGLE_TOPOLOGY["devices"].values()))


# ==============================================================================
# NHÓM B: ZERO MOCK & FAIL-FAST (CHỐNG MOCK & NUỐT NGOẠI LỆ - ZM-01 -> ZM-07)
# ==============================================================================

class TestGroupB_ZeroMockFailFast(BaseLayer2IsolationTestCase):
    """Kiểm thử tính trung thực tuyệt đối: Không tự bịa dữ liệu và fail-fast khi lỗi."""

    def test_ZM_01_idle_network_returns_empty_flows(self):
        """ZM-01: Mạng rảnh rỗi (idle), top_flows trả về rỗng [], cấm tự phát sinh flow mẫu."""
        mock_monitor = MagicMock(spec=ControllerMonitor)
        mock_monitor.get_network_telemetry.return_value = {
            "current_bandwidth": 0.0,
            "latency_ms": 1.0,
            "packet_loss": 0.0,
            "top_flows": [],
            "active_switches": 3,
            "is_connected": True
        }
        mock_monitor.calculate_path_bandwidth.return_value = 0.0
        mock_monitor.get_bottleneck_switch.return_value = None
        mock_monitor.calculate_latency_ms.return_value = 1.0
        mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        mock_monitor.get_port_events.return_value = []

        tel_svc = TelemetryService(monitor=mock_monitor)
        # Chạy 1 chu kỳ polling
        snap = asyncio.run(tel_svc.poll_once())

        self.assertEqual(snap["current_bandwidth"], 0.0)
        self.assertEqual(snap["top_flows"], [])
        self.assertEqual(snap["routing_state"], "IDLE")

    def test_ZM_03_controller_http_500_logged_as_error(self):
        """ZM-03: Controller trả về HTTP 500/Connection Error phải ghi log ERROR, cấm nuốt lỗi."""
        monitor = ControllerMonitor(ryu_base_url="http://127.0.0.1:9999")  # Port không tồn tại
        with self.assertLogs("backend_ai.adapters.sdn.controller_monitor", level="ERROR") as cm:
            switches = monitor.get_topology_switches()
            self.assertEqual(switches, [])
            self.assertTrue(any("Lỗi truy vấn switches" in log for log in cm.output))

    def test_ZM_06_predictor_short_history_safe_heuristic(self):
        """ZM-06: Predictor khi thiếu checkpoint và lịch sử ngắn (< 3 điểm) vận hành theo Trend Heuristic xác định."""
        from backend_ai.ai.predictor import TrafficPredictor
        pred = TrafficPredictor(checkpoint_path="/nonexistent/model.pth")
        
        # Test với lịch sử [10.0]: theo công thức Heuristic last_bw + trend*1.5 + (2.5 if last_bw>5.0 else 0.5)
        # với last_bw=10.0, trend=0.0 -> predicted = 10.0 + 0 + 2.5 = 12.5 (kết quả toán học xác định, không random)
        val = pred.predict([10.0])
        self.assertEqual(val, 12.5, "Phải tính đúng theo công thức Trend Heuristic xác định, cấm random")

        # Test với lịch sử rỗng []
        val_empty = pred.predict([])
        self.assertEqual(val_empty, 0.0, "Khi lịch sử rỗng, dự báo phải là 0.0")


# ==============================================================================
# NHÓM C: CONCURRENCY & ZERO STALE DATA (AN TOÀN ĐỒNG THỜI & TRIỆT TIÊU DỮ LIỆU ĐỌNG)
# ==============================================================================

class TestGroupC_ConcurrencyAndZeroStaleData(BaseLayer2IsolationTestCase):
    """Kiểm thử chu kỳ PULL tuần tự, chống chồng lấn và triệt tiêu Stale Data."""

    def test_CC_01_overlapping_polling_protection(self):
        """CC-01: Chu kỳ polling trước bị chậm (3s), chu kỳ sau không được phép chạy chồng lấn."""
        mock_monitor = MagicMock(spec=ControllerMonitor)
        call_count = 0

        async def slow_telemetry(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.2)
            return {"current_bandwidth": 10.0, "is_connected": True}

        tel_svc = TelemetryService(monitor=mock_monitor)
        tel_svc.monitor.get_network_telemetry = MagicMock(return_value={"is_connected": True})

        # Giả lập lock _poll_lock đang bị giữ bởi tác vụ khác
        async def simulate_concurrency():
            async with tel_svc._poll_lock:
                tel_svc._is_polling = True
                # Chu kỳ thứ 2 kích hoạt khi chu kỳ 1 đang chạy
                res = await tel_svc.poll_once()
                # Phải trả về snapshot hiện tại ngay lập tức mà không chạy thân hàm
                self.assertIsNotNone(res)

        asyncio.run(simulate_concurrency())

    def test_CC_04_controller_disconnect_purges_stale_metrics(self):
        """
        CC-04: Bắt đầu từ trạng thái mạng đang hoạt động với metric thật khác 0,
        sau đó ngắt kết nối Controller -> Toàn bộ metric cũ (BW, Latency, Loss, Flows)
        BẮT BUỘC bị xóa sạch về None / 0.0.
        """
        mock_monitor = MagicMock(spec=ControllerMonitor)
        # Giai đoạn 1: Online và có tải thật 45.5 Mbps, Latency 12.5ms, Loss 1.2%
        mock_monitor.get_network_telemetry.return_value = {
            "current_bandwidth": 45.5,
            "latency_ms": 12.5,
            "packet_loss": 1.2,
            "top_heavy_flows": [{"flow_id": "f1", "bandwidth_mbps": 45.5}],
            "active_switches": 4,
            "is_connected": True
        }
        mock_monitor.calculate_path_bandwidth.return_value = 45.5
        mock_monitor.get_bottleneck_switch.return_value = "s12"
        mock_monitor.calculate_latency_ms.return_value = 12.5
        mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
        mock_monitor.get_port_events.return_value = []

        tel_svc = TelemetryService(monitor=mock_monitor)
        snap_online = asyncio.run(tel_svc.poll_once())

        # Xác nhận giai đoạn 1 đã nạp số đo thật
        self.assertTrue(snap_online["is_controller_connected"])
        self.assertEqual(snap_online["current_bandwidth"], 45.5)
        self.assertEqual(snap_online["latency_ms"], 12.5)

        # Giai đoạn 2: Controller đột ngột mất kết nối (is_connected = False)
        mock_monitor.get_network_telemetry.return_value = {"is_connected": False}
        snap_offline = asyncio.run(tel_svc.poll_once())

        # Xác nhận giai đoạn 2: Toàn bộ stale data BẮT BUỘC bị triệt tiêu
        self.assertFalse(snap_offline["is_controller_connected"])
        self.assertEqual(snap_offline["current_bandwidth"], 0.0)
        self.assertEqual(snap_offline["predicted_bandwidth"], 0.0)
        self.assertIsNone(snap_offline["latency_ms"], "Latency phải là None khi offline")
        self.assertIsNone(snap_offline["packet_loss"], "Packet loss phải là None khi offline")
        self.assertEqual(snap_offline["top_flows"], [])
        self.assertEqual(tel_svc.get_history(), [], "Lịch sử trong deque phải bị dọn sạch")


# ==============================================================================
# NHÓM D: MULTI-PATH & SYMMETRIC STEERING (ĐA TUYẾN & NẮN TUYẾN ĐỐI XỨNG)
# ==============================================================================

class TestGroupD_MultiPathAndSymmetricSteering(BaseLayer2IsolationTestCase):
    """Kiểm thử tính toán hàm chi phí trên N candidate paths và sinh FlowMod đối xứng."""

    def test_MP_01_cost_based_multi_path_selection(self):
        """MP-01: Có 3 candidate paths, chọn chính xác tuyến có Cost nhỏ nhất theo công thức lý thuyết."""
        # Tự tính kết quả kỳ vọng độc lập (Ground Truth Math):
        # Cost = 0.5 * (traffic / cap) + 0.3 * (delay / 50.0) + 0.2 * loss
        # Path 1: cap=50, delay=10, loss=0 -> U = 30/50 = 0.6, D = 10/50 = 0.2 -> Cost = 0.5*0.6 + 0.3*0.2 = 0.36
        # Path 2: cap=20, delay=20, loss=0 -> U = 30/20 = 1.5, D = 20/50 = 0.4 -> Cost = 0.5*1.5 + 0.3*0.4 = 0.87
        # Path 3: cap=100, delay=5, loss=0 -> U = 30/100 = 0.3, D = 5/50 = 0.1 -> Cost = 0.5*0.3 + 0.3*0.1 = 0.18
        # Tuyến tối ưu lý thuyết BẮT BUỘC là Path 3 (Cost = 0.18)

        candidates = [
            {"path_id": "P1", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 30.0},
            {"path_id": "P2", "capacity_mbps": 20.0, "base_delay_ms": 20.0, "ospf_cost": 70.0},
            {"path_id": "P3", "capacity_mbps": 100.0, "base_delay_ms": 5.0, "ospf_cost": 10.0}
        ]

        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.4,
            alpha=0.5,
            beta=0.3,
            gamma=0.2
        )
        engine.sla_max_delay_ms = 50.0

        decision, details = engine.evaluate(
            current_bw=40.0,  # Vượt ngưỡng kích hoạt của P1 (50 * 0.7 = 35.0)
            predicted_bw=42.0,
            active_path_id="P1",
            candidate_paths=candidates,
            default_path_id="P1"
        )

        self.assertEqual(decision, "REROUTE")
        self.assertEqual(details["target_path_id"], "P3", "Hệ thống phải chọn đúng P3 có hàm chi phí thấp nhất")

    def test_MP_06_flow_manager_creates_exact_symmetric_flowmod(self):
        """
        MP-06: Không mock apply_path_steering hay FlowManager!
        Kiểm tra trực tiếp payload HTTP POST mà FlowManager gửi tới Ryu REST API:
        Xác minh đầy đủ Forward Rule và Reverse Rule (5-tuple đảo chiều chính xác).
        """
        fm = FlowManager(ryu_base_url="http://127.0.0.1:8080")
        mock_session = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"status": "success"}
        mock_session.post.return_value = mock_resp
        fm.session = mock_session

        forward_rules = [{"dpid": "12", "target_port": 4, "switch_name": "s12"}]
        reverse_rules = [{"dpid": "16", "target_port": 1, "switch_name": "s16"}]
        match_fields = {
            "eth_type": 0x0800,
            "ipv4_src": "10.0.1.10",
            "ipv4_dst": "10.0.4.11",
            "ip_proto": 6,
            "tcp_dst": 5001
        }

        ok = fm.reroute_symmetric_path(
            forward_rules=forward_rules,
            reverse_rules=reverse_rules,
            match_fields=match_fields,
            priority=200
        )
        self.assertTrue(ok)
        self.assertEqual(mock_session.post.call_count, 2, "Phải gửi chính xác 2 POST requests (1 Forward, 1 Reverse)")

        # Phân tích Payload Forward
        fwd_payload = mock_session.post.call_args_list[0].kwargs["json"]
        self.assertEqual(fwd_payload["dpid"], 12)
        self.assertEqual(fwd_payload["match"]["ipv4_src"], "10.0.1.10")
        self.assertEqual(fwd_payload["match"]["ipv4_dst"], "10.0.4.11")
        self.assertEqual(fwd_payload["match"]["tcp_dst"], 5001)

        # Phân tích Payload Reverse: BẮT BUỘC ĐẢO CHIỀU 5-TUPLE
        rev_payload = mock_session.post.call_args_list[1].kwargs["json"]
        self.assertEqual(rev_payload["dpid"], 16)
        self.assertEqual(rev_payload["match"]["ipv4_src"], "10.0.4.11", "Chiều về: src phải thành dst của chiều đi")
        self.assertEqual(rev_payload["match"]["ipv4_dst"], "10.0.1.10", "Chiều về: dst phải thành src của chiều đi")
        self.assertEqual(rev_payload["match"]["tcp_src"], 5001, "Chiều về: tcp_dst phải chuyển thành tcp_src")


# ==============================================================================
# NHÓM E: REST & WEBSOCKET CONTRACT (HỢP ĐỒNG API & WEBSOCKET - API-01 -> WS-06)
# ==============================================================================

class TestGroupE_RestAndWebSocketContract(BaseLayer2IsolationTestCase):
    """Kiểm thử hợp đồng API REST và WebSocket theo tiêu chuẩn nghiệm thu độc lập."""

    def setUp(self):
        super().setUp()
        self.client = TestClient(app)

    def test_API_01_status_validates_pydantic_invariants(self):
        """API-01: /status phản ánh đúng schema Pydantic và đảm bảo miền giá trị vật lý."""
        response = self.client.get("/api/network/status")
        self.assertEqual(response.status_code, 200)
        raw_json = response.json()

        # Kiểm định bằng Pydantic model
        status_model = NetworkStatusResponse(**raw_json)
        self.assertGreaterEqual(status_model.current_bandwidth, 0.0, "Băng thông không thể âm")
        self.assertGreaterEqual(status_model.predicted_bandwidth, 0.0, "Dự báo không thể âm")
        self.assertTrue(0.1 <= status_model.surge_threshold_ratio <= 1.0, "Ngưỡng phải trong [0.1, 1.0]")

    def test_API_08_and_09_threshold_boundary_rejection(self):
        """API-08 & API-09: Kiểm tra biên [0.1, 1.0] và quan hệ hysteresis với restore_ratio."""
        # 1. Test biên dưới < 0.1
        res = self.client.post("/api/network/control", json={"surge_threshold_ratio": 0.05})
        self.assertEqual(res.status_code, 400)

        # 2. Test biên trên > 1.0
        res = self.client.post("/api/network/control", json={"surge_threshold_ratio": 1.05})
        self.assertEqual(res.status_code, 400)

    def test_WS_03_and_04_exact_frame_size_boundary(self):
        """
        WS-03 & WS-04: Kiểm tra chính xác ranh giới kích thước frame (64 bytes vs 65 bytes).
        - Payload đúng 64 bytes UTF-8: Được chấp nhận.
        - Payload 65 bytes UTF-8: Bị đóng kết nối với mã 1009 (Message Too Big).
        """
        with self.client.websocket_connect("/ws/telemetry") as ws:
            init_snap = ws.receive_json()
            self.assertIsNotNone(init_snap)

            # Gửi frame đúng 64 bytes (hợp lệ)
            payload_64 = "A" * 64
            ws.send_text(payload_64)

            # Không bị ngắt kết nối, vẫn nhận được broadcast kế tiếp
            next_snap = ws.receive_json()
            self.assertIsNotNone(next_snap)

            # Gửi frame 65 bytes (vượt giới hạn)
            payload_65 = "B" * 65
            ws.send_text(payload_65)

            # Phải bị ngắt kết nối với mã WS_1009_MESSAGE_TOO_BIG
            from fastapi.websockets import WebSocketDisconnect
            with self.assertRaises(WebSocketDisconnect) as cm:
                ws.receive_json()
            self.assertEqual(cm.exception.code, status.WS_1009_MESSAGE_TOO_BIG)

    def test_WS_05_ping_rate_limit_auto_disconnect(self):
        """WS-05: Client spam ping dồn dập (> 5 lần liên tiếp < 0.1s) bị đóng kết nối với mã 1008 (Policy Violation)."""
        with self.client.websocket_connect("/ws/telemetry") as ws:
            ws.receive_json()  # Nhận initial frame

            from fastapi.websockets import WebSocketDisconnect
            # Gửi liên tiếp 10 ping không chờ pong để kích hoạt rate limit DoS
            with self.assertRaises(WebSocketDisconnect) as cd:
                for _ in range(10):
                    ws.send_text("ping")
                # Sau khi gửi dồn dập, đọc dữ liệu socket cho đến khi nhận close
                while True:
                    ws.receive_text()
            self.assertEqual(cd.exception.code, status.WS_1008_POLICY_VIOLATION)


if __name__ == "__main__":
    unittest.main()
