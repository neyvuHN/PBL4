"""
Unit Tests for Topology Validator & Runtime Gatekeeper (Principle VIII, X, XI)
"""

import unittest
from backend_ai.utils.topology_validator import (
    validate_topology_metadata,
    parse_bandwidth_mbps,
    parse_delay_ms
)


class TestTopologyValidator(unittest.TestCase):

    def test_01_parse_bandwidth_and_delay(self):
        """Kiểm tra độ chính xác của hàm parse đơn vị đo lường."""
        self.assertEqual(parse_bandwidth_mbps("100M"), 100.0)
        self.assertEqual(parse_bandwidth_mbps("1G"), 1000.0)
        self.assertEqual(parse_bandwidth_mbps("50Mbps"), 50.0)
        self.assertEqual(parse_bandwidth_mbps(20), 20.0)
        with self.assertRaises(ValueError):
            parse_bandwidth_mbps(-10)

        self.assertEqual(parse_delay_ms("1ms"), "1ms")
        self.assertEqual(parse_delay_ms("20ms"), "20ms")
        self.assertEqual(parse_delay_ms("0.5s"), "500ms")
        self.assertEqual(parse_delay_ms(5), "5ms")
        with self.assertRaises(ValueError):
            parse_delay_ms(-5)

    def test_02_valid_minimal_topology(self):
        """Kiểm tra một topology tối thiểu hợp lệ 100%."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {
                    "dpid": "0000000000000001",
                    "label": "Switch 1",
                    "sublabel": "S1 Access",
                    "type": "switch",
                    "tier": 1,
                    "is_critical": False,
                    "zone": "LAN"
                },
                "h1": {
                    "ip": "10.0.1.10/24",
                    "mac": "00:00:00:00:01:10",
                    "bandwidth": "100M",
                    "label": "Host 1",
                    "sublabel": "Workstation H1",
                    "type": "host",
                    "zone": "LAN",
                    "attached_switch": "1",
                    "attached_port": 1
                }
            },
            "links": [
                {
                    "src": "1",
                    "src_port": 1,
                    "dst": "h1",
                    "dst_port": 1,
                    "capacity": "100M",
                    "delay": "1ms",
                    "max_queue_size": 1000
                }
            ],
            "zones": {
                "LAN": {
                    "display_name": "Local Area Network",
                    "order": 1,
                    "color_theme": "blue",
                    "color_hex": "#3b82f6"
                }
            }
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertTrue(is_valid, f"Expected valid, got errors: {errors}")
        self.assertEqual(len(errors), 0)

    def test_03_detect_bare_ip_without_cidr(self):
        """Phát hiện lỗi IP trần không có mặt nạ mạng /24."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001"},
                "h1": {
                    "ip": "10.0.1.10", # Thiếu /24
                    "mac": "00:00:00:00:01:10",
                    "bandwidth": "100M"
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1}
            ]
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Subnet CIDR" in e for e in errors))

    def test_04_detect_invalid_dpid(self):
        """Phát hiện DPID sai định dạng (chữ hoa, không đủ 16 ký tự)."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "000000000000001G"}, # Ký tự G không phải hex
                "h1": {"ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M"}
            },
            "links": [{"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1}]
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("dpid không hợp lệ" in e for e in errors))

    def test_05_detect_port_conflict(self):
        """Phát hiện xung đột cắm 2 dây cáp vào cùng 1 cổng switch."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001"},
                "h1": {"ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M"},
                "h2": {"ip": "10.0.1.20/24", "mac": "00:00:00:00:01:20", "bandwidth": "100M"}
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1},
                {"src": "1", "src_port": 1, "dst": "h2", "dst_port": 1} # Trùng switch 1 port 1
            ]
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Xung đột cổng vật lý" in e for e in errors))

    def test_06_detect_reserved_openflow_port(self):
        """Phát hiện cổng >= 65280 bị OpenFlow bảo lưu."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001"},
                "h1": {"ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M"}
            },
            "links": [
                {"src": "1", "src_port": 65534, "dst": "h1", "dst_port": 1} # OFPP_LOCAL = 65534
            ]
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("vi phạm dải cổng OpenFlow" in e for e in errors))

    def test_07_detect_int_datatype_in_links(self):
        """Phát hiện 'src': 1 kiểu int thay vì chuỗi '1'."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001"},
                "h1": {"ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M"}
            },
            "links": [
                {"src": 1, "src_port": 1, "dst": "h1", "dst_port": 1} # src là int 1
            ]
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("BẮT BUỘC phải là kiểu chuỗi" in e for e in errors))

    def test_08_detect_ghost_fallback_profile(self):
        """Phát hiện khối link_profiles bị cấm theo Principle X & XII."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001"},
                "h1": {"ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M"}
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "link_profiles": {
                "default_access": {"bandwidth": "100M", "delay": "1ms"}
            }
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("TUYỆT ĐỐI CẤM 'link_profiles'" in e for e in errors))

    def test_09_detect_invalid_is_critical_type(self):
        """Phát hiện trường is_critical không phải kiểu boolean."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "is_critical": "yes"},
                "h1": {"ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M"}
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1}
            ]
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("is_critical" in e for e in errors))

    def test_10_detect_default_route_gateway_mismatch(self):
        """Phát hiện default_route của host không khớp gateway_ip của switch."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "gateway_ip": "10.0.1.1"},
                "h1": {
                    "ip": "10.0.1.10/24",
                    "mac": "00:00:00:00:01:10",
                    "bandwidth": "100M",
                    "attached_switch": "1",
                    "attached_port": 1,
                    "default_route": "10.0.99.1"  # Mismatch với 10.0.1.1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1}
            ]
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("không khớp với gateway_ip" in e for e in errors))

    def test_11_detect_invalid_zone_color(self):
        """Phát hiện mã màu color_hex của Zone sai định dạng regex."""
        topo = {
            "version": "1.0.0",
            "devices": {"1": {"dpid": "0000000000000001"}},
            "links": [],
            "zones": {
                "LAN": {
                    "display_name": "LAN",
                    "order": 1,
                    "color_theme": "blue",
                    "color_hex": "blue"  # Sai định dạng #RRGGBB
                }
            }
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("color_hex" in e for e in errors))

    def test_12_detect_invariant_12_nic_exceeds_link(self):
        """Phát hiện vi phạm Invariant 12: Host NIC > Link Capacity."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {
                    "dpid": "0000000000000001",
                    "label": "Switch 1",
                    "sublabel": "S1 Access",
                    "type": "switch",
                    "tier": 1,
                    "is_critical": False,
                    "zone": "LAN"
                },
                "h1": {
                    "ip": "10.0.1.10/24",
                    "mac": "00:00:00:00:01:10",
                    "bandwidth": "1000M",  # 1000 Mbps
                    "label": "Host 1",
                    "sublabel": "Host H1",
                    "type": "host",
                    "zone": "LAN",
                    "attached_switch": "1",
                    "attached_port": 1
                }
            },
            "links": [
                {
                    "src": "1",
                    "src_port": 1,
                    "dst": "h1",
                    "dst_port": 1,
                    "capacity": "100M",  # Chỉ có 100 Mbps < 1000 Mbps
                    "delay": "1ms",
                    "max_queue_size": 1000
                }
            ],
            "zones": {
                "LAN": {
                    "display_name": "Local Area Network",
                    "order": 1,
                    "color_theme": "blue",
                    "color_hex": "#3b82f6"
                }
            }
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Invariant 12" in e for e in errors))

    def test_13_detect_missing_mandatory_ui_fields(self):
        """Phát hiện thiếu các trường UI bắt buộc (label, sublabel, tier, is_critical, zone, type)."""
        # Switch chỉ có dpid mà thiếu toàn bộ UI fields
        topo_sw = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001"}
            },
            "links": []
        }
        is_valid, errors = validate_topology_metadata(topo_sw)
        self.assertFalse(is_valid)
        self.assertTrue(any("is_critical" in e for e in errors))
        self.assertTrue(any("tier" in e for e in errors))
        self.assertTrue(any("label" in e for e in errors))
        self.assertTrue(any("sublabel" in e for e in errors))
        self.assertTrue(any("type" in e for e in errors))
        self.assertTrue(any("zone" in e for e in errors))

        # Host thiếu sublabel và zone
        topo_host = {
            "version": "1.0.0",
            "devices": {
                "h1": {
                    "ip": "10.0.1.10/24",
                    "mac": "00:00:00:00:01:10",
                    "bandwidth": "100M",
                    "label": "Host 1",
                    "type": "host",
                    "attached_switch": "1",
                    "attached_port": 1
                }
            },
            "links": []
        }
        is_valid_h, errors_h = validate_topology_metadata(topo_host)
        self.assertFalse(is_valid_h)
        self.assertTrue(any("sublabel" in e for e in errors_h))
        self.assertTrue(any("zone" in e for e in errors_h))

        # Host thiếu attached_switch và attached_port
        topo_host_att = {
            "version": "1.0.0",
            "devices": {
                "h1": {
                    "ip": "10.0.1.10/24",
                    "mac": "00:00:00:00:01:10",
                    "bandwidth": "100M",
                    "label": "Host 1",
                    "sublabel": "Host Sub",
                    "type": "host",
                    "zone": "LAN"
                }
            },
            "links": []
        }
        is_valid_att, errors_att = validate_topology_metadata(topo_host_att)
        self.assertFalse(is_valid_att)
        self.assertTrue(any("attached_switch" in e for e in errors_att))
        self.assertTrue(any("attached_port" in e for e in errors_att))


if __name__ == "__main__":
    unittest.main()
