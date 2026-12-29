"""
================================================================================
PBL4 - AI-based Network Traffic Monitoring and Resource Orchestration
Dynamic Mininet Topology Loader (topo_v1.py)
================================================================================
Kiến trúc Infrastructure as Code (IaC) chuẩn hóa:
- Đọc động 100% sơ đồ mạng từ Nguồn chân lý duy nhất (Single Source of Truth - SSOT):
  `backend_ai/config/topology_metadata.json` (Principle X & XI).
- Tích hợp Cổng chặn an toàn độc lập (Layer 3 Runtime Gatekeeper):
  Tự động thẩm định 13 định luật đồ thị trước khi khởi tạo (Principle VIII & XI).
- Tuyệt đối cấm Hardcode, Silent Fallbacks, giá trị mặc định ngầm định hoặc so khớp chuỗi type.
- Nhận diện thiết bị dựa trên Năng lực kỹ thuật (Capability-Based Duck Typing).
================================================================================
"""

import os
import sys
import json
import logging
import argparse
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# Đảm bảo in Tiếng Việt trên console không bị lỗi charmap codec
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception as e:
        sys.stderr.write(f"[Terminal Init Warning] Không thể cấu hình stdout UTF-8: {e}\n")

try:
    from mininet.topo import Topo
    from mininet.net import Mininet
    from mininet.node import RemoteController, OVSKernelSwitch
    from mininet.link import TCLink
    from mininet.cli import CLI
    from mininet.log import setLogLevel, info
    from mininet.clean import Cleanup, sh, killprocs, cleanUpScreens
except ImportError as e:
    # WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency for testing outside Mininet VM
    sys.stderr.write(f"[Topo Init Info] Mininet không có sẵn trong môi trường ({e}). Kích hoạt StandaloneTopo cho Unit Tests.\n")
    class StandaloneTopo:
        """Lớp Topo độc lập phục vụ kiểm thử và chạy trên môi trường không có Mininet kernel."""
        def __init__(self, *args, **kwargs):
            self._switches = []
            self._hosts = []
            self._links = []
            self._node_opts = {}
            if hasattr(self, 'build'):
                self.build(*args, **kwargs)

        def addSwitch(self, name, **opts):
            self._switches.append(name)
            self._node_opts[name] = opts
            return name

        def addHost(self, name, **opts):
            self._hosts.append(name)
            self._node_opts[name] = opts
            return name

        def addLink(self, u, v, **opts):
            self._links.append((u, v, opts))
            return (u, v)

        def switches(self):
            return list(self._switches)

        def hosts(self):
            return list(self._hosts)

        def links(self, withInfo=False):
            if withInfo:
                return [(u, v, dict(opts)) for u, v, opts in self._links]
            return [(u, v) for u, v, opts in self._links]

        def build(self, *args, **kwargs):
            """Móc ảo trừu tượng (Abstract hook) cho StandaloneTopo."""
            return None

    Topo = StandaloneTopo
    Mininet = None
    RemoteController = None
    OVSKernelSwitch = None
    TCLink = None
    CLI = None
    setLogLevel = lambda x: None
    info = print
    Cleanup = None
    sh = None
    killprocs = None
    cleanUpScreens = None

from network.config import (
    CONTROLLER_IP,
    CONTROLLER_PORT,
    MININET_CONTROL_HOST,
    MININET_CONTROL_PORT,
    TOPOLOGY_METADATA_PATH,
)
from network.scaling_agent import MininetScalingAgent
from backend_ai.utils.topology_validator import (
    validate_topology_metadata,
    parse_bandwidth_mbps,
    parse_delay_ms
)


