"""
Test Passive Monitoring (OpenFlow Port Stats Utilization & Flow Stats Top Heavy Flows)
Kiểm thử chức năng tính % Utilization theo cổng và bóc tách Top Heavy Flows.
"""

import time
import pytest
from unittest.mock import MagicMock, patch
from controller.monitor import ControllerMonitor


@pytest.fixture
def monitor():
    """Tạo instance ControllerMonitor cho kiểm thử."""
    mon = ControllerMonitor(ryu_base_url="http://localhost:8080")
    return mon


def test_port_capacity_resolution(monitor):
    """Kiểm tra độ chính xác của hàm tra cứu công suất cổng từ topology_metadata.json."""
    # WAN2 link (s12-eth3 nối với s16) -> 50 Mbps
    cap_wan2 = monitor.get_port_capacity("12", 3)
    assert cap_wan2 == 50.0

    # WAN1 link (s12-eth2 nối với s15) -> 20 Mbps
    cap_wan1 = monitor.get_port_capacity("12", 2)
    assert cap_wan1 == 20.0

    # WAN3 backup link (s12-eth4 nối với s17) -> 10 Mbps
    cap_wan3 = monitor.get_port_capacity("12", 4)
    assert cap_wan3 == 10.0

    # Core link (s6-eth4 nối với s7) -> 1000 Mbps
    cap_core = monitor.get_port_capacity("6", 4)
    assert cap_core == 1000.0


def test_port_utilization_calculation(monitor):
    """Kiểm tra tính toán % Utilization cho từng cổng switch."""
    # Mock get_switches trả về switch 12
    monitor.get_switches = MagicMock(return_value=["12"])

    # Giả lập 2 lần đo Port Stats cách nhau 1 giây trên cổng 3 (WAN2, capacity 50 Mbps)
    t0 = 1000.0
    t1 = 1001.0

    # Lần 1: Khởi tạo snapshot
    port_stat_1 = [{
        "port_no": 3,
        "rx_bytes": 10_000_000,
        "tx_bytes": 10_000_000,
        "rx_packets": 1000,
        "tx_packets": 1000,
        "rx_dropped": 0,
        "tx_dropped": 0,
        "rx_errors": 0,
        "tx_errors": 0
    }]

    with patch("time.time", return_value=t0):
        monitor.get_port_stats = MagicMock(return_value=port_stat_1)
        res0 = monitor.get_network_telemetry()
        assert "port_utilization_map" in res0

    # Lần 2: Sau 1s, truyền thêm 5,000,000 bytes (~40 Mbps)
    # 5,000,000 * 8 / 1e6 = 40.0 Mbps -> Util trên 50 Mbps = 40.0 / 50.0 = 80.0%
    port_stat_2 = [{
        "port_no": 3,
        "rx_bytes": 10_000_000,
        "tx_bytes": 15_000_000,
        "rx_packets": 1000,
        "tx_packets": 5000,
        "rx_dropped": 0,
        "tx_dropped": 0,
        "rx_errors": 0,
        "tx_errors": 0
    }]

    with patch("time.time", return_value=t1):
        monitor.get_port_stats = MagicMock(return_value=port_stat_2)
        res1 = monitor.get_network_telemetry()

    assert "port_utilization_map" in res1
    util_val = res1["port_utilization_map"].get("12_3")
    assert util_val is not None
    assert 78.0 <= util_val <= 82.0


def test_top_heavy_flows_extraction(monitor):
    """Kiểm tra thuật toán phát hiện và xếp hạng Top Heavy Flows."""
    # Chuẩn bị dữ liệu Flow Stats mẫu từ Ryu OpenFlow 1.3
    # Flow 1 (Surge Traffic): UDP h_traf_a (10.0.5.30) -> h_web1 (10.0.4.11) port 5201
    flow_surge = {
        "priority": 100,
        "table_id": 0,
        "duration_sec": 10,
        "byte_count": 10_000_000,
        "packet_count": 8000,
        "match": {
            "in_port": 1,
            "eth_type": 2048,
            "ipv4_src": "10.0.5.30",
            "ipv4_dst": "10.0.4.11",
            "ip_proto": 17,
            "udp_dst": 5201
        },
        "actions": ["OUTPUT:3"]
    }

    # Flow 2 (Normal Traffic): TCP h_a1 (10.0.5.10) -> h_web1 (10.0.4.11) port 80
    flow_normal = {
        "priority": 100,
        "table_id": 0,
        "duration_sec": 30,
        "byte_count": 2_000_000,
        "packet_count": 2000,
        "match": {
            "in_port": 1,
            "eth_type": 2048,
            "ipv4_src": "10.0.5.10",
            "ipv4_dst": "10.0.4.11",
            "ip_proto": 6,
            "tcp_dst": 80
        },
        "actions": ["OUTPUT:3"]
    }

    # Flow 3 (Table-miss): priority 0
    flow_table_miss = {
        "priority": 0,
        "table_id": 0,
        "duration_sec": 100,
        "byte_count": 500_000,
        "packet_count": 500,
        "match": {},
        "actions": ["OUTPUT:CONTROLLER"]
    }

    # Lần 1: Snapshot ban đầu tại t = 2000.0
    t0 = 2000.0
    monitor.get_flow_stats = MagicMock(return_value=[flow_surge, flow_normal, flow_table_miss])

    with patch("time.time", return_value=t0):
        # Khởi tạo snapshot cho flow tracking
        _ = monitor.get_top_heavy_flows(top_n=3, dpids=["12"])

    # Lần 2: Tại t = 2001.0 (+1s)
    # Flow surge tăng thêm 5,000,000 bytes (~40 Mbps)
    # Flow normal tăng thêm 125,000 bytes (~1 Mbps)
    t1 = 2001.0
    flow_surge_updated = dict(flow_surge, byte_count=15_000_000, packet_count=12000)
    flow_normal_updated = dict(flow_normal, byte_count=2_125_000, packet_count=2100)
    flow_table_miss_updated = dict(flow_table_miss, byte_count=500_100)

    monitor.get_flow_stats = MagicMock(return_value=[
        flow_surge_updated, flow_normal_updated, flow_table_miss_updated
    ])

    with patch("time.time", return_value=t1):
        top_flows = monitor.get_top_heavy_flows(top_n=2, dpids=["12"])

    assert len(top_flows) == 2

    # Flow 1 phải là Flow Surge (UDP port 5201)
    flow_1 = top_flows[0]
    assert flow_1["src_ip"] == "10.0.5.30"
    assert flow_1["dst_ip"] == "10.0.4.11"
    assert flow_1["protocol"] == "UDP"
    assert flow_1["dst_port"] == 5201
    assert 38.0 <= flow_1["bandwidth_mbps"] <= 42.0

    # Flow 2 phải là Flow Normal (TCP port 80)
    flow_2 = top_flows[1]
    assert flow_2["src_ip"] == "10.0.5.10"
    assert flow_2["dst_ip"] == "10.0.4.11"
    assert flow_2["protocol"] == "TCP"
    assert flow_2["dst_port"] == 80
    assert 0.8 <= flow_2["bandwidth_mbps"] <= 1.2
