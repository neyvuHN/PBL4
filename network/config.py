"""
Network Environment Configuration
Cấu hình IP, Port, băng thông mặc định và các tham số môi trường giả lập Mininet.
Đồng bộ 100% với kiến trúc topo mạng 17 Switches trong network/topo_v1.py.
"""

# ==============================================================================
# 1. CẤU HÌNH SDN CONTROLLER
# ==============================================================================
CONTROLLER_IP = "127.0.0.1"
CONTROLLER_PORT = 6653
RYU_REST_PORT = 8080
RYU_REST_URL = f"http://{CONTROLLER_IP}:{RYU_REST_PORT}"

# ==============================================================================
# 2. DANH SÁCH ĐỊA CHỈ IP & MAC CỦA TẤT CẢ HOSTS (TOPO V1)
# ==============================================================================
# Subnet mask toàn mạng quy chuẩn về /8
NETMASK_CIDR = "/8"

# --- DMZ & Mạng Bên Ngoài (External Network & Public Cloud) ---
EXT_USER_IP = "10.0.1.10"
EXT_USER_MAC = "00:00:00:00:01:10"

EXT_TRAFFIC_IP = "10.0.1.20"
EXT_TRAFFIC_MAC = "00:00:00:00:01:20"

HOST_CLOUD_IP = "10.0.1.30"
HOST_CLOUD_MAC = "00:00:00:00:01:30"

# --- Trụ Sở Chính (Main Site - Employee LAN) ---
HOST_HR_IP = "10.0.3.10"
HOST_HR_MAC = "00:00:00:00:03:10"

HOST_SALES_IP = "10.0.3.20"
HOST_SALES_MAC = "00:00:00:00:03:20"

HOST_IT_IP = "10.0.3.30"
HOST_IT_MAC = "00:00:00:00:03:30"

# --- Trung Tâm Dữ Liệu (Main Data Center - Public & Internal Services) ---
# Public Services
HOST_WEB1_IP = "10.0.4.11"        # Web Server 1 (Máy chủ đích chính trong các kịch bản testbed)
HOST_WEB1_MAC = "00:00:00:00:04:11"

HOST_WEB2_IP = "10.0.4.12"        # Web Server 2
HOST_WEB2_MAC = "00:00:00:00:04:12"

HOST_APP_IP = "10.0.4.13"         # App Server
HOST_APP_MAC = "00:00:00:00:04:13"

# Internal Services
HOST_DB_IP = "10.0.4.21"          # Database Server
HOST_DB_MAC = "00:00:00:00:04:21"

HOST_ERP_IP = "10.0.4.22"         # Enterprise Resource Planning Server
HOST_ERP_MAC = "00:00:00:00:04:22"

HOST_FILESERVER_IP = "10.0.4.23"  # Central Storage / File Server
HOST_FILESERVER_MAC = "00:00:00:00:04:23"

# --- Chi Nhánh A (Remote Site A) ---
HOST_A1_IP = "10.0.5.10"          # Máy trạm nhân viên A1 (Người dùng bình thường)
HOST_A1_MAC = "00:00:00:00:05:10"

HOST_A2_IP = "10.0.5.20"          # Máy trạm nhân viên A2
HOST_A2_MAC = "00:00:00:00:05:20"

HOST_TRAF_A_IP = "10.0.5.30"      # Máy phát lưu lượng / Traffic Generator Site A
HOST_TRAF_A_MAC = "00:00:00:00:05:30"

# --- Chi Nhánh B (Remote Site B) ---
HOST_B1_IP = "10.0.6.10"          # Máy trạm nhân viên B1
HOST_B1_MAC = "00:00:00:00:06:10"

HOST_B2_IP = "10.0.6.20"          # Máy trạm nhân viên B2
HOST_B2_MAC = "00:00:00:00:06:20"

HOST_TRAF_B_IP = "10.0.6.30"      # Máy phát lưu lượng / Traffic Generator Site B
HOST_TRAF_B_MAC = "00:00:00:00:06:30"

