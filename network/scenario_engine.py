"""
================================================================================
PBL4 SDN-AI Orchestrator - Scenario Engine Module
================================================================================
Bộ não điều phối kịch bản tự động theo thời gian thực (Timeline Orchestrator):
1. Đọc và phân tích file cấu hình kịch bản YAML (scenarios/*.yaml).
2. Thiết lập Random Seed cố định để đảm bảo tính tái lập 100% giữa các thử nghiệm.
3. Khởi tạo danh sách máy chủ iPerf3 Server tại các đích đến (h_web1, h_cloud...).
4. Quản lý luồng tải nền liên tục (normal_workload) chạy ngầm với Jitter có kiểm soát.
5. Bộ lập lịch sự kiện (Timeline Event Dispatcher):
   - Kích hoạt tải đột biến giờ cao điểm (traffic_burst).
   - Ngắt/Nối liên kết cáp mạng vật lý (link_event down/up qua net.configLinkStatus).
6. Quản lý vòng đời (Clean Lifecycle): Bắt tín hiệu Ctrl+C (SIGINT/SIGTERM) để
   thu hồi toàn bộ tiến trình iPerf3 và khôi phục toàn vẹn cấu trúc mạng.
7. Hỗ trợ cả Live Mininet Mode và Dry-Run Mode (chạy thử nghiệm trên Windows/CI).
================================================================================
"""

import datetime
import json
import os
from pathlib import Path
import sys
import time
import signal
import logging
import threading
import argparse
from typing import Optional, Dict, Any, List, Tuple
from backend_ai.services.topology_service import topology_service
import yaml
from network.config import resolve_experiment_run_dir
from network.traffic_generator import TrafficGenerator, FlowRecord

logger = logging.getLogger(__name__)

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

