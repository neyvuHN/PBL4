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

import os
import sys
import time
import signal
import threading
import argparse
from typing import Optional, Dict, Any, List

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

import yaml
from urllib.parse import urlparse
from network.traffic_generator import TrafficGenerator, FlowRecord
from network.config import (
    SURGE_THRESHOLD_UTILIZATION,
    BACKEND_URL,
    HOST_ZONE_MAP,
    SUBNET_ZONE_MAP,
)



class ScenarioEngine:
    """
    Scenario Engine điều phối kịch bản kiểm thử mạng PBL4.
    """

    def __init__(
        self,
        scenario_path: str,
        seed: Optional[int] = None,
        dry_run: bool = False,
        time_scale: float = 1.0
    ):
        self.scenario_path = os.path.abspath(scenario_path)
        self.dry_run = dry_run
        self.time_scale = max(0.0001, float(time_scale))  # Cho phép tua nhanh khi chạy test/dry-run
        self.running = False
        self.modified_links: List[tuple] = []  # Lưu các liên kết bị ngắt để khôi phục khi cleanup
        self.workload_thread: Optional[threading.Thread] = None
        
        # 1. Đọc và phân tích file YAML
        self.config = self.load_scenario(self.scenario_path)
        
        # 2. Xác định Random Seed (Ưu tiên tham số truyền vào > Seed trong YAML > 42)
        effective_seed = seed if seed is not None else self.config.get("seed", 42)
        self.seed = effective_seed
        self.traffic_gen = TrafficGenerator(seed=self.seed, dry_run=self.dry_run)
        
        # 3. Trích xuất các phân đoạn cấu hình
        self.name = self.config.get("scenario_name", "unnamed_scenario")
        self.description = self.config.get("description", "")
        self.total_duration = int(self.config.get("total_duration_sec", 60))
        self.servers_cfg = self.config.get("servers", [])
        self.normal_cfg = self.config.get("normal_workload", {})
        self.events_cfg = self.config.get("events", [])
        
        # 4. Trạng thái kết nối Backend AI để đồng bộ Web UI
        self.backend_available: bool = False
        self.last_backend_check: float = 0.0

        # 5. Bộ thu thập chỉ số kiểm chuẩn định lượng (Quantitative Benchmarking - Principle VII)
        self.benchmark_stats: Dict[str, Any] = {
            "path_history": [],            # Danh sách (second, active_path)
            "bw_history": [],              # Danh sách lưu lượng theo từng giây (Mbps)
            "latency_history": [],         # Danh sách độ trễ RTT theo từng giây (ms)
            "loss_history": [],            # Danh sách tỷ lệ mất gói theo từng giây (%)
            "congested_seconds": 0,        # Tổng thời lượng nghẽn (>= 85% tải)
            "path_switches": 0,            # Tổng số lần chuyển đổi tuyến đường
            "reroute_reaction_sec": None,  # Thời gian phản ứng bẻ tuyến từ lúc bắt đầu nghẽn
            "first_congestion_sec": None,  # Mốc giây đầu tiên phát hiện nghẽn
        }

        # 6. Khám phá đồ thị và các tuyến trung chuyển động (Principle XI - Topology-Agnostic)
        self.available_paths: List[Dict[str, Any]] = []
        self.default_path_id: str = ""
        self.paths_dict: Dict[str, Dict[str, Any]] = {}
        try:
            from backend_ai.services.topology_service import TopologyService
            self.topo_service = TopologyService()
            transit_disc = self.topo_service.discover_transit_paths()
            self.available_paths = transit_disc.get("sorted_paths", [])
            self.default_path_id = str(transit_disc.get("default_path_id", ""))
            self.paths_dict = transit_disc.get("paths", {})
        except Exception as e:
            print(f"[Scenario Engine Warning] Không thể nạp TopologyService: {e}")
            self.topo_service = None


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
        lặp đi lặp lại theo từng chu kỳ interval_sec.
        """
        if not self.normal_cfg.get("enabled", False):
            return

        flows = self.normal_cfg.get("flows", [])
        if not flows:
            return

        # Lưu mốc thời gian lần cuối mỗi luồng được kích hoạt
        last_triggered: Dict[str, float] = {f.get("name", str(i)): 0.0 for i, f in enumerate(flows)}

        while self.running:
            now = time.time()
            for i, f in enumerate(flows):
                flow_name = f.get("name", f"normal_flow_{i}")
                interval = max(5, int(f.get("interval_sec", 30)))
                effective_interval = max(0.1, interval * self.time_scale)
                
                # Nếu đã đến chu kỳ phát luồng mới (đồng bộ theo time_scale - Principle V)
                if now - last_triggered[flow_name] >= effective_interval:
                    last_triggered[flow_name] = now
                    base_rate = float(f.get("base_rate_mbps", 10.0))
                    jitter = float(f.get("jitter_mbps", 0.0))
                    actual_rate = self.traffic_gen.compute_rate(base_rate, jitter)
                    duration = min(interval, int(f.get("interval_sec", 30)))
                    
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
            time.sleep(1.0 * self.time_scale)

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
                    rate = float(event.get("rate_mbps", 50.0))
                    duration = int(event.get("duration_sec", 30))
                    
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
                        
                        if not self.dry_run and net is not None:
                            try:
                                net.configLinkStatus(node1, node2, action)
                            except Exception as e:
                                print(f"  [LỖI CẤU HÌNH] Không thể đổi trạng thái liên kết {node1} <-> {node2} sang {action}: {e}")

    @classmethod
    def _resolve_zone(cls, node_or_ip: Any) -> str:
        """
        Xác định phân vùng mạng (Zone) của một thiết bị hoặc địa chỉ IP.
        Tra cứu động 100% từ cấu hình có thẩm quyền HOST_ZONE_MAP và SUBNET_ZONE_MAP (network/config.py),
        tuyệt đối không hardcode chuỗi IP tĩnh hay tiền tố thiết bị (Principle VIII.1).
        """
        s = str(node_or_ip or "").strip()
        if not s:
            return "UNKNOWN"

        # 1. Tra cứu trực tiếp chính xác
        if s in HOST_ZONE_MAP:
            return HOST_ZONE_MAP[s]

        # 2. Tra cứu không phân biệt hoa/thường
        s_lower = s.lower()
        for key, zone in HOST_ZONE_MAP.items():
            if key.lower() == s_lower:
                return zone

        # 3. Tra cứu theo dải Subnet chuẩn hóa từ network/config.py
        for subnet_prefix, zone in SUBNET_ZONE_MAP.items():
            if subnet_prefix in s:
                return zone

        return "UNKNOWN"

    @classmethod
    def _is_wan_flow(cls, src: str, dst_ip: str) -> bool:
        """
        Kiểm tra luồng có đi qua nút thắt đường truyền WAN hay không:
        Luồng đi qua WAN khi và chỉ khi có một đầu là Chi nhánh (Site A hoặc Site B)
        và đầu còn lại nằm ở phân vùng khác (Data Center, HQ, DMZ, hoặc Chi nhánh đối diện).
        Các luồng nội bộ cùng phân vùng (LAN nội bộ Site A, Site B hoặc East-West DC) không đi qua WAN.
        """
        src_zone = cls._resolve_zone(src)
        dst_zone = cls._resolve_zone(dst_ip)

        branch_zones = {"REMOTE_A", "REMOTE_B"}

        # 1. Xuất phát từ Chi nhánh và đi ra ngoài (đến DC, HQ, DMZ, hoặc Chi nhánh đối diện)
        if src_zone in branch_zones and dst_zone != src_zone:
            return True

        # 2. Xuất phát từ ngoài gửi về Chi nhánh (chiều tải về Downstream)
        if dst_zone in branch_zones and src_zone != dst_zone:
            return True

        return False

    def _calculate_active_bandwidth_at_second(self, current_sec: int) -> float:
        """Tính toán tổng băng thông danh định của các luồng đi qua WAN tại giây current_sec."""
        total_bw = 0.0
        # 1. Tải nền (chỉ tính các luồng đi qua WAN)
        if self.normal_cfg.get("enabled", False):
            for f in self.normal_cfg.get("flows", []):
                if self._is_wan_flow(f.get("src", ""), f.get("dst_ip", "")):
                    total_bw += float(f.get("base_rate_mbps", 10.0))

        # 2. Các sự kiện burst đi qua WAN đang diễn ra tại giây current_sec
        for ev in self.events_cfg:
            if ev.get("type") == "traffic_burst":
                if self._is_wan_flow(ev.get("src", ""), ev.get("dst_ip", "")):
                    start_t = int(ev.get("time_sec", -1))
                    duration = int(ev.get("duration_sec", 30))
                    if start_t <= current_sec < (start_t + duration):
                        total_bw += float(ev.get("rate_mbps", 50.0))

        return round(total_bw, 2)

    def _get_active_flows_at_second(self, current_sec: int) -> List[Dict[str, Any]]:
        """Trả về danh sách tất cả các luồng đang thực sự hoạt động trong kịch bản tại giây current_sec."""
        active_flows = []
        if self.normal_cfg.get("enabled", False):
            for f in self.normal_cfg.get("flows", []):
                src = f.get("src", "")
                dst_ip = f.get("dst_ip", "")
                active_flows.append({
                    "source": src,
                    "dst_ip": dst_ip,
                    "rate_mbps": float(f.get("base_rate_mbps", 10.0))
                })
        for ev in self.events_cfg:
            if ev.get("type") == "traffic_burst":
                src = ev.get("src", "")
                dst_ip = ev.get("dst_ip", "")
                start_t = int(ev.get("time_sec", -1))
                duration = int(ev.get("duration_sec", 30))
                if start_t <= current_sec < (start_t + duration):
                    active_flows.append({
                        "source": src,
                        "dst_ip": dst_ip,
                        "rate_mbps": float(ev.get("rate_mbps", 50.0))
                    })
        return active_flows

    def _determine_active_path(self, current_bw: float) -> str:
        """
        Xác định tuyến đường hoạt động động (path_id) trên đồ thị:
        Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture):
        1. Tuyến mặc định (default_path_id) được tính toán tự động qua Dijkstra OSPF.
        2. Nếu một tuyến bị đứt cáp vật lý (modified_links chứa switch hoặc link của tuyến đó),
           loại bỏ tuyến đó khỏi danh sách khả dụng và chuyển sang tuyến thay thế tốt nhất tiếp theo.
        3. Nếu lưu lượng trên tuyến hiện tại vượt ngưỡng quá tải (capacity * SURGE_THRESHOLD_UTILIZATION),
           tự động chọn tuyến thay thế có cost nhỏ nhất và còn khả dụng trong sorted_paths.
        """
        if not self.available_paths or not self.paths_dict:
            return "IDLE" if current_bw <= 0 else "UNKNOWN"

        # Lọc danh sách các tuyến còn sống (không bị ảnh hưởng bởi modified_links)
        surviving_paths = []
        for p in self.available_paths:
            p_id = str(p.get("path_id", ""))
            is_cut = False
            for u, v in self.modified_links:
                u_str, v_str = str(u).lstrip("s"), str(v).lstrip("s")
                if u_str == p_id or v_str == p_id:
                    is_cut = True
                    break
            if not is_cut:
                surviving_paths.append(p)

        if not surviving_paths:
            return "DISCONNECTED"

        # Tuyến mặc định tối ưu theo Dijkstra OSPF (tuyến đầu tiên trong sorted_paths còn sống)
        default_candidate = next(
            (p for p in surviving_paths if str(p.get("path_id", "")) == self.default_path_id),
            surviving_paths[0]
        )
        if "capacity_mbps" not in default_candidate:
            raise KeyError(
                f"[Scenario Engine ERROR] Tuyến '{default_candidate.get('path_id')}' thiếu thuộc tính 'capacity_mbps'! "
                f"Fail-fast theo Principle VIII & X."
            )
        default_cap = float(default_candidate["capacity_mbps"])
        default_threshold = default_cap * SURGE_THRESHOLD_UTILIZATION

        # Nếu tuyến mặc định không bị nghẽn: đi trên tuyến mặc định
        if current_bw < default_threshold:
            return str(default_candidate.get("path_id", ""))

        # Nếu tuyến mặc định bị nghẽn: chọn tuyến thay thế tốt nhất còn sống
        alternatives = [
            p for p in surviving_paths
            if str(p.get("path_id", "")) != str(default_candidate.get("path_id", ""))
        ]
        if alternatives:
            best_alt = alternatives[0]
            return str(best_alt.get("path_id", ""))

        return str(default_candidate.get("path_id", ""))

    def _sync_telemetry_to_backend(self, current_sec: int, active_path: Optional[str] = None):
        """
        Gửi telemetry sang Backend AI (nếu đang chạy) để đồng bộ hiển thị lên Web UI Dashboard.
        LƯU Ý: Hàm này CHỈ được gọi khi self.dry_run=True (Mô phỏng/Kiểm thử).
        Khi chạy LIVE Mininet, telemetry phải do Ryu SDN Controller thật đo lường (Principle I & VIII.3).
        """
        now = time.time()
        # Định kỳ 3 giây kiểm tra nhanh cổng backend có mở không trước khi gửi
        if now - self.last_backend_check > 3.0:
            is_first_check = (self.last_backend_check == 0.0)
            self.last_backend_check = now
            was_available = self.backend_available
            parsed_url = urlparse(BACKEND_URL)
            backend_host = parsed_url.hostname or "127.0.0.1"
            backend_port = parsed_url.port or 8000
            try:
                import socket
                with socket.create_connection((backend_host, backend_port), timeout=0.03):
                    self.backend_available = True
                    if not was_available:
                        print(f"[Scenario Engine] Đã kết nối thành công tới Backend AI ({backend_host}:{backend_port}). Bắt đầu đồng bộ telemetry.")
            except Exception as e:
                self.backend_available = False
                if was_available:
                    print(f"[Scenario Engine Cảnh báo] Mất kết nối tới Backend AI ({backend_host}:{backend_port}): {e}. Tạm dừng gửi telemetry.")
                elif is_first_check:
                    print(f"[Scenario Engine Info] Backend AI ({backend_host}:{backend_port}) hiện chưa hoạt động ({e}). Bỏ qua đồng bộ telemetry.")

        if not self.backend_available:
            return

        current_bw = self._calculate_active_bandwidth_at_second(current_sec)
        active_flows = self._get_active_flows_at_second(current_sec)

        # Xác định tuyến đường động nếu chưa chỉ định rõ
        if not active_path:
            active_path_id = self._determine_active_path(current_bw)
        elif active_path in ("PRIMARY", "DEFAULT"):
            active_path_id = self.default_path_id
        elif active_path == "BACKUP":
            # WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_BACKUP_PATH_ALIAS]
            alts = [str(p["path_id"]) for p in self.available_paths if str(p.get("path_id")) != self.default_path_id]
            active_path_id = alts[0] if alts else self.default_path_id
        else:
            active_path_id = str(active_path)

        # 1. Xác định dung lượng (capacity) và độ trễ vật lý danh định (base latency) theo tuyến đang chạy
        default_info = self.paths_dict.get(self.default_path_id)
        if not default_info or "capacity_mbps" not in default_info:
            raise KeyError(
                f"[Scenario Engine ERROR] Không tìm thấy dung lượng của tuyến mặc định '{self.default_path_id}'! "
                f"Cấm fallback hardcode dung lượng theo Principle VIII & X."
            )
        path_info = self.paths_dict.get(active_path_id, default_info)
        if "capacity_mbps" not in path_info:
            raise KeyError(
                f"[Scenario Engine ERROR] Tuyến '{active_path_id}' thiếu thuộc tính 'capacity_mbps' trong metadata! "
                f"Fail-fast theo Principle X."
            )
        path_capacity = float(path_info["capacity_mbps"])
        base_latency = float(path_info.get("base_delay_ms", 0.0))

        # 2. Kiểm tra trạng thái nghẽn theo ngưỡng động của tuyến đó
        congestion_threshold_mbps = path_capacity * SURGE_THRESHOLD_UTILIZATION
        is_congested = current_bw >= congestion_threshold_mbps

        # 3. Tính độ trễ RTT theo mô hình hàng đợi M/M/1 (tăng phi tuyến khi lưu lượng tiệm cận dung lượng)
        if current_bw <= 0:
            latency = base_latency
        else:
            utilization = min(0.98, current_bw / max(0.1, path_capacity))
            queueing_delay = (utilization / max(0.02, 1.0 - utilization)) * 2.0  # ms
            latency = round(base_latency + queueing_delay, 1)

        # 4. Tính tỷ lệ mất gói (Packet Loss %) động dựa trên dung lượng tuyến đang đi
        loss = round(((current_bw - path_capacity) / current_bw) * 100.0, 2) if current_bw > path_capacity else 0.0

        down_links = [[u, v] for u, v in self.modified_links]

        # WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_UI_COMPAT]
        is_default_path = (active_path_id == self.default_path_id)
        legacy_active_path = "IDLE" if active_path_id == "IDLE" else ("PRIMARY" if is_default_path else "BACKUP")
        routing_state = "IDLE" if active_path_id == "IDLE" else ("DEFAULT" if is_default_path else "STEERED")

        try:
            import urllib.request
            import json
            payload = json.dumps({
                "bandwidth_mbps": current_bw,
                "latency_ms": latency,
                "packet_loss": loss,
                "active_path_id": active_path_id,
                "routing_state": routing_state,
                "active_path": legacy_active_path,
                "active_flows": active_flows,
                "down_links": down_links
            }).encode('utf-8')
            req = urllib.request.Request(
                f"{BACKEND_URL}/api/network/telemetry",
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=0.15):
                pass
        except Exception as e:
            if self.backend_available:
                print(f"  [CẢNH BÁO TELEMETRY] Không thể gửi dữ liệu đo lường đến Backend AI ({BACKEND_URL}): {e}")

    def _record_benchmark_tick(self, current_sec: int):
        """Ghi nhận chỉ số định lượng tại mỗi giây phục vụ xuất báo cáo Benchmark (Principle VII)."""
        bw = self._calculate_active_bandwidth_at_second(current_sec)
        active_path_id = self._determine_active_path(bw)

        # 1. Phát hiện chuyển tuyến (Route Flapping check)
        if self.benchmark_stats["path_history"]:
            prev_path = self.benchmark_stats["path_history"][-1][1]
            if active_path_id != prev_path:
                self.benchmark_stats["path_switches"] += 1
                if (self.benchmark_stats["first_congestion_sec"] is not None and
                        self.benchmark_stats["reroute_reaction_sec"] is None):
                    self.benchmark_stats["reroute_reaction_sec"] = current_sec - self.benchmark_stats["first_congestion_sec"]

        self.benchmark_stats["path_history"].append((current_sec, active_path_id))
        self.benchmark_stats["bw_history"].append(bw)

        # 2. Kiểm tra nghẽn mạng (>= 85% dung lượng tuyến mặc định)
        default_path_info = self.paths_dict.get(self.default_path_id)
        if not default_path_info or "capacity_mbps" not in default_path_info:
            raise KeyError(
                f"[Scenario Engine ERROR] Tuyến mặc định '{self.default_path_id}' thiếu thuộc tính 'capacity_mbps'! "
                f"Fail-fast theo Principle VIII & X."
            )
        default_capacity = float(default_path_info["capacity_mbps"])
        primary_threshold = default_capacity * SURGE_THRESHOLD_UTILIZATION
        if bw >= primary_threshold:
            self.benchmark_stats["congested_seconds"] += 1
            if self.benchmark_stats["first_congestion_sec"] is None:
                self.benchmark_stats["first_congestion_sec"] = current_sec

        # 3. Tính độ trễ và mất gói để theo dõi phân phối theo profile tuyến động
        path_info = self.paths_dict.get(active_path_id, default_path_info)
        if "capacity_mbps" not in path_info:
            raise KeyError(
                f"[Scenario Engine ERROR] Tuyến '{active_path_id}' thiếu thuộc tính 'capacity_mbps'! "
                f"Fail-fast theo Principle X."
            )
        path_capacity = float(path_info["capacity_mbps"])
        base_latency = float(path_info.get("base_delay_ms", 0.0))

        if bw <= 0:
            lat = base_latency
        else:
            utilization = min(0.98, bw / max(0.1, path_capacity))
            lat = round(base_latency + (utilization / max(0.02, 1.0 - utilization)) * 2.0, 1)

        loss = round(((bw - path_capacity) / bw) * 100.0, 2) if bw > path_capacity else 0.0

        self.benchmark_stats["latency_history"].append(lat)
        self.benchmark_stats["loss_history"].append(loss)

    def print_benchmark_report(self):
        """
        Xuất báo cáo định lượng hiệu năng điều phối mạng (Quantitative Benchmarking)
        tuân thủ nghiêm ngặt Nguyên tắc VII trong Hiến pháp PBL4.
        """
        latencies = self.benchmark_stats["latency_history"]
        losses = self.benchmark_stats["loss_history"]

        avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
        sorted_lat = sorted(latencies)
        p95_idx = int(len(sorted_lat) * 0.95)
        p95_latency = sorted_lat[min(p95_idx, len(sorted_lat) - 1)] if sorted_lat else 0.0

        avg_loss = round(sum(losses) / len(losses), 2) if losses else 0.0
        max_loss = max(losses) if losses else 0.0

        reaction_str = (
            f"{self.benchmark_stats['reroute_reaction_sec']}s"
            if self.benchmark_stats['reroute_reaction_sec'] is not None
            else "N/A (Chưa bẻ tuyến)"
        )

        print("\n" + "=" * 80)
        print(" P B L 4   B E N C H M A R K   Q U A N T I T A T I V E   R E P O R T")
        print(" (Tuân thủ Nguyên tắc VII - Quantitative Benchmarking & Clean Lifecycle)")
        print("=" * 80)
        print(f" 1. Thời gian phản ứng bẻ tuyến (Reroute Reaction Time) : {reaction_str}")
        print(f" 2. Tổng số lần chuyển tuyến (Path Switches / Flapping)   : {self.benchmark_stats['path_switches']} lần")
        print(f" 3. Thời lượng nghẽn mạng (Congestion Duration >= 85%)   : {self.benchmark_stats['congested_seconds']}s / {self.total_duration}s")
        print(f" 4. Độ trễ gói tin (Latency):")
        print(f"    - Độ trễ trung bình (Average Latency)                 : {avg_latency:.2f} ms")
        print(f"    - Độ trễ phân vị 95 (P95 Latency)                     : {p95_latency:.2f} ms")
        print(f" 5. Tỷ lệ mất gói tin (Packet Loss Rate):")
        print(f"    - Tỷ lệ mất gói trung bình                            : {avg_loss:.2f}%")
        print(f"    - Tỷ lệ mất gói đỉnh điểm (Peak Loss)                 : {max_loss:.2f}%")
        print("=" * 80)


    def run(self, net: Any = None):
        """
        Khởi chạy kịch bản hoàn chỉnh từ t=0 đến t=total_duration.
        Hỗ trợ ngắt an toàn và dọn dẹp khi người dùng bấm Ctrl+C.
        """
        print("=" * 80)
        print(f" P B L 4   S C E N A R I O   E N G I N E")
        print("=" * 80)
        print(f"Kịch bản        : {self.name}")
        print(f"Mô tả           : {self.description}")
        print(f"Random Seed     : {self.seed} (Cố định để tái lập thí nghiệm)")
        print(f"Tổng thời lượng : {self.total_duration} giây")
        print(f"Chế độ thực thi : {'DRY-RUN (Mô phỏng/Kiểm thử)' if self.dry_run else 'LIVE MININET'}")
        if self.time_scale != 1.0:
            print(f"Tốc độ thời gian: x{1.0 / self.time_scale:.1f} (Tua nhanh)")
        print("=" * 80)

        self.running = True

        # Đăng ký Signal Handler để dọn dẹp khi nhận Ctrl+C
        def handle_signal(sig, frame):
            print("\n[SCENARIO ENGINE] Nhận tín hiệu ngắt (Ctrl+C). Đang dọn dẹp hệ thống...")
            self.cleanup(net=net)
            sys.exit(0)

        try:
            signal.signal(signal.SIGINT, handle_signal)
            signal.signal(signal.SIGTERM, handle_signal)
        except Exception as e:
            print(f"  [CẢNH BÁO] Không thể gán bộ xử lý tín hiệu OS: {e}")

        try:
            # 1. Bật máy chủ Server iPerf3
            self.start_servers(net=net)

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
                if not self.running:
                    break

                # Kích hoạt sự kiện tại giây t
                self._dispatch_events_at_time(t, net=net)

                # Thu thập chỉ số benchmark định lượng tại giây t (Principle VII)
                self._record_benchmark_tick(t)

                # Principle I & VIII.3: CHỈ đồng bộ telemetry giả lập khi ở chế độ DRY-RUN.
                # Khi chạy LIVE Mininet, telemetry do Ryu Controller đo đạc thực tế, không can thiệp.
                if self.dry_run:
                    self._sync_telemetry_to_backend(t)

                # In log tiến độ định kỳ mỗi 10 giây
                if t % 10 == 0 and t > 0:
                    pct = int((t / self.total_duration) * 100)
                    print(f"  [ĐỒNG HỒ] t = {t:3d}s / {self.total_duration}s ({pct}%) đang tiến hành...")

                time.sleep(1.0 * self.time_scale)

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
        if not self.running and not self.modified_links and not self.traffic_gen.active_flows:
            return
        
        self.running = False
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
                        print(f"  [LỖI NGHIÊM TRỌNG] Không thể khôi phục liên kết {node1} <-> {node2}: {e}")
            self.modified_links.clear()

        # 2. Dừng toàn bộ tiến trình iPerf3
        self.traffic_gen.stop_all(net=net)

        # 3. Gửi thông báo reset về Backend AI để lập tức tắt toàn bộ luồng hiển thị trên Web UI (chỉ khi dry_run)
        if self.dry_run:
            try:
                import urllib.request
                import json
                payload = json.dumps({
                    "bandwidth_mbps": 0.0,
                    "latency_ms": 10.0,
                    "packet_loss": 0.0,
                    "active_path_id": self.default_path_id or "NONE",
                    "routing_state": "DEFAULT",
                    # WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_UI_COMPAT]
                    "active_path": "PRIMARY",
                    "active_flows": [],
                    "down_links": []
                }).encode('utf-8')
                req = urllib.request.Request(
                    f"{BACKEND_URL}/api/network/telemetry",
                    data=payload,
                    headers={"Content-Type": "application/json"}
                )
                with urllib.request.urlopen(req, timeout=0.2):
                    pass
            except Exception as e:
                if self.backend_available:
                    print(f"  [CẢNH BÁO] Không thể gửi telemetry reset về Backend AI ({BACKEND_URL}): {e}")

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

    args = parser.parse_args()

    # Kiểm tra đường dẫn tương đối hoặc tuyệt đối
    scenario_path = args.scenario
    if not os.path.isabs(scenario_path):
        scenario_path = os.path.join(parent_dir, scenario_path)

    engine = ScenarioEngine(
        scenario_path=scenario_path,
        seed=args.seed,
        dry_run=args.dry_run,
        time_scale=args.time_scale
    )
    engine.run()


if __name__ == "__main__":
    main()
