"""
================================================================================
PBL4 - AI-based Network Traffic Monitoring and Resource Orchestration
Topology Version 1 (topo_v1.py)
================================================================================
Tệp Python mô phỏng sơ đồ mạng Mininet dựa trên mã PlantUML chuẩn:
1. EXTERNAL NETWORK (External Users, Traffic Generator, Internet/ISP)
2. INTERNET EDGE / DMZ (Edge Router, Firewall, OVS Edge Switch, Load Balancer)
3. MAIN SITE (Employee LAN: HR, Sales, IT; Core SDN Switches 1 & 2)
4. MAIN DATA CENTER (DC SDN Switches 1 & 2, Public Services, Internal Services)
5. REMOTE SITE A (Employees A1 & A2, Traffic Gen A, Access SW A, Edge SW A)
6. REMOTE SITE B (Employees B1 & B2, Traffic Gen B, Access SW B, Edge SW B)
7. SDN MULTIPATH WAN (WAN1: Path A 20Mbps/20ms, WAN2: Path B 50Mbps/10ms, WAN3: Backup 10Mbps/30ms)
8. SDN CONTROL & AI PLANE (Ryu SDN Controller via OpenFlow 1.3)
"""

import sys

# Đảm bảo in Tiếng Việt trên Windows console không bị lỗi charmap codec
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

try:
    from mininet.topo import Topo
    from mininet.net import Mininet
    from mininet.node import RemoteController, OVSKernelSwitch
    from mininet.link import TCLink
    from mininet.cli import CLI
    from mininet.log import setLogLevel, info
except ImportError:
    # Hỗ trợ chạy thử hoặc xem thông tin trên môi trường không có Mininet (Windows)
    Topo = object
    Mininet = None
    RemoteController = None
    OVSKernelSwitch = None
    TCLink = None
    CLI = None
    setLogLevel = None
    info = print

# Import tham số mặc định từ network.config nếu có
try:
    from network.config import CONTROLLER_IP, CONTROLLER_PORT
except ImportError:
    CONTROLLER_IP = '127.0.0.1'
    CONTROLLER_PORT = 6653


