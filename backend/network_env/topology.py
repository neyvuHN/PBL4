"""
Mininet Topology Script
Xây dựng đồ thị mạng mô phỏng:
H1 (User), H2 (Traffic Generator) -> S1 (Ingress) -> S2 (Primary) / S3 (Backup) -> H3 (Server)
"""

try:
    from mininet.net import Mininet
    from mininet.node import RemoteController, OVSKernelSwitch
    from mininet.cli import CLI
except ImportError:
    # Cho phép import trên Windows mà không bị crash khi chưa có thư viện mininet Linux
    Mininet = None


def create_topology():
    """Khởi tạo cấu hình mạng Mininet."""
    if Mininet is None:
        print("[Mininet] Chú ý: Script này chạy trong môi trường Linux/WSL2 có cài đặt Mininet.")
        return

    net = Mininet(controller=RemoteController, switch=OVSKernelSwitch)
    c0 = net.addController('c0', ip='127.0.0.1', port=6653)

    h1 = net.addHost('h1', ip='10.0.0.1')
    h2 = net.addHost('h2', ip='10.0.0.2')
    h3 = net.addHost('h3', ip='10.0.0.3')

    s1 = net.addSwitch('s1')
    s2 = net.addSwitch('s2')
    s3 = net.addSwitch('s3')

    # Liên kết mạng
    net.addLink(h1, s1)
    net.addLink(h2, s1)
    net.addLink(s1, s2)  # Primary Path
    net.addLink(s2, h3)
    net.addLink(s1, s3)  # Backup Path
    net.addLink(s3, h3)

    net.start()
    print("[Mininet] Mạng đã khởi chạy thành công. Kết nối tới Ryu Controller tại 127.0.0.1:6653.")
    CLI(net)
    net.stop()


if __name__ == "__main__":
    create_topology()
