"""
================================================================================
Unit Tests for Phase 3: Topology-Agnostic Policy Engine & API Routing
================================================================================
Kiểm thử toàn diện cho Phase 3:
1. Đánh giá đa mục tiêu động (Multi-Objective Cost Calculation) trên tập ứng viên.
2. Phân loại REROUTE sang candidate tối ưu và RESTORE về default_path_id.
3. Deterministic Tie-Breaking (cost, -capacity, path_id).
4. Khả năng né tuyến trễ cao / rớt gói cao theo live_metrics.
5. Kiểm tra API Routes (/status, /control, /telemetry) tích hợp dynamic path ID.
================================================================================
"""

import unittest
from unittest.mock import patch, MagicMock
from backend_ai.decision.policy import AutonomousPolicyEngine, get_policy_engine, policy_engine
from backend_ai.schemas import ControlRequest, NetworkStatusResponse, PathInfo
from backend_ai.api.routes import (
    _apply_auto_policy_action,
    get_network_status,
    control_network,
    receive_telemetry,
    on_telemetry_cycle,
    system_state,
)
from backend_ai.schemas import TelemetryData


class TestAutonomousPolicyEngine(unittest.TestCase):
    def setUp(self):
        self.engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.4,
            alpha=0.5,
            beta=0.3,
            gamma=0.2,
            consecutive_normal_count=1
        )
        self.candidate_paths = [
            {
                "path_id": "16",
                "label": "WAN 2 (Main)",
                "capacity_mbps": 50.0,
                "base_delay_ms": 10.0,
                "ospf_cost": 30.0
            },
            {
                "path_id": "15",
                "label": "WAN 1 (Mid)",
                "capacity_mbps": 20.0,
                "base_delay_ms": 20.0,
                "ospf_cost": 70.0
            },
            {
                "path_id": "17",
                "label": "WAN 3 (Slow)",
                "capacity_mbps": 10.0,
                "base_delay_ms": 30.0,
                "ospf_cost": 130.0
            }
        ]
        self.default_path_id = "16"

    def test_01_normal_traffic_returns_none(self):
        """Khi lưu lượng < 70% của 50M (35M), trạng thái là NONE giữ nguyên tuyến."""
        action, meta = self.engine.evaluate(
            current_bw=25.0,
            predicted_bw=28.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id=self.default_path_id
        )
        self.assertEqual(action, "NONE")
        self.assertEqual(meta["target_path_id"], "16")

    def test_02_surge_reroutes_to_best_candidate_wan1(self):
        """Khi lưu lượng vượt 35M trên path 16 (50M), tự động REROUTE sang candidate tốt nhất tiếp theo (path 15)."""
        action, meta = self.engine.evaluate(
            current_bw=40.0,
            predicted_bw=42.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id=self.default_path_id
        )
        self.assertEqual(action, "REROUTE")
        self.assertEqual(meta["target_path_id"], "15")
        self.assertIn("cost", meta)

    def test_03_high_loss_on_wan1_steers_to_wan3(self):
        """Nếu candidate tốt thứ nhì (path 15) bị rớt gói cao (ví dụ 25%), thuật toán chuyển sang path 17."""
        live_metrics = {
            "15": {"loss_pct": 25.0, "latency_ms": 30.0},
            "17": {"loss_pct": 0.0, "latency_ms": 30.0}
        }
        # Đảm bảo path 17 có dung lượng đủ gánh luồng để hàm Cost so sánh thuần túy dựa trên loss/delay,
        # tránh link quá bé (10M gánh 40M) bị phạt tải đè bẹp loss theo Mục 6.11
        test_cands = [
            self.candidate_paths[0],
            self.candidate_paths[1],
            {**self.candidate_paths[2], "capacity_mbps": 20.0}
        ]
        action, meta = self.engine.evaluate(
            current_bw=38.0,
            predicted_bw=40.0,
            active_path_id="16",
            candidate_paths=test_cands,
            default_path_id=self.default_path_id,
            live_metrics=live_metrics
        )
        self.assertEqual(action, "REROUTE")
        self.assertEqual(meta["target_path_id"], "17")

    def test_04_traffic_cooling_triggers_restore(self):
        """Khi đang ở tuyến steered (15) và lưu lượng hạ xuống < 40% của 20M (8M), tự động RESTORE về default_path_id (16)."""
        action, meta = self.engine.evaluate(
            current_bw=5.0,
            predicted_bw=6.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id=self.default_path_id
        )
        self.assertEqual(action, "RESTORE")
        self.assertEqual(meta["target_path_id"], "16")

    def test_05_deterministic_tie_breaking(self):
        """Khi hai candidate có cùng cost, ưu tiên candidate có capacity lớn hơn."""
        cands = [
            {"path_id": "A", "capacity_mbps": 20.0, "base_delay_ms": 10.0, "ospf_cost": 50.0},
            {"path_id": "B", "capacity_mbps": 30.0, "base_delay_ms": 10.0, "ospf_cost": 50.0},
        ]
        # cost tính ra sẽ gần như tương đồng do delay bằng nhau, nhưng B có capacity cao hơn -> utilization thấp hơn -> cost thấp hơn và capacity cao hơn
        cost_A = self.engine.calculate_path_cost(cands[0], 5.0)
        cost_B = self.engine.calculate_path_cost(cands[1], 5.0)
        self.assertLess(cost_B, cost_A)

    def test_06_calculate_path_cost_fail_fast_missing_attributes(self):
        """Hàm calculate_path_cost ném KeyError nếu candidate thiếu capacity_mbps hoặc base_delay_ms (Principle VIII.2 & VIII.8)."""
        cand_no_cap = {"path_id": "X", "base_delay_ms": 10.0}
        with self.assertRaises(KeyError):
            self.engine.calculate_path_cost(cand_no_cap, 5.0)

        cand_no_delay = {"path_id": "Y", "capacity_mbps": 50.0}
        with self.assertRaises(KeyError):
            self.engine.calculate_path_cost(cand_no_delay, 5.0)

    def test_07_calculate_path_cost_infinite_when_capacity_zero(self):
        """Khi dung lượng <= 0, trả về float('inf') thay vì số ma thuật 9999.0."""
        cand_zero_cap = {"path_id": "Z", "capacity_mbps": 0.0, "base_delay_ms": 10.0}
        cost = self.engine.calculate_path_cost(cand_zero_cap, 5.0)
        self.assertEqual(cost, float("inf"))

    def test_08_evaluate_fail_fast_unknown_path_no_silent_guessing(self):
        """evaluate ném KeyError khi active_path không tồn tại, không biến KeyError thành dead code (Principle VIII.2, VIII.6 & X)."""
        with self.assertRaises(KeyError):
            self.engine.evaluate(
                current_bw=10.0,
                predicted_bw=12.0,
                active_path_id="NON_EXISTENT_PATH",
                candidate_paths=self.candidate_paths,
                default_path_id="16"
            )

    @patch("backend_ai.decision.policy.topology_service.discover_transit_paths")
    def test_09_evaluate_re_raises_topology_discovery_error(self, mock_discover):
        """evaluate ném lại ngoại lệ khi discovery thất bại thay vì âm thầm fallback về 'DEFAULT'."""
        mock_discover.side_effect = RuntimeError("Topology service connection lost")
        with self.assertRaises(RuntimeError):
            self.engine.evaluate(
                current_bw=10.0,
                predicted_bw=12.0,
                active_path_id=None,
                candidate_paths=None,
                default_path_id=None
            )

    def test_10_engine_default_initialization_not_none(self):
        """Khởi tạo AutonomousPolicyEngine() mặc định tự động nạp capacity_mbps > 0 từ default path."""
        default_engine = AutonomousPolicyEngine()
        self.assertIsNotNone(default_engine.capacity_mbps)
        self.assertGreater(default_engine.capacity_mbps, 0.0)
        self.assertEqual(default_engine.sla_max_delay_ms, 100.0)

    def test_11_overload_penalty_avoids_undersized_bottleneck(self):
        """Hàm Cost áp dụng hệ số phạt khi quá tải traffic_demand > cap, tránh ép luồng lớn vào tuyến nhỏ (Mục 6.11)."""
        cand_small = {"path_id": "SMALL", "capacity_mbps": 10.0, "base_delay_ms": 5.0}
        cand_large = {"path_id": "LARGE", "capacity_mbps": 50.0, "base_delay_ms": 10.0}

        # Nhu cầu luồng 50 Mbps: small quá tải 500% (raw_util=5.0), large vừa khít 100% (raw_util=1.0)
        cost_small = self.engine.calculate_path_cost(cand_small, 50.0)
        cost_large = self.engine.calculate_path_cost(cand_large, 50.0)

        # Do có hệ số phạt quá tải, cost_large phải thấp hơn nhiều so với cost_small
        self.assertLess(cost_large, cost_small)

    def test_12_restore_threshold_calculated_from_default_capacity(self):
        """restore_trigger_bw tính theo default_capacity (50M * 0.4 = 20M) tránh kẹt trên tuyến phụ 20M (Mục 6.10)."""
        # Tuyến phụ là 15 (20M). Nếu tính theo tuyến phụ: 20 * 0.4 = 8M -> 15M sẽ bị kẹt vĩnh viễn!
        # Với fix, tính theo default (50M * 0.4 = 20M) -> 15M < 20M kích hoạt RESTORE về 16.
        action, meta = self.engine.evaluate(
            current_bw=15.0,
            predicted_bw=15.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16"
        )
        self.assertEqual(action, "RESTORE")
        self.assertEqual(meta["target_path_id"], "16")

    def test_13_set_threshold_ratio_validation_and_hysteresis(self):
        """set_threshold_ratio ném ValueError khi tỉ lệ ngoài [0.1, 1.0] hoặc vi phạm Hysteresis <= restore_ratio (Mục 6.13)."""
        # 1. Ngoài biên dưới
        with self.assertRaises(ValueError):
            self.engine.set_threshold_ratio(0.05)

        # 2. Ngoài biên trên
        with self.assertRaises(ValueError):
            self.engine.set_threshold_ratio(1.2)

        # 3. Vi phạm Hysteresis: surge <= restore (restore_ratio = 0.4)
        with self.assertRaises(ValueError):
            self.engine.set_threshold_ratio(0.35)
        with self.assertRaises(ValueError):
            self.engine.set_threshold_ratio(0.40)

        # 4. Hợp lệ (> 0.4 và <= 1.0)
        self.engine.set_threshold_ratio(0.85)
        self.assertEqual(self.engine.surge_threshold_ratio, 0.85)
        self.assertEqual(self.engine.surge_threshold_mbps, round(self.engine.capacity_mbps * 0.85, 2))

    def test_14_calculate_path_cost_uses_live_latency(self):
        """calculate_path_cost ưu tiên latency_ms từ live_metrics thay vì chỉ dùng base_delay_ms (Mục 6.14)."""
        cand = {"path_id": "15", "capacity_mbps": 20.0, "base_delay_ms": 10.0}
        
        # Không có live_metrics -> dùng base_delay_ms = 10.0ms
        cost_base = self.engine.calculate_path_cost(cand, 10.0)

        # Có live_metrics RTT tăng cao (bufferbloat 80.0ms)
        live = {"15": {"latency_ms": 80.0, "loss_pct": 0.0}}
        cost_live = self.engine.calculate_path_cost(cand, 10.0, live_metrics=live)

        self.assertGreater(cost_live, cost_base)

    @patch("backend_ai.decision.policy.topology_service.discover_transit_paths")
    def test_15_engine_init_fails_fast_when_default_path_missing(self, mock_discover):
        """Khởi tạo engine ném KeyError nếu default_path_id không tồn tại trong sorted_paths và thiếu ref_bw (Mục 6.12)."""
        mock_discover.return_value = {
            "default_path_id": "UNKNOWN_DEFAULT",
            "sorted_paths": [{"path_id": "PATH_1", "capacity_mbps": 20.0}]
        }
        with patch.object(self.engine, "capacity_mbps", None):
            with patch("backend_ai.decision.policy.topology_service.metadata", {"policy_thresholds": {"congestion_ratio": 0.8, "restore_ratio": 0.5, "sla_max_delay_ms": 100.0}}):
                with self.assertRaises(KeyError):
                    AutonomousPolicyEngine()

    def test_16_engine_init_invalid_weights_raises_value_error(self):
        """Khởi tạo engine ném ValueError nếu trọng số âm hoặc tổng trọng số <= 0 (Mục 6.16)."""
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(alpha=-0.1, beta=0.3, gamma=0.2)
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(alpha=0.0, beta=0.0, gamma=0.0)

    def test_17_calculate_path_cost_missing_path_id_raises_key_error(self):
        """calculate_path_cost ném KeyError nếu thiếu path_id hoặc path_id rỗng (Mục 6.17)."""
        with self.assertRaises(KeyError):
            self.engine.calculate_path_cost({"capacity_mbps": 20.0, "base_delay_ms": 10.0}, 10.0)
        with self.assertRaises(KeyError):
            self.engine.calculate_path_cost({"path_id": "   ", "capacity_mbps": 20.0, "base_delay_ms": 10.0}, 10.0)

    def test_18_evaluate_missing_candidate_capacity_or_path_id_raises_key_error(self):
        """evaluate ném KeyError khi tập candidate_paths có tuyến thiếu capacity_mbps hoặc path_id (Mục 6.15)."""
        bad_cands_no_cap = [
            {"path_id": "16", "capacity_mbps": 50.0},
            {"path_id": "15"}  # Thiếu capacity_mbps
        ]
        with self.assertRaises(KeyError):
            self.engine.evaluate(
                current_bw=40.0,
                predicted_bw=42.0,
                active_path_id="16",
                candidate_paths=bad_cands_no_cap,
                default_path_id="16"
            )

        bad_cands_no_id = [
            {"path_id": "16", "capacity_mbps": 50.0},
            {"capacity_mbps": 20.0}  # Thiếu path_id
        ]
        with self.assertRaises(KeyError):
            self.engine.evaluate(
                current_bw=40.0,
                predicted_bw=42.0,
                active_path_id="16",
                candidate_paths=bad_cands_no_id,
                default_path_id="16"
            )

    def test_19_evaluate_return_contract_consistency(self):
        """Mọi nhánh trả về của evaluate() đều phải thống nhất dùng target_path_id, không có rò rỉ target_path (Mục 6.18)."""
        # Nhánh tải cao nhưng không có alt_candidates khả dụng
        single_cand = [{"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0}]
        action, meta = self.engine.evaluate(
            current_bw=40.0,
            predicted_bw=42.0,
            active_path_id="16",
            candidate_paths=single_cand,
            default_path_id="16"
        )
        self.assertEqual(action, "NONE")
        self.assertIn("target_path_id", meta)
        self.assertNotIn("target_path", meta)

    def test_20_lazy_singleton_proxy(self):
        """Proxy policy_engine khởi tạo lười, ủy quyền thuộc tính chuẩn xác và get_policy_engine() trả về instance (Mục 6.20)."""
        self.assertIsNotNone(policy_engine.surge_threshold_ratio)
        self.assertIsInstance(get_policy_engine(), AutonomousPolicyEngine)
        self.assertEqual(policy_engine.surge_threshold_ratio, get_policy_engine().surge_threshold_ratio)

    def test_21_restore_reason_graph_agnostic(self):
        """Lý do khôi phục tuyến trong evaluate() sử dụng thuật ngữ đồ thị tổng quát Dijkstra thay vì OSPF cố định (Mục 6.19)."""
        action, meta = self.engine.evaluate(
            current_bw=5.0,
            predicted_bw=5.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16"
        )
        self.assertEqual(action, "RESTORE")
        self.assertIn("Dijkstra Shortest Path", meta["reason"])
        self.assertNotIn("OSPF Shortest Path", meta["reason"])

    def test_22_init_metadata_none_safe(self):
        """Khởi tạo không văng AttributeError khi topology_service.metadata là None (Mục 6.21)."""
        with patch("backend_ai.decision.policy.topology_service.metadata", None):
            with self.assertRaises(KeyError):
                AutonomousPolicyEngine(capacity_mbps=50.0)

    def test_23_init_hysteresis_validation(self):
        """__init__ ném ValueError khi surge_threshold_ratio hoặc restore_ratio không hợp lệ / vi phạm Hysteresis (Mục 6.22)."""
        # surge_threshold_ratio ngoài [0.1, 1.0]
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(capacity_mbps=50.0, surge_threshold_ratio=0.05, restore_ratio=0.02)
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(capacity_mbps=50.0, surge_threshold_ratio=1.5, restore_ratio=0.4)

        # restore_ratio >= surge_threshold_ratio (vi phạm Hysteresis)
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(capacity_mbps=50.0, surge_threshold_ratio=0.7, restore_ratio=0.75)
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(capacity_mbps=50.0, surge_threshold_ratio=0.7, restore_ratio=0.7)

    def test_24_live_metrics_integer_key_polymorphism(self):
        """calculate_path_cost nhận diện đúng live_metrics khi key là số nguyên int thay vì string (Mục 6.23)."""
        cand = {"path_id": "15", "capacity_mbps": 20.0, "base_delay_ms": 10.0}
        
        # live_metrics dùng key là int 15 thay vì str "15"
        live_int = {15: {"latency_ms": 75.0, "loss_pct": 10.0}}
        cost_live = self.engine.calculate_path_cost(cand, 10.0, live_metrics=live_int)

        # Base cost với base_delay_ms=10.0, loss=0.0
        cost_base = self.engine.calculate_path_cost(cand, 10.0)

        self.assertGreater(cost_live, cost_base)

    def test_25_invalid_capacity_and_inf_cost_reroute_prevention(self):
        """evaluate ném ValueError khi capacity <= 0 và trả về NONE khi mọi tuyến có Cost = inf (Mục 6.24)."""
        # 1. active_capacity <= 0
        bad_cand_zero = [{"path_id": "16", "capacity_mbps": 0.0, "base_delay_ms": 10.0}]
        with self.assertRaises(ValueError):
            self.engine.evaluate(
                current_bw=10.0, predicted_bw=12.0,
                active_path_id="16", candidate_paths=bad_cand_zero, default_path_id="16"
            )

        # 2. Mọi tuyến thay thế đều có capacity <= 0 -> Cost = inf -> Không REROUTE mà trả về NONE
        cands_all_inf = [
            {"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0},
            {"path_id": "15", "capacity_mbps": 0.0, "base_delay_ms": 10.0},
        ]
        action, meta = self.engine.evaluate(
            current_bw=45.0, predicted_bw=45.0,
            active_path_id="16", candidate_paths=cands_all_inf, default_path_id="16"
        )
        self.assertEqual(action, "NONE")
        self.assertIn("Cost = inf", meta["reason"])

    def test_26_lazy_proxy_thread_safe(self):
        """_LazyPolicyEngineProxy đảm bảo thread-safe khi truy cập đồng thời từ nhiều worker thread (Mục 6.25)."""
        import concurrent.futures
        from backend_ai.decision.policy import _LazyPolicyEngineProxy

        proxy = _LazyPolicyEngineProxy()
        instances = []

        def worker():
            return proxy._get_instance()

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(worker) for _ in range(16)]
            for f in concurrent.futures.as_completed(futures):
                instances.append(f.result())

        # Tất cả các thread đều phải nhận được đúng 1 instance duy nhất (id giống nhau)
        first_id = id(instances[0])
        self.assertTrue(all(id(inst) == first_id for inst in instances))

    def test_27_restore_includes_target_capacity(self):
        """Nhánh RESTORE phải trả về target_capacity_mbps khớp với default_capacity (Mục 6.26)."""
        action, meta = self.engine.evaluate(
            current_bw=5.0,
            predicted_bw=5.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16"
        )
        self.assertEqual(action, "RESTORE")
        self.assertIn("target_capacity_mbps", meta)
        self.assertEqual(meta["target_capacity_mbps"], 50.0)

    def test_28_none_branches_include_target_capacity(self):
        """Mọi nhánh trả về NONE đều phải chứa target_capacity_mbps khớp với active_capacity (Mục 6.28)."""
        # 1. Nhánh NONE bình thường (tải thấp trên default path)
        action1, meta1 = self.engine.evaluate(
            current_bw=10.0,
            predicted_bw=12.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id="16"
        )
        self.assertEqual(action1, "NONE")
        self.assertIn("target_capacity_mbps", meta1)
        self.assertEqual(meta1["target_capacity_mbps"], 50.0)

        # 2. Nhánh NONE khi tải cao nhưng không có alt_candidates
        single_cand = [{"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0}]
        action2, meta2 = self.engine.evaluate(
            current_bw=45.0,
            predicted_bw=45.0,
            active_path_id="16",
            candidate_paths=single_cand,
            default_path_id="16"
        )
        self.assertEqual(action2, "NONE")
        self.assertIn("target_capacity_mbps", meta2)
        self.assertEqual(meta2["target_capacity_mbps"], 50.0)

        # 3. Nhánh NONE khi tải cao nhưng mọi ứng viên có Cost=inf
        all_inf_cands = [
            {"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0},
            {"path_id": "15", "capacity_mbps": 0.0, "base_delay_ms": 10.0}
        ]
        action3, meta3 = self.engine.evaluate(
            current_bw=45.0,
            predicted_bw=45.0,
            active_path_id="16",
            candidate_paths=all_inf_cands,
            default_path_id="16"
        )
        self.assertEqual(action3, "NONE")
        self.assertIn("target_capacity_mbps", meta3)
        self.assertEqual(meta3["target_capacity_mbps"], 50.0)

    def test_29_init_capacity_must_be_positive(self):
        """__init__ phải ném ValueError khi capacity_mbps <= 0 (Mục 6.29)."""
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(capacity_mbps=0.0)
        with self.assertRaises(ValueError):
            AutonomousPolicyEngine(capacity_mbps=-20.0)

    def test_30_norm_delay_over_sla_penalty(self):
        """Độ trễ chuẩn hóa D_p tuân thủ chuẩn ITU-T G.114: min(1.0, Delay / D_SLA)."""
        # Với engine.sla_max_delay_ms = 100.0, alpha=0.5, beta=0.3, gamma=0.2
        # cand_within: delay 50ms <= SLA 100ms -> D_p = 0.5 -> cost = 0.5*(10/50) + 0.3*(0.5) = 0.1 + 0.15 = 0.25
        # cand_at_sla: delay 100ms == SLA 100ms -> D_p = 1.0 -> cost = 0.1 + 0.3 = 0.40
        # cand_over_sla: delay 150ms > SLA 100ms -> D_p = min(1.0, 1.5) = 1.0 -> cost = 0.40
        cand_within = {"path_id": "12", "capacity_mbps": 50.0, "base_delay_ms": 50.0}
        cand_at_sla = {"path_id": "15", "capacity_mbps": 50.0, "base_delay_ms": 100.0}
        cand_over_sla = {"path_id": "17", "capacity_mbps": 50.0, "base_delay_ms": 150.0}

        cost_within = self.engine.calculate_path_cost(cand_within, traffic_demand_mbps=10.0)
        cost_at_sla = self.engine.calculate_path_cost(cand_at_sla, traffic_demand_mbps=10.0)
        cost_over_sla = self.engine.calculate_path_cost(cand_over_sla, traffic_demand_mbps=10.0)

        self.assertLess(cost_within, cost_at_sla)
        self.assertEqual(cost_at_sla, 0.40)
        self.assertEqual(cost_over_sla, 0.40)

    def test_31_evaluate_rejects_negative_bandwidth(self):
        """evaluate() phải ném ValueError khi current_bw hoặc predicted_bw âm (Mục 6.31)."""
        with self.assertRaises(ValueError):
            self.engine.evaluate(current_bw=-5.0, predicted_bw=10.0)
        with self.assertRaises(ValueError):
            self.engine.evaluate(current_bw=10.0, predicted_bw=-1.0)

    def test_32_consecutive_normal_cycles_hysteresis_restore(self):
        """Kịch bản Hysteresis: Cần đủ consecutive_normal_count chu kỳ liên tiếp mới RESTORE (Case 5)."""
        engine_hysteresis = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.4,
            alpha=0.5,
            beta=0.3,
            gamma=0.2,
            consecutive_normal_count=3
        )
        # Chu kỳ 1: Tải hạ xuống 10 Mbps (< 20 Mbps) -> NONE (đang đệm 1/3)
        act1, meta1 = engine_hysteresis.evaluate(
            current_bw=10.0, predicted_bw=10.0, active_path_id="15",
            candidate_paths=self.candidate_paths, default_path_id="16"
        )
        self.assertEqual(act1, "NONE")
        self.assertEqual(meta1.get("consecutive_normal_cycles"), 1)

        # Chu kỳ 2: Tải vẫn an toàn 12 Mbps -> NONE (đang đệm 2/3)
        act2, meta2 = engine_hysteresis.evaluate(
            current_bw=12.0, predicted_bw=12.0, active_path_id="15",
            candidate_paths=self.candidate_paths, default_path_id="16"
        )
        self.assertEqual(act2, "NONE")
        self.assertEqual(meta2.get("consecutive_normal_cycles"), 2)

        # Chu kỳ bất thường: Băng thông nhảy lên 30 Mbps (> surge 14M của 15) -> REROUTE sang 16 và Reset bộ đếm về 0
        act_spike, meta_spike = engine_hysteresis.evaluate(
            current_bw=22.0, predicted_bw=22.0, active_path_id="15",
            candidate_paths=self.candidate_paths, default_path_id="16"
        )
        self.assertEqual(act_spike, "REROUTE")
        self.assertEqual(engine_hysteresis._consecutive_normal_count, 0)

        # Bắt đầu lại chuỗi 3 chu kỳ liên tiếp
        engine_hysteresis.evaluate(current_bw=10.0, predicted_bw=10.0, active_path_id="15", candidate_paths=self.candidate_paths, default_path_id="16")
        engine_hysteresis.evaluate(current_bw=10.0, predicted_bw=10.0, active_path_id="15", candidate_paths=self.candidate_paths, default_path_id="16")
        act_final, meta_final = engine_hysteresis.evaluate(
            current_bw=10.0, predicted_bw=10.0, active_path_id="15",
            candidate_paths=self.candidate_paths, default_path_id="16"
        )
        self.assertEqual(act_final, "RESTORE")
        self.assertEqual(meta_final["target_path_id"], "16")


class TestApiRoutesIntegration(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Reset system state to clean baseline
        system_state["active_path_id"] = "16"
        system_state["routing_state"] = "DEFAULT"
        system_state["active_path"] = "PRIMARY"
        system_state["mode"] = "AUTO_AI"
        system_state["current_bandwidth"] = 10.0
        system_state["predicted_bandwidth"] = 12.0
        system_state["top_flows"] = []

    async def test_01_get_network_status_contains_dynamic_paths(self):
        """Endpoint /api/network/status phải trả về active_path_id, routing_state, available_paths."""
        status = await get_network_status()
        self.assertIsInstance(status, NetworkStatusResponse)
        self.assertIsNotNone(status.active_path_id)
        self.assertIn(status.routing_state, ["DEFAULT", "STEERED", "IDLE"])
        self.assertIsInstance(status.available_paths, list)
        self.assertTrue(len(status.available_paths) > 0)

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_02_control_network_reroute_with_target_path_id(self, mock_steer):
        """Gửi POST /api/network/control với REROUTE và target_path_id cụ thể kèm match_fields tường minh."""
        mock_steer.return_value = True
        explicit_match = {"ipv4_src": "10.0.0.1", "ipv4_dst": "10.0.0.2", "ip_proto": 6, "tcp_dst": 5001}
        req = ControlRequest(action="REROUTE", target_path_id="17", match_fields=explicit_match)
        res = await control_network(req)
        self.assertTrue(res["success"])
        self.assertEqual(system_state["active_path_id"], "17")
        self.assertEqual(system_state["routing_state"], "STEERED")
        mock_steer.assert_called_once()
        self.assertEqual(mock_steer.call_args[0][0], "17")
        self.assertEqual(
            mock_steer.call_args[1]["match_fields"],
            {**explicit_match, "eth_type": 0x0800},
        )

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_02b_control_network_reroute_from_top_flows(self, mock_steer):
        """Gửi POST /api/network/control với REROUTE khi không truyền match_fields nhưng có top_flows."""
        mock_steer.return_value = True
        system_state["top_flows"] = [
            {"src_ip": "10.0.5.30", "dst_ip": "10.0.4.11", "protocol": "TCP", "dst_port": 5001, "byte_count": 1000000}
        ]
        req = ControlRequest(action="REROUTE", target_path_id="17")
        res = await control_network(req)
        self.assertTrue(res["success"])
        self.assertEqual(system_state["active_path_id"], "17")
        self.assertEqual(system_state["routing_state"], "STEERED")
        self.assertIsNotNone(system_state["steered_match"])
        self.assertEqual(system_state["steered_match"]["ipv4_src"], "10.0.5.30")

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_02c_control_network_reroute_fails_fast_without_match_or_flows(self, mock_steer):
        """Khi cả match_fields và top_flows đều rỗng, phải fail-fast HTTP 400 theo Principle VIII (cấm fallback)."""
        from fastapi import HTTPException
        system_state["top_flows"] = []
        req = ControlRequest(action="REROUTE", target_path_id="17")
        with self.assertRaises(HTTPException) as ctx:
            await control_network(req)
        self.assertEqual(ctx.exception.status_code, 400)
        mock_steer.assert_not_called()

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_03_control_network_restore(self, mock_steer):
        """Gửi POST /api/network/control với RESTORE phải đưa về default path."""
        mock_steer.return_value = True
        system_state["active_path_id"] = "17"
        system_state["routing_state"] = "STEERED"
        req = ControlRequest(action="RESTORE")
        res = await control_network(req)
        self.assertTrue(res["success"])
        self.assertEqual(system_state["routing_state"], "DEFAULT")
        mock_steer.assert_called_once()

    async def test_04_control_network_updates_scaling_costs_and_status(self):
        """POST /api/network/control cập nhật nóng scaling_cost_per_mbps và phản ánh ngay ở /status."""
        status_before = await get_network_status()
        scalable = [p for p in status_before.available_paths if p.scaling_cost_per_mbps is not None]
        self.assertTrue(len(scalable) > 0)

        target_path = scalable[0]
        orig_cost = float(target_path.scaling_cost_per_mbps)
        new_cost = round(orig_cost + 1.5, 4)

        try:
            res = await control_network(
                ControlRequest(action="SET_SCALING_COSTS", scaling_costs={target_path.path_id: new_cost})
            )
            self.assertTrue(res["success"])

            status_after = await get_network_status()
            updated = next(p for p in status_after.available_paths if p.path_id == target_path.path_id)
            self.assertEqual(updated.scaling_cost_per_mbps, new_cost)
        finally:
            await control_network(
                ControlRequest(action="SET_SCALING_COSTS", scaling_costs={target_path.path_id: orig_cost})
            )

    async def test_05_control_network_rejects_invalid_scaling_costs(self):
        """Từ chối HTTP 400 nếu scaling_costs <= 0, tuyến không tồn tại hoặc thiếu payload."""
        from fastapi import HTTPException
        status_before = await get_network_status()
        scalable = [p for p in status_before.available_paths if p.scaling_cost_per_mbps is not None]
        self.assertTrue(len(scalable) > 0)
        pid = scalable[0].path_id

        with self.assertRaises(HTTPException) as ctx_neg:
            await control_network(ControlRequest(action="SET_SCALING_COSTS", scaling_costs={pid: 0.0}))
        self.assertEqual(ctx_neg.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx_missing:
            await control_network(ControlRequest(action="SET_SCALING_COSTS"))
        self.assertEqual(ctx_missing.exception.status_code, 400)


class TestCase2VsCase3Orchestration(unittest.IsolatedAsyncioTestCase):
    """Kiểm chứng tách biệt Case 0 / Case 1 / Case 2 (AUTO_AI_STEER) / Case 3 (AUTO_AI_SCALE)."""

    def setUp(self):
        self._orig_mode = system_state.get("mode", "MANUAL")
        system_state["active_path_id"] = "16"
        system_state["routing_state"] = "DEFAULT"
        system_state["current_bandwidth"] = 25.0
        system_state["predicted_bandwidth"] = 25.0
        system_state["top_flows"] = []

    def tearDown(self):
        system_state["mode"] = self._orig_mode

    @patch("backend_ai.api.routes.policy_engine")
    @patch("backend_ai.api.routes.topology_service")
    @patch("backend_ai.api.routes.predictor_instance")
    async def test_case2_auto_ai_steer_uses_gru_and_skips_scaling(self, mock_pred, mock_topo, mock_policy):
        system_state["mode"] = "AUTO_AI_STEER"
        mock_pred.predict.return_value = 46.5
        mock_topo.discover_transit_paths.return_value = {
            "sorted_paths": [{"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0}],
            "default_path_id": "16",
        }
        mock_policy.evaluate.return_value = ("HOLD", {"max_bw_mbps": 46.5})

        await on_telemetry_cycle({"current_bandwidth": 25.0})

        mock_policy.pause_scaling_non_auto.assert_called_once()
        mock_policy.evaluate_scaling.assert_not_called()
        mock_policy.evaluate.assert_called_once()
        self.assertEqual(mock_policy.evaluate.call_args.kwargs["current_bw"], 25.0)
        self.assertEqual(mock_policy.evaluate.call_args.kwargs["predicted_bw"], 46.5)

    @patch("backend_ai.api.routes.policy_engine")
    @patch("backend_ai.api.routes.topology_service")
    @patch("backend_ai.api.routes.predictor_instance")
    async def test_case3_auto_ai_scale_invokes_scaling_with_gru_forecast(self, mock_pred, mock_topo, mock_policy):
        system_state["mode"] = "AUTO_AI_SCALE"
        mock_pred.predict.return_value = 48.0
        mock_topo.discover_transit_paths.return_value = {
            "sorted_paths": [{"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0}],
            "default_path_id": "16",
        }
        mock_topo.get_path_constituent_links.return_value = []
        mock_policy.evaluate_scaling.return_value = ("HOLD", {})
        mock_policy.evaluate.return_value = ("HOLD", {})

        await on_telemetry_cycle({"current_bandwidth": 25.0})

        mock_policy.pause_scaling_non_auto.assert_not_called()
        mock_policy.evaluate_scaling.assert_called_once()
        self.assertEqual(mock_policy.evaluate_scaling.call_args.kwargs["predicted_bw"], 48.0)
        mock_policy.evaluate.assert_called_once()
        self.assertEqual(mock_policy.evaluate.call_args.kwargs["predicted_bw"], 48.0)

    @patch("backend_ai.api.routes.policy_engine")
    @patch("backend_ai.api.routes.topology_service")
    @patch("backend_ai.api.routes.predictor_instance")
    async def test_case1_baseline1_ignores_gru_forecast_and_skips_scaling(self, mock_pred, mock_topo, mock_policy):
        system_state["mode"] = "BASELINE_1"
        system_state["current_bandwidth"] = 22.0
        mock_pred.predict.return_value = 49.0
        mock_topo.discover_transit_paths.return_value = {
            "sorted_paths": [{"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0}],
            "default_path_id": "16",
        }
        mock_policy.evaluate.return_value = ("HOLD", {})

        await on_telemetry_cycle({"current_bandwidth": 22.0})

        mock_policy.pause_scaling_non_auto.assert_called_once()
        mock_policy.evaluate_scaling.assert_not_called()
        mock_policy.evaluate.assert_called_once()
        self.assertEqual(mock_policy.evaluate.call_args.kwargs["predicted_bw"], 22.0)

    @patch("backend_ai.api.routes.policy_engine")
    @patch("backend_ai.api.routes.topology_service")
    @patch("backend_ai.api.routes.predictor_instance")
    async def test_least_loaded_baseline_ignores_gru_and_uses_least_loaded_strategy(self, mock_pred, mock_topo, mock_policy):
        system_state["mode"] = "BASELINE_LEAST_LOADED"
        system_state["current_bandwidth"] = 22.0
        mock_pred.predict.return_value = 49.0
        mock_topo.discover_transit_paths.return_value = {
            "sorted_paths": [{"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0}],
            "default_path_id": "16",
        }
        mock_policy.evaluate.return_value = ("NONE", {})

        await on_telemetry_cycle({"current_bandwidth": 22.0})

        mock_policy.pause_scaling_non_auto.assert_called_once()
        mock_policy.evaluate_scaling.assert_not_called()
        mock_policy.evaluate.assert_called_once()
        self.assertEqual(mock_policy.evaluate.call_args.kwargs["predicted_bw"], 22.0)
        self.assertEqual(mock_policy.evaluate.call_args.kwargs["strategy"], "LEAST_LOADED")

    def test_least_loaded_strategy_ignores_delay_and_loss_unlike_cost_based(self):
        engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.7,
            restore_ratio=0.4,
            alpha=0.5,
            beta=0.3,
            gamma=0.2,
            consecutive_normal_count=1,
            cooldown_sec=0.0,
        )
        candidates = [
            {"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 30.0},
            {"path_id": "15", "capacity_mbps": 50.0, "base_delay_ms": 120.0, "ospf_cost": 70.0},
            {"path_id": "17", "capacity_mbps": 20.0, "base_delay_ms": 5.0, "ospf_cost": 130.0},
        ]
        live_metrics = {
            "15": {"latency_ms": 120.0, "loss_pct": 10.0},
            "17": {"latency_ms": 5.0, "loss_pct": 0.0},
        }
        cand_bws = {"15": 10.0, "17": 6.0}

        # COST_BASED tránh tuyến 15 trễ cao/rớt gói cao -> chọn tuyến 17
        action_cost, meta_cost = engine.evaluate(
            current_bw=40.0,
            predicted_bw=40.0,
            active_path_id="16",
            candidate_paths=candidates,
            default_path_id="16",
            live_metrics=live_metrics,
            candidate_path_bws=cand_bws,
            steered_flow_bw=5.0,
            strategy="COST_BASED",
        )
        self.assertEqual(action_cost, "REROUTE")
        self.assertEqual(meta_cost["target_path_id"], "17")

        # LEAST_LOADED chỉ xét tải U_p (15+5=15/50=0.30 < (6+5)/20=0.55) -> chọn tuyến 15 dù trễ/rớt gói cao
        action_ll, meta_ll = engine.evaluate(
            current_bw=40.0,
            predicted_bw=40.0,
            active_path_id="16",
            candidate_paths=candidates,
            default_path_id="16",
            live_metrics=live_metrics,
            candidate_path_bws=cand_bws,
            steered_flow_bw=5.0,
            strategy="LEAST_LOADED",
        )
        self.assertEqual(action_ll, "REROUTE")
        self.assertEqual(meta_ll["target_path_id"], "15")
        self.assertEqual(meta_ll["strategy"], "LEAST_LOADED")

        with self.assertRaises(ValueError):
            engine.evaluate(
                current_bw=10.0,
                predicted_bw=10.0,
                active_path_id="16",
                candidate_paths=candidates,
                default_path_id="16",
                strategy="UNKNOWN_STRATEGY",
            )

    @patch("backend_ai.api.routes.policy_engine")
    @patch("backend_ai.api.routes.predictor_instance")
    async def test_case0_baseline0_disables_scaling_and_steering(self, mock_pred, mock_policy):
        system_state["mode"] = "BASELINE_0"
        mock_pred.predict.return_value = 49.0

        await on_telemetry_cycle({"current_bandwidth": 22.0})

        mock_policy.pause_scaling_non_auto.assert_called_once()
        mock_policy.evaluate_scaling.assert_not_called()
        mock_policy.evaluate.assert_not_called()

    @patch("backend_ai.api.routes.policy_engine")
    @patch("backend_ai.api.routes.topology_service")
    @patch("backend_ai.api.routes.predictor_instance")
    async def test_on_telemetry_cycle_sets_warmup_instead_of_stale_prediction(self, mock_pred, mock_topo, mock_policy):
        """Way B: Khi chưa đủ lookback sau chuyển tuyến, cập nhật is_ai_warmup=True & predicted_bandwidth=None."""
        from backend_ai.ai.predictor import InsufficientHistoryError

        system_state["mode"] = "AUTO_AI_STEER"
        system_state["current_bandwidth"] = 117.0
        system_state["predicted_bandwidth"] = 27.04
        mock_pred.predict.side_effect = InsufficientHistoryError(history_len=4, lookback=20, feature_mode="bw_delta")
        mock_topo.discover_transit_paths.return_value = {
            "sorted_paths": [{"path_id": "16", "capacity_mbps": 50.0, "base_delay_ms": 10.0}],
            "default_path_id": "16",
        }
        mock_policy.evaluate.return_value = ("HOLD", {})

        await on_telemetry_cycle({"current_bandwidth": 117.0})

        self.assertIsNone(system_state["predicted_bandwidth"])
        self.assertTrue(system_state["is_ai_warmup"])
        self.assertEqual(system_state["ai_history_len"], 4)
        self.assertEqual(system_state["ai_lookback"], 20)
        self.assertEqual(mock_policy.evaluate.call_args.kwargs["predicted_bw"], 117.0)

    async def test_control_network_mode_validation(self):
        from fastapi import HTTPException
        res_ll = await control_network(ControlRequest(action="SET_MODE", mode="BASELINE_LEAST_LOADED"))
        self.assertTrue(res_ll["success"])
        self.assertEqual(system_state["mode"], "BASELINE_LEAST_LOADED")

        res_steer = await control_network(ControlRequest(action="SET_MODE", mode="AUTO_AI_STEER"))
        self.assertTrue(res_steer["success"])
        self.assertEqual(system_state["mode"], "AUTO_AI_STEER")

        res_scale = await control_network(ControlRequest(action="SET_MODE", mode="AUTO_AI_SCALE"))
        self.assertTrue(res_scale["success"])
        self.assertEqual(system_state["mode"], "AUTO_AI_SCALE")

        with self.assertRaises(HTTPException) as ctx:
            await control_network(ControlRequest(action="SET_MODE", mode="UNKNOWN_MODE"))
        self.assertEqual(ctx.exception.status_code, 400)

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_auto_reroute_back_to_default_path_resets_default_state(self, mock_steer):
        """Khi AUTO_AI REROUTE từ tuyến phụ quay lại default_path_id, phải đặt routing_state='DEFAULT' và xóa steered_match."""
        mock_steer.return_value = True
        saved_match = {"eth_type": 0x0800, "ipv4_src": "10.0.5.30", "ipv4_dst": "10.0.4.11"}
        system_state["active_path_id"] = "15"
        system_state["routing_state"] = "STEERED"
        system_state["steered_match"] = saved_match
        system_state["top_flows"] = []

        await _apply_auto_policy_action("REROUTE", {"target_path_id": "16"}, default_path_id="16")

        mock_steer.assert_called_once_with("16", match_fields=saved_match)
        self.assertEqual(system_state["active_path_id"], "16")
        self.assertEqual(system_state["routing_state"], "DEFAULT")
        self.assertIsNone(system_state["steered_match"])

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_auto_policy_none_recovers_steered_drift_on_default_path(self, mock_steer):
        """Nếu bị lệch trạng thái (đang ở default_path_id nhưng vẫn gắn STEERED), chu kỳ NONE phải tự phục hồi về DEFAULT."""
        mock_steer.return_value = True
        saved_match = {"eth_type": 0x0800, "ipv4_src": "10.0.5.30", "ipv4_dst": "10.0.4.11"}
        system_state["active_path_id"] = "16"
        system_state["routing_state"] = "STEERED"
        system_state["steered_match"] = saved_match

        await _apply_auto_policy_action("NONE", {"target_path_id": "16"}, default_path_id="16")

        mock_steer.assert_called_once_with("16", match_fields=saved_match)
        self.assertEqual(system_state["active_path_id"], "16")
        self.assertEqual(system_state["routing_state"], "DEFAULT")
        self.assertIsNone(system_state["steered_match"])

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_manual_reroute_to_default_path_clears_steered_match(self, mock_steer):
        """Manual REROUTE về chính default_path_id phải đồng bộ routing_state='DEFAULT' và steered_match=None."""
        mock_steer.return_value = True
        explicit_match = {"ipv4_src": "10.0.0.1", "ipv4_dst": "10.0.0.2", "ip_proto": 6, "tcp_dst": 5001}
        system_state["active_path_id"] = "15"
        system_state["routing_state"] = "STEERED"
        system_state["steered_match"] = dict(explicit_match)

        res = await control_network(ControlRequest(action="REROUTE", target_path_id="16", match_fields=explicit_match))
        self.assertTrue(res["success"])
        self.assertEqual(system_state["active_path_id"], "16")
        self.assertEqual(system_state["routing_state"], "DEFAULT")
        self.assertIsNone(system_state["steered_match"])


class TestAntiFlappingRestoreGuardAndCooldown(unittest.TestCase):
    """Kiểm chứng bộ bảo vệ chống Route Flapping: Predictive Restore Guard & Cooldown + Failover Bypass."""

    def setUp(self):
        self.candidate_paths = [
            {"path_id": "16", "label": "WAN2", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 30.0},
            {"path_id": "15", "label": "WAN1", "capacity_mbps": 20.0, "base_delay_ms": 20.0, "ospf_cost": 70.0},
            {"path_id": "17", "label": "WAN3", "capacity_mbps": 10.0, "base_delay_ms": 30.0, "ospf_cost": 130.0},
        ]

    def test_01_restore_blocked_when_default_plus_steered_exceeds_restore_threshold(self):
        """Kịch bản 2: WAN1 gánh 14M, WAN2 còn 33M -> tổng 47M >= 30M => giữ STEERED trên WAN1, không RESTORE."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=1,
            cooldown_sec=0.0,
        )
        action, meta = eng.evaluate(
            current_bw=14.0,
            predicted_bw=14.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16",
            default_path_bw=33.0,
        )
        self.assertEqual(action, "NONE")
        self.assertEqual(meta["target_path_id"], "15")

    def test_02_restore_allowed_after_default_and_steered_cool_down(self):
        """Sau khi cao điểm kết thúc (WAN2=22M, WAN1=0M -> 22M < 30M), tự động RESTORE về WAN2."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=3,
            cooldown_sec=0.0,
        )
        for idx in range(2):
            act, _ = eng.evaluate(
                current_bw=0.0,
                predicted_bw=0.0,
                active_path_id="15",
                candidate_paths=self.candidate_paths,
                default_path_id="16",
                default_path_bw=22.0,
            )
            self.assertEqual(act, "NONE", f"Cycle {idx + 1} must respect hysteresis")

        act_final, meta_final = eng.evaluate(
            current_bw=0.0,
            predicted_bw=0.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16",
            default_path_bw=22.0,
        )
        self.assertEqual(act_final, "RESTORE")
        self.assertEqual(meta_final["target_path_id"], "16")

    def test_03_cooldown_prevents_flapping_and_expires_after_cooldown_sec(self):
        """Trong thời gian cooldown_sec, không cho chuyển tuyến lại; hết cooldown thì cho phép bình thường."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=1,
            cooldown_sec=15.0,
        )
        eng.record_steering_transition(now_monotonic=100.0)

        act_hold, meta_hold = eng.evaluate(
            current_bw=10.0,
            predicted_bw=10.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16",
            default_path_bw=10.0,
            now_monotonic=105.0,
        )
        self.assertEqual(act_hold, "NONE")
        self.assertIn("cooldown_remaining_sec", meta_hold)

        act_ready, meta_ready = eng.evaluate(
            current_bw=10.0,
            predicted_bw=10.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16",
            default_path_bw=10.0,
            now_monotonic=115.1,
        )
        self.assertEqual(act_ready, "RESTORE")
        self.assertEqual(meta_ready["target_path_id"], "16")

    def test_04_link_down_failover_bypasses_cooldown_immediately(self):
        """Khi tuyến hiện tại bị đứt cáp (is_down=True), Failover phải bỏ qua cooldown và chuyển ngay lập tức."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=1,
            cooldown_sec=15.0,
        )
        eng.record_steering_transition(now_monotonic=100.0)

        act_failover, meta_failover = eng.evaluate(
            current_bw=10.0,
            predicted_bw=10.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id="16",
            live_metrics={"16": {"is_down": True, "status": "down"}},
            now_monotonic=101.0,
        )
        self.assertEqual(act_failover, "REROUTE")
        self.assertEqual(meta_failover["target_path_id"], "15")

    def test_05_reroute_blocked_back_to_default_when_steered_congests(self):
        """Khi đang STEERED ở WAN1 (20M) bị nghẽn >= 17M và WAN2 còn gánh 35M, cấm Bước 5 quay về WAN2 hoặc sang WAN3 quá tải."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=1,
            cooldown_sec=0.0,
            cost_hysteresis_margin=0.05,
        )
        action, meta = eng.evaluate(
            current_bw=20.0,
            predicted_bw=20.0,
            active_path_id="15",
            candidate_paths=self.candidate_paths,
            default_path_id="16",
            default_path_bw=35.0,
            candidate_path_bws={"16": 35.0, "17": 0.0},
        )
        self.assertEqual(action, "NONE")
        self.assertEqual(meta["target_path_id"], "15")

    def test_06_steered_reroute_switches_to_better_idle_subpath_when_margin_met(self):
        """Khi tuyến phụ hiện tại nghẽn và có tuyến phụ khác đủ chỗ + cải thiện Cost vượt margin, cho phép chuyển."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=1,
            cooldown_sec=0.0,
            cost_hysteresis_margin=0.05,
        )
        cands = [
            {"path_id": "16", "label": "WAN2", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 30.0},
            {"path_id": "15", "label": "WAN1", "capacity_mbps": 20.0, "base_delay_ms": 20.0, "ospf_cost": 70.0},
            {"path_id": "17", "label": "WAN3", "capacity_mbps": 40.0, "base_delay_ms": 15.0, "ospf_cost": 40.0},
        ]
        action, meta = eng.evaluate(
            current_bw=18.0,
            predicted_bw=18.0,
            active_path_id="15",
            candidate_paths=cands,
            default_path_id="16",
            default_path_bw=35.0,
            candidate_path_bws={"16": 35.0, "17": 0.0},
        )
        self.assertEqual(action, "REROUTE")
        self.assertEqual(meta["target_path_id"], "17")

    def test_07_steered_reroute_blocked_when_cost_margin_not_met(self):
        """Nếu tuyến phụ ứng viên không cải thiện Cost đủ cost_hysteresis_margin, giữ nguyên tuyến hiện tại."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=1,
            cooldown_sec=0.0,
            cost_hysteresis_margin=0.10,
        )
        cands = [
            {"path_id": "16", "label": "WAN2", "capacity_mbps": 50.0, "base_delay_ms": 10.0, "ospf_cost": 30.0},
            {"path_id": "15", "label": "WAN1", "capacity_mbps": 25.0, "base_delay_ms": 20.0, "ospf_cost": 60.0},
            {"path_id": "17", "label": "WAN3", "capacity_mbps": 25.0, "base_delay_ms": 15.0, "ospf_cost": 55.0},
        ]
        action, meta = eng.evaluate(
            current_bw=22.0,
            predicted_bw=22.0,
            active_path_id="15",
            candidate_paths=cands,
            default_path_id="16",
            default_path_bw=35.0,
            candidate_path_bws={"16": 35.0, "17": 0.0},
        )
        self.assertEqual(action, "NONE")
        self.assertEqual(meta["target_path_id"], "15")

    def test_08_steered_flow_bw_enables_initial_offload_from_default(self):
        """Trên default path (65M), dùng steered_flow_bw (15M) để đánh giá offload sang tuyến phụ 20M."""
        eng = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
            consecutive_normal_count=1,
            cooldown_sec=0.0,
        )
        action, meta = eng.evaluate(
            current_bw=65.0,
            predicted_bw=65.0,
            active_path_id="16",
            candidate_paths=self.candidate_paths,
            default_path_id="16",
            candidate_path_bws={"15": 0.0, "17": 0.0},
            steered_flow_bw=15.0,
        )
        self.assertEqual(action, "REROUTE")
        self.assertEqual(meta["target_path_id"], "15")


class TestAntiFlappingExecutionIntegration(unittest.IsolatedAsyncioTestCase):
    """Kiểm chứng đồng bộ cooldown và dọn rule cũ khi re-steer hoặc manual control."""

    def setUp(self):
        policy_engine.reset_state()
        system_state["active_path_id"] = "16"
        system_state["routing_state"] = "DEFAULT"
        system_state["steered_match"] = None
        system_state["top_flows"] = []

    @patch("backend_ai.api.routes._cleanup_old_steered_rules")
    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_01_resteer_between_alt_paths_cleans_old_rules_and_records_cooldown(self, mock_steer, mock_cleanup):
        mock_steer.return_value = True
        old_match = {"eth_type": 0x0800, "ipv4_src": "10.0.5.30", "ipv4_dst": "10.0.4.11"}
        system_state["active_path_id"] = "15"
        system_state["routing_state"] = "STEERED"
        system_state["steered_match"] = old_match
        system_state["top_flows"] = [
            {"src_ip": "10.0.5.30", "dst_ip": "10.0.4.11", "protocol": "UDP", "dst_port": 5201, "bandwidth_mbps": 12.0}
        ]

        await _apply_auto_policy_action("REROUTE", {"target_path_id": "17"}, default_path_id="16")

        mock_steer.assert_called_once()
        mock_cleanup.assert_called_once()
        self.assertEqual(system_state["active_path_id"], "17")
        self.assertIsNotNone(policy_engine._get_instance()._last_steer_monotonic)

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_02_manual_control_records_steering_cooldown(self, mock_steer):
        mock_steer.return_value = True
        explicit_match = {"ipv4_src": "10.0.0.1", "ipv4_dst": "10.0.0.2", "ip_proto": 6, "tcp_dst": 5001}
        res = await control_network(ControlRequest(action="REROUTE", target_path_id="15", match_fields=explicit_match))
        self.assertTrue(res["success"])
        self.assertIsNotNone(policy_engine._get_instance()._last_steer_monotonic)

        policy_engine.reset_cooldown()
        res_restore = await control_network(ControlRequest(action="RESTORE"))
        self.assertTrue(res_restore["success"])
        self.assertIsNotNone(policy_engine._get_instance()._last_steer_monotonic)


class TestPolicyReferenceBandwidthFallback(unittest.TestCase):
    """Kiểm chứng fallback sang reference_bandwidth_mbps phải log WARNING tường minh (Principle VIII)."""

    @patch("backend_ai.decision.policy.topology_service.discover_transit_paths")
    def test_fallback_to_reference_bandwidth_logs_warning_and_rejects_bool(self, mock_discover):
        mock_discover.return_value = {
            "default_path_id": "UNKNOWN_DEFAULT",
            "sorted_paths": [{"path_id": "PATH_1", "capacity_mbps": 20.0}],
        }
        meta_with_ref = {
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60,
                "sla_max_delay_ms": 100.0,
                "reference_bandwidth_mbps": 250.0,
            }
        }
        with patch("backend_ai.decision.policy.topology_service.metadata", meta_with_ref):
            with self.assertLogs("backend_ai.decision.policy", level="WARNING") as cm:
                eng = AutonomousPolicyEngine()
            self.assertEqual(eng.capacity_mbps, 250.0)
            self.assertTrue(any("reference_bandwidth_mbps" in line for line in cm.output))

        meta_bool_ref = {
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60,
                "sla_max_delay_ms": 100.0,
                "reference_bandwidth_mbps": True,
            }
        }
        with patch("backend_ai.decision.policy.topology_service.metadata", meta_bool_ref):
            with self.assertRaises(ValueError):
                AutonomousPolicyEngine()


if __name__ == "__main__":
    unittest.main()
