"""
Privileged Mininet Link-Rate Scaling Control Agent (FR-005 & Clarifications).
Chạy song song với Mininet Runner (`network/topo_v1.py`), nhận lệnh HTTP JSON
từ Backend AI để cập nhật tốc độ `tc`/TCLink theo cặp đầu mút `(src, src_port, dst, dst_port)`
mà không hardcode tên interface (`s12-eth3`), hỗ trợ cả triển khai cùng máy và tách host.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import math
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("network.scaling_agent")


def _resolve_mininet_node(net: Any, node_id: Any) -> Any:
    """Phân giải đối tượng node trong Mininet `net` từ ID đa hình ('12', 's12', 'leaf1')."""
    if net is None:
        raise RuntimeError("Mininet network instance is not initialized.")

    raw = str(node_id).strip()
    candidates = [raw]
    if raw.isdigit():
        candidates.append(f"s{raw}")
    elif raw.lower().startswith("s") and raw[1:].isdigit():
        candidates.append(raw[1:])

    name_map = getattr(net, "nameToNode", None)
    if isinstance(name_map, dict):
        for cand in candidates:
            if cand in name_map:
                return name_map[cand]

    getter = getattr(net, "get", None)
    if callable(getter):
        for cand in candidates:
            try:
                node = getter(cand)
                if node is not None:
                    return node
            except KeyError as e:
                logger.debug(f"[ScalingAgent] Node candidate '{cand}' không có trong net.get: {e}")

    raise KeyError(f"Không tìm thấy node Mininet cho định danh '{raw}' (đã thử {candidates}).")


def _resolve_link_interfaces(
    net: Any,
    src: Any,
    src_port: int,
    dst: Any,
    dst_port: int,
) -> Tuple[Any, Any]:
    """Tra cứu động hai đối tượng Intf kết nối cặp (src, src_port) <-> (dst, dst_port)."""
    u_node = _resolve_mininet_node(net, src)
    v_node = _resolve_mininet_node(net, dst)

    u_intfs = getattr(u_node, "intfs", {})
    v_intfs = getattr(v_node, "intfs", {})
    u_intf = u_intfs.get(int(src_port))
    v_intf = v_intfs.get(int(dst_port))

    if u_intf is None:
        raise KeyError(f"Switch/Host '{src}' không có interface tại port {src_port}.")
    if v_intf is None:
        raise KeyError(f"Switch/Host '{dst}' không có interface tại port {dst_port}.")

    u_link = getattr(u_intf, "link", None)
    v_link = getattr(v_intf, "link", None)
    if u_link is not None and v_link is not None and u_link is not v_link:
        raise ValueError(
            f"Interface {getattr(u_intf, 'name', src_port)} và {getattr(v_intf, 'name', dst_port)} "
            f"không thuộc cùng một liên kết vật lý."
        )
    return u_intf, v_intf


def _configure_intf_rate(intf: Any, rate_mbps: float) -> float:
    """Áp dụng rate_mbps lên interface Mininet và trả về băng thông cũ trước khi đổi."""
    params = dict(getattr(intf, "params", {}) or {})
    prev_bw = float(params.get("bw", 0.0) or 0.0)
    cfg_kwargs: Dict[str, Any] = {"bw": float(rate_mbps)}
    if "delay" in params and params["delay"] is not None:
        cfg_kwargs["delay"] = params["delay"]
    if "max_queue_size" in params and params["max_queue_size"] is not None:
        cfg_kwargs["max_queue_size"] = params["max_queue_size"]

    result = intf.config(**cfg_kwargs)
    if isinstance(result, dict) and result.get("error"):
        raise RuntimeError(f"Lỗi tc config trên {getattr(intf, 'name', intf)}: {result['error']}")
    return prev_bw


def apply_links_rate_batch(
    net: Any,
    links_payload: List[Dict[str, Any]],
    rate_applier: Optional[Callable[[Any, float], float]] = None,
) -> List[Dict[str, Any]]:
    """
    Áp dụng thay đổi băng thông theo batch nguyên tử trên Mininet `net`:
    - Fail-fast nếu payload rỗng, rate_mbps <= 0 / non-finite, hoặc thiếu node/port.
    - Rollback toàn bộ interface đã đổi trước đó trong batch nếu một bước thất bại.
    """
    if not isinstance(links_payload, list) or not links_payload:
        raise ValueError("Danh sách 'links' phải là mảng khác rỗng.")

    applier = rate_applier or _configure_intf_rate
    resolved_items: List[Tuple[Dict[str, Any], Any, Any, float]] = []

    for idx, item in enumerate(links_payload):
        if not isinstance(item, dict):
            raise ValueError(f"Phần tử links[{idx}] phải là JSON object.")
        for req_k in ("src", "src_port", "dst", "dst_port", "rate_mbps"):
            if req_k not in item:
                raise KeyError(f"Phần tử links[{idx}] thiếu trường bắt buộc '{req_k}'.")

        raw_rate = item["rate_mbps"]
        if isinstance(raw_rate, bool):
            raise ValueError(f"links[{idx}].rate_mbps không thể là boolean.")
        rate_mbps = float(raw_rate)
        if not math.isfinite(rate_mbps) or rate_mbps <= 0.0:
            raise ValueError(f"links[{idx}].rate_mbps phải là số hữu hạn > 0, nhận: {raw_rate}.")

        src_port = int(item["src_port"])
        dst_port = int(item["dst_port"])
        u_intf, v_intf = _resolve_link_interfaces(net, item["src"], src_port, item["dst"], dst_port)
        resolved_items.append((item, u_intf, v_intf, rate_mbps))

    rollback_stack: List[Tuple[Any, float]] = []
    applied: List[Dict[str, Any]] = []
    try:
        for item, u_intf, v_intf, rate_mbps in resolved_items:
            prev_u = applier(u_intf, rate_mbps)
            rollback_stack.append((u_intf, prev_u))
            prev_v = applier(v_intf, rate_mbps)
            rollback_stack.append((v_intf, prev_v))

            applied.append(
                {
                    "src": str(item["src"]),
                    "src_port": int(item["src_port"]),
                    "dst": str(item["dst"]),
                    "dst_port": int(item["dst_port"]),
                    "interfaces": [
                        str(getattr(u_intf, "name", f"{item['src']}:{item['src_port']}")),
                        str(getattr(v_intf, "name", f"{item['dst']}:{item['dst_port']}")),
                    ],
                    "rate_mbps": rate_mbps,
                }
            )
        return applied
    except Exception as e:
        logger.error(f"[ScalingAgent ERROR] Áp dụng batch rate thất bại ({e}); thực hiện rollback {len(rollback_stack)} interface.")
        for intf, prev_rate in reversed(rollback_stack):
            if prev_rate > 0.0:
                try:
                    applier(intf, prev_rate)
                except Exception as rb_err:
                    logger.error(
                        f"[ScalingAgent Rollback ERROR] Không thể rollback interface {getattr(intf, 'name', intf)}: {rb_err}",
                        exc_info=True,
                    )
        raise


class MininetScalingAgent:
    """HTTP control server chạy nền bên trong tiến trình Mininet runner."""

    def __init__(
        self,
        net: Any,
        host: str = "0.0.0.0",
        port: int = 8090,
        rate_applier: Optional[Callable[[Any, float], float]] = None,
    ):
        self.net = net
        self.host = host
        self.port = int(port)
        self.rate_applier = rate_applier
        self._lock = threading.Lock()
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def _build_handler(self):
        agent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                logger.debug("[ScalingAgent HTTP] " + (format % args))

            def _send_json(self, status_code: int, payload: Dict[str, Any]) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                if self.path.rstrip("/") == "/health":
                    switches = getattr(agent.net, "switches", [])
                    links = getattr(agent.net, "links", [])
                    self._send_json(
                        200,
                        {
                            "status": "ok",
                            "active_switches": len(switches) if switches is not None else 0,
                            "active_links": len(links) if links is not None else 0,
                        },
                    )
                    return
                self._send_json(404, {"success": False, "error": f"Unknown GET endpoint: {self.path}"})

            def do_POST(self) -> None:
                if self.path.rstrip("/") != "/api/links/scale":
                    self._send_json(404, {"success": False, "error": f"Unknown POST endpoint: {self.path}"})
                    return

                try:
                    content_len = int(self.headers.get("Content-Length", "0"))
                    raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
                    payload = json.loads(raw_body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError) as e:
                    self._send_json(400, {"success": False, "error": f"JSON không hợp lệ: {e}"})
                    return

                if not isinstance(payload, dict):
                    self._send_json(400, {"success": False, "error": "Payload phải là JSON object."})
                    return

                try:
                    with agent._lock:
                        applied = apply_links_rate_batch(
                            agent.net,
                            payload.get("links", []),
                            rate_applier=agent.rate_applier,
                        )
                    self._send_json(200, {"success": True, "applied": applied})
                except (KeyError, ValueError) as e:
                    logger.error(f"[ScalingAgent] Yêu cầu scale không hợp lệ: {e}")
                    self._send_json(400, {"success": False, "error": str(e)})
                except Exception as e:
                    logger.error(f"[ScalingAgent] Lỗi thực thi scale liên kết: {e}", exc_info=True)
                    self._send_json(500, {"success": False, "error": str(e)})

        return _Handler

    def start(self) -> Tuple[str, int]:
        """Khởi động HTTP server nền và trả về (host, bound_port)."""
        if self._server is not None:
            return self.host, int(self._server.server_address[1])

        self._server = ThreadingHTTPServer((self.host, self.port), self._build_handler())
        bound_port = int(self._server.server_address[1])
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        logger.info(f"[ScalingAgent] Đang lắng nghe kênh điều khiển tại http://{self.host}:{bound_port}/api/links/scale")
        return self.host, bound_port

    def stop(self) -> None:
        """Dừng sạch sẽ HTTP control server khi kết thúc Mininet."""
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception as e:
                logger.error(f"[ScalingAgent] Lỗi khi đóng HTTP server: {e}", exc_info=True)
            finally:
                self._server = None
                self._thread = None
