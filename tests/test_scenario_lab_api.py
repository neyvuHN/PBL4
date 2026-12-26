"""
Unit & Contract Tests for Scenario & Fault Lab (MininetScalingAgent + Backend API Routes).
Kiểm chứng quét động kịch bản scenarios/*.yaml, chạy/dừng ScenarioEngine qua HTTP,
và ngắt/nối liên kết vật lý không hardcode node/port.
"""

import asyncio
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import HTTPException

from backend_ai.adapters.sdn.scaling_executor import HttpMininetScalingExecutor
from backend_ai.api import routes
from backend_ai.schemas import LinkStatusControlRequest, ScenarioRunRequest
from backend_ai.services.scenario_service import list_scenarios, resolve_scenario_file
from network.scaling_agent import MininetScalingAgent


class _DummySwitch:
    def __init__(self, name: str):
        self.name = name
        self.intfs = {}


class _DummyNet:
    def __init__(self):
        s12 = _DummySwitch("s12")
        s16 = _DummySwitch("s16")
        i12_3 = SimpleNamespace(name="s12-eth3", params={"bw": 50.0}, link=None)
        i16_1 = SimpleNamespace(name="s16-eth1", params={"bw": 50.0}, link=None)
        link = SimpleNamespace(intf1=i12_3, intf2=i16_1)
        i12_3.link = link
        i16_1.link = link
        setattr(i12_3, "node", s12)
        setattr(i16_1, "node", s16)
        s12.intfs[3] = i12_3
        s16.intfs[1] = i16_1

        self.nameToNode = {"s12": s12, "s16": s16}
        self.switches = [s12, s16]
        self.links = [link]
        self.link_status_calls = []

    def configLinkStatus(self, node1: str, node2: str, action: str):
        self.link_status_calls.append((node1, node2, action))


class TestScenarioService(unittest.TestCase):
    def test_01_list_scenarios_discovers_yaml_dynamically(self):
        catalog = list_scenarios()
        self.assertGreaterEqual(len(catalog), 5)
        files = [item["scenario_file"] for item in catalog]
        self.assertIn("scenario_1_normal_traffic.yaml", files)
        self.assertIn("scenario_5_ai_rerouting_benchmark.yaml", files)
        for item in catalog:
            self.assertGreater(item["total_duration_sec"], 0)

    def test_02_resolve_scenario_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            resolve_scenario_file("../etc/passwd")
        with self.assertRaises(FileNotFoundError):
            resolve_scenario_file("nonexistent_scenario_xyz.yaml")


class TestMininetScenarioAndLinkContract(unittest.TestCase):
    def setUp(self):
        self.fake_net = _DummyNet()
        self.agent = MininetScalingAgent(
            self.fake_net,
            host="127.0.0.1",
            port=0,
            dry_run_scenarios=True,
        )
        _, self.port = self.agent.start()
        self.executor = HttpMininetScalingExecutor(
            control_url=f"http://127.0.0.1:{self.port}",
            timeout_sec=3.0,
        )

    def tearDown(self):
        self.agent.stop()

    def test_01_link_status_down_and_up_and_validation(self):
        ok, body, err, code = self.executor.set_link_status("12", "16", "down")
        self.assertTrue(ok, f"Expected link down success, got {err}")
        self.assertEqual(code, 200)
        self.assertEqual(body["action"], "down")
        self.assertEqual(self.fake_net.link_status_calls[-1], ("s12", "s16", "down"))

        ok_up, body_up, err_up, _ = self.executor.set_link_status("s12", "s16", "up")
        self.assertTrue(ok_up, f"Expected link up success, got {err_up}")
        self.assertEqual(body_up["action"], "up")

        # Invalid action fails fast with HTTP 400
        ok_bad, _, err_bad, bad_code = self.executor.set_link_status("s12", "s16", "bounce")
        self.assertFalse(ok_bad)
        self.assertEqual(bad_code, 400)
        self.assertIn("không hợp lệ", err_bad)

    def test_02_scenario_start_status_and_stop_lifecycle(self):
        ok0, st0, _, _ = self.executor.get_scenario_status()
        self.assertTrue(ok0)
        self.assertFalse(st0["running"])
        self.assertEqual(st0["state"], "IDLE")

        ok_start, body_start, err_start, _ = self.executor.start_scenario(
            "scenario_1_normal_traffic.yaml",
            seed=99,
        )
        self.assertTrue(ok_start, f"Expected start success, got {err_start}")
        self.assertEqual(body_start["status"]["scenario_file"], "scenario_1_normal_traffic.yaml")
        self.assertEqual(body_start["status"]["seed"], 99)

        # Brief wait for background thread to run t=0
        time.sleep(0.15)
        ok_mid, st_mid, _, _ = self.executor.get_scenario_status()
        self.assertTrue(ok_mid)
        self.assertTrue(st_mid["running"])
        self.assertEqual(st_mid["state"], "RUNNING")

        ok_stop, body_stop, err_stop, _ = self.executor.stop_scenario()
        self.assertTrue(ok_stop, f"Expected stop success, got {err_stop}")
        self.assertFalse(body_stop["status"]["running"])
        self.assertEqual(body_stop["status"]["state"], "STOPPED")