class ScenarioEngine:
    """
    Scenario Engine điều phối kịch bản kiểm thử mạng PBL4.
    """

    def __init__(
        self,
        scenario_path: str,
        seed: Optional[int] = None,
        dry_run: bool = False,
        time_scale: float = 1.0,
        log_dir: Optional[str] = None,
    ):
        self.scenario_path = os.path.abspath(scenario_path)
        self.dry_run = dry_run
        self.time_scale = max(0.0001, float(time_scale))  # Cho phép tua nhanh khi chạy test/dry-run
        self.running = False
        self.current_second: int = 0
        self._stop_event = threading.Event()
        self._cleanup_lock = threading.Lock()
        self.modified_links: List[tuple] = []  # Lưu các liên kết bị ngắt để khôi phục khi cleanup
        self.workload_thread: Optional[threading.Thread] = None

        env_run_dir = resolve_experiment_run_dir()
        resolved_log_dir = str(log_dir).strip() if log_dir else None
        if not resolved_log_dir and env_run_dir is not None:
            resolved_log_dir = str(env_run_dir / "iperf")
        self.log_dir = resolved_log_dir

        if env_run_dir is not None:
            resolved_run_dir: Optional[Path] = env_run_dir
        elif resolved_log_dir:
            log_path_obj = Path(resolved_log_dir)
            resolved_run_dir = log_path_obj.parent if log_path_obj.name == "iperf" else log_path_obj
        else:
            resolved_run_dir = None

        self.run_dir: Optional[Path] = resolved_run_dir
        self.ping_log_path: Optional[str] = str(resolved_run_dir / "ping.log") if resolved_run_dir is not None else None
        self.link_events_path: Optional[str] = str(resolved_run_dir / "link_events.json") if resolved_run_dir is not None else None
        self.link_event_records: List[Dict[str, Any]] = []
        
        # 1. Đọc và phân tích file YAML
        self.config = self.load_scenario(self.scenario_path)
        
        # 2. Xác định Random Seed (Ưu tiên tham số truyền vào > Seed trong YAML; Fail-Fast theo Principle IV & VIII)
        effective_seed = seed if seed is not None else self.config.get("seed")
        if effective_seed is None:
            err_msg = (
                f"[Scenario Engine ERROR] Kịch bản '{self.scenario_path}' thiếu thuộc tính bắt buộc 'seed' "
                f"và không được truyền tham số '--seed'! (Principle IV & VIII nghiêm cấm fallback seed mặc định)."
            )
            logger.error(err_msg)
            raise KeyError(err_msg)
        self.seed = int(effective_seed)
        self.traffic_gen = TrafficGenerator(seed=self.seed, dry_run=self.dry_run, log_dir=self.log_dir)
        
        # 3. Trích xuất các phân đoạn cấu hình (Fail-Fast khi thiếu total_duration_sec theo Principle VIII & X)
        self.name = self.config.get("scenario_name", "unnamed_scenario")
        self.description = self.config.get("description", "")
        if "total_duration_sec" not in self.config or self.config["total_duration_sec"] is None:
            err_msg = (
                f"[Scenario Engine ERROR] Kịch bản '{self.scenario_path}' thiếu thuộc tính bắt buộc "
                f"'total_duration_sec'! (Principle VIII & X nghiêm cấm fallback thời lượng mặc định)."
            )
            logger.error(err_msg)
            raise KeyError(err_msg)
        self.total_duration = int(self.config["total_duration_sec"])
        if self.total_duration <= 0:
            err_msg = f"[Scenario Engine ERROR] 'total_duration_sec' phải > 0, nhận được: {self.total_duration}"
            logger.error(err_msg)
            raise ValueError(err_msg)
        self.servers_cfg = self.config.get("servers", [])
        self.normal_cfg = self.config.get("normal_workload", {})
        self.events_cfg = self.config.get("events", [])

        # 4. Bộ thu thập tiến trình phát tải danh định (Scenario Dispatch Stats)
        self.benchmark_stats: Dict[str, Any] = {
            "bw_history": [],  # Danh sách lưu lượng danh định theo từng giây (Mbps)
        }


    @staticmethod
    def load_scenario(path: str) -> Dict[str, Any]:
        """Đọc và validate cú pháp file YAML kịch bản."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"[LỖI] Không tìm thấy file kịch bản: {path}")
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict):
            raise ValueError(f"[LỖI] File kịch bản không hợp lệ: {path}")
        return data

    def start_servers(self, net: Any = None):
        """Khởi động toàn bộ các iPerf3 Server được khai báo trong kịch bản."""
        print(f"\n[SCENARIO ENGINE] >>> Khởi động các Server iPerf3...")
        for srv in self.servers_cfg:
            host = srv.get("host")
            ports = srv.get("ports", [srv.get("port", 5201)])
            for port in ports:
                record = self.traffic_gen.start_server(host, port, net=net)
                mode_str = "[DRY-RUN]" if self.dry_run else "[LIVE]"
                print(f"  {mode_str} Host '{host}' đang lắng nghe trên Port {port}")

    def _normal_workload_worker(self, net: Any = None):
        """
        Luồng chạy ngầm phụ trách duy trì tải nền doanh nghiệp (normal_workload)
        xuyên suốt total_duration_sec (chỉ lặp chu kỳ nếu flow khai báo repeat: true).
        """
        if not self.normal_cfg.get("enabled", False):
            return

        flows = self.normal_cfg.get("flows", [])
        if not flows:
            return

        repeating_flows = []
        for i, f in enumerate(flows):
            flow_name = f.get("name", f"normal_flow_{i}")
            if "base_rate_mbps" not in f:
                raise KeyError(
                    f"[Scenario Engine ERROR] Luồng normal_workload '{flow_name}' thiếu thuộc tính 'base_rate_mbps'! (Principle VIII & X)"
                )

            if bool(f.get("repeat", False)):
                if "interval_sec" not in f:
                    raise KeyError(
                        f"[Scenario Engine ERROR] Luồng normal_workload '{flow_name}' bật 'repeat: true' nhưng thiếu 'interval_sec'! (Principle VIII & X)"
                    )
                repeating_flows.append((i, f, flow_name))
                continue

            base_rate = float(f["base_rate_mbps"])
            jitter = float(f.get("jitter_mbps", 0.0))
            actual_rate = self.traffic_gen.compute_rate(base_rate, jitter)
            duration = int(f["duration_sec"]) if f.get("duration_sec") is not None else int(self.total_duration)
            if duration <= 0:
                raise ValueError(
                    f"[Scenario Engine ERROR] Luồng normal_workload '{flow_name}' có duration <= 0: {duration}"
                )

            self.traffic_gen.start_flow(
                src_name_or_obj=f.get("src"),
                dst_ip=f.get("dst_ip"),
                port=int(f.get("port", 5201)),
                protocol=f.get("protocol", "tcp"),
                rate_mbps=actual_rate,
                duration_sec=duration,
                flow_name=flow_name,
                net=net
            )

        if not repeating_flows:
            return

        # Nhánh lặp theo chu kỳ chỉ dùng cho các luồng khai báo repeat: true
        last_triggered: Dict[str, float] = {flow_name: 0.0 for _, _, flow_name in repeating_flows}
        last_records: Dict[str, Any] = {}

        while self.running:
            now = time.time()
            for _, f, flow_name in repeating_flows:
                raw_interval = int(f["interval_sec"])
                interval = max(5, raw_interval)
                effective_interval = max(0.1, interval * self.time_scale)

                prev_rec = last_records.get(flow_name)
                prev_proc = getattr(prev_rec, "process_handle", None) if prev_rec is not None else None
                if prev_proc is not None and prev_proc.poll() is None:
                    continue

                if now - last_triggered[flow_name] >= effective_interval:
                    last_triggered[flow_name] = now
                    base_rate = float(f["base_rate_mbps"])
                    jitter = float(f.get("jitter_mbps", 0.0))
                    actual_rate = self.traffic_gen.compute_rate(base_rate, jitter)
                    duration = min(interval, raw_interval)

                    last_records[flow_name] = self.traffic_gen.start_flow(
                        src_name_or_obj=f.get("src"),
                        dst_ip=f.get("dst_ip"),
                        port=int(f.get("port", 5201)),
                        protocol=f.get("protocol", "tcp"),
                        rate_mbps=actual_rate,
                        duration_sec=duration,
                        flow_name=flow_name,
                        net=net
                    )
            if self._stop_event.wait(timeout=0.5 * self.time_scale):
                break

    def _dispatch_events_at_time(self, current_sec: int, net: Any = None):
        """Kích hoạt các sự kiện được lên lịch tại giây current_sec."""
        for event in self.events_cfg:
            event_time = int(event.get("time_sec", -1))
            if event_time == current_sec:
                event_type = event.get("type")
                desc = event.get("description", "")
                
                print(f"\n[SỰ KIỆN t={current_sec}s] >>> {desc}")

                # 1. Sự kiện lưu lượng đột biến (Giờ cao điểm / Burst Traffic)
                if event_type == "traffic_burst":
                    src = event.get("src")
                    dst_ip = event.get("dst_ip")
                    port = int(event.get("port", 5201))
                    proto = event.get("protocol", "udp")
                    if "rate_mbps" not in event:
                        raise KeyError(f"[Scenario Engine ERROR] Sự kiện 'traffic_burst' thiếu thuộc tính 'rate_mbps'! (Principle VIII & X)")
                    if "duration_sec" not in event:
                        raise KeyError(f"[Scenario Engine ERROR] Sự kiện 'traffic_burst' thiếu thuộc tính 'duration_sec'! (Principle VIII & X)")
                    rate = float(event["rate_mbps"])
                    duration = int(event["duration_sec"])
                    
                    record = self.traffic_gen.start_flow(
                        src_name_or_obj=src,
                        dst_ip=dst_ip,
                        port=port,
                        protocol=proto,
                        rate_mbps=rate,
                        duration_sec=duration,
                        flow_name=f"burst_{src}_{current_sec}",
                        net=net
                    )
                    mode_str = "[DRY-RUN]" if self.dry_run else "[LIVE]"
                    print(f"  {mode_str} Bơm tải: {src} -> {dst_ip}:{port} ({proto.upper()}) | Tốc độ: {rate} Mbps | Thời lượng: {duration}s")

                # 2. Sự kiện ngắt / khôi phục kết nối vật lý (Fault Injection)
                elif event_type == "link_event":
                    action = event.get("action", "").lower()
                    node1 = event.get("node1")
                    node2 = event.get("node2")
                    
                    if action in ("down", "up"):
                        mode_str = "[DRY-RUN]" if self.dry_run else "[LIVE]"
                        status_str = "NGẮT (DOWN)" if action == "down" else "KHÔI PHỤC (UP)"
                        print(f"  {mode_str} [FAULT INJECTOR] Liên kết {node1} <-> {node2}: {status_str}")
                        
                        if action == "down":
                            if (node1, node2) not in self.modified_links:
                                self.modified_links.append((node1, node2))
                        elif action == "up":
                            self.modified_links = [
                                (u, v) for u, v in self.modified_links
                                if not ({u, v} == {node1, node2})
                            ]

                        injected_at = time.time()
                        applied = False
                        if not self.dry_run and net is not None:
                            try:
                                net.configLinkStatus(node1, node2, action)
                                applied = True
                            except Exception as e:
                                logger.error(f"Không thể đổi trạng thái liên kết {node1} <-> {node2} sang {action}: {e}", exc_info=True)
                                print(f"  [LỖI CẤU HÌNH] Không thể đổi trạng thái liên kết {node1} <-> {node2} sang {action}: {e}")
                        completed_at = time.time()
                        self.link_event_records.append(
                            {
                                "scenario": self.name,
                                "scenario_sec": int(current_sec),
                                "action": action,
                                "node1": str(node1),
                                "node2": str(node2),
                                "description": desc,
                                "injected_at_epoch": round(injected_at, 6),
                                "completed_at_epoch": round(completed_at, 6),
                                "iso_time": datetime.datetime.fromtimestamp(injected_at).isoformat(timespec="milliseconds"),
                                "applied": applied,
                            }
                        )
                        self._write_link_events_file()

    def _select_ping_probe_target(self) -> Optional[Tuple[str, str]]:
        """
        Chọn động cặp (src_host, dst_ip) từ chính kịch bản YAML để đo RTT ping đối chứng,
        ưu tiên luồng trung chuyển inter-switch (Principle VIII & XI).
        """
        candidates: List[Tuple[str, str]] = []
        if self.normal_cfg.get("enabled", False):
            for f in self.normal_cfg.get("flows", []):
                src = str(f.get("src") or "").strip()
                dst_ip = str(f.get("dst_ip") or "").strip()
                if src and dst_ip:
                    candidates.append((src, dst_ip))
        for ev in self.events_cfg:
            if ev.get("type") == "traffic_burst":
                src = str(ev.get("src") or "").strip()
                dst_ip = str(ev.get("dst_ip") or "").strip()
                if src and dst_ip:
                    candidates.append((src, dst_ip))

        for src, dst_ip in candidates:
            if self._is_transit_flow(src, dst_ip):
                return src, dst_ip
        return candidates[0] if candidates else None

    def _write_link_events_file(self) -> None:
        """Ghi nhận danh sách sự kiện link_event kèm timestamp thực tế xuống link_events.json."""
        if not self.link_events_path:
            return
        try:
            out_path = Path(self.link_events_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "scenario": self.name,
                "seed": self.seed,
                "total_events": len(self.link_event_records),
                "link_events": self.link_event_records,
            }
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"[Scenario Engine ERROR] Không thể ghi {self.link_events_path}: {e}", exc_info=True)

    @classmethod
    def _resolve_zone(cls, node_or_ip: Any) -> str:
        """
        Xác định phân vùng mạng (Zone) của một thiết bị hoặc địa chỉ IP.
        Tra cứu động 100% từ cấu hình có thẩm quyền metadata (SSOT) qua TopologyService,
        tuyệt đối không hardcode chuỗi IP tĩnh hay tiền tố thiết bị (Principle VIII.1 & X).
        """
        s = str(node_or_ip or "").strip()
        if not s:
            return "UNKNOWN"
        from backend_ai.services.topology_service import topology_service
        return topology_service.get_zone(s)

    @classmethod
    def _is_transit_flow(cls, src: str, dst_ip: str) -> bool:
        """
        Kiểm tra luồng có truyền qua các liên kết giữa các Switch (Inter-Switch Transit Flow) hay không.
        Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture):
        - Vận hành thuần túy trên lý thuyết đồ thị (Graph Theory).
        - Tuyệt đối không kiểm tra nhãn 'wan' hay 'zone == WAN' (hỗ trợ mọi topology Leaf-Spine, Mesh, Campus).
        - Bất kỳ luồng nào có switch nguồn khác switch đích (sw_src != sw_dst) đều là transit flow.
        """

        sw_src = topology_service._resolve_switch_for_endpoint(src)
        sw_dst = topology_service._resolve_switch_for_endpoint(dst_ip)

        if not sw_src or not sw_dst:
            # Nếu là endpoint chưa gán switch cụ thể, kiểm tra luồng liên vùng
            return cls._resolve_zone(src) != cls._resolve_zone(dst_ip)

        # Hai thiết bị thuộc cùng một switch truy cập (intra-switch) không đi qua mạng truyền dẫn giữa các switch
        return sw_src != sw_dst

    def _get_nominal_target_bandwidth_at_second(self, current_sec: int) -> float:
        """
        Tính toán tổng băng thông mục tiêu danh định (Nominal Target Load) theo kế hoạch kịch bản YAML.
        LƯU Ý (Principle I & VIII.3): Đây là mức tải kế hoạch sinh ra bởi iPerf3, KHÔNG đại diện
        cho thông lượng đo đạc thực tế của OpenFlow Switch. Lưu lượng thực tế được đo độc quyền bởi Ryu Controller.
        """
        total_bw = 0.0
        # 1. Tải nền (chỉ tính các luồng trung chuyển inter-switch transit flows)
        if self.normal_cfg.get("enabled", False):
            for f in self.normal_cfg.get("flows", []):
                if self._is_transit_flow(f.get("src", ""), f.get("dst_ip", "")):
                    if "base_rate_mbps" not in f:
                        raise KeyError(f"[Scenario Engine ERROR] Luồng normal_workload thiếu 'base_rate_mbps'! (Principle VIII & X)")
                    total_bw += float(f["base_rate_mbps"])

        # 2. Các sự kiện burst trung chuyển inter-switch transit đang diễn ra tại giây current_sec
        for ev in self.events_cfg:
            if ev.get("type") == "traffic_burst":
                if self._is_transit_flow(ev.get("src", ""), ev.get("dst_ip", "")):
                    start_t = int(ev.get("time_sec", -1))
                    if "duration_sec" not in ev:
                        raise KeyError(f"[Scenario Engine ERROR] Sự kiện 'traffic_burst' thiếu 'duration_sec'! (Principle VIII & X)")
                    duration = int(ev["duration_sec"])
                    if start_t <= current_sec < (start_t + duration):
                        if "rate_mbps" not in ev:
                            raise KeyError(f"[Scenario Engine ERROR] Sự kiện 'traffic_burst' thiếu 'rate_mbps'! (Principle VIII & X)")
                        total_bw += float(ev["rate_mbps"])

        return round(total_bw, 2)

    def _get_active_flows_at_second(self, current_sec: int) -> List[Dict[str, Any]]:
        """Trả về danh sách tất cả các luồng đang thực sự hoạt động trong kịch bản tại giây current_sec."""
        active_flows = []
        if self.normal_cfg.get("enabled", False):
            for f in self.normal_cfg.get("flows", []):
                src = f.get("src", "")
                dst_ip = f.get("dst_ip", "")
                if "base_rate_mbps" not in f:
                    raise KeyError(f"[Scenario Engine ERROR] Luồng normal_workload thiếu 'base_rate_mbps'! (Principle VIII & X)")
                active_flows.append({
                    "source": src,
                    "dst_ip": dst_ip,
                    "rate_mbps": float(f["base_rate_mbps"])
                })
        for ev in self.events_cfg:
            if ev.get("type") == "traffic_burst":
                src = ev.get("src", "")
                dst_ip = ev.get("dst_ip", "")
                start_t = int(ev.get("time_sec", -1))
                if "duration_sec" not in ev:
                    raise KeyError(f"[Scenario Engine ERROR] Sự kiện 'traffic_burst' thiếu 'duration_sec'! (Principle VIII & X)")
                duration = int(ev["duration_sec"])
                if start_t <= current_sec < (start_t + duration):
                    if "rate_mbps" not in ev:
                        raise KeyError(f"[Scenario Engine ERROR] Sự kiện 'traffic_burst' thiếu 'rate_mbps'! (Principle VIII & X)")
                    active_flows.append({
                        "source": src,
                        "dst_ip": dst_ip,
                        "rate_mbps": float(ev["rate_mbps"])
                    })
        return active_flows

    def _record_benchmark_tick(self, current_sec: int):
        """Ghi nhận mức tải danh định tại mỗi giây theo tiến trình kịch bản phát tải."""
        bw = self._get_nominal_target_bandwidth_at_second(current_sec)
        self.benchmark_stats["bw_history"].append(bw)

    def print_benchmark_report(self):
        """
        Xuất báo cáo kế hoạch điều phối kịch bản thực nghiệm (Scenario Dispatch Summary).
        Tuân thủ Nguyên tắc I & VII: ScenarioEngine chỉ báo cáo tiến trình sinh tải;
        mọi chỉ số chất lượng mạng (RTT, Loss, Throughput) do Ryu SDN Controller đo lường thực tế.
        """
        print("\n" + "=" * 80)
        print(" P B L 4   S C E N A R I O   E X E C U T I O N   S U M M A R Y")
        print(" (Phân tách vai trò theo Nguyên tắc I - Ground Truth đo lường thuộc về Ryu Controller)")
        print("=" * 80)
        print(f" 1. Kịch bản thực thi                   : {self.name} ({self.total_duration}s)")
        print(f" 2. Tổng số sự kiện phát tải (Events)  : {len(self.events_cfg)} sự kiện")
        print(f" 3. Sự cố vật lý mô phỏng (Link Events): {len(self.modified_links)} liên kết đã tác động")
        peak_bw = max(self.benchmark_stats['bw_history']) if self.benchmark_stats['bw_history'] else 0.0
        print(f" 4. Mức tải danh định đỉnh điểm         : {peak_bw:.1f} Mbps")
        print("-" * 80)
        print(" [*] Lưu ý: Dữ liệu đo đạc thực nghiệm (RTT, Packet Loss, Port Bandwidth)")
        print("     được lưu trữ và phân tích độc quyền bởi Ryu SDN Controller qua OpenFlow Telemetry.")
        print("=" * 80)


    def run(self, net: Any = None, register_signals: bool = True):
        """
        Khởi chạy kịch bản hoàn chỉnh từ t=0 đến t=total_duration.
        Hỗ trợ ngắt an toàn và dọn dẹp khi người dùng bấm Ctrl+C hoặc qua HTTP Stop.
        """
        print("=" * 80)
        print(f" P B L 4   S C E N A R I O   E N G I N E")
        print("=" * 80)
        print(f"Kịch bản        : {self.name}")
        print(f"Mô tả           : {self.description}")
        print(f"Random Seed     : {self.seed} (Cố định để tái lập thí nghiệm)")
        print(f"Tổng thời lượng : {self.total_duration} giây")
        print(f"Chế độ thực thi : {'DRY-RUN (Mô phỏng/Kiểm thử)' if self.dry_run else 'LIVE MININET'}")
        if self.log_dir:
            print(f"Ghi log iPerf3  : {self.log_dir}")
        if self.ping_log_path:
            print(f"Ghi log Ping    : {self.ping_log_path}")
        if self.link_events_path:
            print(f"Ghi Link Events : {self.link_events_path}")
        if self.time_scale != 1.0:
            print(f"Tốc độ thời gian: x{1.0 / self.time_scale:.1f} (Tua nhanh)")
        print("=" * 80)

        self.current_second = 0
        self.link_event_records = []
        self._stop_event.clear()
        self.running = True
        if self.link_events_path and not self.dry_run:
            self._write_link_events_file()

        # Đăng ký Signal Handler khi chạy trực tiếp từ main thread CLI
        if register_signals:
            def handle_signal(sig, frame):
                print("\n[SCENARIO ENGINE] Nhận tín hiệu ngắt (Ctrl+C). Đang dọn dẹp hệ thống...")
                self.cleanup(net=net)
                sys.exit(0)

            try:
                signal.signal(signal.SIGINT, handle_signal)
                signal.signal(signal.SIGTERM, handle_signal)
            except Exception as e:
                logger.warning(f"Không thể gán bộ xử lý tín hiệu OS: {e}", exc_info=True)
                print(f"  [CẢNH BÁO] Không thể gán bộ xử lý tín hiệu OS: {e}")

        try:
            # 1. Bật máy chủ Server iPerf3
            self.start_servers(net=net)

            # 1b. Khởi chạy luồng ping nền đối chứng RTT nếu RECORD_RUN đang bật
            if self.ping_log_path:
                ping_target = self._select_ping_probe_target()
                if ping_target is not None:
                    ping_src, ping_dst = ping_target
                    self.traffic_gen.start_ping(
                        src_name_or_obj=ping_src,
                        dst_ip=ping_dst,
                        interval_sec=0.5,
                        ping_log_path=self.ping_log_path,
                        net=net,
                    )
                    mode_str = "[DRY-RUN]" if self.dry_run else "[LIVE]"
                    print(f"  {mode_str} Bật Ping RTT đối chứng: {ping_src} -> {ping_dst} (0.5s)")
                else:
                    logger.info("[Scenario Engine] Không tìm thấy cặp flow nào trong kịch bản để chạy ping đối chứng.")

            # 2. Khởi chạy luồng duy trì tải nền
            if self.normal_cfg.get("enabled", False):
                print(f"[SCENARIO ENGINE] >>> Kích hoạt luồng tải nền (normal_workload)...")
                self.workload_thread = threading.Thread(
                    target=self._normal_workload_worker,
                    args=(net,),
                    daemon=True
                )
                self.workload_thread.start()

            print(f"\n[SCENARIO ENGINE] >>> BẮT ĐẦU ĐỒNG HỒ KỊCH BẢN (0s -> {self.total_duration}s)...")

            # 3. Vòng lặp đồng hồ thời gian (Timeline Loop)
            for t in range(self.total_duration + 1):
                if not self.running or self._stop_event.is_set():
                    break

                self.current_second = t

                # Kích hoạt sự kiện tại giây t
                self._dispatch_events_at_time(t, net=net)

                # Thu thập chỉ số benchmark định lượng tại giây t (Principle VII)
                self._record_benchmark_tick(t)

                # In log tiến độ định kỳ mỗi 10 giây
                if t % 10 == 0 and t > 0:
                    pct = int((t / self.total_duration) * 100)
                    print(f"  [ĐỒNG HỒ] t = {t:3d}s / {self.total_duration}s ({pct}%) đang tiến hành...")

                if self._stop_event.wait(timeout=1.0 * self.time_scale):
                    break

            if self.running and not self._stop_event.is_set():
                print(f"\n[SCENARIO ENGINE] >>> Kịch bản đã hoàn thành trọn vẹn {self.total_duration} giây.")
                # Xuất báo cáo benchmark định lượng (Principle VII)
                self.print_benchmark_report()

        finally:
            self.cleanup(net=net)

    def cleanup(self, net: Any = None):
        """
        Dọn dẹp sạch sẽ toàn bộ môi trường:
        - Dừng luồng tải nền.
        - Thu hồi toàn bộ tiến trình iPerf3 (stop_all).
        - Khôi phục mọi liên kết bị ngắt về trạng thái 'up'.
        """
        with self._cleanup_lock:
            self.running = False
            self._stop_event.set()
            if not self.modified_links and not self.traffic_gen.active_flows and not self.traffic_gen.active_servers:
                return

            print("\n[SCENARIO ENGINE] >>> DỌN DẸP HỆ THỐNG (CLEAN LIFECYCLE)...")

            # 1. Khôi phục các đường truyền bị ngắt
            if self.modified_links:
                print("  Khôi phục các liên kết mạng về trạng thái UP:")
                for node1, node2 in self.modified_links:
                    print(f"    -> Đưa liên kết {node1} <-> {node2} về trạng thái UP")
                    if not self.dry_run and net is not None:
                        try:
                            net.configLinkStatus(node1, node2, "up")
                        except Exception as e:
                            logger.error(f"Không thể khôi phục liên kết {node1} <-> {node2}: {e}", exc_info=True)
                            print(f"  [LỖI NGHIÊM TRỌNG] Không thể khôi phục liên kết {node1} <-> {node2}: {e}")
                self.modified_links.clear()

            # 2. Dừng toàn bộ tiến trình iPerf3
            self.traffic_gen.stop_all(net=net)

            print("  Đã dọn dẹp sạch sẽ toàn bộ tiến trình lưu lượng. Hệ sinh thái sẵn sàng cho bài test mới.\n")


# ==============================================================================
# HÀM CHẠY TRỰC TIẾP TỪ DÒNG LỆNH (CLI ENTRYPOINT)
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="PBL4 Scenario Engine - Trình điều phối kịch bản thực nghiệm SDN-AI"
    )
    parser.add_argument(
        "-c", "--scenario",
        type=str,
        default="scenarios/scenario_5_ai_rerouting_benchmark.yaml",
        help="Đường dẫn tới file kịch bản YAML (mặc định: scenario_5_ai_rerouting_benchmark.yaml)"
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Ghi đè Random Seed (mặc định lấy từ file YAML)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chạy ở chế độ Dry-Run (mô phỏng in timeline không cần Mininet thực tế)"
    )
    parser.add_argument(
        "--time-scale",
        type=float,
        default=1.0,
        help="Tỷ lệ thời gian (ví dụ: 0.1 để tua nhanh gấp 10 lần trong dry-run test)"
    )
    parser.add_argument(
        "--log-dir",
        type=str,
        default=None,
        help="Thư mục lưu output iPerf3 từng flow (hoặc đặt biến môi trường RECORD_RUN)"
    )

    args = parser.parse_args()

    # Kiểm tra đường dẫn tương đối hoặc tuyệt đối
    scenario_path = args.scenario
    if not os.path.isabs(scenario_path):
        scenario_path = os.path.join(parent_dir, scenario_path)

    engine = ScenarioEngine(
        scenario_path=scenario_path,
        seed=args.seed,
        dry_run=args.dry_run,
        time_scale=args.time_scale,
        log_dir=args.log_dir,
    )
    engine.run()


if __name__ == "__main__":
    main()
