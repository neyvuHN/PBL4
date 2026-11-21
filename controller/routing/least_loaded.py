"""
================================================================================
Least-Loaded Dynamic Routing Strategy (Baseline 1)
================================================================================
Chiến lược định tuyến động theo tải thấp nhất (Least-Loaded / Least Bottleneck First):
- Đo đạc thông lượng thực tế (Mbps) qua OpenFlow Port Stats.
- Đánh giá tất cả các ứng viên loop-free và chọn tuyến có độ nghẽn thắt cổ chai nhỏ nhất (min max Util).
- Khi hòa nhau, chọn tuyến có băng thông còn trống lớn nhất (max residual BW).
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
- Principle VIII.1 & VIII.2: Tuyệt đối không hardcode, không silent fallback qua dict.get.
- Principle VIII.8 & X: Ném ngoại lệ tường minh khi thiếu dữ liệu metadata (link, capacity, cost).
"""

import logging
from typing import List, Optional, Any, Tuple
from controller.routing.base import BaseRoutingStrategy

logger = logging.getLogger("LeastLoadedRoutingStrategy")


class LeastLoadedRoutingStrategy(BaseRoutingStrategy):
    """Chiến lược định tuyến động theo tải thắt cổ chai thấp nhất."""

    def __init__(self, max_extra_hops: int = 1):
        self.max_extra_hops = max_extra_hops

    @property
    def name(self) -> str:
        return "Least-Loaded Dynamic Routing"

    def evaluate_path(self, path: List[int], context: Any) -> Tuple[float, float, int]:
        """
        Đánh giá các chỉ số tải trên tuyến đường:
        Returns: Tuple[max_util, min_residual_bw, total_ospf_cost]
        Fail-fast bằng KeyError khi liên kết thiếu cổng, thiếu dung lượng hoặc thiếu OSPF Cost.
        """
        if len(path) <= 1:
            return 0.0, float('inf'), 0

        links = getattr(context, "links", {})
        link_capacities = getattr(context, "link_capacities", {})
        port_bw_map = getattr(context, "port_bandwidth_map", {})
        link_costs = getattr(context, "link_costs", {})

        max_util = 0.0
        min_residual = float('inf')
        total_cost = 0

        for i in range(len(path) - 1):
            u = path[i]
            v = path[i + 1]
            out_port = links.get((u, v))
            cap = link_capacities.get((u, v))

            # Tuân thủ Principle VIII.2 & VIII.8: Không âm thầm nuốt lỗi bằng return float('inf')
            if out_port is None:
                err_msg = (
                    f"[LeastLoadedStrategy CRITICAL ERROR] Liên kết ({u}, {v}) không tồn tại trong danh sách links "
                    f"của controller trên tuyến {path}! Principle VIII nghiêm cấm nuốt lỗi âm thầm."
                )
                logger.error(err_msg)
                raise KeyError(err_msg)

            if cap is None or cap <= 0:
                err_msg = (
                    f"[LeastLoadedStrategy CRITICAL ERROR] Thiếu hoặc sai thông số dung lượng băng thông cho liên kết "
                    f"({u}, {v}) trên tuyến {path} (cap={cap})! Principle VIII & X cấm silent fallback."
                )
                logger.error(err_msg)
                raise KeyError(err_msg)

            # Principle VIII: Bắt KeyError khi allow_fallback=False để không nuốt lỗi ngầm
            try:
                current_bw = self.get_port_metric(port_bw_map, u, out_port, default_val=0.0, allow_fallback=True)
            except KeyError as e:
                logger.error(f"[LeastLoadedStrategy CRITICAL ERROR] Không thể đọc telemetry cho ({u}, {v}): {e}")
                raise e
            util = current_bw / float(cap)
            residual = max(0.0, float(cap) - current_bw)

            if util > max_util:
                max_util = util
            if residual < min_residual:
                min_residual = residual

            # Tuân thủ Principle VIII.2 & Anti-Patterns Mục 1: Cấm tuyệt đối fallback cost = 1 qua dict.get
            if (u, v) not in link_costs:
                err_msg = (
                    f"[LeastLoadedStrategy CRITICAL ERROR] Thiếu thông số OSPF Cost cho liên kết ({u}, {v}) trên tuyến {path}! "
                    f"Principle VIII.2 nghiêm cấm tuyệt đối gán trọng số mặc định (default=1). "
                    f"Yêu cầu cấu hình đầy đủ link_costs trong metadata!"
                )
                logger.error(err_msg)
                raise KeyError(err_msg)

            total_cost += link_costs[(u, v)]

        return max_util, min_residual, total_cost

    def calculate_path(self, src_dpid: int, dst_dpid: int, context: Any) -> Optional[List[int]]:
        """Tính toán tuyến đường loop-free có độ nghẽn nhỏ nhất (Least Bottleneck First)."""
        if src_dpid == dst_dpid:
            return [src_dpid]

        links = getattr(context, "links", {})
        candidates = self.get_candidate_paths(src_dpid, dst_dpid, links)
        if not candidates:
            return None

        evaluated = []
        for p in candidates:
            max_u, min_res, cost = self.evaluate_path(p, context)
            evaluated.append((max_u, -min_res, cost, len(p), p))

        # Thứ tự ưu tiên: min max_util -> max min_residual -> min total_cost -> min hops
        evaluated.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        return evaluated[0][4]