class TestBackendScenarioApiRoutes(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        routes.set_scaling_executor_instance(None)

    async def test_01_catalog_reports_offline_runner_without_mocking_status(self):
        offline_exec = HttpMininetScalingExecutor(control_url="http://127.0.0.1:1", timeout_sec=0.2)
        routes.set_scaling_executor_instance(offline_exec)

        res = await routes.get_scenarios_catalog()
        self.assertFalse(res["runner_connected"])
        self.assertIsNone(res["runtime_status"])
        self.assertTrue(len(res["runner_error"]) > 0)
        self.assertGreaterEqual(len(res["scenarios"]), 5)

        with self.assertRaises(HTTPException) as ctx:
            await routes.run_scenario_on_mininet(
                ScenarioRunRequest(scenario_file="scenario_1_normal_traffic.yaml")
            )
        self.assertEqual(ctx.exception.status_code, 503)

    async def test_02_backend_routes_proxy_to_live_mininet_agent(self):
        fake_net = _DummyNet()
        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0, dry_run_scenarios=True)
        _, port = agent.start()
        try:
            routes.set_scaling_executor_instance(
                HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=6.0)
            )
            cat = await routes.get_scenarios_catalog()
            self.assertTrue(cat["runner_connected"])
            self.assertEqual(cat["runtime_status"]["state"], "IDLE")

            started = await routes.run_scenario_on_mininet(
                ScenarioRunRequest(scenario_file="scenario_4_link_failure.yaml", seed=77)
            )
            self.assertTrue(started["success"])
            self.assertEqual(started["status"]["seed"], 77)

            stopped = await routes.stop_scenario_on_mininet()
            self.assertTrue(stopped["success"])
            self.assertFalse(stopped["status"]["running"])

            link_res = await routes.control_mininet_link_status(
                LinkStatusControlRequest(node1="s12", node2="s16", action="down")
            )
            self.assertTrue(link_res["success"])
            self.assertEqual(link_res["action"], "down")
            self.assertEqual(fake_net.link_status_calls[-1], ("s12", "s16", "down"))
        finally:
            agent.stop()

    @patch("backend_ai.api.routes.apply_path_steering")
    async def test_03_stop_scenario_clears_steered_rule_when_controller_connected(self, mock_steer):
        mock_steer.return_value = True
        fake_net = _DummyNet()
        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0, dry_run_scenarios=True)
        _, port = agent.start()
        orig_connected = routes.system_state.get("is_controller_connected", False)
        orig_path = routes.system_state.get("active_path_id")
        orig_routing_state = routes.system_state.get("routing_state")
        orig_match = routes.system_state.get("steered_match")
        try:
            routes.set_scaling_executor_instance(
                HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=6.0)
            )
            saved_match = {"eth_type": 0x0800, "ipv4_src": "10.0.5.30", "ipv4_dst": "10.0.4.11"}
            routes.system_state["is_controller_connected"] = True
            routes.telemetry_service.update_routing_state("15", "STEERED", saved_match)

            stopped = await routes.stop_scenario_on_mininet()
            self.assertTrue(stopped["success"])
            mock_steer.assert_called_once()
            self.assertEqual(routes.system_state["routing_state"], "DEFAULT")
            self.assertIsNone(routes.system_state["steered_match"])
        finally:
            routes.system_state["is_controller_connected"] = orig_connected
            routes.telemetry_service.update_routing_state(orig_path, orig_routing_state, orig_match)
            agent.stop()

    async def test_04_run_scenario_resets_stale_orchestration_and_scaling_state(self):
        fake_net = _DummyNet()
        agent = MininetScalingAgent(fake_net, host="127.0.0.1", port=0, dry_run_scenarios=True)
        _, port = agent.start()
        orig_connected = routes.system_state.get("is_controller_connected", False)
        orig_path = routes.system_state.get("active_path_id")
        orig_routing_state = routes.system_state.get("routing_state")
        orig_match = routes.system_state.get("steered_match")
        try:
            routes.set_scaling_executor_instance(
                HttpMininetScalingExecutor(control_url=f"http://127.0.0.1:{port}", timeout_sec=6.0)
            )
            routes.system_state["is_controller_connected"] = False
            routes.telemetry_service.update_routing_state("15", "STEERED", {"ipv4_src": "10.0.5.30", "ipv4_dst": "10.0.4.11"})
            routes.system_state["surge_active"] = True
            routes.policy_engine.confirm_scale_up(
                scaled_path_id="16",
                baseline_capacity_mbps=50.0,
                effective_capacity_mbps=75.0,
                scaled_links=[{"pair_key": "12-16", "src": "s12", "src_port": 3, "dst": "s16", "dst_port": 2, "rate_mbps": 75.0, "baseline_capacity_mbps": 50.0}],
                reason="stale scaling",
            )

            started = await routes.run_scenario_on_mininet(
                ScenarioRunRequest(scenario_file="scenario_1_normal_traffic.yaml", seed=11)
            )
            self.assertTrue(started["success"])
            self.assertEqual(routes.system_state["routing_state"], "DEFAULT")
            self.assertIsNone(routes.system_state["steered_match"])
            self.assertFalse(routes.system_state["surge_active"])
            self.assertFalse(routes.policy_engine.scaling_state.is_scaled)
            self.assertEqual(routes.telemetry_service.get_history(), [])
        finally:
            routes.policy_engine.reset_state()
            routes.system_state["is_controller_connected"] = orig_connected
            routes.telemetry_service.update_routing_state(orig_path, orig_routing_state, orig_match)
            agent.stop()


if __name__ == "__main__":
    unittest.main()
