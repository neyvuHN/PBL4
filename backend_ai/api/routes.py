"""
API Routes: Telemetry, Status & Manual Override Endpoints
Cung cấp RESTful APIs phục vụ SDN Controller và Web Dashboard Frontend Next.js.
"""

import asyncio
import time
import logging
from fastapi import APIRouter, HTTPException
from backend_ai.schemas import (
    TelemetryData,
    ControlRequest,
    NetworkStatusResponse,
    PredictionResponse,
    TopologyResponse,
    TopFlowInfo,
    PortStatusEvent,
    ActiveProbeReport,
    PathInfo,
    ScenarioCatalogResponse,
    ScenarioRunRequest,
    LinkStatusControlRequest,
)
from backend_ai.ai.predictor import predictor_instance, InsufficientHistoryError
from backend_ai.decision.policy import policy_engine
from backend_ai.services.topology_service import topology_service
from backend_ai.services.telemetry_service import telemetry_service
from backend_ai.services.scenario_service import list_scenarios, resolve_scenario_file
from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor
from typing import Optional, Dict, Any, List, Tuple
from backend_ai.adapters.sdn.flow_manager import FlowManager, invert_match_fields
from backend_ai.adapters.sdn.scaling_executor import BandwidthScalingExecutor, HttpMininetScalingExecutor
from network.config import TELEMETRY_POLL_INTERVAL_SEC

router = APIRouter(prefix="/api/network", tags=["Network Telemetry & Control"])
logger = logging.getLogger("backend_ai.api.routes")


def get_monitor_instance() -> ControllerMonitor:
    """Truy xuất dynamic singleton ControllerMonitor qua TelemetryService (Bước 9)."""
    return telemetry_service.monitor


def get_flow_manager_instance() -> FlowManager:
    """Truy xuất dynamic singleton FlowManager qua TelemetryService (Bước 9)."""
    return telemetry_service.flow_manager


# Proxy tương thích ngược phục vụ các import cũ
class _LazyShimProxy:
    def __init__(self, getter):
        self._getter = getter

    def __getattr__(self, name):
        return getattr(self._getter(), name)

    def __setattr__(self, name, value):
        if name == "_getter":
            super().__setattr__(name, value)
        else:
            setattr(self._getter(), name, value)


monitor_instance = _LazyShimProxy(get_monitor_instance)
flow_manager_instance = _LazyShimProxy(get_flow_manager_instance)
topology_service.monitor = telemetry_service.monitor

_scaling_executor_instance: Optional[BandwidthScalingExecutor] = None


def get_scaling_executor_instance() -> BandwidthScalingExecutor:
    """Truy xuất singleton BandwidthScalingExecutor cho phép tiêm mock trong kiểm thử."""
    global _scaling_executor_instance
    if _scaling_executor_instance is None:
        _scaling_executor_instance = HttpMininetScalingExecutor()
    return _scaling_executor_instance


def set_scaling_executor_instance(executor: Optional[BandwidthScalingExecutor]) -> None:
    """Thiết lập hoặc reset BandwidthScalingExecutor (dùng trong test tích hợp)."""
    global _scaling_executor_instance
    _scaling_executor_instance = executor


def _to_ipv4_if_mac(ep_val: str) -> Optional[str]:
    ep_s = str(ep_val).strip()
    if ":" in ep_s and "." not in ep_s:
        dev = topology_service.devices_by_mac.get(ep_s.lower())
        if dev and dev.get("ip"):
            return str(dev["ip"]).split("/")[0].strip()
        return None
    return ep_s


def normalize_control_match_fields(raw_match: Dict[str, Any]) -> Dict[str, Any]:
    """
    Chuẩn hóa match_fields nhận từ UI/API (hỗ trợ cả L2 MAC từ flow_stats lẫn IPv4 5-tuple).
    Nếu client gửi địa chỉ MAC trong ipv4_src/ipv4_dst, tự động phân giải sang IPv4 thực từ SSOT metadata
    hoặc chuyển sang eth_src/eth_dst hợp lệ cho Ryu FlowMod (không để MAC rơi vào trường ipv4_src).
    """
    normalized = dict(raw_match)
    raw_src = normalized.get("ipv4_src")
    raw_dst = normalized.get("ipv4_dst")

    if raw_src is not None and raw_dst is not None:
        src_str = str(raw_src).strip()
        dst_str = str(raw_dst).strip()
        src_ipv4 = _to_ipv4_if_mac(src_str)
        dst_ipv4 = _to_ipv4_if_mac(dst_str)
        if src_ipv4 and dst_ipv4:
            normalized["eth_type"] = normalized.get("eth_type", 0x0800)
            normalized["ipv4_src"] = src_ipv4
            normalized["ipv4_dst"] = dst_ipv4
        elif ":" in src_str and ":" in dst_str and "." not in src_str and "." not in dst_str:
            normalized.pop("ipv4_src", None)
            normalized.pop("ipv4_dst", None)
            normalized.pop("eth_type", None)
            normalized.pop("ip_proto", None)
            normalized.pop("tcp_dst", None)
            normalized.pop("udp_dst", None)
            normalized["eth_src"] = src_str
            normalized["eth_dst"] = dst_str
        else:
            raise ValueError(
                f"Địa chỉ endpoint không hợp lệ trong match_fields: ipv4_src='{src_str}', ipv4_dst='{dst_str}'."
            )

    return normalized


