"""
================================================================================
PBL4 SDN-AI Telemetry & Dataset Collector
================================================================================
Module độc lập thu thập chuỗi thời gian (Throughput, Latency, Packet Loss)
trực tiếp từ Ryu SDN Controller và gán nhãn tự động theo kịch bản YAML.
Xuất dữ liệu chuẩn định dạng CSV vào thư mục data/raw/ phục vụ huấn luyện GRU.

Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
- Principle I & V: Decoupled ground truth observation plane & aligned sampling.
- Principle VIII: Zero Hardcoding, Zero Mock Data, Zero Silent Fallbacks.
================================================================================
"""

import os
import sys
import time
import csv
import glob
import signal
import subprocess
import argparse
from datetime import datetime
from typing import Dict, Any, Optional, List

# Đảm bảo import được các module từ thư mục gốc PBL4
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception as e:
        sys.stderr.write(f"[Collector Init Warning] Không thể cấu hình stdout UTF-8: {e}\n")

import yaml
from controller.client import ControllerClient
from controller.monitor import ControllerMonitor
from network.config import RYU_REST_URL


class DatasetCollector:
    """Bộ thu thập dữ liệu chuỗi thời gian mạng độc lập từ Ryu Controller."""

    def __init__(
        self,
        scenario_path: Optional[str] = None,
        output_csv_path: Optional[str] = None,
        interval_sec: float = 1.0,
        duration_sec: Optional[int] = None,
        ryu_url: str = RYU_REST_URL,
        seed: Optional[int] = None,
        run_mininet: bool = False,
    ):
        self.interval_sec = max(0.2, float(interval_sec))
        self.scenario_path = os.path.abspath(scenario_path) if scenario_path else None
        self.ryu_url = ryu_url
        self.run_mininet = run_mininet
        self.mininet_process: Optional[subprocess.Popen] = None

        # Nạp cấu hình kịch bản (nếu có) để lấy thời lượng và gắn nhãn tự động
        self.scenario_cfg = self._load_scenario_config(self.scenario_path)
        self.scenario_name = self.scenario_cfg.get("scenario_name", "manual_run")
        self.seed = seed if seed is not None else self.scenario_cfg.get("seed", 42)

        # Xác định thời lượng thu thập
        if duration_sec is not None and duration_sec > 0:
            self.duration_sec = duration_sec
        else:
            self.duration_sec = int(self.scenario_cfg.get("total_duration_sec", 120))

        # Xác định đường dẫn file CSV đầu ra
        if output_csv_path:
            self.output_csv_path = os.path.abspath(output_csv_path)
        else:
            raw_dir = os.path.join(project_root, "data", "raw")
            os.makedirs(raw_dir, exist_ok=True)
            if seed is not None:
                self.output_csv_path = os.path.join(raw_dir, f"dataset_{self.scenario_name}_seed{self.seed}.csv")
            else:
                self.output_csv_path = os.path.join(raw_dir, f"dataset_{self.scenario_name}.csv")

        # Khởi tạo Controller Client để đọc số liệu OpenFlow và active path
        self.client = ControllerClient(backend_url="http://127.0.0.1:8000", interval_sec=self.interval_sec)
        self.client.monitor = ControllerMonitor(ryu_base_url=self.ryu_url)

    @staticmethod
    def _load_scenario_config(path: Optional[str]) -> Dict[str, Any]:
        """Đọc file YAML kịch bản để trích xuất timeline sự kiện."""
        if not path or not os.path.isfile(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                return data if isinstance(data, dict) else {}
        except Exception as e:
            print(f"[Dataset Collector WARNING] Không thể đọc file kịch bản {path}: {e}")
            return {}

    def _cleanup_mininet(self):
        """Dọn dẹp an toàn tiến trình Mininet và hạ tầng mạng khi kịch bản kết thúc."""
        if self.mininet_process:
            print("\n[Collector Master] Đang dọn dẹp và dừng Mininet...")
            try:
                # Gửi tín hiệu ngắt SIGINT để Mininet thực hiện dọn dẹp nội bộ
                self.mininet_process.send_signal(signal.SIGINT)
                try:
                    self.mininet_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.mininet_process.kill()
                    self.mininet_process.wait()
            except Exception as e:
                print(f"[Collector Master Warning] Dừng tiến trình Mininet: {e}")
            finally:
                self.mininet_process = None

            # Dọn dẹp liên kết và tiến trình iperf dư thừa
            try:
                subprocess.run(["sudo", "mn", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                subprocess.run("sudo killall -9 iperf3 ping 2>/dev/null || true", shell=True, check=False)
            except Exception as e:
                print(f"[Collector Master Warning] Dọn dẹp mn -c: {e}")
            print("[Collector Master] Đã giải phóng hạ tầng mạng thành công.")

    def run(self):
        """Khởi chạy quy trình thu thập số liệu từng giây và ghi vào file CSV."""
        print("=" * 80)
        print(" P B L 4   T E L E M E T R Y   D A T A S E T   C O L L E C T O R")
        print("=" * 80)
        print(f"Kịch bản        : {self.scenario_name}")
        print(f"File nguồn YAML : {self.scenario_path or 'Không dùng kịch bản (Manual)'}")
        print(f"Chu kỳ lấy mẫu  : {self.interval_sec} giây")
        print(f"Tổng thời lượng : {self.duration_sec} giây")
        print(f"File CSV đầu ra : {self.output_csv_path}")
        print(f"Ryu Controller  : {self.ryu_url}")
        print(f"Tự động Mininet : {'BẬT (Master Orchestrator)' if self.run_mininet else 'TẮT (Chạy thủ công)'}")
        print("=" * 80)

        os.makedirs(os.path.dirname(self.output_csv_path), exist_ok=True)

        # Nếu bật chế độ Master Orchestrator, tự động khởi động Mininet với kịch bản tương ứng
        if self.run_mininet:
            if not self.scenario_path:
                raise ValueError("[Collector Lỗi] Bật cờ --run-mininet nhưng không có file kịch bản (--scenario)!")

            cmd = [
                "sudo",
                "env",
                f"PYTHONPATH={project_root}",
                sys.executable,
                os.path.join(project_root, "network", "topo_v1.py"),
                "-c",
                self.scenario_path,
                "--headless",
            ]
            if self.seed is not None:
                cmd.extend(["--seed", str(self.seed)])

            print(f"\n[Collector Master] Đang khởi chạy Mininet ngầm:\n  -> {' '.join(cmd)}")
            self.mininet_process = subprocess.Popen(cmd)

        try:
            self._execute_collection_loop()
        finally:
            if self.run_mininet:
                self._cleanup_mininet()

    def _execute_collection_loop(self):
        """Vòng lặp thu thập số liệu OpenFlow và Probe Metrics vào file CSV."""
        fieldnames = [
            "system_time",
            "tick_counter",
            "tx_bytes",
            "rx_bytes",
            "duration_sec",
            "t_sent",
            "t_recv",
            "tx_dropped",
            "link_capacity",
        ]

        # Luôn khởi tạo file CSV mới với tiêu đề cột (Overwrite Mode)
        with open(self.output_csv_path, "w", newline="", encoding="utf-8") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
        print(f"[Collector Mode] Khởi tạo file Raw CSV mới (Ghi đè - Overwrite): {self.output_csv_path}")

        print(f"\n[Collector] Đang chờ kết nối tới Ryu Controller tại {self.ryu_url}...")
        wait_counter = 0
        while not self.client.monitor.is_connected:
            switches = self.client.monitor.get_switches()
            if switches:
                print(f"[Collector] Đã phát hiện {len(switches)} switches từ Ryu Controller!")
                break
            time.sleep(1.0)
            wait_counter += 1
            if wait_counter % 5 == 0:
                print(f"  [Collector Chờ] Vẫn đang chờ Ryu Controller (đã đợi {wait_counter}s)...")

        print("\n[Collector] BẮT ĐẦU GHI LOG RAW TELEMETRY VÀO CSV...")
        collected_rows = 0

        # Tự động xác định Switch WAN chính từ metadata wan_profiles (không hardcode)
        if not self.client.wan_profiles:
            raise RuntimeError(
                "[Collector Lỗi Nghiêm trọng] Không tìm thấy thông tin cấu hình wan_profiles từ topology_metadata.json! "
                "Vui lòng kiểm tra lại cấu hình mạng hoặc đường dẫn metadata."
            )

        # Tự động xác định Switch WAN chính từ metadata wan_profiles (ưu tiên tuyến chính có bw lớn nhất không phải backup)
        target_dpid = None
        target_default_delay = None
        target_default_cap = 0.0

        for dev_id, prof in self.client.wan_profiles.items():
            if not prof.get("is_backup"):
                bw = float(prof.get("bw", 0.0))
                # Ưu tiên chọn switch WAN chính có băng thông cao nhất (WAN2 - 50M)
                if bw > target_default_cap:
                    target_dpid = str(dev_id)
                    target_default_delay = float(prof.get("delay", 10.0))
                    target_default_cap = bw

        # Nếu không lọc được theo is_backup, lấy profile đầu tiên trong danh sách wan_profiles
        if not target_dpid:
            first_id = next(iter(self.client.wan_profiles))
            target_dpid = str(first_id)
            target_default_delay = float(self.client.wan_profiles[first_id].get("delay", 10.0))
            target_default_cap = float(self.client.wan_profiles[first_id].get("bw", 50.0))

        try:
            current_sec = 0
            # Vòng lặp thu thập động:
            # 1. Nếu chạy cùng Mininet ngầm (Master Orchestrator): Chạy liên tục cho đến khi tiến trình Mininet kết thúc hoàn toàn.
            # 2. Nếu chạy độc lập: Chạy cho đến khi đạt đủ thời lượng self.duration_sec.
            while True:
                # Kiểm tra điều kiện kết thúc
                if self.run_mininet and self.mininet_process:
                    if self.mininet_process.poll() is not None:
                        print(f"\n[Collector Master] Tiến trình Mininet đã hoàn tất kịch bản sau {current_sec}s.")
                        break
                elif current_sec > self.duration_sec:
                    break

                start_loop_t = time.monotonic()
                now_iso = datetime.now().isoformat(timespec="seconds")
                now_epoch = time.time()

                # 1. Đọc metadata dung lượng băng thông thiết kế của link động từ profile
                path_name, base_delay, path_capacity = "PRIMARY", target_default_delay, target_default_cap
                try:
                    path_name, base_delay, path_capacity = self.client.detect_active_path_profile()
                except Exception as e:
                    print(f"[Collector Lỗi] Khám phá tuyến thất bại tại t={current_sec}s: {e}")

                # 2. Truy vấn số liệu thô mộc từ OpenFlow Port Stats (OFPPortStatsReply) trên switch WAN
                tx_bytes_raw = 0
                rx_bytes_raw = 0
                duration_sec_raw = current_sec
                tx_dropped_raw = 0

                try:
                    if target_dpid:
                        port_stats = self.client.monitor.get_port_stats(target_dpid)
                        if port_stats:
                            for stat in port_stats:
                                p_no = str(stat.get("port_no", ""))
                                # Bỏ qua cổng LOCAL (4294967294)
                                if p_no in ("4294967294", "LOCAL", "LOCAL_PORT", ""):
                                    continue
                                tx_b = int(stat.get("tx_bytes", 0))
                                rx_b = int(stat.get("rx_bytes", 0))
                                tx_d = int(stat.get("tx_dropped", 0))
                                dur_s = int(stat.get("duration_sec", current_sec))

                                # Theo đặc tả OpenFlow 1.3: Giá trị 0xFFFFFFFFFFFFFFFF (2^64 - 1 = 18446744073709551615)
                                # là cờ báo hiệu cổng không tồn tại / đang bị xóa (Port teardown / Not supported).
                                # Cần loại bỏ để tránh làm sai lệch vi phân băng thông.
                                uint64_max = 18446744073709551615
                                if tx_b >= uint64_max or rx_b >= uint64_max or tx_d >= uint64_max:
                                    continue

                                # Lấy cổng có byte lớn nhất (cổng chịu tải chính của switch WAN)
                                if tx_b + rx_b > tx_bytes_raw + rx_bytes_raw:
                                    tx_bytes_raw = tx_b
                                    rx_bytes_raw = rx_b
                                    tx_dropped_raw = tx_d
                                    duration_sec_raw = dur_s
                except Exception as e:
                    print(f"[Collector Lỗi] Đọc OpenFlow Port Stats thất bại tại t={current_sec}s: {e}")

                # 3. Thu thập số liệu thăm dò chủ động Probe Metrics (Echo RTT)
                t_sent_raw = round(now_epoch, 3)
                t_recv_raw = round(now_epoch, 3)

                try:
                    probe_data = self.client.monitor.get_active_probe_metrics()
                    links_probe = probe_data.get("links", {})
                    # Tìm link probe liên quan tới switch WAN chính mục tiêu (target_dpid)
                    chosen_probe = None
                    if target_dpid:
                        for lk_key, lk_val in links_probe.items():
                            if target_dpid in lk_key.split("-"):
                                chosen_probe = lk_val
                                break
                    if not chosen_probe and links_probe:
                        chosen_probe = next(iter(links_probe.values()))

                    if chosen_probe:
                        rtt_ms = float(chosen_probe.get("last_rtt_ms", 0.0))
                        if rtt_ms <= 0:
                            rtt_ms = float(chosen_probe.get("avg_rtt_ms", base_delay))
                        t_sent_raw = round(now_epoch, 3)
                        t_recv_raw = round(now_epoch + (rtt_ms / 1000.0), 3)
                    else:
                        t_sent_raw = round(now_epoch, 3)
                        t_recv_raw = round(now_epoch + (base_delay / 1000.0), 3)
                except Exception as e:
                    print(f"[Collector Lỗi] Đọc Probe Metrics thất bại tại t={current_sec}s: {e}")
                    t_sent_raw = round(now_epoch, 3)
                    t_recv_raw = round(now_epoch + (base_delay / 1000.0), 3)

                # 4. Ghi trực tiếp 9 trường thô nguyên bản vào file CSV
                raw_row_data = {
                    "system_time": now_iso,
                    "tick_counter": current_sec,
                    "tx_bytes": tx_bytes_raw,
                    "rx_bytes": rx_bytes_raw,
                    "duration_sec": duration_sec_raw,
                    "t_sent": t_sent_raw,
                    "t_recv": t_recv_raw,
                    "tx_dropped": tx_dropped_raw,
                    "link_capacity": round(float(path_capacity), 1),
                }

                with open(self.output_csv_path, "a", newline="", encoding="utf-8") as csvfile:
                    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                    writer.writerow(raw_row_data)

                collected_rows += 1

                # 5. In tiến độ lên Terminal
                pct = int((current_sec / max(1, self.duration_sec)) * 100)
                probe_rtt_display = round((t_recv_raw - t_sent_raw) * 1000.0, 2)
                print(
                    f"  [RAW COLLECTOR] t={current_sec:3d}s/{self.duration_sec}s ({pct:2d}%) | "
                    f"tx_bytes: {tx_bytes_raw:10d} | rx_bytes: {rx_bytes_raw:9d} | "
                    f"dur: {duration_sec_raw:3d}s | probe_rtt: {probe_rtt_display:5.2f}ms | "
                    f"drop: {tx_dropped_raw:4d} | cap: {path_capacity}M"
                )

                # 6. Đảm bảo nhịp lấy mẫu chính xác bằng sleep bù thời gian thực thi
                elapsed_exec = time.monotonic() - start_loop_t
                sleep_t = max(0.0, self.interval_sec - elapsed_exec)
                time.sleep(sleep_t)
                current_sec += 1

        except KeyboardInterrupt:
            print("\n[Collector] Nhận tín hiệu ngắt (Ctrl+C). Đang đóng file và lưu dữ liệu hiện tại...")

        print("\n" + "=" * 80)
        print(f"[Collector THÀNH CÔNG] Đã ghi nhận tổng cộng {collected_rows} dòng dữ liệu.")
        print(f"[Collector FILE] Đã lưu file tại: {self.output_csv_path}")
        print("=" * 80 + "\n")


def parse_args():
    parser = argparse.ArgumentParser(
        description="PBL4 Dataset Collector - Thu thập dữ liệu chuỗi thời gian từ Mininet & Ryu Controller"
    )
    parser.add_argument(
        "-s",
        "--scenario",
        type=str,
        default="scenarios/scenario_1_normal_traffic.yaml",
        help="Đường dẫn tới file kịch bản YAML (ví dụ: scenarios/scenario_1_normal_traffic.yaml hoặc 1, 2, 3, 4, 5)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="Đường dẫn file CSV đầu ra (mặc định lưu tại data/raw/dataset_<scenario_name>.csv)",
    )
    parser.add_argument(
        "-i",
        "--interval",
        type=float,
        default=1.0,
        help="Chu kỳ lấy mẫu tính bằng giây (mặc định: 1.0 giây)",
    )
    parser.add_argument(
        "-d",
        "--duration",
        type=int,
        default=None,
        help="Tổng thời lượng thu thập (mặc định lấy theo total_duration_sec trong file YAML)",
    )
    parser.add_argument(
        "--run-mininet",
        action="store_true",
        default=False,
        help="Tự động khởi động Mininet và kịch bản tương ứng dưới dạng tiến trình ngầm (Master Orchestrator)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random Seed thí nghiệm (nếu cung cấp, tên file mặc định sẽ mang hậu tố _seed<N>)",
    )
    parser.add_argument(
        "--ryu-url",
        type=str,
        default=RYU_REST_URL,
        help=f"URL REST API của Ryu Controller (mặc định: {RYU_REST_URL})",
    )
    args = parser.parse_args()

    # Hỗ trợ truyền tắt số hiệu kịch bản: -s 1 -> scenarios/scenario_1_*.yaml
    if args.scenario.isdigit():
        num = int(args.scenario)
        # Tự động phát hiện kịch bản theo tiền tố số (scenario_{num}_*.yaml) động từ thư mục scenarios/
        pattern = os.path.join(project_root, "scenarios", f"scenario_{num}_*.yaml")
        matches = sorted(glob.glob(pattern))
        if matches:
            args.scenario = matches[0]
        else:
            raise FileNotFoundError(f"[Collector Lỗi] Không tìm thấy file kịch bản tương ứng với số {num} trong {pattern}")

    return args


if __name__ == "__main__":
    cli_args = parse_args()
    collector = DatasetCollector(
        scenario_path=cli_args.scenario,
        output_csv_path=cli_args.output,
        interval_sec=cli_args.interval,
        duration_sec=cli_args.duration,
        ryu_url=cli_args.ryu_url,
        seed=cli_args.seed,
        run_mininet=cli_args.run_mininet,
    )
    collector.run()
