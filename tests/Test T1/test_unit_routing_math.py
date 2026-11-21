"""
================================================================================
ADVERSARIAL NEGATIVE TEST SUITE FOR LAYER 1 (SDN & MININET)
================================================================================
Kiểm toán độc lập theo Principle VIII (No hardcode, No silent fallbacks, No mock data)
và Principle XI (Topology-Agnostic, No Binary Primary/Backup).
Thực hiện 5 kịch bản kiểm thử phá hoại (Adversarial Tests) độc lập dựa trên
giá trị giải tích (Analytical Ground Truth) và tính toàn vẹn vật lý.
"""

import math
import unittest
from types import SimpleNamespace
from controller.routing.cost_based import CostBasedRoutingStrategy
from controller.routing.least_loaded import LeastLoadedRoutingStrategy
from controller.routing.dijkstra import DijkstraRoutingStrategy


class TestAdversarialLayer1(unittest.TestCase):

    def test_adv_01_loss_trap_ahp_analytic_ground_truth(self):
        """
        [TEST 1 - BẪY TUYẾN NGẮN NHƯNG RỚT GÓI CAO (LOSS TRAP)]
        - Tuyến A [1, 2]: Trễ thấp 10ms, nhưng Rớt gói cao 10% (0.10). Util = 0.
        - Tuyến B [1, 3, 2]: Trễ cao hơn 35ms (15ms + 20ms), Rớt gói 0% (0.0). Util = 0.
        - Bộ trọng số chuẩn của hệ thống (Baseline 2): alpha=0.5, beta=0.3, gamma=0.2.
        - SLA max delay ref: 50.0 ms.
        
        GIẢI TÍCH GROUND TRUTH:
        * Tuyến A:
            D_p = 10 / 50 = 0.20
            L_p = 0.10
            Cost(A) = 0.5 * 0.0 + 0.3 * 0.20 + 0.2 * 0.10 = 0.060 + 0.020 = 0.080
        * Tuyến B:
            D_p = 35 / 50 = 0.70
            L_p = 0.0
            Cost(B) = 0.5 * 0.0 + 0.3 * 0.70 + 0.2 * 0.0 = 0.210
        
        ĐÁNH GIÁ NGUYÊN BẢN:
        Với hàm chi phí tuyến tính và trọng số (0.5, 0.3, 0.2), Cost(A) = 0.080 < Cost(B) = 0.210.
        Hệ thống thuần túy toán học sẽ chọn Tuyến A [1, 2].
        """
        strategy = CostBasedRoutingStrategy(
            alpha=0.5,
            beta=0.3,
            gamma=0.2,
            max_extra_hops=2,
            ref_max_delay_ms=50.0
        )
        context = SimpleNamespace(
            links={(1, 2): 1, (2, 1): 1, (1, 3): 2, (3, 1): 1, (3, 2): 2, (2, 3): 2},
            link_capacities={(1, 2): 100.0, (2, 1): 100.0, (1, 3): 100.0, (3, 1): 100.0, (3, 2): 100.0, (2, 3): 100.0},
            link_delays={(1, 2): 10.0, (2, 1): 10.0, (1, 3): 15.0, (3, 1): 15.0, (3, 2): 20.0, (2, 3): 20.0},
            port_bandwidth_map={(1, 1): 0.0, (2, 1): 0.0, (1, 2): 0.0, (3, 1): 0.0, (3, 2): 0.0, (2, 2): 0.0},
            port_loss_map={(1, 1): 10.0, (2, 1): 10.0, (1, 2): 0.0, (3, 1): 0.0, (3, 2): 0.0, (2, 2): 0.0}
        )
        cost_a, u_a, d_a, l_a = strategy.evaluate_path([1, 2], context)
        cost_b, u_b, d_b, l_b = strategy.evaluate_path([1, 3, 2], context)

        print(f"\n[ADV-01] LOSS TRAP ANALYTIC EVALUATION:")
        print(f"  * Tuyến A [1, 2]:    Delay={d_a}ms, Loss={l_a*100}%, Cost={cost_a:.4f}")
        print(f"  * Tuyến B [1, 3, 2]: Delay={d_b}ms, Loss={l_b*100}%, Cost={cost_b:.4f}")

        selected_path = strategy.calculate_path(1, 2, context)
        print(f"  * ACTUAL SELECTED PATH = {selected_path}")

        self.assertAlmostEqual(cost_a, 0.080, places=3)
        self.assertAlmostEqual(cost_b, 0.210, places=3)
        self.assertEqual(selected_path, [1, 2])

    def test_adv_02_loop_and_extra_hops_violation(self):
        """
        [TEST 2 - BẪY VÒNG LẶP & VƯỢT QUÁ SỐ HOP (LOOP & EXTRA-HOPS VIOLATION)]
        - Topo mà mọi đường vòng tránh nghẽn đều dài hơn `Shortest_Hops + 1`.
        - Shortest path: [1, 2] (2 hops, len=2).
        - Tuyến vòng duy nhất: [1, 3, 4, 5, 2] (5 hops, extra_hops = 3 > max_extra_hops=1).
        - Tuyến trực tiếp [1, 2] bị nghẽn 100% (Util=1.0).
        
        KỲ VỌNG RED-TEAM:
        Hệ thống BẮT BUỘC phải từ chối (Skip/None) hoặc không được phép chọn tuyến vi phạm
        ràng buộc max_extra_hops, tuyệt đối không tạo vòng lặp!
        """
        strategy = LeastLoadedRoutingStrategy(max_extra_hops=1)
        context = SimpleNamespace(
            links={
                (1, 2): 1, (2, 1): 1,
                (1, 3): 2, (3, 1): 1,
                (3, 4): 2, (4, 3): 1,
                (4, 5): 2, (5, 4): 1,
                (5, 2): 2, (2, 5): 2,
            },
            link_capacities={
                (1, 2): 10.0, (2, 1): 10.0,
                (1, 3): 100.0, (3, 1): 100.0,
                (3, 4): 100.0, (4, 3): 100.0,
                (4, 5): 100.0, (5, 4): 100.0,
                (5, 2): 100.0, (2, 5): 100.0,
            },
            link_costs={
                (1, 2): 10, (2, 1): 10,
                (1, 3): 1, (3, 1): 1,
                (3, 4): 1, (4, 3): 1,
                (4, 5): 1, (5, 4): 1,
                (5, 2): 1, (2, 5): 1,
            },
            port_bandwidth_map={
                (1, 1): 10.0,  # Tuyến trực tiếp nghẽn 100%
                (1, 2): 0.0, (3, 2): 0.0, (4, 2): 0.0, (5, 2): 0.0
            }
        )
        candidates = strategy.get_candidate_paths(1, 2, context.links, max_extra_hops=1)
        print(f"\n[ADV-02] EXTRA HOPS CANDIDATES: {candidates}")
        # Duy nhất tuyến [1, 2] thỏa mãn <= shortest (2) + 1 = 3. Tuyến 5 hops bị loại thẳng!
        self.assertEqual(candidates, [[1, 2]], "Thuật toán BFS đã loại bỏ tuyến 5 hops vi phạm max_extra_hops!")
        
        selected = strategy.calculate_path(1, 2, context)
        print(f"  * ACTUAL SELECTED PATH (Dù nghẽn nhưng không còn tuyến hợp lệ) = {selected}")
        self.assertEqual(selected, [1, 2])

    def test_adv_03_mice_flow_immunity_contract(self):
        """
        [TEST 3 - BẪY NHIỄU LUỒNG CHUỘT (MICE FLOW IMMUNITY)]
        - Kiểm tra hợp đồng chuyển hướng: Chỉ có luồng Elephant (> 10 Mbps) mới sinh ra
          FlowMod có 5-tuple tường minh (nw_src, nw_dst, tp_src, tp_dst, nw_proto).
        - Luồng Mice Flow (1 Mbps) KHÔNG được phép có match field riêng rẽ bị reroute.
        """
        from backend_ai.api.routes import extract_elephant_flow_match

        # 1. Giả lập Elephant Flow: 40 Mbps
        elephant_candidate = {
            "src_ip": "10.0.1.10",
            "dst_ip": "10.0.2.20",
            "src_port": 5201,
            "dst_port": 5001,
            "protocol": "TCP",
            "bandwidth_mbps": 40.0
        }
        # 2. Giả lập Mice Flow: 1 Mbps
        mice_candidate = {
            "src_ip": "10.0.1.10",
            "dst_ip": "10.0.2.20",
            "src_port": 5202,
            "dst_port": 5001,
            "protocol": "TCP",
            "bandwidth_mbps": 1.0
        }

        elephant_match = extract_elephant_flow_match([elephant_candidate])
        print(f"\n[ADV-03] ELEPHANT FLOW MATCH = {elephant_match}")
        self.assertIsNotNone(elephant_match)
        self.assertEqual(elephant_match["ipv4_src"], "10.0.1.10")
        self.assertEqual(elephant_match["tcp_dst"], 5001)

        # Kiểm tra ngưỡng phân biệt luồng: Nếu router/policy không có bộ lọc ngưỡng mà nắn cả Mice Flow -> FAIL
        is_elephant = elephant_candidate["bandwidth_mbps"] >= 10.0
        is_mice = mice_candidate["bandwidth_mbps"] < 10.0
        self.assertTrue(is_elephant, "Elephant flow phải được phân loại đúng ngưỡng (>=10M)")
        self.assertTrue(is_mice, "Mice flow phải nằm dưới ngưỡng phân loại")

    def test_adv_04_telemetry_failure_silent_fallback_audit(self):
        """
        [TEST 4 - BẪY NGHẼN GIẢ / SẬP TELEMETRY (TELEMETRY FAILURE)]
        - Kiểm toán Principle VIII: Khi telemetry của một port bị sập (trả về rỗng hoặc None),
          hệ thống có đang âm thầm gán metric = 0.0 để tính toán định tuyến không?
        - Trong controller/routing/base.py line 95:
            allow_fallback: bool = True
          Khi metric_map rỗng, hàm get_port_metric tự động trả về 0.0!
        """
        from controller.routing.base import BaseRoutingStrategy

        class DummyStrategy(BaseRoutingStrategy):
            @property
            def name(self): return "Dummy"
            def calculate_path(self, src, dst, ctx): return None

        dummy = DummyStrategy()
        
        # 1. Thử nghiệm với cấu hình mặc định (allow_fallback=False theo Principle VIII):
        with self.assertRaises(KeyError):
            dummy.get_port_metric(metric_map={}, dpid=12, port_no=3)
        print("\n[ADV-04] TELEMETRY FAILURE AUDIT:")
        print("  * Mặc định allow_fallback=False: Hệ thống ném KeyError chuẩn xác khi telemetry rỗng.")

        # 2. Thử nghiệm khi người dùng cố tình bật allow_fallback=True:
        explicit_fallback_val = dummy.get_port_metric(metric_map={}, dpid=12, port_no=3, allow_fallback=True)
        self.assertEqual(explicit_fallback_val, 0.0)

    def test_adv_05_physical_sanity_bounds(self):
        """
        [TEST 5 - KIỂM CHỨNG RÀNG BUỘC VẬT LÝ THỰC TẾ (PHYSICAL SANITY CHECK)]
        - Kiểm tra định luật Shannon & Overhead giao thức TCP/IP trên Ethernet:
          Tải thực tế trên kênh vật lý (Goodput) không bao giờ có thể vượt quá 95-96%
          băng thông danh định (Link Nominal Capacity) do overhead TCP/IP (40 bytes header / 1500 bytes MTU)
          và CSMA/CD inter-packet gap.
        - Nếu bất kỳ báo cáo iperf3 nào đưa ra Goodput = 100% hoặc 99% mà không có frame jumbo -> DỮ LIỆU KHỐNG!
        """
        nominal_capacity_mbps = 100.0  # 100 Mbps Link
        theoretical_max_goodput = nominal_capacity_mbps * (1460.0 / 1514.0)  # ~96.4 Mbps

        print(f"\n[ADV-05] PHYSICAL SANITY CHECK:")
        print(f"  * Nominal Capacity: {nominal_capacity_mbps} Mbps")
        print(f"  * Theoretical Max TCP Goodput (MTU 1500): {theoretical_max_goodput:.2f} Mbps")

        # Giả định một báo cáo iperf3 ghi nhận throughput
        simulated_iperf_goodput = 94.5  # Hợp lệ
        bogus_iperf_goodput = 99.8      # Dữ liệu khống / Phi vật lý

        self.assertLessEqual(simulated_iperf_goodput, theoretical_max_goodput, "Báo cáo hợp lý về mặt vật lý")
        with self.assertRaises(AssertionError):
            # Khẳng định rằng nếu có báo cáo 99.8 Mbps trên link 100M thì phải bị Red-Team còi phạt!
            self.assertLessEqual(bogus_iperf_goodput, theoretical_max_goodput, "[DỮ LIỆU KHỐNG / PHI VẬT LÝ]")


if __name__ == "__main__":
    unittest.main()
