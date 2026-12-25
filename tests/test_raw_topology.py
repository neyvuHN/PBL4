"""
Unit tests for Ryu Topology Discovery and Raw Topology Parsing (Phase 1).
Tests both fallback mode and mock live Ryu REST responses.
"""

import unittest
from unittest.mock import patch, MagicMock
from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor


class TestRawTopology(unittest.TestCase):

    def setUp(self):
        self.monitor = ControllerMonitor()

    def test_dpid_and_port_parsing(self):
        """Kiểm tra độ chính xác của hàm chuẩn hóa DPID và Port."""
        # Switch s12 (Edge Switch A: dpid=000000000000000c, int datapath=12)
        hex_16, int_id, short_name = self.monitor._parse_dpid("12")
        self.assertEqual(int_id, 12)
        self.assertEqual(hex_16, "000000000000000c")
        self.assertEqual(short_name, "s12")

        # 16-hex string DPID của switch s10 (DC Switch 2: dpid=000000000000000a, int datapath=10)
        hex_16, int_id, short_name = self.monitor._parse_dpid("000000000000000a")
        self.assertEqual(int_id, 10)
        self.assertEqual(hex_16, "000000000000000a")
        self.assertEqual(short_name, "s10")

        # "s7" string format (Core Switch 1: dpid=0000000000000007, int datapath=7)
        hex_16, int_id, short_name = self.monitor._parse_dpid("s7")
        self.assertEqual(int_id, 7)
        self.assertEqual(hex_16, "0000000000000007")
        self.assertEqual(short_name, "s7")

        # Port parsing
        self.assertEqual(self.monitor._parse_port(3), 3)
        self.assertEqual(self.monitor._parse_port("3"), 3)
        self.assertEqual(self.monitor._parse_port("00000003"), 3)
        self.assertEqual(self.monitor._parse_port("0000000a"), 10)
        self.assertEqual(self.monitor._parse_port("LOCAL"), -1)

    def test_default_fallback_topology(self):
        """Kiểm tra tuân thủ Principle VIII: Không sinh topology giả lập khi chưa có kết nối tới Ryu."""
        orig_url = self.monitor.base_url
        self.monitor.base_url = "http://127.0.0.1:59999"
        try:
            # 1. Khi chưa có cache: phải trả về đồ thị rỗng, tuyệt đối không tạo switch/link giả lập
            self.monitor.cached_topology = None
            topo_empty = self.monitor.get_raw_topology(force_refresh=True)
            self.assertFalse(topo_empty["is_live_connected"])
            self.assertFalse(topo_empty["is_stale"])
            self.assertEqual(topo_empty["raw_switches_count"], 0)
            self.assertEqual(topo_empty["raw_links_count"], 0)

            # 2. Khi đã có cache từ phiên trước: trả về stale cache
            cached_mock = {
                "timestamp": 1000.0,
                "is_live_connected": True,
                "is_stale": False,
                "switches": [{"name": "s1", "dpid_int": 1, "dpid": "0000000000000001"}],
                "links": [{"pair_key": "12-16", "source": "s12", "target": "s16"}],
                "hosts": [],
                "raw_switches_count": 1,
                "raw_links_count": 1,
                "raw_hosts_count": 0
            }
            self.monitor.cached_topology = cached_mock
            topo_stale = self.monitor.get_raw_topology(force_refresh=True)
            self.assertFalse(topo_stale["is_live_connected"])
            self.assertTrue(topo_stale["is_stale"])
            self.assertEqual(topo_stale["raw_switches_count"], 1)
        finally:
            self.monitor.base_url = orig_url

    @patch("requests.Session.get")
    def test_live_ryu_topology_parsing(self, mock_get):
        """Giả lập phản hồi từ Ryu REST API để kiểm thử live discovery."""
        mock_switches = [
            {
                "dpid": "000000000000000c",
                "ports": [
                    {"dpid": "000000000000000c", "port_no": "00000001", "name": "s12-eth1", "hw_addr": "00:00:00:00:00:0c"},
                    {"dpid": "000000000000000c", "port_no": "00000002", "name": "s12-eth2", "hw_addr": "00:00:00:00:00:0c"},
                    {"dpid": "000000000000000c", "port_no": "00000003", "name": "s12-eth3", "hw_addr": "00:00:00:00:00:0c"}
                ]
            },
            {
                "dpid": "0000000000000010",
                "ports": [
                    {"dpid": "0000000000000010", "port_no": "00000001", "name": "s16-eth1", "hw_addr": "00:00:00:00:00:10"}
                ]
            }
        ]

        mock_links = [
            {
                "src": {"dpid": "000000000000000c", "port_no": "00000003", "name": "s12-eth3"},
                "dst": {"dpid": "0000000000000010", "port_no": "00000001", "name": "s16-eth1"}
            }
        ]

        mock_hosts = [
            {
                "mac": "00:00:00:00:05:30",
                "ipv4": ["10.0.5.30"],
                "port": {"dpid": "000000000000000c", "port_no": "00000001"}
            }
        ]

        def side_effect(url, **kwargs):
            resp = MagicMock()
            resp.status_code = 200
            if "/v1.0/topology/switches" in url:
                resp.json.return_value = mock_switches
            elif "/v1.0/topology/links" in url:
                resp.json.return_value = mock_links
            elif "/v1.0/topology/hosts" in url or "/v1.0/topology/custom_hosts" in url:
                resp.json.return_value = mock_hosts
            else:
                resp.status_code = 404
                resp.json.return_value = {}
            return resp

        mock_get.side_effect = side_effect

        topo = self.monitor.get_raw_topology(force_refresh=True)

        self.assertTrue(topo["is_live_connected"])
        self.assertFalse(topo["is_stale"])
        self.assertEqual(topo["raw_switches_count"], 2)
        self.assertEqual(topo["raw_links_count"], 1)
        self.assertEqual(topo["raw_hosts_count"], 1)

        # Kiểm tra parse Switch s12 (dpid=000000000000000c, int=12)
        sw12 = next(s for s in topo["switches"] if s["name"] == "s12")
        self.assertEqual(sw12["dpid_int"], 12)
        self.assertEqual(len(sw12["ports"]), 3)

        # Kiểm tra parse Link s12 <-> s16 (một chiều do mock chỉ có 1 hướng)
        link = topo["links"][0]
        self.assertEqual(link["source"], "s12")
        self.assertEqual(link["target"], "s16")
        self.assertEqual(link["src_port"], 3)
        self.assertEqual(link["dst_port"], 1)
        self.assertFalse(link["is_bidirectional"])

        # Thêm chiều ngược lại s16 -> s12 để kiểm tra 2 chiều
        mock_links.append({
            "src": {"dpid": "0000000000000010", "port_no": "00000001", "name": "s16-eth1"},
            "dst": {"dpid": "000000000000000c", "port_no": "00000003", "name": "s12-eth3"}
        })
        topo_bi = self.monitor.get_raw_topology(force_refresh=True)
        self.assertEqual(topo_bi["raw_links_count"], 2)
        self.assertTrue(topo_bi["links"][0]["is_bidirectional"])
        self.assertTrue(topo_bi["links"][1]["is_bidirectional"])

        # Kiểm tra parse Host
        host = topo["hosts"][0]
        self.assertEqual(host["mac"], "00:00:00:00:05:30")
        self.assertEqual(host["attached_switch"], "s12")
        self.assertEqual(host["attached_port"], 1)

    @patch("requests.Session.get")
    def test_raw_topology_short_ttl_cache_and_invalidation(self, mock_get):
        """get_raw_topology(force_refresh=False) tái sử dụng cache trong TTL 0.8s và làm mới khi invalidate hoặc force_refresh."""
        mock_switches = [{"dpid": "000000000000000c", "ports": []}]
        mock_links = []
        mock_hosts = []

        def side_effect(url, **kwargs):
            resp = MagicMock()
            resp.status_code = 200
            if "/v1.0/topology/switches" in url:
                resp.json.return_value = mock_switches
            elif "/v1.0/topology/links" in url:
                resp.json.return_value = mock_links
            else:
                resp.json.return_value = mock_hosts
            return resp

        mock_get.side_effect = side_effect

        with patch("time.time", return_value=1000.0):
            t1 = self.monitor.get_raw_topology(force_refresh=False)
        calls_after_first = mock_get.call_count
        self.assertTrue(t1["is_live_connected"])
        self.assertGreater(calls_after_first, 0)

        # Trong khoảng < 0.8s, gọi lại với force_refresh=False không gửi thêm HTTP request
        with patch("time.time", return_value=1000.4):
            t2 = self.monitor.get_raw_topology(force_refresh=False)
        self.assertEqual(mock_get.call_count, calls_after_first)
        self.assertEqual(t2["raw_switches_count"], 1)

        # Khi invalidate_topology_cache(), lần gọi kế tiếp phải lấy dữ liệu mới từ Ryu
        self.monitor.invalidate_topology_cache()
        with patch("time.time", return_value=1000.5):
            self.monitor.get_raw_topology(force_refresh=False)
        self.assertGreater(mock_get.call_count, calls_after_first)


if __name__ == "__main__":
    unittest.main()
