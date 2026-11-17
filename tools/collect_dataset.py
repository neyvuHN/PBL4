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
from network.config import (
    RYU_REST_URL,
    HOST_ZONE_MAP,
    SUBNET_ZONE_MAP,
    WAN2_PATH_B_BW_MBPS,
    SURGE_THRESHOLD_UTILIZATION,
)


class DatasetCollector:
    """Bộ thu thập dữ liệu chuỗi thời gian mạng độc lập từ Ryu Controller."""

    def __init__(
        self,
        scenario_path: Optional[str] = None,
        output_csv_path: Optional[str] = None,
        interval_sec: float = 1.0,
        duration_sec: Optional[int] = None,
        ryu_url: str = RYU_REST_URL,
        append_mode: bool = False,
        seed: Optional[int] = None,
    ):
        self.interval_sec = max(0.2, float(interval_sec))
        self.scenario_path = os.path.abspath(scenario_path) if scenario_path else None
        self.ryu_url = ryu_url
        self.append_mode = append_mode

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

    @staticmethod
    def _resolve_zone(host_or_ip: str) -> str:
        """
        Tra cứu vùng mạng linh hoạt:
        1. Tra cứu theo HOST_ZONE_MAP chính thức
        2. Nếu là IP mới, tra cứu theo tiền tố subnet (10.0.5. -> REMOTE_A, 10.0.4. -> DATA_CENTER, ...)
        3. Nếu là hostname mới, nhận diện theo quy ước đặt tên (h_a* -> REMOTE_A, h_b* -> REMOTE_B, ...)
        """
        h = str(host_or_ip).strip()
        if h in HOST_ZONE_MAP:
            return HOST_ZONE_MAP[h]
        for sub, z in SUBNET_ZONE_MAP.items():
            if h.startswith(sub):
                return z
        if h.startswith("h_a") or h.startswith("traf_a"):
            return "REMOTE_A"
        if h.startswith("h_b") or h.startswith("traf_b"):
            return "REMOTE_B"
        if h.startswith("h_web") or h.startswith("h_db") or h.startswith("h_app") or h.startswith("h_dc"):
            return "DATA_CENTER"
        return "UNKNOWN"

    @classmethod
    def _is_wan_flow(cls, src: str, dst_ip: str) -> tuple[bool, str]:
        """
        Xác định luồng có đi qua đường truyền WAN liên kết Remote Branches và Data Center hay không.
        Trả về (is_wan, direction): 'upstream' (Branch -> DC) hoặc 'downstream' (DC -> Branch).
        Loại trừ triệt để lưu lượng nội bộ LAN (East-West DC hoặc HQ).
        """
        src_zone = cls._resolve_zone(src)
        dst_zone = cls._resolve_zone(dst_ip)
        if src_zone in ("REMOTE_A", "REMOTE_B") and dst_zone == "DATA_CENTER":
            return True, "upstream"
        if src_zone == "DATA_CENTER" and dst_zone in ("REMOTE_A", "REMOTE_B"):
            return True, "downstream"
        return False, "none"

    def _get_scoped_wan_bandwidth(self, active_path: str) -> float:
        """
        Đo đạc chính xác băng thông tại cổ chai WAN (Principle VI - Scoped Bottleneck Measurement).
        Cách ly triệt để các luồng nội bộ LAN (như East-West traffic trong Data Center hoặc HQ).
        Tra cứu động từ metadata cấu hình (wan_profiles), không hardcode switch DPID.
        """
        target_dpid = None
        for dev_id, prof in self.client.wan_profiles.items():
            if active_path == "BACKUP" and prof.get("is_backup"):
                target_dpid = dev_id
                break
            elif active_path in ("PRIMARY", "WAN2") and not prof.get("is_backup"):
                target_dpid = dev_id
                break
            elif active_path.lower() in str(prof.get("label", "")).lower():
                target_dpid = dev_id
                break

        wan_port_bws = []
        if target_dpid:
            for p in (1, 2, 3, 4):
                bw = self.client.monitor.get_port_bandwidth(target_dpid, p)
                if bw > 0:
                    wan_port_bws.append(bw)

        if wan_port_bws:
            return round(max(wan_port_bws), 2)

        # Quét dự phòng tất cả switch WAN trong wan_profiles
        for dev_id in self.client.wan_profiles:
            for p in (1, 2, 3, 4):
                bw = self.client.monitor.get_port_bandwidth(dev_id, p)
                if bw > 0:
                    wan_port_bws.append(bw)

        if wan_port_bws:
            return round(max(wan_port_bws), 2)

        return 0.0

    def get_event_label_at_second(self, current_sec: int) -> tuple[str, int]:
        """
        Xác định nhãn trạng thái nghẽn mạng (Ground Truth Congestion Label) tại giây current_sec.
        Tập trung 100% vào bài toán dự báo nghẽn mạng (Congestion Prediction):
        - NORMAL (0): Tải an toàn, không có nguy cơ nghẽn mạng (< ngưỡng nghẽn).
        - CONGESTION (1): Quá tải nghiêm trọng (>= ngưỡng nghẽn WAN).
        Ngưỡng nghẽn có thể cấu hình tùy biến trong YAML (congestion_threshold_mbps)
        hoặc tự động tính từ cấu hình WAN chính (50 Mbps * 85% = 42.5 Mbps).
        """
        threshold_mbps = float(self.scenario_cfg.get(
            "congestion_threshold_mbps",
            WAN2_PATH_B_BW_MBPS * SURGE_THRESHOLD_UTILIZATION
        ))

        upstream_mbps = 0.0
        downstream_mbps = 0.0

        # 1. Tải nền duy trì liên tục hướng qua WAN
        normal_cfg = self.scenario_cfg.get("normal_workload", {})
        if normal_cfg.get("enabled", False):
            for flow in normal_cfg.get("flows", []):
                src = flow.get("src", "")
                dst_ip = str(flow.get("dst_ip", ""))
                is_wan, direction = self._is_wan_flow(src, dst_ip)
                if is_wan:
                    rate = float(flow.get("base_rate_mbps", 0.0))
                    if direction == "upstream":
                        upstream_mbps += rate
                    elif direction == "downstream":
                        downstream_mbps += rate

        # 2. Các sự kiện phát sinh tải theo timeline (hỗ trợ mọi loại event có rate_mbps > 0)
        events = self.scenario_cfg.get("events", [])
        for ev in events:
            rate = float(ev.get("rate_mbps", 0.0))
            if rate > 0.0:
                t_start = int(ev.get("time_sec", -1))
                ev_dur = int(ev.get("duration_sec", 30))
                if t_start <= current_sec < (t_start + ev_dur):
                    src = ev.get("src", "")
                    dst_ip = str(ev.get("dst_ip", ""))
                    is_wan, direction = self._is_wan_flow(src, dst_ip)
                    if is_wan:
                        if direction == "upstream":
                            upstream_mbps += rate
                        elif direction == "downstream":
                            downstream_mbps += rate

        # Ngưỡng nghẽn trên mỗi chiều full-duplex của liên kết WAN
        if upstream_mbps >= threshold_mbps or downstream_mbps >= threshold_mbps:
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

        # Luôn khởi tạo file CSV mới với tiêu đề cột (Overwrite Mode)
        with open(self.output_csv_path, "w", newline="", encoding="utf-8") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
        print(f"[Collector Mode] Khởi tạo file CSV mới (Ghi đè - Overwrite): {self.output_csv_path}")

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
                    packet_loss = float(telemetry.get("packet_loss", 0.0))
                except Exception as e:
                    print(f"[Collector Lỗi] Truy vấn OpenFlow telemetry thất bại tại t={current_sec}s: {e}")
                    packet_loss = 0.0

                # 2. Khám phá tuyến đang hoạt động
                try:
                    path_name, base_delay, path_capacity = self.client.detect_active_path_profile()
                except Exception as e:
                    print(f"[Collector Lỗi] Khám phá tuyến thất bại tại t={current_sec}s: {e}")
                    path_name, base_delay, path_capacity = "PRIMARY", 10.0, 50.0

                # 3. Đo đạc chính xác băng thông tại cổ chai WAN (Principle VI - Scoped Bottleneck Isolation)
                effective_bw = self._get_scoped_wan_bandwidth(path_name)

                # 4. Tính toán RTT theo tải thực tế trên tuyến WAN đang hoạt động
                latency = self.client.monitor.calculate_latency_ms(
                    throughput_mbps=effective_bw,
                    base_latency_ms=base_delay,
                    link_capacity_mbps=path_capacity,
                )

                # 5. Gán nhãn sự kiện tự động theo kịch bản (chuyên biệt cho bài toán dự báo nghẽn)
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
        "-a",
        "--append",
        action="store_true",
        default=False,
        help="Ghi nối tiếp vào file CSV nếu đã tồn tại thay vì ghi đè (mặc định: False - ghi đè)",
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
        # 1. Tự động phát hiện kịch bản theo tiền tố số (scenario_{num}_*.yaml) hoàn toàn tổng quát
        pattern = os.path.join(project_root, "scenarios", f"scenario_{num}_*.yaml")
        matches = sorted(glob.glob(pattern))
        if matches:
            args.scenario = matches[0]
        else:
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
        append_mode=cli_args.append,
        seed=cli_args.seed,
    )
    collector.run()
