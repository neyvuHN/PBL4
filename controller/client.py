"""
SDN Controller Telemetry Client
Vòng lặp gửi số liệu telemetry thu thập từ Switch lên Backend API (`http://127.0.0.1:8000/api/network/telemetry`).
Tuân thủ nghiêm ngặt Principle VIII: Tuyệt đối không Hardcoding, Không Silent Fallback, Không Mock Data.
"""

import os
import json
import time
from typing import Dict, Any, Tuple, Optional, List
import requests
from controller.monitor import ControllerMonitor
from network.config import BACKEND_URL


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
        self.wan_profiles: Dict[str, Dict[str, Any]] = self._load_wan_profiles_from_metadata()
        self.wan_port_map: Dict[str, Any] = self._load_wan_ports_from_metadata()

    def _load_wan_profiles_from_metadata(self) -> Dict[str, Dict[str, Any]]:
        """
        Nạp thông số băng thông, độ trễ và vai trò của các switch WAN trực tiếp từ 
        cấu trúc link_profiles chuẩn trong topology_metadata.json (Zero Hardcoding).
        Tuyệt đối không dùng sublabel (thuộc tính UI) và không dùng Regex bóc tách chuỗi.
        """
        profiles = {}
        if not os.path.exists(self.metadata_path):
            print(f"[Controller Client ERROR] Không tìm thấy file metadata tại {self.metadata_path}")
            return profiles

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            devices = meta.get("devices", {})
            link_profiles = meta.get("link_profiles", {})

            # 1. Tìm các switch WAN từ devices
            wan_switch_ids = {
                str(dev_id): dev_info
                for dev_id, dev_info in devices.items()
                if dev_info.get("type") == "wan" or dev_info.get("zone") == "WAN"
            }

            # 2. Đọc trực tiếp băng thông, độ trễ từ link_profiles của các liên kết WAN
            for lk in meta.get("links", []):
                u, v = str(lk.get("src", "")), str(lk.get("dst", ""))
                wan_id = u if u in wan_switch_ids else (v if v in wan_switch_ids else None)
                if not wan_id or wan_id in profiles:
                    continue

                pair_key = f"{u}-{v}"
                rev_pair = f"{v}-{u}"
                prof = link_profiles.get(pair_key) or link_profiles.get(rev_pair)

                if prof:
                    bw_raw = str(prof.get("bandwidth", "0")).upper().replace("M", "").replace("BPS", "").strip()
                    delay_raw = str(prof.get("delay", "0")).lower().replace("ms", "").strip()
                    role = str(prof.get("role", "")).lower()

                    profiles[wan_id] = {
                        "bw": float(bw_raw) if bw_raw else 0.0,
                        "delay": float(delay_raw) if delay_raw else 0.0,
                        "is_backup": "backup" in role,
                        "dpid": wan_switch_ids[wan_id].get("dpid", ""),
                        "label": wan_switch_ids[wan_id].get("label", ""),
                    }
        except Exception as e:
            print(f"[Controller Client ERROR] Lỗi khi nạp WAN profiles từ link_profiles: {e}")

        return profiles

    def _load_wan_ports_from_metadata(self) -> Dict[str, Any]:
        """
        Nạp cấu hình ánh xạ cổng của các liên kết WAN từ topology_metadata.json (Zero Hardcoding).
        Xác định tập cổng switch cho từng tuyến đường (PRIMARY, BACKUP) và theo từng cặp liên kết ('u-v').
        """
        port_mapping: Dict[str, Any] = {
            "link_to_ports": {},
            "PRIMARY": set(),
            "BACKUP": set(),
            "ALL_WAN": set()
        }
        if not os.path.exists(self.metadata_path):
            return port_mapping

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            devices = meta.get("devices", {})
            for lk in meta.get("links", []):
                u, v = str(lk.get("src", "")), str(lk.get("dst", ""))
                u_p, v_p = lk.get("src_port"), lk.get("dst_port")
                if not (u and v and u_p is not None and v_p is not None):
                    continue

                role = str(lk.get("role", "")).lower()
                u_dev = devices.get(u, {})
                v_dev = devices.get(v, {})

                # 1. Liên kết là WAN nếu một trong hai đầu cắm vào switch WAN:
                is_wan = (u_dev.get("type") == "wan" or v_dev.get("type") == "wan")
                if not is_wan:
                    continue

                p_keys = [
                    f"s{u}_{u_p}", f"{u}_{u_p}",
                    f"s{v}_{v_p}", f"{v}_{v_p}"
                ]
                port_mapping["ALL_WAN"].update(p_keys)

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

                # 2. Tuyến là Backup nếu switch hoặc liên kết thuộc phân đoạn WAN Backup (WAN3):
                # Switch WAN 17 là switch Backup, hoặc role của liên kết có chữ "backup"
                is_backup = (
                    "backup" in role or
                    u_dev.get("label", "").lower().find("backup") != -1 or
                    v_dev.get("label", "").lower().find("backup") != -1
                )
                if is_backup:
                    port_mapping["BACKUP"].update(p_keys)
                else:
                    port_mapping["PRIMARY"].update(p_keys)

        except Exception as e:
            print(f"[Controller Client ERROR] Lỗi khi nạp ánh xạ cổng WAN từ metadata: {e}")

        port_mapping["PRIMARY"] = list(port_mapping["PRIMARY"])
        port_mapping["BACKUP"] = list(port_mapping["BACKUP"])
        port_mapping["ALL_WAN"] = list(port_mapping["ALL_WAN"])
        return port_mapping

    def _get_ports_for_active_path(self, active_path: str, path_links: List[str]) -> List[str]:
        """
        Trích xuất danh sách các cổng switch mục tiêu tương ứng với tuyến đang hoạt động.
        Ưu tiên tra cứu chính xác theo path_links của luồng thực tế.
        """
        ports = []
        if path_links:
            link_to_ports = self.wan_port_map.get("link_to_ports", {})
            for lk in path_links:
                norm_lk = str(lk).replace("s", "").strip()
                if norm_lk in link_to_ports:
                    ports.extend(link_to_ports[norm_lk])

        if not ports:
            ports = self.wan_port_map.get(active_path, [])

        return list(dict.fromkeys(ports))

    def detect_active_path_profile(self) -> Tuple[str, float, float, List[str]]:
        """
        Khám phá tuyến đang hoạt động và tra cứu profile tương ứng (tên tuyến, base_latency_ms, capacity_mbps).
        Nếu phát hiện luồng đi qua switch backup trong WAN profiles -> 'BACKUP'.
        Nếu mạng rảnh rỗi hoặc chưa có luồng qua WAN -> 'IDLE' (tuân thủ Principle II & VIII.2).
        Xử lý ngoại lệ minh bạch, tuyệt đối không nuốt lỗi bằng pass (No Silent Fallback).
        """
        try:
            routes = self.monitor.get_active_routes()
            if routes:
                for r in routes:
                    path = r.get("path_dpids", [])
                    # Đối chiếu path với các WAN switch đã nạp từ metadata
                    for dev_id, prof in self.wan_profiles.items():
                        sw_dpid_hex = str(prof.get("dpid", "")).lower()
                        sw_id_str = str(dev_id)
                        sw_canonical = f"s{dev_id}"
                        
                        is_in_path = any(
                            str(d).lower() in (sw_dpid_hex, sw_id_str, sw_canonical)
                            or (isinstance(d, int) and (d == int(sw_id_str) if sw_id_str.isdigit() else False))
                            for d in path
                        )
                        if is_in_path:
                            path_name = "BACKUP" if prof["is_backup"] else "PRIMARY"
                            path_links = [f"{path[i]}-{path[i+1]}" for i in range(len(path)-1)]
                            return path_name, prof["delay"], prof["bw"], path_links
        except Exception as e:
            print(f"[Controller Client ERROR] Lỗi truy vấn get_active_routes() từ Controller: {e}")

        # Nếu hoàn toàn không đọc được WAN profile nào từ metadata, báo lỗi rõ ràng
        if not self.wan_profiles:
            print("[Controller Client ERROR] Không tìm thấy WAN profile hợp lệ trong metadata!")
            return "UNKNOWN", 0.0, 0.0, []

        # Khi mạng rảnh rỗi (idle) hoặc chưa có luồng nào đi qua phân đoạn WAN:
        # Tuân thủ Principle II & VIII.2: Trả về trạng thái IDLE trung thực, tuyệt đối không gán tuyến PRIMARY ảo.
        return "IDLE", 0.0, 0.0, []

    def send_telemetry(
        self,
        bandwidth_mbps: float,
        latency_ms: float,
        packet_loss: float,
        active_path: str = "IDLE",
        dpid: Optional[str] = None
    ) -> bool:
        """Gửi gói dữ liệu telemetry JSON lên REST API."""
        url = f"{self.backend_url}/api/network/telemetry"
        payload = {
            "dpid": str(dpid or "NONE"),
            "bandwidth_mbps": bandwidth_mbps,
            "latency_ms": latency_ms,
            "packet_loss": packet_loss,
            "active_path": active_path,
            "timestamp": time.time()
        }
        try:
            res = self.session.post(url, json=payload, timeout=1.0)
            return res.status_code == 200
        except Exception as e:
            print(f"[Controller Client ERROR] Gửi telemetry lên {url} thất bại: {e}")
            return False

    def run_loop(self):
        """Chạy vòng lặp đẩy dữ liệu liên tục."""
        print(f"[Controller Client] Bắt đầu vòng lặp telemetry tới {self.backend_url}...")
        while True:
            telemetry = self.monitor.get_network_telemetry()
            if not telemetry.get("is_connected"):
                # Tuân thủ Nguyên tắc VIII: Tuyệt đối không silent fallback gửi số liệu 0.0 giả khi Controller ngắt kết nối
                print(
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
                # Mạng rảnh rỗi: Không có luồng nào trên WAN -> Băng thông = 0.0 Mbps, không có switch cổ chai
                effective_bw = 0.0
                bottleneck_dpid = None
            else:
                # Tuyến đang hoạt động (PRIMARY hoặc BACKUP):
                # Thu thập các cổng thuộc tuyến từ path_links (hoặc từ profile WAN tương ứng)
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
                        bottleneck_dpid = str(highest_util_port).replace("s", "").split("_")[0]
                    else:
                        bottleneck_dpid = None
                else:
                    bottleneck_dpid = None

            packet_loss = float(telemetry.get("packet_loss", 0.0))

            latency = self.monitor.calculate_latency_ms(
                throughput_mbps=effective_bw,
                base_latency_ms=base_lat,
                path_links=path_links,
                link_capacity_mbps=path_cap if path_cap > 0.0 else None
            )

            success = self.send_telemetry(
                bandwidth_mbps=effective_bw,
                latency_ms=latency,
                packet_loss=packet_loss,
                active_path=active_path,
                dpid=bottleneck_dpid
            )
            status_str = "SUCCESS" if success else "FAILED (Waiting for Backend...)"
            print(
                f"[Controller Client] Telemetry (BW: {effective_bw:.2f} Mbps, Latency: {latency:.1f} ms, "
                f"Loss: {packet_loss:.2f}%, Path: {active_path}, DPID: {bottleneck_dpid or 'NONE'}) -> Backend: {status_str}"
            )
            time.sleep(self.interval_sec)


if __name__ == "__main__":
    client = ControllerClient()
    client.run_loop()


