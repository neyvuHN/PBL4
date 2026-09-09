"""
Network Environment Configuration
Cấu hình IP, Port, băng thông mặc định và các tham số môi trường giả lập Mininet.
"""

# Controller configuration
CONTROLLER_IP = "127.0.0.1"
CONTROLLER_PORT = 6653
RYU_REST_PORT = 8080

# Topology Hosts IP
HOST_H1_IP = "10.0.0.1"  # Normal User
HOST_H2_IP = "10.0.0.2"  # Traffic Generator / Surge Host
HOST_H3_IP = "10.0.0.3"  # Target Server

# Bandwidth & Threshold Defaults
DEFAULT_LINK_BANDWIDTH_MBPS = 100.0  # Dynamic link limit
SURGE_THRESHOLD_UTILIZATION = 0.85   # 85% bandwidth utilization triggers reroute
NORMAL_TRAFFIC_RATE_MBPS = 25.0
SURGE_TRAFFIC_RATE_MBPS = 100.0

# OpenFlow Switch Ports
PRIMARY_PATH_PORT = 2  # Switch S1 -> Switch S2
BACKUP_PATH_PORT = 3   # Switch S1 -> Switch S3