def extract_elephant_flow_match(
    top_flows: list,
    target_path_id: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Trích xuất thông số 5-tuple của luồng nặng nhất (Elephant Flow) để cài đặt selective flow steering.
    Đảm bảo tính hạt mịn (Flow Granularity) thay vì bẻ thô toàn bộ cổng.
    Tuân thủ Nguyên tắc XI & VIII (Topology-Agnostic):
    - Nếu có target_path_id, ưu tiên chọn luồng có cặp endpoints (src_ip -> dst_ip) có đường đi
      khả dụng qua transit target_path_id đó (tránh bẻ nhầm luồng nội bộ LAN/Data Center).
    - Tương thích ngược hoàn toàn: nếu không truyền target_path_id hoặc không khớp luồng riêng biệt,
      lấy luồng đầu tiên hợp lệ theo thứ tự băng thông.
    """
    if not top_flows:
        return None

    # Lọc ứng viên phù hợp với target_path_id theo đồ thị động
    selected_flow = None
    if target_path_id:
        target_str = str(target_path_id).strip()
        for flow in top_flows:
            s_ip = flow.get("src_ip")
            d_ip = flow.get("dst_ip")
            if not s_ip or not d_ip:
                continue
            # Kiểm tra xem 2 endpoint có cắm cùng 1 switch nội bộ (LAN) không. Nếu cùng switch thì không phải transit flow.
            sw_src = topology_service._resolve_switch_for_endpoint(s_ip)
            sw_dst = topology_service._resolve_switch_for_endpoint(d_ip)
            if not sw_src or not sw_dst or sw_src == sw_dst:
                continue

            # Kiểm tra xem target_path_id có nằm trong tập transit paths của cặp endpoint này không
            try:
                fp_info = topology_service.discover_transit_paths(source_id=s_ip, target_id=d_ip)
                # Chỉ chấp nhận khi thực sự là flow-specific transit (source_sw != target_sw)
                if fp_info.get("source_sw") and fp_info.get("target_sw"):
                    available_transit_ids = set(fp_info.get("paths", {}).keys())
                    if target_str in available_transit_ids:
                        selected_flow = flow
                        break
            except Exception as e:
                logger.warning(f"[Elephant Match Warning] Lỗi kiểm tra transit paths cho {s_ip}->{d_ip}: {e}")

    # Nếu có chỉ định target_path_id mà không tìm thấy luồng nào đi qua tuyến đó,
    # tuyệt đối KHÔNG fallback lấy bừa top_flows[0] (tránh vi phạm Principle VIII: Silent Fallback
    # và tránh gán nhầm IP của luồng nội bộ LAN/Data Center vào luật nắn tuyến WAN).
    if target_path_id and selected_flow is None:
        logger.warning(
            f"[Elephant Match] Không tìm thấy luồng nào trong top_flows đi qua tuyến '{target_path_id}'. "
            f"Từ chối gán nhầm luồng nội bộ LAN theo Principle VIII."
        )
        return None

    # Trường hợp caller không truyền target_path_id (hỏi luồng nặng nhất chung của toàn mạng, ví dụ Unit Test)
    if selected_flow is None:
        logger.info(
            "[Elephant Match] Caller không truyền target_path_id cụ thể. "
            "Trích xuất 5-tuple của luồng nặng nhất toàn mạng (top_flows[0]) phục vụ kiểm thử/phân tích chung."
        )
        selected_flow = top_flows[0]

    src_ep = selected_flow.get("src_ip")
    dst_ep = selected_flow.get("dst_ip")
    if not src_ep or not dst_ep:
        return None

    def _to_ipv4(ep_val: str) -> Optional[str]:
        return _to_ipv4_if_mac(ep_val)

    src_ipv4 = _to_ipv4(str(src_ep))
    dst_ipv4 = _to_ipv4(str(dst_ep))

    if src_ipv4 and dst_ipv4:
        match: Dict[str, Any] = {
            "eth_type": 0x0800,
            "ipv4_src": src_ipv4,
            "ipv4_dst": dst_ipv4
        }
    else:
        match = {
            "eth_src": str(src_ep).strip(),
            "eth_dst": str(dst_ep).strip()
        }
    proto = str(selected_flow.get("protocol", "")).upper()
    dst_port = selected_flow.get("dst_port")
    if proto == "TCP":
        match["ip_proto"] = 6
        if dst_port is not None and dst_port != 0:
            try:
                match["tcp_dst"] = int(dst_port)
            except (ValueError, TypeError) as e:
                logger.warning(f"[Backend Path Steering Warning] Không thể ép kiểu dst_port '{dst_port}' cho TCP: {e}")
    elif proto == "UDP":
        match["ip_proto"] = 17
        if dst_port is not None and dst_port != 0:
            try:
                match["udp_dst"] = int(dst_port)
            except (ValueError, TypeError) as e:
                logger.warning(f"[Backend Path Steering Warning] Không thể ép kiểu dst_port '{dst_port}' cho UDP: {e}")
    return match


def apply_path_steering(
    target_path_id: str,
    match_fields: Optional[Dict[str, Any]] = None,
    source_id: Optional[str] = None,
    target_id: Optional[str] = None
) -> bool:
    """
    Điều phối đường truyền WAN hoàn toàn động 100% từ Topology Metadata (Nguyên tắc XI).
    Không hardcode bất kỳ switch DPID hay số hiệu port nào trong code Python.
    - target_path_id: ID tuyến đích (vd: '16', '15', '17', 's101').
      Nếu target_path_id trùng với default_path_id (hoặc chuỗi 'DEFAULT'/'RESTORE'):
      => Hành động RESTORE: Gỡ bỏ toàn bộ FlowMod bẻ tuyến ưu tiên, luồng tự động trả về tuyến mặc định Dijkstra.
      Nếu target_path_id khác default_path_id:
      => Hành động REROUTE: Cài đặt cặp đôi luật đối xứng (Forward & Reverse) dẫn luồng qua tuyến target_path_id.
    """
    src_ep = source_id or (match_fields.get("ipv4_src") if match_fields else None) or (match_fields.get("eth_src") if match_fields else None)
    dst_ep = target_id or (match_fields.get("ipv4_dst") if match_fields else None) or (match_fields.get("eth_dst") if match_fields else None)

    # Nếu endpoint không thuộc topology, hủy giá trị để discover_transit_paths chạy Fabric Discovery
    res_src = src_ep if (src_ep and topology_service._resolve_switch_for_endpoint(src_ep)) else None
    res_dst = dst_ep if (dst_ep and topology_service._resolve_switch_for_endpoint(dst_ep)) else None

    transit_info = topology_service.discover_transit_paths(source_id=res_src, target_id=res_dst)
    default_path_id = str(transit_info.get("default_path_id", ""))

    target_str = str(target_path_id).strip()
    is_restore = (
        target_str.upper() in ("RESTORE", "DEFAULT") or
        (default_path_id and target_str == default_path_id)
    )

    if is_restore:
        # RESTORE: Gỡ bỏ flow entry bẻ tuyến ưu tiên (priority 200) trên các switch tham gia nắn tuyến
        all_dpids = set()
        for p in transit_info.get("sorted_paths", []):
            for r in (p.get("forward_rules", []) + p.get("reverse_rules", [])):
                all_dpids.add(r["dpid"])

        all_ok = True
        for dp in all_dpids:
            ok = get_flow_manager_instance().delete_reroute_path(
                dpid=dp,
                match_fields=None,
                priority=200
            )
            if not ok:
                all_ok = False
        if all_ok:
            logger.info(f"[Backend Path Steering] RESTORE thành công đối xứng: Đã gỡ flow bẻ tuyến trên {len(all_dpids)} switch ({list(all_dpids)}).")
        else:
            logger.warning("[Backend Warning] RESTORE chưa hoàn tất trên một số switch.")
        return all_ok
    else:
        # REROUTE: Cài đặt cặp đôi luật đối xứng (Forward & Reverse)
        plan = topology_service.get_path_steering_plan(
            target_path_id=target_str,
            source_id=res_src,
            target_id=res_dst
        )
        forward_rules = plan.get("forward_rules", [])
        reverse_rules = plan.get("reverse_rules", [])

        if not forward_rules and not reverse_rules:
            logger.error(f"[Backend Path Steering ERROR] Không tìm thấy quy tắc nắn luồng cho tuyến '{target_str}'.")
            return False

        if not match_fields:
            logger.error(
                f"[Backend Path Steering ERROR] Từ chối nắn tuyến '{target_str}': thiếu match_fields tường minh "
                f"(cấm fallback match={{}} hay ip_proto=6 giả định theo Principle VIII)."
            )
            return False

        fwd_match = dict(match_fields)
        rev_match = invert_match_fields(fwd_match)
        # Chỉ cài đặt chiều về (reverse_rules) khi match có ipv4_src/ipv4_dst để tách bạch 2 chiều,
        # tránh đá ngược gói tin chiều đi tại các switch trung gian.
        effective_reverse_rules = (
            reverse_rules
            if (("ipv4_src" in fwd_match and "ipv4_dst" in fwd_match) or ("eth_src" in fwd_match and "eth_dst" in fwd_match))
            else []
        )
        all_ok = get_flow_manager_instance().reroute_symmetric_path(
            forward_rules=forward_rules,
            reverse_rules=effective_reverse_rules,
            match_fields=fwd_match,
            priority=200,
            idle_timeout=0,
            hard_timeout=0
        )

        if all_ok:
            fwd_names = [f"{r['switch_name']}(p{r['target_port']})" for r in forward_rules]
            rev_names = [f"{r['switch_name']}(p{r['target_port']})" for r in reverse_rules]
            logger.info(f"[Backend Path Steering] Nắn tuyến {target_str} THÀNH CÔNG ĐỐI XỨNG:")
            logger.info(f"  -> Chiều đi (Forward): {', '.join(fwd_names)}")
            if rev_names and rev_match is not None:
                logger.info(f"  -> Chiều về (Reverse): {', '.join(rev_names)}")
        else:
            logger.warning(f"[Backend Warning] Nắn luồng sang {target_str} chưa thành công hoàn toàn.")
        return all_ok


# Bộ nhớ tạm in-memory theo dõi trạng thái hệ thống (Ủy quyền SSOT cho TelemetryService)
system_state = telemetry_service.get_state()

# Biến lưu trữ bản chụp nguyên tử (Atomic Snapshot) phục vụ tương thích ngược
latest_telemetry_snapshot: Optional[Dict[str, Any]] = None


def _sync_steering_state(
    target_path_id: str,
    default_path_id: str,
    match_fields: Optional[Dict[str, Any]],
) -> None:
    """Đồng bộ trạng thái điều phối tuyến theo thực tế OpenFlow (Principle VIII & XI)."""
    is_default_target = bool(default_path_id) and str(target_path_id) == str(default_path_id)
    if is_default_target:
        telemetry_service.update_routing_state(str(default_path_id), "DEFAULT", None)
    else:
        telemetry_service.update_routing_state(str(target_path_id), "STEERED", match_fields)


def _compute_all_path_bws(
    available_paths: List[Dict[str, Any]],
) -> Dict[str, float]:
    """Đo băng thông hiện tại trên toàn bộ các tuyến ứng viên từ telemetry thực tế."""
    bws: Dict[str, float] = {}
    for p in available_paths:
        pid = str(p.get("path_id", "")).strip()
        if not pid:
            continue
        c_links = topology_service.get_path_constituent_links(p)
        pair_keys = [lk["pair_key"] for lk in c_links if isinstance(lk, dict) and lk.get("pair_key")]
        if not pair_keys:
            continue
        bws[pid] = float(telemetry_service.monitor.calculate_path_bandwidth(path_links=pair_keys))
    return bws


def _compute_candidate_path_bws(
    available_paths: List[Dict[str, Any]],
    active_path_id: Optional[str],
    all_path_bws: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """Đo băng thông hiện tại trên từng tuyến ứng viên khác active_path_id để đánh giá tải dự kiến."""
    active_str = str(active_path_id or "").strip()
    source_bws = all_path_bws if all_path_bws is not None else _compute_all_path_bws(available_paths)
    return {pid: bw for pid, bw in source_bws.items() if pid != active_str}


def _compute_default_path_bw(
    available_paths: List[Dict[str, Any]],
    default_path_id: str,
    active_path_id: Optional[str],
    candidate_path_bws: Optional[Dict[str, float]] = None,
) -> Optional[float]:
    """Đo băng thông hiện tại trên các liên kết cấu thành default_path_id khi đang ở tuyến phụ."""
    if not default_path_id or not active_path_id or str(active_path_id) == str(default_path_id):
        return None
    if candidate_path_bws is not None and str(default_path_id) in candidate_path_bws:
        return candidate_path_bws[str(default_path_id)]
    default_obj = next(
        (p for p in available_paths if str(p.get("path_id", "")) == str(default_path_id)),
        None,
    )
    if default_obj is None:
        return None
    def_links = topology_service.get_path_constituent_links(default_obj)
    def_pair_keys = [lk["pair_key"] for lk in def_links if isinstance(lk, dict) and lk.get("pair_key")]
    if not def_pair_keys:
        return None
    return telemetry_service.monitor.calculate_path_bandwidth(path_links=def_pair_keys)


def _estimate_steered_flow_bw(
    top_flows: List[Dict[str, Any]],
    available_paths: List[Dict[str, Any]],
    active_path_id: Optional[str],
    default_path_id: str,
) -> Optional[float]:
    """Ước lượng băng thông của elephant flow sẽ chuyển khi đang ở tuyến mặc định."""
    if not top_flows or not default_path_id or str(active_path_id or "") != str(default_path_id):
        return None
    alt_ids = [
        str(p.get("path_id", "")).strip()
        for p in available_paths
        if str(p.get("path_id", "")).strip() and str(p.get("path_id", "")).strip() != str(default_path_id)
    ]
    for alt_id in alt_ids:
        for flow in top_flows:
            s_ip = flow.get("src_ip")
            d_ip = flow.get("dst_ip")
            if not s_ip or not d_ip:
                continue
            sw_src = topology_service._resolve_switch_for_endpoint(s_ip)
            sw_dst = topology_service._resolve_switch_for_endpoint(d_ip)
            if not sw_src or not sw_dst or sw_src == sw_dst:
                continue
            try:
                fp_info = topology_service.discover_transit_paths(source_id=s_ip, target_id=d_ip)
                if fp_info.get("source_sw") and fp_info.get("target_sw"):
                    if alt_id in set(fp_info.get("paths", {}).keys()):
                        raw_bw = flow.get("bandwidth_mbps")
                        if raw_bw is not None and float(raw_bw) > 0.0:
                            return float(raw_bw)
            except Exception as e:
                logger.warning(f"[Steered Flow Estimate Warning] Lỗi kiểm tra transit paths cho {s_ip}->{d_ip}: {e}")
    return None


def _cleanup_old_steered_rules(
    old_path_id: str,
    new_path_id: str,
    old_match: Dict[str, Any],
    new_match: Dict[str, Any],
) -> None:
    """Gỡ rule bẻ tuyến cũ (priority 200) trên các switch của tuyến phụ cũ khi re-steer sang tuyến phụ mới."""
    src_ep = old_match.get("ipv4_src") or old_match.get("eth_src")
    dst_ep = old_match.get("ipv4_dst") or old_match.get("eth_dst")
    res_src = src_ep if (src_ep and topology_service._resolve_switch_for_endpoint(src_ep)) else None
    res_dst = dst_ep if (dst_ep and topology_service._resolve_switch_for_endpoint(dst_ep)) else None

    old_plan = topology_service.get_path_steering_plan(target_path_id=old_path_id, source_id=res_src, target_id=res_dst)
    new_plan = topology_service.get_path_steering_plan(target_path_id=new_path_id, source_id=res_src, target_id=res_dst)
    old_dpids = {r["dpid"] for r in (old_plan.get("forward_rules", []) + old_plan.get("reverse_rules", [])) if "dpid" in r}
    new_dpids = {r["dpid"] for r in (new_plan.get("forward_rules", []) + new_plan.get("reverse_rules", [])) if "dpid" in r}
    target_dpids = (old_dpids - new_dpids) if old_match == new_match else old_dpids

    fm = get_flow_manager_instance()
    rev_old = invert_match_fields(old_match)
    for dp in target_dpids:
        fm.delete_reroute_path(dpid=dp, match_fields=old_match, priority=200)
        if rev_old and rev_old != old_match:
            fm.delete_reroute_path(dpid=dp, match_fields=rev_old, priority=200)


def _extract_down_path_live_metrics(available_paths: List[Dict[str, Any]]) -> Optional[Dict[str, Dict[str, Any]]]:
    """Phát hiện các tuyến có liên kết bị DOWN (từ down_links, port_events hoặc active probe) để Failover bỏ qua cooldown."""
    down_pairs = set()
    for pair in (system_state.get("down_links") or []):
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            down_pairs.add(topology_service._canonical_pair_key(pair[0], pair[1]))

    probe_links = system_state.get("active_probe_links") or {}
    for pk, p_info in probe_links.items():
        if isinstance(p_info, dict) and (
            bool(p_info.get("is_down"))
            or str(p_info.get("status", "")).upper() == "DOWN"
        ):
            down_pairs.add(str(pk))

    latest_port_down: Dict[Tuple[str, int], bool] = {}
    for ev in (system_state.get("port_events") or []):
        if not isinstance(ev, dict):
            continue
        dpid_raw = ev.get("dpid")
        port_raw = ev.get("port_no")
        if dpid_raw is None or port_raw is None:
            continue
        try:
            port_no = int(port_raw)
        except (TypeError, ValueError) as e:
            logger.warning(f"[_extract_down_path_live_metrics] Bỏ qua port_no không hợp lệ {port_raw!r}: {e}")
            continue
        parsed_dpid = topology_service._extract_switch_dpid_num(dpid_raw)
        dpid_norm = str(parsed_dpid) if parsed_dpid is not None else str(dpid_raw).strip()
        is_down = bool(ev.get("link_down")) or str(ev.get("status", "")).upper() == "DOWN"
        latest_port_down[(dpid_norm, port_no)] = is_down

    down_ports = {k for k, v in latest_port_down.items() if v}
    if not down_pairs and not down_ports:
        return None

    metrics: Dict[str, Dict[str, Any]] = {}
    for p in available_paths:
        pid = str(p.get("path_id", "")).strip()
        if not pid:
            continue
        constituents = topology_service.get_path_constituent_links(p)
        is_path_down = any(
            lk.get("pair_key") in down_pairs
            or (str(lk.get("src", "")).strip(), int(lk.get("src_port", -1))) in down_ports
            or (str(lk.get("dst", "")).strip(), int(lk.get("dst_port", -1))) in down_ports
            for lk in constituents
        )
        if is_path_down:
            metrics[pid] = {"is_down": True, "status": "down"}
    return metrics or None


async def _apply_auto_policy_action(action: str, decision_meta: Dict[str, Any], default_path_id: str) -> None:
    """Thực thi quyết định REROUTE/RESTORE từ AUTO_AI, yêu cầu elephant match tường minh (Principle VIII)."""
    if action == "REROUTE":
        target_p = str(decision_meta.get("target_path_id", "")).strip()
        if not target_p or target_p == str(system_state.get("active_path_id") or ""):
            return

        if default_path_id and target_p == str(default_path_id):
            ok = await asyncio.to_thread(
                apply_path_steering,
                default_path_id,
                match_fields=system_state.get("steered_match"),
            )
            if ok:
                _sync_steering_state(default_path_id, default_path_id, None)
                policy_engine.record_steering_transition()
            else:
                logger.error(f"[Backend Path Steering ERROR] Lệnh REROUTE/RESTORE (AUTO_AI) về tuyến mặc định {default_path_id} thất bại. Giữ nguyên trạng thái cũ.")
            return

        old_active = str(system_state.get("active_path_id") or "").strip()
        old_match = system_state.get("steered_match")
        was_steered = system_state.get("routing_state") == "STEERED"

        elephant_match = extract_elephant_flow_match(
            system_state.get("top_flows", []),
            target_path_id=target_p
        )
        if elephant_match is None:
            logger.warning(
                f"[Backend Path Steering] Chưa tìm thấy elephant flow phù hợp cho tuyến '{target_p}' trong top_flows; "
                f"hoãn nắn tuyến chu kỳ này để tránh fallback match={{}} (Principle VIII)."
            )
            return
        ok = await asyncio.to_thread(apply_path_steering, target_p, match_fields=elephant_match)
        if ok:
            if (
                was_steered
                and old_active
                and default_path_id
                and old_active not in (str(default_path_id), target_p)
                and old_match
            ):
                await asyncio.to_thread(
                    _cleanup_old_steered_rules,
                    old_active,
                    target_p,
                    old_match,
                    elephant_match,
                )
            _sync_steering_state(target_p, default_path_id, elephant_match)
            policy_engine.record_steering_transition()
        else:
            logger.error(f"[Backend Path Steering ERROR] Lệnh REROUTE (AUTO_AI) sang tuyến {target_p} thất bại. Giữ nguyên trạng thái cũ.")
    elif action == "RESTORE":
        if system_state.get("routing_state") == "STEERED" or str(system_state.get("active_path_id") or "") != str(default_path_id):
            steered_match = system_state.get("steered_match")
            ok = await asyncio.to_thread(apply_path_steering, default_path_id, match_fields=steered_match)
            if ok:
                _sync_steering_state(default_path_id, default_path_id, None)
                policy_engine.record_steering_transition()
            else:
                logger.error(f"[Backend Path Steering ERROR] Lệnh RESTORE (AUTO_AI) về tuyến mặc định {default_path_id} thất bại. Giữ nguyên trạng thái cũ.")
    elif (
        system_state.get("routing_state") == "STEERED"
        and default_path_id
        and str(system_state.get("active_path_id") or "") == str(default_path_id)
    ):
        # Tự phục hồi nếu trạng thái bị lệch (đang ở default_path_id nhưng vẫn gắn nhãn STEERED)
        ok = await asyncio.to_thread(
            apply_path_steering,
            default_path_id,
            match_fields=system_state.get("steered_match"),
        )
        if ok:
            _sync_steering_state(default_path_id, default_path_id, None)
        else:
            logger.error(f"[Backend Path Steering ERROR] Không thể tự phục hồi trạng thái DEFAULT cho tuyến {default_path_id}.")


async def _apply_auto_scaling_action(
    action: str,
    scale_meta: Dict[str, Any],
    default_path_id: str,
) -> bool:
    """Thực thi lệnh SCALE_UP / SCALE_DOWN từ AUTO_AI, xác nhận tầng dữ liệu trước khi đồng bộ runtime capacity."""
    if action not in ("SCALE_UP", "SCALE_DOWN"):
        return False

    target_links = scale_meta.get("target_links", [])
    target_path_id = str(scale_meta.get("target_path_id", "")).strip()
    target_tier = float(scale_meta.get("target_tier_mbps", 0.0))
    baseline_cap = float(scale_meta.get("baseline_capacity_mbps", 0.0))
    reason = str(scale_meta.get("reason", ""))

    ok, err = await asyncio.to_thread(
        get_scaling_executor_instance().apply_link_rates,
        target_links,
        reason,
    )
    if not ok:
        policy_engine.record_scaling_error(err or "Unknown scaling executor error")
        logger.error(f"[Backend Scaling ERROR] Thực thi {action} tuyến '{target_path_id}' thất bại: {err}")
        return False

    if action == "SCALE_DOWN":
        await asyncio.to_thread(topology_service.clear_scaled_link_capacities, target_links)
        policy_engine.confirm_scale_down(reason=reason, path_id=target_path_id)
        logger.info(f"[Backend Scaling] SCALE_DOWN thành công tuyến '{target_path_id}' về {target_tier:.1f} Mbps.")
        return True

    await asyncio.to_thread(topology_service.apply_scaled_link_capacities, target_links)
    policy_engine.confirm_scale_up(
        scaled_path_id=target_path_id,
        baseline_capacity_mbps=baseline_cap,
        effective_capacity_mbps=target_tier,
        scaled_links=target_links,
        reason=reason,
    )

    # FR-007: Nếu tuyến vừa mở rộng khác active_path_id hiện tại và tuyến hiện tại chưa mở rộng,
    # đồng bộ chuyển/khôi phục luồng sang tuyến vừa mở rộng; nếu đang dùng Multi-WAN thì giữ nguyên phân tách luồng.
    curr_active = str(system_state.get("active_path_id") or "")
    if (
        target_path_id
        and curr_active not in ("", "IDLE")
        and curr_active != target_path_id
        and not policy_engine.is_path_scaled(curr_active)
    ):
        if default_path_id and target_path_id == str(default_path_id):
            steered_match = system_state.get("steered_match")
            st_ok = await asyncio.to_thread(apply_path_steering, default_path_id, match_fields=steered_match)
            if st_ok:
                _sync_steering_state(default_path_id, default_path_id, None)
                policy_engine.record_steering_transition()
        else:
            elephant_match = extract_elephant_flow_match(
                system_state.get("top_flows", []),
                target_path_id=target_path_id,
            )
            if elephant_match is not None:
                st_ok = await asyncio.to_thread(apply_path_steering, target_path_id, match_fields=elephant_match)
                if st_ok:
                    _sync_steering_state(target_path_id, default_path_id, elephant_match)
                    policy_engine.record_steering_transition()
    return True


async def on_telemetry_cycle(snapshot: Dict[str, Any]) -> None:
    """
    Hook tự trị điều phối AI & Routing Policy:
    Tách biệt ranh giới giữa Quan sát thực tế (TelemetryService), Dự báo AI (TrafficPredictor) và Điều phối (AutonomousPolicyEngine).
    """
    try:
        # 1. Dự báo lưu lượng tương lai từ chuỗi quan sát thuần túy
        curr_bw = float(system_state.get("current_bandwidth", 0.0))
        history = telemetry_service.get_history()
        try:
            predicted = await asyncio.to_thread(predictor_instance.predict, history)
            raw_lb = getattr(predictor_instance, "lookback", None)
            lb_val = int(raw_lb) if isinstance(raw_lb, (int, float)) and not isinstance(raw_lb, bool) and int(raw_lb) > 0 else None
            telemetry_service.set_predicted_bandwidth(
                predicted,
                history_len=len(history),
                lookback=lb_val,
            )
        except InsufficientHistoryError as warmup_err:
            logger.info(
                f"[Backend AI Warmup] {warmup_err}; "
                f"tạm đánh giá policy theo current_bandwidth={curr_bw:.2f} Mbps."
            )
            telemetry_service.set_ai_warmup(
                history_len=warmup_err.history_len,
                lookback=warmup_err.lookback,
            )
            predicted = curr_bw
        except (FileNotFoundError, ValueError, KeyError) as pred_err:
            logger.error(
                f"[Backend AI Prediction Error] Không thể suy luận GRU ({pred_err}); "
                f"từ chối gán giá trị dự báo giả, tạm đánh giá policy theo current_bandwidth={curr_bw:.2f} Mbps."
            )
            telemetry_service.set_ai_prediction_unavailable()
            predicted = curr_bw

        # 2. Đánh giá chính sách điều phối tách biệt từng Case:
        # - Case 3 (AUTO_AI / AUTO_AI_SCALE): GRU Forecast + Cost Steering + Dynamic Bandwidth Scaling
        # - Case 2 (AUTO_AI_STEER): GRU Forecast + Cost Steering ONLY (tắt Dynamic Bandwidth Scaling)
        # - Case 1 (BASELINE_1): Reactive Cost Steering theo current_bw (bỏ qua GRU & tắt Scaling)
        # - Least-Loaded (BASELINE_LEAST_LOADED): Reactive thuần tải nghẽn U_p theo current_bw (alpha=1, beta=0, gamma=0; bỏ qua GRU & tắt Scaling)
        # - Case 0 (BASELINE_0) & MANUAL: Tắt hoàn toàn cả auto-scaling lẫn auto-steering
        mode = str(system_state.get("mode", "MANUAL")).strip().upper()
        if mode in ("AUTO_AI", "AUTO_AI_SCALE", "AUTO_AI_STEER", "BASELINE_1", "BASELINE_LEAST_LOADED"):
            transit_disc = await asyncio.to_thread(topology_service.discover_transit_paths)
            available_paths = transit_disc.get("sorted_paths", [])
            default_path_id = str(transit_disc.get("default_path_id", ""))

            eval_path_id = system_state.get("active_path_id")
            if eval_path_id in (None, "IDLE"):
                eval_path_id = default_path_id

            all_path_bws = _compute_all_path_bws(available_paths)
            down_live_metrics = _extract_down_path_live_metrics(available_paths)
            steered_flow_bw = _estimate_steered_flow_bw(
                system_state.get("top_flows", []),
                available_paths,
                eval_path_id,
                default_path_id,
            )

            scaled_handled = False
            if mode in ("AUTO_AI", "AUTO_AI_SCALE"):
                constituents_by_path = {
                    str(p.get("path_id", "")): topology_service.get_path_constituent_links(p)
                    for p in available_paths
                }
                try:
                    scale_action, scale_meta = policy_engine.evaluate_scaling(
                        current_bw=curr_bw,
                        predicted_bw=predicted,
                        candidate_paths=available_paths,
                        constituent_links_by_path=constituents_by_path,
                        default_path_id=default_path_id,
                        mode="AUTO_AI",
                        path_bws=all_path_bws,
                        active_path_id=eval_path_id,
                        steered_flow_bw=steered_flow_bw,
                        live_metrics=down_live_metrics,
                    )
                    if scale_action in ("SCALE_UP", "SCALE_DOWN"):
                        scaled_handled = await _apply_auto_scaling_action(scale_action, scale_meta, default_path_id)
                except (KeyError, ValueError) as scale_err:
                    logger.warning(f"[Backend Scaling Skipped] {scale_err}")
            else:
                policy_engine.pause_scaling_non_auto()

            if not scaled_handled:
                is_reactive_mode = mode in ("BASELINE_1", "BASELINE_LEAST_LOADED")
                eval_predicted = curr_bw if is_reactive_mode else predicted
                eval_strategy = "LEAST_LOADED" if mode == "BASELINE_LEAST_LOADED" else "COST_BASED"
                candidate_path_bws = _compute_candidate_path_bws(
                    available_paths,
                    eval_path_id,
                    all_path_bws=all_path_bws,
                )
                default_path_bw = _compute_default_path_bw(
                    available_paths,
                    default_path_id,
                    eval_path_id,
                    candidate_path_bws=candidate_path_bws,
                )
                eval_kwargs: Dict[str, Any] = {
                    "current_bw": curr_bw,
                    "predicted_bw": eval_predicted,
                    "active_path_id": eval_path_id,
                    "candidate_paths": available_paths,
                    "default_path_id": default_path_id,
                    "strategy": eval_strategy,
                }
                if candidate_path_bws:
                    eval_kwargs["candidate_path_bws"] = candidate_path_bws
                if default_path_bw is not None:
                    eval_kwargs["default_path_bw"] = default_path_bw
                if steered_flow_bw is not None:
                    eval_kwargs["steered_flow_bw"] = steered_flow_bw
                if down_live_metrics is not None:
                    eval_kwargs["live_metrics"] = down_live_metrics
                action, meta = policy_engine.evaluate(**eval_kwargs)
                await _apply_auto_policy_action(action, meta, default_path_id)
        else:
            policy_engine.pause_scaling_non_auto()
    except Exception as e:
        logger.error(f"[Backend AI Policy Cycle Error] {e}", exc_info=e)


# Đăng ký hook điều phối tự trị vào TelemetryService
telemetry_service.set_update_hook(on_telemetry_cycle)


async def ryu_polling_loop(shutdown_event: Optional[asyncio.Event] = None):
    """Vòng lặp tự động đọc chỉ số từ Ryu Controller ủy quyền cho TelemetryService (Bước 6: mỏng hóa router)."""
    await telemetry_service.start(shutdown_event=shutdown_event)


def _get_gru_checkpoint_metadata() -> Tuple[bool, Optional[int]]:
    """Đọc trạng thái sẵn sàng và horizon_seconds thực tế từ checkpoint GRU (không dùng fallback giả lập)."""
    try:
        has_ckpt = bool(getattr(predictor_instance, "has_checkpoint", False))
        if not has_ckpt:
            return False, None
        raw_horizon = getattr(predictor_instance, "horizon_seconds", None)
        horizon_sec = int(raw_horizon) if raw_horizon is not None and int(raw_horizon) > 0 else None
        return True, horizon_sec
    except (FileNotFoundError, ValueError, KeyError) as e:
        logger.warning(f"[Backend AI] Checkpoint GRU chưa sẵn sàng: {e}")
        return False, None


def _has_gru_checkpoint() -> bool:
    """Kiểm tra trạng thái checkpoint GRU sẵn sàng mà không dùng fallback giả lập."""
    has_ckpt, _ = _get_gru_checkpoint_metadata()
    return has_ckpt


def _attach_ai_checkpoint_fields(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Gắn trạng thái checkpoint GRU, horizon_seconds và lookback thực tế vào bản chụp."""
    has_ckpt, horizon_sec = _get_gru_checkpoint_metadata()
    snapshot["has_ai_checkpoint"] = has_ckpt
    snapshot["forecast_horizon_seconds"] = horizon_sec
    if snapshot.get("ai_lookback") is None and has_ckpt:
        raw_lb = getattr(predictor_instance, "lookback", None)
        if isinstance(raw_lb, (int, float)) and not isinstance(raw_lb, bool) and int(raw_lb) > 0:
            snapshot["ai_lookback"] = int(raw_lb)
    return snapshot


@router.get("/status", response_model=NetworkStatusResponse)
async def get_network_status():
    """
    Lấy thông tin trạng thái toàn bộ mạng hiện tại từ Clean Atomic Snapshot (Producer-Consumer).
    Triệt tiêu việc tính toán lặp lại đồ thị Dijkstra (Bước 6).
    """
    snapshot = await asyncio.to_thread(telemetry_service.get_latest_snapshot, False)
    _attach_ai_checkpoint_fields(snapshot)
    return NetworkStatusResponse(**snapshot)


def get_latest_telemetry_snapshot(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Lấy bản chụp trạng thái mạng nguyên tử (Atomic Snapshot) phục vụ WebSocket (Producer-Consumer).
    Triệt tiêu 100% việc tính toán lặp đồ thị Dijkstra cho từng client (Principle IX.1 & Performance).
    """
    snapshot = telemetry_service.get_latest_snapshot(force_refresh=force_refresh)
    return _attach_ai_checkpoint_fields(snapshot)


@router.get("/top-flows", response_model=list[TopFlowInfo])
async def get_top_heavy_flows(top_n: int = 5):
    """Lấy danh sách các luồng chiếm nhiều băng thông nhất từ OpenFlow Flow Stats."""
    return system_state.get("top_flows", [])[:top_n]


@router.get("/topology", response_model=TopologyResponse)
async def get_network_topology(force_refresh: bool = False):
    """
    Lấy bức tranh đồ thị mạng động thống nhất (Unified Dynamic Topology Graph).
    Hợp nhất đồ thị vật lý thô từ Ryu LLDP/ARP với Semantic Metadata và AI Policy Engine.
    """
    topo = await asyncio.to_thread(
        topology_service.get_unified_topology,
        active_path=system_state.get("active_path_id", "DEFAULT"),
        current_bandwidth=system_state["current_bandwidth"],
        force_refresh=force_refresh,
        active_flows=system_state.get("active_flows"),
        down_links=system_state.get("down_links"),
        routing_state=system_state.get("routing_state"),
        steered_match=system_state.get("steered_match"),
    )
    return topo


@router.post("/telemetry")
async def receive_telemetry(telemetry: TelemetryData):
    """Tiếp nhận dữ liệu đo đạc telemetry từ Controller hoặc Client (chuyển tiếp TelemetryService)."""
    telemetry_service.ingest_external_telemetry(telemetry)

    # Chạy AI Predictor GRU thuần túy trên chuỗi lịch sử sạch của TelemetryService (Zero Fallback)
    predicted: Optional[float] = None
    hist = telemetry_service.get_history()
    try:
        predicted = await asyncio.to_thread(predictor_instance.predict, hist)
        raw_lb = getattr(predictor_instance, "lookback", None)
        lb_val = int(raw_lb) if isinstance(raw_lb, (int, float)) and not isinstance(raw_lb, bool) and int(raw_lb) > 0 else None
        telemetry_service.set_predicted_bandwidth(
            predicted,
            history_len=len(hist),
            lookback=lb_val,
        )
    except InsufficientHistoryError as warmup_err:
        logger.info(f"[Backend AI Warmup] {warmup_err}")
        telemetry_service.set_ai_warmup(
            history_len=warmup_err.history_len,
            lookback=warmup_err.lookback,
        )
    except (FileNotFoundError, ValueError, KeyError) as e:
        logger.error(f"[Backend AI Prediction Error] Không thể suy luận GRU: {e}")
        telemetry_service.set_ai_prediction_unavailable()

    # Đánh giá Policy đồng bộ theo chế độ vận hành hiện tại
    action, decision_meta = "NONE", {}
    curr_mode = str(system_state.get("mode", "MANUAL")).strip().upper()
    if (curr_mode in ("BASELINE_1", "BASELINE_LEAST_LOADED")) or (
        predicted is not None and curr_mode in ("AUTO_AI", "AUTO_AI_SCALE", "AUTO_AI_STEER")
    ):
        transit_disc = topology_service.discover_transit_paths()
        available_paths = transit_disc.get("sorted_paths", [])
        default_path_id = str(transit_disc.get("default_path_id", ""))
        curr_path_id = system_state.get("active_path_id") or default_path_id
        if curr_path_id == "IDLE":
            curr_path_id = default_path_id

        eval_pred = telemetry.bandwidth_mbps if curr_mode in ("BASELINE_1", "BASELINE_LEAST_LOADED") else predicted
        eval_strategy = "LEAST_LOADED" if curr_mode == "BASELINE_LEAST_LOADED" else "COST_BASED"
        candidate_path_bws = _compute_candidate_path_bws(available_paths, curr_path_id)
        default_path_bw = _compute_default_path_bw(
            available_paths,
            default_path_id,
            curr_path_id,
            candidate_path_bws=candidate_path_bws,
        )
        steered_flow_bw = _estimate_steered_flow_bw(
            system_state.get("top_flows", []),
            available_paths,
            curr_path_id,
            default_path_id,
        )
        down_live_metrics = _extract_down_path_live_metrics(available_paths)
        eval_kwargs: Dict[str, Any] = {
            "current_bw": telemetry.bandwidth_mbps,
            "predicted_bw": eval_pred,
            "active_path_id": curr_path_id,
            "candidate_paths": available_paths,
            "default_path_id": default_path_id,
            "strategy": eval_strategy,
        }
        if candidate_path_bws:
            eval_kwargs["candidate_path_bws"] = candidate_path_bws
        if default_path_bw is not None:
            eval_kwargs["default_path_bw"] = default_path_bw
        if steered_flow_bw is not None:
            eval_kwargs["steered_flow_bw"] = steered_flow_bw
        if down_live_metrics is not None:
            eval_kwargs["live_metrics"] = down_live_metrics
        action, decision_meta = policy_engine.evaluate(**eval_kwargs)
        await _apply_auto_policy_action(action, decision_meta, default_path_id)

    return {
        "success": True,
        "current_bandwidth": telemetry.bandwidth_mbps,
        "predicted_bandwidth": predicted,
        "decision": action,
        "decision_details": decision_meta
    }


VALID_ORCHESTRATION_MODES = (
    "MANUAL",
    "BASELINE_0",
    "BASELINE_LEAST_LOADED",
    "BASELINE_1",
    "AUTO_AI_STEER",
    "AUTO_AI_SCALE",
    "AUTO_AI",
)


@router.post("/control")
async def control_network(req: ControlRequest):
    """Tiếp nhận lệnh điều khiển thủ công từ Web NOC (Manual Override / Bật Tắt Surge / Đổi Chế Độ / Đổi Ngưỡng)."""
    if req.mode is not None:
        normalized_mode = str(req.mode).strip().upper()
        if normalized_mode not in VALID_ORCHESTRATION_MODES:
            raise HTTPException(
                status_code=400,
                detail=f"Chế độ vận hành không hợp lệ: '{req.mode}'. Hỗ trợ: {list(VALID_ORCHESTRATION_MODES)}."
            )
        system_state["mode"] = normalized_mode
        policy_engine.reset_cooldown()
        if normalized_mode not in ("AUTO_AI", "AUTO_AI_SCALE"):
            policy_engine.pause_scaling_non_auto()

    if req.surge_threshold_ratio is not None:
        try:
            policy_engine.set_threshold_ratio(req.surge_threshold_ratio)
            topology_service.set_congestion_threshold(req.surge_threshold_ratio)
            system_state["surge_threshold_ratio"] = policy_engine.surge_threshold_ratio
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    if req.action == "SET_SCALING_COSTS" and req.scaling_costs is None:
        raise HTTPException(
            status_code=400,
            detail="Thiếu trường 'scaling_costs' khi thực hiện SET_SCALING_COSTS.",
        )

    if req.scaling_costs is not None:
        try:
            await asyncio.to_thread(topology_service.update_path_scaling_costs, req.scaling_costs)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    if req.action == "TOGGLE_SURGE":
        system_state["surge_active"] = bool(req.value)

    if (
        req.mode is not None
        or req.surge_threshold_ratio is not None
        or req.scaling_costs is not None
        or req.action == "TOGGLE_SURGE"
    ):
        telemetry_service.refresh_snapshot()

    transit_disc = topology_service.discover_transit_paths()
    available_paths = transit_disc.get("sorted_paths", [])
    default_path_id = str(transit_disc.get("default_path_id", ""))
    system_state["available_paths"] = available_paths

    steering_ok = True
    if req.action == "REROUTE":
        # Xác định target_path_id động: nếu caller không truyền, chọn tuyến thay thế đầu tiên khác default_path_id
        target_p = req.target_path_id
        if not target_p:
            alt_cands = [p for p in available_paths if str(p.get("path_id")) != default_path_id]
            target_p = str(alt_cands[0]["path_id"]) if alt_cands else default_path_id
        else:
            target_p = str(target_p)

        if getattr(req, "match_fields", None):
            try:
                match_to_use = normalize_control_match_fields(dict(req.match_fields))
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        else:
            match_to_use = extract_elephant_flow_match(
                system_state.get("top_flows", []),
                target_path_id=target_p
            )
        if not match_to_use:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Không thể REROUTE thủ công sang tuyến '{target_p}': chưa có match_fields tường minh "
                    f"và không tìm thấy elephant flow đang hoạt động trong top_flows (Principle VIII)."
                )
            )
        steering_ok = await asyncio.to_thread(apply_path_steering, target_p, match_fields=match_to_use)
        if steering_ok:
            _sync_steering_state(target_p, default_path_id, match_to_use)
            policy_engine.record_steering_transition()
        else:
            logger.error(f"[Backend Path Steering ERROR] Lệnh REROUTE sang tuyến {target_p} thất bại. Giữ nguyên trạng thái cũ.")

    elif req.action == "RESTORE":
        steered_match = system_state.get("steered_match")
        steering_ok = await asyncio.to_thread(apply_path_steering, default_path_id, match_fields=steered_match)
        if steering_ok:
            _sync_steering_state(default_path_id, default_path_id, None)
            policy_engine.record_steering_transition()
        else:
            logger.error(f"[Backend Path Steering ERROR] Lệnh RESTORE về tuyến mặc định {default_path_id} thất bại. Giữ nguyên trạng thái cũ.")

    curr_p_id = str(system_state.get("active_path_id") or default_path_id)
    curr_path_obj = next((p for p in available_paths if str(p.get("path_id")) == curr_p_id), None)
    if curr_path_obj and "capacity_mbps" in curr_path_obj:
        curr_cap = float(curr_path_obj["capacity_mbps"])
    elif curr_p_id == default_path_id:
        curr_cap = float(policy_engine.capacity_mbps)
    else:
        logger.warning(f"[Backend Warning] Không tìm thấy dung lượng danh định cho tuyến '{curr_p_id}'. Đặt 0.0 Mbps theo Principle VIII.2 & X.")
        curr_cap = 0.0

    last_fm_err = (get_flow_manager_instance().last_status or {}).get("error") if not steering_ok else None
    msg = (
        f"Hành động điều khiển [{req.action or 'UPDATE_CONFIG'}] đã được tiếp nhận thành công."
        if steering_ok
        else f"Hành động điều khiển [{req.action}] THẤT BẠI: Không thể cài đặt FlowMod xuống Ryu Controller.{f' ({last_fm_err})' if last_fm_err else ''}"
    )

    return {
        "success": steering_ok,
        "action": req.action,
        "mode": system_state["mode"],
        "active_path_id": system_state["active_path_id"],
        "routing_state": system_state["routing_state"],
        "surge_active": system_state["surge_active"],
        "surge_threshold_ratio": policy_engine.surge_threshold_ratio,
        "surge_threshold_mbps": round(curr_cap * policy_engine.surge_threshold_ratio, 2),
        "message": msg
    }


@router.get("/port-events", response_model=list[PortStatusEvent])
async def get_port_status_events():
    """Lấy danh sách các sự kiện thay đổi trạng thái cổng và đứt cáp (OFPT_PORT_STATUS)."""
    return await asyncio.to_thread(get_monitor_instance().get_port_events)


@router.get("/probe/metrics", response_model=ActiveProbeReport)
async def get_active_probe_metrics():
    """Lấy dữ liệu giám sát chủ động RTT và Packet Loss trên từng liên kết (Active Probing Engine)."""
    return await asyncio.to_thread(get_monitor_instance().get_active_probe_metrics)


@router.get("/scenarios", response_model=ScenarioCatalogResponse)
async def get_scenarios_catalog():
    """Quét động danh sách kịch bản từ scenarios/*.yaml và đọc trạng thái thực từ Mininet Runner."""
    try:
        scenarios = await asyncio.to_thread(list_scenarios)
    except (FileNotFoundError, ValueError, KeyError) as e:
        raise HTTPException(status_code=500, detail=str(e))

    executor = get_scaling_executor_instance()
    ok, body, err_msg, _ = await asyncio.to_thread(executor.get_scenario_status)
    if ok and body is not None:
        return {
            "scenarios": scenarios,
            "runtime_status": {
                "running": bool(body.get("running", False)),
                "state": str(body.get("state", "IDLE")),
                "scenario_file": body.get("scenario_file"),
                "scenario_name": body.get("scenario_name"),
                "description": body.get("description"),
                "seed": body.get("seed"),
                "elapsed_sec": int(body.get("elapsed_sec", 0) or 0),
                "total_duration_sec": int(body.get("total_duration_sec", 0) or 0),
                "last_error": body.get("last_error"),
            },
            "runner_connected": True,
            "runner_error": None,
        }

    return {
        "scenarios": scenarios,
        "runtime_status": None,
        "runner_connected": False,
        "runner_error": err_msg,
    }


async def _cleanup_orchestration_state(preserve_controller_restore: bool = False) -> None:
    """Dọn dẹp sạch trạng thái AI/Policy/Scaling/Telemetry giữa các lần chạy hoặc dừng kịch bản."""
    if system_state.get("is_controller_connected"):
        try:
            if preserve_controller_restore and system_state.get("routing_state") == "STEERED":
                transit_disc = await asyncio.to_thread(topology_service.discover_transit_paths)
                default_path_id = str(transit_disc.get("default_path_id", ""))
                if default_path_id:
                    restored = await asyncio.to_thread(
                        apply_path_steering,
                        default_path_id,
                        match_fields=system_state.get("steered_match"),
                    )
                    if not restored:
                        logger.error(
                            f"[Backend Path Steering ERROR] Không thể gỡ rule STEERED về tuyến mặc định {default_path_id} khi dọn kịch bản."
                        )
            else:
                await asyncio.to_thread(get_flow_manager_instance().clear_all_reroute_flows)
        except Exception as e:
            logger.error(f"[Backend Scenario Cleanup Error] Lỗi khi dọn rule OpenFlow trên Controller: {e}", exc_info=True)

    await asyncio.to_thread(topology_service.clear_scaled_link_capacities)
    policy_engine.reset_state()
    telemetry_service.reset_session_state()


@router.post("/scenarios/run")
async def run_scenario_on_mininet(req: ScenarioRunRequest):
    """Khởi chạy một kịch bản YAML trên tiến trình Mininet đang sống (make topo)."""
    try:
        resolved = await asyncio.to_thread(resolve_scenario_file, req.scenario_file)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    executor = get_scaling_executor_instance()
    ok, body, err_msg, code = await asyncio.to_thread(
        executor.start_scenario,
        resolved.name,
        req.seed,
    )
    if not ok or body is None:
        raise HTTPException(status_code=code if code >= 400 else 503, detail=err_msg or "Không thể khởi chạy kịch bản.")

    await _cleanup_orchestration_state(preserve_controller_restore=False)

    return {
        "success": True,
        "status": body.get("status"),
    }


@router.post("/scenarios/stop")
async def stop_scenario_on_mininet():
    """Dừng kịch bản đang chạy, kill sạch iPerf3 và khôi phục liên kết trên Mininet."""
    executor = get_scaling_executor_instance()
    ok, body, err_msg, code = await asyncio.to_thread(executor.stop_scenario)
    if not ok or body is None:
        raise HTTPException(status_code=code if code >= 400 else 503, detail=err_msg or "Không thể dừng kịch bản.")

    await _cleanup_orchestration_state(preserve_controller_restore=True)

    return {
        "success": True,
        "status": body.get("status"),
    }


@router.post("/links/status")
async def control_mininet_link_status(req: LinkStatusControlRequest):
    """Ngắt (down) hoặc nối lại (up) bất kỳ liên kết vật lý nào trên Mininet để kiểm chứng failover."""
    import time
    from backend_ai.services.experiment_recorder import experiment_recorder

    act = str(req.action or "").strip().lower()
    if act not in ("down", "up"):
        raise HTTPException(status_code=400, detail=f"Hành động '{req.action}' không hợp lệ; chỉ hỗ trợ 'down' hoặc 'up'.")

    executor = get_scaling_executor_instance()
    injected_at = time.time()
    ok, body, err_msg, code = await asyncio.to_thread(
        executor.set_link_status,
        req.node1,
        req.node2,
        act,
    )
    completed_at = time.time()
    if not ok or body is None:
        raise HTTPException(status_code=code if code >= 400 else 503, detail=err_msg or "Không thể cập nhật trạng thái liên kết.")

    experiment_recorder.record_link_fault_injection(
        node1=str(body.get("node1", req.node1)),
        node2=str(body.get("node2", req.node2)),
        action=str(body.get("action", act)),
        injected_at_epoch=injected_at,
        completed_at_epoch=completed_at,
        source="backend_api",
    )
    get_monitor_instance().invalidate_topology_cache()
    return {
        "success": True,
        "node1": body.get("node1", req.node1),
        "node2": body.get("node2", req.node2),
        "action": body.get("action", act),
    }

