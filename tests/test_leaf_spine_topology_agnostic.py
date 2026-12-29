"""
Kiểm thử End-to-End tính Topology-Agnostic (Zero-Code-Modification) trên Topology Leaf-Spine 3x3
qua biến môi trường TOPOLOGY_METADATA_PATH.
"""

import logging
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor
from backend_ai.decision.policy import AutonomousPolicyEngine
from backend_ai.services.topology_service import TopologyService
from backend_ai.utils.topology_validator import validate_topology_metadata
from controller.ryu_app import AutonomousSdnController
from network.dpid_utils import load_dpid_metadata, parse_dpid
from network.scenario_engine import ScenarioEngine
from network.topo_v1 import PBL4DynamicTopo

ROOT_DIR = Path(__file__).resolve().parent.parent
LEAF_SPINE_META = ROOT_DIR / "backend_ai" / "config" / "topology_metadata_leaf_spine.json"
DEFAULT_META = ROOT_DIR / "backend_ai" / "config" / "topology_metadata.json"
LEAF_SPINE_SCENARIO = ROOT_DIR / "scenarios" / "scenario_leaf_spine_demo.yaml"


class TestLeafSpineTopologyAgnostic(unittest.TestCase):
    """Xác minh toàn bộ stack tự thích nghi 100% khi đổi TOPOLOGY_METADATA_PATH sang Leaf-Spine."""

    def tearDown(self):
        load_dpid_metadata(str(DEFAULT_META), force_reload=True)

    def test_gatekeeper_and_mininet_topo_on_leaf_spine(self):
        self.assertTrue(LEAF_SPINE_META.is_file())
        ok, errors = validate_topology_metadata(str(LEAF_SPINE_META))
        self.assertTrue(ok, f"Leaf-Spine metadata failed gatekeeper: {errors}")

        topo = PBL4DynamicTopo(metadata_path=str(LEAF_SPINE_META))
        self.assertEqual(set(topo.switches()), {"s1", "s2", "s3", "s101", "s102", "s103"})
        self.assertEqual(len(topo.hosts()), 9)
        self.assertEqual(len(topo.links()), 18)

    def test_dpid_utils_and_ryu_respect_top_env(self):
        with patch.dict(os.environ, {"TOPOLOGY_METADATA_PATH": str(LEAF_SPINE_META)}):
            load_dpid_metadata(force_reload=True)
            self.assertEqual(parse_dpid("101"), ("0000000000000065", 101, "s101"))
            self.assertEqual(parse_dpid("0000000000000067"), ("0000000000000067", 103, "s103"))

            cm = ControllerMonitor()
            self.assertEqual(cm.get_port_capacity("101", 1), 50.0)
            self.assertEqual(cm.get_port_capacity("102", 2), 20.0)
            self.assertEqual(cm.get_port_capacity("103", 3), 10.0)

            ryu_ctrl = AutonomousSdnController.__new__(AutonomousSdnController)
            ryu_ctrl.logger = logging.getLogger("test_leaf_spine_ryu")
            ryu_ctrl.ip_to_mac = {}
            ryu_ctrl.host_locations = {}
            ryu_ctrl.links = {}
            ryu_ctrl.link_costs = {}
            ryu_ctrl.link_capacities = {}
            ryu_ctrl.link_delays = {}
            ryu_ctrl.port_capacities = {}
            ryu_ctrl._load_topology_config()

            self.assertEqual(len(ryu_ctrl.host_locations), 9)
            self.assertEqual(len(ryu_ctrl.links), 18)
            self.assertEqual(ryu_ctrl.port_capacities[(101, 1)], 50.0)
            self.assertIn("10.10.3.11", ryu_ctrl.ip_to_mac)

    def test_topology_service_policy_and_scenario_on_leaf_spine(self):
        load_dpid_metadata(str(LEAF_SPINE_META), force_reload=True)
        ts = TopologyService(metadata_path=str(LEAF_SPINE_META))

        # Fabric discovery without ANY "wan" labels must discover all 3 Spines (101, 102, 103) and NO Leafs
        fab = ts.discover_transit_paths()
        self.assertEqual([p["path_id"] for p in fab["sorted_paths"]], ["101", "102", "103"])
        self.assertEqual(fab["default_path_id"], "101")

        # Flow-specific discovery & symmetric steering plan for ls_traf1 -> ls_store1
        flow_disc = ts.discover_transit_paths(source_id="10.10.1.30", target_id="10.10.3.12")
        self.assertEqual([p["path_id"] for p in flow_disc["sorted_paths"]], ["101", "102", "103"])
        plan = ts.get_path_steering_plan("102", source_id="10.10.1.30", target_id="10.10.3.12")
        self.assertEqual(plan["forward_rules"][0]["dpid"], "1")
        self.assertEqual(plan["forward_rules"][0]["target_port"], 5)
        self.assertEqual(plan["reverse_rules"][0]["dpid"], "3")
        self.assertEqual(plan["reverse_rules"][0]["target_port"], 5)

        # PolicyEngine + Dynamic Bandwidth Scaling compatibility on Leaf-Spine links
        pe = AutonomousPolicyEngine(
            capacity_mbps=fab["sorted_paths"][0]["capacity_mbps"],
            policy_thresholds=ts.metadata["policy_thresholds"],
        )
        constituents = {
            str(p["path_id"]): ts.get_path_constituent_links(p)
            for p in fab["sorted_paths"]
        }
        scale_action, scale_meta = pe.evaluate_scaling(
            current_bw=110.0,
            predicted_bw=115.0,
            candidate_paths=fab["sorted_paths"],
            constituent_links_by_path=constituents,
            default_path_id=fab["default_path_id"],
            mode="AUTO_AI",
            path_bws={"101": 110.0, "102": 0.0, "103": 0.0},
            active_path_id="101",
        )
        self.assertEqual(scale_action, "SCALE_UP")
        self.assertEqual(scale_meta["target_path_id"], "101")
        self.assertEqual(scale_meta["target_tier_mbps"], 150.0)

        # Demo YAML scenario dry-run
        self.assertTrue(LEAF_SPINE_SCENARIO.is_file())
        engine = ScenarioEngine(scenario_path=str(LEAF_SPINE_SCENARIO), dry_run=True, time_scale=0.001)
        self.assertEqual(engine.total_duration, 160)
        self.assertEqual(len(engine.events_cfg), 3)


if __name__ == "__main__":
    unittest.main()
