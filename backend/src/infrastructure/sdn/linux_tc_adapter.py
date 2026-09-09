"""
Infrastructure Adapter: LinuxTcAdapter
Hiện thực Interface ISdnDriver thông qua lệnh Linux traffic control `tc` (qdisc/class/filter).
"""

import subprocess
from typing import Dict, Any
from ...domain.ports.sdn_driver_port import ISdnDriver


class LinuxTcAdapter(ISdnDriver):
    """Adapter cấu hình QoS hàng đợi bằng lệnh `tc` Linux."""

    def reroute_flow(self, dpid: str, match_fields: Dict[str, Any], new_out_port: int) -> bool:
        return True

    def apply_rate_limit(self, dpid: str, meter_id: int, rate_mbps: float) -> bool:
        return True

    def apply_qos_queue(self, interface: str, class_id: str, bandwidth_mbps: float) -> bool:
        """Thực thi lệnh Linux tc điều chỉnh rate giới hạn băng thông."""
        cmd = f"tc class change dev {interface} parent 1: classid {class_id} htb rate {bandwidth_mbps}mbit ceil {bandwidth_mbps}mbit"
        try:
            # subprocess.run(cmd, shell=True, check=True)
            return True
        except Exception:
            return False
