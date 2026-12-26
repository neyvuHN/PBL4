"""
Contract & E2E Integration Tests for Dynamic Bandwidth Scaling (US1 & US2).
Tests MininetScalingAgent HTTP contract (`POST /api/links/scale`, `GET /health`),
atomic rollback on partial link failure, and end-to-end backend orchestration.
"""

import unittest
from types import SimpleNamespace

import requests

from backend_ai.adapters.sdn.scaling_executor import HttpMininetScalingExecutor
from network.scaling_agent import MininetScalingAgent


class _FakeIntf:
    def __init__(self, name: str, bw: float, delay: str = "10ms", max_queue_size: int = 100, fail_on_rate: float = -1.0):
        self.name = name
        self.params = {"bw": bw, "delay": delay, "max_queue_size": max_queue_size}
        self.link = None
        self.fail_on_rate = fail_on_rate
        self.history = []

    def config(self, **kwargs):
        new_bw = float(kwargs["bw"])
        if self.fail_on_rate > 0 and abs(new_bw - self.fail_on_rate) < 1e-6:
            return {"error": f"Simulated tc failure on {self.name} for {new_bw} Mbps"}
        self.params["bw"] = new_bw
        self.history.append(dict(kwargs))
        return {}


class _FakeSwitch:
    def __init__(self, name: str):
        self.name = name
        self.intfs = {}


class _FakeNet:
    def __init__(self, fail_second_hop_rate: float = -1.0):
        s12 = _FakeSwitch("s12")
        s16 = _FakeSwitch("s16")
        s7 = _FakeSwitch("s7")

        i12_3 = _FakeIntf("s12-eth3", bw=50.0)
        i16_1 = _FakeIntf("s16-eth1", bw=50.0)
        link1 = SimpleNamespace(intf1=i12_3, intf2=i16_1)
        i12_3.link = link1
        i16_1.link = link1

        i16_3 = _FakeIntf("s16-eth3", bw=50.0, fail_on_rate=fail_second_hop_rate)
        i7_5 = _FakeIntf("s7-eth5", bw=50.0)
        link2 = SimpleNamespace(intf1=i16_3, intf2=i7_5)
        i16_3.link = link2
        i7_5.link = link2

        s12.intfs[3] = i12_3
        s16.intfs[1] = i16_1
        s16.intfs[3] = i16_3
        s7.intfs[5] = i7_5

        self.nameToNode = {"s12": s12, "s16": s16, "s7": s7}
        self.switches = [s12, s16, s7]
        self.links = [link1, link2]