class PBL4ComplexTopoV1(Topo):
    """
    Mininet Topology Class đại diện cho kiến trúc mạng phức hợp PBL4 (topo_v1).
    Bao gồm 17 Pure OpenFlow Switches (Được điều phối hoàn toàn bởi SDN Controller), 17 Hosts.
    """

    def build(self):
        # ----------------------------------------------------------------------
        # 1. EXTERNAL NETWORK & PUBLIC CLOUD
        # ----------------------------------------------------------------------
        ext_user = self.addHost('ext_usr', ip='10.0.1.10/8', mac='00:00:00:00:01:10')
        ext_traffic = self.addHost('ext_traf', ip='10.0.1.20/8', mac='00:00:00:00:01:20')
        h_cloud = self.addHost('h_cloud', ip='10.0.1.30/8', mac='00:00:00:00:01:30')
        s_internet = self.addSwitch('s1', dpid='0000000000000001')  # Internet / ISP

        self.addLink(ext_user, s_internet, bw=100, delay='1ms')       # s1: port 1
        self.addLink(ext_traffic, s_internet, bw=100, delay='1ms')    # s1: port 2

        # ----------------------------------------------------------------------
        # 2. INTERNET EDGE / DMZ
        # ----------------------------------------------------------------------
        s_edge_router = self.addSwitch('s2', dpid='0000000000000002') # Edge Router
        s_firewall    = self.addSwitch('s3', dpid='0000000000000003') # Firewall
        s_edge_sw     = self.addSwitch('s4', dpid='0000000000000004') # OVS Edge Switch
        s_lb          = self.addSwitch('s5', dpid='0000000000000005') # Reverse Proxy / Load Balancer

        self.addLink(s_internet, s_edge_router, bw=100, delay='2ms')  # s1: port 3, s2: port 1
        self.addLink(h_cloud, s_internet, bw=1000, delay='5ms')       # s1: port 4
        self.addLink(s_edge_router, s_firewall, bw=100, delay='1ms')  # s2: port 2, s3: port 1
        self.addLink(s_firewall, s_edge_sw, bw=100, delay='1ms')      # s3: port 2, s4: port 1
        self.addLink(s_edge_sw, s_lb, bw=100, delay='1ms')            # s4: port 2, s5: port 1

        # ----------------------------------------------------------------------
        # 3. MAIN SITE
        # ----------------------------------------------------------------------
        # Employee LAN
        h_hr    = self.addHost('h_hr', ip='10.0.3.10/8', mac='00:00:00:00:03:10')
        h_sales = self.addHost('h_sales', ip='10.0.3.20/8', mac='00:00:00:00:03:20')
        h_it    = self.addHost('h_it', ip='10.0.3.30/8', mac='00:00:00:00:03:30')
        s_main_access = self.addSwitch('s6', dpid='0000000000000006') # Main Office Access SW

        self.addLink(h_hr, s_main_access, bw=100, delay='1ms')
        self.addLink(h_sales, s_main_access, bw=100, delay='1ms')
        self.addLink(h_it, s_main_access, bw=100, delay='1ms')

        # Core Network
        s_core1 = self.addSwitch('s7', dpid='0000000000000007') # Core SDN Switch 1
        s_core2 = self.addSwitch('s8', dpid='0000000000000008') # Core SDN Switch 2

        self.addLink(s_main_access, s_core1, bw=1000, delay='1ms')
        self.addLink(s_main_access, s_core2, bw=1000, delay='1ms')

        # ----------------------------------------------------------------------
        # 4. MAIN DATA CENTER
        # ----------------------------------------------------------------------
        s_dc1 = self.addSwitch('s9', dpid='0000000000000009')  # DC SDN Switch 1
        s_dc2 = self.addSwitch('s10', dpid='000000000000000a') # DC SDN Switch 2 (0x0a = 10)

        # Public Services
        h_web1 = self.addHost('h_web1', ip='10.0.4.11/8', mac='00:00:00:00:04:11')
        h_web2 = self.addHost('h_web2', ip='10.0.4.12/8', mac='00:00:00:00:04:12')
        h_app  = self.addHost('h_app', ip='10.0.4.13/8', mac='00:00:00:00:04:13')

        self.addLink(s_dc1, h_web1, bw=1000, delay='1ms')
        self.addLink(s_dc1, h_web2, bw=1000, delay='1ms')
        self.addLink(s_dc1, h_app, bw=1000, delay='1ms')

        # Internal Services
        h_db         = self.addHost('h_db', ip='10.0.4.21/8', mac='00:00:00:00:04:21')
        h_erp        = self.addHost('h_erp', ip='10.0.4.22/8', mac='00:00:00:00:04:22')
        h_fileserver = self.addHost('h_fileser', ip='10.0.4.23/8', mac='00:00:00:00:04:23')

        self.addLink(s_dc2, h_db, bw=1000, delay='1ms')
        self.addLink(s_dc2, h_erp, bw=1000, delay='1ms')
        self.addLink(s_dc2, h_fileserver, bw=1000, delay='1ms')

        # Data Center Inter-switch link
        self.addLink(s_dc1, s_dc2, bw=1000, delay='1ms')

        # Load Balancer & Core connections to Data Center
        self.addLink(s_lb, s_dc1, bw=1000, delay='1ms')
        self.addLink(s_lb, s_dc2, bw=1000, delay='1ms')

        self.addLink(s_core1, s_dc1, bw=1000, delay='1ms')
        self.addLink(s_core1, s_dc2, bw=1000, delay='1ms')

        self.addLink(s_core2, s_dc1, bw=1000, delay='1ms')
        self.addLink(s_core2, s_dc2, bw=1000, delay='1ms')

        # ----------------------------------------------------------------------
        # 5. REMOTE SITE A
        # ----------------------------------------------------------------------
        h_a1      = self.addHost('h_a1', ip='10.0.5.10/8', mac='00:00:00:00:05:10')
        h_a2      = self.addHost('h_a2', ip='10.0.5.20/8', mac='00:00:00:00:05:20')
        h_traf_a  = self.addHost('h_traf_a', ip='10.0.5.30/8', mac='00:00:00:00:05:30')
        s_acc_a   = self.addSwitch('s11', dpid='000000000000000b') # Access SW A (0x0b = 11)
        s_edge_a  = self.addSwitch('s12', dpid='000000000000000c') # SDN Edge SW A (0x0c = 12)

        self.addLink(h_a1, s_acc_a, bw=100, delay='1ms')
        self.addLink(h_a2, s_acc_a, bw=100, delay='1ms')
        self.addLink(h_traf_a, s_acc_a, bw=100, delay='1ms')
        self.addLink(s_acc_a, s_edge_a, bw=100, delay='1ms')

        # ----------------------------------------------------------------------
        # 6. REMOTE SITE B
        # ----------------------------------------------------------------------
        h_b1      = self.addHost('h_b1', ip='10.0.6.10/8', mac='00:00:00:00:06:10')
        h_b2      = self.addHost('h_b2', ip='10.0.6.20/8', mac='00:00:00:00:06:20')
        h_traf_b  = self.addHost('h_traf_b', ip='10.0.6.30/8', mac='00:00:00:00:06:30')
        s_acc_b   = self.addSwitch('s13', dpid='000000000000000d') # Access SW B (0x0d = 13)
        s_edge_b  = self.addSwitch('s14', dpid='000000000000000e') # SDN Edge SW B (0x0e = 14)

        self.addLink(h_b1, s_acc_b, bw=100, delay='1ms')
        self.addLink(h_b2, s_acc_b, bw=100, delay='1ms')
        self.addLink(h_traf_b, s_acc_b, bw=100, delay='1ms')
        self.addLink(s_acc_b, s_edge_b, bw=100, delay='1ms')

        # ----------------------------------------------------------------------
        # 7. SDN MULTIPATH WAN
        # Path A: 20 Mbps / 20 ms
        # Path B: 50 Mbps / 10 ms
        # Backup Path: 10 Mbps / 30 ms
        # ----------------------------------------------------------------------
        s_wan1 = self.addSwitch('s15', dpid='000000000000000f') # Path A (0x0f = 15)
        s_wan2 = self.addSwitch('s16', dpid='0000000000000010') # Path B (0x10 = 16)
        s_wan3 = self.addSwitch('s17', dpid='0000000000000011') # Backup Path (0x11 = 17)

        # Remote Site A -> Multipath WAN
        self.addLink(s_edge_a, s_wan1, bw=20, delay='20ms', max_queue_size=100) # Path A
        self.addLink(s_edge_a, s_wan2, bw=50, delay='10ms', max_queue_size=100) # Path B
        self.addLink(s_edge_a, s_wan3, bw=10, delay='30ms', max_queue_size=100) # Backup Path

        # Remote Site B -> Multipath WAN
        self.addLink(s_edge_b, s_wan1, bw=20, delay='20ms', max_queue_size=100) # Path A
        self.addLink(s_edge_b, s_wan2, bw=50, delay='10ms', max_queue_size=100) # Path B
        self.addLink(s_edge_b, s_wan3, bw=10, delay='30ms', max_queue_size=100) # Backup Path

        # WAN -> Main Site Core (Core1 & Core2) (FIFO Queue limit 100 packets for Tail Drop)
        self.addLink(s_wan1, s_core1, bw=20, delay='20ms', max_queue_size=100)
        self.addLink(s_wan1, s_core2, bw=20, delay='20ms', max_queue_size=100)

        self.addLink(s_wan2, s_core1, bw=50, delay='10ms', max_queue_size=100)
        self.addLink(s_wan2, s_core2, bw=50, delay='10ms', max_queue_size=100)

        self.addLink(s_wan3, s_core1, bw=10, delay='30ms', max_queue_size=100)
        self.addLink(s_wan3, s_core2, bw=10, delay='30ms', max_queue_size=100)

        # ----------------------------------------------------------------------
        # 8. OUTBOUND EGRESS DIRECT BYPASS (Core -> OVS Edge Switch)
        # Bỏ qua Load Balancer s5 cho luồng nhân viên truy cập ra Internet / Cloud
        # ----------------------------------------------------------------------
        self.addLink(s_core1, s_edge_sw, bw=1000, delay='1ms') # s7: port 7, s4: port 3
        self.addLink(s_core2, s_edge_sw, bw=1000, delay='1ms') # s8: port 7, s4: port 4


