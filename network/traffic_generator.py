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

import logging
import os
from pathlib import Path
import re
import sys
import time
import random
import subprocess
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

logger = logging.getLogger("TrafficGenerator")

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
    log_path: Optional[str] = None


class TrafficGenerator:
    """
    Traffic Generator Engine:
    Quản lý sinh lệnh, cấp phát cổng, quản lý tiến trình iPerf3 và tái lập dữ liệu theo seed.
    """

    # Mức sàn tốc độ tối thiểu mặc định (Mbps) để tránh tốc độ <= 0 khi Jitter dao động âm
    DEFAULT_MIN_RATE_MBPS: float = 0.1

    def __init__(
        self,
        seed: Optional[int] = None,
        dry_run: bool = False,
        min_rate_mbps: float = DEFAULT_MIN_RATE_MBPS,
        log_dir: Optional[str] = None,
    ):
        self.dry_run = dry_run
        self.active_flows: List[FlowRecord] = []
        self.active_servers: List[FlowRecord] = []
        self.seed = seed
        self.min_rate_mbps = float(min_rate_mbps)
        self.log_dir = str(log_dir).strip() if log_dir else None
        self._open_log_files: List[Any] = []
        self._log_seq: int = 0
        if seed is not None:
            self.set_seed(seed)

    def set_seed(self, seed: int):
        """Khởi tạo Random Seed để đảm bảo tính tái lập 100% giữa các lần chạy."""
        self.seed = seed
        random.seed(seed)
        if HAS_NUMPY:
            np.random.seed(seed)

    def compute_rate(
        self,
        base_rate_mbps: float,
        jitter_mbps: float = 0.0,
        min_rate_mbps: Optional[float] = None
    ) -> float:
        """
        Tính toán tốc độ thực tế với độ dao động ngẫu nhiên có kiểm soát (Jitter).
        Sử dụng phân phối đều đối xứng xung quanh base_rate, chặn cận dưới tại min_rate_mbps.
        Tuân thủ Principle VIII.1 (Triệt tiêu magic number, cho phép cấu hình sàn linh hoạt).
        """
        if jitter_mbps <= 0.0:
            return round(float(base_rate_mbps), 2)
        floor = float(min_rate_mbps) if min_rate_mbps is not None else self.min_rate_mbps
        delta = random.uniform(-jitter_mbps, jitter_mbps)
        rate = max(floor, base_rate_mbps + delta)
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

    @staticmethod
    def build_ping_cmd(dst_ip: str, interval_sec: float = 0.5) -> str:
        """Sinh câu lệnh ping định kỳ có timestamp Unix epoch (-D) để đối chứng RTT với Ryu Probe."""
        target = str(dst_ip or "").strip()
        if not target:
            raise ValueError("[TrafficGenerator] dst_ip không được rỗng khi tạo lệnh ping.")
        interval = max(0.2, float(interval_sec))
        return f"ping -n -D -i {interval:g} {target}"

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
        resolved_log_path: Optional[str] = None
        effective_name = flow_name or f"flow_{src_name}_{dst_ip}:{port}_{protocol}"

        if not self.dry_run and net is not None:
            host = net.get(src_name) if isinstance(src_name_or_obj, str) else src_name_or_obj
            if host is None:
                raise ValueError(f"[LỖI] Không tìm thấy host '{src_name}' trong Mininet topology!")
            if self.log_dir:
                log_root = Path(self.log_dir)
                log_root.mkdir(parents=True, exist_ok=True)
                self._log_seq += 1
                safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", effective_name).strip("._") or f"flow_{self._log_seq}"
                log_file_path = log_root / f"{self._log_seq:03d}_{safe_stem}.log"
                log_fh = open(log_file_path, "w", encoding="utf-8")
                self._open_log_files.append(log_fh)
                resolved_log_path = str(log_file_path)
                proc = host.popen(cmd, shell=True, stdout=log_fh, stderr=subprocess.STDOUT)
            else:
                proc = host.popen(cmd, shell=True)

        record = FlowRecord(
            name=effective_name,
            src=src_name,
            dst_ip=dst_ip,
            port=port,
            protocol=protocol.lower(),
            rate_mbps=rate_mbps,
            duration_sec=duration_sec,
            start_time=time.time(),
            process_handle=proc,
            is_server=False,
            log_path=resolved_log_path,
        )
        self.active_flows.append(record)
        return record

    def start_ping(
        self,
        src_name_or_obj: Any,
        dst_ip: str,
        interval_sec: float = 0.5,
        ping_log_path: Optional[str] = None,
        net: Any = None,
    ) -> FlowRecord:
        """Khởi chạy tiến trình ping nền ghi log RTT vào ping.log (nếu có) và tự dọn khi stop_all()."""
        src_name = src_name_or_obj.name if hasattr(src_name_or_obj, "name") else str(src_name_or_obj)
        cmd = self.build_ping_cmd(dst_ip=dst_ip, interval_sec=interval_sec)
        proc = None
        resolved_log_path: Optional[str] = None

        if not self.dry_run and net is not None:
            host = net.get(src_name) if isinstance(src_name_or_obj, str) else src_name_or_obj
            if host is None:
                raise ValueError(f"[LỖI] Không tìm thấy host '{src_name}' trong Mininet topology!")
            if ping_log_path:
                log_file_path = Path(ping_log_path)
                log_file_path.parent.mkdir(parents=True, exist_ok=True)
                log_fh = open(log_file_path, "w", encoding="utf-8")
                log_fh.write(
                    f"# cmd={cmd} | src={src_name} | dst_ip={dst_ip} | started_at_epoch={time.time():.6f}\n"
                )
                log_fh.flush()
                self._open_log_files.append(log_fh)
                resolved_log_path = str(log_file_path)
                proc = host.popen(cmd, shell=True, stdout=log_fh, stderr=subprocess.STDOUT)
            else:
                proc = host.popen(cmd, shell=True)

        record = FlowRecord(
            name=f"ping_{src_name}_{dst_ip}",
            src=src_name,
            dst_ip=str(dst_ip).strip(),
            port=0,
            protocol="icmp",
            rate_mbps=0.0,
            duration_sec=-1,
            start_time=time.time(),
            process_handle=proc,
            is_server=False,
            log_path=resolved_log_path,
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
                    except subprocess.TimeoutExpired as e_timeout:
                        logger.warning(
                            f"[Traffic Generator Cleanup] Tiến trình {flow.name} chưa dừng sau 0.2s ({e_timeout}), "
                            f"leo thang sang SIGKILL."
                        )
                        flow.process_handle.kill()
                    except Exception as e_wait:
                        logger.error(
                            f"[Traffic Generator Cleanup Error] Lỗi khi chờ tiến trình {flow.name}: {e_wait}",
                            exc_info=True
                        )
                        flow.process_handle.kill()
                except Exception as e:
                    logger.error(
                        f"[Traffic Generator Cleanup Error] Không thể dừng tiến trình {flow.name}: {e}",
                        exc_info=True
                    )

        # 2. Nếu đang chạy Mininet, gọi pkill trên tất cả các host
        if not self.dry_run and net is not None:
            hosts = getattr(net, 'hosts', [])
            for host in hosts:
                try:
                    host.cmd("killall -9 iperf3 ping 2>/dev/null")
                except Exception as e:
                    logger.error(
                        f"[Traffic Generator Cleanup Error] Lỗi khi dọn dẹp iperf3/ping trên host {host}: {e}",
                        exc_info=True
                    )

        for log_fh in self._open_log_files:
            try:
                log_fh.flush()
                log_fh.close()
            except Exception as e:
                logger.error(
                    f"[Traffic Generator Cleanup Error] Lỗi khi đóng file log iperf3: {e}",
                    exc_info=True
                )
        self._open_log_files.clear()
        self.active_flows.clear()
        self.active_servers.clear()
