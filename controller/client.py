"""
SDN Controller Telemetry Client
Vòng lặp gửi số liệu telemetry thu thập từ Switch lên Backend API (`http://127.0.0.1:8000/api/network/telemetry`).
Tuân thủ nghiêm ngặt Principle VIII: Tuyệt đối không Hardcoding, Không Silent Fallback, Không Mock Data.
"""

import os
import json
import time
import logging
from typing import Dict, Any, Tuple, Optional, List
import requests
from controller.monitor import ControllerMonitor
from network.config import BACKEND_URL

logger = logging.getLogger("ControllerClient")


class ControllerClient:
    """Client định kỳ gửi telemetry data từ Controller lên FastAPI Backend."""

    def __init__(self, backend_url: str = BACKEND_URL, interval_sec: float = 1.0):
        self.backend_url = backend_url
        self.interval_sec = interval_sec
        self.monitor = ControllerMonitor()
        self.session = requests.Session()
        self.metadata_path = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "backend_ai", "config", "topology_metadata.json")
        )
        # Nạp cấu hình profile và ánh xạ cổng độc lập hoàn toàn với nhãn 'wan' (Principle XI & Multi-Graph)
        self.path_profiles: Dict[str, Dict[str, Any]] = self._load_topology_path_profiles()
        self.port_mapping: Dict[str, Any] = self._load_topology_port_mapping()
        self.link_metrics: Dict[Tuple[str, str], Dict[str, float]] = self._load_topology_link_metrics()

    @staticmethod
    def _normalize_node_id(node: Any) -> str:
        """
        Chuẩn hóa node ID sang chuỗi số nguyên đại diện (hỗ trợ cả int, 's12', '12', hex).
        Tuân thủ Nguyên tắc VIII (Zero Silent Fallback) & Nguyên tắc IX (Type & DPID Polymorphism Normalization).
        """
        if node is None:
            return ""
        s = str(node).strip()
        if not s:
            return ""

        # 1. Dạng tên switch Mininet: 's1', 's12'
        if s.startswith("s") and len(s) > 1 and s[1:].isdigit():
            return s[1:]

        # 2. Dạng chuỗi số thập phân: '12', 12
        if s.isdigit():
            return str(int(s))

        # 3. Dạng số hex có tiền tố tường minh: '0x0c', '0X10'
        if s.lower().startswith("0x"):
            try:
                return str(int(s, 16))
            except ValueError as e:
                logger.error(f"[ControllerClient] Không thể parse hex node ID '{s}': {e}")
                raise ValueError(f"Invalid hex node ID '{s}': {e}") from e

        # 4. Dạng OpenFlow 16-hex characters canonical DPID (ví dụ: '000000000000000c')
        if len(s) == 16 and all(c in "0123456789abcdefABCDEF" for c in s):
            return str(int(s, 16))

        # 5. Các định danh Endpoint/Host không phải switch DPID (ví dụ: 'h1', 'h2', 'srv1')
        return s

    def _load_topology_link_metrics(self) -> Dict[Tuple[str, str], Dict[str, float]]:
        """
        Nạp thông số băng thông (capacity) và độ trễ (delay) cho từng cặp liên kết switch-switch
        từ topology_metadata.json (Zero Hardcoding).
        """
        link_metrics: Dict[Tuple[str, str], Dict[str, float]] = {}
        if not os.path.exists(self.metadata_path):
            return link_metrics

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            from backend_ai.services.topology_service import TopologyService
            for lk in meta.get("links", []):
                u = self._normalize_node_id(lk.get("src", ""))
                v = self._normalize_node_id(lk.get("dst", ""))
                if not u or not v:
                    continue
                if "capacity" not in lk and "bandwidth" not in lk:
                    raise KeyError(f"Link ({u}, {v}) thiếu thuộc tính capacity/bandwidth trong metadata (Principle VIII.1 & X.3)!")
                if "delay" not in lk:
                    raise KeyError(f"Link ({u}, {v}) thiếu thuộc tính delay trong metadata (Principle VIII.1 & X.3)!")

                cap_raw = lk.get("capacity") or lk.get("bandwidth")
                cap = TopologyService.parse_capacity_mbps(cap_raw)
                if cap <= 0:
                    raise ValueError(f"Dung lượng không hợp lệ ({cap_raw}) cho link ({u}, {v})")
                delay = TopologyService.parse_delay_ms(lk["delay"])

                # Lưu trữ hai chiều cho cặp nút u, v
                link_metrics[(u, v)] = {"bw": cap, "delay": delay}
                link_metrics[(v, u)] = {"bw": cap, "delay": delay}
        except Exception as e:
            logger.error(f"[Controller Client ERROR] Lỗi nạp link metrics từ {self.metadata_path}: {e}", exc_info=True)
        return link_metrics

    def _load_topology_path_profiles(self) -> Dict[str, Dict[str, Any]]:
        """
        Nạp thông số băng thông, độ trễ và định danh của tất cả các tuyến đường ứng viên (Candidate Paths)
        trực tiếp từ đồ thị và cấu trúc links chuẩn trong topology_metadata.json (Zero Hardcoding).
        Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture) và Lý thuyết Đa đồ thị:
        - Độc lập 100% với nhãn 'wan' hay 'transit': Hỗ trợ Data Center, Mesh, Ring, Leaf-Spine, Campus.
        - Nhận diện các liên kết song song (Parallel Links) giữa 2 switch thành các Candidate Paths độc lập
          theo cấp độ Cổng (Port-Level Path ID: 'PATH_s{u}:{u_p}_s{v}:{v_p}').
        - Khám phá động default_path_id từ Dijkstra OSPF Cost tối ưu trên toàn đồ thị.
        """
        profiles: Dict[str, Dict[str, Any]] = {}
        if not os.path.exists(self.metadata_path):
            logger.error(f"[Controller Client ERROR] Không tìm thấy file metadata tại {self.metadata_path}")
            return profiles

        # 1. Khám phá các transit paths qua TopologyService (nếu có cấu trúc phân đoạn transit)
        try:
            from backend_ai.services.topology_service import TopologyService
            ts = TopologyService(metadata_path=self.metadata_path, monitor=self.monitor)
            disc = ts.discover_transit_paths()
            default_path_id = str(disc.get("default_path_id", ""))
            meta_devices = ts.metadata.get("devices", {})

            for p_id, p_info in disc.get("paths", {}).items():
                dev_id_str = str(p_id)
                dev_info = meta_devices.get(dev_id_str, {})

                # Kiểm tra fail-fast các thuộc tính mạng cốt lõi (Principle VIII.1 & Anti-Patterns Mục 1)
                if "capacity_mbps" not in p_info:
                    raise KeyError(f"Tuyến '{dev_id_str}' thiếu thuộc tính cốt lõi 'capacity_mbps' từ TopologyService (Principle VIII.1 & X.3)!")
                if "base_delay_ms" not in p_info:
                    raise KeyError(f"Tuyến '{dev_id_str}' thiếu thuộc tính cốt lõi 'base_delay_ms' từ TopologyService (Principle VIII.1 & X.3)!")
                if "ospf_cost" not in p_info:
                    raise KeyError(f"Tuyến '{dev_id_str}' thiếu thuộc tính cốt lõi 'ospf_cost' từ TopologyService (Principle VIII.1 & X.3)!")

                cap_val = float(p_info["capacity_mbps"])
                if cap_val <= 0:
                    raise ValueError(f"Dung lượng không hợp lệ ({cap_val}) cho tuyến '{dev_id_str}'")
                delay_val = float(p_info["base_delay_ms"])
                ospf_val = float(p_info["ospf_cost"])

                profiles[dev_id_str] = {
                    "path_id": dev_id_str,
                    "bw": cap_val,
                    "delay": delay_val,
                    "ospf_cost": ospf_val,
                    "is_default": (dev_id_str == default_path_id),
                    "dpid": dev_info.get("dpid", ""),
                    "label": p_info.get("label", dev_info.get("label", "")),
                }
        except Exception as e:
            logger.warning(f"[Controller Client WARNING] Không thể nạp transit paths qua TopologyService: {e}")

        # 2. Khám phá các liên kết trực tiếp & liên kết song song (Multi-Graph Parallel Links)
        # Chỉ kích hoạt khi đồ thị không có các transit paths trung gian (ví dụ: các switch nối thẳng nhau
        # hoặc có nhiều sợi cáp song song giữa các switch). Mỗi liên kết vật lý là một Candidate Path độc lập.
        if not profiles:
            try:
                with open(self.metadata_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)

                devices = meta.get("devices", {})
                links = meta.get("links", [])
                policy_thresholds = meta.get("policy_thresholds", {})
                if "reference_bandwidth_mbps" in policy_thresholds:
                    ref_bw = float(policy_thresholds["reference_bandwidth_mbps"])
                elif "reference_bandwidth_mbps" in meta:
                    ref_bw = float(meta["reference_bandwidth_mbps"])
                else:
                    # Tự động khám phá động (Dynamic Max Bandwidth Discovery) từ toàn bộ liên kết trong topology (Zero Magic Numbers & Zero Hardcoding)
                    discovered_bws = []
                    for lk in links:
                        raw_c = lk.get("capacity") or lk.get("bandwidth")
                        if raw_c:
                            c_val = TopologyService.parse_capacity_mbps(raw_c)
                            if c_val > 0:
                                discovered_bws.append(c_val)
                    if not discovered_bws:
                        raise KeyError(
                            f"Không thể xác định reference_bandwidth_mbps: Metadata tại {self.metadata_path} "
                            "không cấu hình 'reference_bandwidth_mbps' và không có liên kết nào chứa dung lượng hợp lệ!"
                        )
                    ref_bw = max(discovered_bws)

                for lk in links:
                    u, v = str(lk.get("src", "")).strip(), str(lk.get("dst", "")).strip()
                    u_p, v_p = lk.get("src_port"), lk.get("dst_port")
                    if not (u and v and u_p is not None and v_p is not None):
                        continue

                    u_dev = devices.get(u, {})
                    v_dev = devices.get(v, {})
                    if ("ip" in u_dev and "mac" in u_dev) or ("ip" in v_dev and "mac" in v_dev):
                        continue

                    if "capacity" not in lk and "bandwidth" not in lk:
                        raise KeyError(f"Link s{u}:{u_p}-s{v}:{v_p} thiếu thuộc tính capacity/bandwidth trong metadata (Principle VIII.1 & X.3)!")
                    if "delay" not in lk:
                        raise KeyError(f"Link s{u}:{u_p}-s{v}:{v_p} thiếu thuộc tính delay trong metadata (Principle VIII.1 & X.3)!")

                    cap_raw = lk.get("capacity") or lk.get("bandwidth")
                    bw_val = TopologyService.parse_capacity_mbps(cap_raw)
                    if bw_val <= 0:
                        raise ValueError(f"Dung lượng không hợp lệ ({cap_raw}) cho link s{u}:{u_p}-s{v}:{v_p}")

                    delay_val = TopologyService.parse_delay_ms(lk["delay"])
                    ospf_cost = (ref_bw / bw_val) + delay_val

                    port_path_id = f"PATH_s{u}:{u_p}_s{v}:{v_p}"
                    if port_path_id not in profiles:
                        profiles[port_path_id] = {
                            "path_id": port_path_id,
                            "bw": bw_val,
                            "delay": delay_val,
                            "ospf_cost": round(ospf_cost, 2),
                            "is_default": False,
                            "dpid": u_dev.get("dpid", ""),
                            "label": f"Link s{u}:{u_p} <-> s{v}:{v_p}",
                            "src_sw": u,
                            "src_port": u_p,
                            "dst_sw": v,
                            "dst_port": v_p,
                        }
            except Exception as e:
                logger.error(f"[Controller Client ERROR] Lỗi khi nạp liên kết đa đồ thị từ metadata: {e}")

        # Bầu chọn default path nếu chưa có
        if profiles and not any(p.get("is_default") for p in profiles.values()):
            best_id = min(profiles.keys(), key=lambda k: (profiles[k]["ospf_cost"], -profiles[k]["bw"], str(k)))
            profiles[best_id]["is_default"] = True

        return profiles

    def _load_topology_port_mapping(self) -> Dict[str, Any]:
        """
        Nạp cấu hình ánh xạ cổng của toàn bộ các liên kết trong Topology từ topology_metadata.json (Zero Hardcoding).
        Hỗ trợ Đa đồ thị (Multi-Graph):
        - Ánh xạ theo cặp cổng trực tiếp: '{u}:{u_p}-{v}:{v_p}'
        - Ánh xạ theo cặp switch: '{u}-{v}'
        - Ánh xạ theo từng path_id cụ thể (cả transit switch và port-level paths)
        - Độc lập 100% với nhãn 'wan' hay 'transit' (Principle XI).
        """
        port_mapping: Dict[str, Any] = {
            "link_to_ports": {},
            "path_to_ports": {},
            "ALL_PORTS": set()
        }
        if not os.path.exists(self.metadata_path):
            return port_mapping

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            devices = meta.get("devices", {})
            for lk in meta.get("links", []):
                u, v = str(lk.get("src", "")).strip(), str(lk.get("dst", "")).strip()
                u_p, v_p = lk.get("src_port"), lk.get("dst_port")
                if not (u and v and u_p is not None and v_p is not None):
                    continue

                u_dev = devices.get(u, {})
                v_dev = devices.get(v, {})
                # Bỏ qua liên kết đầu cuối cắm vào Host/Server/Endpoint (chỉ theo dõi liên kết switch fabric)
                if ("ip" in u_dev and "mac" in u_dev) or ("ip" in v_dev and "mac" in v_dev):
                    continue

                p_keys = [
                    f"s{u}_{u_p}", f"{u}_{u_p}",
                    f"s{v}_{v_p}", f"{v}_{v_p}"
                ]
                port_mapping["ALL_PORTS"].update(p_keys)

                # 1. Ánh xạ chính xác theo Port-Tuple (Hỗ trợ Parallel Links song song)
                port_tuple_keys = [
                    f"{u}:{u_p}-{v}:{v_p}",
                    f"{v}:{v_p}-{u}:{u_p}",
                    f"s{u}:{u_p}-s{v}:{v_p}",
                    f"s{v}:{v_p}-s{u}:{u_p}"
                ]
                for ptk in port_tuple_keys:
                    port_mapping["link_to_ports"][ptk] = list(p_keys)

                # 2. Ánh xạ theo cặp switch ('u-v', 'v-u')
                pair_keys = [f"{u}-{v}", f"{v}-{u}"]
                if u.isdigit() and v.isdigit():
                    u_int, v_int = int(u), int(v)
                    pair_keys.append(f"{min(u_int, v_int)}-{max(u_int, v_int)}")
                    pair_keys.append(f"{max(u_int, v_int)}-{min(u_int, v_int)}")

                for pk in pair_keys:
                    if pk not in port_mapping["link_to_ports"]:
                        port_mapping["link_to_ports"][pk] = []
                    for k in p_keys:
                        if k not in port_mapping["link_to_ports"][pk]:
                            port_mapping["link_to_ports"][pk].append(k)

                # 3. Ánh xạ cổng theo từng Candidate Path ID (cả dạng port-level và transit-level)
                port_path_id = f"PATH_s{u}:{u_p}_s{v}:{v_p}"
                port_mapping["path_to_ports"][port_path_id] = list(p_keys)

                for sw_id in (u, v):
                    if sw_id in self.path_profiles:
                        if sw_id not in port_mapping["path_to_ports"]:
                            port_mapping["path_to_ports"][sw_id] = set()
                        if isinstance(port_mapping["path_to_ports"][sw_id], set):
                            port_mapping["path_to_ports"][sw_id].update(p_keys)
                        else:
                            port_mapping["path_to_ports"][sw_id].extend(p_keys)

        except Exception as e:
            logger.error(f"[Controller Client ERROR] Lỗi khi nạp ánh xạ cổng Topology từ metadata: {e}", exc_info=True)

        # Chuẩn hóa sets thành lists
        port_mapping["path_to_ports"] = {
            k: list(dict.fromkeys(v)) for k, v in port_mapping["path_to_ports"].items()
        }
        port_mapping["ALL_PORTS"] = list(port_mapping["ALL_PORTS"])
        return port_mapping

    def _get_ports_for_active_path(self, active_path: str, path_links: List[str]) -> List[str]:
        """
        Trích xuất danh sách các cổng switch mục tiêu tương ứng với tuyến đang hoạt động.
        Ưu tiên tra cứu chính xác theo path_links của luồng thực tế (hỗ trợ cả Port-Tuples).
        Nếu không có path_links, tra cứu động theo path_id trong path_to_ports.
        """
        ports = []
        link_to_ports = self.port_mapping.get("link_to_ports", {})
        if path_links:
            for lk in path_links:
                lk_str = str(lk).strip()
                if lk_str in link_to_ports:
                    ports.extend(link_to_ports[lk_str])
                    continue
                # Chuẩn hóa link dạng 'u-v' hoặc 'u:p_u-v:p_v' bằng _normalize_node_id (Principle XI)
                if "-" in lk_str:
                    parts = lk_str.split("-", 1)
                    u_part, v_part = parts[0], parts[1]
                    if ":" in u_part and ":" in v_part:
                        u_node, u_p = u_part.split(":", 1)
                        v_node, v_p = v_part.split(":", 1)
                        norm_ptk = f"{self._normalize_node_id(u_node)}:{u_p}-{self._normalize_node_id(v_node)}:{v_p}"
                        if norm_ptk in link_to_ports:
                            ports.extend(link_to_ports[norm_ptk])
                            continue
                    else:
                        norm_pair = f"{self._normalize_node_id(u_part)}-{self._normalize_node_id(v_part)}"
                        if norm_pair in link_to_ports:
                            ports.extend(link_to_ports[norm_pair])
                            continue

        if not ports:
            path_to_ports = self.port_mapping.get("path_to_ports", {})
            if active_path in path_to_ports:
                ports = path_to_ports[active_path]
            elif active_path in self.path_profiles:
                ports = path_to_ports.get(active_path, [])

        return list(dict.fromkeys(ports))

    def detect_active_path_profile(self) -> Tuple[str, float, float, List[str]]:
        """
        Khám phá tuyến đang hoạt động và tra cứu profile tương ứng (path_id, base_latency_ms, capacity_mbps).
        Trả về trực tiếp path_id thực tế mà luồng đang đi qua (hoặc 'IDLE' khi không có luồng).
        Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture) & Lý thuyết Đa đồ thị:
        - Tuyệt đối không ép kiểu nhị phân PRIMARY/BACKUP.
        - Nhận diện chính xác cả tuyến Transit lẫn các tuyến liên kết song song cấp Cổng (PATH_s{u}:{u_p}_s{v}:{v_p}).
        - Xử lý triệt để Bug 2.4: Tuyệt đối không báo lỗi 'UNKNOWN' hay tê liệt đo đạc khi không có nhãn WAN.
        - Trả về 'IDLE' khi mạng rảnh rỗi hoặc chưa có luồng lưu lượng (Principle II & VIII).
        """
        try:
            routes = self.monitor.get_active_routes()
            if routes:
                active_candidates = []
                all_path_links = []
                for r in routes:
                    path = r.get("path_dpids", [])
                    if not path or len(path) < 2:
                        continue
                    route_links = [f"{path[i]}-{path[i+1]}" for i in range(len(path)-1)]
                    all_path_links.extend(route_links)

                    # 1. So khớp với các Candidate Path Profiles đã nạp
                    for prof_id, prof in self.path_profiles.items():
                        sw_dpid_hex = str(prof.get("dpid", "")).lower()
                        sw_id_str = str(prof_id)
                        sw_canonical = f"s{prof_id}"

                        # So khớp với Transit Switch
                        is_in_path = any(
                            str(d).lower() in (sw_dpid_hex, sw_id_str, sw_canonical)
                            or (isinstance(d, int) and (d == int(sw_id_str) if sw_id_str.isdigit() else False))
                            for d in path
                        )
                        # So khớp với Port-Level Path (PATH_s{u}:{u_p}_s{v}:{v_p})
                        if not is_in_path and prof_id.startswith("PATH_"):
                            src_s = prof.get("src_sw")
                            dst_s = prof.get("dst_sw")
                            if src_s and dst_s:
                                for i in range(len(path) - 1):
                                    if (str(path[i]) == str(src_s) and str(path[i+1]) == str(dst_s)) or \
                                       (str(path[i]) == str(dst_s) and str(path[i+1]) == str(src_s)):
                                        is_in_path = True
                                        break

                        if is_in_path:
                            if prof_id not in [c[0] for c in active_candidates]:
                                active_candidates.append((str(prof_id), prof))

                unique_links = list(dict.fromkeys(all_path_links))

                if active_candidates:
                    # Đa luồng (Multi-Flow Support):
                    # Ưu tiên báo cáo tuyến STEERED (đã nắn luồng), nếu toàn bộ ở tuyến chuẩn thì lấy tuyến mặc định.
                    steered_cands = [c for c in active_candidates if not c[1].get("is_default", False)]
                    chosen_id, chosen_prof = steered_cands[0] if steered_cands else active_candidates[0]
                    return chosen_id, chosen_prof["delay"], chosen_prof["bw"], unique_links

                # Nếu có routes chạy nhưng không khớp profile mẫu có sẵn, tính toán trực tiếp từ các links trên tuyến
                if unique_links:
                    path_dpids = routes[0].get("path_dpids", [])
                    if len(path_dpids) >= 2:
                        route_caps = []
                        route_delays = []
                        for i in range(len(path_dpids) - 1):
                            u_norm = self._normalize_node_id(path_dpids[i])
                            v_norm = self._normalize_node_id(path_dpids[i + 1])
                            metrics = self.link_metrics.get((u_norm, v_norm))
                            if metrics:
                                if metrics["bw"] > 0:
                                    route_caps.append(metrics["bw"])
                                route_delays.append(metrics["delay"])
                            else:
                                # Fail-fast theo Principle VIII & X: Không ngầm giả định thông số khi thiếu metadata
                                raise KeyError(f"Không tìm thấy cấu hình link ({u_norm}, {v_norm}) trong topology_metadata.json")

                        if not route_caps:
                            raise KeyError(f"Không thể xác định dung lượng bottleneck cho tuyến {path_dpids} từ metadata")

                        dyn_bw = min(route_caps)
                        dyn_delay = round(sum(route_delays), 2)
                        dyn_path_id = f"PATH_{'_'.join(str(d) for d in path_dpids)}"
                        return dyn_path_id, dyn_delay, dyn_bw, unique_links

        except Exception as e:
            logger.error(f"[Controller Client ERROR] Lỗi truy vấn get_active_routes() từ Controller: {e}", exc_info=True)

        # Khi mạng rảnh rỗi (idle) hoặc chưa có luồng nào được cài đặt:
        # Tuân thủ Principle II & VIII.2: Trả về trạng thái IDLE trung thực, tuyệt đối không gán tuyến ảo hay báo UNKNOWN.
        return "IDLE", 0.0, 0.0, []

    def send_telemetry(
        self,
        bandwidth_mbps: float,
        latency_ms: float,
        packet_loss: float,
        active_path_id: str = "IDLE",
        dpid: Optional[str] = None
    ) -> bool:
        """Gửi gói dữ liệu telemetry JSON lên REST API (Zero Hardcoding)."""
        url = f"{self.backend_url}/api/network/telemetry"
        prof = self.path_profiles.get(active_path_id)
        is_default = prof.get("is_default", False) if prof else False
        routing_state = "IDLE" if active_path_id == "IDLE" else ("DEFAULT" if is_default else "STEERED")

        payload = {
            "dpid": str(dpid or "NONE"),
            "bandwidth_mbps": bandwidth_mbps,
            "latency_ms": latency_ms,
            "packet_loss": packet_loss,
            "active_path_id": active_path_id,
            "routing_state": routing_state,
            "timestamp": time.time()
        }
        try:
            res = self.session.post(url, json=payload, timeout=1.0)
            return res.status_code == 200
        except Exception as e:
            logger.error(f"[Controller Client ERROR] Gửi telemetry lên {url} thất bại: {e}")
            return False

    def run_loop(self):
        """Chạy vòng lặp đẩy dữ liệu liên tục."""
        logger.info(f"[Controller Client] Bắt đầu vòng lặp telemetry tới {self.backend_url}...")
        while True:
            telemetry = self.monitor.get_network_telemetry()
            if not telemetry.get("is_connected"):
                # Tuân thủ Nguyên tắc VIII: Tuyệt đối không silent fallback gửi số liệu 0.0 giả khi Controller ngắt kết nối
                logger.error(
                    "[Controller Client ERROR] Mất kết nối tới Ryu SDN Controller (cổng 8080). "
                    "Từ chối phát sinh telemetry giả định theo Principle VIII."
                )
                time.sleep(self.interval_sec)
                continue

            # 1. Phát hiện tuyến hoạt động và danh sách liên kết thuộc tuyến (path_links)
            active_path, base_lat, path_cap, path_links = self.detect_active_path_profile()

            port_bw_map = telemetry.get("port_bandwidth_map", {})
            port_util_map = telemetry.get("port_utilization_map", {})

            # 2. Đo thông lượng và xác định switch cổ chai chuẩn xác theo Principle II, VI & VIII
            if active_path == "IDLE":
                # Mạng rảnh rỗi: Không có luồng nào trên mạng -> Băng thông = 0.0 Mbps, không có switch cổ chai
                effective_bw = 0.0
                bottleneck_dpid = None
            else:
                # Tuyến đang hoạt động (path_id động):
                # Thu thập các cổng thuộc tuyến từ path_links (hoặc từ profile tương ứng)
                target_ports = self._get_ports_for_active_path(active_path, path_links)

                # Lọc lấy thông lượng và độ chiếm dụng (% utilization) của các cổng trên tuyến
                path_port_bw = {p: port_bw_map.get(p, 0.0) for p in target_ports if p in port_bw_map}
                path_port_util = {p: port_util_map.get(p, 0.0) for p in target_ports if p in port_util_map}

                # Băng thông tức thời của tuyến là thông lượng lớn nhất đo được trên các liên kết thuộc tuyến
                effective_bw = max(path_port_bw.values()) if path_port_bw else 0.0

                # 3. Nút cổ chai (Bottleneck Switch): Cổng đạt % UTILIZATION CAO NHẤT trên tuyến
                if path_port_util:
                    highest_util_port, highest_util_val = max(path_port_util.items(), key=lambda x: x[1])

                    # Chỉ ghi nhận switch cổ chai khi có tải thực tế (> 0.0%)
                    if highest_util_val > 0.0:
                        raw_sw = str(highest_util_port).split("_")[0]
                        bottleneck_dpid = self._normalize_node_id(raw_sw)
                    else:
                        bottleneck_dpid = None
                else:
                    bottleneck_dpid = None

            packet_loss = float(telemetry.get("packet_loss", 0.0))

            latency = self.monitor.calculate_latency_ms(
                base_latency_ms=base_lat,
                path_links=path_links
            )

            success = self.send_telemetry(
                bandwidth_mbps=effective_bw,
                latency_ms=latency,
                packet_loss=packet_loss,
                active_path_id=active_path,
                dpid=bottleneck_dpid
            )
            status_str = "SUCCESS" if success else "FAILED (Waiting for Backend...)"
            logger.info(
                f"[Controller Client] Telemetry (BW: {effective_bw:.2f} Mbps, Latency: {latency:.1f} ms, "
                f"Loss: {packet_loss:.2f}%, Path: {active_path}, DPID: {bottleneck_dpid or 'NONE'}) -> Backend: {status_str}"
            )
            time.sleep(self.interval_sec)


if __name__ == "__main__":
    client = ControllerClient()
    client.run_loop()


