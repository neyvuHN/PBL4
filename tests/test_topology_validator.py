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
        """Kiểm tra độ chính xác của hàm parse đơn vị đo lường và fail-fast <= 0 / format (Principle VIII.1, VIII.8, XII)."""
        self.assertEqual(parse_bandwidth_mbps("100M"), 100.0)
        self.assertEqual(parse_bandwidth_mbps("1G"), 1000.0)
        self.assertEqual(parse_bandwidth_mbps("50Mbps"), 50.0)
        self.assertEqual(parse_bandwidth_mbps(20), 20.0)
        with self.assertRaises(ValueError):
            parse_bandwidth_mbps(-10)
        with self.assertRaises(ValueError):
            parse_bandwidth_mbps("-100M")
        with self.assertRaises(ValueError):
            parse_bandwidth_mbps("0M")
        with self.assertRaises(ValueError):
            parse_bandwidth_mbps("0")
        with self.assertRaises(ValueError):
            parse_bandwidth_mbps("abc")

        self.assertEqual(parse_delay_ms("1ms"), "1ms")
        self.assertEqual(parse_delay_ms("20ms"), "20ms")
        self.assertEqual(parse_delay_ms("0.5s"), "500ms")
        self.assertEqual(parse_delay_ms(5), "5ms")
        with self.assertRaises(ValueError):
            parse_delay_ms(-5)
        with self.assertRaises(ValueError):
            parse_delay_ms("-10ms")
        with self.assertRaises(ValueError):
            parse_delay_ms("abc")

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
            },
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60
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
            },
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60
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

    def test_14_arbitrary_switch_naming_without_lstrip_corruption(self):
        """Principle XI.6: Đảm bảo tên switch tùy ý (spine1, sw1, south_gw) không bị cắt tỉa giòn bởi lstrip."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "spine1": {
                    "dpid": "000000000000000a",
                    "label": "Spine Switch 1",
                    "sublabel": "Spine-1",
                    "type": "switch",
                    "tier": 1,
                    "is_critical": False,
                    "zone": "CORE"
                },
                "south_gw": {
                    "dpid": "000000000000000b",
                    "label": "South Gateway",
                    "sublabel": "South GW",
                    "type": "switch",
                    "tier": 2,
                    "is_critical": False,
                    "zone": "CORE",
                    "gateway_ip": "10.0.2.1/24"
                },
                "h_south": {
                    "ip": "10.0.2.10/24",
                    "mac": "00:00:00:00:02:10",
                    "bandwidth": "100M",
                    "label": "South Host",
                    "sublabel": "Host South",
                    "type": "host",
                    "zone": "CORE",
                    "attached_switch": "south_gw",
                    "attached_port": 1,
                    "default_route": "10.0.2.1"
                }
            },
            "links": [
                {
                    "src": "spine1",
                    "src_port": 1,
                    "dst": "south_gw",
                    "dst_port": 2,
                    "capacity": "1G",
                    "delay": "1ms",
                    "max_queue_size": 1000
                },
                {
                    "src": "south_gw",
                    "src_port": 1,
                    "dst": "h_south",
                    "dst_port": 1,
                    "capacity": "100M",
                    "delay": "1ms",
                    "max_queue_size": 1000
                }
            ],
            "zones": {
                "CORE": {
                    "display_name": "Core Zone",
                    "order": 1,
                    "color_theme": "indigo",
                    "color_hex": "#6366f1"
                }
            },
            "policy_thresholds": {
                "congestion_ratio": 0.85,
                "restore_ratio": 0.60
            }
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertTrue(is_valid, f"Expected valid topology with arbitrary names, got errors: {errors}")
        self.assertEqual(len(errors), 0)

    def test_15_fastapi_lifespan_fail_fast(self):
        """Principle X & VIII: Kiểm tra tích hợp fail-fast của validate_topology_metadata trong lifespan."""
        import asyncio
        import os
        from unittest.mock import patch
        from backend_ai.main import lifespan, app

        async def run_test():
            # Trường hợp 1: Metadata không tồn tại -> Bắt buộc ném RuntimeError chặn đứng server
            with patch.dict(os.environ, {"TOPOLOGY_METADATA_PATH": "/non/existent/path.json"}):
                with self.assertRaises(RuntimeError) as ctx:
                    async with lifespan(app):
                        pass
                self.assertIn("THẤT BẠI", str(ctx.exception))

            # Trường hợp 2: Metadata hợp lệ mặc định -> lifespan hoạt động bình thường
            async with lifespan(app):
                # Server khởi động thành công
                self.assertTrue(True)

        asyncio.run(run_test())

    def test_16_detect_missing_policy_thresholds_or_zones(self):
        """Principle X & VIII.2: Thẩm định bắt buộc policy_thresholds và zones."""
        # Thiếu policy_thresholds
        topo_no_pt = {
            "version": "1.0.0",
            "devices": {"1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"}},
            "links": [{"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}}
        }
        is_valid, errors = validate_topology_metadata(topo_no_pt)
        self.assertFalse(is_valid)
        self.assertTrue(any("policy_thresholds" in e for e in errors))

        # Thiếu zones
        topo_no_zones = {
            "version": "1.0.0",
            "devices": {"1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"}},
            "links": [{"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}],
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_z, errors_z = validate_topology_metadata(topo_no_zones)
        self.assertFalse(is_valid_z)
        self.assertTrue(any("zones" in e for e in errors_z))

    def test_17_detect_isolated_switch(self):
        """Principle XII.2 & II: Phát hiện switch bị cô lập hoàn toàn không nối link nào."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "s99": {"dpid": "0000000000000099", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S99", "sublabel": "S99"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Switch 's99' bị cô lập hoàn toàn" in e for e in errors))

    def test_18_detect_isolated_host_even_with_attached_switch(self):
        """Principle II & VIII.2: Host khai báo attached_switch nhưng thiếu cáp trong links phải bị bắt lỗi."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "2": {"dpid": "0000000000000002", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S2", "sublabel": "S2"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                # Chỉ có link giữa switch 1 và switch 2, KHÔNG có link nào tới host h1!
                {"src": "1", "src_port": 2, "dst": "2", "dst_port": 1, "capacity": "1G", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Host 'h1' bị cô lập hoàn toàn" in e for e in errors))

    def test_19_detect_default_route_without_gateway_ip_on_switch(self):
        """Principle VIII.2: Host có default_route nhưng switch không cấu hình gateway_ip phải bị bắt lỗi."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {
                    "dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN",
                    "label": "S1", "sublabel": "S1"
                    # KHÔNG có gateway_ip!
                },
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1,
                    "default_route": "10.0.1.1"
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("chưa cấu hình gateway_ip" in e for e in errors))

    def test_20_require_orchestration_profiles_flag(self):
        """Kiểm tra cờ require_orchestration_profiles: True bắt buộc 5 khối gốc, False cho phép đồ thị thuần túy."""
        pure_graph_topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ]
        }
        # Mặc định (require_orchestration_profiles=True) -> Thất bại vì thiếu zones & policy_thresholds & UI fields
        is_valid_default, errors_default = validate_topology_metadata(pure_graph_topo)
        self.assertFalse(is_valid_default)
        self.assertTrue(any("policy_thresholds" in e for e in errors_default))
        self.assertTrue(any("zones" in e for e in errors_default))

        # require_orchestration_profiles=False -> Thành công với đồ thị thuần túy
        is_valid_pure, errors_pure = validate_topology_metadata(pure_graph_topo, require_orchestration_profiles=False)
        self.assertTrue(is_valid_pure, f"Expected valid for pure graph topo, got errors: {errors_pure}")
        self.assertEqual(len(errors_pure), 0)

    def test_21_detect_forbidden_bandwidth_on_link(self):
        """Principle X.2 & 2.9: Bắt buộc dùng 'capacity' trên links, cấm dùng 'bandwidth'."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                # Dùng sai 'bandwidth' trên link
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "bandwidth": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("thiếu thông số băng thông 'capacity'" in e for e in errors))
        self.assertTrue(any("TUYỆT ĐỐI CẤM trường 'bandwidth' trên 'links'" in e for e in errors))

    def test_22_support_flexible_cidr_subnet_masks(self):
        """Principle XI.6 & 2.10: Regex CIDR_IP_REGEX hỗ trợ mọi subnet mask thực tế từ /1 tới /32."""
        from backend_ai.utils.topology_validator import CIDR_IP_REGEX
        valid_cidrs = ["10.0.1.1/29", "192.168.1.100/27", "172.16.0.1/22", "10.0.0.1/30", "10.0.0.1/8", "10.0.0.1/32", "10.0.0.1/1"]
        for cidr in valid_cidrs:
            self.assertIsNotNone(CIDR_IP_REGEX.match(cidr), f"CIDR hợp lệ bị từ chối: {cidr}")

        invalid_cidrs = ["10.0.1.1/0", "10.0.1.1/33", "10.0.1.1/abc", "10.0.1.1/"]
        for cidr in invalid_cidrs:
            self.assertIsNone(CIDR_IP_REGEX.match(cidr), f"CIDR bất hợp lệ bị chấp nhận: {cidr}")

    def test_23_detect_invalid_device_type(self):
        """Principle II & 2.11: Kiểm tra tính hợp lệ của thuộc tính 'type' trên Switch và Host."""
        # Switch có type không hợp lệ
        topo_sw = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "alien_device", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [{"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_sw, errors_sw = validate_topology_metadata(topo_sw)
        self.assertFalse(is_valid_sw)
        self.assertTrue(any("Switch '1' có 'type': 'alien_device' không hợp lệ" in e for e in errors_sw))

        # Host có type không hợp lệ
        topo_h = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "switch", "zone": "LAN",  # Host gán nhãn switch
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [{"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_h, errors_h = validate_topology_metadata(topo_h)
        self.assertFalse(is_valid_h)
        self.assertTrue(any("Host 'h1' có 'type': 'switch' không hợp lệ" in e for e in errors_h))

    def test_24_polymorphic_node_resolution_in_links(self):
        """Principle IX.3 & XI & 2.12: Tra cứu node trong links đồng bộ đa hình ('1' <-> 's1')."""
        # Switch là '1', link cấu hình 's1' -> Không được báo lỗi 'không tồn tại'
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                # src là 's1', trong khi devices key là '1'
                {"src": "s1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertTrue(is_valid, f"Expected valid with polymorphic node name 's1', got: {errors}")
        self.assertEqual(len(errors), 0)

        # Phát hiện vòng lặp tự thân đa hình '1' <-> 's1'
        topo_self_loop = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"}
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "s1", "dst_port": 2, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_loop, errors_loop = validate_topology_metadata(topo_self_loop)
        self.assertFalse(is_valid_loop)
        self.assertTrue(any("Cấm vòng lặp tự thân" in e for e in errors_loop))

    def test_25_detect_invariant_7_port_str_int_polymorphism(self):
        """Principle IX.3 & 2.13: Invariant 7 so sánh cổng đa hình không bị False Positive khi port là chuỗi."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 2  # int 2
                }
            },
            "links": [
                # src_port là chuỗi "2", Invariant 7 phải parse an toàn sang int 2 để so khớp
                {"src": "1", "src_port": "2", "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertTrue(is_valid, f"Expected valid port comparison, got errors: {errors}")
        self.assertEqual(len(errors), 0)

    def test_26_detect_zone_not_in_empty_or_declared_zones(self):
        """Principle VIII.2 & X.3 & 2.14: Ngăn chặn silent bypass kiểm tra zone khi tập zones rỗng hoặc không tồn tại."""
        # zones rỗng nhưng host khai báo zone không tồn tại
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "UNKNOWN_ZONE", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "UNKNOWN_ZONE",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("không tồn tại trong khối 'zones'" in e for e in errors))

    def test_27_detect_duplicate_host_ips_different_subnet_masks(self):
        """Principle VIII.1 & II & 2.15: Bắt trùng lặp địa chỉ IP giữa các host ngay cả khi khác subnet mask."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                },
                "h2": {
                    "ip": "10.0.1.10/16",  # Trùng IP 10.0.1.10 dù khác mask /16
                    "mac": "00:00:00:00:01:20", "bandwidth": "100M",
                    "label": "Host 2", "sublabel": "H2", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 2
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000},
                {"src": "1", "src_port": 2, "dst": "h2", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Trùng lặp địa chỉ IP giữa các host: '10.0.1.10'" in e for e in errors))

    def test_28_detect_ip_conflict_between_switch_gateway_and_host(self):
        """Principle II & VIII.1 & 2.16: Bắt xung đột địa chỉ IP giữa gateway_ip của switch và IP của host."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {
                    "dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN",
                    "label": "S1", "sublabel": "S1",
                    "gateway_ip": "10.0.1.1"  # Gateway của switch
                },
                "h1": {
                    "ip": "10.0.1.1/24",  # Xung đột trực tiếp với gateway_ip 10.0.1.1
                    "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Xung đột địa chỉ IP: IP '10.0.1.1' trên host 'h1' trùng với gateway_ip" in e for e in errors))

    def test_29_detect_invalid_ipv4_octet_exceeding_255(self):
        """Principle II & 2.17: Từ chối địa chỉ IP có octet vượt quá 255 (RFC 791)."""
        # Host có IP octet 999
        topo_h = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "999.888.777.666/24",  # Octet > 255
                    "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_h, errors_h = validate_topology_metadata(topo_h)
        self.assertFalse(is_valid_h)
        self.assertTrue(any("999.888.777.666/24' không hợp lệ" in e for e in errors_h))

        # Switch có gateway_ip octet 300
        topo_sw = {
            "version": "1.0.0",
            "devices": {
                "1": {
                    "dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN",
                    "label": "S1", "sublabel": "S1", "gateway_ip": "300.1.1.1"  # Octet > 255
                },
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_sw, errors_sw = validate_topology_metadata(topo_sw)
        self.assertFalse(is_valid_sw)
        self.assertTrue(any("gateway_ip' không hợp lệ: '300.1.1.1'" in e for e in errors_sw))

    def test_30_detect_attached_port_out_of_openflow_range_or_reserved(self):
        """Principle XI.1 & 2.18: Từ chối attached_port nằm ngoài 1 <= port <= 65279 (cổng bảo lưu OFPP_RESERVED)."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 65534  # OFPP_LOCAL
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("Host 'h1' có 'attached_port' không hợp lệ: 65534" in e for e in errors))

    def test_31_detect_boolean_coercion_trap(self):
        """Principle VIII & 2.19: Chặn đứng bẫy ép kiểu boolean thành integer (isinstance(True, int) == True)."""
        # 1. max_queue_size là boolean
        topo_queue_bool = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": True}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_q, errors_q = validate_topology_metadata(topo_queue_bool)
        self.assertFalse(is_valid_q)
        self.assertTrue(any("max_queue_size' là kiểu boolean" in e for e in errors_q))

        # 2. tier là boolean
        topo_tier_bool = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": True, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_t, errors_t = validate_topology_metadata(topo_tier_bool)
        self.assertFalse(is_valid_t)
        self.assertTrue(any("Switch '1' có 'tier' không phải số nguyên >= 1" in e for e in errors_t))

        # 3. attached_port là boolean
        topo_port_bool = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": True
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid_p, errors_p = validate_topology_metadata(topo_port_bool)
        self.assertFalse(is_valid_p)
        self.assertTrue(any("Host 'h1' có 'attached_port' không hợp lệ: True" in e for e in errors_p))

    def test_32_detect_host_default_route_and_subnet_mismatch(self):
        """Principle II & 2.20: Kiểm tra tính hợp lệ về mặt định tuyến L3 giữa Host IP và default_route."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {
                    "dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN",
                    "label": "S1", "sublabel": "S1", "gateway_ip": "192.168.1.1"
                },
                "h1": {
                    "ip": "10.0.3.20/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1,
                    "default_route": "192.168.1.1"  # Khác subnet với 10.0.3.20/24
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("nằm ngoài subnet '10.0.3.0/24' của host" in e for e in errors))

    def test_33_detect_direct_host_to_host_link(self):
        """Principle II & 2.21: Cấm liên kết trực tiếp giữa Host với Host trong SDN."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "h1": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Host 1", "sublabel": "H1", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                },
                "h2": {
                    "ip": "10.0.1.20/24", "mac": "00:00:00:00:01:20", "bandwidth": "100M",
                    "label": "Host 2", "sublabel": "H2", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 2
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "h1", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000},
                {"src": "1", "src_port": 2, "dst": "h2", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000},
                # Cáp trực tiếp giữa h1 và h2
                {"src": "h1", "src_port": 2, "dst": "h2", "dst_port": 2, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("TUYỆT ĐỐI CẤM liên kết trực tiếp giữa Host và Host" in e for e in errors))

    def test_34_reject_oversized_linux_interface_name(self):
        """Invariant 14: Chặn tên thiết bị làm '<node>-eth<port>' vượt 15 ký tự của Linux IFNAMSIZ."""
        topo = {
            "version": "1.0.0",
            "devices": {
                "1": {"dpid": "0000000000000001", "type": "switch", "tier": 1, "is_critical": False, "zone": "LAN", "label": "S1", "sublabel": "S1"},
                "lg_cloud_gw": {
                    "ip": "10.0.1.10/24", "mac": "00:00:00:00:01:10", "bandwidth": "100M",
                    "label": "Cloud GW", "sublabel": "GW", "type": "host", "zone": "LAN",
                    "attached_switch": "1", "attached_port": 1
                }
            },
            "links": [
                {"src": "1", "src_port": 1, "dst": "lg_cloud_gw", "dst_port": 1, "capacity": "100M", "delay": "1ms", "max_queue_size": 1000}
            ],
            "zones": {"LAN": {"display_name": "LAN", "order": 1, "color_theme": "blue", "color_hex": "#3b82f6"}},
            "policy_thresholds": {"congestion_ratio": 0.85, "restore_ratio": 0.60}
        }
        is_valid, errors = validate_topology_metadata(topo)
        self.assertFalse(is_valid)
        self.assertTrue(any("lg_cloud_gw-eth1" in e and "15 ký tự" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
