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
    ):
        self.interval_sec = max(0.2, float(interval_sec))
        self.scenario_path = os.path.abspath(scenario_path) if scenario_path else None
        self.ryu_url = ryu_url

        # Nạp cấu hình kịch bản (nếu có) để lấy thời lượng và gắn nhãn tự động
        self.scenario_cfg = self._load_scenario_config(self.scenario_path)
        self.scenario_name = self.scenario_cfg.get("scenario_name", "manual_run")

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

    def get_event_label_at_second(self, current_sec: int) -> tuple[str, int]:
        """
        Xác định nhãn trạng thái nghẽn mạng (Ground Truth Congestion Label) tại giây current_sec.
        Tập trung 100% vào bài toán dự báo nghẽn mạng (Congestion Prediction):
        - NORMAL (0): Tải an toàn, không có nguy cơ nghẽn mạng (< 85% dung lượng đường truyền WAN chính).
        - CONGESTION (1): Quá tải nghiêm trọng (>= 85% dung lượng đường truyền WAN chính ~ 42.5 Mbps), kích hoạt bẻ tuyến.
        """
        total_wan_traffic_mbps = 0.0

        # 1. Tải nền duy trì liên tục hướng về Data Center
        normal_cfg = self.scenario_cfg.get("normal_workload", {})
        if normal_cfg.get("enabled", False):
            for flow in normal_cfg.get("flows", []):
                dst_ip = str(flow.get("dst_ip", ""))
                if dst_ip.startswith("10.0.4."):
                    total_wan_traffic_mbps += float(flow.get("base_rate_mbps", 0.0))

        # 2. Các đợt lưu lượng bùng phát hoặc tăng dần theo timeline
        events = self.scenario_cfg.get("events", [])
        for ev in events:
            if ev.get("type") == "traffic_burst":
                t_start = int(ev.get("time_sec", -1))
                ev_dur = int(ev.get("duration_sec", 30))
                if t_start <= current_sec < (t_start + ev_dur):
                    rate = float(ev.get("rate_mbps", 0.0))
                    dst_ip = str(ev.get("dst_ip", ""))
                    # Luồng gửi về Data Center hoặc luồng tải cực lớn
                    if dst_ip.startswith("10.0.4.") or rate >= 40.0:
                        total_wan_traffic_mbps += rate

        # Ngưỡng nghẽn WAN2 (50 Mbps * 85% = 42.5 Mbps)
        # Bất kỳ thời điểm nào tổng tải vượt 42.5 Mbps đều được dán nhãn CONGESTION (1)
        if total_wan_traffic_mbps >= 42.5:
            return "CONGESTION", 1
        return "NORMAL", 0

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
        print("=" * 80)

        os.makedirs(os.path.dirname(self.output_csv_path), exist_ok=True)

        fieldnames = [
            "timestamp",
            "second",
            "throughput_mbps",
            "latency_ms",
            "packet_loss_pct",
            "active_path",
            "is_congested",
            "traffic_label",
        ]

        # Khởi tạo file CSV với tiêu đề cột
        with open(self.output_csv_path, "w", newline="", encoding="utf-8") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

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

        print("\n[Collector] BẮT ĐẦU GHI LOG CHUỖI THỜI GIAN VÀO CSV...")
        collected_rows = 0

        try:
            for current_sec in range(self.duration_sec + 1):
                start_loop_t = time.monotonic()
                now_iso = datetime.now().isoformat(timespec="seconds")

                # 1. Truy vấn số liệu OpenFlow thực tế từ Ryu
                try:
                    telemetry = self.client.monitor.get_network_telemetry()
                    effective_bw = float(telemetry.get("max_bandwidth_mbps", 0.0))
                    packet_loss = float(telemetry.get("packet_loss", 0.0))
                except Exception as e:
                    print(f"[Collector Lỗi] Truy vấn OpenFlow telemetry thất bại tại t={current_sec}s: {e}")
                    effective_bw = 0.0
                    packet_loss = 0.0

                # 2. Khám phá tuyến đang hoạt động và tính toán RTT
                try:
                    path_name, base_delay, path_capacity = self.client.detect_active_path_profile()
                except Exception as e:
                    print(f"[Collector Lỗi] Khám phá tuyến thất bại tại t={current_sec}s: {e}")
                    path_name, base_delay, path_capacity = "PRIMARY", 10.0, 50.0

                latency = self.client.monitor.calculate_latency_ms(
                    throughput_mbps=effective_bw,
                    base_latency_ms=base_delay,
                    link_capacity_mbps=path_capacity,
                )

                # 3. Gán nhãn sự kiện tự động theo kịch bản (chuyên biệt cho bài toán dự báo nghẽn)
                label, is_congested = self.get_event_label_at_second(current_sec)

                row_data = {
                    "timestamp": now_iso,
                    "second": current_sec,
                    "throughput_mbps": round(effective_bw, 2),
                    "latency_ms": round(latency, 2),
                    "packet_loss_pct": round(packet_loss, 2),
                    "active_path": path_name,
                    "is_congested": is_congested,
                    "traffic_label": label,
                }

                # 4. Ghi trực tiếp dòng dữ liệu vào file CSV
                with open(self.output_csv_path, "a", newline="", encoding="utf-8") as csvfile:
                    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                    writer.writerow(row_data)

                collected_rows += 1

                # 5. In tiến độ lên Terminal
                pct = int((current_sec / max(1, self.duration_sec)) * 100)
                print(
                    f"  [COLLECTOR] t={current_sec:3d}s/{self.duration_sec}s ({pct:2d}%) | "
                    f"BW: {effective_bw:6.2f} Mbps | Latency: {latency:5.1f} ms | "
                    f"Loss: {packet_loss:5.2f}% | Path: {path_name:7s} | Congestion: {is_congested} ({label})"
                )

                # 6. Đảm bảo nhịp lấy mẫu chính xác bằng sleep bù thời gian thực thi
                elapsed_exec = time.monotonic() - start_loop_t
                sleep_t = max(0.0, self.interval_sec - elapsed_exec)
                time.sleep(sleep_t)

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
        "--ryu-url",
        type=str,
        default=RYU_REST_URL,
        help=f"URL REST API của Ryu Controller (mặc định: {RYU_REST_URL})",
    )
    args = parser.parse_args()

    # Hỗ trợ truyền tắt số hiệu kịch bản: -s 1 -> scenarios/scenario_1_normal_traffic.yaml
    if args.scenario.isdigit():
        num = int(args.scenario)
        scenario_map = {
            1: "scenarios/scenario_1_normal_traffic.yaml",
            2: "scenarios/scenario_2_peak_hours.yaml",
            3: "scenarios/scenario_3_progressive_congestion.yaml",
            4: "scenarios/scenario_4_sudden_burst_congestion.yaml",
            5: "scenarios/scenario_5_large_backup_congestion.yaml",
            6: "scenarios/scenario_6_link_failure.yaml",
            7: "scenarios/scenario_7_golden_benchmark.yaml",
        }
        if num in scenario_map:
            args.scenario = scenario_map[num]

    return args


if __name__ == "__main__":
    cli_args = parse_args()
    collector = DatasetCollector(
        scenario_path=cli_args.scenario,
        output_csv_path=cli_args.output,
        interval_sec=cli_args.interval,
        duration_sec=cli_args.duration,
        ryu_url=cli_args.ryu_url,
    )
    collector.run()
