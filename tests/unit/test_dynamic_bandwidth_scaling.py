"""
Unit Tests for Dynamic Bandwidth Scaling (`002-dynamic-bandwidth-scaling`).
Covers US1 (aggregate trigger, deduplicated shared bottleneck, cost selection, tier cap,
immediate escalation, non-crash on empty/down_links) and metadata validator checks.
"""

import unittest

from backend_ai.decision.policy import AutonomousPolicyEngine, ScalingPolicyConfig
from backend_ai.utils.topology_validator import validate_topology_metadata


def _make_path(path_id: str, cap: float, delay: float, nodes=None):
    return {
        "path_id": path_id,
        "label": f"Path {path_id}",
        "capacity_mbps": cap,
        "base_delay_ms": delay,
        "ospf_cost": round(1000.0 / cap + delay, 2),
        "path_nodes": nodes or ["11", "12", path_id, "7", "9"],
    }


def _make_link(pair_key: str, src: str, src_port: int, dst: str, dst_port: int, base_bw: float, tiers=None, cost=None):
    return {
        "pair_key": pair_key,
        "src": src,
        "src_port": src_port,
        "dst": dst,
        "dst_port": dst_port,
        "baseline_capacity_mbps": base_bw,
        "effective_capacity_mbps": base_bw,
        "scaling_tiers_mbps": tiers,
        "scaling_cost_per_mbps": cost,
    }


