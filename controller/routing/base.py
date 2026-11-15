"""
================================================================================
Base Routing Strategy Interface for SDN Controller
================================================================================
Định nghĩa giao diện (Interface / Abstract Base Class) cho tất cả các chiến lược
định tuyến trong hệ thống SDN Orchestrator (Strategy Pattern).
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
- Principle VIII: Cấm hardcode, cấm silent fallback, cấm mock data.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Any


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
