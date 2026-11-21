"""
================================================================================
PBL4 - Baseline 1: Least-Loaded Dynamic SDN Controller
================================================================================
Bộ điều khiển đối chứng cân bằng tải động (Baseline 1):
1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app.py).
2. Tái sử dụng bảng ARP Proxy động, vị trí host, ma trận liên kết và dung lượng từ SSOT metadata.
3. Sử dụng Strategy Pattern qua LeastLoadedRoutingStrategy (controller/routing/least_loaded.py):
   - Triệt tiêu 100% trùng lặp thuật toán duyệt candidate paths và tính bottleneck util (DRY Principle).
   - Tiếp nhận số liệu thông lượng thực tế (Mbps) từ Telemetry Layer / OpenFlow Port Stats qua port_bandwidth_map.
   - Luôn chọn tuyến có mức sử dụng thắt cổ chai nhỏ nhất (Least Bottleneck First).
4. Tiến trình thu thập OpenFlow Port Statistics thời gian thực (Zero Mock Data):
   - Chạy Greenlet hub.spawn(_monitor_port_stats_loop) với chu kỳ 1.0s.
   - Gửi OFPPortStatsRequest tới các Switch đang kết nối.
   - Lắng nghe EventOFPPortStatsReply, tính toán thông lượng thực tế Delta bytes / Delta t.
   - Hỗ trợ đồng bộ đa hình qua update_port_bandwidth_map() cho ControllerMonitor & Benchmark Suites.
5. Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md):
   - Triệt tiêu 100% hardcode DPID/port/capacity (Principle VIII.1 & II).
   - Triệt tiêu 100% silent fallback / nuốt ngoại lệ (Principle VIII.2).
   - Triệt tiêu hoàn toàn zombie polling loop và dead collections (Principle XII).
   - Chuẩn hóa ghi log qua logging module, loại bỏ 100% lệnh print (Principle VIII.7).
================================================================================
"""

import logging
import time
from typing import Dict, Tuple, List, Optional, Any

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import MAIN_DISPATCHER, set_ev_cls
from ryu.ofproto import ofproto_v1_3
from ryu.lib import hub

from controller.routing.least_loaded import LeastLoadedRoutingStrategy
from controller.ryu_app import AutonomousSdnController, _normalize_dpid
from controller.monitor import _parse_dpid

logger = logging.getLogger("Baseline1LeastLoadedController")


