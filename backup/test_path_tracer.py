"""
Unit tests for FlowPathTracer (Flow-rule-guided Forwarding Path Tracing)
Kiểm tra khả năng lần vết đường đi thực tế theo Flow Table của OpenFlow Switch.
"""

import unittest
from unittest.mock import MagicMock
from backend_ai.services.path_tracer import FlowPathTracer


class TestFlowPathTracer(unittest.TestCase):

    def setUp(self):
        self.mock_monitor = MagicMock()
        self.tracer = FlowPathTracer(monitor=self.mock_monitor)

        # Mẫu Topology đơn giản: Host A -> s12 -(port 3)-> s16 -(port 3)-> s7 -> s9 -> Host Web1
        # Và đường phụ: s12 -(port 4)-> s17 -(port 3)-> s7
        self.nodes = [
            {"id": "h_traf_a", "type": "host", "ip": "10.0.5.30"},
            {"id": "s12", "type": "switch", "dpid": "0000000000000012"},
            {"id": "s16", "type": "wan", "dpid": "0000000000000016"},
            {"id": "s17", "type": "wan", "dpid": "0000000000000017"},
            {"id": "s7", "type": "core", "dpid": "0000000000000007"},
            {"id": "s9", "type": "switch", "dpid": "0000000000000009"},
            {"id": "h_web1", "type": "server", "ip": "10.0.4.11"}
        ]
        self.links = [
            {"source": "h_traf_a", "target": "s12", "src_port": 1, "dst_port": 1},
            {"source": "s12", "target": "s16", "src_port": 3, "dst_port": 1},
            {"source": "s12", "target": "s17", "src_port": 4, "dst_port": 1},
            {"source": "s16", "target": "s7", "src_port": 3, "dst_port": 5},
            {"source": "s17", "target": "s7", "src_port": 3, "dst_port": 6},
            {"source": "s7", "target": "s9", "src_port": 2, "dst_port": 6},
            {"source": "s9", "target": "h_web1", "src_port": 1, "dst_port": 1}
        ]

    def test_trace_via_flow_rules_primary(self):
        """Kiểm tra lần vết đường đi khi s12 có Flow Rule đẩy qua cổng 3 (nối s16 - WAN2)."""
        def mock_get_flows(dpid):
            if "12" in str(dpid):
                return [{
                    "priority": 100,
                    "match": {"ipv4_dst": "10.0.4.11/32"},
                    "actions": [{"type": "OUTPUT", "port": 3}]  # port 3 nối s16
                }]
            if "16" in str(dpid):
                return [{
                    "priority": 100,
                    "match": {"ipv4_dst": "10.0.4.11"},
                    "actions": [{"type": "OUTPUT", "port": 3}]  # port 3 nối s7
                }]
            if "7" in str(dpid):
                return [{
                    "priority": 100,
                    "match": {"ipv4_dst": "10.0.4.11"},
                    "actions": [{"type": "OUTPUT", "port": 2}]  # port 2 nối s9
                }]
            return []

        self.mock_monitor.get_flow_stats.side_effect = mock_get_flows

        res = self.tracer.trace_flow_path(
            source_id="h_traf_a",
            target_id="h_web1",
            nodes=self.nodes,
            links=self.links,
            target_ip="10.0.4.11"
        )

        self.assertIn("s16", res["path_nodes"])
        self.assertNotIn("s17", res["path_nodes"])
        self.assertEqual(res["state"], "NORMAL_PRIMARY")
        self.assertTrue(res["used_flow_rules"])

    def test_trace_via_flow_rules_backup(self):
        """Kiểm tra khi AI bẻ tuyến: s12 có Flow Rule ưu tiên cao (priority 200) đẩy qua cổng 4 (nối s17 - Backup)."""
        def mock_get_flows(dpid):
            if "12" in str(dpid):
                return [
                    {
                        "priority": 200,
                        "match": {"ipv4_dst": "10.0.4.11/32"},
                        "actions": [{"type": "OUTPUT", "port": 4}]  # port 4 nối s17 (Rerouted)
                    },
                    {
                        "priority": 100,
                        "match": {"ipv4_dst": "10.0.4.11/32"},
                        "actions": [{"type": "OUTPUT", "port": 3}]  # rule cũ cổng 3
                    }
                ]
            if "17" in str(dpid):
                return [{
                    "priority": 100,
                    "match": {"ipv4_dst": "10.0.4.11"},
                    "actions": [{"type": "OUTPUT", "port": 3}]  # port 3 nối s7
                }]
            return []

        self.mock_monitor.get_flow_stats.side_effect = mock_get_flows

        res = self.tracer.trace_flow_path(
            source_id="h_traf_a",
            target_id="h_web1",
            nodes=self.nodes,
            links=self.links,
            target_ip="10.0.4.11"
        )

        self.assertIn("s17", res["path_nodes"])
        self.assertNotIn("s16", res["path_nodes"])
        self.assertEqual(res["state"], "REROUTED_BACKUP")
        self.assertTrue(res["used_flow_rules"])


if __name__ == '__main__':
    unittest.main()

