"""
Automated End-to-End Real Mininet Pipeline
Tự động quản lý Ryu SDN Controller, Mininet 17 Switch 14 Host, OVS Port Mirroring, DPI Engine và Multi-QoS Traffic Generator.
Thu thập 100% dữ liệu thật từ gói tin mạng thực tế vào SQLite data/qos_metrics.db.
"""

import os
import sys
import time
import socket
import sqlite3
import subprocess

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)
if "/mnt/d/Project - based learning/PBL 4/PBL4" not in sys.path:
    sys.path.insert(0, "/mnt/d/Project - based learning/PBL 4/PBL4")

from mininet.net import Mininet
from mininet.node import RemoteController, OVSKernelSwitch
from mininet.link import TCLink
from mininet.clean import Cleanup
from network.topo_v1 import PBL4ComplexTopoV1, CONTROLLER_IP, CONTROLLER_PORT


def is_port_listening(ip: str, port: int) -> bool:
    """Kiểm tra port có đang mở và lắng nghe kết nối không."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect((ip, port))
        s.close()
        return True
    except Exception:
        return False


def start_ryu_controller():
    """Khởi động Ryu SDN Controller nếu chưa chạy."""
    if is_port_listening(CONTROLLER_IP, CONTROLLER_PORT):
        print(f"[+] Ryu Controller đã đang chạy và lắng nghe trên {CONTROLLER_IP}:{CONTROLLER_PORT}")
        return None

    ryu_bin = os.path.join(PROJECT_DIR, "ryu-env", "bin", "ryu-manager")
    if not os.path.exists(ryu_bin):
        ryu_bin = "ryu-manager"

    print(f"[*] Khởi động Ryu SDN Controller qua: {ryu_bin}...")
    ryu_log = open(os.path.join(PROJECT_DIR, "data", "ryu.log"), "w")
    cmd = [
        ryu_bin,
        "controller/ryu_app.py",
        "ryu.app.ofctl_rest",
        "--ofp-tcp-listen-port", str(CONTROLLER_PORT),
        "--wsapi-port", "8080"
    ]
    proc = subprocess.Popen(cmd, cwd=PROJECT_DIR, stdout=ryu_log, stderr=subprocess.STDOUT)

    for i in range(15):
        time.sleep(1)
        if is_port_listening(CONTROLLER_IP, CONTROLLER_PORT):
            print(f"[+] Ryu Controller đã sẵn sàng kết nối tại port {CONTROLLER_PORT} (sau {i+1}s)!")
            return proc

    print("[!] Cảnh báo: Hết thời gian chờ Ryu mở cổng, tiếp tục với tiến trình nền...")
    return proc


def run_pipeline(duration_sec: int = 50, interval_sec: float = 5.0):
    print("=" * 80)
    print(f"[*] BẮT ĐẦU CHẠY PIPELINE MẠNG THẬT TRÊN MININET")
    print(f"[*] Thời lượng sinh tải: {duration_sec}s | Chu kỳ DPI ghi DB: {interval_sec}s")
    print("=" * 80)

    # 1. Dọn dẹp Mininet & OVS cũ
    print("[1/7] Dọn dẹp phiên Mininet & Open vSwitch cũ...")
    Cleanup.cleanup()
    time.sleep(1)

    # 2. Khởi động Ryu SDN Controller
    print("[2/7] Kiểm tra và khởi chạy Ryu Controller...")
    ryu_proc = start_ryu_controller()
    time.sleep(2)

    # 3. Làm mới SQLite database
    db_path = os.path.join(PROJECT_DIR, "data", "qos_metrics.db")
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("DROP TABLE IF EXISTS qos_metrics")
    c.execute('''CREATE TABLE qos_metrics 
                 (timestamp REAL, qos1 INT, qos2 INT, qos3 INT, qos4 INT, qos5 INT, qos6 INT)''')
    conn.commit()
    conn.close()
    print(f"[3/7] Đã làm mới database: {db_path}")

    # 4. Khởi tạo Topology Mininet
    print("[4/7] Khởi tạo Mininet 17 Switch & 14 Host...")
    topo = PBL4ComplexTopoV1()
    net = Mininet(
        topo=topo,
        controller=lambda name: RemoteController(name, ip=CONTROLLER_IP, port=CONTROLLER_PORT),
        switch=OVSKernelSwitch,
        link=TCLink,
        autoSetMacs=True
    )
    net.start()

    # 5. Cấu hình Port Mirroring trên s7 -> h_dpi
    s7 = net.get('s7')
    h_dpi = net.get('h_dpi')
    links = net.linksBetween(s7, h_dpi)
    if links:
        link = links[0]
        s7_intf = link.intf1.name if link.intf1.node == s7 else link.intf2.name
        print(f"[5/7] Cổng OVS trên s7 nối với h_dpi là: '{s7_intf}'")
        mirror_cmd = (f"ovs-vsctl -- set Bridge s7 mirrors=@m "
                      f"-- --id=@{s7_intf} get Port {s7_intf} "
                      f"-- --id=@m create Mirror name=dpi_mirror select-all=true output-port=@{s7_intf}")
        os.system(mirror_cmd)
        print(f"[+] Đã thiết lập Port Mirroring trên switch s7 -> {s7_intf}")
    else:
        print("[!] LỖI: Không tìm thấy liên kết giữa s7 và h_dpi!")

    # 6. Khởi chạy DPI Engine trên node h_dpi
    print(f"[6/7] Khởi chạy DPI Engine trên node h_dpi (interval={interval_sec}s)...")
    dpi_log = open(os.path.join(PROJECT_DIR, "data", "dpi.log"), "w")
    dpi_proc = h_dpi.popen(
        ["python3", "network/dpi_engine.py", "--iface", "h_dpi-eth0", "--interval", str(interval_sec)],
        cwd=PROJECT_DIR, stdout=dpi_log, stderr=subprocess.STDOUT
    )
    time.sleep(2)

    # 7. Sinh lưu lượng mạng thực tế 6 lớp QoS
    h_it = net.get('h_it')
    ext_traf = net.get('ext_traf')
    h_web1 = net.get('h_web1')
    target_ip = h_web1.IP()
    target_mac = h_web1.MAC()

    print(f"[7/7] Sinh lưu lượng mạng thực tế 6 lớp QoS tới {target_ip} ({target_mac}):")
    print(f"      - Nguồn 1: host h_it ({h_it.IP()} - {h_it.MAC()})")
    print(f"      - Nguồn 2: host ext_traf ({ext_traf.IP()} - {ext_traf.MAC()}) [BURST]")

    # Cài đặt ARP tĩnh để loại bỏ hoàn toàn độ trễ phân giải ARP
    h_it.cmd(f"arp -s {target_ip} {target_mac}")
    ext_traf.cmd(f"arp -s {target_ip} {target_mac}")
    h_web1.cmd(f"arp -s {h_it.IP()} {h_it.MAC()}")
    h_web1.cmd(f"arp -s {ext_traf.IP()} {ext_traf.MAC()}")

    # Warmup ping để các Switch và Controller kích hoạt Flow Table
    h_it.cmd(f"ping -c 2 {target_ip}")

    # Chạy đồng thời 2 luồng Traffic Generator qua Popen
    traf_it_log = open(os.path.join(PROJECT_DIR, "data", "traffic_it.log"), "w")
    traf_ext_log = open(os.path.join(PROJECT_DIR, "data", "traffic_ext.log"), "w")

    p_it = h_it.popen([
        "python3", "network/traffic_generator_multi_qos.py",
        "--target", target_ip,
        "--target-mac", target_mac,
        "--duration", str(duration_sec)
    ], cwd=PROJECT_DIR, stdout=traf_it_log, stderr=subprocess.STDOUT)

    p_ext = ext_traf.popen([
        "python3", "network/traffic_generator_multi_qos.py",
        "--target", target_ip,
        "--target-mac", target_mac,
        "--duration", str(duration_sec),
        "--burst"
    ], cwd=PROJECT_DIR, stdout=traf_ext_log, stderr=subprocess.STDOUT)

    start_time = time.time()
    while time.time() - start_time < duration_sec:
        remaining = int(duration_sec - (time.time() - start_time))
        print(f"      [Mininet Real Traffic Sniffing] Thời gian còn lại: {remaining:02d}s...", end="\r")
        time.sleep(2)

    print("\n\n[*] Đã kết thúc thời gian phát gói tin. Đang đợi DPI Engine hoàn tất ghi cửa sổ cuối...")
    time.sleep(int(interval_sec) + 2)

    # Dừng các tiến trình
    p_it.terminate()
    p_ext.terminate()
    dpi_proc.terminate()
    dpi_log.close()
    traf_it_log.close()
    traf_ext_log.close()

    if ryu_proc:
        ryu_proc.terminate()

    # Dừng mạng Mininet
    print("[*] Đang dừng mạng Mininet...")
    net.stop()
    Cleanup.cleanup()

    # In kết quả ghi nhận từ database
    print("\n" + "=" * 80)
    print("[*] KẾT QUẢ THU THẬP TỪ MẠNG MININET THỰC TẾ (data/qos_metrics.db):")
    print("=" * 80)
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT timestamp, qos1, qos2, qos3, qos4, qos5, qos6 FROM qos_metrics")
    rows = c.fetchall()
    conn.close()

    if not rows:
        print("[!] CẢNH BÁO: Chưa có dòng dữ liệu nào trong SQLite!")
    else:
        print(f"Tổng số bản ghi thu thập được: {len(rows)}")
        total_qos = [0] * 6
        for idx, r in enumerate(rows):
            ts = time.strftime('%H:%M:%S', time.localtime(r[0]))
            print(f"  #{idx+1:02d} [{ts}] | QoS1: {r[1]:>8}B | QoS2: {r[2]:>8}B | QoS3: {r[3]:>8}B | "
                  f"QoS4: {r[4]:>8}B | QoS5: {r[5]:>8}B | QoS6: {r[6]:>8}B | Tổng: {sum(r[1:]):>10}B")
            for q in range(6):
                total_qos[q] += r[q+1]

        grand_total = sum(total_qos)
        print("-" * 80)
        print(f"TỔNG CỘNG LƯU LƯỢNG 6 LỚP QoS THỰC TẾ: {grand_total:,} Bytes (~ {grand_total / (1024*1024):.2f} MB)")
        print(f"  - Lớp 1 (ICMP/DNS)     : {total_qos[0]:>10,} Bytes ({total_qos[0]/max(1,grand_total)*100:.1f}%)")
        print(f"  - Lớp 2 (VoIP/SIP)     : {total_qos[1]:>10,} Bytes ({total_qos[1]/max(1,grand_total)*100:.1f}%)")
        print(f"  - Lớp 3 (Web HTTP/S)   : {total_qos[2]:>10,} Bytes ({total_qos[2]/max(1,grand_total)*100:.1f}%)")
        print(f"  - Lớp 4 (Game/UDP)     : {total_qos[3]:>10,} Bytes ({total_qos[3]/max(1,grand_total)*100:.1f}%)")
        print(f"  - Lớp 5 (FTP/File Max) : {total_qos[4]:>10,} Bytes ({total_qos[4]/max(1,grand_total)*100:.1f}%)")
        print(f"  - Lớp 6 (Best-effort)  : {total_qos[5]:>10,} Bytes ({total_qos[5]/max(1,grand_total)*100:.1f}%)")
        print("=" * 80)
        print("[+] TOÀN BỘ DỮ LIỆU ĐÃ ĐƯỢC THU THẬP TỪ MẠNG MININET THẬT 100%!")


if __name__ == "__main__":
    dur = 50
    inv = 5.0
    if len(sys.argv) > 1:
        try:
            dur = int(sys.argv[1])
        except ValueError:
            pass
    if len(sys.argv) > 2:
        try:
            inv = float(sys.argv[2])
        except ValueError:
            pass
    run_pipeline(duration_sec=dur, interval_sec=inv)
