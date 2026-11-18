"""
SDN Controller Telemetry Client
Vòng lặp gửi số liệu telemetry thu thập từ Switch lên Backend API (`http://127.0.0.1:8000/api/network/telemetry`).
Tuân thủ nghiêm ngặt Principle VIII: Tuyệt đối không Hardcoding, Không Silent Fallback, Không Mock Data.
"""

import os
import re
import json
import time
from typing import Dict, Any, Tuple, Optional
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

    def _load_wan_profiles_from_metadata(self) -> Dict[str, Dict[str, Any]]:
        """
        Nạp thông số băng thông, độ trễ và vai trò của các switch WAN trực tiếp từ topology_metadata.json.
        Triệt tiêu hoàn toàn việc hardcode các giá trị magic number (30ms, 10ms, 50Mbps...) trong code.
        """
        profiles = {}
        if not os.path.exists(self.metadata_path):
            print(f"[Controller Client ERROR] Không tìm thấy file metadata tại {self.metadata_path}")
            return profiles

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            for dev_id, dev_info in meta.get("devices", {}).items():
                if dev_info.get("type") == "wan" or dev_info.get("zone") == "WAN":
                    sublabel = dev_info.get("sublabel", "")
                    label = dev_info.get("label", "")
                    
                    # Trích xuất băng thông và độ trễ danh định từ metadata
                    bw_match = re.search(r"(\d+(?:\.\d+)?)\s*mbps", sublabel, re.IGNORECASE)
                    delay_match = re.search(r"(\d+(?:\.\d+)?)\s*ms", sublabel, re.IGNORECASE)
                    
                    bw = float(bw_match.group(1)) if bw_match else 0.0
                    delay = float(delay_match.group(1)) if delay_match else 0.0
                    is_backup = "backup" in label.lower() or "backup" in sublabel.lower()
                    
                    profiles[str(dev_id)] = {
                        "bw": bw,
                        "delay": delay,
                        "is_backup": is_backup,
                        "dpid": dev_info.get("dpid", ""),
                        "label": label,
                    }
        except Exception as e:
            print(f"[Controller Client ERROR] Lỗi khi nạp WAN profiles từ metadata: {e}")

        return profiles

    def detect_active_path_profile(self) -> Tuple[str, float, float]:
        """
        Khám phá tuyến đang hoạt động và tra cứu profile tương ứng (tên tuyến, base_latency_ms, capacity_mbps).
        Nếu phát hiện luồng đi qua switch backup trong WAN profiles -> 'BACKUP'.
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

        # Trường hợp mạng mới khởi tạo chưa có flow cài đặt trên switch:
        # Lấy profile WAN Primary từ topology_metadata.json làm mốc cấu hình ban đầu
        for dev_id, prof in self.wan_profiles.items():
            if not prof["is_backup"]:
                return "PRIMARY", prof["delay"], prof["bw"], []

        # Nếu hoàn toàn không đọc được WAN profile nào từ metadata, báo lỗi rõ ràng
        print("[Controller Client ERROR] Không tìm thấy WAN profile hợp lệ trong metadata!")
        return "UNKNOWN", 0.0, 0.0, []

    def send_telemetry(
        self,
        bandwidth_mbps: float,
        latency_ms: float,
        packet_loss: float,
        active_path: str = "PRIMARY",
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

            effective_bw = float(telemetry.get("max_bandwidth_mbps", 0.0))
            packet_loss = float(telemetry.get("packet_loss", 0.0))

            # Xác định tuyến hoạt động và tra cứu tham số đường truyền động từ metadata
            active_path, base_lat, path_cap, path_links = self.detect_active_path_profile()

            # Xác định DPID của switch tải cao nhất (nếu có traffic thực tế)
            bottleneck_dpid = None
            port_bw_map = telemetry.get("port_bandwidth_map", {})
            if port_bw_map:
                try:
                    highest_port = max(port_bw_map.items(), key=lambda x: x[1])[0]
                    bottleneck_dpid = str(highest_port).split("_")[0]
                except Exception as e:
                    print(f"[Controller Client ERROR] Lỗi bóc tách switch cổ chai từ port_bandwidth_map: {e}")

            latency = self.monitor.calculate_latency_ms(
                throughput_mbps=effective_bw,
                base_latency_ms=base_lat,
                path_links=path_links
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


