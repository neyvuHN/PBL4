"""
Core Domain Entity: Topology
Đại diện cho đồ thị cấu trúc hạ tầng mạng SDN (Switches, Hosts, Links).
"""

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class Node:
    """Nút mạng (Switch hoặc Host)."""
    node_id: str
    node_type: str  # 'SWITCH' | 'HOST'
    ip_address: str = ""
    dpid: str = ""  # Data Path ID nếu là Switch


@dataclass
class Link:
    """Liên kết giữa hai nút mạng."""
    link_id: str
    src_node: str
    dst_node: str
    src_port: int
    dst_port: int
    capacity_mbps: float = 100.0
    current_load_mbps: float = 0.0
    is_active: bool = True


@dataclass
class NetworkTopology:
    """Đồ thị toàn bộ topology mạng."""
    nodes: Dict[str, Node] = field(default_factory=dict)
    links: Dict[str, Link] = field(default_factory=dict)
    primary_path: List[str] = field(default_factory=lambda: ["S1", "S2", "H3"])
    backup_path: List[str] = field(default_factory=lambda: ["S1", "S3", "H3"])
    active_path: str = "PRIMARY"
