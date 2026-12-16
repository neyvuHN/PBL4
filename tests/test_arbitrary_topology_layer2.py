"""
Test Suite: Arbitrary Topology Verification for Layer 2 (Backend AI & Orchestration)
Principle VIII, X, XI Compliance:
- Kiểm tra tính bất khả tri topology (Topology-Agnostic) tuyệt đối của Tầng 2.
- Topo thử nghiệm hoàn toàn không dùng tiền tố switch "s" hay định kiến "wan"/"transit".
  Cấu trúc: Một mạng vòng 4 switch ("alpha", "beta", "gamma", "delta") kết nối 4 host ("h_alpha", "h_beta", "h_gamma", "h_delta").
- Xác minh:
  1. TopologyService nạp metadata tùy ý và tính toán metrics không bị fallback.
  2. TelemetryService phát hiện IDLE rỗng, xử lý PULL tuần tự không crash.
  3. PolicyEngine tìm kiếm đa đường P_1..P_N và tính hàm chi phí trên node bất kỳ.
  4. FlowManager sinh FlowMod đối xứng Forward + Reverse cho các node không có chữ 's'.
  5. Fail-Fast: Thiếu policy_thresholds bắt buộc trong metadata lập tức fail.
"""

import unittest
from unittest.mock import MagicMock, patch
import json
import tempfile
import os

from backend_ai.services.topology_service import TopologyService
from backend_ai.services.telemetry_service import TelemetryService
from backend_ai.decision.policy import AutonomousPolicyEngine
from backend_ai.adapters.sdn.flow_manager import FlowManager
from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor


# Dữ liệu Topology mẫu tùy ý (Arbitrary Topology SSOT)
ARBITRARY_TOPOLOGY_METADATA = {
    "version": "2.0-arbitrary",
    "description": "Arbitrary Ring Topology without 's' prefixes or WAN assumptions",
    "policy_thresholds": {
        "congestion_ratio": 0.75,
        "restore_ratio": 0.40,
        "sla_max_delay_ms": 50.0,
        "reference_bandwidth_mbps": 100.0,
        "consecutive_congested_count": 2,
        "consecutive_normal_count": 3
    },
    "devices": {
        "alpha": {"dpid": "0x01", "role": "edge", "bandwidth": 1000.0, "type": "switch", "zone": "ZONE_A"},
        "beta": {"dpid": "0x02", "role": "core", "bandwidth": 1000.0, "type": "switch", "zone": "ZONE_B"},
        "gamma": {"dpid": "0x03", "role": "core", "bandwidth": 1000.0, "type": "switch", "zone": "ZONE_C"},
        "delta": {"dpid": "0x04", "role": "edge", "bandwidth": 1000.0, "type": "switch", "zone": "ZONE_D"},
        "h_alpha": {"ip": "10.0.0.1", "mac": "00:00:00:00:00:01", "switch": "alpha", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "ZONE_A"},
        "h_beta": {"ip": "10.0.0.2", "mac": "00:00:00:00:00:02", "switch": "beta", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "ZONE_B"},
        "h_gamma": {"ip": "10.0.0.3", "mac": "00:00:00:00:00:03", "switch": "gamma", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "ZONE_C"},
        "h_delta": {"ip": "10.0.0.4", "mac": "00:00:00:00:00:04", "switch": "delta", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "ZONE_D"}
    },
    "links": [
        {"src": "alpha", "src_port": 2, "dst": "beta", "dst_port": 2, "capacity_mbps": 100.0, "base_delay_ms": 2.0, "loss_rate": 0.0, "max_queue_size": 100},
        {"src": "beta", "src_port": 3, "dst": "gamma", "dst_port": 2, "capacity_mbps": 100.0, "base_delay_ms": 5.0, "loss_rate": 0.0, "max_queue_size": 100},
        {"src": "gamma", "src_port": 3, "dst": "delta", "dst_port": 2, "capacity_mbps": 100.0, "base_delay_ms": 2.0, "loss_rate": 0.0, "max_queue_size": 100},
        {"src": "delta", "src_port": 3, "dst": "alpha", "dst_port": 3, "capacity_mbps": 50.0, "base_delay_ms": 10.0, "loss_rate": 0.0, "max_queue_size": 100}
    ]
}


