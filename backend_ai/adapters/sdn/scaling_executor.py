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

    def _request_json(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str], int]:
        """Thực thi HTTP request tới MininetScalingAgent, chuẩn hóa lỗi kết nối (503) và từ chối (4xx/5xx)."""
        url = f"{self.control_url}{path}"
        try:
            if method == "GET":
                resp = self.session.get(url, timeout=self.timeout_sec)
            else:
                resp = self.session.post(url, json=payload if payload is not None else {}, timeout=self.timeout_sec)
        except requests.RequestException as e:
            err_msg = f"Không thể kết nối Mininet Scaling Agent tại '{url}': {e}"
            logger.error(f"[ScalingExecutor ERROR] {err_msg}")
            return False, None, err_msg, 503

        try:
            body = resp.json()
        except ValueError as e:
            err_msg = f"Phản hồi từ '{url}' (HTTP {resp.status_code}) không phải JSON hợp lệ: {e}"
            logger.error(f"[ScalingExecutor ERROR] {err_msg}")
            return False, None, err_msg, 502

        if not isinstance(body, dict):
            err_msg = f"Phản hồi JSON từ '{url}' không phải object."
            logger.error(f"[ScalingExecutor ERROR] {err_msg}")
            return False, None, err_msg, 502

        if resp.status_code != 200 or not body.get("success", False):
            detail = body.get("error") or str(body)
            err_msg = f"Mininet Scaling Agent từ chối lệnh (HTTP {resp.status_code}): {detail}"
            logger.error(f"[ScalingExecutor ERROR] {err_msg}")
            return False, body, err_msg, int(resp.status_code)

        return True, body, None, 200

    def apply_link_rates(
        self,
        links: List[Dict[str, Any]],
        reason: str = "",
    ) -> Tuple[bool, Optional[str]]:
        if not links:
            err_msg = "[ScalingExecutor ERROR] Danh sách liên kết cần scale rỗng."
            logger.error(err_msg)
            return False, err_msg

        ok, _, err_msg, _ = self._request_json(
            "POST",
            "/api/links/scale",
            {"links": links, "reason": reason},
        )
        return ok, err_msg

    def set_link_status(
        self,
        node1: str,
        node2: str,
        action: str,
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str], int]:
        return self._request_json(
            "POST",
            "/api/links/status",
            {"node1": node1, "node2": node2, "action": action},
        )

    def get_scenario_status(self) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str], int]:
        return self._request_json("GET", "/api/scenarios/status")

    def start_scenario(
        self,
        scenario_file: str,
        seed: Optional[int] = None,
    ) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str], int]:
        payload: Dict[str, Any] = {"scenario_file": scenario_file}
        if seed is not None:
            payload["seed"] = int(seed)
        return self._request_json("POST", "/api/scenarios/start", payload)

    def stop_scenario(self) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str], int]:
        return self._request_json("POST", "/api/scenarios/stop", {})