class TestScalingRunnerContract(unittest.TestCase):
    """T010: Contract tests for MininetScalingAgent & HttpMininetScalingExecutor."""

    def test_01_health_and_batch_scale_success(self):
        fake_net = _FakeNet()
        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0)
        _, port = agent.start()
        try:
            sess = requests.Session()
            sess.trust_env = False
            health = sess.get(f"http://127.0.0.1:{port}/health", timeout=2.0)
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json()["status"], "ok")

            executor = HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=2.0)
            ok, err = executor.apply_link_rates(
                [
                    {"src": "12", "src_port": 3, "dst": "16", "dst_port": 1, "rate_mbps": 120.0},
                    {"src": "16", "src_port": 3, "dst": "7", "dst_port": 5, "rate_mbps": 120.0},
                ],
                reason="SCALE_UP path 16",
            )
            self.assertTrue(ok, f"Expected success, got error: {err}")
            self.assertIsNone(err)
            self.assertEqual(fake_net.nameToNode["s12"].intfs[3].params["bw"], 120.0)
            self.assertEqual(fake_net.nameToNode["s16"].intfs[1].params["bw"], 120.0)
            self.assertEqual(fake_net.nameToNode["s16"].intfs[3].params["bw"], 120.0)
            self.assertEqual(fake_net.nameToNode["s7"].intfs[5].params["bw"], 120.0)
        finally:
            agent.stop()

    def test_02_atomic_rollback_on_partial_failure_and_invalid_inputs(self):
        fake_net = _FakeNet(fail_second_hop_rate=120.0)
        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0)
        _, port = agent.start()
        try:
            executor = HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=2.0)
            ok, err = executor.apply_link_rates(
                [
                    {"src": "12", "src_port": 3, "dst": "16", "dst_port": 1, "rate_mbps": 120.0},
                    {"src": "16", "src_port": 3, "dst": "7", "dst_port": 5, "rate_mbps": 120.0},
                ],
                reason="SCALE_UP partial fail",
            )
            self.assertFalse(ok)
            self.assertIsNotNone(err)
            # First link must have been rolled back to 50.0 Mbps
            self.assertEqual(fake_net.nameToNode["s12"].intfs[3].params["bw"], 50.0)
            self.assertEqual(fake_net.nameToNode["s16"].intfs[1].params["bw"], 50.0)

            # Invalid rate <= 0 and missing endpoint must fail fast
            ok_bad_rate, err_rate = executor.apply_link_rates(
                [{"src": "12", "src_port": 3, "dst": "16", "dst_port": 1, "rate_mbps": -5.0}]
            )
            self.assertFalse(ok_bad_rate)
            self.assertIn("rate_mbps", err_rate)

            ok_bad_port, err_port = executor.apply_link_rates(
                [{"src": "12", "src_port": 99, "dst": "16", "dst_port": 1, "rate_mbps": 100.0}]
            )
            self.assertFalse(ok_bad_port)
            self.assertIn("99", err_port)
        finally:
            agent.stop()

    def test_03_unreachable_runner_fails_explicitly(self):
        executor = HttpMininetScalingExecutor(control_url="http://127.0.0.1:1", timeout_sec=0.3)
        ok, err = executor.apply_link_rates(
            [{"src": "12", "src_port": 3, "dst": "16", "dst_port": 1, "rate_mbps": 100.0}]
        )
        self.assertFalse(ok)
        self.assertIsNotNone(err)

    def test_04_end_to_end_scale_up_and_scale_down_orchestration(self):
        import asyncio
        from unittest.mock import patch
        from backend_ai.api import routes
        from backend_ai.decision.policy import policy_engine
        from backend_ai.services.topology_service import topology_service
        from network.dpid_utils import _PORT_CAPACITY_MAP, reset_link_port_capacities

        # Build fake net matching all 4 WAN links of switch 16 in topology_metadata.json
        fake_net = _FakeNet()
        s14 = _FakeSwitch("s14")
        s8 = _FakeSwitch("s8")
        s16 = fake_net.nameToNode["s16"]
        i14_3 = _FakeIntf("s14-eth3", bw=50.0)
        i16_2 = _FakeIntf("s16-eth2", bw=50.0)
        lk14 = SimpleNamespace(intf1=i14_3, intf2=i16_2)
        i14_3.link = lk14
        i16_2.link = lk14
        s14.intfs[3] = i14_3
        s16.intfs[2] = i16_2

        i16_4 = _FakeIntf("s16-eth4", bw=50.0)
        i8_5 = _FakeIntf("s8-eth5", bw=50.0)
        lk8 = SimpleNamespace(intf1=i16_4, intf2=i8_5)
        i16_4.link = lk8
        i8_5.link = lk8
        s16.intfs[4] = i16_4
        s8.intfs[5] = i8_5
        fake_net.nameToNode["s14"] = s14
        fake_net.nameToNode["s8"] = s8

        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0)
        _, port = agent.start()
        executor = HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=2.0)

        policy_engine.reset_state()
        topology_service.clear_scaled_link_capacities()
        reset_link_port_capacities()
        routes.set_scaling_executor_instance(executor)

        prev_mode = routes.system_state.get("mode")
        prev_active = routes.system_state.get("active_path_id")
        prev_bw = routes.system_state.get("current_bandwidth")
        try:
            routes.system_state["mode"] = "AUTO_AI"
            routes.system_state["active_path_id"] = "15"  # Steered on path 15 before surge
            routes.system_state["routing_state"] = "STEERED"
            routes.system_state["current_bandwidth"] = 115.0

            with patch.object(routes.predictor_instance, "predict", return_value=115.0), \
                 patch.object(routes, "apply_path_steering", return_value=True) as mock_steer:
                asyncio.run(routes.on_telemetry_cycle({}))

            snap = policy_engine.get_scaling_state_snapshot()
            self.assertTrue(snap["is_scaled"])
            self.assertEqual(snap["scaled_path_id"], "16")
            self.assertEqual(snap["effective_capacity_mbps"], 150.0)
            self.assertEqual(fake_net.nameToNode["s12"].intfs[3].params["bw"], 150.0)
            self.assertEqual(fake_net.nameToNode["s16"].intfs[3].params["bw"], 150.0)
            self.assertEqual(_PORT_CAPACITY_MAP["12_3"], 150.0)
            # Path 15 -> restored onto scaled path 16 (default_path_id)
            mock_steer.assert_called()

            # Simulate 31s below 60% of 50M (< 30M) -> triggers SCALE_DOWN back to 50.0M
            routes.system_state["current_bandwidth"] = 15.0
            with patch.object(routes.predictor_instance, "predict", return_value=15.0), \
                 patch("backend_ai.decision.policy.time.monotonic", return_value=1000.0):
                asyncio.run(routes.on_telemetry_cycle({}))
            self.assertTrue(policy_engine.get_scaling_state_snapshot(now_monotonic=1000.0)["is_scaled"])

            with patch.object(routes.predictor_instance, "predict", return_value=15.0), \
                 patch("backend_ai.decision.policy.time.monotonic", return_value=1031.0):
                asyncio.run(routes.on_telemetry_cycle({}))

            snap_after = policy_engine.get_scaling_state_snapshot()
            self.assertFalse(snap_after["is_scaled"])
            self.assertEqual(snap_after["last_scaling_action"], "SCALE_DOWN")
            self.assertEqual(fake_net.nameToNode["s12"].intfs[3].params["bw"], 50.0)
            self.assertEqual(_PORT_CAPACITY_MAP["12_3"], 50.0)
        finally:
            routes.system_state["mode"] = prev_mode
            routes.system_state["active_path_id"] = prev_active
            routes.system_state["current_bandwidth"] = prev_bw
            routes.set_scaling_executor_instance(None)
            policy_engine.reset_state()
            topology_service.clear_scaled_link_capacities()
            reset_link_port_capacities()
            agent.stop()

    def test_05_auto_ai_scales_up_when_steered_path15_and_default_path16_both_saturated(self):
        """Tái hiện lỗi thực tế Kịch bản 3 Case 3: đang STEERED WAN1 (19.9M) + WAN2 (46.7M) phải tự SCALE_UP WAN2."""
        import asyncio
        from unittest.mock import patch
        from backend_ai.api import routes
        from backend_ai.decision.policy import policy_engine
        from backend_ai.services.topology_service import topology_service
        from network.dpid_utils import reset_link_port_capacities

        fake_net = _FakeNet()
        s14 = _FakeSwitch("s14")
        s8 = _FakeSwitch("s8")
        s16 = fake_net.nameToNode["s16"]
        i14_3 = _FakeIntf("s14-eth3", bw=50.0)
        i16_2 = _FakeIntf("s16-eth2", bw=50.0)
        lk14 = SimpleNamespace(intf1=i14_3, intf2=i16_2)
        i14_3.link = lk14
        i16_2.link = lk14
        s14.intfs[3] = i14_3
        s16.intfs[2] = i16_2

        i16_4 = _FakeIntf("s16-eth4", bw=50.0)
        i8_5 = _FakeIntf("s8-eth5", bw=50.0)
        lk8 = SimpleNamespace(intf1=i16_4, intf2=i8_5)
        i16_4.link = lk8
        i8_5.link = lk8
        s16.intfs[4] = i16_4
        s8.intfs[5] = i8_5
        fake_net.nameToNode["s14"] = s14
        fake_net.nameToNode["s8"] = s8

        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0)
        _, port = agent.start()
        executor = HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=2.0)

        policy_engine.reset_state()
        topology_service.clear_scaled_link_capacities()
        reset_link_port_capacities()
        routes.set_scaling_executor_instance(executor)

        prev_mode = routes.system_state.get("mode")
        prev_active = routes.system_state.get("active_path_id")
        prev_routing = routes.system_state.get("routing_state")
        prev_bw = routes.system_state.get("current_bandwidth")
        prev_match = routes.system_state.get("steered_match")
        try:
            routes.system_state["mode"] = "AUTO_AI"
            routes.system_state["active_path_id"] = "15"
            routes.system_state["routing_state"] = "STEERED"
            routes.system_state["steered_match"] = {"ipv4_src": "10.0.5.30", "ipv4_dst": "10.0.4.13"}
            routes.system_state["current_bandwidth"] = 19.9

            def _mock_path_bw(path_links=None):
                keys = set(path_links or [])
                if any(k.endswith("-15") or k.startswith("15-") for k in keys):
                    return 19.9
                if any(k.endswith("-16") or k.startswith("16-") for k in keys):
                    return 46.7
                return 0.0

            with patch.object(routes.telemetry_service.monitor, "calculate_path_bandwidth", side_effect=_mock_path_bw), \
                 patch.object(routes.predictor_instance, "predict", return_value=20.0), \
                 patch.object(routes, "apply_path_steering", return_value=True) as mock_steer:
                asyncio.run(routes.on_telemetry_cycle({}))

            snap = policy_engine.get_scaling_state_snapshot()
            self.assertTrue(snap["is_scaled"])
            self.assertEqual(snap["scaled_path_id"], "16")
            self.assertEqual(snap["effective_capacity_mbps"], 100.0)
            self.assertEqual(fake_net.nameToNode["s12"].intfs[3].params["bw"], 100.0)
            mock_steer.assert_called_once()
        finally:
            routes.system_state["mode"] = prev_mode
            routes.system_state["active_path_id"] = prev_active
            routes.system_state["routing_state"] = prev_routing
            routes.system_state["steered_match"] = prev_match
            routes.system_state["current_bandwidth"] = prev_bw
            routes.set_scaling_executor_instance(None)
            policy_engine.reset_state()
            topology_service.clear_scaled_link_capacities()
            reset_link_port_capacities()
            agent.stop()

    def test_06_multi_wan_cascading_wan2_150_then_steer_wan1_then_scale_wan1(self):
        """E2E Kịch bản 3 mới: WAN2 150M nghẽn lại -> REROUTE sang WAN1 -> WAN1 nghẽn -> SCALE_UP WAN1 giữ nguyên phân tách."""
        import asyncio
        from unittest.mock import patch
        from backend_ai.api import routes
        from backend_ai.decision.policy import policy_engine
        from backend_ai.services.topology_service import topology_service
        from network.dpid_utils import _PORT_CAPACITY_MAP, reset_link_port_capacities

        fake_net = _FakeNet()
        s12 = fake_net.nameToNode["s12"]
        s16 = fake_net.nameToNode["s16"]
        s7 = fake_net.nameToNode["s7"]
        s14 = _FakeSwitch("s14")
        s8 = _FakeSwitch("s8")
        s15 = _FakeSwitch("s15")

        def _connect(sa, pa, sb, pb, bw):
            ia = _FakeIntf(f"{sa.name}-eth{pa}", bw=bw)
            ib = _FakeIntf(f"{sb.name}-eth{pb}", bw=bw)
            lk = SimpleNamespace(intf1=ia, intf2=ib)
            ia.link = lk
            ib.link = lk
            sa.intfs[pa] = ia
            sb.intfs[pb] = ib

        _connect(s14, 3, s16, 2, 50.0)
        _connect(s16, 4, s8, 5, 50.0)
        _connect(s12, 2, s15, 1, 20.0)
        _connect(s14, 2, s15, 2, 20.0)
        _connect(s15, 3, s7, 4, 20.0)
        _connect(s15, 4, s8, 4, 20.0)
        fake_net.nameToNode["s14"] = s14
        fake_net.nameToNode["s8"] = s8
        fake_net.nameToNode["s15"] = s15

        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0)
        _, port = agent.start()
        executor = HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=2.0)

        policy_engine.reset_state()
        topology_service.clear_scaled_link_capacities()
        reset_link_port_capacities()
        routes.set_scaling_executor_instance(executor)

        prev_mode = routes.system_state.get("mode")
        prev_active = routes.system_state.get("active_path_id")
        prev_routing = routes.system_state.get("routing_state")
        prev_bw = routes.system_state.get("current_bandwidth")
        prev_match = routes.system_state.get("steered_match")
        prev_flows = list(routes.system_state.get("top_flows") or [])
        try:
            routes.system_state["mode"] = "AUTO_AI"
            routes.system_state["active_path_id"] = "16"
            routes.system_state["routing_state"] = "DEFAULT"
            routes.system_state["steered_match"] = None
            routes.system_state["top_flows"] = [
                {
                    "src_ip": "10.0.5.30",
                    "dst_ip": "10.0.4.13",
                    "protocol": "UDP",
                    "dst_port": 5201,
                    "bandwidth_mbps": 50.0,
                }
            ]

            # Chu kỳ 1: Tổng 115 Mbps -> SCALE_UP WAN2 trực tiếp lên 150M
            routes.system_state["current_bandwidth"] = 115.0
            with patch.object(routes.telemetry_service.monitor, "calculate_path_bandwidth", return_value=50.0), \
                 patch.object(routes.predictor_instance, "predict", return_value=115.0), \
                 patch.object(routes, "apply_path_steering", return_value=True):
                asyncio.run(routes.on_telemetry_cycle({}))

            self.assertEqual(policy_engine.get_scaling_state_snapshot()["scaled_path_id"], "16")
            self.assertEqual(policy_engine.get_scaling_state_snapshot()["effective_capacity_mbps"], 150.0)

            # Chu kỳ 2: WAN2 (150M) nghẽn lại (150M) trong khi WAN1 rảnh 0M -> REROUTE 50M sang WAN1
            routes.system_state["current_bandwidth"] = 150.0

            def _mock_overflow_bw(path_links=None):
                keys = set(path_links or [])
                if any("16" in k.split("-") for k in keys):
                    return 150.0
                return 0.0

            with patch.object(routes.telemetry_service.monitor, "calculate_path_bandwidth", side_effect=_mock_overflow_bw), \
                 patch.object(routes.predictor_instance, "predict", return_value=150.0), \
                 patch.object(routes, "apply_path_steering", return_value=True) as mock_steer:
                asyncio.run(routes.on_telemetry_cycle({}))

            mock_steer.assert_called_once()
            self.assertEqual(routes.system_state["active_path_id"], "15")
            self.assertEqual(routes.system_state["routing_state"], "STEERED")

            # Chu kỳ 3: Sau khi steer, WAN1 bị nghẽn 20M/20M còn WAN2 ở 110M/150M -> SCALE_UP tiếp WAN1 (giữ nguyên WAN2 150M)
            routes.system_state["current_bandwidth"] = 20.0

            def _mock_split_bw(path_links=None):
                keys = set(path_links or [])
                if any("15" in k.split("-") for k in keys):
                    return 20.0
                if any("16" in k.split("-") for k in keys):
                    return 110.0
                return 0.0

            with patch.object(routes.telemetry_service.monitor, "calculate_path_bandwidth", side_effect=_mock_split_bw), \
                 patch.object(routes.predictor_instance, "predict", return_value=20.0), \
                 patch.object(routes, "apply_path_steering", return_value=True) as mock_steer2:
                asyncio.run(routes.on_telemetry_cycle({}))

            mock_steer2.assert_not_called()
            snap_multi = policy_engine.get_scaling_state_snapshot()
            self.assertTrue(snap_multi["is_scaled"])
            by_id = {p["path_id"]: p["effective_capacity_mbps"] for p in snap_multi["scaled_paths"]}
            self.assertEqual(by_id, {"16": 150.0, "15": 50.0})
            self.assertEqual(_PORT_CAPACITY_MAP["12_3"], 150.0)
            self.assertEqual(_PORT_CAPACITY_MAP["12_2"], 50.0)
        finally:
            routes.system_state["mode"] = prev_mode
            routes.system_state["active_path_id"] = prev_active
            routes.system_state["routing_state"] = prev_routing
            routes.system_state["steered_match"] = prev_match
            routes.system_state["current_bandwidth"] = prev_bw
            routes.system_state["top_flows"] = prev_flows
            routes.set_scaling_executor_instance(None)
            policy_engine.reset_state()
            topology_service.clear_scaled_link_capacities()
            reset_link_port_capacities()
            agent.stop()


if __name__ == "__main__":
    unittest.main()
