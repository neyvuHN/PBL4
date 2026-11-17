"""
SDN Controller Flow Manager
Đẩy Flow Rule chủ động (Chuyển đường bay/Rerouting, QoS Queue, Rate Limiting) xuống OpenFlow Switch.
Đảm bảo tính trung thực (Truthful Execution) - Báo cáo chính xác thành công / thất bại, không nuốt ngoại lệ.
"""

import logging
import requests
from typing import Dict, Any, Optional
from controller.monitor import ControllerMonitor

logger = logging.getLogger("FlowManager")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[FlowManager] [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


class FlowManager:
    """Quản lý các thao tác điều phối Flow Mod và QoS xuống OpenFlow Switch qua Ryu REST API."""

    def __init__(self, ryu_base_url: str = "http://localhost:8080"):
        self.base_url = ryu_base_url.rstrip("/")
        self.session = requests.Session()
        self.last_status: Dict[str, Any] = {"success": True, "message": "Initialized"}

    @staticmethod
    def _parse_dpid_int(dpid: Any) -> int:
        """Chuyển đổi DPID sang số nguyên chuẩn xác phục vụ Ryu OpenFlow Datapath ID."""
        try:
            _, dpid_int, _ = ControllerMonitor._parse_dpid(dpid)
            if dpid_int == 0 and str(dpid).strip() not in ("0", "0x0", "s0"):
                logger.warning(f"DPID '{dpid}' không khớp với cấu hình topology nào, kết quả phân giải là 0.")
            return dpid_int
        except Exception as e:
            logger.error(f"Không thể chuẩn hóa DPID '{dpid}': {e}. Flow Mod có thể bị hủy.")
            return 0

    def reroute_path(
        self,
        dpid: Any,
        target_port: int,
        match_fields: Optional[Dict[str, Any]] = None,
        priority: int = 200,
        idle_timeout: int = 60,
        hard_timeout: int = 120
    ) -> bool:
        """
        Đẩy Flow Entry ưu tiên cao để bẻ đường truyền sang target_port.
        Trả về True nếu Ryu cài đặt thành công (HTTP 200), trả về False nếu gặp lỗi hoặc mất kết nối.
        """
        if match_fields is None:
            match_fields = {"in_port": 1}

        try:
            dpid_int = self._parse_dpid_int(dpid)
        except Exception as e:
            msg = f"DPID không hợp lệ '{dpid}': {e}"
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

        url = f"{self.base_url}/stats/flowentry/add"
        payload = {
            "dpid": dpid_int,
            "cookie": 100,
            "cookie_mask": 1,
            "table_id": 0,
            "idle_timeout": idle_timeout,
            "hard_timeout": hard_timeout,
            "priority": priority,
            "flags": 1,
            "match": match_fields,
            "actions": [
                {"type": "OUTPUT", "port": target_port}
            ]
        }

        try:
            res = self.session.post(url, json=payload, timeout=2.0)
            if res.status_code == 200:
                logger.info(f"Đẩy FlowMod thành công: Switch dpid={dpid_int} (cổng đích {target_port}, priority {priority})")
                self.last_status = {"success": True, "dpid": dpid_int, "target_port": target_port}
                return True
            else:
                msg = f"Ryu Controller trả về HTTP {res.status_code}: {res.text.strip()} khi cấu hình dpid={dpid_int} -> port {target_port}"
                logger.error(msg)
                self.last_status = {"success": False, "error": msg, "http_status": res.status_code}
                return False
        except requests.exceptions.RequestException as e:
            msg = f"Không thể kết nối tới Ryu Controller tại {self.base_url} ({e.__class__.__name__}: {e}). Thao tác REROUTE dpid={dpid_int} -> port {target_port} THẤT BẠI."
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False
        except Exception as e:
            msg = f"Lỗi không xác định khi đẩy FlowMod dpid={dpid_int} -> port {target_port}: {e}"
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

    def set_meter_qos(self, dpid: Any, meter_id: int, rate_limit_mbps: float) -> bool:
        """
        Cấu hình OpenFlow Meter Table để giới hạn tốc độ (Rate limiting).
        Trả về True nếu Ryu cài đặt thành công (HTTP 200), trả về False nếu gặp lỗi hoặc mất kết nối.
        """
        try:
            dpid_int = self._parse_dpid_int(dpid)
        except Exception as e:
            msg = f"DPID không hợp lệ '{dpid}': {e}"
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

        url = f"{self.base_url}/stats/meterentry/add"
        rate_kbps = int(rate_limit_mbps * 1000)
        payload = {
            "dpid": dpid_int,
            "flags": ["KBPS"],
            "meter_id": meter_id,
            "bands": [
                {"type": "DROP", "rate": rate_kbps}
            ]
        }

        try:
            res = self.session.post(url, json=payload, timeout=2.0)
            if res.status_code == 200:
                logger.info(f"Cấu hình Meter QoS thành công: Switch dpid={dpid_int}, meter_id={meter_id} @ {rate_limit_mbps} Mbps")
                self.last_status = {"success": True, "dpid": dpid_int, "meter_id": meter_id, "rate_mbps": rate_limit_mbps}
                return True
            else:
                msg = f"Ryu Controller trả về HTTP {res.status_code}: {res.text.strip()} khi cấu hình meter dpid={dpid_int}"
                logger.error(msg)
                self.last_status = {"success": False, "error": msg, "http_status": res.status_code}
                return False
        except requests.exceptions.RequestException as e:
            msg = f"Không thể kết nối tới Ryu Controller tại {self.base_url} ({e.__class__.__name__}: {e}). Thao tác QOS dpid={dpid_int} -> meter {meter_id} THẤT BẠI."
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False
        except Exception as e:
            msg = f"Lỗi không xác định khi cấu hình Meter QoS dpid={dpid_int}: {e}"
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False


if __name__ == "__main__":
    fm = FlowManager()
    success = fm.reroute_path(dpid="12", target_port=4)
    print(f"Thử nghiệm kết nối tới Ryu Controller: {'THÀNH CÔNG' if success else 'THẤT BẠI (Ryu Offline)'}")
