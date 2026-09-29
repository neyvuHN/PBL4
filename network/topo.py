"""
Mininet Topology Script
Xây dựng đồ thị mạng mô phỏng 2 đường truyền:
H1 (User), H2 (Traffic Generator) -> S1 (Ingress) -> S2 (Primary / Port 2) hoặc S3 (Backup / Port 3) -> H3 (Server)
"""

try:
    from mininet.net import Mininet
    from mininet.node import RemoteController, OVSKernelSwitch
    from mininet.link import TCLink
    from mininet.cli import CLI
except ImportError:
    # Cho phép import trên Windows mà không bị crash khi chưa có thư viện Mininet Linux
    Mininet = None
    TCLink = None

from network.config import (
    CONTROLLER_IP,
    CONTROLLER_PORT,
    HOST_H1_IP,
    HOST_H2_IP,
    HOST_H3_IP
)


def create_topology():
    """Khởi tạo cấu hình mạng Mininet với các tham số chất lượng đường truyền (TCLink)."""
    if Mininet is None:
        print("[Mininet] Chú ý: Script này chạy trong môi trường Linux/WSL2 có cài đặt Mininet.")
        return

    net = Mininet(controller=RemoteController, switch=OVSKernelSwitch, link=TCLink)
    c0 = net.addController('c0', ip=CONTROLLER_IP, port=CONTROLLER_PORT)

    h1 = net.addHost('h1', ip=HOST_H1_IP)
    h2 = net.addHost('h2', ip=HOST_H2_IP)
    h3 = net.addHost('h3', ip=HOST_H3_IP)

    s1 = net.addSwitch('s1')
    s2 = net.addSwitch('s2')
    s3 = net.addSwitch('s3')

    # Liên kết mạng với thông số vật lý thực tế (TCLink)
    # Host connections (Access Links)
    net.addLink(h1, s1, bw=100, delay='1ms')
    net.addLink(h2, s1, bw=100, delay='1ms')

    # Primary Path (Port 2): Băng thông 10Mbps, Delay 5ms, Max Queue 50
    net.addLink(s1, s2, bw=10, delay='5ms', max_queue_size=50, loss=0)
    net.addLink(s2, h3, bw=10, delay='5ms', max_queue_size=50, loss=0)

    # Backup Path (Port 3): Băng thông 5Mbps, Delay 15ms, Max Queue 50
    net.addLink(s1, s3, bw=5, delay='15ms', max_queue_size=50, loss=0)
    net.addLink(s3, h3, bw=5, delay='15ms', max_queue_size=50, loss=0)

    net.start()
    print(f"[Mininet] Mạng đã khởi chạy thành công với TCLink. Kết nối tới Ryu Controller tại {CONTROLLER_IP}:{CONTROLLER_PORT}.")
    CLI(net)
    net.stop()


if __name__ == "__main__":
    create_topology()
