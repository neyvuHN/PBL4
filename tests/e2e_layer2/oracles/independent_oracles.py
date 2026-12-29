"""
Independent Test Oracles - Tính toán kết quả kỳ vọng độc lập
Tuyệt đối không import hoặc sử dụng code của backend_ai:
- CostOracle: Tính Cost = alpha * (U) + beta * (D / sla) + gamma * loss
- FlowModOracle: Tự suy diễn 5-tuple Forward và Reverse
"""

from typing import Dict, Any, List, Tuple


class CostOracle:
    """Oracle tính toán chi phí tuyến độc lập theo công thức lý thuyết."""

    @staticmethod
    def calculate_cost(
        bandwidth_demand: float,
        capacity_mbps: float,
        delay_ms: float,
        loss_rate: float = 0.0,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2,
        sla_max_delay_ms: float = 40.0
    ) -> float:
        """
        Cost(p) = alpha * (Demand / Capacity) + beta * (Delay / SLA_Delay) + gamma * Loss
        Tổng trọng số alpha + beta + gamma = 1.0
        """
        u = bandwidth_demand / capacity_mbps if capacity_mbps > 0 else 999.0
        d = delay_ms / sla_max_delay_ms if sla_max_delay_ms > 0 else 999.0
        l = loss_rate / 100.0 if loss_rate > 1.0 else loss_rate
        return round(alpha * u + beta * d + gamma * l, 4)


class FlowModOracle:
    """Oracle suy diễn OpenFlow 1.3 FlowMod rules đối xứng 2 chiều độc lập."""

    @staticmethod
    def invert_5tuple(match_fields: Dict[str, Any]) -> Dict[str, Any]:
        """Đảo ngược 5-tuple độc lập cho luồng chiều về."""
        rev = dict(match_fields)
        if "ipv4_src" in match_fields and "ipv4_dst" in match_fields:
            rev["ipv4_src"] = match_fields["ipv4_dst"]
            rev["ipv4_dst"] = match_fields["ipv4_src"]
        if "tcp_src" in match_fields and "tcp_dst" in match_fields:
            rev["tcp_src"] = match_fields["tcp_dst"]
            rev["tcp_dst"] = match_fields["tcp_src"]
        elif "tcp_dst" in match_fields:
            rev["tcp_src"] = match_fields["tcp_dst"]
            rev.pop("tcp_dst", None)
        elif "tcp_src" in match_fields:
            rev["tcp_dst"] = match_fields["tcp_src"]
            rev.pop("tcp_src", None)
        return rev
