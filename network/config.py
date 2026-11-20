"""
Network Environment & Infrastructure Configuration
Cấu hình địa chỉ IP, Port và tham số kết nối hạ tầng dịch vụ (Controller, Backend).
Toàn bộ thông số Topo (Switch, Host, IP, Link, Bandwidth, Delay, Zone) được quy tụ
duy nhất tại Nguồn chân lý (SSOT): backend_ai/config/topology_metadata.json (Principle X & XI).
"""

import os
from pathlib import Path

# Đường dẫn Nguồn chân lý duy nhất (Single Source of Truth) của Topology mạng
BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_METADATA_PATH = BASE_DIR / "backend_ai" / "config" / "topology_metadata.json"

# Cấu hình kết nối SDN Controller & Ryu REST API
CONTROLLER_IP = os.getenv("CONTROLLER_IP", "127.0.0.1")
CONTROLLER_PORT = int(os.getenv("CONTROLLER_PORT", "6653"))
RYU_REST_PORT = int(os.getenv("RYU_REST_PORT", "8080"))
RYU_REST_URL = f"http://{CONTROLLER_IP}:{RYU_REST_PORT}"

# Cấu hình kết nối Backend AI Service
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