# ==============================================================================
# 3. ĐỊNH NGHĨA VAI TRÒ MẶC ĐỊNH CHO KỊCH BẢN MÔ PHỎNG & TƯƠNG THÍCH NGƯỢC
# ==============================================================================
# Máy chủ dịch vụ đích chính nhận traffic iPerf3
DEFAULT_TARGET_SERVER_IP = HOST_WEB1_IP

# Máy trạm gửi lưu lượng nền bình thường
DEFAULT_NORMAL_USER_IP = HOST_A1_IP

# Máy trạm kích hoạt lưu lượng đột biến (Surge / Congestion Generator)
DEFAULT_SURGE_HOST_IP = HOST_TRAF_A_IP

# Các alias tương thích ngược với code cũ (h1, h2, h3)
HOST_H1_IP = DEFAULT_NORMAL_USER_IP      # "10.0.5.10" (trước đây là 10.0.0.1)
HOST_H2_IP = DEFAULT_SURGE_HOST_IP       # "10.0.5.30" (trước đây là 10.0.0.2)
HOST_H3_IP = DEFAULT_TARGET_SERVER_IP    # "10.0.4.11" (trước đây là 10.0.0.3)

# ==============================================================================
# 4. THÔNG SỐ BĂNG THÔNG ĐƯỜNG TRUYỀN & NGƯỠNG ĐIỀU PHỐI (TRAFFIC & THRESHOLDS)
# ==============================================================================
# Băng thông các tuyến WAN chuẩn hóa theo topo_v1.py
WAN1_PATH_A_BW_MBPS = 20.0     # Đường WAN 1 (Switch s15) - 20 Mbps / 20ms
WAN2_PATH_B_BW_MBPS = 50.0     # Đường WAN 2 (Switch s16) - 50 Mbps / 10ms (Tuyến chính Primary)
WAN3_BACKUP_BW_MBPS = 10.0     # Đường WAN 3 (Switch s17) - 10 Mbps / 30ms (Tuyến dự phòng Backup)

# Băng thông chuẩn của tuyến chính
DEFAULT_LINK_BANDWIDTH_MBPS = WAN2_PATH_B_BW_MBPS  # 50.0 Mbps

import os

# Ngưỡng kích hoạt bẻ tuyến tự động (mặc định 85% tải đường truyền, hỗ trợ cấu hình qua ENV)
SURGE_THRESHOLD_UTILIZATION = float(os.getenv("SURGE_THRESHOLD_UTILIZATION", "0.85"))
SURGE_TRIGGER_BW_MBPS = DEFAULT_LINK_BANDWIDTH_MBPS * SURGE_THRESHOLD_UTILIZATION  # 42.5 Mbps (ở mức 85%)

# Tốc độ tải thử nghiệm iPerf3
NORMAL_TRAFFIC_RATE_MBPS = 15.0  # Tải bình thường (an toàn trên cả đường 20M và 50M)
SURGE_TRAFFIC_RATE_MBPS = 65.0   # Tải đột biến (vượt ngưỡng 50M để kích hoạt bẻ tuyến AI)

# ==============================================================================
# 5. CỔNG SWITCH OPENFLOW (DPID & PORT MAPPING)
# ==============================================================================
# Cổng trên SDN Edge Switch A (s12) nối sang các tuyến WAN
EDGE_A_INTERNAL_PORT = 1   # Nối Access Switch s11
EDGE_A_WAN1_PORT = 2       # Nối WAN1 s15 (Path A: 20M)
EDGE_A_WAN2_PORT = 3       # Nối WAN2 s16 (Path B: 50M)
EDGE_A_WAN3_PORT = 4       # Nối WAN3 s17 (Path C: 10M)

# WARNING: DEPRECATED ALIASES - Tuân thủ Principle XI: Cấm hardcode cổng/tuyến trong logic điều phối.
# Các hằng số dưới đây chỉ được giữ tạm để tương thích ngược cho các đoạn mã legacy.
# Mọi logic điều phối mới BẮT BUỘC khám phá cổng động từ topology_metadata.json (Zero Hardcoding).
PRIMARY_PATH_PORT = EDGE_A_WAN2_PORT  # Cổng 3 (WAN2 s16)
BACKUP_PATH_PORT = EDGE_A_WAN3_PORT   # Cổng 4 (WAN3 s17)

