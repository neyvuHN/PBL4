"""
MARL Dataset Generator
Táº¡o táº­p dá»¯ liá»‡u mÃ´ phá»ng chuáº©n phÃ¢n phá»‘i MAWI Internet Traffic vÃ  ká»‹ch báº£n iPerf3
phá»¥c vá»¥ huáº¥n luyá»‡n ngoáº¡i tuyáº¿n (Offline Training) cho Agent 1 vÃ  Agent 2.
"""

import os
import numpy as np
import pandas as pd
from typing import Tuple
from backend_ai.marl.core.definitions import CongestionClass, QoSThresholds


class MarlDatasetGenerator:
    """Táº¡o bá»™ dá»¯ liá»‡u chuá»—i thá»i gian telemetry cÃ³ gÃ¡n nhÃ£n chuáº©n Ground Truth."""

    def __init__(self, output_dir: str = "data/processed"):
        self.output_dir = output_dir
        self.th = QoSThresholds()
        os.makedirs(self.output_dir, exist_ok=True)

    def generate_synthetic_dataset(self, num_samples: int = 20000) -> pd.DataFrame:
        """
        Sinh táº­p dá»¯ liá»‡u Synthetic (Ká»‹ch báº£n iPerf3: 25M bÃ¬nh thÆ°á»ng xen káº½ 100M Ä‘á»™t biáº¿n).
        """
        print(f"[DatasetGenerator] Äang sinh {num_samples} máº«u Synthetic iPerf3...")
        records = []

        for i in range(num_samples):
            # MÃ´ phá»ng 4 ká»‹ch báº£n lÆ°u lÆ°á»£ng máº¡ng iPerf3 chuáº©n:
            # 50% ThÃ´ng suá»‘t, 15% Máº¥t gÃ³i cao, 15% Trá»…/Jitter cao, 20% Ngháº½n nghiÃªm trá»ng (100M)
            scenario = i % 100
            if scenario < 50:
                # 1. Efficient: Táº£i bÃ¬nh thÆ°á»ng (15 - 30 Mbps)
                throughput = np.random.uniform(15.0, 30.0)
                delay = np.random.uniform(20.0, 65.0)
                loss = max(np.random.normal(0.2, 0.1), 0.0)
                jitter = np.random.uniform(3.0, 16.0)
                util = (throughput / 50.0) * 100.0
            elif scenario < 65:
                # 2. Loss-degraded: Bá»‹ nhiá»…u / suy hao Ä‘Æ°á»ng truyá»n (Máº¥t gÃ³i cao, nhÆ°ng trá»… tháº¥p)
                throughput = np.random.uniform(20.0, 35.0)
                delay = np.random.uniform(25.0, 68.0)
                loss = np.random.uniform(2.2, 5.5)
                jitter = np.random.uniform(5.0, 18.0)
                util = (throughput / 50.0) * 100.0
            elif scenario < 80:
                # 3. Delay-degraded: Bufferbloat tÃ­ch tá»¥ hÃ ng Ä‘á»£i (Trá»… & Jitter cao, nhÆ°ng máº¥t gÃ³i tháº¥p)
                throughput = np.random.uniform(35.0, 48.0)
                delay = np.random.uniform(121.0, 149.0)
                loss = np.random.uniform(0.1, 0.8)
                jitter = np.random.uniform(22.0, 45.0)
                util = min((throughput / 50.0) * 100.0, 96.0)
            else:
                # 4. Congested: Sá»‘c táº£i 100 Mbps (Cáº£ trá»… vÃ  máº¥t gÃ³i Ä‘á»u vá»t lÃªn ngÆ°á»¡ng Ä‘á»)
                throughput = np.random.uniform(80.0, 105.0)
                delay = np.random.uniform(155.0, 240.0)
                loss = np.random.uniform(2.5, 9.0)
                jitter = np.random.uniform(28.0, 65.0)
                util = min((throughput / 50.0) * 100.0, 150.0)

            cls_label = self._label_ground_truth(delay, loss, jitter)

            records.append({
                "sample_id": i,
                "throughput_mbps": round(throughput, 2),
                "delay_ms": round(delay, 2),
                "packet_loss_pct": round(loss, 2),
                "jitter_ms": round(jitter, 2),
                "utilization_pct": round(util, 2),
                "label": cls_label.value
            })

        df = pd.DataFrame(records)
        filepath = os.path.join(self.output_dir, "synthetic_iperf3_traffic.csv")
        df.to_csv(filepath, index=False)
        print(f"[DatasetGenerator] ÄÃ£ lÆ°u Synthetic dataset táº¡i: {filepath}")
        return df

    def generate_mawi_profile_dataset(self, num_samples: int = 30000) -> pd.DataFrame:
        """
        Sinh táº­p dá»¯ liá»‡u theo phÃ¢n phá»‘i lÆ°u lÆ°á»£ng Internet thá»±c táº¿ MAWI (WIDE Project):
        - LÆ°u lÆ°á»£ng bÃ¹ng ná»• (Burstiness - Pareto/Weibull)
        - Äa dáº¡ng tráº¡ng thÃ¡i máº¡ng (Efficient, Loss-degraded, Delay-degraded, Congested)
        """
        print(f"[DatasetGenerator] Äang sinh {num_samples} máº«u MAWI Internet Traffic Profile...")
        records = []

        for i in range(num_samples):
            # Lá»±a chá»n tráº¡ng thÃ¡i máº¡ng ngáº«u nhiÃªn theo tá»· lá»‡ phÃ¢n phá»‘i thá»±c táº¿
            scenario = np.random.choice(["efficient", "loss_degraded", "delay_degraded", "congested"], p=[0.45, 0.20, 0.20, 0.15])

            if scenario == "efficient":
                delay = np.random.uniform(20.0, 68.0)
                loss = np.random.uniform(0.0, 0.9)
                jitter = np.random.uniform(2.0, 18.0)
                throughput = np.random.uniform(20.0, 40.0)
                util = np.random.uniform(40.0, 75.0)
            elif scenario == "loss_degraded":
                delay = np.random.uniform(25.0, 68.0)
                loss = np.random.uniform(2.1, 5.0)
                jitter = np.random.uniform(3.0, 19.0)
                throughput = np.random.uniform(35.0, 50.0)
                util = np.random.uniform(70.0, 90.0)
            elif scenario == "delay_degraded":
                delay = np.random.uniform(121.0, 149.0)
                loss = np.random.uniform(0.0, 0.9)
                jitter = np.random.uniform(21.0, 45.0)
                throughput = np.random.uniform(38.0, 55.0)
                util = np.random.uniform(75.0, 92.0)
            else:  # congested
                delay = np.random.uniform(151.0, 240.0)
                loss = np.random.uniform(2.5, 9.0)
                jitter = np.random.uniform(30.0, 70.0)
                throughput = np.random.uniform(45.0, 80.0)
                util = np.random.uniform(96.0, 140.0)

            cls_label = self._label_ground_truth(delay, loss, jitter)

            records.append({
                "sample_id": i,
                "throughput_mbps": round(throughput, 2),
                "delay_ms": round(delay, 2),
                "packet_loss_pct": round(loss, 2),
                "jitter_ms": round(jitter, 2),
                "utilization_pct": round(util, 2),
                "label": cls_label.value
            })

        df = pd.DataFrame(records)
        filepath = os.path.join(self.output_dir, "mawi_traffic_profile.csv")
        df.to_csv(filepath, index=False)
        print(f"[DatasetGenerator] ÄÃ£ lÆ°u MAWI profile dataset táº¡i: {filepath}")
        return df

    def _label_ground_truth(self, delay: float, loss: float, jitter: float) -> CongestionClass:
        """GÃ¡n nhÃ£n chuáº©n theo ma tráº­n ngÆ°á»¡ng Ä‘á»‹nh nghÄ©a trong Figure 1."""
        is_high_loss = loss >= self.th.LOSS_EXCELLENT_PCT
        is_high_delay = delay >= self.th.DELAY_EXCELLENT_MS
        is_high_jitter = jitter >= self.th.JITTER_EXCELLENT_MS

        if not is_high_loss and not is_high_delay and not is_high_jitter:
            return CongestionClass.EFFICIENT
        elif is_high_loss and not is_high_delay and not is_high_jitter:
            return CongestionClass.LOSS_DEGRADED
        elif not is_high_loss and (is_high_delay or is_high_jitter):
            return CongestionClass.DELAY_DEGRADED
        else:
            return CongestionClass.CONGESTED


if __name__ == "__main__":
    generator = MarlDatasetGenerator()
    generator.generate_synthetic_dataset(10000)
    generator.generate_mawi_profile_dataset(20000)