class PBL4DynamicTopo(Topo):
    """
    Trình nạp topology Mininet tự động từ Nguồn chân lý SSOT topology_metadata.json.
    Hoạt động độc lập với cấu trúc đồ thị (Topology-Agnostic), hỗ trợ mọi quy mô N switch.
    """

    def build(self, metadata_path: Optional[str] = None, *args, **kwargs):
        """Xây dựng topo Mininet động với cổng chặn Runtime Gatekeeper."""
        resolved_path = str(metadata_path or TOPOLOGY_METADATA_PATH)

        # ----------------------------------------------------------------------
        # LỚP 3: RUNTIME GATEKEEPER - Chặn đứng thực thi nếu metadata vi phạm
        # ----------------------------------------------------------------------
        is_valid, errors = validate_topology_metadata(resolved_path)
        if not is_valid:
            sys.stderr.write(f"\n❌ [MININET RUNTIME GATEKEEPER ABORT] Metadata không hợp lệ: {resolved_path}\n")
            for err in errors:
                sys.stderr.write(f"  - {err}\n")
            sys.stderr.write("\nMininet từ chối khởi động để tránh gây rác Open vSwitch và kernel Linux.\n")
            sys.exit(1)

        with open(resolved_path, "r", encoding="utf-8") as f:
            meta = json.load(f)

        node_map: Dict[str, Any] = {}
        devices = meta.get("devices", {})

        # ----------------------------------------------------------------------
        # 1. Khởi tạo Thiết bị dựa trên NĂNG LỰC KỸ THUẬT (Capability Duck-Typing)
        # ----------------------------------------------------------------------
        for dev_id, dev_v in devices.items():
            dev_id_str = str(dev_id).strip()

            # Nhận diện OpenFlow Switch: Bắt buộc có trường 'dpid'
            if "dpid" in dev_v:
                sw_name = f"s{dev_id_str}" if dev_id_str.isdigit() else dev_id_str
                sw_dpid = str(dev_v["dpid"]).strip().lower()
                node_map[dev_id_str] = self.addSwitch(sw_name, dpid=sw_dpid)

            # Nhận diện Endpoint Host: Bắt buộc có cặp 'ip' (CIDR) và 'mac'
            elif "ip" in dev_v and "mac" in dev_v:
                h_name = dev_v.get("name", dev_id_str)
                h_ip = str(dev_v["ip"]).strip()
                h_mac = str(dev_v["mac"]).strip().lower()
                def_route = dev_v.get("default_route")

                host_kwargs = {"ip": h_ip, "mac": h_mac}
                if def_route:
                    host_kwargs["defaultRoute"] = f"via {def_route}"

                node_map[dev_id_str] = self.addHost(h_name, **host_kwargs)

            else:
                raise KeyError(
                    f"[PBL4DynamicTopo Error] Thiết bị '{dev_id}' thiếu cả 'dpid' lẫn 'ip'/'mac'! "
                    f"Không thể phân định vai trò thiết bị trong Mininet."
                )

        # ----------------------------------------------------------------------
        # 2. Khởi tạo Liên kết với Khóa Cổng Chính Xác & Thông Số Vật Lý TCLink
        # Nguồn chân lý duy nhất (SSOT): Đọc 100% thuộc tính trực tiếp từ mảng 'links'
        # ----------------------------------------------------------------------
        links = meta.get("links", [])

        for lk in links:
            u = str(lk["src"]).strip()
            v = str(lk["dst"]).strip()
            u_p = int(lk["src_port"])
            v_p = int(lk["dst_port"])

            raw_bw = lk.get("capacity") or lk.get("bandwidth")
            raw_delay = lk.get("delay")
            raw_queue = lk.get("max_queue_size")

            if raw_bw is None:
                raise KeyError(f"[PBL4DynamicTopo Error] Thiếu cấu hình băng thông (capacity/bandwidth) cho liên kết {u}-{v}!")
            if raw_delay is None:
                raise KeyError(f"[PBL4DynamicTopo Error] Thiếu cấu hình độ trễ (delay) cho liên kết {u}-{v}!")
            if raw_queue is None:
                raise KeyError(
                    f"[PBL4DynamicTopo Error] Thiếu cấu hình max_queue_size cho liên kết {u}-{v}! "
                    f"CẤM DÙNG MẶC ĐỊNH theo Principle VIII. Phải khai báo tường minh cho từng sợi cáp."
                )

            bw_val = parse_bandwidth_mbps(raw_bw)
            delay_val = parse_delay_ms(raw_delay)
            q_val = int(raw_queue)

            # Khóa cứng số cổng trong Mininet để khớp 100% với Flow Rules của Controller
            self.addLink(
                node_map[u],
                node_map[v],
                port1=u_p,
                port2=v_p,
                bw=bw_val,
                delay=delay_val,
                max_queue_size=q_val
            )


# Alias tương thích ngược với các lệnh mn và consumer cũ
PBL4ComplexTopoV1 = PBL4DynamicTopo

# Dict hỗ trợ dùng trực tiếp qua lệnh mn: `mn --custom network/topo_v1.py --topo topo_v1`
topos = {
    'topo_v1': (lambda: PBL4DynamicTopo()),
    'complex_v1': (lambda: PBL4DynamicTopo()),
    'pbl4_topo': (lambda: PBL4DynamicTopo()),
    'dynamic_topo': (lambda: PBL4DynamicTopo())
}

def _cleanup_mininet_preserve_ryu() -> None:
    """Dọn dẹp OVS bridge, interface veth và tiến trình Mininet cũ nhưng giữ nguyên Ryu Controller."""
    if not Cleanup or not sh or not killprocs or not cleanUpScreens:
        return

    stale_procs = (
        "controller ofprotocol ofdatapath ping nox_core "
        "lt-nox_core ovs-openflowd ovs-controller "
        "ovs-testcontroller udpbwtest mnexec ivs iperf3"
    )
    sh(f"killall -9 {stale_procs} 2>/dev/null")
    sh("pkill -9 -f 'sudo mnexec'")
    sh("rm -f /tmp/vconn* /tmp/vlogs* /tmp/*.out /tmp/*.log")
    cleanUpScreens()

    dps = [dp.strip() for dp in sh("ovs-vsctl --timeout=1 list-br").splitlines() if dp.strip()]
    if dps:
        sh("ovs-vsctl " + " -- ".join(f"--if-exists del-br {dp}" for dp in dps))

    links = sh("ip link show | egrep -o '([-_.[:alnum:]]+-eth[[:digit:]]+)'").splitlines()
    for i in range(0, len(links), 1000):
        cmd = ";".join(f"ip link del {lk}" for lk in links[i : i + 1000])
        sh(f"( {cmd} ) 2>/dev/null")

    killprocs("mininet:")
    for callback in getattr(Cleanup, "callbacks", []):
        callback()