# ==============================================================================
# 6. ĐỊNH DANH THIẾT BỊ VÀ PHÂN VÙNG MẠNG (TOPOLOGY TRUTHFULNESS & ZONE MAPPING)
# ==============================================================================
# Tên thiết bị Switch theo topo_v1.py và topology_metadata.json
# WARNING: DEPRECATED ALIASES - Không dùng để phân biệt nhị phân PRIMARY/BACKUP trong logic điều phối.
PRIMARY_WAN_SWITCH = "s16"    # WAN2 (50 Mbps)
BACKUP_WAN_SWITCH = "s17"     # WAN3 (10 Mbps)
PATH_A_WAN_SWITCH = "s15"     # WAN1 (20 Mbps)
EDGE_SWITCH_A = "s12"         # Edge Switch A (Remote Site A Gateway)
EDGE_SWITCH_B = "s14"         # Edge Switch B (Remote Site B Gateway) - s14 is SDN Edge SW B, s13 is Access SW B

# URL kết nối Backend AI Service (cho phép ghi đè qua biến môi trường)
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

# Bảng ánh xạ phân vùng mạng (Zone Mapping) đồng bộ 100% với topology_metadata.json
HOST_ZONE_MAP = {
    # Vùng DMZ / External Edge (10.0.1.x)
    "ext_usr": "DMZ",
    "ext_traf": "DMZ",
    "h_cloud": "DMZ",
    EXT_USER_IP: "DMZ",
    EXT_TRAFFIC_IP: "DMZ",
    HOST_CLOUD_IP: "DMZ",

    # Trụ sở chính - Main Office LAN (10.0.3.x)
    "h_hr": "MAIN_OFFICE",
    "h_sales": "MAIN_OFFICE",
    "h_it": "MAIN_OFFICE",
    HOST_HR_IP: "MAIN_OFFICE",
    HOST_SALES_IP: "MAIN_OFFICE",
    HOST_IT_IP: "MAIN_OFFICE",

    # Trung tâm Dữ liệu - Enterprise Data Center (10.0.4.x)
    "h_web1": "DATA_CENTER",
    "h_web2": "DATA_CENTER",
    "h_app": "DATA_CENTER",
    "h_db": "DATA_CENTER",
    "h_erp": "DATA_CENTER",
    "h_fileser": "DATA_CENTER",
    "h_fileserver": "DATA_CENTER",
    HOST_WEB1_IP: "DATA_CENTER",
    HOST_WEB2_IP: "DATA_CENTER",
    HOST_APP_IP: "DATA_CENTER",
    HOST_DB_IP: "DATA_CENTER",
    HOST_ERP_IP: "DATA_CENTER",
    HOST_FILESERVER_IP: "DATA_CENTER",

    # Chi nhánh A - Remote Site A (10.0.5.x)
    "h_a1": "REMOTE_A",
    "h_a2": "REMOTE_A",
    "h_traf_a": "REMOTE_A",
    HOST_A1_IP: "REMOTE_A",
    HOST_A2_IP: "REMOTE_A",
    HOST_TRAF_A_IP: "REMOTE_A",

    # Chi nhánh B - Remote Site B (10.0.6.x)
    "h_b1": "REMOTE_B",
    "h_b2": "REMOTE_B",
    "h_traf_b": "REMOTE_B",
    HOST_B1_IP: "REMOTE_B",
    HOST_B2_IP: "REMOTE_B",
    HOST_TRAF_B_IP: "REMOTE_B",
}

# Bảng ánh xạ tiền tố dải mạng (Subnet Prefix Mapping) theo kiến trúc phân vùng topo_v1.py
SUBNET_ZONE_MAP = {
    "10.0.1.": "DMZ",
    "10.0.3.": "MAIN_OFFICE",
    "10.0.4.": "DATA_CENTER",
    "10.0.5.": "REMOTE_A",
    "10.0.6.": "REMOTE_B",
}