# Dict hỗ trợ dùng trực tiếp qua lệnh mn: `mn --custom network/topo_v1.py --topo topo_v1`
topos = {
    'topo_v1': (lambda: PBL4ComplexTopoV1()),
    'complex_v1': (lambda: PBL4ComplexTopoV1())
}


def create_topology(scenario_path: str = None, seed: int = None, headless: bool = False):
    """Khởi chạy mạng Mininet topo_v1 kết nối với Ryu Controller."""
    import argparse
    parser = argparse.ArgumentParser(description="PBL4 Mininet Topology Runner")
    parser.add_argument("--scenario", "-c", type=str, default=scenario_path, help="Đường dẫn file kịch bản YAML")
    parser.add_argument("--seed", type=int, default=seed, help="Cố định Random Seed")
    parser.add_argument("--headless", action="store_true", default=headless, help="Chạy kịch bản tự động không mở CLI Mininet")
    
    # Parse chỉ các đối số đã biết để tránh xung đột khi gọi từ mn CLI
    args, _ = parser.parse_known_args()

    if Mininet is None:
        print("\n" + "=" * 70)
        print("[CẢNH BÁO] Script này cần môi trường Linux/WSL2 cài đặt Mininet.")
        print("Không thể import thư viện mininet trên Windows.")
        print("Vui lòng khởi chạy trên Linux/WSL2 với lệnh:")
        print("  sudo PYTHONPATH=. python3 network/topo_v1.py")
        if args.scenario:
            print(f"  sudo PYTHONPATH=. python3 network/topo_v1.py --scenario {args.scenario}")
        print("=" * 70 + "\n")
        return

    setLogLevel('info')
    info('*** Dọn dẹp các cổng mạng rác dư thừa (bảo vệ tiến trình Ryu Controller)...\n')
    try:
        import subprocess
        # Dọn dẹp an toàn các OVS bridge và node Mininet cũ, TUYỆT ĐỐI không kill ryu-manager
        subprocess.run("ovs-vsctl --timeout=2 list-br 2>/dev/null | xargs -r -n 1 ovs-vsctl del-br 2>/dev/null", shell=True)
        subprocess.run("pkill -9 -f 'mininet:' 2>/dev/null", shell=True)
    except Exception:
        pass

    info('*** Đang tạo cấu trúc mạng PBL4 Topology Version 1...\n')
    topo = PBL4ComplexTopoV1()

    net = Mininet(
        topo=topo,
        controller=lambda name: RemoteController(name, ip=CONTROLLER_IP, port=CONTROLLER_PORT),
        switch=OVSKernelSwitch,
        link=TCLink,
        autoSetMacs=True
    )

    info('*** Đang khởi chạy Mininet Network...\n')
    net.start()

    info(f'*** Đã kết nối thành công tới Ryu SDN Controller tại {CONTROLLER_IP}:{CONTROLLER_PORT}\n')

    # Nếu có kịch bản YAML, khởi chạy ScenarioEngine
    engine = None
    if args.scenario:
        try:
            from network.scenario_engine import ScenarioEngine
            info(f'*** Khởi chạy Scenario Engine với kịch bản: {args.scenario}...\n')
            engine = ScenarioEngine(scenario_path=args.scenario, seed=args.seed, dry_run=False)
            
            if args.headless:
                engine.run(net=net)
            else:
                import threading
                scenario_thread = threading.Thread(target=engine.run, args=(net,), daemon=True)
                scenario_thread.start()
                info('*** Bắt đầu CLI giao diện Mininet song song với Scenario Engine...\n')
                CLI(net)
        except Exception as e:
            info(f'*** [LỖI] Không thể chạy Scenario Engine: {e}\n')
            CLI(net)
        finally:
            if engine:
                info('*** Dọn dẹp Scenario Engine và reset telemetry...\n')
                try:
                    engine.cleanup(net=net)
                except Exception:
                    pass
    else:
        info('*** Bắt đầu CLI giao diện Mininet...\n')
        CLI(net)

    info('*** Đang dừng Mininet Network...\n')
    net.stop()


if __name__ == '__main__':
    create_topology()
