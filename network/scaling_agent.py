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
from pathlib import Path
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

from network.config import SCENARIOS_DIR
from network.scenario_engine import ScenarioEngine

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


def _verify_link_exists(u_node: Any, v_node: Any) -> bool:
    """Kiểm tra hai node có liên kết vật lý trực tiếp trên Mininet hay không."""
    links_between = getattr(u_node, "linksBetween", None)
    if callable(links_between):
        return bool(links_between(v_node))

    u_intfs = getattr(u_node, "intfs", None)
    if isinstance(u_intfs, dict):
        for intf in u_intfs.values():
            lnk = getattr(intf, "link", None)
            if lnk is None:
                continue
            n1 = getattr(getattr(lnk, "intf1", None), "node", None)
            n2 = getattr(getattr(lnk, "intf2", None), "node", None)
            if (n1 is u_node and n2 is v_node) or (n1 is v_node and n2 is u_node):
                return True
    return False


def set_link_status(net: Any, node1: Any, node2: Any, action: str) -> Dict[str, Any]:
    """Đổi trạng thái UP/DOWN của một liên kết vật lý bất kỳ trên Mininet (Zero Hardcoding)."""
    if net is None:
        raise RuntimeError("Mininet network instance is not initialized.")

    act = str(action or "").strip().lower()
    if act not in ("down", "up"):
        raise ValueError(f"Hành động 'action' không hợp lệ: '{action}'. Chỉ chấp nhận 'down' hoặc 'up'.")

    u_node = _resolve_mininet_node(net, node1)
    v_node = _resolve_mininet_node(net, node2)
    if not _verify_link_exists(u_node, v_node):
        raise KeyError(
            f"Không tìm thấy liên kết vật lý trực tiếp giữa '{getattr(u_node, 'name', node1)}' "
            f"và '{getattr(v_node, 'name', node2)}' trên Mininet."
        )

    u_name = str(getattr(u_node, "name", node1))
    v_name = str(getattr(v_node, "name", node2))
    net.configLinkStatus(u_name, v_name, act)
    return {"node1": u_name, "node2": v_name, "action": act}


