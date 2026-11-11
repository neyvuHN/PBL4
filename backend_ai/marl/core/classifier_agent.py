"""
Agent 1: Congestion Classifier Agent (Q-Learning)
PhÃ¢n loáº¡i vÃ  xÃ¡c Ä‘á»‹nh má»©c Ä‘á»™ táº¯c ngháº½n dá»±a trÃªn Packet Loss, Delay, Jitter vÃ  Throughput.
Ãnh xáº¡ 4 tráº¡ng thÃ¡i ná»™i bá»™ sang 4 nhÃ£n lá»›p (Figure 1) vÃ  3 cáº¥p Ä‘á»™ (LOW / MODERATE / HIGH).
"""

import numpy as np
import os
from typing import Dict, Any, Tuple
from backend_ai.marl.core.definitions import (
    CongestionClass,
    CongestionLevel,
    Agent1State,
    QoSThresholds
)


class CongestionClassifierAgent:
    """
    TÃ¡c nhÃ¢n 1: Bá»™ phÃ¢n loáº¡i táº¯c ngháº½n báº±ng Q-Learning (Figure 1).
    Há»— trá»£ cáº£ cháº¿ Ä‘á»™ Inference tá»©c thÃ¬ (Pre-trained Prior) vÃ  cháº¿ Ä‘á»™ Há»c Q cÃ³ giÃ¡m sÃ¡t (Supervised RL).
    """

    CLASS_NAMES = [
        CongestionClass.EFFICIENT,
        CongestionClass.LOSS_DEGRADED,
        CongestionClass.DELAY_DEGRADED,
        CongestionClass.CONGESTED
    ]

    STATE_NAMES = [
        Agent1State.STATE_1,
        Agent1State.STATE_2,
        Agent1State.STATE_3,
        Agent1State.STATE_4
    ]

    def __init__(
        self,
        learning_rate: float = 0.1,
        discount_factor: float = 0.95,
        epsilon_start: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay_steps: int = 10000,
        thresholds: QoSThresholds = QoSThresholds()
    ):
        self.lr = learning_rate
        self.gamma = discount_factor
        self.epsilon = epsilon_start
        self.epsilon_min = epsilon_min
        self.decay_rate = (epsilon_start - epsilon_min) / max(epsilon_decay_steps, 1)
        self.th = thresholds
        self.step_count = 0

        # Khá»Ÿi táº¡o báº£ng Q-Table: 4 States x 4 Classes
        # Máº·c Ä‘á»‹nh náº¡p Prior Knowledge chuáº©n theo bÃ i bÃ¡o Ä‘á»ƒ cháº¡y live demo ngay láº­p tá»©c
        self.q_table = np.zeros((len(self.STATE_NAMES), len(self.CLASS_NAMES)), dtype=np.float32)
        self._init_expert_q_table()

    def _init_expert_q_table(self):
        """Khá»Ÿi táº¡o trá»ng sá»‘ chuyÃªn gia Ä‘á»ƒ State 1->Efficient, State 2->Loss, State 3->Delay, State 4->Congested."""
        for state_idx in range(len(self.STATE_NAMES)):
            # GÃ¡n giÃ¡ trá»‹ Q cao nháº¥t cho nhÃ£n tÆ°Æ¡ng á»©ng
            self.q_table[state_idx, state_idx] = 10.0

    def identify_state(self, delay_ms: float, loss_pct: float, jitter_ms: float) -> Tuple[int, Agent1State]:
        """
        ÄÆ¡n vá»‹ nháº­n dáº¡ng tráº¡ng thÃ¡i (State Identification Unit - SIU1):
        So sÃ¡nh chá»‰ sá»‘ vá»›i ngÆ°á»¡ng QoS Ä‘á»ƒ phÃ¢n biá»‡t 4 tráº¡ng thÃ¡i ná»™i bá»™ (Figure 1).
        """
        is_high_loss = loss_pct >= self.th.LOSS_EXCELLENT_PCT
        is_high_delay = delay_ms >= self.th.DELAY_EXCELLENT_MS
        is_high_jitter = jitter_ms >= self.th.JITTER_EXCELLENT_MS

        if not is_high_loss and not is_high_delay and not is_high_jitter:
            return 0, Agent1State.STATE_1
        elif is_high_loss and not is_high_delay and not is_high_jitter:
            return 1, Agent1State.STATE_2
        elif not is_high_loss and (is_high_delay or is_high_jitter):
            return 2, Agent1State.STATE_3
        else:
            return 3, Agent1State.STATE_4

    def classify(self, delay_ms: float, loss_pct: float, jitter_ms: float, explore: bool = False) -> Dict[str, Any]:
        """
        PhÃ¢n loáº¡i táº¯c ngháº½n máº¡ng tá»« sá»‘ liá»‡u giÃ¡m sÃ¡t.
        Tráº£ vá»: Congestion Class, Congestion Level vÃ  Metadata giáº£i trÃ¬nh.
        """
        state_idx, state_enum = self.identify_state(delay_ms, loss_pct, jitter_ms)

        # Lá»±a chá»n nhÃ£n theo epsilon-greedy khi training, hoáº·c greedy thuáº§n tÃºy khi inference
        if explore and np.random.rand() < self.epsilon:
            action_idx = int(np.random.randint(0, len(self.CLASS_NAMES)))
        else:
            action_idx = int(np.argmax(self.q_table[state_idx]))

        pred_class = self.CLASS_NAMES[action_idx]

        # Ãnh xáº¡ 4 Classes sang 3 Cáº¥p Ä‘á»™ ngháº½n (LOW / MODERATE / HIGH)
        if pred_class == CongestionClass.EFFICIENT:
            level = CongestionLevel.LOW
        elif pred_class in (CongestionClass.LOSS_DEGRADED, CongestionClass.DELAY_DEGRADED):
            level = CongestionLevel.MODERATE
        else:
            level = CongestionLevel.HIGH

        return {
            "state_idx": state_idx,
            "state_name": state_enum.value,
            "action_idx": action_idx,
            "congestion_class": pred_class.value,
            "congestion_level": level.value,
            "epsilon": round(self.epsilon, 4),
            "q_values": self.q_table[state_idx].tolist()
        }

    def learn_step(self, state_idx: int, action_idx: int, reward: float, next_state_idx: int):
        """Cáº­p nháº­t Bellman cho Q-Learning trong pha Offline Training."""
        self.step_count += 1
        best_next_q = np.max(self.q_table[next_state_idx])
        td_target = reward + self.gamma * best_next_q
        td_error = td_target - self.q_table[state_idx, action_idx]
        self.q_table[state_idx, action_idx] += self.lr * td_error

        # PhÃ¢n rÃ£ Epsilon
        if self.epsilon > self.epsilon_min:
            self.epsilon = max(self.epsilon_min, self.epsilon - self.decay_rate)

    def save(self, filepath: str):
        """LÆ°u Q-Table ra file numpy."""
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        np.save(filepath, self.q_table)

    def load(self, filepath: str):
        """Táº£i Q-Table tá»« checkpoint."""
        if os.path.exists(filepath):
            self.q_table = np.load(filepath)

