"""
NHÓM E2E-05: FLOW MANAGER & CONTROL PIPELINE (TC-18 -> TC-22)
Kiểm tra FlowManager gửi FlowMod đối xứng sang ControllerTestServer biên mà không mock logic nội bộ.
"""

from backend_ai.adapters.sdn.flow_manager import FlowManager
from tests.e2e_layer2.infrastructure.test_environment import BaseE2ELayer2TestCase
from tests.e2e_layer2.oracles.independent_oracles import FlowModOracle


class TestE2E05_FlowControlPipeline(BaseE2ELayer2TestCase):
    """Nghiệm thu toàn bộ luồng điều khiển OpenFlow từ FlowManager sang biên Controller."""

    def test_TC_18_reroute_end_to_end(self):
        """TC-18: FlowManager gửi lệnh reroute, ControllerTestServer ghi nhận đúng DPID và output port."""
        fm = FlowManager(ryu_base_url=self.server.base_url)
        match_fwd = {"eth_type": 0x0800, "ipv4_src": "10.0.1.10", "ipv4_dst": "10.0.4.11"}
        ok = fm.reroute_path(dpid="12", target_port=4, match_fields=match_fwd, priority=200)
        self.assertTrue(ok)

        # Kiểm tra ControllerTestServer đã nhận được FlowMod
        self.assertEqual(len(self.server.recorded_flowmods), 1)
        req = self.server.recorded_flowmods[0]
        self.assertEqual(req["dpid"], 12)
        self.assertEqual(req["actions"][0]["port"], 4)

    def test_TC_19_bidirectional_steering(self):
        """TC-19: Elephant flow 5-tuple được cài đặt đủ 2 chiều Forward & Reverse đảo chiều chính xác."""
        fm = FlowManager(ryu_base_url=self.server.base_url)
        match_fwd = {
            "eth_type": 0x0800,
            "ipv4_src": "10.0.1.10",
            "ipv4_dst": "10.0.4.11",
            "ip_proto": 6,
            "tcp_dst": 5001
        }
        fwd_rules = [{"dpid": "12", "target_port": 4, "switch_name": "s12"}]
        rev_rules = [{"dpid": "16", "target_port": 1, "switch_name": "s16"}]

        ok = fm.reroute_symmetric_path(
            forward_rules=fwd_rules,
            reverse_rules=rev_rules,
            match_fields=match_fwd,
            priority=200
        )
        self.assertTrue(ok)

        # Server ghi nhận 2 requests
        self.assertEqual(len(self.server.recorded_flowmods), 2)
        fwd_req = self.server.recorded_flowmods[0]
        rev_req = self.server.recorded_flowmods[1]

        # Đối chiếu độc lập với FlowModOracle
        expected_rev_match = FlowModOracle.invert_5tuple(match_fwd)
        self.assertEqual(rev_req["match"]["ipv4_src"], expected_rev_match["ipv4_src"])
        self.assertEqual(rev_req["match"]["ipv4_dst"], expected_rev_match["ipv4_dst"])
        self.assertEqual(rev_req["match"]["tcp_src"], expected_rev_match["tcp_src"])

    def test_TC_20_selective_flow_isolation(self):
        """TC-20: Selective Flow Isolation - Chỉ flow voi mục tiêu bị steering, không nhầm lẫn flow khác."""
        fm = FlowManager(ryu_base_url=self.server.base_url)
        target_flow = {
            "eth_type": 0x0800,
            "ipv4_src": "10.0.1.10",
            "ipv4_dst": "10.0.4.11",
            "ip_proto": 6,
            "tcp_dst": 5001
        }
        fwd_rules = [{"dpid": "12", "target_port": 4}]
        rev_rules = [{"dpid": "16", "target_port": 1}]

        ok = fm.reroute_symmetric_path(
            forward_rules=fwd_rules,
            reverse_rules=rev_rules,
            match_fields=target_flow,
            priority=200
        )
        self.assertTrue(ok)

        # Kiểm tra flow mod đã cài: chính xác 5-tuple của target flow
        req_fwd = self.server.recorded_flowmods[0]
        self.assertEqual(req_fwd["match"]["tcp_dst"], 5001)
        self.assertEqual(req_fwd["match"]["ipv4_src"], "10.0.1.10")
        self.assertEqual(req_fwd["match"]["ipv4_dst"], "10.0.4.11")
        # Priority phải là 200 (cao hơn normal flow 100)
        self.assertEqual(req_fwd["priority"], 200)

    def test_TC_21_partial_execution_failure(self):
        """TC-21: Khi cài đặt Reverse rule thất bại (server trả lỗi), FlowManager báo False trung thực."""
        self.server.reject_reverse_rules = True
        fm = FlowManager(ryu_base_url=self.server.base_url)

        match_fwd = {"eth_type": 0x0800, "ipv4_src": "10.0.1.10", "ipv4_dst": "10.0.4.11", "tcp_dst": 5001}
        fwd_rules = [{"dpid": "12", "target_port": 4}]
        rev_rules = [{"dpid": "16", "target_port": 1}]

        ok = fm.reroute_symmetric_path(
            forward_rules=fwd_rules,
            reverse_rules=rev_rules,
            match_fields=match_fwd
        )
        self.assertFalse(ok, "Phải báo thất bại khi một chiều bị từ chối")

    def test_TC_22_restore_end_to_end(self):
        """TC-22: Lệnh clear_all_reroute_flows dọn dẹp các flow mod bẻ tuyến trên các switch."""
        fm = FlowManager(ryu_base_url=self.server.base_url)
        ok = fm.clear_all_reroute_flows()
        self.assertTrue(ok)
        self.assertGreater(len(self.server.recorded_deletions), 0)
