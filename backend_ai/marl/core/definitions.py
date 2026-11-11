"""
MARL Definitions & Constants
Đặc tả toàn bộ không gian trạng thái, nhãn phân loại, hành động tổng hợp (A1 - A6)
và các ngưỡng QoS theo bài báo khoa học (Figure 1 & Table 1).
"""

from enum import Enum, IntEnum
from typing import Dict, Any


class CongestionClass(str, Enum):
    """4 nhãn phân loại tắc nghẽn của Agent 1 (Figure 1)."""
    EFFICIENT = "Efficient"
    LOSS_DEGRADED = "Loss-degraded"
    DELAY_DEGRADED = "Delay-degraded"
    CONGESTED = "Congested"


class CongestionLevel(str, Enum):
    """3 cấp độ nghẽn chuyển tiếp từ Agent 1 sang Agent 2."""
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"


class Agent1State(str, Enum):
    """4 trạng thái nội bộ của Agent 1 dựa trên trễ, mất gói và jitter (Figure 1)."""
    STATE_1 = "Low Packet Loss and Low Delay and Low Jitter"
    STATE_2 = "High Packet Loss and Low Delay and Low Jitter"
    STATE_3 = "Low Packet Loss and High Delay and High Jitter"
    STATE_4 = "High Packet Loss and High Delay and High Jitter"


class AgentAction(IntEnum):
    """6 hành động tổng hợp của Agent 2 (Figure 1 & Table 1)."""
    A1 = 0  # Maintain bandwidth + Keep current path
    A2 = 1  # Increase bandwidth + Keep current path
    A3 = 2  # Decrease bandwidth + Evaluate alternative path
    A4 = 3  # Decrease bandwidth + Reroute to new path
    A5 = 4  # Increase bandwidth + Reroute to optimal path
    A6 = 5  # Maintain bandwidth + Reroute immediately


ACTION_METADATA: Dict[int, Dict[str, Any]] = {
    AgentAction.A1: {
        "name": "A1",
        "description": "Maintain bandwidth, keep current path",
        "bw_strategy": "Maintain",
        "routing_strategy": "Keep current",
        "congestion_class": [CongestionLevel.LOW],
        "bw_delta_ratio": 0.0,
        "reroute": False,
        "target_path": None,
    },
    AgentAction.A2: {
        "name": "A2",
        "description": "Increase bandwidth, keep current path",
        "bw_strategy": "Increase",
        "routing_strategy": "Keep current",
        "congestion_class": [CongestionLevel.LOW],
        "bw_delta_ratio": 0.20,  # +20% Meter rate
        "reroute": False,
        "target_path": None,
    },
    AgentAction.A3: {
        "name": "A3",
        "description": "Decrease bandwidth, evaluate alternative path",
        "bw_strategy": "Decrease",
        "routing_strategy": "Evaluate alternative",
        "congestion_class": [CongestionLevel.MODERATE],
        "bw_delta_ratio": -0.20,  # -20% Meter rate
        "reroute": False,  # Thăm dò probe, chưa bẻ tức thì
        "target_path": None,
    },
    AgentAction.A4: {
        "name": "A4",
        "description": "Decrease bandwidth, reroute to new path",
        "bw_strategy": "Decrease",
        "routing_strategy": "Reroute to new",
        "congestion_class": [CongestionLevel.HIGH],
        "bw_delta_ratio": -0.30,  # -30% Meter rate
        "reroute": True,
        "target_path": "PATH_B",  # Bẻ sang tuyến Path B (50 Mbps)
    },
    AgentAction.A5: {
        "name": "A5",
        "description": "Increase bandwidth, reroute to optimal path",
        "bw_strategy": "Increase",
        "routing_strategy": "Optimal reroute",
        "congestion_class": [CongestionLevel.LOW],
        "bw_delta_ratio": 0.20,
        "reroute": True,
        "target_path": "PATH_B",  # Tuyến tối ưu nhất trong topo
    },
    AgentAction.A6: {
        "name": "A6",
        "description": "Maintain bandwidth, reroute immediately",
        "bw_strategy": "Maintain",
        "routing_strategy": "Immediate reroute",
        "congestion_class": [CongestionLevel.MODERATE, CongestionLevel.HIGH],
        "bw_delta_ratio": 0.0,
        "reroute": True,
        "target_path": "PATH_B",  # Chuyển tức thì
    },
}


class QoSThresholds:
    """Các ngưỡng định lượng QoS trích xuất từ bài báo khoa học."""
    # Độ trễ (ms)
    DELAY_EXCELLENT_MS = 70.0
    DELAY_MODERATE_MS = 120.0
    DELAY_CONGESTED_MS = 150.0

    # Tỷ lệ mất gói (%)
    LOSS_EXCELLENT_PCT = 1.0
    LOSS_CONGESTED_PCT = 2.0

    # Độ biến thiên trễ (Jitter - ms)
    JITTER_EXCELLENT_MS = 20.0

    # Mức tải đường truyền liên kết (Utilization %)
    UTIL_NORMAL_PCT = 80.0
    UTIL_CONGESTED_PCT = 95.0


class NetworkPaths:
    """Đặc tả 3 tuyến SDN Multipath WAN trong Mininet topo_v1."""
    PATH_A = "PATH_A"          # Switch s15: 20 Mbps, Delay 20ms (Port 2 tại Edge Switch)
    PATH_B = "PATH_B"          # Switch s16: 50 Mbps, Delay 10ms (Port 3 tại Edge Switch - Optimal)
    PATH_BACKUP = "PATH_BACKUP"# Switch s17: 10 Mbps, Delay 30ms (Port 4 tại Edge Switch - Recovery)

    PORT_MAP = {
        PATH_A: 2,
        PATH_B: 3,
        PATH_BACKUP: 4
    }

    CAPACITY_MBPS = {
        PATH_A: 20.0,
        PATH_B: 50.0,
        PATH_BACKUP: 10.0
    }