class TestDynamicBandwidthScalingUnit(unittest.TestCase):
    """T011: Unit tests for User Story 1 scale-up, cost selection, and validation."""

    def setUp(self):
        self.engine = AutonomousPolicyEngine(
            capacity_mbps=50.0,
            surge_threshold_ratio=0.85,
            restore_ratio=0.60,
        )
        self.candidates = [
            _make_path("16", 50.0, 10.0, ["11", "12", "16", "7", "9"]),
            _make_path("15", 20.0, 20.0, ["11", "12", "15", "7", "9"]),
            _make_path("17", 10.0, 30.0, ["11", "12", "17", "7", "9"]),
        ]
        self.constituents_map = {
            "16": [
                _make_link("11-12", "11", 4, "12", 1, 1000.0, None, None),
                _make_link("12-16", "12", 3, "16", 1, 50.0, [100.0, 120.0, 150.0], 1.0),
                _make_link("7-16", "16", 3, "7", 5, 50.0, [100.0, 120.0, 150.0], 1.0),
                _make_link("7-9", "7", 1, "9", 1, 1000.0, None, None),
            ],
            "15": [
                _make_link("11-12", "11", 4, "12", 1, 1000.0, None, None),
                _make_link("12-15", "12", 2, "15", 1, 20.0, [50.0, 100.0, 150.0], 2.5),
                _make_link("7-15", "15", 3, "7", 4, 20.0, [50.0, 100.0, 150.0], 2.5),
                _make_link("7-9", "7", 1, "9", 1, 1000.0, None, None),
            ],
            "17": [
                _make_link("11-12", "11", 4, "12", 1, 1000.0, None, None),
                _make_link("12-17", "12", 4, "17", 1, 10.0, [20.0, 50.0, 100.0], 5.0),
                _make_link("7-17", "17", 3, "7", 6, 10.0, [20.0, 50.0, 100.0], 5.0),
                _make_link("7-9", "7", 1, "9", 1, 1000.0, None, None),
            ],
        }

    def test_01_scaling_policy_config_fail_fast(self):
        with self.assertRaises(KeyError):
            ScalingPolicyConfig.from_metadata({"congestion_ratio": 0.85, "restore_ratio": 0.6}, 0.85)
        with self.assertRaises(ValueError):
            ScalingPolicyConfig.from_metadata(
                {"safety_margin_ratio": 1.5, "scale_down_ratio": 0.6, "scale_down_hold_sec": 30.0}, 0.85
            )
        with self.assertRaises(ValueError):
            ScalingPolicyConfig.from_metadata(
                {"safety_margin_ratio": 0.2, "scale_down_ratio": 0.9, "scale_down_hold_sec": 30.0}, 0.85
            )
        with self.assertRaises(ValueError):
            ScalingPolicyConfig.from_metadata(
                {"safety_margin_ratio": 0.2, "scale_down_ratio": 0.6, "scale_down_hold_sec": 0.0}, 0.85
            )

    def test_02_topology_validator_rejects_invalid_scaling_link_specs(self):
        base_topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "label": "S1", "sublabel": "S1", "type": "switch", "tier": 1, "is_critical": False, "zone": "Z"},
                "2": {"dpid": "0000000000000002", "label": "S2", "sublabel": "S2", "type": "switch", "tier": 2, "is_critical": False, "zone": "Z"},
                "h1": {"ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "50M", "label": "H1", "sublabel": "H1", "type": "host", "zone": "Z", "attached_switch": "1", "attached_port": 1},
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "50M", "delay": "1ms", "max_queue_size": 100},
                {"src": "1", "src_port": 2, "dst": "2", "dst_port": 1, "capacity": "50M", "delay": "5ms", "max_queue_size": 100, "scaling_tiers_mbps": [40.0, 100.0], "scaling_cost_per_mbps": 1.0},
            ],
            "zones": {"Z": {"display_name": "Z", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60,
                "safety_margin_ratio": 0.20,
                "scale_down_ratio": 0.60,
                "scale_down_hold_sec": 30.0,
            },
        }
        ok, errs = validate_topology_metadata(base_topo)
        self.assertFalse(ok)
        self.assertTrue(any("capacity gốc" in e for e in errs))

        # Non-ascending tiers and missing cost must fail
        base_topo["links"][1]["scaling_tiers_mbps"] = [120.0, 100.0]
        del base_topo["links"][1]["scaling_cost_per_mbps"]
        ok2, errs2 = validate_topology_metadata(base_topo)
        self.assertFalse(ok2)
        self.assertTrue(any("scaling_cost_per_mbps" in e for e in errs2))
        self.assertTrue(any("không tăng dần" in e for e in errs2))

    def test_03_sub_aggregate_overload_does_not_scale_and_deduplicates_shared_bottleneck(self):
        # Disjoint aggregate safe capacity = (50 + 20 + 10) * 0.85 = 68.0 Mbps -> 55 Mbps must NOT scale
        action, meta = self.engine.evaluate_scaling(
            current_bw=55.0,
            predicted_bw=55.0,
            candidate_paths=self.candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
        )
        self.assertEqual(action, "NONE")

        # Shared bottleneck deduplication (I1): two paths sharing the exact same 50M bottleneck link -> safe cap is 42.5, NOT 85.0
        shared_candidates = [
            _make_path("p1", 50.0, 10.0, ["1", "2", "3"]),
            _make_path("p2", 50.0, 15.0, ["1", "2", "4", "3"]),
        ]
        shared_constituents = {
            "p1": [_make_link("1-2", "1", 2, "2", 1, 50.0, [100.0, 120.0], 1.0)],
            "p2": [_make_link("1-2", "1", 2, "2", 1, 50.0, [100.0, 120.0], 1.0)],
        }
        action_shared, meta_shared = self.engine.evaluate_scaling(
            current_bw=60.0,
            predicted_bw=60.0,
            candidate_paths=shared_candidates,
            constituent_links_by_path=shared_constituents,
            default_path_id="p1",
        )
        self.assertEqual(action_shared, "SCALE_UP")
        self.assertEqual(meta_shared["target_tier_mbps"], 100.0)

    def test_04_aggregate_saturation_selects_min_cost_path_and_upgrades_only_bottleneck_links(self):
        # 90 Mbps > 68.0 aggregate safe -> required = 90 * 1.20 = 108.0 -> tier = 120.0 Mbps on path 16
        action, meta = self.engine.evaluate_scaling(
            current_bw=90.0,
            predicted_bw=85.0,
            candidate_paths=self.candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
        )
        self.assertEqual(action, "SCALE_UP")
        self.assertEqual(meta["target_path_id"], "16")
        self.assertEqual(meta["target_tier_mbps"], 120.0)
        # Only 12-16 and 7-16 (< 120M) are scaled; 11-12 and 7-9 (1000M) MUST remain untouched
        pair_keys = {lk["pair_key"] for lk in meta["target_links"]}
        self.assertEqual(pair_keys, {"12-16", "7-16"})

    def test_05_tier_cap_and_immediate_upward_escalation(self):
        # Apply scaled state at 100.0 Mbps first
        self.engine.confirm_scale_up(
            scaled_path_id="16",
            baseline_capacity_mbps=50.0,
            effective_capacity_mbps=100.0,
            scaled_links=self.constituents_map["16"][1:3],
            reason="Initial 100M",
        )
        # Escalate immediately on next cycle when demand (95 Mbps) > 100 * 0.85 = 85 Mbps
        # Required = 95 * 1.20 = 114.0 -> 120.0 Mbps
        action_esc, meta_esc = self.engine.evaluate_scaling(
            current_bw=95.0,
            predicted_bw=95.0,
            candidate_paths=[_make_path("16", 100.0, 10.0), self.candidates[1], self.candidates[2]],
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
        )
        self.assertEqual(action_esc, "SCALE_UP")
        self.assertEqual(meta_esc["target_tier_mbps"], 120.0)

        # Demand exceeding max configured tier (200 * 1.20 = 240 > 150) caps cleanly at 150.0 Mbps
        action_cap, meta_cap = self.engine.evaluate_scaling(
            current_bw=200.0,
            predicted_bw=200.0,
            candidate_paths=[_make_path("16", 120.0, 10.0), self.candidates[1], self.candidates[2]],
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
        )
        self.assertEqual(action_cap, "SCALE_UP")
        self.assertEqual(meta_cap["target_tier_mbps"], 150.0)

    def test_06_empty_candidates_or_down_links_do_not_crash(self):
        action, meta = self.engine.evaluate_scaling(
            current_bw=120.0,
            predicted_bw=120.0,
            candidate_paths=[],
            constituent_links_by_path={},
            default_path_id="",
        )
        self.assertEqual(action, "NONE")
        self.assertIn("target_path_id", meta)

    def test_07_scale_down_30s_monotonic_hysteresis_idle_and_spike_reset(self):
        self.engine.confirm_scale_up(
            scaled_path_id="16",
            baseline_capacity_mbps=50.0,
            effective_capacity_mbps=120.0,
            scaled_links=self.constituents_map["16"][1:3],
            reason="Scaled to 120M",
        )
        scaled_candidates = [_make_path("16", 120.0, 10.0), self.candidates[1], self.candidates[2]]

        # t=100.0: below 60% of baseline (30.0 Mbps) starts monotonic timer
        act1, _ = self.engine.evaluate_scaling(
            current_bw=20.0,
            predicted_bw=25.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            now_monotonic=100.0,
        )
        self.assertEqual(act1, "NONE")
        self.assertEqual(self.engine.get_scaling_state_snapshot(now_monotonic=115.0)["scale_down_elapsed_sec"], 15.0)

        # t=120.0: < 30s elapsed -> must NOT revert yet
        act2, _ = self.engine.evaluate_scaling(
            current_bw=10.0,
            predicted_bw=15.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            now_monotonic=120.0,
        )
        self.assertEqual(act2, "NONE")

        # t=125.0: spike predicted_bw == 30.0 (>= 60% baseline) -> resets timer immediately
        act_spike, _ = self.engine.evaluate_scaling(
            current_bw=10.0,
            predicted_bw=30.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            now_monotonic=125.0,
        )
        self.assertEqual(act_spike, "NONE")
        self.assertEqual(self.engine.get_scaling_state_snapshot(now_monotonic=126.0)["scale_down_elapsed_sec"], 0.0)

        # t=200.0 -> t=230.0: completely IDLE (current_bw=0.0) for 30.0s -> triggers SCALE_DOWN back to 50.0M
        self.engine.evaluate_scaling(
            current_bw=0.0,
            predicted_bw=0.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            now_monotonic=200.0,
        )
        act_down, meta_down = self.engine.evaluate_scaling(
            current_bw=0.0,
            predicted_bw=0.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            now_monotonic=230.0,
        )
        self.assertEqual(act_down, "SCALE_DOWN")
        self.assertEqual(meta_down["target_path_id"], "16")
        self.assertEqual(meta_down["target_tier_mbps"], 50.0)
        self.assertEqual({lk["rate_mbps"] for lk in meta_down["target_links"]}, {50.0})

        # Executor failure preserves scaled state and records explicit error
        self.engine.record_scaling_error("Runner timeout")
        snap_err = self.engine.get_scaling_state_snapshot(now_monotonic=231.0)
        self.assertTrue(snap_err["is_scaled"])
        self.assertEqual(snap_err["last_scaling_action"], "ERROR")
        self.assertIn("Runner timeout", snap_err["last_scaling_error"])

    def test_08_non_auto_ai_mode_pauses_scaling_and_resumes_30s_hold_on_re_enable(self):
        self.engine.confirm_scale_up(
            scaled_path_id="16",
            baseline_capacity_mbps=50.0,
            effective_capacity_mbps=120.0,
            scaled_links=self.constituents_map["16"][1:3],
            reason="Scaled 120M",
        )
        scaled_candidates = [_make_path("16", 120.0, 10.0), self.candidates[1], self.candidates[2]]

        # Start cooldown in AUTO_AI at t=100.0
        self.engine.evaluate_scaling(
            current_bw=10.0,
            predicted_bw=10.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            mode="AUTO_AI",
            now_monotonic=100.0,
        )
        self.assertEqual(self.engine.get_scaling_state_snapshot(now_monotonic=115.0)["scale_down_elapsed_sec"], 15.0)

        # Switch to MANUAL: pauses both SCALE_UP and SCALE_DOWN, resets timer, preserves 120.0M
        act_man_low, _ = self.engine.evaluate_scaling(
            current_bw=5.0,
            predicted_bw=5.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            mode="MANUAL",
            now_monotonic=150.0,
        )
        self.assertEqual(act_man_low, "NONE")
        snap_man = self.engine.get_scaling_state_snapshot(now_monotonic=151.0)
        self.assertTrue(snap_man["is_scaled"])
        self.assertEqual(snap_man["effective_capacity_mbps"], 120.0)
        self.assertEqual(snap_man["scale_down_elapsed_sec"], 0.0)

        act_man_high, _ = self.engine.evaluate_scaling(
            current_bw=180.0,
            predicted_bw=180.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            mode="MANUAL",
            now_monotonic=160.0,
        )
        self.assertEqual(act_man_high, "NONE")

        # Re-enable AUTO_AI: requires fresh 30.0s window (200 -> 230s)
        act_re1, _ = self.engine.evaluate_scaling(
            current_bw=10.0,
            predicted_bw=10.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            mode="AUTO_AI",
            now_monotonic=200.0,
        )
        self.assertEqual(act_re1, "NONE")
        act_re2, _ = self.engine.evaluate_scaling(
            current_bw=10.0,
            predicted_bw=10.0,
            candidate_paths=scaled_candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            mode="AUTO_AI",
            now_monotonic=230.0,
        )
        self.assertEqual(act_re2, "SCALE_DOWN")

    def test_09_arbitrary_topology_zero_code_migration_and_telemetry_sync(self):
        import json
        import tempfile
        from backend_ai.services.topology_service import TopologyService
        from backend_ai.services.telemetry_service import TelemetryService
        from backend_ai.schemas import NetworkStatusResponse

        arbitrary_topo = {
            "version": "1.0.0",
            "policy_thresholds": {
                "congestion_ratio": 0.80,
                "restore_ratio": 0.50,
                "safety_margin_ratio": 0.20,
                "scale_down_ratio": 0.50,
                "scale_down_hold_sec": 30.0,
                "sla_max_delay_ms": 100.0,
            },
            "zones": {
                "EDGE": {"display_name": "Edge", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"},
                "FABRIC": {"display_name": "Fabric", "order": 2, "color_theme": "amber", "color_hex": "#f59e0b"},
            },
            "devices": {
                "leaf_a": {"dpid": "00000000000000a1", "label": "Leaf A", "sublabel": "A", "type": "leaf", "tier": 1, "is_critical": False, "zone": "EDGE"},
                "leaf_b": {"dpid": "00000000000000b1", "label": "Leaf B", "sublabel": "B", "type": "leaf", "tier": 1, "is_critical": False, "zone": "EDGE"},
                "spine_alpha": {"dpid": "00000000000000c1", "label": "Spine Alpha", "sublabel": "SA", "type": "spine", "tier": 2, "is_critical": False, "zone": "FABRIC"},
                "spine_beta": {"dpid": "00000000000000c2", "label": "Spine Beta", "sublabel": "SB", "type": "spine", "tier": 2, "is_critical": False, "zone": "FABRIC"},
                "srv_1": {"ip": "10.10.1.1/24", "mac": "00:00:00:00:10:01", "bandwidth": "100M", "label": "Srv 1", "sublabel": "S1", "type": "server", "zone": "EDGE", "attached_switch": "leaf_a", "attached_port": 1},
                "srv_2": {"ip": "10.10.2.1/24", "mac": "00:00:00:00:20:01", "bandwidth": "100M", "label": "Srv 2", "sublabel": "S2", "type": "server", "zone": "EDGE", "attached_switch": "leaf_b", "attached_port": 1},
            },
            "links": [
                {"src": "leaf_a", "src_port": 1, "dst": "srv_1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 100},
                {"src": "leaf_b", "src_port": 1, "dst": "srv_2", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 100},
                {"src": "leaf_a", "src_port": 2, "dst": "spine_alpha", "dst_port": 1, "capacity": "40M", "delay": "5ms", "max_queue_size": 100, "scaling_tiers_mbps": [80.0, 120.0], "scaling_cost_per_mbps": 1.0},
                {"src": "spine_alpha", "src_port": 2, "dst": "leaf_b", "dst_port": 2, "capacity": "40M", "delay": "5ms", "max_queue_size": 100, "scaling_tiers_mbps": [80.0, 120.0], "scaling_cost_per_mbps": 1.0},
                {"src": "leaf_a", "src_port": 3, "dst": "spine_beta", "dst_port": 1, "capacity": "40M", "delay": "8ms", "max_queue_size": 100, "scaling_tiers_mbps": [80.0, 120.0], "scaling_cost_per_mbps": 4.0},
                {"src": "spine_beta", "src_port": 2, "dst": "leaf_b", "dst_port": 3, "capacity": "40M", "delay": "8ms", "max_queue_size": 100, "scaling_tiers_mbps": [80.0, 120.0], "scaling_cost_per_mbps": 4.0},
            ],
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump(arbitrary_topo, tmp)
            tmp_path = tmp.name

        try:
            ts = TopologyService(metadata_path=tmp_path)
            disc = ts.discover_transit_paths(source_id="srv_1", target_id="srv_2")
            c_map = {str(p["path_id"]): ts.get_path_constituent_links(p) for p in disc["sorted_paths"]}
            eng = AutonomousPolicyEngine(
                capacity_mbps=40.0,
                surge_threshold_ratio=0.80,
                restore_ratio=0.50,
                policy_thresholds=arbitrary_topo["policy_thresholds"],
            )

            # Aggregate safe = (40 + 40) * 0.80 = 64.0 Mbps -> 70.0 Mbps triggers scale-up to 120.0 (70 * 1.2 = 84 -> 120) on spine_alpha (cheapest)
            act, meta = eng.evaluate_scaling(
                current_bw=70.0,
                predicted_bw=70.0,
                candidate_paths=disc["sorted_paths"],
                constituent_links_by_path=c_map,
                default_path_id=disc["default_path_id"],
            )
            self.assertEqual(act, "SCALE_UP")
            self.assertEqual(meta["target_path_id"], "193")
            self.assertEqual(meta["target_path_id"], disc["default_path_id"])
            self.assertEqual(meta["target_tier_mbps"], 120.0)

            # Apply overrides to TopologyService -> discover_transit_paths immediately reflects 120.0 Mbps
            ts.apply_scaled_link_capacities(meta["target_links"])
            disc_after = ts.discover_transit_paths(source_id="srv_1", target_id="srv_2")
            self.assertEqual(disc_after["paths"]["193"]["capacity_mbps"], 120.0)

            # TelemetryService snapshot exposes read-only scaling_state matching NetworkStatusResponse
            tel = TelemetryService()
            snap = tel.get_latest_snapshot(force_refresh=True)
            self.assertIn("scaling_state", snap)
            resp = NetworkStatusResponse(**snap)
            self.assertFalse(resp.scaling_state.is_scaled)
        finally:
            import os
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def test_10_steered_and_default_both_saturated_under_aggregate_cap_triggers_scale_up(self):
        """Khi tuyến phụ 20M và tuyến chính 50M đều nghẽn (19.9M + 46.7M = 66.6M < 68M) và 10M không chứa nổi -> phải SCALE_UP."""
        action, meta = self.engine.evaluate_scaling(
            current_bw=19.9,
            predicted_bw=20.0,
            candidate_paths=self.candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 46.7, "15": 19.9, "17": 0.0},
            active_path_id="15",
        )
        self.assertEqual(action, "SCALE_UP")
        self.assertEqual(meta["target_path_id"], "16")
        self.assertEqual(meta["target_tier_mbps"], 100.0)

    def test_11_scenario2_offloadable_peak_does_not_scale_up(self):
        """Ở Kịch bản 2 (WAN2=47M, elephant flow=14M, WAN1 rảnh 20M), vẫn bẻ sang WAN1 được nên KHÔNG SCALE_UP."""
        action, _ = self.engine.evaluate_scaling(
            current_bw=47.0,
            predicted_bw=47.0,
            candidate_paths=self.candidates,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 47.0, "15": 0.0, "17": 0.0},
            active_path_id="16",
            steered_flow_bw=14.0,
        )
        self.assertEqual(action, "NONE")

    def test_12_multi_wan_cascading_scale_up_and_reverse_cost_scale_down(self):
        """Sau khi WAN2 chạm trần 150M và bẻ sang WAN1 làm WAN1 nghẽn -> phải SCALE_UP tiếp WAN1 rồi thu hồi WAN1 trước."""
        self.engine.confirm_scale_up(
            scaled_path_id="16",
            baseline_capacity_mbps=50.0,
            effective_capacity_mbps=150.0,
            scaled_links=self.constituents_map["16"][1:3],
            reason="Scaled WAN2 to 150M",
        )
        cands_16_at_150 = [_make_path("16", 150.0, 10.0), self.candidates[1], self.candidates[2]]

        # Pha 2a: WAN2 (150M) vừa chạm ngưỡng 150M nhưng WAN1 còn 0M -> nhường REROUTE sang WAN1 trước
        act_offload, _ = self.engine.evaluate_scaling(
            current_bw=150.0,
            predicted_bw=150.0,
            candidate_paths=cands_16_at_150,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 150.0, "15": 0.0, "17": 0.0},
            active_path_id="16",
            steered_flow_bw=50.0,
        )
        self.assertEqual(act_offload, "NONE")

        # Pha 2b: Đã steer 50M sang WAN1 (kẹp 20M/20M RED), WAN2 còn 110M/150M GREEN (>= restore 90M) -> SCALE_UP WAN1
        act_w1_1, meta_w1_1 = self.engine.evaluate_scaling(
            current_bw=20.0,
            predicted_bw=20.0,
            candidate_paths=cands_16_at_150,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 110.0, "15": 20.0, "17": 0.0},
            active_path_id="15",
        )
        self.assertEqual(act_w1_1, "SCALE_UP")
        self.assertEqual(meta_w1_1["target_path_id"], "15")
        self.assertEqual(meta_w1_1["target_tier_mbps"], 50.0)

        self.engine.confirm_scale_up(
            scaled_path_id="15",
            baseline_capacity_mbps=20.0,
            effective_capacity_mbps=50.0,
            scaled_links=meta_w1_1["target_links"],
            reason="Scaled WAN1 to 50M",
        )
        cands_both = [_make_path("16", 150.0, 10.0), _make_path("15", 50.0, 20.0), self.candidates[2]]

        # Pha 2c: WAN1 ở 50M bị luồng 50M UDP lấp đầy 50M (>= 42.5M) -> nâng bậc tức thì WAN1 lên 100M
        act_w1_2, meta_w1_2 = self.engine.evaluate_scaling(
            current_bw=50.0,
            predicted_bw=50.0,
            candidate_paths=cands_both,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 110.0, "15": 50.0, "17": 0.0},
            active_path_id="15",
        )
        self.assertEqual(act_w1_2, "SCALE_UP")
        self.assertEqual(meta_w1_2["target_path_id"], "15")
        self.assertEqual(meta_w1_2["target_tier_mbps"], 100.0)

        self.engine.confirm_scale_up(
            scaled_path_id="15",
            baseline_capacity_mbps=20.0,
            effective_capacity_mbps=100.0,
            scaled_links=meta_w1_2["target_links"],
            reason="Scaled WAN1 to 100M",
        )
        snap_both = self.engine.get_scaling_state_snapshot()
        self.assertEqual({p["path_id"]: p["effective_capacity_mbps"] for p in snap_both["scaled_paths"]}, {"16": 150.0, "15": 100.0})

        # Pha 3: Hạ tải nền về 20M trên WAN2, 0M trên WAN1 đủ 30s -> thu hồi tuyến đắt (WAN1) trước, rồi mới tới WAN2
        cands_100 = [_make_path("16", 150.0, 10.0), _make_path("15", 100.0, 20.0), self.candidates[2]]
        self.engine.evaluate_scaling(
            current_bw=20.0,
            predicted_bw=20.0,
            candidate_paths=cands_100,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 20.0, "15": 0.0, "17": 0.0},
            active_path_id="16",
            now_monotonic=500.0,
        )
        act_sd1, meta_sd1 = self.engine.evaluate_scaling(
            current_bw=20.0,
            predicted_bw=20.0,
            candidate_paths=cands_100,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 20.0, "15": 0.0, "17": 0.0},
            active_path_id="16",
            now_monotonic=531.0,
        )
        self.assertEqual(act_sd1, "SCALE_DOWN")
        self.assertEqual(meta_sd1["target_path_id"], "15")
        self.engine.confirm_scale_down(path_id="15", reason="Revert WAN1")
        snap_after_w1 = self.engine.get_scaling_state_snapshot()
        self.assertTrue(snap_after_w1["is_scaled"])
        self.assertEqual(snap_after_w1["last_scaling_path_id"], "15")

        act_sd2, meta_sd2 = self.engine.evaluate_scaling(
            current_bw=20.0,
            predicted_bw=20.0,
            candidate_paths=cands_16_at_150,
            constituent_links_by_path=self.constituents_map,
            default_path_id="16",
            path_bws={"16": 20.0, "15": 0.0, "17": 0.0},
            active_path_id="16",
            now_monotonic=531.5,
        )
        self.assertEqual(act_sd2, "SCALE_DOWN")
        self.assertEqual(meta_sd2["target_path_id"], "16")
        self.engine.confirm_scale_down(path_id="16", reason="Revert WAN2")
        snap_after_w2 = self.engine.get_scaling_state_snapshot()
        self.assertFalse(snap_after_w2["is_scaled"])
        self.assertEqual(snap_after_w2["last_scaling_path_id"], "16")


if __name__ == "__main__":
    unittest.main()
