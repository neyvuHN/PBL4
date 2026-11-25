"""
Arbitrary Topologies Fixtures - Độc lập hoàn toàn với metadata thực tế.
Cung cấp các đồ thị:
1. ARBITRARY_TRIANGLE_TOPOLOGY: 3 nodes (sw_alpha, sw_beta, sw_gamma)
2. ARBITRARY_RING_TOPOLOGY: 4 nodes (r1, r2, r3, r4)
3. ARBITRARY_MULTI_PATH_MESH: 5 nodes (src_sw, p1_sw, p2_sw, p3_sw, dst_sw)
"""

ARBITRARY_MULTI_PATH_MESH = {
    "version": "e2e-mesh-3.0",
    "description": "5-node Mesh with 3 disjoint transit paths",
    "policy_thresholds": {
        "congestion_ratio": 0.75,
        "restore_ratio": 0.35,
        "sla_max_delay_ms": 40.0,
        "reference_bandwidth_mbps": 100.0,
        "consecutive_congested_count": 2,
        "consecutive_normal_count": 3
    },
    "devices": {
        "sw_src": {"dpid": "0x11", "bandwidth": 1000.0, "type": "switch", "zone": "SRC_ZONE"},
        "sw_p1": {"dpid": "0x12", "bandwidth": 1000.0, "type": "switch", "zone": "TRANSIT_1"},
        "sw_p2": {"dpid": "0x13", "bandwidth": 1000.0, "type": "switch", "zone": "TRANSIT_2"},
        "sw_p3": {"dpid": "0x14", "bandwidth": 1000.0, "type": "switch", "zone": "TRANSIT_3"},
        "sw_dst": {"dpid": "0x15", "bandwidth": 1000.0, "type": "switch", "zone": "DST_ZONE"},
        "h_src": {"ip": "10.0.1.10", "mac": "00:00:00:00:00:11", "switch": "sw_src", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "SRC_ZONE"},
        "h_dst": {"ip": "10.0.4.11", "mac": "00:00:00:00:00:15", "switch": "sw_dst", "port": 1, "bandwidth": 100.0, "type": "host", "zone": "DST_ZONE"}
    },
    "links": [
        # Path 1: sw_src <-> sw_p1 <-> sw_dst (Dung lượng 50M, trễ 10ms)
        {"src": "sw_src", "src_port": 2, "dst": "sw_p1", "dst_port": 1, "capacity_mbps": 50.0, "base_delay_ms": 5.0, "loss_rate": 0.0, "max_queue_size": 100},
        {"src": "sw_p1", "src_port": 2, "dst": "sw_dst", "dst_port": 2, "capacity_mbps": 50.0, "base_delay_ms": 5.0, "loss_rate": 0.0, "max_queue_size": 100},
        # Path 2: sw_src <-> sw_p2 <-> sw_dst (Dung lượng 100M, trễ 4ms - Tối ưu)
        {"src": "sw_src", "src_port": 3, "dst": "sw_p2", "dst_port": 1, "capacity_mbps": 100.0, "base_delay_ms": 2.0, "loss_rate": 0.0, "max_queue_size": 100},
        {"src": "sw_p2", "src_port": 2, "dst": "sw_dst", "dst_port": 3, "capacity_mbps": 100.0, "base_delay_ms": 2.0, "loss_rate": 0.0, "max_queue_size": 100},
        # Path 3: sw_src <-> sw_p3 <-> sw_dst (Dung lượng 20M, trễ 20ms - Thắt cổ chai)
        {"src": "sw_src", "src_port": 4, "dst": "sw_p3", "dst_port": 1, "capacity_mbps": 20.0, "base_delay_ms": 10.0, "loss_rate": 0.0, "max_queue_size": 100},
        {"src": "sw_p3", "src_port": 2, "dst": "sw_dst", "dst_port": 4, "capacity_mbps": 20.0, "base_delay_ms": 10.0, "loss_rate": 0.0, "max_queue_size": 100}
    ]
}
