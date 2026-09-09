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


if __name__ == "__main__":
    print("[Ryu Controller Main] Script này được khởi chạy qua lệnh: ./.venv/bin/ryu-manager controller/ryu_app.py")
