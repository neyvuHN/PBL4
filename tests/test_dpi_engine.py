# Create: tests/test_dpi_engine.py
import unittest
from network.dpi_engine import classify_qos
from scapy.all import IP, TCP, UDP, ICMP

class TestDPIEngine(unittest.TestCase):
    def test_classify_qos(self):
        self.assertEqual(classify_qos(IP()/ICMP()), 1)
        self.assertEqual(classify_qos(IP()/UDP(dport=53)), 1)
        self.assertEqual(classify_qos(IP()/UDP(dport=5060)), 2)
        self.assertEqual(classify_qos(IP()/TCP(dport=80)), 3)
        self.assertEqual(classify_qos(IP()/TCP(dport=443)), 3)
        self.assertEqual(classify_qos(IP()/UDP(dport=27015)), 4)
        self.assertEqual(classify_qos(IP()/TCP(dport=21)), 5)
        self.assertEqual(classify_qos(IP()/TCP(dport=9999)), 6)

if __name__ == '__main__':
    unittest.main()
