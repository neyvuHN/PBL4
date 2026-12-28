"""
Topology Service: Semantic Metadata Aggregator & Topology Resolver
Hợp nhất đồ thị vật lý thô từ Ryu Controller (LLDP, ARP) với cơ sở dữ liệu Metadata
(topology_metadata.json), áp dụng luật Zero-Config Fallback và xuất API chuẩn cho Frontend.
"""

import os
import json
import math
import time
import logging
import threading
from typing import Dict, Any, List, Optional, Tuple
from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor
from backend_ai.utils.topology_validator import parse_switch_dpid
from network.dpid_utils import reset_link_port_capacities, update_link_port_capacity

logger = logging.getLogger("backend_ai.services.topology")


class TopologyService:
    """Service chịu trách nhiệm giải mã và hợp nhất ngữ nghĩa mạng thời gian thực."""

    def __init__(
        self,
        metadata_path: Optional[str] = None,
        monitor: Optional[ControllerMonitor] = None
    ):
        if metadata_path is None:
            metadata_path = os.getenv("TOPOLOGY_METADATA_PATH")
            if not metadata_path:
                current_dir = os.path.dirname(os.path.abspath(__file__))
                metadata_path = os.path.join(current_dir, "..", "config", "topology_metadata.json")

        self.metadata_path = str(metadata_path)
        self.monitor = monitor or ControllerMonitor()
        self.metadata: Dict[str, Any] = {}
        self.devices_by_id: Dict[str, Any] = {}
        self.devices_by_dpid: Dict[str, Any] = {}
        self.devices_by_mac: Dict[str, Any] = {}
        self.devices_by_ip: Dict[str, Any] = {}
        self.links_by_pair: Dict[str, Any] = {}
        self.zones_dict: Dict[str, Any] = {}
        self.last_metadata_load: float = 0.0
        self.congestion_threshold: float = 0.0
        self.restore_threshold: float = 0.0
        self._scaling_lock = threading.Lock()
        self._scaled_link_capacities: Dict[str, float] = {}

        # Nạp dữ liệu metadata lần đầu
        self.load_metadata()

    def _canonical_pair_key(self, raw_u: Any, raw_v: Any) -> str:
        """Chuẩn hóa khóa định danh cặp đầu mút liên kết nhất quán với links_by_pair."""
        u_str = str(raw_u).strip()
        v_str = str(raw_v).strip()
        dpid_u = parse_switch_dpid(u_str, self.devices_by_id)
        dpid_v = parse_switch_dpid(v_str, self.devices_by_id)
        u = str(dpid_u) if dpid_u is not None else u_str
        v = str(dpid_v) if dpid_v is not None else v_str
        if u.isdigit() and v.isdigit():
            return f"{min(int(u), int(v))}-{max(int(u), int(v))}"
        return f"{min(u, v)}-{max(u, v)}"

    def _get_effective_link_capacity_mbps(self, lk: Dict[str, Any], pair_key: Optional[str] = None) -> float:
        """Lấy dung lượng hiệu lực (Mbps) ưu tiên runtime override nếu liên kết đang scale."""
        key = pair_key or self._canonical_pair_key(lk.get("src", ""), lk.get("dst", ""))
        with self._scaling_lock:
            override = self._scaled_link_capacities.get(key)
        if override is not None and override > 0.0:
            return float(override)
        return self.parse_capacity_mbps(lk.get("capacity") or lk.get("bandwidth", "0M"))

    def apply_scaled_link_capacities(self, target_links: List[Dict[str, Any]]) -> None:
        """Áp dụng runtime capacity overrides và đồng bộ sang _PORT_CAPACITY_MAP."""
        with self._scaling_lock:
            for item in target_links:
                pair_key = str(item.get("pair_key") or self._canonical_pair_key(item["src"], item["dst"]))
                rate_mbps = float(item["rate_mbps"])
                if rate_mbps <= 0.0:
                    raise ValueError(f"[TopologyService ERROR] rate_mbps phải > 0.0, nhận: {rate_mbps}")
                self._scaled_link_capacities[pair_key] = rate_mbps
                update_link_port_capacity(
                    src=item["src"],
                    src_port=int(item["src_port"]),
                    dst=item["dst"],
                    dst_port=int(item["dst_port"]),
                    rate_mbps=rate_mbps,
                )

    def clear_scaled_link_capacities(self, target_links: Optional[List[Dict[str, Any]]] = None) -> None:
        """Xóa runtime capacity overrides và khôi phục _PORT_CAPACITY_MAP về metadata gốc."""
        with self._scaling_lock:
            if target_links is None:
                self._scaled_link_capacities.clear()
                reset_link_port_capacities()
            else:
                for item in target_links:
                    pair_key = str(item.get("pair_key") or self._canonical_pair_key(item["src"], item["dst"]))
                    self._scaled_link_capacities.pop(pair_key, None)
                    base_bw = float(item["baseline_capacity_mbps"])
                    update_link_port_capacity(
                        src=item["src"],
                        src_port=int(item["src_port"]),
                        dst=item["dst"],
                        dst_port=int(item["dst_port"]),
                        rate_mbps=base_bw,
                    )

    def get_path_constituent_links(
        self,
        path_info: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Trả về danh sách liên kết thành phần kèm thông số gốc, runtime và scaling metadata."""
        devices = self.metadata.get("devices", {})
        raw_links = self.metadata.get("links", [])
        path_nodes = path_info.get("path_nodes") or []
        path_id = str(path_info.get("path_id", "")).strip()

        target_pair_keys: List[str] = []
        seen_keys = set()
        if len(path_nodes) >= 2:
            for i in range(len(path_nodes) - 1):
                pk = self._canonical_pair_key(path_nodes[i], path_nodes[i + 1])
                if pk not in seen_keys:
                    seen_keys.add(pk)
                    target_pair_keys.append(pk)
        elif path_id:
            for lk in raw_links:
                u_str = str(lk.get("src", "")).strip()
                v_str = str(lk.get("dst", "")).strip()
                u_dev = devices.get(u_str, {})
                v_dev = devices.get(v_str, {})
                if ("ip" in u_dev and "mac" in u_dev) or ("ip" in v_dev and "mac" in v_dev):
                    continue
                u_dpid = parse_switch_dpid(u_str, self.devices_by_id)
                v_dpid = parse_switch_dpid(v_str, self.devices_by_id)
                u_canon = str(u_dpid) if u_dpid is not None else u_str
                v_canon = str(v_dpid) if v_dpid is not None else v_str
                if path_id in (u_canon, v_canon, u_str, v_str):
                    pk = self._canonical_pair_key(u_canon, v_canon)
                    if pk not in seen_keys:
                        seen_keys.add(pk)
                        target_pair_keys.append(pk)

        links_by_canonical_key: Dict[str, Dict[str, Any]] = {}
        for lk in raw_links:
            src_s = str(lk.get("src", "")).strip()
            dst_s = str(lk.get("dst", "")).strip()
            if src_s and dst_s:
                links_by_canonical_key[self._canonical_pair_key(src_s, dst_s)] = lk

        constituents: List[Dict[str, Any]] = []
        for pk in target_pair_keys:
            lk = links_by_canonical_key.get(pk) or self.links_by_pair.get(pk)
            if not lk:
                continue
            base_bw = self.parse_capacity_mbps(lk.get("capacity") or lk.get("bandwidth", "0M"))
            eff_bw = self._get_effective_link_capacity_mbps(lk, pair_key=pk)
            raw_tiers = lk.get("scaling_tiers_mbps")
            tiers = [float(t) for t in raw_tiers] if isinstance(raw_tiers, list) else None
            raw_cost = lk.get("scaling_cost_per_mbps")
            cost_per_mbps = float(raw_cost) if raw_cost is not None else None
            constituents.append(
                {
                    "pair_key": pk,
                    "src": str(lk["src"]).strip(),
                    "src_port": int(lk["src_port"]),
                    "dst": str(lk["dst"]).strip(),
                    "dst_port": int(lk["dst_port"]),
                    "baseline_capacity_mbps": base_bw,
                    "effective_capacity_mbps": eff_bw,
                    "scaling_tiers_mbps": tiers,
                    "scaling_cost_per_mbps": cost_per_mbps,
                }
            )
        return constituents

    def get_path_scaling_summary(
        self,
        path_info: Dict[str, Any],
    ) -> Tuple[Optional[float], List[float]]:
        """Trả về (scaling_cost_per_mbps, common_scaling_tiers_mbps) của tuyến nếu hỗ trợ mở rộng."""
        constituents = self.get_path_constituent_links(path_info)
        scalable = [
            lk for lk in constituents
            if lk.get("scaling_tiers_mbps")
            and lk.get("scaling_cost_per_mbps") is not None
            and float(lk["scaling_cost_per_mbps"]) > 0.0
        ]
        if not scalable:
            return None, []

        common_ceiling = min(max(float(t) for t in lk["scaling_tiers_mbps"]) for lk in scalable)
        tier_sets = [
            {float(t) for t in lk["scaling_tiers_mbps"] if float(t) <= common_ceiling}
            for lk in scalable
        ]
        common_tiers = sorted(set.intersection(*tier_sets)) if tier_sets else []
        if not common_tiers:
            common_tiers = sorted(
                {float(t) for lk in scalable for t in lk["scaling_tiers_mbps"] if float(t) <= common_ceiling}
            )

        costs = [float(lk["scaling_cost_per_mbps"]) for lk in scalable]
        if all(math.isclose(c, costs[0], rel_tol=1e-6) for c in costs):
            summary_cost = round(costs[0], 4)
        else:
            summary_cost = round(sum(costs) / len(costs), 4)
        return summary_cost, common_tiers

    def update_path_scaling_costs(self, costs_by_path: Dict[str, Any]) -> Dict[str, float]:
        """Cập nhật nóng đơn giá scaling_cost_per_mbps cho các tuyến trong runtime metadata (Fail-Fast)."""
        if not isinstance(costs_by_path, dict) or not costs_by_path:
            raise ValueError("[TopologyService ERROR] scaling_costs phải là bản đồ {path_id: cost} khác rỗng.")

        validated: Dict[str, float] = {}
        for raw_pid, raw_cost in costs_by_path.items():
            pid = str(raw_pid).strip()
            if not pid:
                raise ValueError("[TopologyService ERROR] path_id trong scaling_costs không được rỗng.")
            if isinstance(raw_cost, bool):
                raise ValueError(f"[TopologyService ERROR] scaling_cost_per_mbps cho tuyến '{pid}' không hợp lệ: {raw_cost}")
            try:
                cost_val = float(raw_cost)
            except (TypeError, ValueError) as e:
                raise ValueError(
                    f"[TopologyService ERROR] scaling_cost_per_mbps cho tuyến '{pid}' phải là số thực: {e}"
                ) from e
            if not math.isfinite(cost_val) or cost_val <= 0.0:
                raise ValueError(
                    f"[TopologyService ERROR] scaling_cost_per_mbps cho tuyến '{pid}' phải > 0.0, nhận: {raw_cost}"
                )
            validated[pid] = round(cost_val, 4)

        transit_disc = self.discover_transit_paths()
        paths_map = transit_disc.get("paths", {}) or {}
        if not paths_map:
            for p in transit_disc.get("sorted_paths", []) or []:
                p_id = str(p.get("path_id", "")).strip()
                if p_id:
                    paths_map[p_id] = p

        pair_updates: Dict[str, float] = {}
        for pid, cost_val in validated.items():
            path_obj = paths_map.get(pid)
            if not path_obj:
                raise ValueError(f"[TopologyService ERROR] Không tìm thấy tuyến '{pid}' để cập nhật scaling_cost_per_mbps.")
            constituents = self.get_path_constituent_links(path_obj)
            scalable_pairs = [
                str(lk["pair_key"])
                for lk in constituents
                if lk.get("scaling_tiers_mbps") and lk.get("scaling_cost_per_mbps") is not None
            ]
            if not scalable_pairs:
                raise ValueError(f"[TopologyService ERROR] Tuyến '{pid}' không khai báo scaling_tiers_mbps/scaling_cost_per_mbps.")
            for pk in scalable_pairs:
                pair_updates[pk] = cost_val

        with self._scaling_lock:
            for lk in self.metadata.get("links", []):
                src_s = str(lk.get("src", "")).strip()
                dst_s = str(lk.get("dst", "")).strip()
                if not src_s or not dst_s:
                    continue
                pk = self._canonical_pair_key(src_s, dst_s)
                if pk in pair_updates:
                    lk["scaling_cost_per_mbps"] = pair_updates[pk]

            for lk_entry in self.links_by_pair.values():
                src_s = str(lk_entry.get("src", "")).strip()
                dst_s = str(lk_entry.get("dst", "")).strip()
                if not src_s or not dst_s:
                    continue
                pk = self._canonical_pair_key(src_s, dst_s)
                if pk in pair_updates:
                    lk_entry["scaling_cost_per_mbps"] = pair_updates[pk]

        logger.info(f"[TopologyService] Đã cập nhật nóng scaling_cost_per_mbps cho các tuyến: {validated}")
        return validated

    def set_congestion_threshold(self, threshold: float) -> None:
        """Cập nhật tỷ lệ ngưỡng cảnh báo nghẽn mạng trong runtime (Hot-Reloading)."""
        if 0.1 <= threshold <= 1.0:
            self.congestion_threshold = float(threshold)
            logger.info(f"[TopologyService] Đã cập nhật ngưỡng cảnh báo nghẽn link: {self.congestion_threshold * 100:.1f}%")

    def load_metadata(self) -> bool:
        """Đọc và lập chỉ mục nhanh (O(1)) cho tệp topology_metadata.json."""
        if not os.path.exists(self.metadata_path):
            logger.warning(f"[Topology Service Warning] Không tìm thấy tệp metadata tại: {self.metadata_path}")
            return False

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                self.metadata = json.load(f)

            self.zones_dict = self.metadata.get("zones", {})
            # Nguồn chân lý duy nhất (SSOT): Lập chỉ mục tra cứu trực tiếp từ mảng links
            # Tuân thủ Principle XI.6: Loại bỏ hoàn toàn .lstrip("s"), dùng parse_switch_dpid để chuẩn hóa an toàn
            self.links_by_pair.clear()
            for lk in self.metadata.get("links", []):
                raw_u = str(lk.get("src", "")).strip()
                raw_v = str(lk.get("dst", "")).strip()
                if not raw_u or not raw_v:
                    continue

                dpid_u = parse_switch_dpid(raw_u)
                dpid_v = parse_switch_dpid(raw_v)
                u = str(dpid_u) if dpid_u is not None else raw_u
                v = str(dpid_v) if dpid_v is not None else raw_v

                pair_k = (
                    f"{min(int(u), int(v))}-{max(int(u), int(v))}"
                    if u.isdigit() and v.isdigit()
                    else f"{min(u, v)}-{max(u, v)}"
                )
                lk_entry = dict(lk)
                # Chuẩn hóa trường bandwidth cho tương thích ngược
                if "capacity" in lk_entry and "bandwidth" not in lk_entry:
                    lk_entry["bandwidth"] = lk_entry["capacity"]
                self.links_by_pair[pair_k] = lk_entry
                self.links_by_pair[f"{u}-{v}"] = lk_entry
                self.links_by_pair[f"{v}-{u}"] = lk_entry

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
                        logger.warning(f"[Topology Service Warning] Không thể parse hex DPID '{d_raw}' cho thiết bị '{dev_key}': {e}")
                elif dev_key.isdigit():
                    int_val = int(dev_key)
                    self.devices_by_dpid[f"{int_val:016x}"] = dev_entry
                    self.devices_by_dpid[str(int_val)] = dev_entry

                # Chỉ mục theo mac / ip (nếu là host)
                if "mac" in dev_info:
                    self.devices_by_mac[dev_info["mac"].lower()] = dev_entry
                if "ip" in dev_info:
                    raw_ip = dev_info["ip"].strip()
                    self.devices_by_ip[raw_ip] = dev_entry
                    if "/" in raw_ip:
                        bare_ip = raw_ip.split("/")[0].strip()
                        self.devices_by_ip[bare_ip] = dev_entry

            # Nạp ngưỡng chính sách điều phối từ metadata (SSOT, Fail-Fast theo Principle VIII & X)
            if "policy_thresholds" not in self.metadata:
                raise KeyError("[TopologyService ERROR] 'policy_thresholds' bị thiếu trong metadata (Principle X)")
            policy_cfg = self.metadata["policy_thresholds"]
            if "congestion_ratio" not in policy_cfg or "restore_ratio" not in policy_cfg:
                raise KeyError("[TopologyService ERROR] 'congestion_ratio' hoặc 'restore_ratio' bị thiếu trong 'policy_thresholds'!")
            self.congestion_threshold = float(policy_cfg["congestion_ratio"])
            self.restore_threshold = float(policy_cfg["restore_ratio"])

            self.last_metadata_load = time.time()
            return True
        except Exception as e:
            logger.error(f"[Topology Service Error] Lỗi đọc topology_metadata.json: {e}", exc_info=True)
            return False

    def get_zone(self, node_or_ip: Any) -> str:
        """
        Tra cứu phân vùng mạng (Zone) của một thiết bị hoặc địa chỉ IP.
        Tra cứu động 100% từ cấu hình có thẩm quyền metadata (SSOT),
        tuyệt đối không hardcode chuỗi IP tĩnh hay tiền tố thiết bị (Principle VIII & X).
        """
        s = str(node_or_ip or "").strip()
        if not s:
            return "UNKNOWN"
        # 1. Tra cứu trực tiếp theo ID thiết bị
        if s in self.devices_by_id:
            return str(self.devices_by_id[s].get("zone", "UNKNOWN"))
        # 2. Tra cứu trực tiếp theo địa chỉ IP
        if s in self.devices_by_ip:
            return str(self.devices_by_ip[s].get("zone", "UNKNOWN"))
        # 3. Tra cứu không phân biệt hoa thường theo ID hoặc Label
        s_lower = s.lower()
        for k, dev in self.devices_by_id.items():
            if k.lower() == s_lower or str(dev.get("label", "")).lower() == s_lower:
                return str(dev.get("zone", "UNKNOWN"))
        # 4. Tra cứu theo dải subnet prefix từ các IP thiết bị đã biết trong metadata
        for dev_ip, dev in self.devices_by_ip.items():
            prefix = dev_ip.rsplit(".", 1)[0] + "."
            if s.startswith(prefix):
                return str(dev.get("zone", "UNKNOWN"))
        return "UNKNOWN"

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
            logger.warning(f"[Topology Service Warning] Lỗi parse capacity '{raw_val}': {e}. Trả về 0.0.")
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
            logger.warning(f"[Topology Service Warning] Lỗi parse delay '{raw_val}': {e}. Trả về 0.0.")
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
                logger.warning(f"[Topology Service Warning] Lỗi parse hex DPID '{d_clean}': {e}")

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
        # WARNING: HARDCODED / MOCK / FALLBACK - [DEPRECATED_PARAM]
        # Tham số active_path được giữ lại để tương thích ngược cho caller cũ trước Phase 5.
        # Logic nội bộ hiện tại hoàn toàn tự động phát hiện tuyến luồng từ Ryu Controller (Zero Hardcoding).
        active_path: str = "DEFAULT",
        current_bandwidth: float = 0.0,
        force_refresh: bool = False,
        active_flows: Optional[List[Dict[str, Any]]] = None,
        down_links: Optional[List[List[str]]] = None,
        routing_state: Optional[str] = None,
        steered_match: Optional[Dict[str, Any]] = None,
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
                "color_hex": zdata.get("color_hex"),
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

                if "type" not in meta:
                    raise KeyError(f"[TopologyService ERROR] Switch '{canonical_id}' thiếu thuộc tính bắt buộc 'type' trong metadata!")
                if "zone" not in meta:
                    raise KeyError(f"[TopologyService ERROR] Switch '{canonical_id}' thiếu thuộc tính bắt buộc 'zone' trong metadata!")
                if "tier" not in meta:
                    raise KeyError(f"[TopologyService ERROR] Switch '{canonical_id}' thiếu thuộc tính bắt buộc 'tier' trong metadata!")

                node_entry = {
                    "id": canonical_id,
                    "dpid": sw_dpid,
                    "label": meta.get("label", f"Switch {canonical_id}"),
                    "sublabel": meta.get("sublabel", f"Switch S{sw_dpid_int}"),
                    "type": meta["type"],
                    "zone": meta["zone"],
                    "tier": meta["tier"],
                    "status": "online",
                    "ip": None,
                    "mac": None,
                    "load_percent": 0.0,
                    "is_unconfigured": False,
                    "is_critical": meta.get("is_critical", False),
                    "color_hex": meta.get("color_hex")
                }
            else:
                sw_id_map[sw_name] = sw_name
                sw_id_map[sw_dpid] = sw_name
                sw_id_map[str(sw_dpid_int)] = sw_name

                # Kích hoạt Quy tắc Zero-Config Fallback & Cảnh báo chủ động (Decision 3)
                warn_msg = f"Thiết bị mới phát hiện '{sw_name}' (DPID: {sw_dpid}) chưa có cấu hình trong topology_metadata.json. Đang áp dụng thiết lập mặc định."
                warnings.append(warn_msg)
                logger.warning(f"[WARN] Phát hiện thiết bị mới chưa định danh (DPID: {sw_dpid}). Tự động fallback và yêu cầu bổ sung metadata.")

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
                    "is_critical": False,
                    "color_hex": None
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
            logger.warning(f"[TopologyService WARNING] {warn_msg}")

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
                if "type" not in meta:
                    raise KeyError(f"[TopologyService ERROR] Host '{host_id}' thiếu thuộc tính bắt buộc 'type' trong metadata!")
                if "zone" not in meta:
                    raise KeyError(f"[TopologyService ERROR] Host '{host_id}' thiếu thuộc tính bắt buộc 'zone' trong metadata!")
                if "bandwidth" not in meta:
                    raise KeyError(f"[TopologyService ERROR] Host '{host_id}' thiếu thuộc tính bắt buộc 'bandwidth' trong metadata!")

                node_entry = {
                    "id": host_id,
                    "label": meta.get("label", "Host"),
                    "sublabel": meta.get("sublabel", ""),
                    "type": meta["type"],
                    "zone": meta["zone"],
                    "tier": 1,
                    "ip": h_ip or meta.get("ip", ""),
                    "mac": h_mac or meta.get("mac", ""),
                    "status": "online",
                    "load_percent": 0.0,
                    "is_unconfigured": False,
                    "is_critical": meta.get("is_critical", False),
                    "color_hex": meta.get("color_hex")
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
                    "is_critical": False,
                    "color_hex": None
                }

            nodes.append(node_entry)
            processed_node_ids.add(host_id)

            # Tạo liên kết từ Host tới Switch mà nó cắm vào
            if h_sw:
                attached_dpid = h.get("attached_dpid", "")
                raw_attached_sw = (
                    str(meta["attached_switch"]).strip()
                    if (meta and meta.get("attached_switch"))
                    else ""
                )
                sw_target = (
                    (sw_id_map.get(raw_attached_sw, raw_attached_sw) if raw_attached_sw else None)
                    or sw_id_map.get(attached_dpid)
                    or sw_id_map.get(h_sw, h_sw)
                )

                # Đọc lưu lượng thực tế đo được trên cổng switch mà host kết nối vào (dùng target_dpid đảm bảo luôn có khóa tra cứu)
                target_dpid = attached_dpid or sw_target or h_sw
                raw_host_traffic = self.monitor.get_port_bandwidth(target_dpid, h_port) if self.monitor and target_dpid else 0.0
                if raw_host_traffic is None:
                    host_traffic = 0.0
                else:
                    try:
                        host_traffic = float(raw_host_traffic)
                    except (ValueError, TypeError) as e:
                        logger.warning(f"[Topology Service Warning] Giá trị host_traffic không hợp lệ ({raw_host_traffic}) cho host '{host_id}': {e}. Gán tạm 0.0.")
                        host_traffic = 0.0

                is_host_unconf = node_entry.get("is_unconfigured", False)
                host_link_status = "UNCONFIGURED" if is_host_unconf else "CONFIGURED"
                host_link_warn = f"Liên kết tới Host chưa định danh '{host_id}'." if is_host_unconf else None

                # Tra cứu liên kết Host-to-Switch trực tiếp từ SSOT self.links_by_pair
                # Tuân thủ Principle X (SSOT Architecture Discipline) & Principle VIII.1 (No Hardcoding)
                link_meta = None
                for sw_candidate in (sw_target, raw_attached_sw):
                    if sw_candidate and not link_meta:
                        link_meta = (
                            self.links_by_pair.get(f"{host_id}-{sw_candidate}")
                            or self.links_by_pair.get(f"{sw_candidate}-{host_id}")
                        )

                if link_meta:
                    link_capacity = str(link_meta.get("capacity") or link_meta.get("bandwidth", "100M"))
                    link_delay = str(link_meta.get("delay", "1ms"))
                    if str(link_meta.get("src")) == host_id:
                        src_port = int(link_meta.get("src_port", 1))
                        dst_port = int(link_meta.get("dst_port", h_port))
                    else:
                        src_port = int(link_meta.get("dst_port", 1))
                        dst_port = int(link_meta.get("src_port", h_port))
                elif meta:
                    if "bandwidth" not in meta:
                        raise KeyError(f"[TopologyService ERROR] Host '{host_id}' thiếu thuộc tính bắt buộc 'bandwidth' trong metadata!")
                    link_capacity = str(meta["bandwidth"])
                    link_delay = "1ms"
                    src_port = 1
                    dst_port = h_port
                else:
                    # Thiết bị chưa cấu hình trong metadata: Tuyệt đối không phỏng đoán ngầm định '100M'/'1ms' (Principle VIII)
                    link_capacity = "0M"
                    link_delay = "0ms"
                    src_port = 1
                    dst_port = h_port

                host_to_switch_links.append({
                    "id": f"link_{host_id}_{sw_target}",
                    "source": host_id,
                    "target": sw_target,
                    "src_port": src_port,
                    "dst_port": dst_port,
                    "capacity": link_capacity,
                    "delay": link_delay,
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
            logger.warning(f"[TopologyService WARNING] {warn_msg}")

        # Đọc 1 lần báo cáo Active Probing RTT/Loss cho toàn bộ vòng lặp link (tránh lặp HTTP mỗi cạnh)
        probe_report = self.monitor.get_active_probe_metrics() if (self.monitor and raw_links) else {}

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

            # Chuẩn hóa Switch DPID sang số nguyên bằng tiện ích chuẩn của Tầng Backend (parse_switch_dpid)
            # Tuân thủ Principle IX & X: Loại bỏ hoàn toàn filter(str.isdigit) gây phân giải sai DPID hex OpenFlow.
            u_num = parse_switch_dpid(src_name, self.devices_by_id) or parse_switch_dpid(src_dpid, self.devices_by_id)
            v_num = parse_switch_dpid(dst_name, self.devices_by_id) or parse_switch_dpid(dst_dpid, self.devices_by_id)
            if u_num and v_num:
                pair_key = f"{min(u_num, v_num)}-{max(u_num, v_num)}"
            else:
                pair_key = lk.get("pair_key", f"{src_name}-{dst_name}")

            # Để tránh vẽ 2 đường đè lên nhau trên Canvas, gộp cặp (u, v)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            # Tra cứu đặc tính vật lý danh định từ mảng links (SSOT)
            src_dev = self.devices_by_id.get(str(u_num), {})
            dst_dev = self.devices_by_id.get(str(v_num), {})

            exact_profile = (
                self.links_by_pair.get(pair_key)
                or self.links_by_pair.get(f"{lk.get('src_dpid_int')}-{lk.get('dst_dpid_int')}")
                or self.links_by_pair.get(f"{lk.get('dst_dpid_int')}-{lk.get('src_dpid_int')}")
            )

            is_unconfigured_link = False
            link_warning_msg = None

            if exact_profile:
                profile = exact_profile
                discovery_status = lk.get("discovery_status", "CONFIGURED")
            else:
                # Link chưa được định nghĩa trong topology_metadata.json -> Cảnh báo
                is_unconfigured_link = True
                profile = {}
                discovery_status = "UNCONFIGURED"
                fallback_role = "unconfigured"
                link_warning_msg = (
                    f"Liên kết '{src_name}' <-> '{dst_name}' (khóa: {pair_key}) chưa có trong topology_metadata.json."
                )
                warnings.append(link_warning_msg)
                logger.warning(f"[TopologyService] [WARN] {link_warning_msg}")

            raw_cap = profile.get("capacity") or profile.get("bandwidth")
            raw_del = profile.get("delay")
            if is_unconfigured_link:
                capacity = "0M"
                delay = "0ms"
            else:
                if not raw_cap or not raw_del:
                    raise KeyError(f"[TopologyService Error] Liên kết {src_name} <-> {dst_name} thiếu capacity hoặc delay trong SSOT!")
                with self._scaling_lock:
                    scaled_cap = self._scaled_link_capacities.get(pair_key)
                if scaled_cap is not None and scaled_cap > 0.0:
                    capacity = f"{int(scaled_cap) if float(scaled_cap).is_integer() else round(float(scaled_cap), 2)}M"
                else:
                    capacity = str(raw_cap)
                delay = str(raw_del)

            # Đọc lưu lượng đo đạc thực tế từ Switch Port Stats (nếu có)
            port_bw_src = self.monitor.get_port_bandwidth(src_dpid, src_port) if self.monitor else 0.0
            port_bw_dst = self.monitor.get_port_bandwidth(dst_dpid, dst_port) if self.monitor else 0.0
            if port_bw_src is None and port_bw_dst is None:
                measured_bw = 0.0
            else:
                try:
                    measured_bw = float(max(float(port_bw_src or 0.0), float(port_bw_dst or 0.0)))
                except (ValueError, TypeError) as e:
                    logger.warning(f"[Topology Service Warning] Giá trị băng thông đo được không hợp lệ (src={port_bw_src}, dst={port_bw_dst}) cho link '{pair_key}': {e}. Gán tạm 0.0.")
                    measured_bw = 0.0

            # Tra cứu chỉ số đo đạc thực tế RTT và Loss từ Active Probing Engine đã đọc một lần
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
                    logger.warning(f"[Topology Service Warning] Giá trị độ sử dụng không hợp lệ (src={port_util_src}, dst={port_util_dst}) cho link '{pair_key}': {e}. Gán tạm 0.0.")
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

        # Bảo toàn các liên kết inter-switch đang DOWN ngay cả khi Ryu rest_topology (LLDP) đã xóa khỏi raw_links
        down_pair_keys = set()
        down_pairs = set()
        if down_links:
            for d_pair in down_links:
                if len(d_pair) >= 2:
                    down_pairs.add(f"{d_pair[0]}-{d_pair[1]}")
                    down_pairs.add(f"{d_pair[1]}-{d_pair[0]}")
                    down_pair_keys.add(self._canonical_pair_key(d_pair[0], d_pair[1]))

        if down_pair_keys:
            devices_meta = self.metadata.get("devices", {})
            for lk in self.metadata.get("links", []):
                raw_u = str(lk.get("src", "")).strip()
                raw_v = str(lk.get("dst", "")).strip()
                if not raw_u or not raw_v:
                    continue
                u_dev_m = devices_meta.get(raw_u, {})
                v_dev_m = devices_meta.get(raw_v, {})
                if ("ip" in u_dev_m and "mac" in u_dev_m) or ("ip" in v_dev_m and "mac" in v_dev_m):
                    continue
                pk = self._canonical_pair_key(raw_u, raw_v)
                if pk in seen_pairs or pk not in down_pair_keys:
                    continue
                u_num = parse_switch_dpid(raw_u, self.devices_by_id)
                v_num = parse_switch_dpid(raw_v, self.devices_by_id)
                src_node = sw_id_map.get(raw_u) or (sw_id_map.get(str(u_num)) if u_num is not None else None)
                dst_node = sw_id_map.get(raw_v) or (sw_id_map.get(str(v_num)) if v_num is not None else None)
                if not src_node or not dst_node or src_node not in processed_node_ids or dst_node not in processed_node_ids:
                    continue
                seen_pairs.add(pk)
                with self._scaling_lock:
                    scaled_cap = self._scaled_link_capacities.get(pk)
                if scaled_cap is not None and scaled_cap > 0.0:
                    cap_str = f"{int(scaled_cap) if float(scaled_cap).is_integer() else round(float(scaled_cap), 2)}M"
                else:
                    cap_str = str(lk.get("capacity") or lk.get("bandwidth") or "0M")
                del_str = str(lk.get("delay") or "0ms")
                links.append({
                    "id": lk.get("id", f"link_{src_node}_{dst_node}"),
                    "source": src_node,
                    "target": dst_node,
                    "src_port": lk.get("src_port"),
                    "dst_port": lk.get("dst_port"),
                    "capacity": cap_str,
                    "delay": del_str,
                    "current_traffic_mbps": 0.0,
                    "rtt_ms": None,
                    "loss_pct": None,
                    "is_congested": False,
                    "status": "down",
                    "is_down": True,
                    "is_bidirectional": lk.get("is_bidirectional", True),
                    "discovery_status": "DOWN",
                    "is_unconfigured": False,
                    "warning_message": None,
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

        # Khám phá cấu hình các tuyến transit động từ đồ thị (Tuân thủ Nguyên tắc XI: Zero-Code-Modification)
        transit_discovery = self.discover_transit_paths()
        default_path_id = transit_discovery.get("default_path_id")
        wan_paths = transit_discovery.get("paths", {})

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

                # Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification):
                # Tuyệt đối không hardcode ID switch hoặc kiểm tra chuỗi 'backup'/'primary'.
                # Chuẩn hóa switch DPID bằng parse_switch_dpid, loại bỏ triệt để hàm cắt chuỗi giòn .lstrip("s").
                # Tự động xác định xem luồng có đi qua switch trung chuyển WAN nào không:
                # Nếu đi qua một switch trung chuyển khác với default_path_id -> Tuyến đang bị bẻ (Steered).
                traversed_wan_nodes = []
                for n in full_path_nodes:
                    dpid_val = parse_switch_dpid(n, self.devices_by_id)
                    if dpid_val is not None and str(dpid_val) in wan_paths:
                        traversed_wan_nodes.append(str(dpid_val))
                is_steered = any(wan_id != str(default_path_id) for wan_id in traversed_wan_nodes)
                active_path_id = traversed_wan_nodes[0] if traversed_wan_nodes else str(default_path_id)

                # Nguyên tắc XIII (Presentation Decoupling): Backend chỉ trả ngữ nghĩa trạng thái tuyến,
                # không hardcode mã màu UI (#f97316 / #3b82f6) hay trộn màu Zone lên đường luồng.
                active_flow_paths.append({
                    "flow_id": f"flow_{src_id}_to_{dst_id}",
                    "source": src_id,
                    "target": dst_id,
                    "path_nodes": full_path_nodes,
                    "links": full_steps,
                    "routing_state": "STEERED" if is_steered else "DEFAULT",
                    "active_path_id": active_path_id,
                    "is_transit_flow": bool(traversed_wan_nodes),
                    "state": "STEERED_PATH" if is_steered else "DEFAULT_PATH",
                    "highlight_color": None,
                    "used_flow_rules": True
                })

            # Đồng bộ luồng đang STEERED (cookie=100, priority=200) từ Policy/Control vào active_flow_paths
            is_steered_active = (
                str(routing_state or "").upper() == "STEERED"
                and str(active_path or "") not in ("", "IDLE", "DEFAULT")
                and str(active_path) != str(default_path_id)
            )
            if is_steered_active:
                sm_endpoints: Optional[Set[str]] = None
                if isinstance(steered_match, dict):
                    sm_src_raw = steered_match.get("ipv4_src") or steered_match.get("eth_src")
                    sm_dst_raw = steered_match.get("ipv4_dst") or steered_match.get("eth_dst")
                    sm_src_dev = (
                        self.devices_by_ip.get(str(sm_src_raw))
                        or self.devices_by_mac.get(str(sm_src_raw).lower())
                    ) if sm_src_raw else None
                    sm_dst_dev = (
                        self.devices_by_ip.get(str(sm_dst_raw))
                        or self.devices_by_mac.get(str(sm_dst_raw).lower())
                    ) if sm_dst_raw else None
                    if sm_src_dev and sm_dst_dev:
                        sm_endpoints = {
                            str(sm_src_dev.get("meta_id")),
                            str(sm_dst_dev.get("meta_id")),
                        }

                target_steer_id = str(active_path).strip()
                target_steer_dpid = parse_switch_dpid(target_steer_id, self.devices_by_id)
                target_steer_norm = str(target_steer_dpid) if target_steer_dpid is not None else target_steer_id

                for af in active_flow_paths:
                    af_src = str(af.get("source", ""))
                    af_dst = str(af.get("target", ""))
                    if sm_endpoints is not None:
                        if {af_src, af_dst} != sm_endpoints:
                            continue
                    elif not af.get("is_transit_flow"):
                        continue

                    try:
                        flow_disc = self.discover_transit_paths(source_id=af_src, target_id=af_dst)
                    except Exception as e:
                        logger.warning(f"[TopologyService Warning] Lỗi discover_transit_paths khi overlay STEERED {af_src}->{af_dst}: {e}")
                        continue
                    f_paths = flow_disc.get("paths", {})
                    chosen = f_paths.get(target_steer_id) or f_paths.get(target_steer_norm)
                    raw_sw_nodes = chosen.get("path_nodes") if isinstance(chosen, dict) else None
                    if not raw_sw_nodes:
                        continue

                    steered_sw_ids = [
                        sw_id_map.get(str(sw), f"s{sw}" if str(sw).isdigit() else str(sw))
                        for sw in raw_sw_nodes
                    ]
                    src_attach = self._resolve_switch_for_endpoint(af_src)
                    src_attach_id = sw_id_map.get(str(src_attach), f"s{src_attach}" if str(src_attach).isdigit() else str(src_attach)) if src_attach else None
                    if src_attach_id and len(steered_sw_ids) >= 2 and steered_sw_ids[-1] == src_attach_id:
                        steered_sw_ids = list(reversed(steered_sw_ids))

                    new_full_nodes = [af_src] + steered_sw_ids + [af_dst]
                    new_steps = [
                        {"from": new_full_nodes[idx], "to": new_full_nodes[idx + 1]}
                        for idx in range(len(new_full_nodes) - 1)
                    ]
                    af["path_nodes"] = new_full_nodes
                    af["links"] = new_steps
                    af["routing_state"] = "STEERED"
                    af["state"] = "STEERED_PATH"
                    af["active_path_id"] = target_steer_norm
                    af["is_transit_flow"] = True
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
                logger.error(f"[TopologyService ERROR] {err_msg}")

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

        # Tính toán trạng thái nghẽn liên kết (is_congested) TUYỆT ĐỐI dựa trên dữ liệu đo đạc thực tế per-port
        # Triệt tiêu 100% việc gán đè băng thông ảo (Silent Fallback Overwrite) vào các link
        for lk_entry in links:
            s_name = lk_entry.get("source", "")
            t_name = lk_entry.get("target", "")
            pair = f"{s_name}-{t_name}"
            canon_pk = self._canonical_pair_key(s_name, t_name)
            is_in_path = pair in active_pair_keys or f"{t_name}-{s_name}" in active_pair_keys

            # Xử lý sự cố đứt cáp vật lý (Link Down)
            if pair in down_pairs or f"{t_name}-{s_name}" in down_pairs or canon_pk in down_pair_keys:
                lk_entry["status"] = "down"
                lk_entry["is_down"] = True
                lk_entry["discovery_status"] = "DOWN"
                lk_entry["current_traffic_mbps"] = 0.0
                lk_entry["is_congested"] = False
                continue

            if pair in flow_rate_map:
                lk_entry["current_traffic_mbps"] = round(flow_rate_map[pair], 1)
            else:
                # Giữ nguyên giá trị đo đạc thực tế per-port đã thu thập trước đó (hoặc 0.0 Mbps nếu không có lưu lượng đo được).
                # Tuyệt đối tuân thủ Principle VIII.1 & VIII.2: Triệt tiêu 100% việc gán đè băng thông ảo (current_bandwidth) vào link.
                lk_entry["current_traffic_mbps"] = round(float(lk_entry.get("current_traffic_mbps") or 0.0), 1)
            cap_numeric = self.parse_capacity_mbps(lk_entry.get("capacity"))
            raw_cur_traffic = lk_entry.get("current_traffic_mbps")
            if raw_cur_traffic is None:
                cur_traffic = 0.0
            else:
                try:
                    cur_traffic = float(raw_cur_traffic)
                except (ValueError, TypeError) as e:
                    logger.warning(f"[Topology Service Warning] Giá trị current_traffic_mbps không hợp lệ ({raw_cur_traffic}) trên link '{pair}': {e}. Gán tạm 0.0.")
                    cur_traffic = 0.0
            is_bw_congested = (cur_traffic >= cap_numeric * self.congestion_threshold) if cap_numeric > 0 else False
            lk_entry["is_congested"] = is_bw_congested

        # 6. Tính toán tải thực tế (load_percent) động cho tất cả các Switch và Host
        # Tải của node phản ánh mức độ sử dụng cao nhất trong các cổng/liên kết kề: max(traffic_i / capacity_i) * 100%
        node_peak_util: Dict[str, float] = {}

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
                    logger.warning(f"[Topology Service Warning] Giá trị bw_val không hợp lệ ({raw_bw_val}) cho node '{s_name}'->'{t_name}': {e}. Gán tạm 0.0.")
                    bw_val = 0.0
            cap_val = self.parse_capacity_mbps(lk_entry.get("capacity"))
            if cap_val > 0:
                link_util = min(100.0, round((bw_val / cap_val) * 100.0, 1))
            else:
                if bw_val > 0:
                    logger.warning(
                        f"[Topology Service Warning] Link '{s_name}'->'{t_name}' có lưu lượng {bw_val} Mbps "
                        f"nhưng capacity={cap_val} <= 0; bỏ qua tính load_percent."
                    )
                link_util = 0.0

            if s_name:
                node_peak_util[s_name] = max(node_peak_util.get(s_name, 0.0), link_util)
            if t_name:
                node_peak_util[t_name] = max(node_peak_util.get(t_name, 0.0), link_util)

        for node in nodes:
            nid = node["id"]
            node["load_percent"] = node_peak_util.get(nid, 0.0)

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

    def _extract_switch_dpid_num(self, node_str: Any) -> Optional[int]:
        """
        Trích xuất số nguyên DPID bằng hàm chuẩn hóa duy nhất của Tầng Backend (parse_switch_dpid).
        Tuân thủ Nguyên tắc IX & X: Loại bỏ hoàn toàn shadow mapping và logic phân tách lặp lại.
        """
        return parse_switch_dpid(node_str, devices_metadata=self.devices_by_id)

    def _normalize_requested_path_id(
        self,
        active_path_id: Optional[str] = None,
        active_path: Optional[str] = None
    ) -> Optional[str]:
        """Chuẩn hóa path_id mục tiêu; bỏ qua nhãn trạng thái 'DEFAULT'/'IDLE' để truy vấn tuyến mặc định/thực tế."""
        raw_req = active_path_id if active_path_id is not None else active_path
        if raw_req is None:
            return None
        req_str = str(raw_req).strip()
        if not req_str or req_str.upper() in ("DEFAULT", "IDLE"):
            return None
        parsed_req_dpid = parse_switch_dpid(req_str, self.devices_by_id)
        return str(parsed_req_dpid) if parsed_req_dpid is not None else req_str

    def _select_target_active_flow(
        self,
        active_flows: List[Dict[str, Any]],
        req_path_id: Optional[str],
        src: Optional[str],
        tgt: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Chọn luồng hoạt động phù hợp để đo đạc chỉ số tuyến (Principle VI: Scoped Bottleneck Measurement).
        Khi không chỉ định cặp (src, tgt) cụ thể, chỉ xét các luồng có đi qua nút trung chuyển (is_transit_flow=True)
        để tránh luồng nội bộ LAN/Data Center (1 Gbps) làm sai lệch số liệu đo đạc nút thắt WAN.
        """
        if src and tgt:
            for flow in active_flows:
                if flow.get("source") == src and flow.get("target") == tgt:
                    f_dpid = parse_switch_dpid(flow.get("active_path_id"), self.devices_by_id)
                    f_norm = str(f_dpid) if f_dpid is not None else str(flow.get("active_path_id", "")).strip()
                    if req_path_id and f_norm != req_path_id:
                        continue
                    return flow
            return None

        transit_flows = [f for f in active_flows if f.get("is_transit_flow", False)]
        for flow in transit_flows:
            f_dpid = parse_switch_dpid(flow.get("active_path_id"), self.devices_by_id)
            f_norm = str(f_dpid) if f_dpid is not None else str(flow.get("active_path_id", "")).strip()
            if req_path_id and f_norm != req_path_id:
                continue
            return flow
        return None

    def get_active_path_summary(
        self,
        active_path_id: Optional[str] = None,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        active_path: Optional[str] = None
    ) -> Tuple[float, float, List[str]]:
        """
        Tính toán đồng thời (base_latency_ms, capacity_mbps, path_link_keys) của tuyến đang hoạt động
        chỉ với 1 lần gọi get_unified_topology() duy nhất (tránh gọi HTTP Ryu 2 lần mỗi chu kỳ).
        """
        src = source_id
        tgt = target_id
        req_path_id = self._normalize_requested_path_id(active_path_id, active_path)

        topo = self.get_unified_topology(active_path=req_path_id or "DEFAULT")
        active_flows = topo.get("active_flow_paths", [])
        target_flow = self._select_target_active_flow(active_flows, req_path_id, src, tgt)

        live_metrics: Optional[Tuple[float, float]] = None
        live_keys: Optional[List[str]] = None

        if target_flow and target_flow.get("links"):
            link_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
            for lk in topo.get("links", []):
                u, v = lk.get("source"), lk.get("target")
                if u and v:
                    link_map[(u, v)] = lk
                    link_map[(v, u)] = lk

            total_delay_ms = 0.0
            bottleneck_cap_mbps = float("inf")
            step_records: List[Tuple[str, Optional[float], Optional[int], Optional[int]]] = []

            for step in target_flow["links"]:
                u, v = step.get("from", ""), step.get("to", "")
                u_num = self._extract_switch_dpid_num(u)
                v_num = self._extract_switch_dpid_num(v)
                pair_key = f"{min(u_num, v_num)}-{max(u_num, v_num)}" if (u_num is not None and v_num is not None) else None

                cap_val: Optional[float] = None
                lk = link_map.get((u, v))
                if lk:
                    total_delay_ms += self.parse_delay_ms(lk.get("delay"))
                    parsed_cap = self.parse_capacity_mbps(lk.get("capacity"))
                    if parsed_cap > 0:
                        cap_val = parsed_cap
                        if parsed_cap < bottleneck_cap_mbps:
                            bottleneck_cap_mbps = parsed_cap

                if pair_key is not None:
                    step_records.append((pair_key, cap_val, u_num, v_num))

            req_transit_num = (
                self._extract_switch_dpid_num(req_path_id)
                if (req_path_id and req_path_id not in ("DEFAULT", "IDLE", "STEERED"))
                else None
            )
            if req_transit_num is not None:
                if src is None and tgt is None:
                    # Gom toàn bộ liên kết của nút trung chuyển từ mọi luồng đang đi qua tuyến này
                    # để không bỏ sót lưu lượng ở các nhánh biên khác (multi-branch transit measurement).
                    transit_keys = []
                    seen_pk = set()
                    for flow in active_flows:
                        if not flow.get("is_transit_flow", False):
                            continue
                        f_dpid = parse_switch_dpid(flow.get("active_path_id"), self.devices_by_id)
                        f_norm = str(f_dpid) if f_dpid is not None else str(flow.get("active_path_id", "")).strip()
                        if f_norm != req_path_id:
                            continue
                        for f_step in flow.get("links", []):
                            fu_num = self._extract_switch_dpid_num(f_step.get("from", ""))
                            fv_num = self._extract_switch_dpid_num(f_step.get("to", ""))
                            if fu_num is not None and fv_num is not None and (fu_num == req_transit_num or fv_num == req_transit_num):
                                f_pk = f"{min(fu_num, fv_num)}-{max(fu_num, fv_num)}"
                                if f_pk not in seen_pk:
                                    seen_pk.add(f_pk)
                                    transit_keys.append(f_pk)
                else:
                    transit_keys = [
                        pk for pk, _, u_n, v_n in step_records
                        if u_n == req_transit_num or v_n == req_transit_num
                    ]
            else:
                transit_keys = []

            if transit_keys:
                live_keys = transit_keys
            elif bottleneck_cap_mbps < float("inf"):
                bottleneck_keys = [
                    pk for pk, cap_v, _, _ in step_records
                    if cap_v is not None and cap_v <= bottleneck_cap_mbps + 1e-6
                ]
                live_keys = bottleneck_keys if bottleneck_keys else [pk for pk, _, _, _ in step_records]
            else:
                live_keys = [pk for pk, _, _, _ in step_records]

            if bottleneck_cap_mbps < float("inf"):
                live_metrics = (round(total_delay_ms, 1), round(bottleneck_cap_mbps, 1))

        if live_metrics is not None and live_keys is not None:
            return live_metrics[0], live_metrics[1], live_keys

        # Khi chưa có live flow (hoặc thiếu thuộc tính link): truy xuất danh định từ đồ thị transit động
        discovery = self.discover_transit_paths(source_id=src, target_id=tgt)
        paths = discovery.get("paths", {})
        target_p_id = (
            str(discovery.get("default_path_id", ""))
            if (not req_path_id or req_path_id == "IDLE")
            else req_path_id
        )

        if live_metrics is None:
            if target_p_id and target_p_id in paths:
                path_info = paths[target_p_id]
                base_delay = float(path_info.get("base_delay_ms", 0.0))
                cap = float(path_info.get("capacity_mbps", 0.0))
                if cap > 0:
                    live_metrics = (round(base_delay, 1), round(cap, 1))

            if live_metrics is None:
                logger.error(
                    f"[TopologyService ERROR] Không tìm thấy tuyến đường '{target_p_id}' "
                    f"khả dụng giữa source='{src}' và target='{tgt}' trong đồ thị topology: {list(paths.keys())}."
                )
                live_metrics = (0.0, 0.0)

        if live_keys is None:
            target_path_info = paths.get(target_p_id) or (
                paths.get(str(discovery.get("default_path_id", ""))) if discovery.get("default_path_id") else None
            )
            if target_path_info and target_path_info.get("path_nodes"):
                nodes = target_path_info["path_nodes"]
                fallback_keys: List[str] = []
                for i in range(len(nodes) - 1):
                    u_num = self._extract_switch_dpid_num(nodes[i])
                    v_num = self._extract_switch_dpid_num(nodes[i + 1])
                    if u_num is not None and v_num is not None:
                        fallback_keys.append(f"{min(u_num, v_num)}-{max(u_num, v_num)}")
                live_keys = fallback_keys
            elif target_path_info and (target_path_info.get("forward_rules") or target_path_info.get("reverse_rules")):
                path_keys_set = set()
                t_num = self._extract_switch_dpid_num(target_p_id)
                for r in target_path_info.get("forward_rules", []) + target_path_info.get("reverse_rules", []):
                    d_num = self._extract_switch_dpid_num(r.get("dpid"))
                    if d_num is not None and t_num is not None:
                        path_keys_set.add(f"{min(d_num, t_num)}-{max(d_num, t_num)}")
                live_keys = sorted(list(path_keys_set))
            else:
                live_keys = []

        return live_metrics[0], live_metrics[1], live_keys

    def get_active_path_metrics(
        self,
        active_path_id: Optional[str] = None,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        active_path: Optional[str] = None
    ) -> Tuple[float, float]:
        """
        Tính toán động 100% độ trễ danh định (Nominal Path Latency ms)
        và dung lượng thắt cổ chai (Bottleneck Capacity Mbps) của tuyến đường thực tế.
        """
        base_delay, cap, _ = self.get_active_path_summary(
            active_path_id=active_path_id,
            source_id=source_id,
            target_id=target_id,
            active_path=active_path,
        )
        return base_delay, cap

    def get_active_path_link_keys(
        self,
        active_path_id: Optional[str] = None,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        active_path: Optional[str] = None
    ) -> List[str]:
        """
        Trả về danh sách pair_key (ví dụ ['11-12', '12-16', '7-16', '7-9']) của các liên kết
        thuộc tuyến đường luồng hoạt động hiện tại.
        """
        _, _, link_keys = self.get_active_path_summary(
            active_path_id=active_path_id,
            source_id=source_id,
            target_id=target_id,
            active_path=active_path,
        )
        return link_keys

    def _get_reference_bandwidth_mbps(self) -> float:
        """
        Lấy Reference Bandwidth (Mbps) để chuẩn hóa OSPF Cost từ SSOT metadata:
        1. Ưu tiên 'policy_thresholds.reference_bandwidth_mbps' nếu được khai báo.
        2. Nếu không khai báo trong metadata, tự động phát hiện max capacity trong các switch links (tương tự Ryu).
        """
        policy_cfg = (self.metadata or {}).get("policy_thresholds") or {}
        if (
            isinstance(policy_cfg, dict)
            and "reference_bandwidth_mbps" in policy_cfg
            and policy_cfg["reference_bandwidth_mbps"] is not None
        ):
            raw_ref = policy_cfg["reference_bandwidth_mbps"]
            if isinstance(raw_ref, bool):
                raise ValueError(
                    f"[TopologyService ERROR] 'reference_bandwidth_mbps' không thể là kiểu boolean: {raw_ref!r}"
                )
            ref_val = float(raw_ref)
            if ref_val <= 0.0:
                raise ValueError(
                    f"[TopologyService ERROR] 'reference_bandwidth_mbps' phải > 0, nhận: {ref_val}"
                )
            return ref_val

        devices = (self.metadata or {}).get("devices") or {}
        discovered_bws: List[float] = []
        for lk in (self.metadata or {}).get("links") or []:
            src_dev = devices.get(str(lk.get("src", "")).strip(), {})
            dst_dev = devices.get(str(lk.get("dst", "")).strip(), {})
            if ("ip" in src_dev and "mac" in src_dev) or ("ip" in dst_dev and "mac" in dst_dev):
                continue
            cap_val = self._get_effective_link_capacity_mbps(lk)
            if cap_val > 0.0:
                discovered_bws.append(cap_val)

        if not discovered_bws:
            raise KeyError(
                "[TopologyService ERROR] Thiếu 'reference_bandwidth_mbps' trong 'policy_thresholds' "
                "và không tìm thấy dung lượng switch link hợp lệ trong 'links' (Principle VIII & X)!"
            )
        return max(discovered_bws)

    def _build_switch_adjacency(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        """
        Xây dựng đồ thị kề của tất cả các Switch từ mảng links (SSOT).
        Mỗi cạnh (u, v) chứa: {out_port, in_port, capacity_mbps, delay_ms, ospf_cost}.
        Hoàn toàn độc lập với nhãn ngữ nghĩa ('wan', 'core', 'switch').
        """
        adj: Dict[str, Dict[str, Dict[str, Any]]] = {}
        links = self.metadata.get("links", [])
        devices = self.metadata.get("devices", {})
        ref_bw: Optional[float] = None

        for lk in links:
            u = str(lk.get("src", "")).strip()
            v = str(lk.get("dst", "")).strip()
            if not u or not v:
                continue

            u_dev = devices.get(u, {})
            v_dev = devices.get(v, {})
            # Bỏ qua liên kết cắm thẳng vào host/endpoint (chỉ lấy fabric switch)
            if ("ip" in u_dev and "mac" in u_dev) or ("ip" in v_dev and "mac" in v_dev):
                continue

            # Kiểm tra nghiêm ngặt thuộc tính cổng vật lý (Principle VIII.2 & II: Cấm Silent Fallback về cổng 0)
            if "src_port" not in lk or "dst_port" not in lk:
                raise KeyError(
                    f"[TopologyService ERROR] Liên kết giữa '{u}' và '{v}' thiếu thuộc tính bắt buộc "
                    f"'src_port' hoặc 'dst_port' trong metadata!"
                )

            try:
                u_port = int(lk["src_port"])
                v_port = int(lk["dst_port"])
            except (ValueError, TypeError) as e:
                raise ValueError(
                    f"[TopologyService ERROR] Liên kết giữa '{u}' và '{v}' chứa số hiệu cổng không hợp lệ "
                    f"(src_port={lk.get('src_port')}, dst_port={lk.get('dst_port')}): {e}"
                )

            cap_mbps = self._get_effective_link_capacity_mbps(lk)
            if cap_mbps <= 0.0:
                raise ValueError(
                    f"[TopologyService ERROR] Liên kết '{u}' <-> '{v}' có dung lượng không hợp lệ ({cap_mbps} Mbps)!"
                )
            if ref_bw is None:
                ref_bw = self._get_reference_bandwidth_mbps()
            delay_ms = self.parse_delay_ms(lk.get("delay", "0ms"))
            ospf_cost = (ref_bw / cap_mbps) + delay_ms

            # Chuẩn hóa DPID/Switch canonical identifier theo Principle XI.6 & IX.1
            u_parsed = parse_switch_dpid(u, self.devices_by_id)
            v_parsed = parse_switch_dpid(v, self.devices_by_id)
            u_node = str(u_parsed) if u_parsed is not None else u
            v_node = str(v_parsed) if v_parsed is not None else v

            if u_node not in adj:
                adj[u_node] = {}
            if v_node not in adj:
                adj[v_node] = {}

            adj[u_node][v_node] = {
                "out_port": u_port,
                "in_port": v_port,
                "capacity_mbps": cap_mbps,
                "delay_ms": delay_ms,
                "ospf_cost": ospf_cost
            }
            adj[v_node][u_node] = {
                "out_port": v_port,
                "in_port": u_port,
                "capacity_mbps": cap_mbps,
                "delay_ms": delay_ms,
                "ospf_cost": ospf_cost
            }
        return adj

    def _resolve_switch_for_endpoint(self, endpoint_id: Optional[str]) -> Optional[str]:
        """Tìm switch gắn trực tiếp với host/server hoặc trả về chính DPID nếu là switch."""
        if not endpoint_id:
            return None
        ep_str = str(endpoint_id).strip()
        dev = self.devices_by_id.get(ep_str.lower())
        if not dev:
            dev = self.devices_by_ip.get(ep_str) or self.devices_by_mac.get(ep_str.lower())
        if dev:
            sw_raw = dev.get("attached_switch") or dev.get("meta_id", ep_str)
            sw_parsed = parse_switch_dpid(sw_raw, self.devices_by_id)
            return str(sw_parsed) if sw_parsed is not None else str(sw_raw).strip()
        sw_parsed = parse_switch_dpid(ep_str, self.devices_by_id)
        norm = str(sw_parsed) if sw_parsed is not None else ep_str
        adj = self._build_switch_adjacency()
        if norm in adj:
            return norm
        return None

    def _compute_switch_distance(self, src: str, dst: str, adj: Optional[Dict[str, Dict[str, Any]]] = None) -> Optional[int]:
        """
        Tính khoảng cách số hop (số cạnh liên kết) ngắn nhất giữa 2 switch qua BFS.
        Trả về None nếu không có đường đi kết nối (Network Partition), tuân thủ Principle VIII (No Magic Numbers).
        """
        src_parsed = parse_switch_dpid(src, self.devices_by_id)
        dst_parsed = parse_switch_dpid(dst, self.devices_by_id)
        src_norm = str(src_parsed) if src_parsed is not None else str(src).strip()
        dst_norm = str(dst_parsed) if dst_parsed is not None else str(dst).strip()
        if src_norm == dst_norm:
            return 0
        if adj is None:
            adj = self._build_switch_adjacency()
        queue = [(src_norm, 0)]
        visited = {src_norm}
        while queue:
            curr, dist = queue.pop(0)
            if curr == dst_norm:
                return dist
            for neighbor in adj.get(curr, {}):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, dist + 1))
        return None

    def find_all_simple_paths(
        self,
        src: str,
        dst: str,
        max_depth: Optional[int] = None
    ) -> List[List[str]]:
        """
        Tìm toàn bộ các đường đi đơn (Simple Loop-Free Paths) từ switch src tới switch dst
        bằng thuật toán DFS trên đồ thị mạng.
        Độ sâu tối đa (effective_max_depth) tự động xác định dựa trên lý thuyết đồ thị và SSOT:
        effective_max_depth = min_nodes (shortest_edges + 1) + max_extra_hops (từ policy_thresholds).
        """
        src_parsed = parse_switch_dpid(src, self.devices_by_id)
        dst_parsed = parse_switch_dpid(dst, self.devices_by_id)
        src_norm = str(src_parsed) if src_parsed is not None else str(src).strip()
        dst_norm = str(dst_parsed) if dst_parsed is not None else str(dst).strip()
        if src_norm == dst_norm:
            return [[src_norm]]

        adj = self._build_switch_adjacency()
        if max_depth is not None:
            effective_max_depth = max_depth
        else:
            shortest_edges = self._compute_switch_distance(src_norm, dst_norm, adj)
            # Nếu không tìm thấy đường đi (Network Partition), kết thúc ngay lập tức (Fail-Fast)
            if shortest_edges is None:
                return []

            # Chuẩn hóa công thức khoa học theo Lý Thuyết Đồ Thị & SSOT (Principle VIII & X):
            # min_nodes: số đỉnh của đường ngắn nhất (bằng số cạnh + 1)
            # max_extra_hops: biên độ nới rộng hop cho tuyến dự phòng (nạp từ SSOT policy_thresholds)
            min_nodes = shortest_edges + 1
            max_extra_hops = int(self.metadata.get("policy_thresholds", {}).get("max_extra_hops", 1))
            effective_max_depth = min_nodes + max_extra_hops

        all_paths: List[List[str]] = []

        def dfs(curr: str, target: str, visited: set, path: list):
            if len(path) > effective_max_depth:
                return
            if curr == target:
                all_paths.append(list(path))
                return
            for neighbor in adj.get(curr, {}):
                if neighbor not in visited:
                    visited.add(neighbor)
                    path.append(neighbor)
                    dfs(neighbor, target, visited, path)
                    path.pop()
                    visited.remove(neighbor)

        dfs(src_norm, dst_norm, {src_norm}, [src_norm])
        return all_paths

    def discover_transit_paths(
        self,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Khám phá động 100% tất cả các tuyến trung chuyển (Transit Paths) bằng Thuật Toán Đồ Thị Thuần Túy.
        Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture):
        - Tuyệt đối không hardcode switch DPID hay số hiệu port trong mã nguồn Python.
        - Triệt tiêu 100% việc so khớp chuỗi loại thiết bị cứng ('switch', 'core', 'wan').
        - Hướng luồng (Direction Agnostic): Tự động xác định Forward/Reverse dựa trên vị trí
          của switch Nguồn (S_src) và switch Đích (S_dst). Hỗ trợ cả luồng xuôi (Branch -> DC),
          luồng ngược (DC -> Branch), và luồng ngang (Branch -> Branch).
        - Tính toán bottleneck capacity, nominal delay, và OSPF cost cho từng tuyến.
        - Tự động xác định default_path_id là tuyến có ospf_cost thấp nhất, kèm cơ chế
          Tie-Breaker tất định chống Route Flapping và Partition Guard chống chia cắt đồ thị.
        """
        devices = self.metadata.get("devices", {})
        links = self.metadata.get("links", [])
        adj = self._build_switch_adjacency()

        # 1. Chế độ Flow-Specific: Khi có cặp endpoints cụ thể (source_id và target_id)
        # Được chỉ định bởi caller hoặc luồng lưu lượng thực tế
        src_sw = self._resolve_switch_for_endpoint(source_id) if source_id else None
        dst_sw = self._resolve_switch_for_endpoint(target_id) if target_id else None

        if src_sw and dst_sw and src_sw != dst_sw:
            simple_paths = self.find_all_simple_paths(src_sw, dst_sw)
            paths_by_transit: Dict[str, Dict[str, Any]] = {}

            for p in simple_paths:
                if len(p) < 3:
                    continue
                # Ưu tiên node có type == 'wan'/'transit', nếu không có thì lấy node ở giữa đường đi (Principle XI)
                wan_nodes = [
                    node for node in p[1:-1]
                    if str(devices.get(node, {}).get("type", "")).lower() in ("wan", "transit")
                ]
                transit_node = wan_nodes[0] if wan_nodes else p[len(p) // 2]

                idx = p.index(transit_node)
                fwd_sw = p[idx - 1]
                rev_sw = p[idx + 1]

                fwd_port = adj[fwd_sw][transit_node]["out_port"]
                rev_port = adj[rev_sw][transit_node]["out_port"]

                p_cap = min(adj[p[i]][p[i + 1]]["capacity_mbps"] for i in range(len(p) - 1))
                p_delay = sum(adj[p[i]][p[i + 1]]["delay_ms"] for i in range(len(p) - 1))
                p_cost = sum(adj[p[i]][p[i + 1]]["ospf_cost"] for i in range(len(p) - 1))

                if transit_node not in paths_by_transit:
                    t_info = devices.get(transit_node, {})
                    paths_by_transit[transit_node] = {
                        "path_id": transit_node,
                        "label": t_info.get("label", f"Transit SW {transit_node}"),
                        "sublabel": t_info.get("sublabel", ""),
                        "capacity_mbps": p_cap,
                        "base_delay_ms": round(p_delay, 1),
                        "ospf_cost": round(p_cost, 2),
                        "path_nodes": list(p),
                        "forward_rules": [],
                        "reverse_rules": [],
                        "source_sw": src_sw,
                        "target_sw": dst_sw
                    }

                paths_by_transit[transit_node]["forward_rules"].append({
                    "dpid": fwd_sw,
                    "target_port": fwd_port,
                    "switch_name": devices.get(fwd_sw, {}).get("label", f"s{fwd_sw}"),
                    "transit_dpid": transit_node
                })
                paths_by_transit[transit_node]["reverse_rules"].append({
                    "dpid": rev_sw,
                    "target_port": rev_port,
                    "switch_name": devices.get(rev_sw, {}).get("label", f"s{rev_sw}"),
                    "transit_dpid": transit_node
                })

            # Khử trùng lặp rules trên mỗi transit path
            for t_id, t_data in paths_by_transit.items():
                seen_f = set()
                uniq_f = []
                for r in t_data["forward_rules"]:
                    k = (r["dpid"], r["target_port"])
                    if k not in seen_f:
                        seen_f.add(k)
                        uniq_f.append(r)
                t_data["forward_rules"] = uniq_f

                seen_r = set()
                uniq_r = []
                for r in t_data["reverse_rules"]:
                    k = (r["dpid"], r["target_port"])
                    if k not in seen_r:
                        seen_r.add(k)
                        uniq_r.append(r)
                t_data["reverse_rules"] = uniq_r

            # Sắp xếp các tuyến theo:
            # 1. OSPF Cost tăng dần (nhỏ nhất tốt nhất)
            # 2. Capacity giảm dần (lớn nhất tốt nhất khi hòa cost)
            # 3. Path ID dạng chuỗi tăng dần (Deterministic ECMP Tie-Breaker chống Route Flapping)
            sorted_paths = sorted(
                paths_by_transit.values(),
                key=lambda p: (p["ospf_cost"], -p["capacity_mbps"], str(p["path_id"]))
            )

            # Partition Guard: Nếu không tìm thấy đường đi nào giữa src và dst
            if not sorted_paths:
                logger.error(
                    f"[TopologyService ERROR] Network Partition: Không tìm thấy bất kỳ đường đi khả dụng nào "
                    f"giữa switch {src_sw} và switch {dst_sw}."
                )
                default_path_id = None
            else:
                default_path_id = sorted_paths[0]["path_id"]

            return {
                "paths": paths_by_transit,
                "sorted_paths": sorted_paths,
                "default_path_id": default_path_id,
                "source_sw": src_sw,
                "target_sw": dst_sw
            }

        # 2. Chế độ Fabric Topology Discovery (khi caller không truyền source_id/target_id):
        # Khám phá cấu trúc danh định các tuyến trung chuyển trên đồ thị thuần túy (Principle XI: Topology-Agnostic).
        sw_canon_by_dev: Dict[str, str] = {}
        dev_key_by_canon: Dict[str, str] = {}
        for dev_str, dev_info in devices.items():
            if "dpid" in dev_info and not ("ip" in dev_info and "mac" in dev_info):
                parsed_sw = parse_switch_dpid(dev_str, self.devices_by_id)
                canon = str(parsed_sw) if parsed_sw is not None else str(dev_str).strip()
                sw_canon_by_dev[str(dev_str).strip()] = canon
                dev_key_by_canon[canon] = str(dev_str).strip()

        transit_candidates: Dict[str, Dict[str, Any]] = {}
        for dev_str, dev_info in devices.items():
            if str(dev_info.get("type", "")).lower() in ("wan", "transit"):
                canon = sw_canon_by_dev.get(str(dev_str).strip(), str(dev_str).strip())
                transit_candidates[canon] = dev_info

        if not transit_candidates:
            # Không phụ thuộc nhãn 'wan'/'transit' hay tên thiết bị (Principle XI.5 & XI.6):
            # Ưu tiên các switch trung gian thuần túy (không gắn host trực tiếp) nằm trên đường đi giữa các edge switches.
            edge_switches = {
                sw for dev_k, dev_v in devices.items()
                if "ip" in dev_v and "mac" in dev_v
                for sw in [self._resolve_switch_for_endpoint(dev_k)]
                if sw and sw in adj
            }
            pure_intermediate = {
                sw for sw in adj
                if sw not in edge_switches and len(adj[sw]) >= 2
            }
            discovered_transit_canons: set = set()
            if pure_intermediate and len(edge_switches) >= 2:
                sorted_edges = sorted(edge_switches)
                for idx_i in range(len(sorted_edges)):
                    for idx_j in range(idx_i + 1, len(sorted_edges)):
                        for p in self.find_all_simple_paths(sorted_edges[idx_i], sorted_edges[idx_j]):
                            if len(p) >= 3:
                                mid = p[len(p) // 2]
                                if mid in pure_intermediate:
                                    discovered_transit_canons.add(mid)
            if not discovered_transit_canons:
                discovered_transit_canons = pure_intermediate or {
                    sw for sw in adj if len(adj[sw]) >= 2
                }
            for canon in sorted(discovered_transit_canons):
                dev_k = dev_key_by_canon.get(canon, canon)
                if dev_k in devices:
                    transit_candidates[canon] = devices[dev_k]

        paths: Dict[str, Dict[str, Any]] = {}

        for transit_id, transit_info in transit_candidates.items():
            connected_link_capacities: List[float] = []
            connected_link_delays: List[float] = []

            for lk in links:
                src_str, dst_str = str(lk.get("src", "")), str(lk.get("dst", ""))
                src_dev = devices.get(src_str, {})
                dst_dev = devices.get(dst_str, {})
                if ("ip" in src_dev and "mac" in src_dev) or ("ip" in dst_dev and "mac" in dst_dev):
                    continue
                src_canon = sw_canon_by_dev.get(src_str, str(parse_switch_dpid(src_str, self.devices_by_id) or src_str))
                dst_canon = sw_canon_by_dev.get(dst_str, str(parse_switch_dpid(dst_str, self.devices_by_id) or dst_str))
                if transit_id not in (src_canon, dst_canon):
                    continue

                cap_mbps = self._get_effective_link_capacity_mbps(lk)
                delay_ms = self.parse_delay_ms(lk.get("delay", "0ms"))

                if cap_mbps > 0:
                    connected_link_capacities.append(cap_mbps)
                if delay_ms > 0:
                    connected_link_delays.append(delay_ms)

            if not connected_link_capacities:
                logger.warning(
                    f"[TopologyService WARNING] Bỏ qua switch trung chuyển '{transit_id}' "
                    f"do không có liên kết switch có dung lượng hợp lệ (> 0 Mbps)."
                )
                continue
            bottleneck_capacity = min(connected_link_capacities)
            avg_delay = sum(connected_link_delays) / len(connected_link_delays) if connected_link_delays else 0.0
            ref_bw = self._get_reference_bandwidth_mbps()
            ospf_cost = (ref_bw / bottleneck_capacity) + avg_delay

            # Phân loại quy tắc nắn luồng trên các switch kề transit_id theo cấu trúc topo đối xứng.
            # Tuân thủ Principle XI.6 & XI.8: Tuyệt đối không phân biệt forward/reverse bằng nhãn chuỗi 'core'.
            # Khi chưa có cặp endpoint cụ thể (Fabric Discovery), phân nhóm láng giềng theo trật tự đồ thị định danh
            # để đảm bảo tính tất định (deterministic partition) mà không phụ thuộc vào bất kỳ tên/loại thiết bị nào.
            fwd_rules = []
            rev_rules = []
            sorted_neighbors = sorted(adj.get(transit_id, {}).keys(), key=lambda x: str(x))
            mid_idx = max(1, len(sorted_neighbors) // 2)
            fwd_neighbors = set(sorted_neighbors[:mid_idx])

            for neighbor_id in sorted_neighbors:
                n_info = devices.get(neighbor_id, {})
                rule = {
                    "dpid": neighbor_id,
                    "target_port": adj[neighbor_id][transit_id]["out_port"],
                    "switch_name": n_info.get("label", n_info.get("name", neighbor_id))
                }
                if neighbor_id in fwd_neighbors:
                    fwd_rules.append(rule)
                else:
                    rev_rules.append(rule)

            paths[transit_id] = {
                "path_id": transit_id,
                "label": transit_info.get("label", f"Transit SW {transit_id}"),
                "sublabel": transit_info.get("sublabel", ""),
                "capacity_mbps": bottleneck_capacity,
                "base_delay_ms": round(avg_delay, 1),
                "ospf_cost": round(ospf_cost, 2),
                "path_nodes": [],
                "forward_rules": fwd_rules,
                "reverse_rules": rev_rules,
                "source_sw": None,
                "target_sw": None
            }

        # Deterministic Tie-Breaker: (ospf_cost, -capacity_mbps, str(path_id))
        sorted_paths = sorted(
            paths.values(),
            key=lambda p: (p["ospf_cost"], -p["capacity_mbps"], str(p["path_id"]))
        )

        default_path_id = sorted_paths[0]["path_id"] if sorted_paths else None

        return {
            "paths": paths,
            "sorted_paths": sorted_paths,
            "default_path_id": default_path_id,
            "source_sw": None,
            "target_sw": None
        }

    def get_path_steering_plan(
        self,
        target_path_id: Optional[str] = None,
        source_id: Optional[str] = None,
        target_id: Optional[str] = None,
        target_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Khám phá động 100% các điểm nắn luồng (Steering Plan) hai chiều từ Topology Metadata.
        Tuân thủ Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture):
        Tuyệt đối không hardcode switch DPID hay số hiệu port trong mã nguồn Python.
        Chấp nhận target_path_id hợp lệ và phân tích kế hoạch nắn luồng đối xứng hai chiều chính xác.
        """
        raw_target = target_path_id or target_path or ""
        # Nếu caller không truyền source_id/target_id, thử lấy từ active route của Controller
        res_src = source_id
        res_dst = target_id
        if (not res_src or not res_dst) and self.monitor and getattr(self.monitor, "is_connected", False):
            try:
                active_routes = self.monitor.get_active_routes()
                if active_routes:
                    r0 = active_routes[0]
                    res_src = res_src or r0.get("src_ip") or r0.get("src_mac")
                    res_dst = res_dst or r0.get("dst_ip") or r0.get("dst_mac")
            except Exception as e:
                logger.warning(f"[TopologyService WARNING] Không thể đọc active route: {e}")

        # Nếu endpoint không thuộc topology, hủy giá trị để discover_transit_paths chạy chế độ Fabric Discovery
        if res_src and not self._resolve_switch_for_endpoint(res_src):
            res_src = None
        if res_dst and not self._resolve_switch_for_endpoint(res_dst):
            res_dst = None

        transit_discovery = self.discover_transit_paths(source_id=res_src, target_id=res_dst)
        paths = transit_discovery.get("paths", {})

        # Nếu tìm theo cặp endpoint không có target_path_id nhưng fabric toàn cục có (ví dụ: target là tuyến WAN tổng quát
        # nhưng luồng con thuộc vùng DC/LAN không chứa transit đó), fallback sang Fabric Discovery toàn cục
        if (raw_target not in paths and parse_switch_dpid(raw_target) not in paths) and (res_src or res_dst):
            fabric_discovery = self.discover_transit_paths(source_id=None, target_id=None)
            fabric_paths = fabric_discovery.get("paths", {})
            if raw_target in fabric_paths or parse_switch_dpid(raw_target) in fabric_paths:
                paths = fabric_paths

        if not paths:
            logger.error("[TopologyService ERROR] Không thể sinh kế hoạch nắn luồng: không có đường đi khả dụng.")
            return {
                "forward_rules": [],
                "reverse_rules": [],
                "path_id": None,
                "capacity_mbps": 0.0,
                "base_delay_ms": 0.0,
                "ospf_cost": None
            }

        target_str = str(raw_target).strip()
        target_dpid = parse_switch_dpid(target_str)
        target_norm = str(target_dpid) if target_dpid is not None else target_str

        chosen_path = paths.get(target_str) or paths.get(target_norm)

        # Báo cáo thất bại tường minh (Explicit Failure Contract theo Principle VIII):
        # Khi không tìm thấy target_path_id, ghi log ERROR chi tiết và trả về plan rỗng (forward_rules = [], reverse_rules = [])
        # để caller (routes.py) từ chối lệnh nắn luồng (return False) một cách an toàn mà không làm sập tiến trình backend.
        if not chosen_path:
            logger.error(
                f"[TopologyService ERROR] Không tìm thấy path_id tương ứng với '{raw_target}' "
                f"trong các tuyến khả dụng: {list(paths.keys())}."
            )
            return {
                "forward_rules": [],
                "reverse_rules": [],
                "path_id": None,
                "capacity_mbps": 0.0,
                "base_delay_ms": 0.0,
                "ospf_cost": None
            }

        return {
            "forward_rules": chosen_path.get("forward_rules", []),
            "reverse_rules": chosen_path.get("reverse_rules", []),
            "path_id": chosen_path.get("path_id"),
            "capacity_mbps": chosen_path.get("capacity_mbps"),
            "base_delay_ms": chosen_path.get("base_delay_ms"),
            "ospf_cost": chosen_path.get("ospf_cost")
        }

    def get_total_switch_count(self) -> int:
        """Đếm động số lượng Switch thực tế trong topology metadata (không hardcode 17)."""
        devices = self.metadata.get("devices", {})
        return len([
            k for k, v in devices.items()
            if "dpid" in v
        ])


# Singleton instance sử dụng chung cho toàn backend
topology_service = TopologyService()
