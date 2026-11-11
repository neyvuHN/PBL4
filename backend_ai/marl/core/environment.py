"""
SDN Network Simulation Environment (Gym-like Interface)
MÃ´ phá»ng Ä‘á»™ng há»c máº¡ng SDN (topo 17 switches vá»›i Multipath WAN: Path A, Path B, Backup)
phá»¥c vá»¥ kiá»ƒm thá»­ logic vÃ  huáº¥n luyá»‡n ngoáº¡i tuyáº¿n (Offline RL Training).
"""

import random
from typing import Dict, Any, Tuple
from backend_ai.marl.core.definitions import (
    AgentAction,
    NetworkPaths,
    QoSThresholds
)
from backend_ai.marl.core.reward_engine import reward_engine


class SdnNetworkEnvironment:
    """
    MÃ´i trÆ°á»ng mÃ´ phá»ng Ä‘á»™ng thÃ¡i máº¡ng SDN:
    - Path A: 20 Mbps, cÆ¡ sá»Ÿ delay 20ms
    - Path B: 50 Mbps, cÆ¡ sá»Ÿ delay 10ms (Optimal)
    - Path Backup: 10 Mbps, cÆ¡ sá»Ÿ delay 30ms
    """

    def __init__(self, base_traffic_mbps: float = 15.0):
        self.base_traffic_mbps = base_traffic_mbps
        self.current_path = NetworkPaths.PATH_A
        self.current_bw_quota_mbps = NetworkPaths.CAPACITY_MBPS[self.current_path]
        self.incoming_traffic_mbps = base_traffic_mbps

        # Tráº¡ng thÃ¡i hiá»‡n táº¡i
        self.delay_ms = 22.0
        self.packet_loss_pct = 0.0
        self.jitter_ms = 5.0
        self.throughput_mbps = base_traffic_mbps
        self.utilization_pct = (base_traffic_mbps / self.current_bw_quota_mbps) * 100.0
        self.step_count = 0
        self.th = QoSThresholds()

    def reset(self, inject_surge: bool = False) -> Dict[str, Any]:
        """Khá»Ÿi táº¡o láº¡i tráº¡ng thÃ¡i mÃ´i trÆ°á»ng."""
        self.current_path = NetworkPaths.PATH_A
        self.current_bw_quota_mbps = NetworkPaths.CAPACITY_MBPS[self.current_path]
        self.incoming_traffic_mbps = 80.0 if inject_surge else self.base_traffic_mbps
        self.step_count = 0
        self._update_network_dynamics()
        return self.get_state()

    def step(self, action: AgentAction) -> Tuple[Dict[str, Any], float, bool, Dict[str, Any]]:
        """
        Thá»±c thi má»™t bÆ°á»›c hÃ nh Ä‘á»™ng (Action A1 - A6) vÃ  tráº£ vá»:
        (next_state, reward, done, info)
        """
        self.step_count += 1

        # 1. Ãp dá»¥ng chiáº¿n lÆ°á»£c Äá»‹nh tuyáº¿n (Routing Strategy)
        if action in (AgentAction.A4, AgentAction.A5, AgentAction.A6):
            # Báº» sang Path B (tuyáº¿n tá»‘i Æ°u nháº¥t vá»›i bÄƒng thÃ´ng 50 Mbps)
            self.current_path = NetworkPaths.PATH_B

        # 2. Ãp dá»¥ng chiáº¿n lÆ°á»£c BÄƒng thÃ´ng (Bandwidth Strategy)
        path_cap = NetworkPaths.CAPACITY_MBPS[self.current_path]
        if action in (AgentAction.A2, AgentAction.A5):
            # TÄƒng bÄƒng thÃ´ng (+20%)
            self.current_bw_quota_mbps = min(path_cap * 1.2, 100.0)
        elif action in (AgentAction.A3, AgentAction.A4):
            # Giáº£m bÄƒng thÃ´ng (-20% / -30% qua OpenFlow Meter)
            reduction = 0.3 if action == AgentAction.A4 else 0.2
            self.current_bw_quota_mbps = max(path_cap * (1.0 - reduction), 5.0)
        else:
            # Maintain
            self.current_bw_quota_mbps = path_cap

        # 3. Cáº­p nháº­t Ä‘á»™ng há»c máº¡ng (QoS Metrics)
        self._update_network_dynamics()

        # 4. TÃ­nh toÃ¡n pháº§n thÆ°á»Ÿng 2 cáº¥p (Tailored 2-Tier Reward)
        reward, meta = reward_engine.compute_reward(
            delay_ms=self.delay_ms,
            packet_loss_pct=self.packet_loss_pct,
            jitter_ms=self.jitter_ms,
            utilization_pct=self.utilization_pct,
            action=action
        )

        done = self.step_count >= 200
        return self.get_state(), reward, done, meta

    def _update_network_dynamics(self):
        """TÃ­nh toÃ¡n delay, loss, jitter, utilization dá»±a trÃªn lÆ°u lÆ°á»£ng, Meter QoS vÃ  dung lÆ°á»£ng tuyáº¿n."""
        noise = random.uniform(-1.0, 1.0)
        effective_load = max(self.incoming_traffic_mbps + noise, 1.0)

        physical_cap = NetworkPaths.CAPACITY_MBPS[self.current_path]
        meter_cap = self.current_bw_quota_mbps
        base_delay = 10.0 if self.current_path == NetworkPaths.PATH_B else (20.0 if self.current_path == NetworkPaths.PATH_A else 30.0)

        # LÆ°u lÆ°á»£ng Ä‘Æ°á»£c phÃ©p qua Meter Table
        admitted_traffic = min(effective_load, meter_cap)
        meter_dropped = max(effective_load - meter_cap, 0.0)

        # Má»©c táº£i trÃªn liÃªn káº¿t váº­t lÃ½
        self.utilization_pct = min((admitted_traffic / physical_cap) * 100.0, 150.0)
        self.throughput_mbps = min(admitted_traffic, physical_cap)

        # Náº¿u lÆ°u lÆ°á»£ng vÃ o liÃªn káº¿t vÆ°á»£t quÃ¡ dung lÆ°á»£ng váº­t lÃ½ -> Ngháº½n buffer
        if admitted_traffic > physical_cap:
            overload_ratio = (admitted_traffic - physical_cap) / physical_cap
            self.delay_ms = base_delay + overload_ratio * 120.0 + random.uniform(5.0, 15.0)
            link_loss = min(overload_ratio * 15.0, 20.0)
            self.jitter_ms = 15.0 + overload_ratio * 35.0 + random.uniform(2.0, 5.0)
        else:
            # ÄÆ°á»ng truyá»n thÃ´ng suá»‘t, buffer khÃ´ng bá»‹ trÃ n
            load_factor = admitted_traffic / physical_cap
            self.delay_ms = base_delay + load_factor * 15.0 + random.uniform(0.5, 2.0)
            link_loss = 0.0
            self.jitter_ms = random.uniform(2.0, 8.0)

        # Tá»•ng máº¥t gÃ³i (%) = Máº¥t gÃ³i trÃªn liÃªn káº¿t + Tá»· lá»‡ drop táº¡i Meter
        total_loss_bytes = meter_dropped + (admitted_traffic * (link_loss / 100.0))
        self.packet_loss_pct = round(min((total_loss_bytes / effective_load) * 100.0, 25.0), 2)

    def set_traffic_load(self, traffic_mbps: float):
        """Äiá»u chá»‰nh má»©c lÆ°u lÆ°á»£ng bÆ¡m vÃ o mÃ´i trÆ°á»ng (vÃ­ dá»¥ kÃ­ch hoáº¡t surge 100 Mbps)."""
        self.incoming_traffic_mbps = traffic_mbps
        self._update_network_dynamics()

    def get_state(self) -> Dict[str, Any]:
        """Láº¥y toÃ n bá»™ thÃ´ng tin tráº¡ng thÃ¡i máº¡ng hiá»‡n táº¡i."""
        return {
            "current_path": self.current_path,
            "delay_ms": round(self.delay_ms, 2),
            "packet_loss_pct": round(self.packet_loss_pct, 2),
            "jitter_ms": round(self.jitter_ms, 2),
            "throughput_mbps": round(self.throughput_mbps, 2),
            "utilization_pct": round(self.utilization_pct, 2),
            "bw_quota_mbps": round(self.current_bw_quota_mbps, 2),
            "step_count": self.step_count
        }