def create_topology(metadata_path: Optional[str] = None, scenario_path: Optional[str] = None, seed: Optional[int] = None, headless: bool = False):
    """Khởi chạy mạng Mininet tự động kết nối với Ryu SDN Controller."""
    parser = argparse.ArgumentParser(description="PBL4 Dynamic Mininet Topology Runner (SSOT)")
    parser.add_argument("--metadata", "-m", type=str, default=metadata_path, help="Đường dẫn file topology_metadata.json")
    parser.add_argument("--scenario", "-c", type=str, default=scenario_path, help="Đường dẫn file kịch bản YAML")
    parser.add_argument("--seed", type=int, default=seed, help="Cố định Random Seed")
    parser.add_argument("--log-dir", type=str, default=None, help="Thư mục lưu log iPerf3 cho ScenarioEngine")
    parser.add_argument("--headless", action="store_true", default=headless, help="Chạy kịch bản tự động không mở CLI Mininet")

    # Parse chỉ các đối số đã biết để tránh xung đột khi gọi từ mn CLI
    args, _ = parser.parse_known_args()

    if Mininet is None:
        print("\n" + "=" * 70)
        print("[CẢNH BÁO] Script này cần môi trường Linux/WSL2 cài đặt Mininet.")
        print("Không thể import thư viện mininet trên môi trường hiện tại.")
        print("Vui lòng khởi chạy trên Linux/WSL2 với lệnh:")
        print("  sudo PYTHONPATH=. python3 network/topo_v1.py")
        if args.scenario:
            print(f"  sudo PYTHONPATH=. python3 network/topo_v1.py --scenario {args.scenario}")
        print("=" * 70 + "\n")
        return

    setLogLevel('info')
    info('*** Dọn dẹp các cổng mạng rác dư thừa từ phiên làm việc trước...\n')
    _cleanup_mininet_preserve_ryu()

    target_meta = args.metadata or str(TOPOLOGY_METADATA_PATH)
    info(f'*** Đang nạp cấu trúc mạng từ Single Source of Truth: {target_meta}...\n')
    topo = PBL4DynamicTopo(metadata_path=target_meta)

    net = Mininet(
        topo=topo,
        controller=lambda name: RemoteController(name, ip=CONTROLLER_IP, port=CONTROLLER_PORT),
        switch=OVSKernelSwitch,
        link=TCLink,
        autoSetMacs=False  # Cấm sinh MAC ngẫu nhiên; nạp MAC chuẩn xác tuyệt đối từ metadata
    )

    info('*** Đang khởi chạy Mininet Network...\n')
    net.start()

    scaling_agent = MininetScalingAgent(
        net=net,
        host=MININET_CONTROL_HOST,
        port=MININET_CONTROL_PORT,
    )
    try:
        _, bound_port = scaling_agent.start()
        info(f'*** [ScalingAgent] Đã mở kênh điều khiển băng thông động tại port {bound_port}\n')
    except Exception as e:
        logger.error(f"Không thể khởi động MininetScalingAgent: {e}", exc_info=True)
        info(f'*** [CẢNH BÁO] Không thể khởi động MininetScalingAgent: {e}\n')

    info(f'*** Đã kết nối thành công tới Ryu SDN Controller tại {CONTROLLER_IP}:{CONTROLLER_PORT}\n')

    # Nếu có kịch bản YAML, khởi chạy ScenarioEngine
    engine = None
    try:
        if args.scenario:
            try:
                from network.scenario_engine import ScenarioEngine
                info(f'*** Khởi chạy Scenario Engine với kịch bản: {args.scenario}...\n')
                engine = ScenarioEngine(
                    scenario_path=args.scenario,
                    seed=args.seed,
                    dry_run=False,
                    log_dir=args.log_dir,
                )

                if args.headless:
                    engine.run(net=net)
                else:
                    import threading
                    scenario_thread = threading.Thread(target=engine.run, args=(net,), daemon=True)
                    scenario_thread.start()
                    info('*** Bắt đầu CLI giao diện Mininet song song với Scenario Engine...\n')
                    CLI(net)
            except Exception as e:
                logger.error(f"Lỗi khi chạy Scenario Engine: {e}", exc_info=True)
                info(f'*** [LỖI] Không thể chạy Scenario Engine: {e}\n')
                CLI(net)
            finally:
                if engine:
                    info('*** Dọn dẹp Scenario Engine và reset telemetry...\n')
                    try:
                        engine.cleanup(net=net)
                    except Exception as e:
                        logger.error(f"Dọn dẹp Scenario Engine thất bại: {e}", exc_info=True)
                        info(f'*** [CẢNH BÁO] Dọn dẹp Scenario Engine thất bại: {e}\n')
        else:
            info('*** Bắt đầu CLI giao diện Mininet...\n')
            CLI(net)
    finally:
        scaling_agent.stop()

    info('*** Đang dừng Mininet Network...\n')
    net.stop()


if __name__ == '__main__':
    create_topology()