class Baseline1LeastLoadedController(AutonomousSdnController):
    """
    Ryu Controller Baseline 1:
    Định tuyến động cân bằng tải theo tuyến có tải thắt cổ chai thấp nhất (Least-Loaded Dynamic Routing).
    Ủy quyền tính toán tuyến đường cho LeastLoadedRoutingStrategy (Không lặp code).
    Tự động thu thập chỉ số tải OpenFlow Port Stats thực tế qua Greenlet loop và Event handler.
    """

    def __init__(self, *args, **kwargs):
        # Tách monitor tùy chọn nếu có trước khi chuyển kwargs cho lớp cha
        monitor = kwargs.pop('monitor', None)
        # Tiêm chiến lược Least-Loaded vào Controller Core
        kwargs['routing_strategy'] = LeastLoadedRoutingStrategy(max_extra_hops=1)
        super(Baseline1LeastLoadedController, self).__init__(*args, **kwargs)
        logger.info("[Baseline 1 Controller] Khởi tạo Bộ điều khiển Đối chứng: Least-Loaded Dynamic Routing...")

        # Bảng theo dõi số đo Port Stats thực tế từ Telemetry Layer (Zero Mock Data)
        self.port_bandwidth_map: Dict[Any, float] = {}
        self._prev_port_stats: Dict[Tuple[int, int], Tuple[int, int, float]] = {}
        self.monitor = monitor

        # Khởi chạy Greenlet đo đạc OpenFlow Port Stats định kỳ nếu chạy trong Ryu event loop
        self.monitor_thread = None
        if hub and hasattr(self, 'datapaths'):
            self.monitor_thread = hub.spawn(self._monitor_port_stats_loop)

    def _monitor_port_stats_loop(self):
        """Greenlet định kỳ gửi OFPPortStatsRequest tới các Switch để cập nhật thông lượng thực tế."""
        logger.info("[Baseline 1] Greenlet giám sát OpenFlow Port Stats định kỳ đã khởi chạy (Chu kỳ: 1.0s)...")
        while True:
            try:
                hub.sleep(1.0)
                if not getattr(self, "datapaths", None):
                    continue
                seen_dpids = set()
                for dp in list(self.datapaths.values()):
                    dp_id = getattr(dp, 'id', None)
                    if dp_id is not None and dp_id not in seen_dpids:
                        seen_dpids.add(dp_id)
                        self._send_port_stats_request(dp)
            except Exception as e:
                logger.error(f"[Baseline 1] Lỗi trong vòng lặp _monitor_port_stats_loop: {e}", exc_info=True)

    def _send_port_stats_request(self, datapath):
        """Gửi OFPPortStatsRequest tới Switch datapath."""
        try:
            ofproto = datapath.ofproto
            parser = datapath.ofproto_parser
            req = parser.OFPPortStatsRequest(datapath, 0, ofproto.OFPP_ANY)
            datapath.send_msg(req)
        except Exception as e:
            logger.error(f"[Baseline 1] Lỗi gửi OFPPortStatsRequest tới datapath {getattr(datapath, 'id', 'unknown')}: {e}")

    if app_manager:
        @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
        def _port_stats_reply_handler(self, ev):
            """
            Xử lý sự kiện EventOFPPortStatsReply từ Switch.
            Tính toán biến thiên byte truyền/nhận và quy đổi ra thông lượng tức thời (Mbps).
            Tuân thủ nghiêm ngặt Principle VIII (Zero Mock Data, chỉ sử dụng số đo thực).
            """
            msg = ev.msg
            datapath = msg.datapath
            dpid = datapath.id
            norm_dpid = _normalize_dpid(dpid)
            body = msg.body
            now = time.time()

            for stat in body:
                port_no = stat.port_no
                if port_no > ofproto_v1_3.OFPP_MAX:
                    continue

                key = (norm_dpid, port_no)
                rx_bytes = stat.rx_bytes
                tx_bytes = stat.tx_bytes

                if key in self._prev_port_stats:
                    prev_rx, prev_tx, prev_t = self._prev_port_stats[key]
                    dt = max(0.1, now - prev_t)
                    if rx_bytes >= prev_rx and tx_bytes >= prev_tx:
                        rx_delta = rx_bytes - prev_rx
                        tx_delta = tx_bytes - prev_tx
                        rx_mbps = round((rx_delta * 8.0) / (dt * 1e6), 2)
                        tx_mbps = round((tx_delta * 8.0) / (dt * 1e6), 2)
                        port_mbps = max(rx_mbps, tx_mbps)

                        # Cập nhật bảng thông lượng với hỗ trợ đa hình format tra cứu (Topology-Agnostic)
                        _, _, sw_name = _parse_dpid(norm_dpid)
                        self.port_bandwidth_map[key] = port_mbps
                        self.port_bandwidth_map[(dpid, port_no)] = port_mbps
                        self.port_bandwidth_map[f"{norm_dpid}_{port_no}"] = port_mbps
                        self.port_bandwidth_map[f"{sw_name}_{port_no}"] = port_mbps
                        self.port_bandwidth_map[f"s{norm_dpid}_{port_no}"] = port_mbps

                self._prev_port_stats[key] = (rx_bytes, tx_bytes, now)

    def update_port_bandwidth_map(
        self,
        bw_map: Optional[Dict[Any, float]] = None,
        monitor: Optional[Any] = None
    ) -> None:
        """
        Cập nhật hoặc đồng bộ thủ công bảng port_bandwidth_map từ nguồn Telemetry bên ngoài
        (ControllerMonitor, REST API, hoặc bài kiểm thử định lượng/benchmark).
        Hỗ trợ đa hình key: Tuple (dpid, port), 'dpid_port', '<sw_name>_port'.
        """
        target_monitor = monitor or self.monitor
        if bw_map is None and target_monitor is not None:
            try:
                telemetry = target_monitor.get_network_telemetry()
                bw_map = telemetry.get("port_bandwidth_map", {})
            except Exception as e:
                logger.error(f"[Baseline 1] Lỗi đồng bộ port_bandwidth_map từ ControllerMonitor: {e}", exc_info=True)
                return

        if bw_map:
            for k, v in bw_map.items():
                bw_val = float(v)
                self.port_bandwidth_map[k] = bw_val
                if isinstance(k, tuple) and len(k) == 2:
                    u, p = k
                    norm_u = _normalize_dpid(u)
                    _, _, sw_name = _parse_dpid(norm_u)
                    self.port_bandwidth_map[(norm_u, p)] = bw_val
                    self.port_bandwidth_map[f"{norm_u}_{p}"] = bw_val
                    self.port_bandwidth_map[f"{sw_name}_{p}"] = bw_val
                    self.port_bandwidth_map[f"s{norm_u}_{p}"] = bw_val
                elif isinstance(k, str) and "_" in k:
                    parts = k.rsplit("_", 1)
                    if len(parts) == 2 and parts[1].isdigit():
                        try:
                            _, norm_u, sw_name = _parse_dpid(parts[0])
                            p_num = int(parts[1])
                            self.port_bandwidth_map[(norm_u, p_num)] = bw_val
                            self.port_bandwidth_map[f"{norm_u}_{p_num}"] = bw_val
                            self.port_bandwidth_map[f"{sw_name}_{p_num}"] = bw_val
                            self.port_bandwidth_map[f"s{norm_u}_{p_num}"] = bw_val
                        except (ValueError, TypeError) as e:
                            logger.warning(
                                f"[Baseline 1 Warning] Không thể phân giải DPID từ key port_bandwidth_map '{k}': {e}"
                            )

    def get_candidate_paths(self, src_dpid: int, dst_dpid: int, max_extra_hops: int = 1) -> List[List[int]]:
        """Ủy quyền tìm kiếm candidate paths cho LeastLoadedRoutingStrategy."""
        strategy: LeastLoadedRoutingStrategy = self.routing_strategy
        strategy.max_extra_hops = max_extra_hops
        return strategy.get_candidate_paths(src_dpid, dst_dpid, self.links)

    def evaluate_path_metrics(self, path: List[int]) -> Tuple[float, float, int]:
        """Ủy quyền đánh giá chỉ số tải cho LeastLoadedRoutingStrategy."""
        strategy: LeastLoadedRoutingStrategy = self.routing_strategy
        return strategy.evaluate_path(path, context=self)

    def find_path(self, src_dpid: int, dst_dpid: int) -> Optional[List[int]]:
        """
        Ủy quyền tìm đường Least-Loaded cho self.routing_strategy (LeastLoadedRoutingStrategy).
        Ghi log nhật ký quyết định nhất quán với format đồ án.
        """
        if src_dpid == dst_dpid:
            return [src_dpid]

        if not self.port_bandwidth_map:
            if self.monitor:
                self.update_port_bandwidth_map()
            if not self.port_bandwidth_map:
                logger.warning(
                    f"[Baseline 1 Least-Loaded] port_bandwidth_map đang rỗng (chưa có dữ liệu Port Stats đo được). "
                    f"Thuật toán sẽ đánh giá dựa trên dung lượng đường truyền cơ sở."
                )

        best_path = self.routing_strategy.calculate_path(src_dpid, dst_dpid, context=self)
        if best_path:
            max_u, min_res, cost = self.evaluate_path_metrics(best_path)
            candidates = self.get_candidate_paths(src_dpid, dst_dpid, max_extra_hops=1)
            logger.info(
                f"[Baseline 1 Least-Loaded] Tuyến s{src_dpid} -> s{dst_dpid}: Chọn {best_path} "
                f"| Tải thắt cổ chai: {max_u * 100.0:.1f}% "
                f"| Băng thông dư: {min_res:.1f} Mbps "
                f"| Chi phí cơ sở: {cost} (từ {len(candidates)} ứng viên)"
            )
        return best_path


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    logger.info("[Baseline 1 Main] Khởi chạy Ryu Controller Baseline 1 (Least-Loaded Dynamic Routing) qua lệnh:")
    logger.info("ryu-manager controller/baseline_least_loaded_controller.py ryu.app.ofctl_rest ryu.app.rest_topology")
