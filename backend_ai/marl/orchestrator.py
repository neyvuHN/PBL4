"""
MARL Real-Time Closed-Loop Orchestrator
Äiá»u phá»‘i vÃ²ng láº·p khÃ©p kÃ­n thá»i gian thá»±c:
Telemetry -> Agent 1 (Classifier) -> Agent 2 (DQN Decision) -> SDN Actuator (FlowMod & Meter QoS).
"""

import time
from typing import Dict, Any, List
from backend_ai.marl.core.definitions import (
    CongestionLevel,
    CongestionClass,
    AgentAction,
    NetworkPaths
)
from backend_ai.marl.core.classifier_agent import CongestionClassifierAgent
from backend_ai.marl.core.decision_agent import DQNDecisionAgent
from backend_ai.marl.core.reward_engine import reward_engine
from controller.flow_manager import FlowManager


class MarlOrchestrator:
    """
    Bá»™ Ä‘iá»u phá»‘i tá»± trá»‹ trung tÃ¢m sá»­ dá»¥ng kiáº¿n trÃºc MARL 2 tÃ¡c nhÃ¢n (Figure 1 & Table 1).
    """

    def __init__(self, mode: str = "PAPER_GUIDED", ryu_base_url: str = "http://localhost:8080"):
        self.mode = mode  # "PAPER_GUIDED", "TRAINING", "EVAL_MODEL"
        self.classifier_agent = CongestionClassifierAgent()
        self.decision_agent = DQNDecisionAgent()
        self.flow_manager = FlowManager(ryu_base_url=ryu_base_url)

        # Tráº¡ng thÃ¡i máº¡ng theo dÃµi ná»™i bá»™
        self.current_path = NetworkPaths.PATH_A
        self.current_meter_rate_mbps = NetworkPaths.CAPACITY_MBPS[NetworkPaths.PATH_A]

        # Lá»‹ch sá»­ quyáº¿t Ä‘á»‹nh gáº§n nháº¥t phá»¥c vá»¥ Dashboard & WebSocket
        self.history: List[Dict[str, Any]] = []
        self.last_decision: Dict[str, Any] = {
            "timestamp": time.time(),
            "congestion_class": CongestionClass.EFFICIENT.value,
            "congestion_level": CongestionLevel.LOW.value,
            "action_id": int(AgentAction.A1),
            "action_name": "A1",
            "action_desc": "Maintain bandwidth, keep current path",
            "active_path": self.current_path,
            "reward": 11.0,
            "qos_tier": "High QoS",
            "actuated": False
        }
        self.total_decisions = 0

    def process_telemetry(
        self,
        delay_ms: float,
        loss_pct: float,
        jitter_ms: float,
        throughput_mbps: float,
        utilization_pct: float
    ) -> Dict[str, Any]:
        """
        Nháº­n sá»‘ liá»‡u giÃ¡m sÃ¡t vÃ  kÃ­ch hoáº¡t chu trÃ¬nh ra quyáº¿t Ä‘á»‹nh & thá»±c thi:
        1. Agent 1 phÃ¢n loáº¡i tráº¡ng thÃ¡i táº¯c ngháº½n.
        2. Agent 2 lá»±a chá»n hÃ nh Ä‘á»™ng Ä‘iá»u phá»‘i tá»‘i Æ°u (A1 - A6).
        3. TÃ­nh toÃ¡n reward theo hÃ m thÆ°á»Ÿng 2 cáº¥p.
        4. Thá»±c thi xuá»‘ng Switch qua OpenFlow FlowMod vÃ  Meter Table QoS.
        """
        self.total_decisions += 1
        now = time.time()

        # ----------------------------------------------------------------------
        # BÆ¯á»šC 1: AGENT 1 - PHÃ‚N LOáº I Táº®C NGHáº¼N
        # ----------------------------------------------------------------------
        cls_result = self.classifier_agent.classify(
            delay_ms=delay_ms,
            loss_pct=loss_pct,
            jitter_ms=jitter_ms,
            explore=(self.mode == "TRAINING")
        )
        c_class = cls_result["congestion_class"]
        c_level = cls_result["congestion_level"]

        # ----------------------------------------------------------------------
        # BÆ¯á»šC 2: AGENT 2 - RA QUYáº¾T Äá»ŠNH ÄIá»€U PHá»I (DQN)
        # ----------------------------------------------------------------------
        dec_result = self.decision_agent.select_action(
            congestion_level=c_level,
            congestion_class=c_class,
            delay_ms=delay_ms,
            loss_pct=loss_pct,
            jitter_ms=jitter_ms,
            throughput_mbps=throughput_mbps,
            utilization_pct=utilization_pct,
            current_path=self.current_path,
            mode=self.mode
        )
        action_id = dec_result["action_id"]
        action_enum = AgentAction(action_id)

        # ----------------------------------------------------------------------
        # BÆ¯á»šC 3: TÃNH THÆ¯á»žNG 2 Cáº¤P (REWARD EVALUATION)
        # ----------------------------------------------------------------------
        reward, r_meta = reward_engine.compute_reward(
            delay_ms=delay_ms,
            packet_loss_pct=loss_pct,
            jitter_ms=jitter_ms,
            utilization_pct=utilization_pct,
            action=action_enum
        )

        # ----------------------------------------------------------------------
        # BÆ¯á»šC 4: THá»°C THI XUá»NG DATA PLANE (SDN ACTUATION)
        # ----------------------------------------------------------------------
        actuated = False
        target_path_applied = self.current_path

        # A. Xá»­ lÃ½ Äá»‹nh Tuyáº¿n (FlowMod Rerouting)
        if dec_result["reroute"]:
            target_path = dec_result["target_path"]
            if target_path and target_path != self.current_path:
                target_port = NetworkPaths.PORT_MAP.get(target_path, 3)
                # Báº» luá»“ng táº¡i Switch biÃªn s12 (Remote Site A) vÃ  s14 (Remote Site B)
                self.flow_manager.reroute_path(dpid="12", target_port=target_port)
                self.flow_manager.reroute_path(dpid="14", target_port=target_port)
                self.flow_manager.reroute_path(dpid="1", target_port=target_port)
                self.current_path = target_path
                target_path_applied = target_path
                actuated = True

        # B. Xá»­ lÃ½ BÄƒng ThÃ´ng (OpenFlow Meter QoS)
        bw_delta = dec_result["bw_delta_ratio"]
        if abs(bw_delta) > 0.01:
            base_cap = NetworkPaths.CAPACITY_MBPS.get(self.current_path, 20.0)
            new_rate = max(round(base_cap * (1.0 + bw_delta), 1), 5.0)
            self.current_meter_rate_mbps = new_rate
            # Ãp dá»¥ng Meter QoS ID=1 trÃªn Switch biÃªn s12 & s14
            self.flow_manager.set_meter_qos(dpid="12", meter_id=1, rate_limit_mbps=new_rate)
            self.flow_manager.set_meter_qos(dpid="14", meter_id=1, rate_limit_mbps=new_rate)
            actuated = True

        # ----------------------------------------------------------------------
        # BÆ¯á»šC 5: LÆ¯U TRá»® VÃ€ PHáº¢N Há»’I
        # ----------------------------------------------------------------------
        record = {
            "timestamp": now,
            "decision_index": self.total_decisions,
            "telemetry": {
                "delay_ms": delay_ms,
                "loss_pct": loss_pct,
                "jitter_ms": jitter_ms,
                "throughput_mbps": throughput_mbps,
                "utilization_pct": utilization_pct,
            },
            "agent_1": {
                "state_name": cls_result["state_name"],
                "congestion_class": c_class,
                "congestion_level": c_level,
            },
            "agent_2": {
                "action_id": action_id,
                "action_name": dec_result["action_name"],
                "description": dec_result["description"],
                "bw_strategy": dec_result["bw_strategy"],
                "routing_strategy": dec_result["routing_strategy"],
                "reroute": dec_result["reroute"],
                "q_values": dec_result["q_values"],
            },
            "reward": {
                "total": reward,
                "r_base": r_meta["r_base"],
                "r_action": r_meta["r_action"],
                "qos_tier": r_meta["qos_tier"],
                "reason": r_meta["action_reason"]
            },
            "network_status": {
                "active_path": self.current_path,
                "meter_rate_mbps": self.current_meter_rate_mbps,
                "actuated": actuated,
                "mode": self.mode
            }
        }

        self.last_decision = record
        self.history.append(record)
        if len(self.history) > 50:
            self.history.pop(0)

        return record

    def get_status(self) -> Dict[str, Any]:
        """Láº¥y tráº¡ng thÃ¡i tá»•ng quan cá»§a MARL Orchestrator."""
        return {
            "orchestrator_mode": self.mode,
            "total_decisions": self.total_decisions,
            "current_path": self.current_path,
            "meter_rate_mbps": self.current_meter_rate_mbps,
            "last_decision": self.last_decision,
            "recent_history_count": len(self.history)
        }

    def set_mode(self, new_mode: str):
        """Thay Ä‘á»•i cháº¿ Ä‘á»™ Ä‘iá»u phá»‘i: PAPER_GUIDED, TRAINING, EVAL_MODEL."""
        valid_modes = ["PAPER_GUIDED", "TRAINING", "EVAL_MODEL"]
        if new_mode in valid_modes:
            self.mode = new_mode
            return True
        return False


marl_orchestrator = MarlOrchestrator()

