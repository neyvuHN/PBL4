"""
MARL Offline Training Pipeline (2 Stages)
Hiá»‡n thá»±c hÃ³a quy trÃ¬nh huáº¥n luyá»‡n ngoáº¡i tuyáº¿n 2 giai Ä‘oáº¡n theo bÃ i bÃ¡o:
- Stage 1: Huáº¥n luyá»‡n cÃ³ giÃ¡m sÃ¡t Agent 1 (Supervised Q-Learning qua 10.000 bÆ°á»›c).
- Stage 2: Huáº¥n luyá»‡n Agent 2 (DQN vá»›i Replay Buffer 20.000 máº«u & Target Network update má»—i 500 steps).
"""

import os
import torch
import numpy as np
import pandas as pd
from typing import Dict, Any

from backend_ai.marl.core.definitions import CongestionClass, AgentAction
from backend_ai.marl.core.classifier_agent import CongestionClassifierAgent
from backend_ai.marl.core.decision_agent import DQNDecisionAgent
from backend_ai.marl.core.environment import SdnNetworkEnvironment
from backend_ai.marl.core.dqn_model import create_state_vector
from backend_ai.marl.training.dataset_generator import MarlDatasetGenerator

class MarlOfflineTrainer:
    """Äiá»u phá»‘i toÃ n bá»™ quÃ¡ trÃ¬nh huáº¥n luyá»‡n ngoáº¡i tuyáº¿n cho cáº£ 2 Agent."""

    def __init__(self, checkpoints_dir: str = "data/checkpoints"):
        self.checkpoints_dir = checkpoints_dir
        os.makedirs(self.checkpoints_dir, exist_ok=True)
        self.classifier = CongestionClassifierAgent(epsilon_decay_steps=10000)
        self.decision_agent = DQNDecisionAgent(target_update_interval=500, buffer_size=20000)
        self.env = SdnNetworkEnvironment()

    def train_stage_1_classifier(self, df: pd.DataFrame, num_steps: int = 10000) -> Dict[str, Any]:
        """
        Giai Ä‘oáº¡n 1: Huáº¥n luyá»‡n cÃ³ giÃ¡m sÃ¡t TÃ¡c nhÃ¢n PhÃ¢n loáº¡i (Agent 1).
        ThÆ°á»Ÿng +1 cho phÃ¢n loáº¡i Ä‘Ãºng nhÃ£n, -1 cho phÃ¢n loáº¡i sai.
        Epsilon giáº£m dáº§n tá»« 1.0 vá» 0.05.
        """
        print(f"\n=======================================================")
        print(f"Báº®T Äáº¦U STAGE 1: HUáº¤N LUYá»†N AGENT 1 (SUPERVISED Q-LEARNING)")
        print(f"Tá»•ng sá»‘ bÆ°á»›c láº·p: {num_steps} | Epsilon: 1.0 -> 0.05")
        print(f"=======================================================")

        correct_count = 0
        total_samples = len(df)
        class_to_idx = {
            CongestionClass.EFFICIENT.value: 0,
            CongestionClass.LOSS_DEGRADED.value: 1,
            CongestionClass.DELAY_DEGRADED.value: 2,
            CongestionClass.CONGESTED.value: 3
        }

        for step in range(num_steps):
            row = df.iloc[step % total_samples]
            delay = float(row["delay_ms"])
            loss = float(row["packet_loss_pct"])
            jitter = float(row["jitter_ms"])
            true_label = str(row["label"])
            true_idx = class_to_idx.get(true_label, 0)

            # PhÃ¢n loáº¡i vá»›i epsilon-greedy
            pred_info = self.classifier.classify(delay, loss, jitter, explore=True)
            pred_idx = pred_info["action_idx"]
            state_idx = pred_info["state_idx"]

            # Pháº§n thÆ°á»Ÿng chuáº©n bÃ i bÃ¡o: +1 khi Ä‘Ãºng, -1 khi sai
            if pred_idx == true_idx:
                reward = 1.0
                correct_count += 1
            else:
                reward = -1.0

            # BÆ°á»›c tiáº¿p theo (next_state)
            next_row = df.iloc[(step + 1) % total_samples]
            next_state_idx, _ = self.classifier.identify_state(
                float(next_row["delay_ms"]),
                float(next_row["packet_loss_pct"]),
                float(next_row["jitter_ms"])
            )

            # Cáº­p nháº­t Bellman
            self.classifier.learn_step(state_idx, pred_idx, reward, next_state_idx)

            if (step + 1) % 2000 == 0:
                acc = (correct_count / (step + 1)) * 100.0
                print(f"[Stage 1 - Step {step + 1:5d}/{num_steps}] Accuracy: {acc:.2f}% | Epsilon: {self.classifier.epsilon:.4f}")

        final_acc = (correct_count / num_steps) * 100.0
        qtable_path = os.path.join(self.checkpoints_dir, "classifier_qtable.npy")
        self.classifier.save(qtable_path)
        print(f"-> HoÃ n thÃ nh Stage 1! Final Accuracy: {final_acc:.2f}%. ÄÃ£ lÆ°u Q-Table: {qtable_path}")

        return {"final_accuracy_pct": round(final_acc, 2), "steps": num_steps, "qtable_path": qtable_path}

    def train_stage_2_decision_agent(self, num_episodes: int = 500, steps_per_episode: int = 100) -> Dict[str, Any]:
        """
        Giai Ä‘oáº¡n 2: Huáº¥n luyá»‡n TÃ¡c nhÃ¢n Ra Quyáº¿t Äá»‹nh (Agent 2 - DQN).
        Sá»­ dá»¥ng nhÃ£n vÃ  Ä‘áº·c trÆ°ng tá»« Agent 1 (Ä‘Ã£ cá»‘ Ä‘á»‹nh) vÃ  hÃ m thÆ°á»Ÿng 2 cáº¥p.
        """
        print(f"\n=======================================================")
        print(f"Báº®T Äáº¦U STAGE 2: HUáº¤N LUYá»†N AGENT 2 (DQN DECISION MAKER)")
        print(f"Sá»‘ episodes: {num_episodes} | Steps/episode: {steps_per_episode}")
        print(f"=======================================================")

        episode_rewards = []
        best_avg_reward = -float("inf")

        for ep in range(num_episodes):
            # Táº¡o bá»‘i cáº£nh ngáº«u nhiÃªn: 50% ká»‹ch báº£n táº£i bÃ¬nh thÆ°á»ng, 50% kÃ­ch hoáº¡t surge
            surge = (ep % 2 == 1)
            state = self.env.reset(inject_surge=surge)
            total_ep_reward = 0.0

            for st in range(steps_per_episode):
                # 1. Agent 1 phÃ¢n loáº¡i tráº¡ng thÃ¡i hiá»‡n táº¡i
                cls_info = self.classifier.classify(
                    delay_ms=state["delay_ms"],
                    loss_pct=state["packet_loss_pct"],
                    jitter_ms=state["jitter_ms"],
                    explore=False  # Agent 1 Ä‘Ã£ Ä‘Ã³ng bÄƒng
                )
                c_level = cls_info["congestion_level"]
                c_class = cls_info["congestion_class"]

                # 2. Táº¡o State Vector cho DQN
                state_vec = create_state_vector(
                    congestion_level=c_level,
                    congestion_class=c_class,
                    delay_ms=state["delay_ms"],
                    loss_pct=state["packet_loss_pct"],
                    jitter_ms=state["jitter_ms"],
                    throughput_mbps=state["throughput_mbps"],
                    utilization_pct=state["utilization_pct"]
                )

                # 3. Agent 2 chá»n Action (vá»›i exploration)
                dec_info = self.decision_agent.select_action(
                    congestion_level=c_level,
                    congestion_class=c_class,
                    delay_ms=state["delay_ms"],
                    loss_pct=state["packet_loss_pct"],
                    jitter_ms=state["jitter_ms"],
                    throughput_mbps=state["throughput_mbps"],
                    utilization_pct=state["utilization_pct"],
                    current_path=state["current_path"],
                    mode="TRAINING"
                )
                action_enum = AgentAction(dec_info["action_id"])

                # 4. MÃ´i trÆ°á»ng thá»±c thi Action vÃ  tráº£ vá» káº¿t quáº£
                next_state, reward, done, meta = self.env.step(action_enum)
                total_ep_reward += reward

                # 5. Táº¡o Next State Vector
                next_cls_info = self.classifier.classify(
                    delay_ms=next_state["delay_ms"],
                    loss_pct=next_state["packet_loss_pct"],
                    jitter_ms=next_state["jitter_ms"],
                    explore=False
                )
                next_state_vec = create_state_vector(
                    congestion_level=next_cls_info["congestion_level"],
                    congestion_class=next_cls_info["congestion_class"],
                    delay_ms=next_state["delay_ms"],
                    loss_pct=next_state["packet_loss_pct"],
                    jitter_ms=next_state["jitter_ms"],
                    throughput_mbps=next_state["throughput_mbps"],
                    utilization_pct=next_state["utilization_pct"]
                )

                # 6. LÆ°u transition vÃ o Replay Buffer
                self.decision_agent.store_transition(
                    state=state_vec,
                    action=int(action_enum),
                    reward=reward,
                    next_state=next_state_vec,
                    done=done
                )

                # 7. Huáº¥n luyá»‡n 1 step qua Gradient Descent
                self.decision_agent.train_step()
                state = next_state

                if done:
                    break

            episode_rewards.append(total_ep_reward)

            if (ep + 1) % 50 == 0:
                avg_r = np.mean(episode_rewards[-50:])
                print(f"[Stage 2 - Episode {ep + 1:3d}/{num_episodes}] Avg Reward (last 50): {avg_r:.2f} | Epsilon: {self.decision_agent.epsilon:.4f}")
                if avg_r > best_avg_reward:
                    best_avg_reward = avg_r
                    model_path = os.path.join(self.checkpoints_dir, "dqn_decision.pth")
                    self.decision_agent.save(model_path)

        final_model_path = os.path.join(self.checkpoints_dir, "dqn_decision.pth")
        self.decision_agent.save(final_model_path)
        print(f"-> HoÃ n thÃ nh Stage 2! MÃ´ hÃ¬nh DQN Ä‘Ã£ Ä‘Æ°á»£c lÆ°u táº¡i: {final_model_path}")

        return {
            "episodes": num_episodes,
            "best_avg_reward": round(best_avg_reward, 2),
            "model_path": final_model_path
        }


def run_full_offline_training():
    """HÃ m cháº¡y toÃ n bá»™ pipeline táº¡o dá»¯ liá»‡u vÃ  huáº¥n luyá»‡n 2 giai Ä‘oáº¡n."""
    generator = MarlDatasetGenerator()
    df_synthetic = generator.generate_synthetic_dataset(15000)
    df_mawi = generator.generate_mawi_profile_dataset(25000)

    # GhÃ©p 2 táº­p dá»¯ liá»‡u
    df_combined = pd.concat([df_synthetic, df_mawi], ignore_index=True)

    trainer = MarlOfflineTrainer()
    trainer.train_stage_1_classifier(df_combined, num_steps=10000)
    trainer.train_stage_2_decision_agent(num_episodes=200, steps_per_episode=50)


if __name__ == "__main__":
    run_full_offline_training()

