"""
MAPE-K Phase: [E - EXECUTE]
Use Case: ExecutePolicyUseCase
Hiện thực hóa hành động điều phối bằng cách phát lệnh OpenFlow / Linux tc xuống Data Plane.
"""

from typing import Dict, Any
from ...domain.ports.sdn_driver_port import ISdnDriver


class ExecutePolicyUseCase:
    """Use Case thực thi chính sách điều phối mạng."""

    def __init__(self, sdn_driver: ISdnDriver):
        self.sdn_driver = sdn_driver

    def execute(self, action_plan: Dict[str, Any]) -> bool:
        """
        Thực thi lệnh xuống Data Plane thông qua ISdnDriver.
        """
        action = action_plan.get("action")
        target_path = action_plan.get("target_path")

        if action == "REROUTE":
            # Đổi sang cổng switch nối với S3 (Backup)
            return self.sdn_driver.reroute_flow(dpid="1", match_fields={}, new_out_port=3)
        elif action == "RESTORE":
            # Đổi về cổng switch nối với S2 (Primary)
            return self.sdn_driver.reroute_flow(dpid="1", match_fields={}, new_out_port=2)

        return True
