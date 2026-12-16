"""
================================================================================
Base Routing Strategy Interface for SDN Controller
================================================================================
Định nghĩa giao diện (Interface / Abstract Base Class) cho tất cả các chiến lược
định tuyến trong hệ thống SDN Orchestrator (Strategy Pattern).
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
- Principle VIII: Cấm hardcode, cấm silent fallback, cấm mock data.
"""

import logging
from abc import ABC, abstractmethod
from collections import deque
from typing import List, Optional, Any

logger = logging.getLogger("BaseRoutingStrategy")


class BaseRoutingStrategy(ABC):
    """Lớp cơ sở trừu tượng cho tất cả các giải thuật định tuyến SDN."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Tên định danh của chiến lược định tuyến."""
        pass

    @abstractmethod
    def calculate_path(self, src_dpid: int, dst_dpid: int, context: Any) -> Optional[List[int]]:
        """
        Tính toán đường đi từ switch nguồn (src_dpid) sang switch đích (dst_dpid).
        
        Args:
            src_dpid: ID switch nguồn (int 1..17).
            dst_dpid: ID switch đích (int 1..17).
            context: Tham chiếu tới Controller instance (để truy cập self.links,
                     self.link_costs, self.port_bandwidth_map, datapaths,...).
                     
        Returns:
            Danh sách các switch DPID đại diện cho đường đi [src, ..., dst] hoặc None.
        """
        pass

    def get_candidate_paths(
        self,
        src_dpid: int,
        dst_dpid: int,
        links: dict,
        max_extra_hops: Optional[int] = None
    ) -> List[List[int]]:
        """
        Tìm kiếm toàn bộ các đường đi loop-free trong phạm vi (shortest + max_extra_hops).
        Thuật toán duyệt đồ thị BFS dùng chung cho các chiến lược định tuyến đa tuyến (DRY Principle).
        """
        if src_dpid == dst_dpid:
            return [[src_dpid]]

        effective_extra_hops = max_extra_hops if max_extra_hops is not None else getattr(self, "max_extra_hops", 1)

        adj = {}
        for (u, v) in links.keys():
            if u not in adj:
                adj[u] = []
            adj[u].append(v)

        queue = deque([[src_dpid]])
        shortest_len = None
        candidates = []

        while queue:
            path = queue.popleft()
            curr = path[-1]

            if shortest_len is not None and len(path) > shortest_len + effective_extra_hops:
                continue

            if curr == dst_dpid:
                if shortest_len is None:
                    shortest_len = len(path)
                candidates.append(path)
                continue

            for nxt in adj.get(curr, []):
                if nxt not in path:
                    queue.append(path + [nxt])

        return candidates

    @staticmethod
    def get_port_metric(
        metric_map: Optional[dict],
        dpid: int,
        port_no: int,
        default_val: float = 0.0,
        allow_fallback: bool = False
    ) -> float:
        """
        Tra cứu chỉ số cổng hỗ trợ đa hình: Tuple (u, port) hoặc Chuỗi 'u_port' / 'su_port'.
        Tuân thủ Principle IX.3 (Type & DPID Polymorphism Normalization) và Principle VIII.8.
        MẶC ĐỊNH allow_fallback=False (Tuân thủ nghiêm ngặt Principle VIII: No Silent Fallback).
        Nếu metric_map rỗng hoặc không tìm thấy cổng:
        - Ném KeyError nếu allow_fallback=False.
        - Ghi log WARNING tường minh trước khi fallback về default_val nếu allow_fallback=True.
        """
        if not metric_map:
            if not allow_fallback:
                err_msg = f"[Telemetry Error] metric_map rỗng hoặc None khi tra cứu chỉ số cho s{dpid}:{port_no}"
                logger.error(err_msg)
                raise KeyError(err_msg)
            # WARNING: HARDCODED / MOCK / FALLBACK - Fallback to default_val when metric_map is empty to avoid cascading routing failures
            logger.warning(
                f"[Telemetry Fallback] metric_map đang rỗng khi tra cứu s{dpid}:{port_no}. "
                f"Fallback về giá trị mặc định {default_val} theo Principle VIII.8."
            )
            return float(default_val)

        val = metric_map.get((dpid, port_no))
        if val is None:
            val = metric_map.get(f"{dpid}_{port_no}")
        if val is None:
            val = metric_map.get(f"s{dpid}_{port_no}")
        if val is None:
            try:
                from network.dpid_utils import parse_dpid as _parse_dpid
                _, _, sw_name = _parse_dpid(dpid)
                val = metric_map.get(f"{sw_name}_{port_no}")
            except Exception as e:
                logger.debug(f"[BaseRoutingStrategy] Bỏ qua tra cứu tên switch từ metadata cho dpid={dpid}: {e}")

        if val is not None:
            try:
                return float(val)
            except (ValueError, TypeError) as e:
                err_msg = f"[Telemetry Error] Không thể chuyển đổi chỉ số cổng s{dpid}:{port_no} ({val!r}) sang float: {e}"
                logger.error(err_msg)
                if not allow_fallback:
                    raise ValueError(err_msg) from e
                # WARNING: HARDCODED / MOCK / FALLBACK - Fallback to default_val on conversion error
                logger.warning(f"[Telemetry Fallback] {err_msg}. Fallback về {default_val}.")
                return float(default_val)

        if not allow_fallback:
            err_msg = f"[Telemetry Error] Không tìm thấy chỉ số cho cổng s{dpid}:{port_no} trong metric_map"
            logger.error(err_msg)
            raise KeyError(err_msg)

        # WARNING: HARDCODED / MOCK / FALLBACK - Fallback to default_val when port is not in metric_map
        logger.warning(
            f"[Telemetry Fallback] Không tìm thấy chỉ số cho cổng s{dpid}:{port_no} trong metric_map. "
            f"Fallback về giá trị mặc định {default_val} theo Principle VIII.8."
        )
        return float(default_val)
