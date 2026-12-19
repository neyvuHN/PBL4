"""
Backend AI -> Mininet Runner Scaling Executor Adapter (FR-005, FR-006, FR-010).
Gửi lệnh nâng/hạ băng thông liên kết qua kênh HTTP tới privileged Mininet runner;
tuyệt đối không silent fallback hay giả lập thành công khi runner lỗi/unreachable.
"""

from abc import ABC, abstractmethod
import logging
from typing import Any, Dict, List, Optional, Tuple
import requests

from network.config import MININET_CONTROL_TIMEOUT_SEC, MININET_CONTROL_URL

logger = logging.getLogger("backend_ai.adapters.sdn.scaling_executor")


class BandwidthScalingExecutor(ABC):
    """Giao diện trừu tượng thực thi cập nhật băng thông tầng dữ liệu."""

    @abstractmethod
    def apply_link_rates(
        self,
        links: List[Dict[str, Any]],
        reason: str = "",
    ) -> Tuple[bool, Optional[str]]:
        """
        Thực thi cập nhật băng thông lên danh sách liên kết.
        Trả về (True, None) nếu runner xác nhận thành công, hoặc (False, error_detail) nếu thất bại.
        """


class HttpMininetScalingExecutor(BandwidthScalingExecutor):
    """Client HTTP gọi `POST {control_url}/api/links/scale` tới MininetScalingAgent."""

    def __init__(
        self,
        control_url: Optional[str] = None,
        timeout_sec: Optional[float] = None,
        session: Optional[requests.Session] = None,
    ):
        base = (control_url or MININET_CONTROL_URL).strip().rstrip("/")
        if not base:
            raise ValueError("[ScalingExecutor ERROR] MININET_CONTROL_URL không được rỗng.")
        self.control_url = base
        self.timeout_sec = float(timeout_sec if timeout_sec is not None else MININET_CONTROL_TIMEOUT_SEC)
        if self.timeout_sec <= 0.0:
            raise ValueError(f"[ScalingExecutor ERROR] timeout_sec phải > 0.0, nhận: {self.timeout_sec}")
        if session is not None:
            self.session = session
        else:
            self.session = requests.Session()
            # Tránh proxy hệ thống chặn truy cập trực tiếp loopback/VPC runner (Direct IP access)
            self.session.trust_env = False

    def apply_link_rates(
        self,
        links: List[Dict[str, Any]],
        reason: str = "",
    ) -> Tuple[bool, Optional[str]]:
        if not links:
            err_msg = "[ScalingExecutor ERROR] Danh sách liên kết cần scale rỗng."
            logger.error(err_msg)
            return False, err_msg

        url = f"{self.control_url}/api/links/scale"
        payload = {"links": links, "reason": reason}
        try:
            resp = self.session.post(url, json=payload, timeout=self.timeout_sec)
        except requests.RequestException as e:
            err_msg = f"Không thể kết nối Mininet Scaling Agent tại '{url}': {e}"
            logger.error(f"[ScalingExecutor ERROR] {err_msg}")
            return False, err_msg

        try:
            body = resp.json()
        except ValueError as e:
            err_msg = f"Phản hồi từ '{url}' (HTTP {resp.status_code}) không phải JSON hợp lệ: {e}"
            logger.error(f"[ScalingExecutor ERROR] {err_msg}")
            return False, err_msg

        if resp.status_code != 200 or not isinstance(body, dict) or not body.get("success"):
            detail = body.get("error") if isinstance(body, dict) else str(body)
            err_msg = f"Mininet Scaling Agent từ chối lệnh (HTTP {resp.status_code}): {detail}"
            logger.error(f"[ScalingExecutor ERROR] {err_msg}")
            return False, err_msg

        return True, None
