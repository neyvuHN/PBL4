"""
Test Passive Monitoring (OpenFlow Port Stats Utilization & Flow Stats Top Heavy Flows)
Kiểm thử chức năng tính % Utilization theo cổng, phân giải dung lượng cổng không hardcode,
và tính toán tỷ lệ mất gói tức thời không cumulative bias.
"""

import time
import unittest
from unittest.mock import MagicMock, patch
from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor


class TestPassiveMonitoring(unittest.TestCase):
    """Kiểm thử giám sát thụ động OpenFlow Port Stats và Flow Stats."""

    def setUp(self):
        self.monitor = ControllerMonitor(ryu_base_url="http://localhost:8080")

    def test_01_port_capacity_resolution(self):
        """Kiểm tra độ chính xác của hàm tra cứu công suất cổng từ topology_metadata.json."""
        # WAN2 link (s12-eth3 nối với s16) -> 50 Mbps
        cap_wan2 = self.monitor.get_port_capacity("12", 3)
        self.assertEqual(cap_wan2, 50.0)

        # WAN1 link (s12-eth2 nối với s15) -> 20 Mbps
        cap_wan1 = self.monitor.get_port_capacity("12", 2)
        self.assertEqual(cap_wan1, 20.0)

        # WAN3 backup link (s12-eth4 nối với s17) -> 10 Mbps
        cap_wan3 = self.monitor.get_port_capacity("12", 4)
        self.assertEqual(cap_wan3, 10.0)

        # Core link (s6-eth4 nối với s7) -> 1000 Mbps
        cap_core = self.monitor.get_port_capacity("6", 4)
        self.assertEqual(cap_core, 1000.0)

        # Host link (s11-eth1 nối với h_a1) -> 100 Mbps
        cap_host = self.monitor.get_port_capacity("11", 1)
        self.assertEqual(cap_host, 100.0)

        # Server link (s9-eth1 nối với h_web1) -> 1000 Mbps
        cap_server = self.monitor.get_port_capacity("9", 1)
        self.assertEqual(cap_server, 1000.0)

    def test_02_port_capacity_unmapped_port_raises_key_error(self):
        """Kiểm tra nguyên tắc Principle VIII.1 & VIII.8: Không silent fallback khi port không tồn tại."""
        with self.assertRaises(KeyError):
            self.monitor.get_port_capacity("12", 99)

        with self.assertRaises(KeyError):
            self.monitor.get_port_capacity("7", 99)

    def test_03_instantaneous_packet_loss_calculation(self):
        """Kiểm tra Principle V & VIII.2: Tính tỷ lệ mất gói tức thời bằng delta, không cumulative bias."""
        # t0: Snapshot ban đầu
        stat_t0 = [{"port_no": 3, "rx_packets": 1000, "tx_packets": 1000, "rx_dropped": 0, "tx_dropped": 0}]
        loss_0 = self.monitor.calculate_packet_loss(stat_t0, dpid="12")
        self.assertEqual(loss_0, 0.0)

        # t1: Sự cố rớt gói: 10 gói drop, 90 gói forwarded (tổng delta = 100, loss = 10%)
        stat_t1 = [{"port_no": 3, "rx_packets": 1050, "tx_packets": 1040, "rx_dropped": 5, "tx_dropped": 5}]
        loss_1 = self.monitor.calculate_packet_loss(stat_t1, dpid="12")
        self.assertEqual(loss_1, 10.0)

        # t2: Mạng hồi phục hoàn toàn: 0 drop mới, 100 gói forwarded mới
        stat_t2 = [{"port_no": 3, "rx_packets": 1100, "tx_packets": 1090, "rx_dropped": 5, "tx_dropped": 5}]
        loss_2 = self.monitor.calculate_packet_loss(stat_t2, dpid="12")
        # Với delta tracking, loss phải lập tức về 0.0% (không bị dính 5% do cumulative bias lịch sử)
        self.assertEqual(loss_2, 0.0)

    def test_04_port_utilization_calculation(self):
        """Kiểm tra tính toán % Utilization cho từng cổng switch."""
        self.monitor.get_switches = MagicMock(return_value=["12"])

        t0 = 1000.0
        t1 = 1001.0

        # Lần 1: Khởi tạo snapshot
        port_stat_1 = [{
            "port_no": 3,
            "rx_bytes": 10_000_000,
            "tx_bytes": 10_000_000,
            "rx_packets": 1000,
            "tx_packets": 1000,
            "rx_dropped": 0,
            "tx_dropped": 0,
            "rx_errors": 0,
            "tx_errors": 0
        }]

        with patch("time.time", return_value=t0):
            self.monitor.get_port_stats = MagicMock(return_value=port_stat_1)
            res0 = self.monitor.get_network_telemetry()
            self.assertIn("port_utilization_map", res0)

        # Lần 2: Sau 1s, truyền thêm 5,000,000 bytes (~40 Mbps)
        # 5,000,000 * 8 / 1e6 = 40.0 Mbps -> Util trên 50 Mbps = 40.0 / 50.0 = 80.0%
        port_stat_2 = [{
            "port_no": 3,
            "rx_bytes": 10_000_000,
            "tx_bytes": 15_000_000,
            "rx_packets": 1000,
            "tx_packets": 5000,
            "rx_dropped": 0,
            "tx_dropped": 0,
            "rx_errors": 0,
            "tx_errors": 0
        }]

        with patch("time.time", return_value=t1):
            self.monitor.get_port_stats = MagicMock(return_value=port_stat_2)
            res1 = self.monitor.get_network_telemetry()

        self.assertIn("port_utilization_map", res1)
        util_val = res1["port_utilization_map"].get("12_3")
        self.assertIsNotNone(util_val)
        self.assertTrue(78.0 <= util_val <= 82.0)

    def test_05_top_heavy_flows_extraction(self):
        """Kiểm tra thuật toán phát hiện và xếp hạng Top Heavy Flows."""
        flow_surge = {
            "priority": 100,
            "table_id": 0,
            "duration_sec": 10,
            "byte_count": 10_000_000,
            "packet_count": 8000,
            "match": {
                "in_port": 1,
                "eth_type": 2048,
                "ipv4_src": "10.0.5.30",
                "ipv4_dst": "10.0.4.11",
                "ip_proto": 17,
                "udp_dst": 5201
            },
            "actions": ["OUTPUT:3"]
        }

        flow_normal = {
            "priority": 100,
            "table_id": 0,
            "duration_sec": 30,
            "byte_count": 2_000_000,
            "packet_count": 2000,
            "match": {
                "in_port": 1,
                "eth_type": 2048,
                "ipv4_src": "10.0.5.10",
                "ipv4_dst": "10.0.4.11",
                "ip_proto": 6,
                "tcp_dst": 80
            },
            "actions": ["OUTPUT:3"]
        }

        flow_table_miss = {
            "priority": 0,
            "table_id": 0,
            "duration_sec": 100,
            "byte_count": 500_000,
            "packet_count": 500,
            "match": {},
            "actions": ["OUTPUT:CONTROLLER"]
        }

        t0 = 2000.0
        self.monitor.get_flow_stats = MagicMock(return_value=[flow_surge, flow_normal, flow_table_miss])

        with patch("time.time", return_value=t0):
            _ = self.monitor.get_top_heavy_flows(top_n=3, dpids=["12"])

        t1 = 2001.0
        flow_surge_updated = dict(flow_surge, byte_count=15_000_000, packet_count=12000)
        flow_normal_updated = dict(flow_normal, byte_count=2_125_000, packet_count=2100)
        flow_table_miss_updated = dict(flow_table_miss, byte_count=500_100)

        self.monitor.get_flow_stats = MagicMock(return_value=[
            flow_surge_updated, flow_normal_updated, flow_table_miss_updated
        ])

        with patch("time.time", return_value=t1):
            top_flows = self.monitor.get_top_heavy_flows(top_n=2, dpids=["12"])

        self.assertEqual(len(top_flows), 2)
        flow_1 = top_flows[0]
        self.assertEqual(flow_1["src_ip"], "10.0.5.30")
        self.assertEqual(flow_1["dst_ip"], "10.0.4.11")
        self.assertEqual(flow_1["protocol"], "UDP")
        self.assertEqual(flow_1["dst_port"], 5201)
        self.assertTrue(38.0 <= flow_1["bandwidth_mbps"] <= 42.0)

        flow_2 = top_flows[1]
        self.assertEqual(flow_2["src_ip"], "10.0.5.10")
        self.assertEqual(flow_2["dst_ip"], "10.0.4.11")
        self.assertEqual(flow_2["protocol"], "TCP")
        self.assertEqual(flow_2["dst_port"], 80)
        self.assertTrue(0.8 <= flow_2["bandwidth_mbps"] <= 1.2)

    def test_04b_idle_and_distinct_priority_flows_no_collision(self):
        """Các flow cùng src/dst nhưng khác priority không được đè prev_flow_map gây tốc độ ảo, và khi idle phải trả về []."""
        f_p100 = {
            "priority": 100,
            "byte_count": 0,
            "packet_count": 0,
            "duration_sec": 10,
            "match": {"eth_src": "00:00:00:00:05:30", "eth_dst": "00:00:00:00:04:11"},
            "actions": ["OUTPUT:3"]
        }
        f_p200 = {
            "priority": 200,
            "byte_count": 450_000_000,
            "packet_count": 300_000,
            "duration_sec": 10,
            "match": {"eth_src": "00:00:00:00:05:30", "eth_dst": "00:00:00:00:04:11"},
            "actions": ["OUTPUT:2"]
        }
        self.monitor.get_flow_stats = MagicMock(return_value=[f_p100, f_p200])
        with patch("time.time", return_value=1000.0):
            res0 = self.monitor.get_top_heavy_flows(top_n=5, dpids=["12"])
        # Lần quét đầu ước lượng theo duration_sec (360 Mbps), không được ra 36000 Mbps ảo do đụng độ flow_sig
        self.assertTrue(all(f["bandwidth_mbps"] <= 400.0 for f in res0))

        # Chu kỳ tiếp theo không có byte mới -> phải trả về [], tuyệt đối không ra 36000 Mbps ảo
        with patch("time.time", return_value=1001.0):
            res1 = self.monitor.get_top_heavy_flows(top_n=5, dpids=["12"])
        self.assertEqual(res1, [])

    def test_06_get_switches_offline_returns_empty(self):
        """Kiểm tra Principle VIII.2 & VIII.3: Khi Controller sập, get_switches() trả về [] cấm sinh switch ảo từ metadata."""
        orig_url = self.monitor.base_url
        self.monitor.base_url = "http://127.0.0.1:59999"
        try:
            self.monitor.cached_switches = []
            switches = self.monitor.get_switches()
            self.assertEqual(switches, [])
        finally:
            self.monitor.base_url = orig_url

    def test_07_scoped_wan_bottleneck_packet_loss(self):
        """Kiểm tra Principle VI: Không để lưu lượng Core LAN pha loãng tỷ lệ mất gói trên WAN bottleneck."""
        self.monitor.get_switches = MagicMock(return_value=["12", "7"])

        # t0: Snapshot ban đầu
        stat_t0_12 = [{
            "port_no": 3,  # Cổng s12 nối s16 (WAN2, bottleneck)
            "rx_bytes": 1000, "tx_bytes": 1000,
            "rx_packets": 100, "tx_packets": 100,
            "rx_dropped": 0, "tx_dropped": 0,
            "rx_errors": 0, "tx_errors": 0
        }]
        stat_t0_7 = [{
            "port_no": 2,  # Cổng Core switch s7 (1 Gbps)
            "rx_bytes": 1000, "tx_bytes": 1000,
            "rx_packets": 10000, "tx_packets": 10000,
            "rx_dropped": 0, "tx_dropped": 0,
            "rx_errors": 0, "tx_errors": 0
        }]

        def mock_stats_t0(dpid):
            return stat_t0_12 if str(dpid) == "12" else stat_t0_7

        self.monitor.get_port_stats = mock_stats_t0
        self.monitor.get_network_telemetry()

        # t1: Sau 1s:
        # Cổng WAN (12_3): truyền 80 gói, rớt 20 gói -> Loss = 20%
        # Cổng Core (7_2): truyền 50,000 gói, rớt 0 gói -> Loss = 0%
        # Nếu cộng gộp toàn mạng: 20 / 50100 = 0.04% (bị pha loãng 500 lần)
        # Theo Principle VI (Scoped Bottleneck): telemetry phải phản ánh đúng 20%
        stat_t1_12 = [{
            "port_no": 3,
            "rx_bytes": 2000, "tx_bytes": 2000,
            "rx_packets": 150, "tx_packets": 130,  # delta pkts = 80
            "rx_dropped": 10, "tx_dropped": 10,    # delta drops = 20
            "rx_errors": 0, "tx_errors": 0
        }]
        stat_t1_7 = [{
            "port_no": 2,
            "rx_bytes": 50_000_000, "tx_bytes": 50_000_000,
            "rx_packets": 35000, "tx_packets": 35000,  # delta pkts = 50,000
            "rx_dropped": 0, "tx_dropped": 0,          # delta drops = 0
            "rx_errors": 0, "tx_errors": 0
        }]

        def mock_stats_t1(dpid):
            return stat_t1_12 if str(dpid) == "12" else stat_t1_7

        self.monitor.get_port_stats = mock_stats_t1
        res1 = self.monitor.get_network_telemetry()

        self.assertEqual(res1["packet_loss"], 20.0)
        self.assertEqual(self.monitor.get_port_loss("12", 3), 20.0)
        self.assertEqual(self.monitor.get_port_loss("7", 2), 0.0)

        # t2: Khi mạng IDLE (không phát sinh delta mới), loss phải lập tức về 0.0%, không fallback sang cumulative
        res2 = self.monitor.get_network_telemetry()
        self.assertEqual(res2["packet_loss"], 0.0)

    def test_network_telemetry_when_controller_disconnected(self):
        """Kiểm tra get_network_telemetry không bị crash ThreadPoolExecutor(max_workers=0) khi Ryu tắt."""
        self.monitor.get_switches = MagicMock(return_value=[])
        self.monitor.active_dpids = []

        res = self.monitor.get_network_telemetry()
        self.assertFalse(res["is_connected"])
        self.assertEqual(res["active_switches"], 0)
        self.assertEqual(res["packet_loss"], 0.0)
        self.assertEqual(res["max_bandwidth_mbps"], 0.0)
        self.assertEqual(self.monitor.active_dpids, [])

    def test_get_port_stats_dpid_parsing(self):
        """Kiểm tra get_port_stats chuẩn hóa an toàn các định dạng dpid ('s12', '000000000000000c', 12)."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "12": [{"port_no": 1, "rx_bytes": 100, "tx_bytes": 100}]
        }
        self.monitor.session.get = MagicMock(return_value=mock_response)

        # 1. Truy vấn bằng chuỗi tên 's12' (trước đây bị crash do int('s12'))
        stats_name = self.monitor.get_port_stats("s12")
        self.assertEqual(len(stats_name), 1)
        self.assertEqual(stats_name[0]["port_no"], 1)

        # 2. Truy vấn bằng chuỗi 16 hex '000000000000000c'
        stats_hex = self.monitor.get_port_stats("000000000000000c")
        self.assertEqual(len(stats_hex), 1)

        # 3. Truy vấn bằng số int 12
        stats_int = self.monitor.get_port_stats(12)
        self.assertEqual(len(stats_int), 1)

    def test_08_load_metadata_string_switch_ids(self):
        """Kiểm tra Principle IX.3 & XI: Tải metadata với định danh switch dạng chuỗi ('leaf1', 'spineA') không bị crash ValueError."""
        import json
        from unittest.mock import mock_open
        import network.dpid_utils as du

        mock_topo = {
            "devices": {
                "leaf1": {"dpid": "000000000000001e", "type": "switch"},
                "spineA": {"dpid": "000000000000001f", "type": "switch"},
                "h_srv1": {"type": "host", "attached_switch": "leaf1", "attached_port": 1, "bandwidth": "1000M"}
            },
            "links": [
                {"src": "leaf1", "src_port": 2, "dst": "spineA", "dst_port": 1, "capacity": "10G", "delay": "0.5ms", "max_queue_size": 1000}
            ]
        }

        with patch("builtins.open", mock_open(read_data=json.dumps(mock_topo))):
            with patch("os.path.exists", return_value=True):
                du._METADATA_LOADED = False
                du.load_dpid_metadata()

                # Kiểm tra phân giải dung lượng cho switch dạng chuỗi
                cap_link = self.monitor.get_port_capacity("leaf1", 2)
                self.assertEqual(cap_link, 10000.0)

                cap_spine = self.monitor.get_port_capacity("spineA", 1)
                self.assertEqual(cap_spine, 10000.0)

                # Kiểm tra dung lượng cổng nối endpoint với switch chuỗi
                cap_host = self.monitor.get_port_capacity("leaf1", 1)
                self.assertEqual(cap_host, 1000.0)

                # Reset lại metadata gốc của hệ thống để không làm ảnh hưởng các test khác
                du._METADATA_LOADED = False
                du.load_dpid_metadata()

    def test_09_high_level_telemetry_summary_prioritization(self):
        """Bước 7: Kiểm tra ControllerMonitor ưu tiên gọi /v1.0/telemetry/summary từ Control Plane."""
        mock_summary = {
            "timestamp": 1234567.8,
            "is_connected": True,
            "active_switches": 17,
            "max_bandwidth_mbps": 45.2,
            "packet_loss": 0.05,
            "port_bandwidth_map": {"12_3": 45.2, "s12_3": 45.2},
            "port_utilization_map": {"12_3": 90.4, "s12_3": 90.4},
            "port_loss_map": {"12_3": 0.05, "s12_3": 0.05}
        }
        with patch.object(self.monitor, "get_telemetry_summary", return_value=mock_summary) as mock_get_summary, \
             patch.object(self.monitor, "get_port_stats") as mock_get_port_stats:
            res = self.monitor.get_network_telemetry()
            mock_get_summary.assert_called_once()
            # Khi get_telemetry_summary thành công, không gọi get_port_stats (giảm từ 17 requests xuống 0)
            mock_get_port_stats.assert_not_called()
            self.assertEqual(res["max_bandwidth_mbps"], 45.2)
            self.assertEqual(res["packet_loss"], 0.05)
            self.assertTrue(res["is_connected"])
            self.assertEqual(res["port_bandwidth_map"]["12_3"], 45.2)

    def test_10_high_level_telemetry_summary_automatic_fallback(self):
        """Bước 7: Khi Ryu không có /v1.0/telemetry/summary, tự động fallback về get_port_stats bình thường và có cảnh báo."""
        port_stat = [{
            "port_no": 3,
            "rx_bytes": 10_000_000,
            "tx_bytes": 10_000_000,
            "rx_packets": 1000,
            "tx_packets": 1000,
            "rx_dropped": 0,
            "tx_dropped": 0,
            "rx_errors": 0,
            "tx_errors": 0
        }]
        with patch.object(self.monitor, "get_telemetry_summary", return_value=None) as mock_get_summary, \
             patch.object(self.monitor, "get_switches", return_value=["12"]), \
             patch.object(self.monitor, "get_port_stats", return_value=port_stat) as mock_get_port_stats:
            res = self.monitor.get_network_telemetry()
            mock_get_summary.assert_called_once()
            # Khi summary trả về None, fallback gọi get_port_stats
            mock_get_port_stats.assert_called()
            self.assertTrue(res["is_connected"])

    def test_11_feature_detection_sticky_flag_and_notice(self):
        """Bước 7: Kiểm tra Feature Detection sticky flag: 404 gán _has_summary_api=False và phát cảnh báo Notice."""
        mock_response = unittest.mock.MagicMock()
        mock_response.status_code = 404
        self.monitor._has_summary_api = None
        self.monitor._summary_fallback_warned = False

        with patch.object(self.monitor.session, "get", return_value=mock_response), \
             patch("backend_ai.adapters.sdn.controller_monitor.logger.warning") as mock_warn:
            res = self.monitor.get_telemetry_summary()
            self.assertIsNone(res)
            self.assertFalse(self.monitor._has_summary_api)
            # Kiểm tra log warning phát ra thông điệp kiến trúc rõ ràng cho developer/user
            mock_warn.assert_called_once()
            self.assertIn("Telemetry Architecture Notice", mock_warn.call_args[0][0])
            self.assertIn("HTTP 404", mock_warn.call_args[0][0])

            # Lần gọi tiếp theo: Không gửi HTTP request nữa (Sticky Flag), trả về None ngay lập tức
            with patch.object(self.monitor.session, "get") as mock_http_get:
                res2 = self.monitor.get_telemetry_summary()
                self.assertIsNone(res2)
                mock_http_get.assert_not_called()

    def test_12_summary_skips_flow_scan_when_idle_and_filters_active_dpids(self):
        """get_telemetry_summary() bỏ qua quét flow khi IDLE và chỉ quét các switch có lưu lượng > 0."""
        # 1. Mạng IDLE (max_bandwidth_mbps == 0.0) -> không gọi get_top_heavy_flows
        idle_resp = unittest.mock.MagicMock()
        idle_resp.status_code = 200
        idle_resp.json.return_value = {
            "is_connected": True,
            "active_switches": 17,
            "max_bandwidth_mbps": 0.0,
            "packet_loss": 0.0,
            "port_bandwidth_map": {"1_1": 0.0, "12_3": 0.0},
            "port_utilization_map": {},
            "port_loss_map": {},
            "top_heavy_flows": [],
        }
        with patch.object(self.monitor.session, "get", return_value=idle_resp), \
             patch.object(self.monitor, "get_top_heavy_flows") as mock_top:
            res_idle = self.monitor.get_telemetry_summary()
            self.assertEqual(res_idle["top_heavy_flows"], [])
            mock_top.assert_not_called()

        # 2. Có lưu lượng trên switch 12 & 16 -> chỉ truyền ["12", "16"] thay vì cả switch 1 đang 0.0 Mbps
        active_resp = unittest.mock.MagicMock()
        active_resp.status_code = 200
        active_resp.json.return_value = {
            "is_connected": True,
            "active_switches": 17,
            "max_bandwidth_mbps": 25.0,
            "packet_loss": 0.0,
            "port_bandwidth_map": {"1_1": 0.0, "12_3": 25.0, "16_1": 25.0},
            "port_utilization_map": {},
            "port_loss_map": {},
            "top_heavy_flows": [],
        }
        with patch.object(self.monitor.session, "get", return_value=active_resp), \
             patch.object(self.monitor, "get_top_heavy_flows", return_value=[{"src_ip": "10.0.1.10"}]) as mock_top:
            res_active = self.monitor.get_telemetry_summary()
            mock_top.assert_called_once_with(top_n=5, dpids=["12", "16"])
            self.assertEqual(len(res_active["top_heavy_flows"]), 1)

    def test_13_get_top_heavy_flows_parallel_multi_dpid(self):
        """get_top_heavy_flows() quét song song nhiều switch và giữ nguyên thứ tự xếp hạng chính xác."""
        flow_12 = {
            "priority": 100,
            "byte_count": 5_000_000,
            "packet_count": 4000,
            "duration_sec": 1,
            "match": {"ipv4_src": "10.0.1.10", "ipv4_dst": "10.0.4.11", "ip_proto": 6, "tcp_dst": 5201},
            "actions": ["OUTPUT:3"],
        }
        flow_16 = {
            "priority": 100,
            "byte_count": 10_000_000,
            "packet_count": 8000,
            "duration_sec": 1,
            "match": {"ipv4_src": "10.0.2.10", "ipv4_dst": "10.0.4.11", "ip_proto": 17, "udp_dst": 5202},
            "actions": ["OUTPUT:2"],
        }

        def fake_flow_stats(dpid: str):
            return [flow_12] if dpid == "12" else ([flow_16] if dpid == "16" else [])

        with patch.object(self.monitor, "get_flow_stats", side_effect=fake_flow_stats) as mock_fs, \
             patch("time.time", return_value=3000.0):
            top = self.monitor.get_top_heavy_flows(top_n=5, dpids=["12", "16"])

        self.assertEqual(mock_fs.call_count, 2)
        self.assertEqual(len(top), 2)
        self.assertEqual(top[0]["dpid"], "16")
        self.assertGreater(top[0]["bandwidth_mbps"], top[1]["bandwidth_mbps"])

    def test_14_summary_throttles_top_heavy_flows_and_resets_when_idle(self):
        """get_telemetry_summary() dùng TTL cache cho top_flows khi có tải và xóa sạch khi IDLE."""
        active_resp = unittest.mock.MagicMock()
        active_resp.status_code = 200
        active_resp.json.return_value = {
            "is_connected": True,
            "active_switches": 17,
            "max_bandwidth_mbps": 30.0,
            "packet_loss": 0.0,
            "port_bandwidth_map": {"12_3": 30.0},
            "port_utilization_map": {},
            "port_loss_map": {},
            "top_heavy_flows": [],
        }
        idle_resp = unittest.mock.MagicMock()
        idle_resp.status_code = 200
        idle_resp.json.return_value = {
            "is_connected": True,
            "active_switches": 17,
            "max_bandwidth_mbps": 0.0,
            "packet_loss": 0.0,
            "port_bandwidth_map": {"12_3": 0.0},
            "port_utilization_map": {},
            "port_loss_map": {},
            "top_heavy_flows": [],
        }
        cached_flow = [{"src_ip": "10.0.1.10", "dst_ip": "10.0.4.11", "bandwidth_mbps": 30.0}]
        self.monitor.top_flows_cache_ttl = 1.5

        with patch.object(self.monitor.session, "get", side_effect=[active_resp, active_resp, idle_resp]), \
             patch.object(self.monitor, "get_top_heavy_flows", return_value=cached_flow) as mock_top:
            res1 = self.monitor.get_telemetry_summary()
            res2 = self.monitor.get_telemetry_summary()
            self.assertEqual(mock_top.call_count, 1)
            self.assertEqual(res1["top_heavy_flows"], cached_flow)
            self.assertEqual(res2["top_heavy_flows"], cached_flow)

            res_idle = self.monitor.get_telemetry_summary()
            self.assertEqual(res_idle["top_heavy_flows"], [])
            self.assertEqual(self.monitor.last_top_flows, [])
            self.assertEqual(self.monitor.last_top_flows_fetch, 0.0)

    def test_15_raw_topology_single_flight_and_stale_cooldown(self):
        """get_raw_topology() chống cache stampede giữa các thread đồng thời và có backoff khi Ryu timeout."""
        import threading

        call_count = 0
        count_lock = threading.Lock()
        entered = threading.Event()
        release = threading.Event()

        def slow_switches():
            nonlocal call_count
            with count_lock:
                call_count += 1
            entered.set()
            release.wait(timeout=2.0)
            return [{"dpid": "000000000000000c", "ports": [{"port_no": 1, "name": "s12-eth1", "hw_addr": "00:00:00:00:00:0c"}]}]

        self.monitor.cached_topology = None
        self.monitor.last_topology_fetch = 0.0
        self.monitor.topology_cache_ttl = 0.8

        with patch.object(self.monitor, "get_topology_switches", side_effect=slow_switches), \
             patch.object(self.monitor, "get_topology_links", return_value=[]), \
             patch.object(self.monitor, "get_topology_hosts", return_value=[]):
            results = []

            def worker():
                results.append(self.monitor.get_raw_topology(force_refresh=False))

            t1 = threading.Thread(target=worker)
            t1.start()
            self.assertTrue(entered.wait(timeout=1.0))
            t2 = threading.Thread(target=worker)
            t2.start()
            release.set()
            t1.join(timeout=2.0)
            t2.join(timeout=2.0)

        self.assertEqual(call_count, 1)
        self.assertEqual(len(results), 2)
        self.assertTrue(all(r["is_live_connected"] for r in results))

        # Khi Ryu timeout (trả về []), chuyển sang stale cache và giữ cooldown 0.5s tránh dội lại ngay
        with patch.object(self.monitor, "get_topology_switches", return_value=[]) as mock_sw, \
             patch.object(self.monitor, "get_topology_links", return_value=[]), \
             patch.object(self.monitor, "get_topology_hosts", return_value=[]):
            stale_res = self.monitor.get_raw_topology(force_refresh=True)
            self.assertTrue(stale_res["is_stale"])
            self.assertFalse(stale_res["is_live_connected"])
            stale_res2 = self.monitor.get_raw_topology(force_refresh=False)
            self.assertTrue(stale_res2["is_stale"])
            self.assertEqual(mock_sw.call_count, 1)


if __name__ == "__main__":
    unittest.main()
