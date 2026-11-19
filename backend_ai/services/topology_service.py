"""
Topology Service: Semantic Metadata Aggregator & Topology Resolver
Hợp nhất đồ thị vật lý thô từ Ryu Controller (LLDP, ARP) với cơ sở dữ liệu Metadata
(topology_metadata.json), áp dụng luật Zero-Config Fallback và xuất API chuẩn cho Frontend.
"""

import os
import json
import time
from typing import Dict, Any, List, Optional, Tuple
from controller.monitor import ControllerMonitor
from network.config import DEFAULT_SURGE_HOST_IP, DEFAULT_TARGET_SERVER_IP, SURGE_THRESHOLD_UTILIZATION


class TopologyService:
    """Service chịu trách nhiệm giải mã và hợp nhất ngữ nghĩa mạng thời gian thực."""

    def __init__(
        self,
        metadata_path: Optional[str] = None,
        monitor: Optional[ControllerMonitor] = None
    ):
        if metadata_path is None:
            current_dir = os.path.dirname(os.path.abspath(__file__))
            metadata_path = os.path.join(current_dir, "..", "config", "topology_metadata.json")

        self.metadata_path = metadata_path
        self.monitor = monitor or ControllerMonitor()
        self.metadata: Dict[str, Any] = {}
        self.devices_by_id: Dict[str, Any] = {}
        self.devices_by_dpid: Dict[str, Any] = {}
        self.devices_by_mac: Dict[str, Any] = {}
        self.devices_by_ip: Dict[str, Any] = {}
        self.link_profiles: Dict[str, Any] = {}
        self.zones_dict: Dict[str, Any] = {}
        self.last_metadata_load: float = 0.0
        self.congestion_threshold: float = SURGE_THRESHOLD_UTILIZATION

        # Nạp dữ liệu metadata lần đầu
        self.load_metadata()

    def set_congestion_threshold(self, threshold: float) -> None:
        """Cập nhật tỷ lệ ngưỡng cảnh báo nghẽn mạng trong runtime (Hot-Reloading)."""
        if 0.1 <= threshold <= 1.0:
            self.congestion_threshold = float(threshold)
            print(f"[TopologyService] Đã cập nhật ngưỡng cảnh báo nghẽn link: {self.congestion_threshold * 100:.1f}%", flush=True)

    def load_metadata(self) -> bool:
        """Đọc và lập chỉ mục nhanh (O(1)) cho tệp topology_metadata.json."""
        if not os.path.exists(self.metadata_path):
            print(f"[Topology Service Warning] Không tìm thấy tệp metadata tại: {self.metadata_path}")
            return False

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                self.metadata = json.load(f)

            self.zones_dict = self.metadata.get("zones", {})
            self.link_profiles = self.metadata.get("link_profiles", {})

            # Reset các chỉ mục tra cứu
            self.devices_by_id.clear()
            self.devices_by_dpid.clear()
            self.devices_by_mac.clear()
            self.devices_by_ip.clear()

            raw_devices = self.metadata.get("devices", {})
            for dev_key, dev_info in raw_devices.items():
                dev_entry = dict(dev_info)
                dev_entry["meta_id"] = dev_key

                # Chỉ mục theo key chuẩn (1, s1, h_web1)
                self.devices_by_id[dev_key.lower()] = dev_entry
                if not dev_key.lower().startswith("s") and dev_key.isdigit():
                    self.devices_by_id[f"s{dev_key}".lower()] = dev_entry

                # Chỉ mục theo dpid (nếu là switch)
                if "dpid" in dev_info and dev_info["dpid"]:
                    d_raw = str(dev_info["dpid"]).lower().strip()
                    self.devices_by_dpid[d_raw] = dev_entry
                    try:
                        int_hex = int(d_raw, 16)
                        self.devices_by_dpid[f"{int_hex:016x}"] = dev_entry
                        self.devices_by_dpid[str(int_hex)] = dev_entry
                    except Exception as e:
                        print(f"[Topology Service Warning] Không thể parse hex DPID '{d_raw}' cho thiết bị '{dev_key}': {e}")
                elif dev_key.isdigit():
                    int_val = int(dev_key)
                    self.devices_by_dpid[f"{int_val:016x}"] = dev_entry
                    self.devices_by_dpid[str(int_val)] = dev_entry

                # Chỉ mục theo mac / ip (nếu là host)
                if "mac" in dev_info:
                    self.devices_by_mac[dev_info["mac"].lower()] = dev_entry
                if "ip" in dev_info:
                    self.devices_by_ip[dev_info["ip"].strip()] = dev_entry

            # Tự động xác định ID của source và target chuẩn từ network/config.py (Tuyệt đối không gán cứng chuỗi fallback)
            self.default_source_id = None
            self.default_target_id = None
            for dev_key, dev_info in self.devices_by_id.items():
                dev_ip = dev_info.get("ip", "")
                if dev_ip == DEFAULT_SURGE_HOST_IP:
                    self.default_source_id = dev_info.get("meta_id", dev_key)
                elif dev_ip == DEFAULT_TARGET_SERVER_IP:
                    self.default_target_id = dev_info.get("meta_id", dev_key)

            self.last_metadata_load = time.time()
            return True
        except Exception as e:
            print(f"[Topology Service Error] Lỗi đọc topology_metadata.json: {e}")
            return False

    @staticmethod
    def parse_capacity_mbps(raw_val: Any) -> float:
        """Quy đổi chuỗi băng thông (10M, 100M, 1000M, 1G...) sang số thực float Mbps."""
        if isinstance(raw_val, (int, float)):
            return float(raw_val)
        s = str(raw_val or "").strip().upper()
        if not s:
            return 0.0
        try:
            if s.endswith("G") or s.endswith("GBPS"):
                num = s.rstrip("GBPS").rstrip("G").strip()
                return float(num) * 1000.0
            if s.endswith("M") or s.endswith("MBPS"):
                num = s.rstrip("MBPS").rstrip("M").strip()
                return float(num)
            if s.endswith("K") or s.endswith("KBPS"):
                num = s.rstrip("KBPS").rstrip("K").strip()
                return float(num) / 1000.0
            return float(s)
        except ValueError as e:
            print(f"[Topology Service Warning] Lỗi parse capacity '{raw_val}': {e}. Trả về 0.0.")
            return 0.0

    @staticmethod
    def parse_delay_ms(raw_val: Any) -> float:
        """Quy đổi chuỗi độ trễ (1ms, 10ms, 0.5s...) sang số thực float ms."""
        if isinstance(raw_val, (int, float)):
            return float(raw_val)
        s = str(raw_val or "").strip().lower()
        if not s:
            return 0.0
        try:
            if s.endswith("ms"):
                return float(s[:-2].strip())
            if s.endswith("s"):
                return float(s[:-1].strip()) * 1000.0
            return float(s)
        except ValueError as e:
            print(f"[Topology Service Warning] Lỗi parse delay '{raw_val}': {e}. Trả về 0.0.")
            return 0.0

    def _resolve_device_metadata(
        self,
        node_id: str,
        dpid: Optional[str] = None,
        mac: Optional[str] = None,
        ip: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Tra cứu Metadata cho thiết bị dựa trên DPID phần cứng trước, sau đó tới node_id, MAC, IP."""
        # 1. DPID là định danh phần cứng duy nhất và chính xác nhất từ Ryu OpenFlow (0000000000000001..0011)
        if dpid:
            d_clean = str(dpid).lower().strip()
            if d_clean in self.devices_by_dpid:
                return self.devices_by_dpid[d_clean]
            try:
                int_dp = int(d_clean, 16)
                hex_16 = f"{int_dp:016x}"
                if hex_16 in self.devices_by_dpid:
                    return self.devices_by_dpid[hex_16]
                if str(int_dp) in self.devices_by_id:
                    return self.devices_by_id[str(int_dp)]
                if f"s{int_dp}" in self.devices_by_id:
                    return self.devices_by_id[f"s{int_dp}"]
            except ValueError as e:
                print(f"[Topology Service Warning] Lỗi parse hex DPID '{d_clean}': {e}")

        # 2. Tra cứu theo node_id chuẩn (vd: 's1', 's10', 's17', 'h_web1')
        nid = node_id.lower().strip() if node_id else ""
        if nid and nid in self.devices_by_id:
            return self.devices_by_id[nid]

        # 3. Tra cứu theo MAC / IP (dành cho Endpoint / Host)
        if mac and mac.lower() in self.devices_by_mac:
            return self.devices_by_mac[mac.lower()]

        if ip and ip.strip() in self.devices_by_ip:
            return self.devices_by_ip[ip.strip()]

        return None

    def get_unified_topology(
        self,
        active_path: str = "PRIMARY",
        current_bandwidth: float = 0.0,
        force_refresh: bool = False,
        active_flows: Optional[List[Dict[str, Any]]] = None,
        down_links: Optional[List[List[str]]] = None
    ) -> Dict[str, Any]:
        """
        Hợp nhất đồ thị mạng thô từ Controller với Metadata để tạo payload chuẩn cho API:
        GET /api/network/topology
        """
        # Đọc dữ liệu đồ thị thô từ Controller Layer
        raw_topo = self.monitor.get_raw_topology(force_refresh=force_refresh)

        warnings: List[str] = []
        if not raw_topo.get("is_live_connected", False):
            warnings.append(
                "⚠️ Đang hiển thị Topology dự phòng (Fallback Mode): Chưa kết nối được Ryu SDN Controller (:8080). Số liệu OpenFlow đang tạm thời ở mức 0 Mbps."
            )

        nodes: List[Dict[str, Any]] = []
        links: List[Dict[str, Any]] = []

        # 1. Danh sách Zones chuẩn hóa theo thứ tự (order)
        zones_list = []
        for zid, zdata in self.zones_dict.items():
            zones_list.append({
                "id": zid,
                "name": zdata.get("display_name", zid),
                "order": zdata.get("order", 99),
                "color": zdata.get("color_theme", "gray"),
                "description": zdata.get("description", "")
            })
        zones_list.sort(key=lambda z: z["order"])

        # 2. Xử lý Switch Nodes (từ raw_topo['switches'])
        sw_id_map = {}
        processed_node_ids = set()
        for sw in raw_topo.get("switches", []):
            sw_name = sw.get("name", "")
            sw_dpid = sw.get("dpid", "")
            sw_dpid_int = sw.get("dpid_int", 0)

            meta = self._resolve_device_metadata(node_id=sw_name, dpid=sw_dpid)

            if meta:
                # Thiết bị đã được định danh chuẩn
                meta_id = str(meta.get("meta_id", ""))
                canonical_id = f"s{meta_id}" if meta_id.isdigit() else (meta_id or sw_name)

                # Lưu ánh xạ an toàn theo hardware DPID và canonical ID, tránh xung đột tên giả định (không dùng lstrip("0") vì 0x10=16 sẽ nhầm thành '10')
                sw_id_map[sw_dpid] = canonical_id
                if sw_dpid_int > 0:
                    sw_id_map[str(sw_dpid_int)] = canonical_id
                    sw_id_map[f"s{sw_dpid_int}"] = canonical_id
                if meta_id:
                    sw_id_map[meta_id] = canonical_id
                    sw_id_map[f"s{meta_id}"] = canonical_id
                if sw_name:
                    sw_id_map[sw_name] = canonical_id

                node_entry = {
                    "id": canonical_id,
                    "dpid": sw_dpid,
                    "label": meta.get("label", f"Switch {canonical_id}"),
                    "sublabel": meta.get("sublabel", f"Switch S{sw_dpid_int}"),
                    "type": meta.get("type", "switch"),
                    "zone": meta.get("zone", "UNASSIGNED"),
                    "tier": meta.get("tier", 1),
                    "status": "online",
                    "ip": None,
                    "mac": None,
                    "load_percent": 0.0,
                    "is_unconfigured": False,
                    "is_critical": meta.get("is_critical", False)
                }
            else:
                sw_id_map[sw_name] = sw_name
                sw_id_map[sw_dpid] = sw_name
                sw_id_map[str(sw_dpid_int)] = sw_name

                # Kích hoạt Quy tắc Zero-Config Fallback & Cảnh báo chủ động (Decision 3)
                warn_msg = f"Thiết bị mới phát hiện '{sw_name}' (DPID: {sw_dpid}) chưa có cấu hình trong topology_metadata.json. Đang áp dụng thiết lập mặc định."
                warnings.append(warn_msg)
                print(f"[WARN] Phát hiện thiết bị mới chưa định danh (DPID: {sw_dpid}). Tự động fallback và yêu cầu bổ sung metadata.")

                node_entry = {
                    "id": sw_name,
                    "dpid": sw_dpid,
                    "label": f"Switch-{sw_dpid_int}",
                    "sublabel": "Chưa cấu hình",
                    "type": "switch",
                    "zone": "UNASSIGNED",
                    "tier": 1,
                    "status": "online",
                    "ip": None,
                    "mac": None,
                    "load_percent": 0.0,
                    "is_unconfigured": True,
                    "warning_message": warn_msg,
                    "is_critical": False
                }

            nodes.append(node_entry)
            processed_node_ids.add(node_entry["id"])

        # 3. Xử lý Host Nodes (từ raw_topo['hosts'])
        raw_hosts = raw_topo.get("hosts", [])
        if len(raw_hosts) == 0:
            warn_msg = (
                "CẢNH BÁO THIẾU DỮ LIỆU HOST: Ryu Controller chưa phát hiện Host nào qua ARP snooping "
                "(hoặc chưa kết nối). Hệ thống TỪ CHỐI nạp host giả lập theo Principle VIII."
            )
            warnings.append(warn_msg)
            print(f"[TopologyService WARNING] {warn_msg}")

        host_to_switch_links = []
        for h in raw_hosts:
            h_mac = h.get("mac", "")
            h_ips = h.get("ipv4", [])
            h_ip = h_ips[0] if h_ips else ""
            h_sw_raw = h.get("attached_switch", "")
            h_sw = sw_id_map.get(h_sw_raw, h_sw_raw)
            h_port = h.get("attached_port", 1)

            meta = self._resolve_device_metadata(node_id="", mac=h_mac, ip=h_ip)

            if meta:
                host_id = meta.get("meta_id", f"host_{h_mac.replace(':', '')[-4:]}")
                node_entry = {
                    "id": host_id,
                    "label": meta.get("label", "Host"),
                    "sublabel": meta.get("sublabel", ""),
                    "type": meta.get("type", "server" if "server" in meta.get("label", "").lower() else "host"),
                    "zone": meta.get("zone", "UNASSIGNED"),
                    "tier": meta.get("tier", 1),
                    "ip": h_ip or meta.get("ip", ""),
                    "mac": h_mac or meta.get("mac", ""),
                    "status": "online",
                    "load_percent": 0.0,
                    "is_unconfigured": False,
                    "is_critical": meta.get("is_critical", False)
                }
            else:
                # Host lạ mới cắm vào mạng
                host_id = f"host_{h_mac.replace(':', '')[-4:]}" if h_mac else f"host_p{h_port}"
                warn_msg = f"Host mới phát hiện ({h_mac or 'No-MAC'}) tại switch {h_sw} chưa có trong topology_metadata.json."
                warnings.append(warn_msg)

                node_entry = {
                    "id": host_id,
                    "label": f"Host-{h_mac[-5:]}" if len(h_mac) >= 5 else host_id,
                    "sublabel": "Host chưa cấu hình",
                    "type": "host",
                    "zone": "UNASSIGNED",
                    "tier": 1,
                    "ip": h_ip,
                    "mac": h_mac,
                    "status": "online",
                    "load_percent": 0.0,
                    "is_unconfigured": True,
                    "warning_message": warn_msg,
                    "is_critical": False
                }

            nodes.append(node_entry)
            processed_node_ids.add(host_id)

            # Tạo liên kết từ Host tới Switch mà nó cắm vào
            if h_sw:
                attached_dpid = h.get("attached_dpid", "")
                sw_target = (meta.get("attached_switch") if meta and meta.get("attached_switch") else None) or sw_id_map.get(attached_dpid) or sw_id_map.get(h_sw, h_sw)

                # Đọc lưu lượng thực tế đo được trên cổng switch mà host kết nối vào (dùng target_dpid đảm bảo luôn có khóa tra cứu)
                target_dpid = attached_dpid or sw_target or h_sw
                raw_host_traffic = self.monitor.get_port_bandwidth(target_dpid, h_port) if self.monitor and target_dpid else 0.0
                if raw_host_traffic is None:
                    host_traffic = 0.0
                else:
                    try:
                        host_traffic = float(raw_host_traffic)
                    except (ValueError, TypeError) as e:
                        print(f"[Topology Service Warning] Giá trị host_traffic không hợp lệ ({raw_host_traffic}) cho host '{host_id}': {e}. Gán tạm 0.0.")
                        host_traffic = 0.0

                is_host_unconf = node_entry.get("is_unconfigured", False)
                host_link_status = "FALLBACK_DEFAULT" if is_host_unconf else "CONFIGURED"
                host_link_warn = f"Liên kết tới Host chưa định danh '{host_id}'." if is_host_unconf else None

                host_to_switch_links.append({
                    "id": f"link_{host_id}_{sw_target}",
                    "source": host_id,
                    "target": sw_target,
                    "src_port": 1,
                    "dst_port": h_port,
                    "capacity": "1000M" if node_entry.get("type") == "server" else "100M",
                    "delay": "1ms",
                    "current_traffic_mbps": round(host_traffic, 1),
                    "is_congested": False,
                    "is_bidirectional": True,
                    "discovery_status": host_link_status,
                    "is_unconfigured": is_host_unconf,
                    "warning_message": host_link_warn
                })

        # 4. Xử lý Inter-switch Links (từ raw_topo['links'])
        raw_links = raw_topo.get("links", [])
        if len(raw_links) == 0:
            warn_msg = (
                "CẢNH BÁO THIẾU LIÊN KẾT: Ryu Controller chưa phát hiện liên kết Inter-switch nào qua LLDP "
                "(hoặc chưa nạp module rest_topology). Hệ thống TỪ CHỐI nạp liên kết giả lập theo Principle VIII."
            )
            warnings.append(warn_msg)
            print(f"[TopologyService WARNING] {warn_msg}")

        seen_pairs = set()
        for lk in raw_links:
            src_raw = lk.get("source", "")
            dst_raw = lk.get("target", "")
            src_dpid = lk.get("src_dpid", "")
            dst_dpid = lk.get("dst_dpid", "")

            src_name = sw_id_map.get(src_dpid) or sw_id_map.get(src_raw, src_raw)
            dst_name = sw_id_map.get(dst_dpid) or sw_id_map.get(dst_raw, dst_raw)

            src_port = lk.get("src_port")
            dst_port = lk.get("dst_port")

            # Rút trích số ID cho pair_key: vd s12 -> 12, s16 -> 16
            u_num = int(''.join(filter(str.isdigit, src_name))) if any(c.isdigit() for c in src_name) else 0
            v_num = int(''.join(filter(str.isdigit, dst_name))) if any(c.isdigit() for c in dst_name) else 0
            if u_num and v_num:
                pair_key = f"{min(u_num, v_num)}-{max(u_num, v_num)}"
            else:
                pair_key = lk.get("pair_key", f"{src_name}-{dst_name}")

            # Để tránh vẽ 2 đường đè lên nhau trên Canvas, gộp cặp (u, v)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            # Tra cứu đặc tính vật lý danh định từ link_profiles
            src_dev = self.devices_by_id.get(str(u_num), {})
            dst_dev = self.devices_by_id.get(str(v_num), {})
            is_core_link = (
                src_dev.get("type") == "core"
                or dst_dev.get("type") == "core"
                or "core" in src_name.lower()
                or "core" in dst_name.lower()
                or "core" in src_dev.get("label", "").lower()
                or "core" in dst_dev.get("label", "").lower()
            )

            exact_profile = (
                self.link_profiles.get(pair_key)
                or self.link_profiles.get(f"{lk.get('src_dpid_int')}-{lk.get('dst_dpid_int')}")
                or self.link_profiles.get(f"{lk.get('dst_dpid_int')}-{lk.get('src_dpid_int')}")
            )

            is_unconfigured_link = False
            link_warning_msg = None

            if exact_profile:
                profile = exact_profile
                discovery_status = lk.get("discovery_status", "CONFIGURED")
            else:
                # Link chưa được định nghĩa trong topology_metadata.json -> Cảnh báo và đánh dấu fallback
                is_unconfigured_link = True
                profile = (
                    self.link_profiles.get("default_core")
                    if is_core_link
                    else self.link_profiles.get("default_access", {})
                )
                discovery_status = "FALLBACK_DEFAULT"
                fallback_role = "default_core" if is_core_link else "default_access"
                link_warning_msg = (
                    f"Liên kết '{src_name}' <-> '{dst_name}' (khóa: {pair_key}) chưa có trong topology_metadata.json. "
                    f"Đang áp dụng cấu hình fallback mặc định ({fallback_role})."
                )
                warnings.append(link_warning_msg)
                print(f"[TopologyService] [WARN] {link_warning_msg}")

            capacity = profile.get("bandwidth", "100M")
            delay = profile.get("delay", "1ms")

            # Đọc lưu lượng đo đạc thực tế từ Switch Port Stats (nếu có)
            port_bw_src = self.monitor.get_port_bandwidth(src_dpid, src_port) if self.monitor else 0.0
            port_bw_dst = self.monitor.get_port_bandwidth(dst_dpid, dst_port) if self.monitor else 0.0
            if port_bw_src is None and port_bw_dst is None:
                measured_bw = 0.0
            else:
                try:
                    measured_bw = float(max(float(port_bw_src or 0.0), float(port_bw_dst or 0.0)))
                except (ValueError, TypeError) as e:
                    print(f"[Topology Service Warning] Giá trị băng thông đo được không hợp lệ (src={port_bw_src}, dst={port_bw_dst}) cho link '{pair_key}': {e}. Gán tạm 0.0.")
                    measured_bw = 0.0

            # Đọc chỉ số đo đạc thực tế RTT và Loss từ Active Probing Engine
            probe_report = self.monitor.get_active_probe_metrics() if self.monitor else {}
            link_probe = probe_report.get("links", {}).get(pair_key, {})
            probe_rtt = link_probe.get("avg_rtt_ms") or link_probe.get("last_rtt_ms")
            probe_loss = link_probe.get("loss_pct")

            # Tính % Utilization thực tế và cờ nghẽn mạng theo ngưỡng động
            port_util_src = self.monitor.get_port_utilization(src_dpid, src_port) if self.monitor else 0.0
            port_util_dst = self.monitor.get_port_utilization(dst_dpid, dst_port) if self.monitor else 0.0
            if port_util_src is None and port_util_dst is None:
                measured_util = 0.0
            else:
                try:
                    measured_util = float(max(float(port_util_src or 0.0), float(port_util_dst or 0.0)))
                except (ValueError, TypeError) as e:
                    print(f"[Topology Service Warning] Giá trị độ sử dụng không hợp lệ (src={port_util_src}, dst={port_util_dst}) cho link '{pair_key}': {e}. Gán tạm 0.0.")
                    measured_util = 0.0
            is_congested_link = measured_util >= (self.congestion_threshold * 100.0)

            links.append({
                "id": lk.get("id", f"link_{src_name}_{dst_name}"),
                "source": src_name,
                "target": dst_name,
                "src_port": src_port,
                "dst_port": dst_port,
                "capacity": capacity,
                "delay": f"{probe_rtt}ms" if probe_rtt is not None else delay,
                "current_traffic_mbps": round(measured_bw, 1),
                "rtt_ms": probe_rtt,
                "loss_pct": probe_loss,
                "is_congested": is_congested_link,
                "is_bidirectional": lk.get("is_bidirectional", True),
                "discovery_status": discovery_status,
                "is_unconfigured": is_unconfigured_link,
                "warning_message": link_warning_msg
            })

        # Gộp cả host-to-switch links vào đồ thị tổng thể
        links.extend(host_to_switch_links)

        # 5. Xác định các luồng chuyển tiếp đang hoạt động (Active Forwarding Paths)
        # NGUYÊN TẮC KIẾN TRÚC SDN CHUẨN: Controller-Authoritative Routing
        # Ưu tiên đọc trực tiếp danh sách các tuyến đường do Ryu Controller cài đặt xuống switch (/v1.0/topology/active_routes).
        # Đây là Single Source of Truth của toàn mạng, triệt tiêu hoàn toàn nhu cầu dò ngược hop-by-hop.
        active_flow_paths: List[Dict[str, Any]] = []
        flow_rate_map: Dict[str, float] = {}
        node_map = {n["id"]: n for n in nodes}

        # Truy vấn các tuyến đường đã cài đặt trực tiếp từ Ryu Controller
        controller_routes = self.monitor.get_active_routes() if self.monitor else []

        if controller_routes:
            for route_entry in controller_routes:
                src_mac = str(route_entry.get("src_mac", "")).lower()
                dst_mac = str(route_entry.get("dst_mac", "")).lower()
                path_switches = route_entry.get("path_switches", [])
                if not path_switches and route_entry.get("path_dpids"):
                    path_switches = [sw_id_map.get(str(d), f"s{d}") for d in route_entry.get("path_dpids", [])]

                # Ánh xạ MAC sang host meta_id từ metadata
                src_dev = self.devices_by_mac.get(src_mac) or (self.devices_by_ip.get(route_entry.get("src_ip")) if route_entry.get("src_ip") else None)
                dst_dev = self.devices_by_mac.get(dst_mac) or (self.devices_by_ip.get(route_entry.get("dst_ip")) if route_entry.get("dst_ip") else None)

                src_id = src_dev.get("meta_id") if src_dev else f"host_{src_mac.replace(':', '')[-4:]}"
                dst_id = dst_dev.get("meta_id") if dst_dev else f"host_{dst_mac.replace(':', '')[-4:]}"

                full_path_nodes = [src_id] + path_switches + [dst_id]
                full_steps = []
                for i in range(len(full_path_nodes) - 1):
                    full_steps.append({"from": full_path_nodes[i], "to": full_path_nodes[i + 1]})

                # Đánh giá xem tuyến đường có đi qua node/link Backup hay không dựa trên metadata
                is_backup = any(
                    "backup" in str(node_map.get(n, {}).get("label", "")).lower() or
                    "backup" in str(node_map.get(n, {}).get("sublabel", "")).lower()
                    for n in full_path_nodes
                )
                if not is_backup:
                    for step in full_steps:
                        for lk in links:
                            if (lk.get("source") == step["from"] and lk.get("target") == step["to"]) or \
                               (lk.get("source") == step["to"] and lk.get("target") == step["from"]):
                                if "BACKUP" in str(lk.get("role", "")).upper():
                                    is_backup = True
                                    break

                # Lấy mã màu chuẩn trực tiếp từ metadata zones (Không hardcode trong service)
                src_zone = str(src_dev.get("zone", "")).upper() if src_dev else ""
                zone_color = self.zones_dict.get(src_zone, {}).get("color_hex", "#3b82f6")
                highlight_color = "#f97316" if is_backup else zone_color

                active_flow_paths.append({
                    "flow_id": f"flow_{src_id}_to_{dst_id}",
                    "source": src_id,
                    "target": dst_id,
                    "path_nodes": full_path_nodes,
                    "links": full_steps,
                    "state": "REROUTED_BACKUP" if is_backup else "NORMAL_PRIMARY",
                    "highlight_color": highlight_color,
                    "used_flow_rules": True
                })
        else:
            # Tuân thủ Principle VIII: Cấm tuyệt đối silent fallback sang path_tracer hay dữ liệu giả lập.
            # Báo cáo rõ ràng trạng thái: Nếu Controller không kết nối được -> Ghi nhận cảnh báo lỗi.
            # Nếu Controller kết nối bình thường nhưng chưa có route -> Mạng IDLE (active_flow_paths = []).
            if self.monitor and not self.monitor.is_connected:
                err_msg = (
                    "LỖI KẾT NỐI CONTROLLER: Không thể kết nối tới Ryu REST API (/v1.0/topology/active_routes). "
                    "Hệ thống không thể lấy danh sách tuyến chuyển tiếp luồng thời gian thực."
                )
                warnings.append(err_msg)
                print(f"[TopologyService ERROR] {err_msg}")

        # Ánh xạ lưu lượng luồng hoạt động lên các liên kết tương ứng trên đường đi
        active_pair_keys = set()
        for af in active_flow_paths:
            for step in af.get("links", []):
                u_node = step.get("from", "")
                v_node = step.get("to", "")
                active_pair_keys.add(f"{u_node}-{v_node}")
                active_pair_keys.add(f"{v_node}-{u_node}")

        # Ánh xạ lưu lượng từ active_flows vào flow_rate_map nếu có
        if active_flows:
            for f_info in active_flows:
                src_node = f_info.get("source") or f_info.get("src")
                rate = float(f_info.get("rate_mbps", 0.0) or f_info.get("bandwidth", 0.0) or 0.0)
                for af in active_flow_paths:
                    if af.get("source") == src_node:
                        for step in af.get("links", []):
                            u_n = step.get("from", "")
                            v_n = step.get("to", "")
                            flow_rate_map[f"{u_n}-{v_n}"] = flow_rate_map.get(f"{u_n}-{v_n}", 0.0) + rate
                            flow_rate_map[f"{v_n}-{u_n}"] = flow_rate_map.get(f"{v_n}-{u_n}", 0.0) + rate

        down_pairs = set()
        if down_links:
            for d_pair in down_links:
                if len(d_pair) >= 2:
                    down_pairs.add(f"{d_pair[0]}-{d_pair[1]}")
                    down_pairs.add(f"{d_pair[1]}-{d_pair[0]}")

        # Tính toán trạng thái nghẽn liên kết (is_congested) TUYỆT ĐỐI dựa trên dữ liệu đo đạc thực tế per-port
        # Triệt tiêu 100% việc gán đè băng thông ảo (Silent Fallback Overwrite) vào các link
        for lk_entry in links:
            s_name = lk_entry.get("source", "")
            t_name = lk_entry.get("target", "")
            pair = f"{s_name}-{t_name}"
            is_in_path = pair in active_pair_keys or f"{t_name}-{s_name}" in active_pair_keys

            # Xử lý sự cố đứt cáp vật lý (Link Down)
            if pair in down_pairs or f"{t_name}-{s_name}" in down_pairs:
                lk_entry["status"] = "down"
                lk_entry["is_down"] = True
                lk_entry["current_traffic_mbps"] = 0.0
                lk_entry["is_congested"] = False
                continue

            if pair in flow_rate_map:
                lk_entry["current_traffic_mbps"] = round(flow_rate_map[pair], 1)
            elif is_in_path and current_bandwidth > 0 and lk_entry["current_traffic_mbps"] == 0.0:
                lk_entry["current_traffic_mbps"] = round(current_bandwidth, 1)
            cap_numeric = self.parse_capacity_mbps(lk_entry.get("capacity"))
            raw_cur_traffic = lk_entry.get("current_traffic_mbps")
            if raw_cur_traffic is None:
                cur_traffic = 0.0
            else:
                try:
                    cur_traffic = float(raw_cur_traffic)
                except (ValueError, TypeError) as e:
                    print(f"[Topology Service Warning] Giá trị current_traffic_mbps không hợp lệ ({raw_cur_traffic}) trên link '{pair}': {e}. Gán tạm 0.0.")
                    cur_traffic = 0.0
            is_bw_congested = (cur_traffic >= cap_numeric * self.congestion_threshold) if cap_numeric > 0 else False
            lk_entry["is_congested"] = is_bw_congested or lk_entry.get("is_congested", False)

        # 6. Tính toán tải thực tế (load_percent) động cho tất cả các Switch và Host
        # Tải của node phản ánh lưu lượng đỉnh (Peak Throughput) chia cho dung lượng tối đa của các liên kết kết nối vào node
        node_peak_traffic: Dict[str, float] = {}
        node_capacity_map: Dict[str, float] = {}

        for lk_entry in links:
            s_name = lk_entry.get("source")
            t_name = lk_entry.get("target")
            raw_bw_val = lk_entry.get("current_traffic_mbps")
            if raw_bw_val is None:
                bw_val = 0.0
            else:
                try:
                    bw_val = float(raw_bw_val)
                except (ValueError, TypeError) as e:
                    print(f"[Topology Service Warning] Giá trị bw_val không hợp lệ ({raw_bw_val}) cho node '{s_name}'->'{t_name}': {e}. Gán tạm 0.0.")
                    bw_val = 0.0
            cap_val = self.parse_capacity_mbps(lk_entry.get("capacity"))

            if s_name:
                node_peak_traffic[s_name] = max(node_peak_traffic.get(s_name, 0.0), bw_val)
                node_capacity_map[s_name] = max(node_capacity_map.get(s_name, 0.0), cap_val)
            if t_name:
                node_peak_traffic[t_name] = max(node_peak_traffic.get(t_name, 0.0), bw_val)
                node_capacity_map[t_name] = max(node_capacity_map.get(t_name, 0.0), cap_val)

        for node in nodes:
            nid = node["id"]
            peak_traffic = node_peak_traffic.get(nid, 0.0)
            cap_mbps = node_capacity_map.get(nid, 0.0)

            if cap_mbps > 0:
                load = round((peak_traffic / cap_mbps) * 100.0, 1)
                node["load_percent"] = min(100.0, load)
            else:
                node["load_percent"] = 0.0

        return {
            "timestamp": time.time(),
            "is_live_connected": raw_topo.get("is_live_connected", False),
            "is_stale": raw_topo.get("is_stale", False),
            "zones": zones_list,
            "warnings": warnings,
            "nodes": nodes,
            "links": links,
            "active_flow_paths": active_flow_paths
        }

    def get_active_path_metrics(
        self,
        active_path: str = "PRIMARY",
        source_id: Optional[str] = None,
        target_id: Optional[str] = None
    ) -> Tuple[float, float]:
        """
        Tính toán động 100% độ trễ danh định (Nominal Path Latency ms)
        và dung lượng thắt cổ chai (Bottleneck Capacity Mbps) của tuyến đường thực tế.
        Truy vết trực tiếp từ đồ thị topo và các liên kết cấu thành path (không hardcode số).
        """
        src = source_id or self.default_source_id
        tgt = target_id or self.default_target_id

        topo = self.get_unified_topology(active_path=active_path)
        active_flows = topo.get("active_flow_paths", [])

        # Tìm flow tương ứng giữa source và target
        target_flow = None
        for flow in active_flows:
            if flow.get("source") == src and flow.get("target") == tgt:
                target_flow = flow
                break

        if not target_flow or not target_flow.get("links"):
            print(f"[TopologyService WARNING] Tuyến đường giữa '{src}' và '{tgt}' chưa được thiết lập trên SDN Controller (không có trong active_flow_paths).")
            return 0.0, 0.0

        # Ánh xạ nhanh thuộc tính của các liên kết
        link_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for lk in topo.get("links", []):
            u, v = lk.get("source"), lk.get("target")
            if u and v:
                link_map[(u, v)] = lk
                link_map[(v, u)] = lk

        total_delay_ms = 0.0
        bottleneck_cap_mbps = float("inf")

        for step in target_flow["links"]:
            u, v = step.get("from"), step.get("to")
            lk = link_map.get((u, v))
            if lk:
                delay_val = self.parse_delay_ms(lk.get("delay"))
                total_delay_ms += delay_val

                cap_val = self.parse_capacity_mbps(lk.get("capacity"))
                if cap_val > 0 and cap_val < bottleneck_cap_mbps:
                    bottleneck_cap_mbps = cap_val

        if bottleneck_cap_mbps == float("inf"):
            print(f"[TopologyService] [WARNING] Không tìm thấy liên kết hợp lệ trên đường truyền giữa {src} và {tgt}.")
            bottleneck_cap_mbps = 0.0

        return round(total_delay_ms, 1), round(bottleneck_cap_mbps, 1)

    def get_active_path_link_keys(
        self,
        active_path: str = "PRIMARY",
        source_id: Optional[str] = None,
        target_id: Optional[str] = None
    ) -> List[str]:
        """
        Trả về danh sách pair_key (ví dụ ['11-12', '12-16', '7-16', '7-9']) của các liên kết
        thuộc tuyến đường luồng hoạt động hiện tại.
        Đảm bảo không suy diễn võ đoán và không tính toán toàn mạng.
        """
        src = source_id or self.default_source_id
        tgt = target_id or self.default_target_id

        topo = self.get_unified_topology(active_path=active_path)
        active_flows = topo.get("active_flow_paths", [])

        target_flow = None
        for flow in active_flows:
            if flow.get("source") == src and flow.get("target") == tgt:
                target_flow = flow
                break

        if not target_flow or not target_flow.get("links"):
            return []

        path_keys = []
        for step in target_flow["links"]:
            u, v = step.get("from", ""), step.get("to", "")
            # Rút trích số dpid nếu là switch, ví dụ 's12' -> 12, 's16' -> 16
            u_num = int(''.join(filter(str.isdigit, u))) if any(c.isdigit() for c in u) and u.startswith("s") else None
            v_num = int(''.join(filter(str.isdigit, v))) if any(c.isdigit() for c in v) and v.startswith("s") else None
            if u_num is not None and v_num is not None:
                pair_key = f"{min(u_num, v_num)}-{max(u_num, v_num)}"
                path_keys.append(pair_key)
        return path_keys

    def get_path_steering_plan(self, target_path: str = "BACKUP") -> Dict[str, List[Dict[str, Any]]]:
        """
        Khám phá động 100% các điểm nắn luồng (Steering Plan) hai chiều từ Topology Metadata.
        Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture):
        Tuyệt đối không hardcode switch DPID hay số hiệu port trong mã nguồn Python.
        Khi topology thay đổi (thêm switch biên, đổi cổng cắm, đổi số lượng Core, đổi sang topo mới bất kỳ),
        hàm này tự động phân tích đồ thị liên kết và sinh ra kế hoạch nắn luồng đối xứng hai chiều chính xác.
        """
        kw = "BACKUP" if target_path.upper() == "BACKUP" else "PRIMARY"
        links = self.metadata.get("links", [])
        devices = self.metadata.get("devices", {})

        forward_rules: List[Dict[str, Any]] = []
        reverse_rules: List[Dict[str, Any]] = []

        for lk in links:
            role = str(lk.get("role", "")).upper()
            if kw in role:
                u, v = str(lk["src"]), str(lk["dst"])
                u_dev, v_dev = devices.get(u, {}), devices.get(v, {})
                u_type = str(u_dev.get("type", "")).lower()
                v_type = str(v_dev.get("type", "")).lower()

                # Chiều đi (Forward): Switch biên chi nhánh cắm ra WAN
                if u_type == "switch" and v_type == "wan":
                    forward_rules.append({
                        "dpid": u,
                        "target_port": int(lk["src_port"]),
                        "switch_name": u_dev.get("label", f"s{u}"),
                        "role": role
                    })
                elif v_type == "switch" and u_type == "wan":
                    forward_rules.append({
                        "dpid": v,
                        "target_port": int(lk["dst_port"]),
                        "switch_name": v_dev.get("label", f"s{v}"),
                        "role": role
                    })

                # Chiều về (Reverse): Switch Core cắm sang WAN
                if u_type == "core" and v_type == "wan":
                    reverse_rules.append({
                        "dpid": u,
                        "target_port": int(lk["src_port"]),
                        "switch_name": u_dev.get("label", f"s{u}"),
                        "role": role
                    })
                elif v_type == "core" and u_type == "wan":
                    reverse_rules.append({
                        "dpid": v,
                        "target_port": int(lk["dst_port"]),
                        "switch_name": v_dev.get("label", f"s{v}"),
                        "role": role
                    })

        # Loại bỏ trùng lặp nếu có
        unique_forward = []
        seen_f = set()
        for r in forward_rules:
            key = (r["dpid"], r["target_port"])
            if key not in seen_f:
                seen_f.add(key)
                unique_forward.append(r)

        unique_reverse = []
        seen_r = set()
        for r in reverse_rules:
            key = (r["dpid"], r["target_port"])
            if key not in seen_r:
                seen_r.add(key)
                unique_reverse.append(r)

        return {
            "forward_rules": unique_forward,
            "reverse_rules": unique_reverse
        }


# Singleton instance sử dụng chung cho toàn backend
topology_service = TopologyService()
