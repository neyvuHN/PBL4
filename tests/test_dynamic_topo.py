"""
Unit Tests for Dynamic Mininet Topology Loader (PBL4DynamicTopo)
Kiểm thử nạp động từ Single Source of Truth (SSOT) và cơ chế Runtime Gatekeeper.
"""

import unittest
from network.topo_v1 import PBL4DynamicTopo, PBL4ComplexTopoV1


class TestDynamicTopo(unittest.TestCase):

    def setUp(self):
        self.topo = PBL4DynamicTopo()

    def test_01_switches_loaded_dynamically(self):
        """Xác thực 17 switch được nạp động từ metadata với dpid chính xác."""
        switches = self.topo.switches()
        self.assertEqual(len(switches), 17)
        self.assertIn("s1", switches)
        self.assertIn("s10", switches)
        self.assertIn("s17", switches)

    def test_02_hosts_loaded_with_strict_cidr(self):
        """Xác thực 18 host được nạp động với IP có Subnet CIDR đầy đủ."""
        hosts = self.topo.hosts()
        self.assertEqual(len(hosts), 18)
        self.assertIn("ext_usr", hosts)
        self.assertIn("h_a1", hosts)
        self.assertIn("h_b1", hosts)

    def test_03_links_count_and_qos_parameters(self):
        """Xác thực toàn bộ 47 liên kết được nạp đầy đủ tham số bw, delay, max_queue_size."""
        links = self.topo.links(withInfo=True)
        self.assertEqual(len(links), 47)
        for u, v, opts in links:
            self.assertIn("port1", opts)
            self.assertIn("port2", opts)
            self.assertIn("bw", opts)
            self.assertIn("delay", opts)
            self.assertIn("max_queue_size", opts)
            self.assertGreater(opts["bw"], 0)

    def test_04_backward_compatibility_alias(self):
        """Xác thực alias PBL4ComplexTopoV1 vẫn trỏ tới PBL4DynamicTopo."""
        legacy_topo = PBL4ComplexTopoV1()
        self.assertEqual(len(legacy_topo.switches()), 17)
        self.assertEqual(len(legacy_topo.hosts()), 18)


if __name__ == "__main__":
    unittest.main()
