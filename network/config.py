"""
Network Environment & Infrastructure Configuration
Cấu hình địa chỉ IP, Port và tham số kết nối hạ tầng dịch vụ (Controller, Backend).
Toàn bộ thông số Topo (Switch, Host, IP, Link, Bandwidth, Delay, Zone) được quy tụ
duy nhất tại Nguồn chân lý (SSOT): backend_ai/config/topology_metadata.json (Principle X & XI).
"""

import os
import re
from pathlib import Path
from typing import Optional

# Đường dẫn Nguồn chân lý duy nhất (Single Source of Truth) của Topology mạng
BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_METADATA_PATH = Path(
    os.getenv("TOPOLOGY_METADATA_PATH", str(BASE_DIR / "backend_ai" / "config" / "topology_metadata.json"))
)
SCENARIOS_DIR = Path(
    os.getenv("SCENARIOS_DIR", str(BASE_DIR / "scenarios"))
)
LOGS_DIR = Path(
    os.getenv("LOGS_DIR", str(BASE_DIR / "logs"))
)
EXPERIMENT_LOG_DIR = Path(
    os.getenv("EXPERIMENT_LOG_DIR", str(LOGS_DIR / "experiments"))
)
RECORD_RUN = os.getenv("RECORD_RUN", "").strip()


def sanitize_run_name(raw_name: Optional[str]) -> str:
    """Chuẩn hóa tên phiên ghi log thực nghiệm, chặn path traversal."""
    cleaned = str(raw_name or "").strip()
    if not cleaned:
        return ""
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", cleaned).strip("._")
    if not safe or safe in (".", ".."):
        raise ValueError(f"Tên phiên RECORD_RUN không hợp lệ: {raw_name!r}")
    return safe


def resolve_experiment_run_dir(
    run_name: Optional[str] = None,
    base_dir: Optional[Path] = None,
) -> Optional[Path]:
    """
    Trả về thư mục lưu log thực nghiệm nếu RECORD_RUN được bật; trả về None khi tắt (mặc định).
    """
    effective_name = run_name if run_name is not None else os.getenv("RECORD_RUN", "")
    safe = sanitize_run_name(effective_name)
    if not safe:
        return None
    root = (Path(base_dir) if base_dir is not None else Path(os.getenv("EXPERIMENT_LOG_DIR", str(EXPERIMENT_LOG_DIR)))).resolve()
    run_dir = (root / safe).resolve()
    run_dir.relative_to(root)
    return run_dir

# Cấu hình kết nối SDN Controller & Ryu REST API
CONTROLLER_IP = os.getenv("CONTROLLER_IP", "127.0.0.1")
CONTROLLER_PORT = int(os.getenv("CONTROLLER_PORT", "6653"))
RYU_REST_PORT = int(os.getenv("RYU_REST_PORT", "8080"))
RYU_REST_URL = f"http://{CONTROLLER_IP}:{RYU_REST_PORT}"

# Cấu hình kênh điều khiển Dynamic Bandwidth Scaling tới Mininet Runner (FR-005 & Clarifications)
MININET_CONTROL_HOST = os.getenv("MININET_CONTROL_HOST", "0.0.0.0")
MININET_CONTROL_PORT = int(os.getenv("MININET_CONTROL_PORT", "8090"))
MININET_CONTROL_URL = os.getenv("MININET_CONTROL_URL", f"http://127.0.0.1:{MININET_CONTROL_PORT}")
MININET_CONTROL_TIMEOUT_SEC = float(os.getenv("MININET_CONTROL_TIMEOUT_SEC", "5.0"))

# Cấu hình kết nối Backend AI Service (Principle VIII.1 & X - SSOT)
BACKEND_HOST = os.getenv("BACKEND_HOST", "0.0.0.0")
BACKEND_PORT = int(os.getenv("BACKEND_PORT", "8000"))
BACKEND_URL = os.getenv("BACKEND_URL", f"http://127.0.0.1:{BACKEND_PORT}")
UVICORN_RELOAD = os.getenv("UVICORN_RELOAD", "false").lower() in ("true", "1", "yes")

# Cấu hình kết nối Frontend Web NOC & CORS Whitelist (Principle VII, VIII.1 & X - SSOT)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
_env_cors = os.getenv("CORS_ORIGINS", "")
_configured_origins = [o.strip() for o in _env_cors.split(",") if o.strip()] if _env_cors else []
if FRONTEND_URL and FRONTEND_URL not in _configured_origins:
    _configured_origins.append(FRONTEND_URL)
CORS_ORIGINS = list(dict.fromkeys(DEFAULT_CORS_ORIGINS + _configured_origins))

# Cấu hình danh sách phương thức và header cho CORS tường minh (Principle VII - Security Hardening)
CORS_ALLOW_METHODS = ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"]
CORS_ALLOW_HEADERS = ["Content-Type", "Authorization", "Accept", "X-Requested-With"]

# Cấu hình định danh & phiên bản ứng dụng SSOT (Principle VIII.1 & X)
APP_TITLE = os.getenv("APP_TITLE", "PBL4 - SDN AI Network Orchestrator")
APP_DESCRIPTION = os.getenv(
    "APP_DESCRIPTION",
    "Hệ thống giám sát lưu lượng và tự động điều phối tài nguyên mạng dựa trên dự đoán AI"
)
APP_VERSION = os.getenv("APP_VERSION", "2.0.0")
APP_ARCHITECTURE = os.getenv(
    "APP_ARCHITECTURE",
    "5-Module Design (data, network, controller, backend_ai, frontend)"
)

# Chu kỳ lấy mẫu và phát Telemetry (Principle V & VIII.1 - Aligned Observation Windows)
TELEMETRY_POLL_INTERVAL_SEC = float(os.getenv("TELEMETRY_POLL_INTERVAL_SEC", "0.5"))

# Cấu hình WebSocket Realtime Feed & Heartbeat Rate Limiting (Principle VII, VIII.1 & X - SSOT)
WS_HEARTBEAT_PING = "ping"
WS_HEARTBEAT_PONG = "pong"
MIN_HEARTBEAT_INTERVAL_SEC = float(os.getenv("MIN_HEARTBEAT_INTERVAL_SEC", "0.1"))
MAX_HEARTBEAT_VIOLATIONS = int(os.getenv("MAX_HEARTBEAT_VIOLATIONS", "5"))
MAX_WS_MESSAGE_SIZE = int(os.getenv("MAX_WS_MESSAGE_SIZE", "64"))
WS_LISTENER_BACKOFF_SEC = float(os.getenv("WS_LISTENER_BACKOFF_SEC", "0.1"))


