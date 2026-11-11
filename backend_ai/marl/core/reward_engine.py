"""
Tailored 2-Tier Reward Engine
Hiá»‡n thá»±c hÃ³a chÃ­nh xÃ¡c cáº¥u trÃºc hÃ m thÆ°á»Ÿng 2 cáº¥p (Tier 1 Base QoS vÃ  Tier 2 Action-Sensitive)
theo Ä‘áº·c táº£ trong bÃ i bÃ¡o khoa há»c.
"""

from typing import Dict, Any, Tuple
from backend_ai.marl.core.definitions import AgentAction, QoSThresholds

class TailoredRewardEngine:
    """
    Äá»™ng cÆ¡ tÃ­nh toÃ¡n pháº§n thÆ°á»Ÿng 2 cáº¥p (Two-Tier Tailored Reward Function):
    - Cáº¥p 1 (Tier 1): ThÆ°á»Ÿng cháº¥t lÆ°á»£ng dá»‹ch vá»¥ máº¡ng cÆ¡ sá»Ÿ (Base QoS Reward: +6, +5, +4, +1).
    - Cáº¥p 2 (Tier 2): ThÆ°á»Ÿng Ä‘iá»u chá»‰nh nháº¡y cáº£m vá»›i hÃ nh Ä‘á»™ng (Action-Sensitive: +4, +3, 0, +5, +1).
    """

    def __init__(self, thresholds: QoSThresholds = QoSThresholds()):
        self.th = thresholds

    def compute_reward(
        self,
        delay_ms: float,
        packet_loss_pct: float,
        jitter_ms: float,
        utilization_pct: float,
        action: AgentAction
    ) -> Tuple[float, Dict[str, Any]]:
        """
        TÃ­nh toÃ¡n tá»•ng pháº§n thÆ°á»Ÿng R = R_base + R_action vÃ  tráº£ vá» metadata giáº£i trÃ¬nh.
        """
        # ======================================================================
        # Cáº¤P 1: TIER 1 - BASE QOS REWARD
        # ======================================================================
        is_severe = (delay_ms > self.th.DELAY_CONGESTED_MS) or (utilization_pct > self.th.UTIL_CONGESTED_PCT)
        is_high_qos = (
            (delay_ms < self.th.DELAY_EXCELLENT_MS) and
            (packet_loss_pct < self.th.LOSS_EXCELLENT_PCT) and
            (jitter_ms < self.th.JITTER_EXCELLENT_MS) and
            (utilization_pct < self.th.UTIL_NORMAL_PCT)
        )
        is_moderate = (delay_ms < self.th.DELAY_MODERATE_MS) and (packet_loss_pct < self.th.LOSS_CONGESTED_PCT)

        if is_severe:
            r_base = 1.0
            qos_tier = "Severe Congestion"
        elif is_high_qos:
            r_base = 6.0
            qos_tier = "High QoS"
        elif is_moderate:
            r_base = 5.0
            qos_tier = "Moderate Degradation"
        else:
            r_base = 4.0
            qos_tier = "Acceptable Condition"

        # ======================================================================
        # Cáº¤P 2: TIER 2 - ACTION-SENSITIVE ADJUSTMENTS
        # ======================================================================
        is_congested_context = (delay_ms > self.th.DELAY_MODERATE_MS) or (packet_loss_pct > self.th.LOSS_CONGESTED_PCT)

        r_action = 0.0
        action_reason = ""

        if is_congested_context:
            # Khi phÃ¡t hiá»‡n táº¯c ngháº½n: ThÆ°á»Ÿng cao cho hÃ nh Ä‘á»™ng thÃ­ch á»©ng (Adaptive), pháº¡t sá»± thá»¥ Ä‘á»™ng
            if action in (AgentAction.A4, AgentAction.A5, AgentAction.A6):
                # Rerouting hÃ nh Ä‘á»™ng giáº£i cá»©u máº¡ng tá»©c thÃ¬
                r_action += 4.0
                action_reason = "Adaptive Reroute under Congestion (+4)"
            elif action == AgentAction.A3:
                # Giáº£m bÄƒng thÃ´ng Ä‘á»ƒ háº¡ buffer
                r_action += 3.0
                action_reason = "Adaptive Rate Throttling under Congestion (+3)"
            elif action == AgentAction.A1:
                # Thá»¥ Ä‘á»™ng giá»¯ nguyÃªn Ä‘Æ°á»ng khi Ä‘ang ngháº½n
                r_action += 0.0
                action_reason = "Passive Strategy under Congestion (0)"
            elif action == AgentAction.A2:
                # NÃ¢ng bÄƒng thÃ´ng khi Ä‘ang ngháº½n lÃ  sai láº§m nghiÃªm trá»ng
                r_action -= 2.0
                action_reason = "Harmful Increase under Congestion (-2)"
        else:
            # Khi máº¡ng Ä‘ang á»•n Ä‘á»‹nh / bÃ¬nh thÆ°á»ng: Khuyáº¿n khÃ­ch báº£o toÃ n Ä‘Æ°á»ng truyá»n (Stability)
            if action in (AgentAction.A1, AgentAction.A2):
                r_action += 5.0
                action_reason = "Preserving Stable Route (+5)"
            else:
                # Chuyá»ƒn tuyáº¿n hoáº·c giáº£m bÄƒng thÃ´ng khÃ´ng cáº§n thiáº¿t khi máº¡ng Ä‘ang tá»‘t
                r_action += 1.0
                action_reason = "Unnecessary Action under Normal Conditions (+1)"

        total_reward = r_base + r_action

        meta = {
            "total_reward": round(total_reward, 2),
            "r_base": r_base,
            "r_action": r_action,
            "qos_tier": qos_tier,
            "action_reason": action_reason,
            "delay_ms": delay_ms,
            "loss_pct": packet_loss_pct,
            "jitter_ms": jitter_ms,
            "util_pct": utilization_pct,
            "action_id": int(action)
        }

        return total_reward, meta


reward_engine = TailoredRewardEngine()

