# Create: tests/test_topo_v1_dpi.py
import unittest
from network.topo_v1 import PBL4ComplexTopoV1

class TestTopoV1DPI(unittest.TestCase):
    def test_dpi_host_exists(self):
        topo = PBL4ComplexTopoV1()
        self.assertIn('s7', topo.switches())
        self.assertIn('h_dpi', topo.hosts())

if __name__ == '__main__':
    unittest.main()
