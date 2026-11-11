"""
Comprehensive Test Suite for MARL SDN Congestion Control System
Kiểm thử toàn diện toàn bộ module MARL:
1. Agent 1 (Classifier): Phân loại 4 trạng thái -> 3 cấp độ nghẽn
2. Agent 2 (DQN Decision): Q-Network 64-64-128 và chính sách tối ưu Table 1
3. Tailored 2-Tier Reward Engine: Tính thưởng Cấp 1 + Cấp 2
4. MarlOrchestrator: Vòng lặp khép kín tự động điều phối & bẻ luồng
5. SdnNetworkEnvironment: Động thái mô phỏng mạng
"""

import sys
import os
import unittest

# Đảm bảo đường dẫn root repository nằm trong sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import torch
from backend_ai.marl.definitions import (
    CongestionClass,
    CongestionLevel,
    AgentAction,
    Agent1State,
    NetworkPaths
)
from backend_ai.marl.reward_engine import reward_engine
from backend_ai.marl.dqn_model import DQNetwork, create_state_vector
from backend_ai.marl.classifier_agent import CongestionClassifierAgent
from backend_ai.marl.decision_agent import DQNDecisionAgent
from backend_ai.marl.environment import SdnNetworkEnvironment
from backend_ai.marl.orchestrator import MarlOrchestrator


