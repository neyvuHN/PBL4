# Create: tests/test_ryu_qos.py
import unittest
from controller.ryu_qos_app import evaluate_resource_allocation

class TestRyuQoS(unittest.TestCase):
    def test_evaluate_allocation(self):
        MAX_LINK_CAPACITY = 50.0
        self.assertEqual(evaluate_resource_allocation(40.0, MAX_LINK_CAPACITY), "NORMAL")
        self.assertEqual(evaluate_resource_allocation(60.0, MAX_LINK_CAPACITY), "THROTTLE")

if __name__ == '__main__':
    unittest.main()