class MininetScalingAgent:
    """HTTP control server chạy nền bên trong tiến trình Mininet runner."""

    def __init__(
        self,
        net: Any,
        host: str = "0.0.0.0",
        port: int = 8090,
        rate_applier: Optional[Callable[[Any, float], float]] = None,
        scenarios_dir: Optional[Path] = None,
        dry_run_scenarios: bool = False,
    ):
        self.net = net
        self.host = host
        self.port = int(port)
        self.rate_applier = rate_applier
        self.scenarios_dir = Path(scenarios_dir) if scenarios_dir is not None else Path(SCENARIOS_DIR)
        self.dry_run_scenarios = bool(dry_run_scenarios)
        self._lock = threading.Lock()
        self._scenario_lock = threading.Lock()
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

        self._scenario_engine: Optional[ScenarioEngine] = None
        self._scenario_thread: Optional[threading.Thread] = None
        self._scenario_state: str = "IDLE"
        self._scenario_file: Optional[str] = None
        self._scenario_name: Optional[str] = None
        self._scenario_description: Optional[str] = None
        self._scenario_seed: Optional[int] = None
        self._scenario_total_duration_sec: int = 0
        self._scenario_last_elapsed_sec: int = 0
        self._scenario_last_error: Optional[str] = None
        self._scenario_stop_requested: bool = False

    def _resolve_scenario_path(self, scenario_ref: str) -> Path:
        raw = str(scenario_ref or "").strip()
        if not raw:
            raise ValueError("Thiếu tên hoặc đường dẫn file kịch bản ('scenario_file').")
        base_dir = self.scenarios_dir.resolve()
        candidate = Path(raw)
        resolved = candidate.resolve() if candidate.is_absolute() else (base_dir / candidate).resolve()
        try:
            resolved.relative_to(base_dir)
        except ValueError as e:
            raise ValueError(f"Đường dẫn kịch bản '{raw}' nằm ngoài thư mục cho phép '{base_dir}'.") from e
        if not resolved.is_file() or resolved.suffix.lower() not in (".yaml", ".yml"):
            raise FileNotFoundError(f"Không tìm thấy file kịch bản YAML hợp lệ: '{resolved.name}'.")
        return resolved

    def get_scenario_status(self) -> Dict[str, Any]:
        """Trả về trạng thái thực tế của ScenarioEngine đang chạy trên Mininet."""
        with self._scenario_lock:
            engine = self._scenario_engine
            thread = self._scenario_thread
            is_running = bool(
                self._scenario_state == "RUNNING"
                and engine is not None
                and (engine.running or (thread is not None and thread.is_alive()))
            )
            elapsed = int(engine.current_second) if (engine is not None and is_running) else int(self._scenario_last_elapsed_sec)
            return {
                "running": is_running,
                "state": self._scenario_state,
                "scenario_file": self._scenario_file,
                "scenario_name": self._scenario_name,
                "description": self._scenario_description,
                "seed": self._scenario_seed,
                "elapsed_sec": elapsed,
                "total_duration_sec": int(self._scenario_total_duration_sec),
                "last_error": self._scenario_last_error,
            }

    def stop_scenario(self) -> Dict[str, Any]:
        """Dừng sạch kịch bản hiện tại, kill iPerf3 và phục hồi toàn bộ link."""
        with self._scenario_lock:
            engine = self._scenario_engine
            thread = self._scenario_thread
            if engine is not None:
                self._scenario_stop_requested = True
                engine.running = False
                engine._stop_event.set()

        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)

        if engine is not None:
            engine.cleanup(net=self.net)

        with self._scenario_lock:
            if self._scenario_engine is not None:
                self._scenario_last_elapsed_sec = int(self._scenario_engine.current_second)
                if self._scenario_state == "RUNNING":
                    self._scenario_state = "STOPPED"
            else:
                self._scenario_state = "IDLE"
                self._scenario_last_elapsed_sec = 0

        return self.get_scenario_status()

    def start_scenario(
        self,
        scenario_ref: str,
        seed: Optional[int] = None,
        time_scale: float = 1.0,
    ) -> Dict[str, Any]:
        """Khởi chạy ScenarioEngine nền trên Mininet `net` (tự động dừng sạch kịch bản cũ nếu có)."""
        resolved_path = self._resolve_scenario_path(scenario_ref)
        parsed_seed = int(seed) if seed is not None else None
        engine = ScenarioEngine(
            scenario_path=str(resolved_path),
            seed=parsed_seed,
            dry_run=self.dry_run_scenarios,
            time_scale=float(time_scale),
        )

        # Dừng sạch kịch bản đang chạy trước đó (nếu có)
        self.stop_scenario()

        with self._scenario_lock:
            self._scenario_engine = engine
            self._scenario_state = "RUNNING"
            self._scenario_file = resolved_path.name
            self._scenario_name = str(engine.name)
            self._scenario_description = str(engine.description or "")
            self._scenario_seed = int(engine.seed)
            self._scenario_total_duration_sec = int(engine.total_duration)
            self._scenario_last_elapsed_sec = 0
            self._scenario_last_error = None
            self._scenario_stop_requested = False

            def _worker() -> None:
                try:
                    engine.run(net=self.net, register_signals=False)
                    with self._scenario_lock:
                        if self._scenario_engine is engine:
                            self._scenario_last_elapsed_sec = int(engine.current_second)
                            if self._scenario_stop_requested:
                                self._scenario_state = "STOPPED"
                            else:
                                self._scenario_state = "COMPLETED"
                except Exception as exc:
                    logger.error(
                        f"[ScalingAgent Scenario ERROR] Lỗi thực thi kịch bản '{resolved_path.name}': {exc}",
                        exc_info=True,
                    )
                    with self._scenario_lock:
                        if self._scenario_engine is engine:
                            self._scenario_last_elapsed_sec = int(engine.current_second)
                            self._scenario_state = "FAILED"
                            self._scenario_last_error = str(exc)

            worker = threading.Thread(
                target=_worker,
                name=f"scenario-runner-{resolved_path.stem}",
                daemon=True,
            )
            self._scenario_thread = worker
            worker.start()

        return self.get_scenario_status()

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

            def _read_json_dict(self) -> Optional[Dict[str, Any]]:
                try:
                    content_len = int(self.headers.get("Content-Length", "0"))
                    raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
                    payload = json.loads(raw_body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError) as e:
                    self._send_json(400, {"success": False, "error": f"JSON không hợp lệ: {e}"})
                    return None
                if not isinstance(payload, dict):
                    self._send_json(400, {"success": False, "error": "Payload phải là JSON object."})
                    return None
                return payload

            def do_GET(self) -> None:
                clean_path = self.path.split("?", 1)[0].rstrip("/")
                if clean_path == "/health":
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
                if clean_path == "/api/scenarios/status":
                    self._send_json(200, {"success": True, **agent.get_scenario_status()})
                    return
                self._send_json(404, {"success": False, "error": f"Unknown GET endpoint: {self.path}"})

            def do_POST(self) -> None:
                clean_path = self.path.split("?", 1)[0].rstrip("/")

                if clean_path == "/api/links/scale":
                    payload = self._read_json_dict()
                    if payload is None:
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
                    return

                if clean_path == "/api/links/status":
                    payload = self._read_json_dict()
                    if payload is None:
                        return
                    for req_k in ("node1", "node2", "action"):
                        if req_k not in payload:
                            self._send_json(400, {"success": False, "error": f"Thiếu trường bắt buộc '{req_k}'."})
                            return
                    try:
                        with agent._lock:
                            updated = set_link_status(
                                agent.net,
                                payload["node1"],
                                payload["node2"],
                                payload["action"],
                            )
                        self._send_json(200, {"success": True, **updated})
                    except (KeyError, ValueError) as e:
                        logger.error(f"[ScalingAgent] Yêu cầu đổi trạng thái link không hợp lệ: {e}")
                        self._send_json(400, {"success": False, "error": str(e)})
                    except Exception as e:
                        logger.error(f"[ScalingAgent] Lỗi đổi trạng thái link: {e}", exc_info=True)
                        self._send_json(500, {"success": False, "error": str(e)})
                    return

                if clean_path == "/api/scenarios/start":
                    payload = self._read_json_dict()
                    if payload is None:
                        return
                    scenario_ref = payload.get("scenario_file") or payload.get("scenario_path") or ""
                    raw_seed = payload.get("seed")
                    if isinstance(raw_seed, bool):
                        self._send_json(400, {"success": False, "error": "'seed' không thể là boolean."})
                        return
                    raw_scale = payload.get("time_scale", 1.0)
                    try:
                        status_data = agent.start_scenario(
                            scenario_ref=str(scenario_ref),
                            seed=int(raw_seed) if raw_seed is not None else None,
                            time_scale=float(raw_scale),
                        )
                        self._send_json(200, {"success": True, "status": status_data})
                    except FileNotFoundError as e:
                        logger.error(f"[ScalingAgent] Không tìm thấy file kịch bản: {e}")
                        self._send_json(404, {"success": False, "error": str(e)})
                    except (KeyError, ValueError, TypeError) as e:
                        logger.error(f"[ScalingAgent] Tham số khởi chạy kịch bản không hợp lệ: {e}")
                        self._send_json(400, {"success": False, "error": str(e)})
                    except Exception as e:
                        logger.error(f"[ScalingAgent] Lỗi khởi chạy kịch bản: {e}", exc_info=True)
                        self._send_json(500, {"success": False, "error": str(e)})
                    return

                if clean_path == "/api/scenarios/stop":
                    try:
                        status_data = agent.stop_scenario()
                        self._send_json(200, {"success": True, "status": status_data})
                    except Exception as e:
                        logger.error(f"[ScalingAgent] Lỗi dừng kịch bản: {e}", exc_info=True)
                        self._send_json(500, {"success": False, "error": str(e)})
                    return

                self._send_json(404, {"success": False, "error": f"Unknown POST endpoint: {self.path}"})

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
        """Dừng sạch sẽ kịch bản (nếu có) và đóng HTTP control server khi kết thúc Mininet."""
        try:
            self.stop_scenario()
        except Exception as e:
            logger.error(f"[ScalingAgent] Lỗi khi dọn dẹp kịch bản lúc stop agent: {e}", exc_info=True)

        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception as e:
                logger.error(f"[ScalingAgent] Lỗi khi đóng HTTP server: {e}", exc_info=True)
            finally:
                self._server = None
                self._thread = None
