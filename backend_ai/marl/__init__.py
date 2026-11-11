"""
PBL4 MARL Module
Multi-Agent Reinforcement Learning for Data-Driven SDN Congestion Mitigation & Intelligent Routing.
Agent 1: Q-Learning Congestion Classifier (Figure 1)
Agent 2: Deep Q-Network (DQN) Decision Maker (Figure 1, Table 1)
"""

from backend_ai.marl.core.definitions import (
    CongestionClass,
    CongestionLevel,
    AgentAction,
    Agent1State,
    QoSThresholds
)
from backend_ai.marl.core.reward_engine import TailoredRewardEngine, reward_engine
from backend_ai.marl.core.dqn_model import DQNetwork
from backend_ai.marl.core.classifier_agent import CongestionClassifierAgent
from backend_ai.marl.core.decision_agent import DQNDecisionAgent
from backend_ai.marl.orchestrator import MarlOrchestrator, marl_orchestrator

__all__ = [
    "CongestionClass",
    "CongestionLevel",
    "AgentAction",
    "Agent1State",
    "QoSThresholds",
    "TailoredRewardEngine",
    "reward_engine",
    "DQNetwork",
    "CongestionClassifierAgent",
    "DQNDecisionAgent",
    "MarlOrchestrator",
    "marl_orchestrator",
]