class TestMarlSystem(unittest.TestCase):

    def setUp(self):
        self.classifier = CongestionClassifierAgent()
        self.decision_agent = DQNDecisionAgent()
        self.orchestrator = MarlOrchestrator(mode="PAPER_GUIDED")
        self.env = SdnNetworkEnvironment()

    def test_agent_1_classification(self):
        """Kiểm thử Agent 1 phân loại chuẩn xác 4 trạng thái của Figure 1."""
        # 1. State 1: Low Loss, Low Delay, Low Jitter -> Efficient (LOW)
        res1 = self.classifier.classify(delay_ms=25.0, loss_pct=0.2, jitter_ms=5.0)
        self.assertEqual(res1["congestion_class"], CongestionClass.EFFICIENT.value)
        self.assertEqual(res1["congestion_level"], CongestionLevel.LOW.value)

        # 2. State 2: High Loss, Low Delay, Low Jitter -> Loss-degraded (MODERATE)
        res2 = self.classifier.classify(delay_ms=30.0, loss_pct=3.5, jitter_ms=8.0)
        self.assertEqual(res2["congestion_class"], CongestionClass.LOSS_DEGRADED.value)
        self.assertEqual(res2["congestion_level"], CongestionLevel.MODERATE.value)

        # 3. State 3: Low Loss, High Delay, High Jitter -> Delay-degraded (MODERATE)
        res3 = self.classifier.classify(delay_ms=130.0, loss_pct=0.5, jitter_ms=35.0)
        self.assertEqual(res3["congestion_class"], CongestionClass.DELAY_DEGRADED.value)
        self.assertEqual(res3["congestion_level"], CongestionLevel.MODERATE.value)

        # 4. State 4: High Loss, High Delay, High Jitter -> Congested (HIGH)
        res4 = self.classifier.classify(delay_ms=180.0, loss_pct=6.0, jitter_ms=45.0)
        self.assertEqual(res4["congestion_class"], CongestionClass.CONGESTED.value)
        self.assertEqual(res4["congestion_level"], CongestionLevel.HIGH.value)

    def test_dqn_model_architecture(self):
        """Kiểm thử cấu trúc mạng nơ-ron PyTorch 64-64-128 ReLU."""
        model = DQNetwork(input_dim=12, output_dim=6)
        dummy_input = torch.randn(4, 12)  # batch of 4
        output = model(dummy_input)

        self.assertEqual(output.shape, (4, 6))
        # Kiểm tra lớp ẩn
        self.assertEqual(model.fc1.out_features, 64)
        self.assertEqual(model.fc2.out_features, 64)
        self.assertEqual(model.fc3.out_features, 128)
        self.assertEqual(model.out.out_features, 6)

    def test_tailored_reward_engine(self):
        """Kiểm thử hàm thưởng 2 cấp (Tier 1 Base QoS và Tier 2 Action-Sensitive)."""
        # A. Điều kiện mạng lý tưởng (High QoS) + Giữ ổn định (A1):
        # Base: +6, Action: +5 -> Tổng: 11
        r_ideal, meta_ideal = reward_engine.compute_reward(
            delay_ms=30.0,
            packet_loss_pct=0.2,
            jitter_ms=5.0,
            utilization_pct=50.0,
            action=AgentAction.A1
        )
        self.assertEqual(meta_ideal["r_base"], 6.0)
        self.assertEqual(meta_ideal["r_action"], 5.0)
        self.assertEqual(r_ideal, 11.0)

        # B. Tắc nghẽn nghiêm trọng (Severe Congestion) + Rerouting (A4):
        # Base: +1 (Severe penalty), Action: +4 (Adaptive Reroute) -> Tổng: 5
        r_severe, meta_severe = reward_engine.compute_reward(
            delay_ms=190.0,
            packet_loss_pct=7.0,
            jitter_ms=50.0,
            utilization_pct=110.0,
            action=AgentAction.A4
        )
        self.assertEqual(meta_severe["r_base"], 1.0)
        self.assertEqual(meta_severe["r_action"], 4.0)
        self.assertEqual(r_severe, 5.0)

        # C. Tắc nghẽn nghiêm trọng mà lại thụ động A1:
        # Base: +1, Action: 0 -> Tổng: 1
        r_passive, meta_passive = reward_engine.compute_reward(
            delay_ms=190.0,
            packet_loss_pct=7.0,
            jitter_ms=50.0,
            utilization_pct=110.0,
            action=AgentAction.A1
        )
        self.assertEqual(meta_passive["r_action"], 0.0)
        self.assertEqual(r_passive, 1.0)

    def test_agent_2_paper_guided_decision(self):
        """Kiểm thử chính sách Table 1 của Agent 2."""
        # Khi LOW: chọn A1
        dec_low = self.decision_agent.select_action(
            congestion_level="LOW",
            congestion_class="Efficient",
            delay_ms=25.0,
            loss_pct=0.2,
            jitter_ms=5.0,
            throughput_mbps=20.0,
            utilization_pct=40.0,
            current_path="PATH_A",
            mode="PAPER_GUIDED"
        )
        self.assertEqual(dec_low["action_id"], int(AgentAction.A1))
        self.assertFalse(dec_low["reroute"])

        # Khi HIGH: chọn A4 (chuyển tuyến sang Path B và siết băng thông)
        dec_high = self.decision_agent.select_action(
            congestion_level="HIGH",
            congestion_class="Congested",
            delay_ms=180.0,
            loss_pct=6.5,
            jitter_ms=40.0,
            throughput_mbps=85.0,
            utilization_pct=120.0,
            current_path="PATH_A",
            mode="PAPER_GUIDED"
        )
        self.assertEqual(dec_high["action_id"], int(AgentAction.A4))
        self.assertTrue(dec_high["reroute"])
        self.assertEqual(dec_high["target_path"], "PATH_B")

    def test_orchestrator_closed_loop_flow(self):
        """Kiểm thử vòng lặp khép kín của MarlOrchestrator khi gặp sốc tải."""
        # 1. Trạng thái bình thường
        res_normal = self.orchestrator.process_telemetry(
            delay_ms=25.0,
            loss_pct=0.1,
            jitter_ms=4.0,
            throughput_mbps=18.0,
            utilization_pct=45.0
        )
        self.assertEqual(res_normal["agent_1"]["congestion_level"], "LOW")
        self.assertEqual(res_normal["agent_2"]["action_name"], "A1")
        self.assertEqual(self.orchestrator.current_path, NetworkPaths.PATH_A)

        # 2. Bơm tải đột biến tắc nghẽn (100 Mbps surge)
        res_surge = self.orchestrator.process_telemetry(
            delay_ms=175.0,
            loss_pct=5.5,
            jitter_ms=42.0,
            throughput_mbps=95.0,
            utilization_pct=130.0
        )
        self.assertEqual(res_surge["agent_1"]["congestion_level"], "HIGH")
        self.assertEqual(res_surge["agent_1"]["congestion_class"], "Congested")
        self.assertEqual(res_surge["agent_2"]["action_name"], "A4")
        # Phải tự động bẻ sang Path B giải cứu mạng
        self.assertEqual(self.orchestrator.current_path, NetworkPaths.PATH_B)


if __name__ == "__main__":
    unittest.main()
