"""
Unit Tests for Strategy Pattern SDN Controller (ryu_app.py)
Kiểm tra tính độc lập, khả năng hoán đổi Strategy runtime và tuân thủ Hiến pháp.
"""

import unittest
from controller.ryu_app import AutonomousSdnController
from controller.routing.dijkstra import DijkstraRoutingStrategy
from controller.routing.least_loaded import LeastLoadedRoutingStrategy


class TestRyuAppStrategyPattern(unittest.TestCase):
    """Kiểm tra hoạt động của Strategy Pattern trên ryu_app.py."""

    def setUp(self):
        self.controller = AutonomousSdnController()

    def test_01_default_strategy_is_dijkstra(self):
        """Mặc định controller sử dụng DijkstraRoutingStrategy."""
        self.assertIsInstance(self.controller.routing_strategy, DijkstraRoutingStrategy)
        self.assertEqual(self.controller.routing_strategy.name, "Static Dijkstra (OSPF Cost)")

        # Dijkstra luôn chọn WAN2 (s16) vì Cost nhỏ nhất (40 vs 100 vs 200)
        path = self.controller.find_path(12, 7)
        self.assertEqual(path, [12, 16, 7])

    def test_02_runtime_strategy_switch_to_least_loaded(self):
        """Kiểm tra chuyển đổi Strategy sang LeastLoadedRoutingStrategy trong runtime."""
        # Nạp link_capacities để LeastLoaded hoạt động
        import json, os
        with open("backend_ai/config/topology_metadata.json", "r") as f:
            meta = json.load(f)
        self.controller.link_capacities = {}
        link_map = {}
        for lk in meta.get("links", []):
            u, v = str(lk.get("src", "")), str(lk.get("dst", ""))
            bw_s = str(lk.get("capacity") or lk.get("bandwidth", "0")).replace("M", "").strip()
            link_map[f"{u}-{v}"] = float(bw_s)
            link_map[f"{v}-{u}"] = float(bw_s)
        for (u, v) in self.controller.links.keys():
            self.controller.link_capacities[(u, v)] = link_map.get(f"{u}-{v}", 100.0)

        self.controller.port_bandwidth_map = {}

        # Chuyển đổi strategy
        least_loaded_strategy = LeastLoadedRoutingStrategy()
        self.controller.set_routing_strategy(least_loaded_strategy)
        self.assertIs(self.controller.routing_strategy, least_loaded_strategy)

        # 1. Khi mạng rảnh: chọn WAN2 vì dung lượng khả dụng lớn nhất (50M)
        self.assertEqual(self.controller.find_path(12, 7), [12, 16, 7])

        # 2. Khi WAN2 nghẽn: bẻ luồng sang WAN1 (20M)
        port_12_16 = self.controller.links.get((12, 16))
        self.controller.port_bandwidth_map[(12, port_12_16)] = 45.0  # 90% tải
        self.assertEqual(self.controller.find_path(12, 7), [12, 15, 7])

    def test_03_switch_back_to_dijkstra(self):
        """Khi chuyển ngược lại Dijkstra, bỏ qua tắc nghẽn và tiếp tục đi đường ngắn nhất WAN2."""
        dijkstra_strategy = DijkstraRoutingStrategy()
        self.controller.set_routing_strategy(dijkstra_strategy)

        # Dù WAN2 đang nghẽn 45 Mbps, Dijkstra vẫn kiên quyết đi WAN2 (Baseline 0 behavior)
        path = self.controller.find_path(12, 7)
        self.assertEqual(path, [12, 16, 7])

    def test_04_strategy_cannot_be_none(self):
        """Triệt tiêu silent fallback: Không cho phép set routing_strategy = None."""
        with self.assertRaises(ValueError):
            self.controller.set_routing_strategy(None)

    def test_06_link_up_debounce_cancels_when_port_bounces(self):
        """Khi cổng bị UP rồi DOWN lại trong lúc hold-down, không được khôi phục link để tránh port bounce flapping."""
        from unittest.mock import patch

        self.controller.links.pop((12, 16), None)
        self.controller.links.pop((16, 12), None)
        self.controller._port_link_epoch[(12, 3)] = 1

        # Giả lập port vừa chuyển sang epoch 2 (DOWN) trong lúc timer của epoch 1 thức dậy
        self.controller._port_link_epoch[(12, 3)] = 2
        with patch("controller.ryu_app.hub.sleep") as mock_sleep:
            self.controller._delayed_link_up_recovery(
                dpid=12,
                port_no=3,
                affected_links=[(12, 16)],
                expected_epoch=1,
                hold_sec=3.0,
            )
            mock_sleep.assert_called_once_with(3.0)
        self.assertNotIn((12, 16), self.controller.links)

        # Khi epoch khớp (cổng giữ UP ổn định qua hold-down), link được khôi phục
        with patch("controller.ryu_app.hub.sleep"):
            self.controller._delayed_link_up_recovery(
                dpid=12,
                port_no=3,
                affected_links=[(12, 16)],
                expected_epoch=2,
                hold_sec=3.0,
            )
        self.assertIn((12, 16), self.controller.links)

    def test_05_get_port_metric_polymorphic_and_fail_fast(self):
        """Kiểm tra BaseRoutingStrategy.get_port_metric: Tra cứu đa hình và kiểm soát fail-fast."""
        from controller.routing.base import BaseRoutingStrategy

        # 1. Tra cứu đa hình thành công
        metric_tuple = {(12, 3): 45.0}
        metric_str1 = {"12_3": 50.0}
        metric_str2 = {"s12_3": 55.0}
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_tuple, 12, 3), 45.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_str1, 12, 3), 50.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_str2, 12, 3), 55.0)

        # 2. Khi bật allow_fallback=True (có log warning), trả về default_val khi rỗng hoặc thiếu
        self.assertEqual(BaseRoutingStrategy.get_port_metric({}, 12, 3, default_val=0.0, allow_fallback=True), 0.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(None, 12, 3, default_val=10.0, allow_fallback=True), 10.0)
        self.assertEqual(BaseRoutingStrategy.get_port_metric(metric_tuple, 12, 99, default_val=0.0, allow_fallback=True), 0.0)

        # 3. Mặc định allow_fallback=False (chế độ nghiêm ngặt fail-fast theo Principle VIII), ném KeyError
        with self.assertRaises(KeyError):
            BaseRoutingStrategy.get_port_metric({}, 12, 3)
        with self.assertRaises(KeyError):
            BaseRoutingStrategy.get_port_metric(None, 12, 3)
        with self.assertRaises(KeyError):
            BaseRoutingStrategy.get_port_metric(metric_tuple, 12, 99)

    def test_07_port_capacities_used_and_idle_resets(self):
        """port_stats_reply_handler phải dùng capacity đúng theo từng cổng và reset về 0.0 khi rảnh rỗi."""
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        # Link s12:3 <-> s16:2 có capacity 50M trong topology_metadata.json
        self.assertEqual(self.controller.port_capacities.get((12, 3)), 50.0)
        self.assertEqual(self.controller.port_capacities.get((16, 2)), 50.0)

        handler = self.controller.port_stats_reply_handler
        dp = SimpleNamespace(id=12)

        def make_ev(rx_b, tx_b, rx_p=100, tx_p=100, rx_d=0, tx_d=0):
            stat = SimpleNamespace(
                port_no=3,
                rx_bytes=rx_b,
                tx_bytes=tx_b,
                rx_packets=rx_p,
                tx_packets=tx_p,
                rx_dropped=rx_d,
                tx_dropped=tx_d,
                rx_errors=0,
                tx_errors=0,
            )
            return SimpleNamespace(msg=SimpleNamespace(datapath=dp, body=[stat]))

        import controller.ryu_app as ryu_mod
        orig_time = ryu_mod.time.time
        try:
            ryu_mod.time.time = MagicMock(side_effect=[100.0, 102.0, 104.0])
            handler(make_ev(0, 0, 0, 0, 0, 0))
            # +2s với 6,250,000 bytes TX = 25.0 Mbps trên link 50M => 50.0% utilization, 50% drop
            handler(make_ev(0, 6_250_000, 0, 100, 0, 100))
            self.assertEqual(self.controller.telemetry_summary_cache["port_bandwidth_map"]["12_3"], 25.0)
            self.assertEqual(self.controller.telemetry_summary_cache["port_utilization_map"]["12_3"], 50.0)
            self.assertEqual(self.controller.telemetry_summary_cache["max_bandwidth_mbps"], 25.0)
            self.assertEqual(self.controller.telemetry_summary_cache["packet_loss"], 50.0)

            # +2s tiếp theo không có byte/packet mới => cả bandwidth lẫn packet_loss phải giảm về 0.0
            handler(make_ev(0, 6_250_000, 0, 100, 0, 100))
            self.assertEqual(self.controller.telemetry_summary_cache["max_bandwidth_mbps"], 0.0)
            self.assertEqual(self.controller.telemetry_summary_cache["packet_loss"], 0.0)
        finally:
            ryu_mod.time.time = orig_time

    def test_08_link_up_resets_probe_loss_and_flow_removed_cleans_routes(self):
        """Link UP phải reset sliding window probe_stats và EventOFPFlowRemoved dọn tuyến hết hạn."""
        from types import SimpleNamespace

        self.controller.probe_stats["12-16"] = {
            "src_dpid": 12,
            "dst_dpid": 16,
            "sent": 10,
            "recv": 0,
            "sent_times": [1.0, 2.0],
            "recv_times": [],
            "rtt_list": [5.0],
            "last_rtt_ms": 5.0,
            "avg_rtt_ms": 5.0,
            "loss_pct": 100.0,
            "last_update": 10.0,
        }
        self.controller._apply_link_up_recovery([(12, 16)])
        self.assertEqual(self.controller.probe_stats["12-16"]["loss_pct"], 0.0)
        self.assertEqual(self.controller.probe_stats["12-16"]["sent"], 0)
        self.assertEqual(self.controller.probe_stats["12-16"]["sent_times"], [])

        # Kiểm tra flow_removed_handler
        key = ("00:00:00:00:05:10", "00:00:00:00:04:11")
        self.controller.installed_routes[key] = {
            "path": [11, 12, 16, 7],
            "src_info": (11, 1),
            "dst_info": (7, 1),
        }
        ofproto = SimpleNamespace(OFPRR_IDLE_TIMEOUT=0, OFPRR_HARD_TIMEOUT=1, OFPRR_DELETE=2)
        dp = SimpleNamespace(id=12, ofproto=ofproto)

        # DELETE không được xóa nhầm installed_routes mới cài đè
        ev_del = SimpleNamespace(
            msg=SimpleNamespace(
                datapath=dp,
                reason=ofproto.OFPRR_DELETE,
                cookie=0,
                match={"eth_src": key[0], "eth_dst": key[1]},
            )
        )
        self.controller.flow_removed_handler(ev_del)
        self.assertIn(key, self.controller.installed_routes)

        # IDLE_TIMEOUT ở cookie=0 phải dọn sạch installed_routes
        ev_idle = SimpleNamespace(
            msg=SimpleNamespace(
                datapath=dp,
                reason=ofproto.OFPRR_IDLE_TIMEOUT,
                cookie=0,
                match={"eth_src": key[0], "eth_dst": key[1]},
            )
        )
        self.controller.flow_removed_handler(ev_idle)
        self.assertNotIn(key, self.controller.installed_routes)

    def test_09_packet_in_on_interswitch_port_does_not_overwrite_host_location(self):
        """PacketIn trên cổng nối switch-switch không được ghi đè host_locations sang switch trung chuyển."""
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        from ryu.lib.packet import packet, ethernet, ipv4

        # Host h_b1 (00:00:00:00:06:10) nằm tại switch 13 (cổng truy cập biên)
        src_mac = "00:00:00:00:06:10"
        dst_mac = "00:00:00:00:04:22"
        orig_loc = self.controller.host_locations.get(src_mac)
        self.assertIsNotNone(orig_loc)
        transit_port = self.controller.links[(10, 7)]
        self.assertIn((10, transit_port), self.controller.inter_switch_ports)

        # Dựng gói IPv4 giả lập PacketIn đi vào cổng inter-switch (s10 nối tới s7)
        pkt = packet.Packet()
        pkt.add_protocol(ethernet.ethernet(dst=dst_mac, src=src_mac, ethertype=0x0800))
        pkt.add_protocol(ipv4.ipv4(src="10.0.6.10", dst="10.0.4.22"))
        pkt.serialize()

        ofproto = SimpleNamespace(OFPP_CONTROLLER=0xfffffffd, OFP_NO_BUFFER=0xffffffff, OFPFF_SEND_FLOW_REM=1)
        parser = MagicMock()
        dp10 = SimpleNamespace(id=10, ofproto=ofproto, ofproto_parser=parser, send_msg=MagicMock())
        ev = SimpleNamespace(
            msg=SimpleNamespace(
                datapath=dp10,
                match={"in_port": transit_port},
                data=pkt.data,
            )
        )

        with patch.object(self.controller, "install_path_flows") as mock_install:
            self.controller._packet_in_handler(ev)

        # host_locations của src_mac phải giữ nguyên vị trí biên gốc, tuyệt đối không bị ghi đè thành (10, transit_port)
        self.assertEqual(self.controller.host_locations.get(src_mac), orig_loc)
        mock_install.assert_called_once()
        self.assertEqual(mock_install.call_args.kwargs["src_dpid"], orig_loc[0])
        self.assertEqual(mock_install.call_args.kwargs["src_port"], orig_loc[1])


if __name__ == "__main__":
    unittest.main()
