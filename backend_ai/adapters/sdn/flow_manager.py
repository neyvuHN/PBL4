"""
SDN Controller Flow Manager
Đẩy Flow Rule chủ động (Chuyển đường bay/Rerouting, QoS Queue, Rate Limiting) xuống OpenFlow Switch.
Đảm bảo tính trung thực (Truthful Execution) - Báo cáo chính xác thành công / thất bại, không nuốt ngoại lệ.
"""

import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from typing import Dict, Any, Optional, List
from network.dpid_utils import parse_dpid
from network.config import RYU_REST_URL

logger = logging.getLogger("FlowManager")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[FlowManager] [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

# Cookie OpenFlow 1.3 dùng riêng cho các Flow điều phối bẻ tuyến động
REROUTE_COOKIE = 100
# Mặt nạ 64-bit khớp chính xác 100% cookie (tránh xóa nhầm flow định tuyến mặc định cookie=0)
EXACT_COOKIE_MASK = 0xFFFFFFFFFFFFFFFF


def invert_match_fields(match: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Đảo ngược các trường match 5-tuple (src <-> dst) phục vụ luồng chiều về (Return Traffic).
    Đảm bảo định tuyến đối xứng hai chiều (Full Symmetric Bidirectional Routing),
    triệt tiêu hoàn toàn rủi ro Asymmetric Routing theo Nguyên tắc XI.
    Nếu match là None: trả về None.
    Nếu match là {} (match-all coarse steering): chiều về cũng là {} tương ứng.
    """
    if match is None:
        return None
    if not match:
        return {}
    rev = dict(match)
    if "eth_src" in match and "eth_dst" in match:
        rev["eth_src"] = match["eth_dst"]
        rev["eth_dst"] = match["eth_src"]
    elif "eth_src" in match:
        rev["eth_dst"] = match["eth_src"]
        del rev["eth_src"]
    elif "eth_dst" in match:
        rev["eth_src"] = match["eth_dst"]
        del rev["eth_dst"]

    if "ipv4_src" in match and "ipv4_dst" in match:
        rev["ipv4_src"] = match["ipv4_dst"]
        rev["ipv4_dst"] = match["ipv4_src"]
    elif "ipv4_src" in match:
        rev["ipv4_dst"] = match["ipv4_src"]
        del rev["ipv4_src"]
    elif "ipv4_dst" in match:
        rev["ipv4_src"] = match["ipv4_dst"]
        del rev["ipv4_dst"]

    if "tcp_src" in match and "tcp_dst" in match:
        rev["tcp_src"] = match["tcp_dst"]
        rev["tcp_dst"] = match["tcp_src"]
    elif "tcp_dst" in match:
        rev["tcp_src"] = match["tcp_dst"]
        del rev["tcp_dst"]
    elif "tcp_src" in match:
        rev["tcp_dst"] = match["tcp_src"]
        del rev["tcp_src"]

    if "udp_src" in match and "udp_dst" in match:
        rev["udp_src"] = match["udp_dst"]
        rev["udp_dst"] = match["udp_src"]
    elif "udp_dst" in match:
        rev["udp_src"] = match["udp_dst"]
        del rev["udp_dst"]
    elif "udp_src" in match:
        rev["udp_dst"] = match["udp_src"]
        del rev["udp_src"]

    return rev


class FlowManager:
    """Quản lý các thao tác điều phối Flow Mod và QoS xuống OpenFlow Switch qua Ryu REST API."""

    def __init__(self, ryu_base_url: Optional[str] = None):
        # Nguyên tắc X (SSOT): Sử dụng RYU_REST_URL từ network.config làm nguồn chân lý mặc định
        self.base_url = (ryu_base_url or RYU_REST_URL).rstrip("/")
        self.session = requests.Session()
        # Cấu hình HTTPAdapter có retry backoff và mở rộng connection pool
        retries = Retry(total=2, connect=0, backoff_factor=0.1, status_forcelist=[502, 503, 504])
        adapter = HTTPAdapter(max_retries=retries, pool_connections=32, pool_maxsize=32)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.last_status: Dict[str, Any] = {"success": True, "message": "Initialized"}

    @staticmethod
    def _parse_dpid_int(dpid: Any) -> int:
        """
        Chuyển đổi DPID sang số nguyên chuẩn xác phục vụ Ryu OpenFlow Datapath ID.
        Tuân thủ Nguyên tắc VIII.2 (No Silent Fallback) và IX.3 (Fail-fast on unresolvable DPID).
        """
        if dpid is None:
            raise ValueError("DPID không được phép là None.")

        _, dpid_int, sw_name = parse_dpid(dpid)
        if dpid_int <= 0:
            msg = f"DPID '{dpid}' không hợp lệ hoặc không tồn tại trong topology metadata (phân giải ra: {dpid_int})."
            logger.error(msg)
            raise ValueError(msg)
        return dpid_int

    def reroute_path(
        self,
        dpid: Any,
        target_port: int,
        match_fields: Optional[Dict[str, Any]] = None,
        priority: int = 200,
        idle_timeout: int = 0,
        hard_timeout: int = 0,
        meter_id: Optional[int] = None
    ) -> bool:
        """
        Đẩy Flow Entry ưu tiên cao để bẻ đường truyền sang target_port.
        - hard_timeout: Mặc định 0 (vô hạn) để tránh hiện tượng Flapping tuyến giữa chừng khi nghẽn kéo dài.
        - idle_timeout: Mặc định 0 (vô hạn).
        - match_fields: Bắt buộc truyền tường minh từ caller, tuyệt đối không tự tiện fallback ngầm (Principle VIII.2).
        - meter_id: Tùy chọn gắn OpenFlow Meter Table để kích hoạt QoS Rate Limiting.
        Trả về True nếu Ryu cài đặt thành công (HTTP 200), trả về False nếu gặp lỗi hoặc mất kết nối.
        """
        if match_fields is None:
            msg = (
                f"Thiếu match_fields khi gọi reroute_path cho dpid='{dpid}'. "
                f"Yêu cầu match_fields tường minh (Principle VIII.2 cấm Silent Fallback sang fake defaults)."
            )
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

        if target_port <= 0:
            msg = f"target_port không hợp lệ ({target_port}) khi cấu hình switch dpid='{dpid}'."
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

        try:
            dpid_int = self._parse_dpid_int(dpid)
        except ValueError as e:
            logger.error(f"Lỗi phân giải DPID '{dpid}' trong reroute_path: {e}")
            self.last_status = {"success": False, "error": str(e)}
            return False

        url = f"{self.base_url}/stats/flowentry/add"
        actions: List[Dict[str, Any]] = [{"type": "OUTPUT", "port": target_port}]

        payload: Dict[str, Any] = {
            "dpid": dpid_int,
            "cookie": REROUTE_COOKIE,
            "cookie_mask": 0,  # Với lệnh ADD, cookie_mask = 0
            "table_id": 0,
            "idle_timeout": idle_timeout,
            "hard_timeout": hard_timeout,
            "priority": priority,
            "flags": 1,
            "match": match_fields,
            "actions": actions
        }

        # Nếu có meter_id, đính kèm chỉ thị METER để kích hoạt Rate Limiting QoS
        if meter_id is not None and meter_id > 0:
            payload["instructions"] = [
                {"type": "APPLY_ACTIONS", "actions": actions},
                {"type": "METER", "meter_id": meter_id}
            ]

        try:
            res = self.session.post(url, json=payload, timeout=2.0)
            if res.status_code == 200:
                logger.info(f"Đẩy FlowMod thành công: Switch dpid={dpid_int} (cổng đích {target_port}, priority {priority}, match={match_fields})")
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

    def reroute_symmetric_path(
        self,
        forward_rules: List[Dict[str, Any]],
        reverse_rules: Optional[List[Dict[str, Any]]] = None,
        match_fields: Optional[Dict[str, Any]] = None,
        priority: int = 200,
        idle_timeout: int = 0,
        hard_timeout: int = 0,
        meter_id: Optional[int] = None
    ) -> bool:
        """
        Cài đặt nắn tuyến đối xứng hai chiều (Full Symmetric Bidirectional Steering).
        Tuân thủ Nguyên tắc XI.3 (Bidirectional Symmetric Steering) và Tiêu chí 4:
        1. Cài đặt các luật chiều đi (Forward Rules) trên các switch chuyển tiếp.
        2. Cài đặt các luật chiều về (Reverse Rules) với 5-tuple được tự động đảo ngược
           (ipv4_src <-> ipv4_dst, tcp_src <-> tcp_dst, udp_src <-> udp_dst).
        Trả về True khi toàn bộ flowmod hai chiều được cài đặt thành công, False nếu có bất kỳ lỗi nào.
        """
        if match_fields is None:
            msg = "Thiếu match_fields khi gọi reroute_symmetric_path. Yêu cầu match_fields tường minh."
            logger.error(f"[FlowManager] [ERROR] {msg}")
            self.last_status = {"success": False, "error": msg}
            return False

        if not forward_rules and not reverse_rules:
            msg = "Cả forward_rules và reverse_rules đều rỗng khi gọi reroute_symmetric_path."
            logger.error(f"[FlowManager] [ERROR] {msg}")
            self.last_status = {"success": False, "error": msg}
            return False

        all_ok = True
        fwd_match = match_fields
        rev_match = invert_match_fields(fwd_match)
        installed_rules: List[tuple[Any, Dict[str, Any]]] = []

        # 1. Cài đặt Forward Rules theo thứ tự Make-Before-Break (từ switch đích/cuối về switch đầu)
        # Tránh rớt gói tin khi switch đầu bẻ lái trước khi các switch phía sau kịp nhận luật mới.
        for rule in reversed(forward_rules):
            dpid = rule.get("dpid")
            target_port = rule.get("target_port")
            rule_meter_id = rule.get("meter_id", meter_id)
            ok = self.reroute_path(
                dpid=dpid,
                target_port=target_port,
                match_fields=fwd_match,
                priority=priority,
                idle_timeout=idle_timeout,
                hard_timeout=hard_timeout,
                meter_id=rule_meter_id,
            )
            if ok:
                installed_rules.append((dpid, fwd_match))
            else:
                all_ok = False
                break

        # 2. Cài đặt Reverse Rules với rev_match theo thứ tự Make-Before-Break (từ cuối về đầu)
        if all_ok and reverse_rules and rev_match is not None:
            for rule in reversed(reverse_rules):
                dpid = rule.get("dpid")
                target_port = rule.get("target_port")
                rule_meter_id = rule.get("meter_id", meter_id)
                ok = self.reroute_path(
                    dpid=dpid,
                    target_port=target_port,
                    match_fields=rev_match,
                    priority=priority,
                    idle_timeout=idle_timeout,
                    hard_timeout=hard_timeout,
                    meter_id=rule_meter_id,
                )
                if ok:
                    installed_rules.append((dpid, rev_match))
                else:
                    all_ok = False
                    break

        if all_ok:
            self.last_status = {
                "success": True,
                "forward_rules_count": len(forward_rules),
                "reverse_rules_count": len(reverse_rules or [])
            }
        else:
            # Atomic Rollback: Gỡ bỏ toàn bộ flow đã cài dở dang để chống Asymmetric Routing trên switch thật
            rolled_back_count = 0
            for rb_dpid, rb_match in installed_rules:
                if self.delete_reroute_path(dpid=rb_dpid, match_fields=rb_match, priority=priority):
                    rolled_back_count += 1
            self.last_status = {
                "success": False,
                "error": "Một hoặc nhiều switch thất bại khi cài đặt flowmod đối xứng. Đã rollback các luật cài dở dang.",
                "rolled_back_count": rolled_back_count
            }

        return all_ok

    def delete_reroute_path(
        self,
        dpid: Any,
        match_fields: Optional[Dict[str, Any]] = None,
        priority: Optional[int] = 200
    ) -> bool:
        """
        Xóa Flow Entry đã bẻ tuyến (RESTORE) để trả đường truyền về tuyến mặc định.
        Sử dụng Ryu REST API /stats/flowentry/delete với cookie=REROUTE_COOKIE (100)
        và EXACT_COOKIE_MASK (0xFFFFFFFFFFFFFFFF) để đảm bảo KHÔNG BAO GIỜ xóa nhầm
        các flow định tuyến mặc định (cookie=0).
        """
        try:
            dpid_int = self._parse_dpid_int(dpid)
        except ValueError as e:
            logger.error(f"Lỗi phân giải DPID '{dpid}' trong delete_reroute_path: {e}")
            self.last_status = {"success": False, "error": str(e)}
            return False

        url = f"{self.base_url}/stats/flowentry/delete"
        payload: Dict[str, Any] = {
            "dpid": dpid_int,
            "cookie": REROUTE_COOKIE,
            "cookie_mask": EXACT_COOKIE_MASK,
            "table_id": 0,
        }
        if priority is not None:
            payload["priority"] = priority
        if match_fields:
            payload["match"] = match_fields

        try:
            res = self.session.post(url, json=payload, timeout=2.0)
            if res.status_code == 200:
                logger.info(f"Xóa FlowMod reroute thành công: Switch dpid={dpid_int} (cookie={REROUTE_COOKIE})")
                self.last_status = {"success": True, "dpid": dpid_int, "action": "delete_flow"}
                return True
            else:
                msg = f"Ryu Controller trả về HTTP {res.status_code}: {res.text.strip()} khi xóa flow dpid={dpid_int}"
                logger.error(msg)
                self.last_status = {"success": False, "error": msg, "http_status": res.status_code}
                return False
        except requests.exceptions.RequestException as e:
            msg = f"Không thể kết nối tới Ryu Controller tại {self.base_url} ({e.__class__.__name__}: {e}) khi xóa flow dpid={dpid_int}."
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False
        except Exception as e:
            msg = f"Lỗi không xác định khi xóa FlowMod dpid={dpid_int}: {e}"
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

    def get_all_switches(self) -> List[Any]:
        """Truy vấn danh sách tất cả Switch DPID đang kết nối tới Ryu Controller (Zero Hardcoding)."""
        url = f"{self.base_url}/stats/switches"
        try:
            res = self.session.get(url, timeout=1.5)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list):
                    return data
            logger.error(f"Ryu Controller trả về HTTP {res.status_code} khi truy vấn switches từ {url}")
        except Exception as e:
            logger.error(f"Không thể truy vấn danh sách switch từ {url}: {e}")
        return []

    def clear_all_reroute_flows(self, dpids: Optional[list] = None) -> bool:
        """
        Fail-safe cleanup (Principle IX - Zombie State Cleanup & Crash Recovery):
        Dọn sạch toàn bộ flow điều phối có cookie=REROUTE_COOKIE trên switch để đảm bảo
        không bị kẹt flow rác khi Backend AI khởi động lại hoặc khi Controller reconnect sau sự cố.
        Nếu dpids không truyền, tự động khám phá tất cả các switch đang kết nối tới Controller.
        """
        if dpids is None:
            switches = self.get_all_switches()
            if not switches:
                msg = (
                    "clear_all_reroute_flows thất bại: Không tìm thấy switch nào hoặc mất kết nối tới Ryu Controller "
                    f"tại {self.base_url} (Principle IX.2: Không trả về True khi Ryu offline)."
                )
                logger.error(msg)
                self.last_status = {"success": False, "error": msg}
                return False
            dpids = switches

        if not dpids:
            msg = "clear_all_reroute_flows thất bại: Danh sách dpids truyền vào rỗng []."
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

        all_ok = True
        failed_dpids: List[Any] = []
        cleared_dpids: List[Any] = []
        for dp in dpids:
            try:
                ok = self.delete_reroute_path(dpid=dp, match_fields=None, priority=200)
                if ok:
                    cleared_dpids.append(dp)
                else:
                    all_ok = False
                    failed_dpids.append(dp)
            except Exception as e:
                logger.error(f"Lỗi khi clear reroute flows trên dpid={dp}: {e}")
                all_ok = False
                failed_dpids.append(dp)

        if all_ok:
            self.last_status = {
                "success": True,
                "action": "clear_all_reroute_flows",
                "cleared_count": len(cleared_dpids)
            }
        else:
            self.last_status = {
                "success": False,
                "error": f"Một hoặc nhiều switch thất bại khi xóa reroute flows: {failed_dpids}",
                "failed_dpids": failed_dpids,
                "cleared_count": len(cleared_dpids)
            }
        return all_ok

    def set_meter_qos(self, dpid: Any, meter_id: int, rate_limit_mbps: float) -> bool:
        """
        Cấu hình OpenFlow Meter Table để giới hạn tốc độ (Rate limiting).
        Trả về True nếu Ryu cài đặt thành công (HTTP 200), trả về False nếu gặp lỗi hoặc mất kết nối.
        """
        if meter_id <= 0:
            msg = f"meter_id không hợp lệ ({meter_id}). Phải là số nguyên dương."
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

        if rate_limit_mbps <= 0.0:
            msg = f"rate_limit_mbps không hợp lệ ({rate_limit_mbps}). Phải lớn hơn 0."
            logger.error(msg)
            self.last_status = {"success": False, "error": msg}
            return False

        try:
            dpid_int = self._parse_dpid_int(dpid)
        except ValueError as e:
            logger.error(f"Lỗi phân giải DPID '{dpid}' trong set_meter_qos: {e}")
            self.last_status = {"success": False, "error": str(e)}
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
    switches = fm.get_all_switches()
    print(f"Kết nối tới Ryu Controller: {'THÀNH CÔNG' if switches else 'THẤT BẠI (Ryu Offline)'} | Switches: {switches}")
