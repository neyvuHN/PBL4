"""
Unit Tests for FlowManager & Route Steering Logic
Kiểm tra tính tuân thủ của FlowManager (Principle VIII.2, Principle IX, Principle X):
- Không silent fallback khi match_fields is None
- hard_timeout = 0 mặc định để chống Flapping
- delete_reroute_path và clear_all_reroute_flows giải quyết Zombie rules
- apply_path_steering trong backend_ai.api.routes
"""

import unittest
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager
from backend_ai.api.routes import apply_path_steering, extract_elephant_flow_match

TEST_DPID_A = "s12"
TEST_DPID_B = "s14"
TEST_PORT = 4


class TestFlowManagerAndSteering(unittest.TestCase):

    def setUp(self):
        self.fm = FlowManager(ryu_base_url="http://127.0.0.1:8080")

    def test_01_reroute_path_rejects_none_match_fields(self):
        """Principle VIII.2: Từ chối silent fallback sang fake default khi thiếu match_fields."""
        success = self.fm.reroute_path(dpid="12", target_port=4, match_fields=None)
        self.assertFalse(success)
        self.assertIn("Thiếu match_fields", self.fm.last_status.get("error", ""))

    @patch("controller.flow_manager.FlowManager.reroute_path")
    def test_02b_reroute_symmetric_path(self, mock_reroute):
        """Principle XI.3 & Tiêu chí 4: Nắn tuyến đối xứng 2 chiều tự động đảo 5-tuple."""
        mock_reroute.return_value = True
        fwd_rules = [{"dpid": "12", "target_port": 4}]
        rev_rules = [{"dpid": "7", "target_port": 6}, {"dpid": "8", "target_port": 6}]
        match_data = {"eth_type": 0x0800, "ipv4_src": "10.0.1.2", "ipv4_dst": "10.0.4.1", "tcp_dst": 5001}

        ok = self.fm.reroute_symmetric_path(
            forward_rules=fwd_rules,
            reverse_rules=rev_rules,
            match_fields=match_data,
            priority=200
        )
        self.assertTrue(ok)
        self.assertEqual(mock_reroute.call_count, 3)

        # Kiểm tra cuộc gọi thứ 1 (Forward)
        first_call = mock_reroute.call_args_list[0]
        self.assertEqual(first_call.kwargs["dpid"], "12")
        self.assertEqual(first_call.kwargs["target_port"], 4)
        self.assertEqual(first_call.kwargs["match_fields"]["ipv4_src"], "10.0.1.2")
        self.assertEqual(first_call.kwargs["match_fields"]["ipv4_dst"], "10.0.4.1")

        # Kiểm tra cuộc gọi thứ 2 (Reverse - đảo ngược src/dst)
        second_call = mock_reroute.call_args_list[1]
        self.assertEqual(second_call.kwargs["dpid"], "7")
        self.assertEqual(second_call.kwargs["target_port"], 6)
        self.assertEqual(second_call.kwargs["match_fields"]["ipv4_src"], "10.0.4.1")
        self.assertEqual(second_call.kwargs["match_fields"]["ipv4_dst"], "10.0.1.2")
        self.assertEqual(second_call.kwargs["match_fields"]["tcp_src"], 5001)

    @patch("requests.Session.post")
    def test_02_reroute_path_posts_with_zero_timeout(self, mock_post):
        """Chống Flapping: hard_timeout và idle_timeout mặc định bằng 0."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_post.return_value = mock_resp

        match_data = {"eth_type": 0x0800, "ipv4_dst": "10.0.4.1", "tcp_dst": 5001}
        success = self.fm.reroute_path(
            dpid=TEST_DPID_A,
            target_port=TEST_PORT,
            match_fields=match_data
        )
        self.assertTrue(success)
        self.assertTrue(mock_post.called)

        # Kiểm tra payload
        call_args, call_kwargs = mock_post.call_args
        payload = call_kwargs["json"]
        self.assertEqual(payload["hard_timeout"], 0)
        self.assertEqual(payload["idle_timeout"], 0)
        self.assertEqual(payload["match"], match_data)
        self.assertEqual(payload["cookie"], 100)
        self.assertEqual(payload["actions"], [{"type": "OUTPUT", "port": TEST_PORT}])

    @patch("controller.flow_manager.FlowManager.reroute_path")
    def test_02b_reroute_symmetric_path(self, mock_reroute):
        """Principle XI.3 & Tiêu chí 4: Nắn tuyến đối xứng 2 chiều tự động đảo 5-tuple."""
        mock_reroute.return_value = True
        fwd_rules = [{"dpid": "12", "target_port": 4}]
        rev_rules = [{"dpid": "7", "target_port": 6}, {"dpid": "8", "target_port": 6}]
        match_data = {"eth_type": 0x0800, "ipv4_src": "10.0.1.2", "ipv4_dst": "10.0.4.1", "tcp_dst": 5001}

        ok = self.fm.reroute_symmetric_path(
            forward_rules=fwd_rules,
            reverse_rules=rev_rules,
            match_fields=match_data,
            priority=200
        )
        self.assertTrue(ok)
        self.assertEqual(mock_reroute.call_count, 3)

        # Kiểm tra cuộc gọi thứ 1 (Forward)
        first_call = mock_reroute.call_args_list[0]
        self.assertEqual(first_call.kwargs["dpid"], "12")
        self.assertEqual(first_call.kwargs["target_port"], 4)
        self.assertEqual(first_call.kwargs["match_fields"]["ipv4_src"], "10.0.1.2")
        self.assertEqual(first_call.kwargs["match_fields"]["ipv4_dst"], "10.0.4.1")

        # Kiểm tra cuộc gọi thứ 2 (Reverse - đảo ngược src/dst)
        second_call = mock_reroute.call_args_list[1]
        self.assertEqual(second_call.kwargs["dpid"], "7")
        self.assertEqual(second_call.kwargs["target_port"], 6)
        self.assertEqual(second_call.kwargs["match_fields"]["ipv4_src"], "10.0.4.1")
        self.assertEqual(second_call.kwargs["match_fields"]["ipv4_dst"], "10.0.1.2")
        self.assertEqual(second_call.kwargs["match_fields"]["tcp_src"], 5001)

    @patch("requests.Session.post")
    def test_03_delete_reroute_path(self, mock_post):
        """RESTORE: Gửi yêu cầu xóa flow với cookie=100 qua /stats/flowentry/delete."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_post.return_value = mock_resp

        success = self.fm.delete_reroute_path(dpid=TEST_DPID_A, priority=200)
        self.assertTrue(success)
        self.assertTrue(mock_post.called)

        call_args, call_kwargs = mock_post.call_args
        self.assertIn("/stats/flowentry/delete", call_args[0])
        payload = call_kwargs["json"]
        self.assertEqual(payload["cookie"], 100)
        self.assertEqual(payload["cookie_mask"], 0xFFFFFFFFFFFFFFFF)

    @patch("controller.flow_manager.FlowManager.delete_reroute_path")
    def test_04_clear_all_reroute_flows(self, mock_delete):
        """Principle IX: Dọn sạch zombie state trên toàn bộ switch biên."""
        mock_delete.return_value = True
        success = self.fm.clear_all_reroute_flows(dpids=[TEST_DPID_A, TEST_DPID_B])
        self.assertTrue(success)
        self.assertEqual(mock_delete.call_count, 2)

    @patch("controller.flow_manager.FlowManager.get_all_switches")
    def test_04b_clear_all_reroute_flows_fails_when_ryu_offline(self, mock_switches):
        """Principle IX.2: Không được trả về True khi Ryu Controller offline / không tìm thấy switch."""
        mock_switches.return_value = []
        success = self.fm.clear_all_reroute_flows()
        self.assertFalse(success)
        self.assertIn("Không tìm thấy switch nào hoặc mất kết nối", self.fm.last_status.get("error", ""))

    def test_05_extract_elephant_flow_match(self):
        """Trích xuất 5-tuple của luồng nặng nhất phục vụ Selective Flow Steering."""
        top_flows = [
            {
                "src_ip": "10.0.1.2",
                "dst_ip": "10.0.4.1",
                "protocol": "TCP",
                "dst_port": 5001,
                "bandwidth_mbps": 45.0
            },
            {
                "src_ip": "10.0.1.3",
                "dst_ip": "10.0.4.2",
                "protocol": "HTTP",
                "dst_port": 80,
                "bandwidth_mbps": 2.0
            }
        ]
        match = extract_elephant_flow_match(top_flows)
        self.assertIsNotNone(match)
        self.assertEqual(match["ipv4_src"], "10.0.1.2")
        self.assertEqual(match["ipv4_dst"], "10.0.4.1")
        self.assertEqual(match["ip_proto"], 6)
        self.assertEqual(match["tcp_dst"], 5001)

    @patch("controller.flow_manager.FlowManager.reroute_path")
    @patch("controller.flow_manager.FlowManager.delete_reroute_path")
    def test_06_apply_path_steering_backup_and_primary(self, mock_delete, mock_reroute):
        """Kiểm tra điều phối đối xứng hai chiều REROUTE (tuyến ứng viên '17') và RESTORE (tuyến mặc định '16') trong routes.py."""
        mock_reroute.return_value = True
        mock_delete.return_value = True

        # REROUTE sang candidate path '17' (Đối xứng 2 chiều theo flow: Forward Edge A s12 -> WAN + Reverse Core s7, s8 -> WAN = 3 switches)
        match = {"in_port": 1, "ipv4_src": "10.0.5.10", "ipv4_dst": "10.0.4.11"}
        ok_backup = apply_path_steering("17", match_fields=match)
        self.assertTrue(ok_backup)
        self.assertEqual(mock_reroute.call_count, 3)

        # RESTORE về default path '16' (Xóa toàn bộ rule reroute đối xứng ở 3 switches)
        ok_primary = apply_path_steering("16", match_fields=match)
        self.assertTrue(ok_primary)
        self.assertEqual(mock_delete.call_count, 3)

    def test_07_invalid_dpid_fails_fast(self):
        """Principle VIII.2 & IX.3: DPID không hợp lệ phải fail-fast, không gửi dpid: 0 sang Ryu."""
        success = self.fm.reroute_path(dpid="s99_non_existent", target_port=4, match_fields={"in_port": 1})
        self.assertFalse(success)
        self.assertIn("không hợp lệ", self.fm.last_status.get("error", ""))

    def test_08_invalid_target_port(self):
        """target_port <= 0 phải bị từ chối ngay lập tức."""
        success = self.fm.reroute_path(dpid=TEST_DPID_A, target_port=0, match_fields={"in_port": 1})
        self.assertFalse(success)
        self.assertIn("target_port không hợp lệ", self.fm.last_status.get("error", ""))

    @patch("controller.flow_manager.FlowManager.reroute_path")
    def test_02b_reroute_symmetric_path(self, mock_reroute):
        """Principle XI.3 & Tiêu chí 4: Nắn tuyến đối xứng 2 chiều tự động đảo 5-tuple."""
        mock_reroute.return_value = True
        fwd_rules = [{"dpid": "12", "target_port": 4}]
        rev_rules = [{"dpid": "7", "target_port": 6}, {"dpid": "8", "target_port": 6}]
        match_data = {"eth_type": 0x0800, "ipv4_src": "10.0.1.2", "ipv4_dst": "10.0.4.1", "tcp_dst": 5001}

        ok = self.fm.reroute_symmetric_path(
            forward_rules=fwd_rules,
            reverse_rules=rev_rules,
            match_fields=match_data,
            priority=200
        )
        self.assertTrue(ok)
        self.assertEqual(mock_reroute.call_count, 3)

        # Kiểm tra cuộc gọi thứ 1 (Forward)
        first_call = mock_reroute.call_args_list[0]
        self.assertEqual(first_call.kwargs["dpid"], "12")
        self.assertEqual(first_call.kwargs["target_port"], 4)
        self.assertEqual(first_call.kwargs["match_fields"]["ipv4_src"], "10.0.1.2")
        self.assertEqual(first_call.kwargs["match_fields"]["ipv4_dst"], "10.0.4.1")

        # Kiểm tra cuộc gọi thứ 2 (Reverse - đảo ngược src/dst)
        second_call = mock_reroute.call_args_list[1]
        self.assertEqual(second_call.kwargs["dpid"], "7")
        self.assertEqual(second_call.kwargs["target_port"], 6)
        self.assertEqual(second_call.kwargs["match_fields"]["ipv4_src"], "10.0.4.1")
        self.assertEqual(second_call.kwargs["match_fields"]["ipv4_dst"], "10.0.1.2")
        self.assertEqual(second_call.kwargs["match_fields"]["tcp_src"], 5001)

    @patch("requests.Session.post")
    def test_09_set_meter_qos(self, mock_post):
        """Kiểm tra cấu hình Meter QoS thành công với rate_limit_mbps."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_post.return_value = mock_resp

        success = self.fm.set_meter_qos(dpid=TEST_DPID_A, meter_id=1, rate_limit_mbps=15.0)
        self.assertTrue(success)
        call_args, call_kwargs = mock_post.call_args
        payload = call_kwargs["json"]
        self.assertEqual(payload["meter_id"], 1)
        self.assertEqual(payload["bands"][0]["rate"], 15000)


if __name__ == "__main__":
    unittest.main()