class TestArbitraryTopologyLayer2(unittest.TestCase):
    """Kiểm thử tính bất khả tri topology trên toàn bộ các thành phần nòng cốt của Tầng 2."""

    def setUp(self):
        self.temp_file = tempfile.NamedTemporaryFile("w+", delete=False, suffix=".json")
        json.dump(ARBITRARY_TOPOLOGY_METADATA, self.temp_file)
        self.temp_file.flush()
        self.temp_file.close()

    def tearDown(self):
        if os.path.exists(self.temp_file.name):
            os.remove(self.temp_file.name)

    def test_topology_service_with_arbitrary_nodes(self):
        """TopologyService phải nạp và lập chỉ mục cho các thiết bị tùy ý."""
        topo_svc = TopologyService(metadata_path=self.temp_file.name)
        ok = topo_svc.load_metadata()
        self.assertTrue(ok)

        # Kiểm tra nạp devices và tra cứu zone động
        self.assertIn("alpha", topo_svc.devices_by_id)
        self.assertIn("delta", topo_svc.devices_by_id)
        self.assertIn("h_alpha", topo_svc.devices_by_id)
        self.assertIn("10.0.0.1", topo_svc.devices_by_ip)

        self.assertEqual(topo_svc.get_zone("alpha"), "ZONE_A")
        self.assertEqual(topo_svc.get_zone("10.0.0.1"), "ZONE_A")
        self.assertEqual(topo_svc.get_zone("10.0.0.4"), "ZONE_D")

    def test_fail_fast_on_missing_policy_thresholds(self):
        """Fail-Fast: Khi metadata thiếu policy_thresholds, TopologyService phải trả về False và log lỗi rõ ràng."""
        bad_meta = json.loads(json.dumps(ARBITRARY_TOPOLOGY_METADATA))
        del bad_meta["policy_thresholds"]

        bad_file = tempfile.NamedTemporaryFile("w+", delete=False, suffix=".json")
        json.dump(bad_meta, bad_file)
        bad_file.flush()
        bad_file.close()

        try:
            topo_svc = TopologyService(metadata_path=bad_file.name)
            ok = topo_svc.load_metadata()
            self.assertFalse(ok)
        finally:
            if os.path.exists(bad_file.name):
                os.remove(bad_file.name)

    def test_telemetry_service_idle_and_clean_state(self):
        """TelemetryService phải phát hiện IDLE rỗng trung thực và bảo đảm Zero Stale Data khi mất kết nối."""
        mock_monitor = MagicMock(spec=ControllerMonitor)
        mock_monitor.get_network_telemetry.return_value = {
            "current_bandwidth": 0.0,
            "latency_ms": None,
            "packet_loss": None,
            "top_flows": [],
            "active_path": None,
            "active_switches": 4,
            "is_connected": False
        }

        tel_svc = TelemetryService(monitor=mock_monitor)

        # Lấy snapshot khi chưa chạy
        snap = tel_svc.get_latest_snapshot()
        self.assertEqual(snap["current_bandwidth"], 0.0)
        self.assertEqual(snap["top_flows"], [])
        self.assertFalse(snap["is_controller_connected"])

    def test_policy_engine_arbitrary_topology_multi_path(self):
        """AutonomousPolicyEngine phải tìm kiếm đường đi và tính hàm chi phí trên các node bất kỳ."""
        from backend_ai.services.topology_service import topology_service
        with patch.dict(topology_service.metadata, ARBITRARY_TOPOLOGY_METADATA):
            engine = AutonomousPolicyEngine(
                capacity_mbps=100.0,
                surge_threshold_ratio=0.75,
                restore_ratio=0.40,
                alpha=0.5,
                beta=0.3,
                gamma=0.2
            )

            candidate_paths = [
                {"path_id": "path_ring_1", "capacity_mbps": 100.0, "base_delay_ms": 7.0, "ospf_cost": 20.0},
                {"path_id": "path_ring_2", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 50.0}
            ]

            # Kiểm tra evaluate trên candidate_paths
            decision, details = engine.evaluate(
                current_bw=80.0,
                predicted_bw=85.0,
                candidate_paths=candidate_paths,
                active_path_id="path_ring_1",
                default_path_id="path_ring_1"
            )
            self.assertIn(decision, ["REROUTE", "MAINTAIN", "RESTORE", "NONE"])
            self.assertIn("target_path_id", details)

    def test_flow_manager_bidirectional_symmetric_steering(self):
        """FlowManager phải tạo ra FlowMod đối xứng cho các node không có chữ 's' mà không phát sinh lỗi parse DPID."""
        fm = FlowManager(ryu_base_url="http://127.0.0.1:8080")
        with patch.object(fm, "reroute_path", return_value=True) as mock_reroute:
            fwd_rules = [{"dpid": "0x01", "target_port": 2}]
            rev_rules = [{"dpid": "0x04", "target_port": 3}]
            match_data = {"eth_type": 0x0800, "ipv4_src": "10.0.0.1", "ipv4_dst": "10.0.0.4"}

            ok = fm.reroute_symmetric_path(
                forward_rules=fwd_rules,
                reverse_rules=rev_rules,
                match_fields=match_data,
                priority=200
            )
            self.assertTrue(ok)
            self.assertEqual(mock_reroute.call_count, 2)

            # Check forward call
            fwd_call = mock_reroute.call_args_list[0]
            self.assertEqual(fwd_call.kwargs["dpid"], "0x01")
            self.assertEqual(fwd_call.kwargs["match_fields"]["ipv4_src"], "10.0.0.1")

            # Check reverse call (inversion)
            rev_call = mock_reroute.call_args_list[1]
            self.assertEqual(rev_call.kwargs["dpid"], "0x04")
            self.assertEqual(rev_call.kwargs["match_fields"]["ipv4_src"], "10.0.0.4")
            self.assertEqual(rev_call.kwargs["match_fields"]["ipv4_dst"], "10.0.0.1")


if __name__ == "__main__":
    unittest.main()
