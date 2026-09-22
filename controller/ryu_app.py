"""
SDN Controller Entry Point: Ryu Controller App
Chạy Ryu Controller (OpenFlow 1.3), xử lý Packet-In và cài đặt Flow Entry ban đầu.
"""

try:
    from ryu.base import app_manager
    from ryu.controller import ofp_event
    from ryu.controller.handler import MAIN_DISPATCHER, CONFIG_DISPATCHER, set_ev_cls
    from ryu.ofproto import ofproto_v1_3
    from ryu.lib.packet import packet, ethernet, ether_types
except ImportError:
    # Cho phép import trên Windows mà không bị crash khi chưa cài ryu
    app_manager = None
    ofproto_v1_3 = None


class AutonomousSdnController(app_manager.RyuApp if app_manager else object):
    """Ryu Controller quản lý mạng chuyển mạch tự trị."""
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION] if ofproto_v1_3 else []

    def __init__(self, *args, **kwargs):
        if app_manager:
            super(AutonomousSdnController, self).__init__(*args, **kwargs)
        print("[Ryu Controller] Khởi tạo SDN Controller (OpenFlow 1.3)...")
        self.mac_to_port = {}

    def add_flow(self, datapath, priority, match, actions, buffer_id=None):
        """Thêm Flow Entry xuống OpenFlow Switch."""
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser

        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        if buffer_id:
            mod = parser.OFPFlowMod(
                datapath=datapath, buffer_id=buffer_id, priority=priority,
                match=match, instructions=inst
            )
        else:
            mod = parser.OFPFlowMod(
                datapath=datapath, priority=priority,
                match=match, instructions=inst
            )
        datapath.send_msg(mod)

    if app_manager:
        @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
        def switch_features_handler(self, ev):
            """Xử lý sự kiện kết nối Switch ban đầu (cài đặt Table-Miss Flow Entry)."""
            datapath = ev.msg.datapath
            ofproto = datapath.ofproto
            parser = datapath.ofproto_parser

            # Table-miss flow entry: gửi tất cả packet chưa khớp về Controller
            match = parser.OFPMatch()
            actions = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
            self.add_flow(datapath, 0, match, actions)
            print(f"[Ryu Controller] Kết nối switch dpid={datapath.id} thành công.")

        @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
        def _packet_in_handler(self, ev):
            """Xử lý Packet-In: Học địa chỉ MAC và chuyển tiếp gói tin (L2 Learning Switch)."""
            msg = ev.msg
            datapath = msg.datapath
            ofproto = datapath.ofproto
            parser = datapath.ofproto_parser
            in_port = msg.match['in_port']

            pkt = packet.Packet(msg.data)
            eth = pkt.get_protocols(ethernet.ethernet)[0]

            if eth.ethertype == ether_types.ETH_TYPE_LLDP:
                return

            dst = eth.dst
            src = eth.src
            dpid = datapath.id
            self.mac_to_port.setdefault(dpid, {})

            # Học MAC address nguồn
            self.mac_to_port[dpid][src] = in_port

            if dst in self.mac_to_port[dpid]:
                out_port = self.mac_to_port[dpid][dst]
            else:
                out_port = ofproto.OFPP_FLOOD

            actions = [parser.OFPActionOutput(out_port)]

            # Cài đặt Flow Entry nếu đã biết out_port
            if out_port != ofproto.OFPP_FLOOD:
                match = parser.OFPMatch(in_port=in_port, eth_dst=dst, eth_src=src)
                if msg.buffer_id != ofproto.OFP_NO_BUFFER:
                    self.add_flow(datapath, 1, match, actions, msg.buffer_id)
                    return
                else:
                    self.add_flow(datapath, 1, match, actions)

            data = None
            if msg.buffer_id == ofproto.OFP_NO_BUFFER:
                data = msg.data

            out = parser.OFPPacketOut(datapath=datapath, buffer_id=msg.buffer_id,
                                      in_port=in_port, actions=actions, data=data)
            datapath.send_msg(out)



if __name__ == "__main__":
    print("[Ryu Controller Main] Script này được khởi chạy qua lệnh: ./.venv/bin/ryu-manager controller/ryu_app.py")
