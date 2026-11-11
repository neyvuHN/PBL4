"""
Agent 2: DQN Decision Maker Agent
Ra quyáº¿t Ä‘á»‹nh tá»‘i Æ°u cho viá»‡c Ä‘á»‹nh tuyáº¿n vÃ  quáº£n lÃ½ bÄƒng thÃ´ng (6 Actions A1 - A6).
TÃ­ch há»£p máº¡ng nÆ¡-ron PyTorch 64-64-128 ReLU + L2 Penalty, Replay Buffer vÃ  Target Network (500 steps).
Há»— trá»£ cháº¿ Ä‘á»™ Demo tá»©c thÃ¬ theo chÃ­nh sÃ¡ch tá»‘i Æ°u Table 1 vÃ  cháº¿ Ä‘á»™ huáº¥n luyá»‡n RL Ä‘áº§y Ä‘á»§.
"""

import os
import random
from collections import deque
from typing import Dict, Any, List, Optional
import torch
import torch.nn as nn
import torch.optim as optim

from backend_ai.marl.core.definitions import (
    AgentAction,
    CongestionLevel,
    CongestionClass,
    ACTION_METADATA,
    QoSThresholds
)
from backend_ai.marl.core.dqn_model import DQNetwork, create_state_vector


class DQNDecisionAgent:
    """
    TÃ¡c nhÃ¢n 2: Bá»™ ra quyáº¿t Ä‘á»‹nh Ä‘iá»u phá»‘i lÆ°u lÆ°á»£ng máº¡ng báº±ng Deep Q-Network (Figure 1 & Table 1).
    """

    def __init__(
        self,
        learning_rate: float = 3e-4,
        discount_factor: float = 0.99,
        target_update_interval: int = 500,
        buffer_size: int = 20000,
        batch_size: int = 64,
        epsilon_start: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay_steps: int = 10000,
        device: Optional[str] = None
    ):
        self.device = torch.device(device if device else ("cuda" if torch.cuda.is_available() else "cpu"))
        self.gamma = discount_factor
        self.target_update_interval = target_update_interval
        self.batch_size = batch_size
        self.epsilon = epsilon_start
        self.epsilon_min = epsilon_min
        self.decay_rate = (epsilon_start - epsilon_min) / max(epsilon_decay_steps, 1)

        # Máº¡ng chÃ­nh (Policy Net) vÃ  Máº¡ng má»¥c tiÃªu (Target Net)
        self.policy_net = DQNetwork(input_dim=12, output_dim=6).to(self.device)
        self.target_net = DQNetwork(input_dim=12, output_dim=6).to(self.device)
        self.target_net.load_state_dict(self.policy_net.state_dict())
        self.target_net.eval()

        # Adam Optimizer vá»›i L2 penalty (weight_decay=1e-4) theo Ä‘Ãºng chuáº©n paper
        self.optimizer = optim.Adam(self.policy_net.parameters(), lr=learning_rate, weight_decay=1e-4)
        self.criterion = nn.SmoothL1Loss()  # Huber loss á»•n Ä‘á»‹nh há»™i tá»¥

        # Experience Replay Buffer
        self.memory = deque(maxlen=buffer_size)
        self.total_steps = 0
        self.th = QoSThresholds()

    def select_action(
        self,
        congestion_level: str,
        congestion_class: str,
        delay_ms: float,
        loss_pct: float,
        jitter_ms: float,
        throughput_mbps: float,
        utilization_pct: float,
        current_path: str = "PATH_A",
        mode: str = "PAPER_GUIDED"
    ) -> Dict[str, Any]:
        """
        Lá»±a chá»n hÃ nh Ä‘á»™ng Ä‘iá»u phá»‘i máº¡ng:
        - Mode "PAPER_GUIDED": DÃ¹ng cho live demo ngay, ra quyáº¿t Ä‘á»‹nh chuáº©n xÃ¡c theo Table 1.
        - Mode "TRAINING": DÃ¹ng epsilon-greedy káº¿t há»£p Q-Network.
        - Mode "EVAL_MODEL": DÃ¹ng argmax Q(s, a) thuáº§n tÃºy tá»« máº¡ng nÆ¡-ron.
        """
        self.total_steps += 1
        state_tensor = create_state_vector(
            congestion_level=congestion_level,
            congestion_class=congestion_class,
            delay_ms=delay_ms,
            loss_pct=loss_pct,
            jitter_ms=jitter_ms,
            throughput_mbps=throughput_mbps,
            utilization_pct=utilization_pct
        ).to(self.device)

        # TÃ­nh Q-values tá»« máº¡ng nÆ¡-ron
        with torch.no_grad():
            q_values_tensor = self.policy_net(state_tensor.unsqueeze(0))
            q_values_list = q_values_tensor.squeeze(0).cpu().tolist()

        action: AgentAction

        if mode == "PAPER_GUIDED":
            # Cháº¿ Ä‘á»™ Æ°u tiÃªn sá»‘ 1: Triá»ƒn khai chuáº©n xÃ¡c theo Báº£ng Table 1 cá»§a bÃ i bÃ¡o
            action = self._select_paper_guided_action(
                level=congestion_level,
                cls_name=congestion_class,
                delay_ms=delay_ms,
                loss_pct=loss_pct,
                util_pct=utilization_pct,
                current_path=current_path
            )
        elif mode == "TRAINING":
            # Epsilon-greedy thÄƒm dÃ²
            if random.random() < self.epsilon:
                action = AgentAction(random.randint(0, 5))
            else:
                action = AgentAction(int(torch.argmax(q_values_tensor).item()))
        else:
            # Suy luáº­n trá»±c tiáº¿p tá»« mÃ´ hÃ¬nh nÆ¡-ron
            action = AgentAction(int(torch.argmax(q_values_tensor).item()))

        action_meta = ACTION_METADATA[action]

        return {
            "action_id": int(action),
            "action_name": action_meta["name"],
            "description": action_meta["description"],
            "bw_strategy": action_meta["bw_strategy"],
            "routing_strategy": action_meta["routing_strategy"],
            "reroute": action_meta["reroute"],
            "target_path": action_meta["target_path"],
            "bw_delta_ratio": action_meta["bw_delta_ratio"],
            "q_values": [round(q, 4) for q in q_values_list],
            "epsilon": round(self.epsilon, 4),
            "mode": mode,
            "state_vector": state_tensor.cpu().tolist()
        }

    def _select_paper_guided_action(
        self,
        level: str,
        cls_name: str,
        delay_ms: float,
        loss_pct: float,
        util_pct: float,
        current_path: str
    ) -> AgentAction:
        """
        Triá»ƒn khai logic chá»n hÃ nh Ä‘á»™ng tá»‘i Æ°u dá»±a trÃªn phÃ¢n lá»›p Table 1 cá»§a paper:
        - Low Congestion: [A1, A2, A5]
        - Moderate Congestion: [A3, A6]
        - High Congestion: [A4, A6]
        """
        lvl = level.upper()

        if lvl == CongestionLevel.LOW:
            # Náº¿u Ä‘ang á»Ÿ Ä‘Æ°á»ng phá»¥ (Backup) mÃ  máº¡ng Ä‘Ã£ háº¡ nhiá»‡t -> báº» vá» Ä‘Æ°á»ng tá»‘i Æ°u Path B (A5)
            if current_path == "PATH_BACKUP":
                return AgentAction.A5
            # Náº¿u bÄƒng thÃ´ng cao gáº§n ngÆ°á»¡ng ná»›i lá»ng -> A2 (tÄƒng quota)
            elif util_pct > 65.0:
                return AgentAction.A2
            else:
                # Máº¡ng á»•n Ä‘á»‹nh bÃ¬nh thÆ°á»ng -> A1 (duy trÃ¬)
                return AgentAction.A1

        elif lvl == CongestionLevel.MODERATE:
            # Náº¿u trá»… tÄƒng cao do ngháº½n Ä‘Æ°á»ng truyá»n -> báº» luá»“ng tá»©c thÃ¬ A6
            if delay_ms > self.th.DELAY_MODERATE_MS:
                return AgentAction.A6
            else:
                # Náº¿u máº¥t gÃ³i tÄƒng nháº¹ -> siáº¿t nháº¹ bÄƒng thÃ´ng A3
                return AgentAction.A3

        else:  # HIGH Congestion
            # Táº¯c ngháº½n nghiÃªm trá»ng: Cáº§n vá»«a siáº¿t máº¡nh bÄƒng thÃ´ng vá»«a chuyá»ƒn sang tuyáº¿n khÃ¡c (A4)
            if current_path != "PATH_B":
                return AgentAction.A4
            else:
                # Äang á»Ÿ Path B mÃ  váº«n ngháº½n -> Chuyá»ƒn tá»©c thÃ¬ sang Backup (A6)
                return AgentAction.A6

    def store_transition(
        self,
        state: torch.Tensor,
        action: int,
        reward: float,
        next_state: torch.Tensor,
        done: bool
    ):
        """LÆ°u trá»¯ transition vÃ o Replay Buffer."""
        self.memory.append((state, action, reward, next_state, done))

    def train_step(self) -> Optional[float]:
        """Thá»±c hiá»‡n má»™t bÆ°á»›c huáº¥n luyá»‡n Gradient Descent cho DQN."""
        if len(self.memory) < self.batch_size:
            return None

        batch = random.sample(self.memory, self.batch_size)
        states, actions, rewards, next_states, dones = zip(*batch)

        state_batch = torch.stack(states).to(self.device)
        action_batch = torch.tensor(actions, dtype=torch.int64).unsqueeze(1).to(self.device)
        reward_batch = torch.tensor(rewards, dtype=torch.float32).unsqueeze(1).to(self.device)
        next_state_batch = torch.stack(next_states).to(self.device)
        done_batch = torch.tensor(dones, dtype=torch.float32).unsqueeze(1).to(self.device)

        # TÃ­nh Q(s, a) hiá»‡n táº¡i
        current_q = self.policy_net(state_batch).gather(1, action_batch)

        # TÃ­nh Q_target = r + gamma * max_a' Q_target(s', a')
        with torch.no_grad():
            next_q = self.target_net(next_state_batch).max(1)[0].unsqueeze(1)
            target_q = reward_batch + (1.0 - done_batch) * self.gamma * next_q

        loss = self.criterion(current_q, target_q)

        self.optimizer.zero_grad()
        loss.backward()
        # Gradient clipping trÃ¡nh bÃ¹ng ná»• gradient
        torch.nn.utils.clip_grad_norm_(self.policy_net.parameters(), max_norm=10.0)
        self.optimizer.step()

        # Äá»“ng bá»™ Target Network Ä‘á»‹nh ká»³ má»—i 500 bÆ°á»›c
        if self.total_steps % self.target_update_interval == 0:
            self.target_net.load_state_dict(self.policy_net.state_dict())

        # PhÃ¢n rÃ£ Epsilon
        if self.epsilon > self.epsilon_min:
            self.epsilon = max(self.epsilon_min, self.epsilon - self.decay_rate)

        return float(loss.item())

    def save(self, filepath: str):
        """LÆ°u trá»ng sá»‘ mÃ´ hÃ¬nh PyTorch."""
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        torch.save({
            "policy_net": self.policy_net.state_dict(),
            "target_net": self.target_net.state_dict(),
            "optimizer": self.optimizer.state_dict(),
            "epsilon": self.epsilon,
            "total_steps": self.total_steps
        }, filepath)

    def load(self, filepath: str):
        """Náº¡p trá»ng sá»‘ mÃ´ hÃ¬nh tá»« checkpoint."""
        if os.path.exists(filepath):
            checkpoint = torch.load(filepath, map_location=self.device)
            self.policy_net.load_state_dict(checkpoint["policy_net"])
            self.target_net.load_state_dict(checkpoint["target_net"])
            if "optimizer" in checkpoint:
                self.optimizer.load_state_dict(checkpoint["optimizer"])
            self.epsilon = checkpoint.get("epsilon", self.epsilon_min)
            self.total_steps = checkpoint.get("total_steps", 0)

