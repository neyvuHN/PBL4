"""
================================================================================
PBL4 SDN-AI Orchestrator - Traffic Generator Module
================================================================================
Module sinh lệnh và điều phối các luồng lưu lượng mạng iPerf3/Scapy:
- Sinh tải bình thường (Normal Workload) và tải đột biến (Surge/Burst).
- Cố định Random Seed để đảm bảo tính tái lập (Strict Reproducibility).
- Tính toán tốc độ luồng có Jitter/Poisson có kiểm soát (Controlled Randomness).
- Quản lý vòng đời tiến trình iPerf3 (Spawn, PID Tracking, Clean Termination).
- Hỗ trợ cả 2 chế độ:
    + Live Mininet Mode: Chạy trên Linux/WSL2 với các Host Object của Mininet.
    + Dry-Run Mode: Chạy giả lập/ghi log trên Windows hoặc phục vụ Unit Test.
================================================================================
"""

import os
import sys
import time
import random
import subprocess
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

# Đảm bảo import được network package dù chạy từ thư mục nào
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.abspath(os.path.join(current_dir, ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Đảm bảo in Tiếng Việt trên Windows console không bị lỗi mã hóa UTF-8
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception as e:
        sys.stderr.write(f"[Terminal Init Warning] Không thể cấu hình stdout UTF-8: {e}\n")

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError as e:
    # WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency for lightweight execution without NumPy
    HAS_NUMPY = False
    sys.stderr.write(f"[Traffic Generator Info] NumPy không có sẵn trong môi trường ({e}). Sử dụng random chuẩn của Python.\n")

from network.config import (
    DEFAULT_TARGET_SERVER_IP,
    HOST_WEB1_IP,
    HOST_CLOUD_IP,
    DEFAULT_NORMAL_USER_IP,
    DEFAULT_SURGE_HOST_IP,
    NORMAL_TRAFFIC_RATE_MBPS,
    SURGE_TRAFFIC_RATE_MBPS,
)


@dataclass
class FlowRecord:
    """Bản ghi thông tin một luồng traffic đang chạy hoặc đã lên lịch."""
    name: str
    src: str
    dst_ip: str
    port: int
    protocol: str
    rate_mbps: float
    duration_sec: int
    start_time: float = 0.0
    process_handle: Any = None
    is_server: bool = False


class TrafficGenerator:
    """
    Traffic Generator Engine:
    Quản lý sinh lệnh, cấp phát cổng, quản lý tiến trình iPerf3 và tái lập dữ liệu theo seed.
    """

    def __init__(self, seed: Optional[int] = None, dry_run: bool = False):
        self.dry_run = dry_run
        self.active_flows: List[FlowRecord] = []
        self.active_servers: List[FlowRecord] = []
        self.seed = seed
        if seed is not None:
            self.set_seed(seed)

    def set_seed(self, seed: int):
        """Khởi tạo Random Seed để đảm bảo tính tái lập 100% giữa các lần chạy."""
        self.seed = seed
        random.seed(seed)
        if HAS_NUMPY:
            np.random.seed(seed)

    def compute_rate(self, base_rate_mbps: float, jitter_mbps: float = 0.0) -> float:
        """
        Tính toán tốc độ thực tế với độ dao động ngẫu nhiên có kiểm soát (Jitter).
        Sử dụng phân phối đều đối xứng xung quanh base_rate, chặn cận dưới tại 0.5 Mbps.
        """
        if jitter_mbps <= 0.0:
            return round(float(base_rate_mbps), 2)
        delta = random.uniform(-jitter_mbps, jitter_mbps)
        rate = max(0.5, base_rate_mbps + delta)
        return round(float(rate), 2)

    @staticmethod
    def format_bandwidth_flag(rate_mbps: float) -> str:
        """
        Định dạng tham số băng thông cho iPerf3 mà không làm mất độ chính xác số thực (Principle V & VIII.1).
        Ví dụ: 12.0 -> '-b 12M', 12.5 -> '-b 12.5M', 0.5 -> '-b 500K'.
        """
        if rate_mbps >= 1.0:
            bw_str = f"{rate_mbps:.2f}".rstrip('0').rstrip('.') + "M"
        else:
            bw_str = f"{int(round(rate_mbps * 1000))}K"
        return f"-b {bw_str}"

    def build_server_cmd(self, port: int = 5201) -> str:
        """Sinh câu lệnh khởi chạy iPerf3 Server tại máy chủ đích."""
        return f"iperf3 -s -p {port} -D" if not self.dry_run else f"iperf3 -s -p {port} &"

    def build_client_cmd(
        self,
        dst_ip: str,
        port: int = 5201,
        protocol: str = "tcp",
        rate_mbps: float = 10.0,
        duration_sec: int = 30,
        extra_args: str = ""
    ) -> str:
        """
        Sinh câu lệnh client iPerf3:
        - TCP: iperf3 -c <ip> -p <port> -b <rate>M -t <duration>
        - UDP: iperf3 -c <ip> -p <port> -u -b <rate>M -t <duration>
        """
        proto_flag = "-u " if protocol.lower() == "udp" else ""
        bw_flag = self.format_bandwidth_flag(rate_mbps)
        extra = f" {extra_args}".rstrip() if extra_args else ""
        return f"iperf3 -c {dst_ip} -p {port} {proto_flag}{bw_flag} -t {int(duration_sec)}{extra}"

    def start_server(self, host_name_or_obj: Any, port: int, net: Any = None) -> FlowRecord:
        """
        Khởi chạy iPerf3 Server lắng nghe trên một port cụ thể.
        Hỗ trợ cả Mininet host object lẫn Dry-run console log.
        """
        host_name = host_name_or_obj.name if hasattr(host_name_or_obj, 'name') else str(host_name_or_obj)
        cmd = self.build_server_cmd(port)
        proc = None

        if not self.dry_run and net is not None:
            host = net.get(host_name) if isinstance(host_name_or_obj, str) else host_name_or_obj
            if host is None:
                raise ValueError(f"[LỖI] Không tìm thấy host '{host_name}' trong Mininet topology!")
            # Chạy ngầm trong namespace của host
            proc = host.popen(f"iperf3 -s -p {port}")

        record = FlowRecord(
            name=f"server_{host_name}_{port}",
            src=host_name,
            dst_ip="",
            port=port,
            protocol="any",
            rate_mbps=0.0,
            duration_sec=-1,
            start_time=time.time(),
            process_handle=proc,
            is_server=True
        )
        self.active_servers.append(record)
        return record

    def start_flow(
        self,
        src_name_or_obj: Any,
        dst_ip: str,
        port: int = 5201,
        protocol: str = "tcp",
        rate_mbps: float = 10.0,
        duration_sec: int = 30,
        flow_name: str = "",
        net: Any = None
    ) -> FlowRecord:
        """
        Khởi chạy một luồng lưu lượng iPerf3 từ Host nguồn đến IP đích.
        """
        src_name = src_name_or_obj.name if hasattr(src_name_or_obj, 'name') else str(src_name_or_obj)
        cmd = self.build_client_cmd(
            dst_ip=dst_ip,
            port=port,
            protocol=protocol,
            rate_mbps=rate_mbps,
            duration_sec=duration_sec
        )
        proc = None

        if not self.dry_run and net is not None:
            host = net.get(src_name) if isinstance(src_name_or_obj, str) else src_name_or_obj
            if host is None:
                raise ValueError(f"[LỖI] Không tìm thấy host '{src_name}' trong Mininet topology!")
            proc = host.popen(cmd, shell=True)

        record = FlowRecord(
            name=flow_name or f"flow_{src_name}_{dst_ip}:{port}_{protocol}",
            src=src_name,
            dst_ip=dst_ip,
            port=port,
            protocol=protocol.lower(),
            rate_mbps=rate_mbps,
            duration_sec=duration_sec,
            start_time=time.time(),
            process_handle=proc,
            is_server=False
        )
        self.active_flows.append(record)
        return record

    def stop_all(self, net: Any = None):
        """
        Dọn dẹp sạch sẽ toàn bộ các tiến trình iPerf3 (Client & Server)
        theo Nguyên tắc VII (Clean Lifecycle) trong Hiến chương dự án.
        """
        # 1. Terminate các process handle đã lưu với cơ chế fallback SIGKILL (Principle VII & VIII.2)
        for flow in self.active_flows + self.active_servers:
            if flow.process_handle is not None:
                try:
                    flow.process_handle.terminate()
                    try:
                        flow.process_handle.wait(timeout=0.2)
                    except subprocess.TimeoutExpired:
                        print(f"  [Cleanup Info] Tiến trình {flow.name} chưa dừng sau 0.2s, leo thang sang SIGKILL.")
                        flow.process_handle.kill()
                    except Exception as e_wait:
                        print(f"  [Cleanup Cảnh báo] Lỗi khi chờ tiến trình {flow.name}: {e_wait}")
                        flow.process_handle.kill()
                except Exception as e:
                    print(f"  [CẢNH BÁO CLEANUP] Không thể dừng tiến trình {flow.name}: {e}")

        # 2. Nếu đang chạy Mininet, gọi pkill trên tất cả các host
        if not self.dry_run and net is not None:
            hosts = getattr(net, 'hosts', [])
            for host in hosts:
                try:
                    host.cmd("killall -9 iperf3 2>/dev/null")
                except Exception as e:
                    print(f"  [CẢNH BÁO CLEANUP] Lỗi khi dọn dẹp iperf3 trên host {host}: {e}")

        self.active_flows.clear()
        self.active_servers.clear()



# ==============================================================================
# HÀM TƯƠNG THÍCH NGƯỢC (BACKWARD COMPATIBILITY CHO CODE CŨ)
# ==============================================================================

def get_iperf_server_cmd(port: int = 5201) -> str:
    """Lệnh khởi chạy iPerf3 Server tại host đích (ví dụ: h_web1)."""
    return f"iperf3 -s -p {port} &"


def generate_normal_traffic(
    target_ip: str = DEFAULT_TARGET_SERVER_IP,
    rate_mbps: float = NORMAL_TRAFFIC_RATE_MBPS,
    duration_sec: int = 60,
    port: int = 5201
) -> str:
    """Sinh lệnh tạo tải bình thường (ví dụ: 15 Mbps từ h_a1 tới h_web1)."""
    bw_flag = TrafficGenerator.format_bandwidth_flag(rate_mbps)
    return f"iperf3 -c {target_ip} -p {port} {bw_flag} -t {duration_sec}"


def generate_surge_traffic(
    target_ip: str = DEFAULT_TARGET_SERVER_IP,
    rate_mbps: float = SURGE_TRAFFIC_RATE_MBPS,
    duration_sec: int = 30,
    port: int = 5201
) -> str:
    """Kích hoạt tải đột biến gây nghẽn mạng để thử nghiệm phản ứng của AI & Controller."""
    bw_flag = TrafficGenerator.format_bandwidth_flag(rate_mbps)
    return f"iperf3 -c {target_ip} -p {port} -u {bw_flag} -t {duration_sec}"


def generate_cloud_traffic(
    target_ip: str = HOST_CLOUD_IP,
    rate_mbps: float = 20.0,
    duration_sec: int = 60,
    port: int = 5201
) -> str:
    """Sinh lệnh tạo tải truy cập Cloud Service từ nhân viên nội bộ."""
    bw_flag = TrafficGenerator.format_bandwidth_flag(rate_mbps)
    return f"iperf3 -c {target_ip} -p {port} {bw_flag} -t {duration_sec}"


if __name__ == "__main__":
    print("=== KIỂM THỬ MODULE TRAFFIC GENERATOR (DRY-RUN) ===")
    gen = TrafficGenerator(seed=42, dry_run=True)
    print(f"Random Seed khởi tạo: {gen.seed}")
    
    # Kiểm thử tính năng tính toán Jitter cố định
    rates = [gen.compute_rate(15.0, jitter_mbps=2.0) for _ in range(5)]
    print(f"5 mẫu tốc độ có Jitter từ seed 42 (base 15.0M, jitter 2.0M): {rates}")
    
    # Kiểm thử sinh lệnh (tra cứu IP từ config.py, không hardcode)
    server_cmd = gen.build_server_cmd(5201)
    client_tcp = gen.build_client_cmd(HOST_WEB1_IP, 5201, "tcp", rate_mbps=12.5, duration_sec=30)
    client_udp = gen.build_client_cmd(HOST_WEB1_IP, 5203, "udp", rate_mbps=65.0, duration_sec=45)

    
    print(f"Lệnh Server: {server_cmd}")
    print(f"Lệnh TCP Client: {client_tcp}")
    print(f"Lệnh UDP Client: {client_udp}")
