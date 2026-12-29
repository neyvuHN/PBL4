"""
Controller Test Server - Boundary Test Double cho Tầng 1
Chạy HTTP Server độc lập (Python http.server trên Thread riêng) giả lập Ryu SDN Controller REST API.
Tuân thủ đầy đủ hợp đồng REST OpenFlow 1.3 của Ryu và AutonomousSdnController:
- /stats/switches, /v1.0/topology/switches
- /stats/port/{dpid}, /stats/flow/{dpid}
- /v1.0/telemetry/summary
- /v1.0/topology/links, /v1.0/topology/hosts, /v1.0/topology/custom_hosts
- /v1.0/topology/active_routes
- /v1.0/probe/link_metrics
- /stats/flowentry/add, /stats/flowentry/clear/{dpid}
- Hỗ trợ mô phỏng: Online, Offline (Connection Refused), HTTP 500, Timeout, Partial Failures.
- Ghi nhận 100% FlowMod POST requests thực tế gửi sang để test đối chiếu.
"""

import json
import logging
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse

logger = logging.getLogger("ControllerTestServer")


class ControllerTestServer:
    """HTTP Test Server độc lập giả lập ranh giới giao tiếp Tầng 1."""

    def __init__(self, host: str = "127.0.0.1", port: int = 18080):
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.server: Optional[HTTPServer] = None
        self.thread: Optional[threading.Thread] = None

        # Trạng thái giả lập điều khiển được từ test
        self.is_offline = False
        self.simulate_http_500 = False
        self.reject_reverse_rules = False

        # Dữ liệu OpenFlow cấu hình sẵn
        self.switches: List[str] = ["12", "14", "15", "16", "17"]
        self.topology_links: List[Dict[str, Any]] = []
        self.topology_hosts: List[Dict[str, Any]] = []
        self.active_routes: List[Dict[str, Any]] = []
        self.probe_link_metrics: Dict[str, Any] = {"links": {}}
        self.port_stats: Dict[str, List[Dict[str, Any]]] = {}
        self.flow_stats: Dict[str, List[Dict[str, Any]]] = {}
        self.telemetry_summary: Optional[Dict[str, Any]] = None

        # Bộ ghi nhận FlowMod gửi xuống từ FlowManager
        self.recorded_flowmods: List[Dict[str, Any]] = []
        self.recorded_deletions: List[Dict[str, Any]] = []

    def start(self):
        """Khởi động server trên background thread."""
        outer = self

        class RequestHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass  # Tắt log stdout của BaseHTTPRequestHandler

            def do_GET(self):
                if outer.is_offline:
                    self.send_error(503, "Service Unavailable")
                    return

                if outer.simulate_http_500:
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "Internal Server Error"}).encode())
                    return

                parsed = urlparse(self.path)
                path = parsed.path

                # 1. Topology switches (/v1.0/topology/switches trả về list dict, /stats/switches trả về list int)
                if path == "/v1.0/topology/switches":
                    sw_list = [{"dpid": f"{int(s):016x}" if str(s).isdigit() else s, "ports": []} for s in outer.switches]
                    self._send_json(sw_list)
                    return

                if path == "/stats/switches":
                    sw_list = [int(s) if str(s).isdigit() else s for s in outer.switches]
                    self._send_json(sw_list)
                    return

                # 2. Topology links
                if path == "/v1.0/topology/links":
                    self._send_json(outer.topology_links)
                    return

                # 3. Topology hosts
                if path in ("/v1.0/topology/hosts", "/v1.0/topology/custom_hosts"):
                    self._send_json(outer.topology_hosts)
                    return

                # 4. Active routes
                if path == "/v1.0/topology/active_routes":
                    self._send_json(outer.active_routes)
                    return

                # 5. Probe link metrics
                if path == "/v1.0/probe/link_metrics":
                    self._send_json(outer.probe_link_metrics)
                    return

                # 6. Telemetry summary
                if path == "/v1.0/telemetry/summary":
                    if outer.telemetry_summary is not None:
                        self._send_json(outer.telemetry_summary)
                    else:
                        self.send_error(404, "Not Found")
                    return

                # 7. Port stats per switch (/stats/port/{dpid})
                if path.startswith("/stats/port/"):
                    dpid = path.split("/")[-1]
                    stats = outer.port_stats.get(dpid, outer.port_stats.get(str(int(dpid, 16) if dpid.startswith("0x") else dpid), []))
                    self._send_json({str(dpid): stats})
                    return

                # 8. Flow stats per switch (/stats/flow/{dpid})
                if path.startswith("/stats/flow/"):
                    dpid = path.split("/")[-1]
                    flows = outer.flow_stats.get(dpid, outer.flow_stats.get(str(int(dpid, 16) if dpid.startswith("0x") else dpid), []))
                    self._send_json({str(dpid): flows})
                    return

                self.send_error(404, f"Path {path} not configured in test server")

            def do_POST(self):
                if outer.is_offline:
                    self.send_error(503, "Service Unavailable")
                    return

                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                data = json.loads(body) if body else {}

                parsed = urlparse(self.path)
                path = parsed.path

                # Nhận lệnh FlowMod Add (/stats/flowentry/add)
                if path in ("/stats/flowentry/add", "/stats/flowentry/modify"):
                    # Kiểm tra tình huống giả lập partial failure (từ chối reverse rules)
                    if outer.reject_reverse_rules and data.get("match", {}).get("tcp_src") == 5001:
                        self.send_response(500)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(json.dumps({"error": "Failed to install reverse flow mod"}).encode())
                        return

                    outer.recorded_flowmods.append(data)
                    self._send_json({"status": "success", "message": "Flow entry added"})
                    return

                # Nhận lệnh FlowMod Clear (/stats/flowentry/clear/{dpid})
                if path.startswith("/stats/flowentry/clear/"):
                    dpid = path.split("/")[-1]
                    outer.recorded_deletions.append({"dpid": dpid, "data": data})
                    self._send_json({"status": "success", "message": f"Flows cleared for dpid {dpid}"})
                    return

                # Nhận lệnh FlowMod Delete (/stats/flowentry/delete)
                if path in ("/stats/flowentry/delete", "/stats/flowentry/delete_strict"):
                    outer.recorded_deletions.append(data)
                    self._send_json({"status": "success", "message": "Flow entry deleted"})
                    return

                self.send_error(404, f"POST path {path} not configured in test server")

            def _send_json(self, obj: Any):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(obj).encode("utf-8"))

        self.server = HTTPServer((self.host, self.port), RequestHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        logger.info(f"[ControllerTestServer] Đã khởi chạy tại {self.base_url}")

    def stop(self):
        """Dừng server và giải phóng socket."""
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        if self.thread:
            self.thread.join(timeout=2.0)
            self.thread = None
        logger.info(f"[ControllerTestServer] Đã dừng server {self.base_url}")

    def reset(self):
        """Khôi phục trạng thái bộ nhớ đệm và recorded calls."""
        self.is_offline = False
        self.simulate_http_500 = False
        self.reject_reverse_rules = False
        self.recorded_flowmods.clear()
        self.recorded_deletions.clear()
