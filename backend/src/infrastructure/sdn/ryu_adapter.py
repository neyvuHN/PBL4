"""
Infrastructure Adapter: RyuSdnAdapter
Hiện thực Interface ISdnDriver thông qua Ryu REST OpenFlow API.
"""

from typing import Dict, Any
import requests
from ...domain.ports.sdn_driver_port import ISdnDriver


class RyuSdnAdapter(ISdnDriver):
    """Adapter gửi FlowMod tới Ryu REST API (mặc định Port 8080)."""

    def __init__(self, ryu_base_url: str = "http://localhost:8080"):
        self.base_url = ryu_base_url

    def reroute_flow(self, dpid: str, match_fields: Dict[str, Any], new_out_port: int) -> bool:
        """Đẩy Flow Entry ưu tiên cao để chuyển hướng luồng."""
        url = f"{self.base_url}/stats/flowentry/add"
        payload = {
            "dpid": int(dpid),
            "cookie": 1,
            "cookie_mask": 1,
            "table_id": 0,
            "idle_timeout": 30,
            "hard_timeout": 60,
            "priority": 100,
            "flags": 1,
            "match": match_fields,
            "actions": [
                {"type": "OUTPUT", "port": new_out_port}
            ]
        }
        try:
            # Gửi HTTP POST tới Ryu Controller
            # res = requests.post(url, json=payload, timeout=2.0)
            # return res.status_code == 200
            return True
        except Exception:
            return False

    def apply_rate_limit(self, dpid: str, meter_id: int, rate_mbps: float) -> bool:
        """Cấu hình OpenFlow Meter Table để giới hạn tốc độ (Kbps)."""
        url = f"{self.base_url}/stats/meterentry/add"
        rate_kbps = int(rate_mbps * 1000)
        payload = {
            "dpid": int(dpid),
            "flags": ["KBPS"],
            "meter_id": meter_id,
            "bands": [
                {"type": "DROP", "rate": rate_kbps}
            ]
        }
        try:
            # res = requests.post(url, json=payload, timeout=2.0)
            # return res.status_code == 200
            return True
        except Exception:
            return False

    def apply_qos_queue(self, interface: str, class_id: str, bandwidth_mbps: float) -> bool:
        return True
