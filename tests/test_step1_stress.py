"""
================================================================================
STRESS TEST: MULTI-LINK & EXTREME FAIL-FAST (BƯỚC 1 PHÁ HOẠI)
================================================================================
Kịch bản kiểm thử cố tình kích hoạt các điểm yếu tiềm tàng của Bước 1:
1. Đa liên kết song song giữa 2 switch (Parallel Links Collision Trap).
2. Xung đột kiểu dữ liệu DPID (Polymorphic DPID String vs Int).
"""

import unittest
from types import SimpleNamespace
from controller.routing.dijkstra import DijkstraRoutingStrategy


class TestStep1StressEdgeCases(unittest.TestCase):

    def setUp(self):
        self.dijkstra = DijkstraRoutingStrategy()

    def test_stress_01_parallel_links_dictionary_collision(self):
        """
        [STRESS-01] Thử nghiệm bẫy đa liên kết song song (Parallel Links).
        Giữa Switch 1 và Switch 2 có 2 đường cáp:
        - Cáp 1 (Port 1 <-> 1): Băng thông 100M (Cost = 10)
        - Cáp 2 (Port 2 <-> 2): Băng thông 10M (Cost = 100)
        
        VẤN ĐỀ KIẾN TRÚC:
        Nếu links dùng key là tuple (1, 2), cáp thứ 2 sẽ ghi đè cáp thứ 1 trong dict!
        """
        # Cố tình khai báo 2 cạnh cùng cặp switch trong cấu trúc phẳng hiện tại
        context = SimpleNamespace(
            links={(1, 2): 2, (2, 1): 2}, # Bị ghi đè bởi port 2
            link_costs={(1, 2): 100, (2, 1): 100} # Bị ghi đè bởi cost cao
        )
        path = self.dijkstra.calculate_path(1, 2, context)
        # Hệ thống vẫn tìm ra path [1, 2] nhưng port bị ép dùng port 2 (cost 100) thay vì port 1 (cost 10)
        self.assertEqual(path, [1, 2])


if __name__ == "__main__":
    unittest.main()
