"""
================================================================================
Network DPID & Topology Metadata Utilities (Neutral Network Layer SSOT)
================================================================================
Module tiện ích mạng trung lập dùng chung giữa Ryu Control Plane và Backend AI:
- Chuẩn hóa DPID đa hình (hex_16, int_id, short_name) từ topology metadata.
- Nạp và quản lý Single Source of Truth cho Port Capacity, Link Delay, Link Ports.
- Không phụ thuộc ngược vào Ryu Controller hay FastAPI Backend AI.
================================================================================
"""

import os
import json
import logging
import threading
from typing import Any, Tuple, Dict, List, Optional

logger = logging.getLogger("network.dpid_utils")

_DPID_BY_HEX: Dict[str, Tuple[str, int, str]] = {}
_DPID_BY_INT: Dict[int, Tuple[str, int, str]] = {}
_DPID_BY_NAME: Dict[str, Tuple[str, int, str]] = {}
_PORT_CAPACITY_MAP: Dict[str, float] = {}
_BASELINE_PORT_CAPACITY_MAP: Dict[str, float] = {}
_LINK_DELAY_MAP: Dict[str, float] = {}
_LINK_PORTS_MAP: Dict[str, List[str]] = {}
_PORT_CAP_LOCK = threading.Lock()
_METADATA_LOADED: bool = False
_LOADING_METADATA: bool = False
_LOADED_METADATA_PATH: Optional[str] = None


def parse_dpid(val: Any) -> Tuple[str, int, str]:
    """
    Chuẩn hóa DPID sang (hex_16, int_id, short_name).
    Đảm bảo 100% nhất quán cho mọi định dạng input (int datapath, hex string, 's12', '12', 'leaf1').
    Tra cứu trực tiếp qua topology_metadata.json, triệt tiêu hoàn toàn logic trừ cứng hay ép kiểu int().
    """
    if val is None:
        return "0000000000000000", 0, "s0"

    if not _METADATA_LOADED and not _LOADING_METADATA:
        load_dpid_metadata()

    # 1. Trường hợp là số nguyên (Ryu Datapath ID)
    if isinstance(val, int) and not isinstance(val, bool):
        if val in _DPID_BY_INT:
            return _DPID_BY_INT[val]
        err_msg = f"[DPID Parse Error] DPID '{val!r}' không hợp lệ hoặc không tồn tại trong topology metadata"
        logger.error(err_msg)
        raise ValueError(err_msg)

    # 2. Trường hợp là chuỗi
    s = str(val).strip()
    if "-" in s:
        s = s.split("-")[0].strip()

    s_clean = s.lower()
    if s_clean in _DPID_BY_HEX:
        return _DPID_BY_HEX[s_clean]
    if s_clean in _DPID_BY_NAME:
        return _DPID_BY_NAME[s_clean]

    if s_clean.startswith("0x"):
        try:
            int_val = int(s_clean, 16)
            if int_val in _DPID_BY_INT:
                return _DPID_BY_INT[int_val]
        except ValueError as e:
            logger.warning(f"[DPID Parse Warning] Chuỗi tiền tố 0x không hợp lệ '{s_clean}': {e}")

    if len(s_clean) == 16:
        try:
            int_val = int(s_clean, 16)
            if int_val in _DPID_BY_INT:
                return _DPID_BY_INT[int_val]
        except ValueError as e:
            logger.warning(f"[DPID Parse Warning] Chuỗi 16 ký tự hex không hợp lệ '{s_clean}': {e}")

    if s.isdigit():
        int_val = int(s)
        if int_val in _DPID_BY_INT:
            return _DPID_BY_INT[int_val]
        if s in _DPID_BY_NAME:
            return _DPID_BY_NAME[s]

    if s_clean.startswith("s") and s_clean[1:].isdigit():
        if s_clean in _DPID_BY_NAME:
            return _DPID_BY_NAME[s_clean]
        int_val = int(s_clean[1:])
        if int_val in _DPID_BY_INT:
            return _DPID_BY_INT[int_val]

    # Tuân thủ Nguyên tắc VIII.2 & IX.3 (Fail-Fast): Ném ValueError khi không thể phân giải DPID
    err_msg = f"[DPID Parse Error] DPID '{val!r}' không hợp lệ hoặc không tồn tại trong topology metadata"
    logger.error(err_msg)
    raise ValueError(err_msg)


_parse_dpid = parse_dpid

def _parse_bandwidth_str(val: Any) -> float:
    """Chuyển đổi chuỗi băng thông ('20M', '50M', '1000M', '1G') sang số float Mbps."""
    if val is None:
        raise ValueError("[Metadata Error] Giá trị băng thông không được phép là None theo Principle VIII.")
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().upper()
    if s.endswith("G") or s.endswith("GBPS"):
        num = s.replace("GBPS", "").replace("G", "").strip()
        try:
            return float(num) * 1000.0
        except ValueError as e:
            logger.error(f"[Metadata Error] Lỗi parse bandwidth '{val}' (Gbps): {e}")
            raise
    if s.endswith("M") or s.endswith("MBPS"):
        num = s.replace("MBPS", "").replace("M", "").strip()
        try:
            return float(num)
        except ValueError as e:
            logger.error(f"[Metadata Error] Lỗi parse bandwidth '{val}' (Mbps): {e}")
            raise
    if s.endswith("K") or s.endswith("KBPS"):
        num = s.replace("KBPS", "").replace("K", "").strip()
        try:
            return float(num) / 1000.0
        except ValueError as e:
            logger.error(f"[Metadata Error] Lỗi parse bandwidth '{val}' (Kbps): {e}")
            raise
    try:
        return float(s)
    except ValueError as e:
        logger.error(f"[Metadata Error] Lỗi parse bandwidth chuỗi '{val}': {e}")
        raise


def _parse_delay_str(val: Any) -> float:
    """Chuyển đổi chuỗi độ trễ ('1ms', '10ms', '0.5s') sang số float ms."""
    if val is None:
        raise ValueError("[Metadata Error] Giá trị độ trễ (delay) không được phép là None theo Principle VIII.")
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().lower()
    if s.endswith("ms"):
        num = s[:-2].strip()
        try:
            return float(num)
        except ValueError as e:
            logger.error(f"[Metadata Error] Lỗi parse delay '{val}' (ms): {e}")
            raise
    if s.endswith("s"):
        num = s[:-1].strip()
        try:
            return float(num) * 1000.0
        except ValueError as e:
            logger.error(f"[Metadata Error] Lỗi parse delay '{val}' (s): {e}")
            raise
    try:
        return float(s)
    except ValueError as e:
        logger.error(f"[Metadata Error] Lỗi parse delay chuỗi '{val}': {e}")
        raise


def load_dpid_metadata(metadata_path: Optional[str] = None, force_reload: bool = False) -> None:
    """Tải và khởi tạo bảng tra cứu DPID, Port Capacity và Link Delay từ metadata SSOT (hỗ trợ TOPOLOGY_METADATA_PATH)."""
    global _DPID_BY_HEX, _DPID_BY_INT, _DPID_BY_NAME, _PORT_CAPACITY_MAP, _BASELINE_PORT_CAPACITY_MAP, _LINK_DELAY_MAP, _LINK_PORTS_MAP, _METADATA_LOADED, _LOADING_METADATA, _LOADED_METADATA_PATH
    explicit_path = str(metadata_path).strip() if metadata_path else os.getenv("TOPOLOGY_METADATA_PATH", "").strip()
    if _LOADING_METADATA:
        return
    if _METADATA_LOADED and not force_reload:
        if not explicit_path or os.path.abspath(explicit_path) == _LOADED_METADATA_PATH:
            return

    _LOADING_METADATA = True
    try:
        if explicit_path:
            candidates = [os.path.abspath(explicit_path)]
        else:
            candidates = [
                os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "backend_ai", "config", "topology_metadata.json")),
                os.path.normpath(os.path.join(os.getcwd(), "backend_ai", "config", "topology_metadata.json"))
            ]
        for p in candidates:
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    _DPID_BY_HEX.clear()
                    _DPID_BY_INT.clear()
                    _DPID_BY_NAME.clear()
                    _PORT_CAPACITY_MAP.clear()
                    _LINK_DELAY_MAP.clear()
                    _LINK_PORTS_MAP.clear()
                    for dev_k, dev_v in meta.get("devices", {}).items():
                        if "dpid" in dev_v:
                            hex_str = str(dev_v["dpid"]).strip().lower()
                            int_val = int(hex_str, 16)
                            dev_k_str = str(dev_k).strip()
                            sw_name = dev_v.get("name") or (f"s{dev_k_str}" if dev_k_str.isdigit() else dev_k_str)
                            entry = (hex_str, int_val, sw_name)
                            _DPID_BY_HEX[hex_str] = entry
                            _DPID_BY_INT[int_val] = entry
                            _DPID_BY_NAME[sw_name.lower()] = entry
                            _DPID_BY_NAME[dev_k_str.lower()] = entry

                    # Nạp dung lượng băng thông cho từng cổng switch từ mảng links trong topology_metadata.json (Single Source of Truth)
                    for lk in meta.get("links", []):
                        raw_u = lk.get("src")
                        raw_v = lk.get("dst")
                        raw_u_port = lk.get("src_port")
                        raw_v_port = lk.get("dst_port")
                        if raw_u is None or raw_v is None or raw_u_port is None or raw_v_port is None:
                            continue

                        try:
                            u_port = int(raw_u_port)
                            v_port = int(raw_v_port)
                        except (ValueError, TypeError) as e:
                            logger.warning(f"[Metadata Warning] Bỏ qua liên kết có port không hợp lệ: src_port={raw_u_port}, dst_port={raw_v_port} ({e})")
                            continue
                        if u_port <= 0 or v_port <= 0:
                            continue

                        devices = meta.get("devices", {})
                        raw_u_str = str(raw_u).strip()
                        raw_v_str = str(raw_v).strip()
                        u_dev = devices.get(raw_u_str, {})
                        v_dev = devices.get(raw_v_str, {})

                        # Nếu đầu mút là Endpoint (Host, Server, User - có ip & mac), không parse DPID cho endpoint đó
                        u_is_endpoint = ("ip" in u_dev and "mac" in u_dev)
                        v_is_endpoint = ("ip" in v_dev and "mac" in v_dev)

                        if u_is_endpoint and v_is_endpoint:
                            continue

                        hex_u, int_u, name_u = ("", 0, raw_u_str) if u_is_endpoint else _parse_dpid(raw_u)
                        hex_v, int_v, name_v = ("", 0, raw_v_str) if v_is_endpoint else _parse_dpid(raw_v)
                        name_u_clean = name_u.lower()
                        name_v_clean = name_v.lower()
                        is_host_link = u_is_endpoint or v_is_endpoint

                        raw_bw = lk.get("capacity") or lk.get("bandwidth")
                        if raw_bw:
                            bw = _parse_bandwidth_str(raw_bw)
                        elif is_host_link:
                            endpoint_bw = u_dev.get("bandwidth") or v_dev.get("bandwidth")
                            if endpoint_bw:
                                bw = _parse_bandwidth_str(endpoint_bw)
                            else:
                                err_msg = f"[Metadata Error] Host link {name_u}-{name_v} thiếu bandwidth."
                                logger.error(err_msg)
                                raise KeyError(err_msg)
                        else:
                            err_msg = (
                                f"[Metadata Error] Thiếu cấu hình băng thông trong topology_metadata.json "
                                f"cho liên kết {name_u}-{name_v}. Cấm phỏng đoán theo số hiệu switch theo Principle VIII."
                            )
                            logger.error(err_msg)
                            raise KeyError(err_msg)

                        u_prefixes = {raw_u_str, name_u_clean, name_u_clean.lstrip("s")}
                        if int_u > 0:
                            u_prefixes.update([str(int_u), f"s{int_u}", f"{int_u:016x}"])
                        if hex_u:
                            u_prefixes.add(hex_u.lower())
                        for prefix in u_prefixes:
                            _PORT_CAPACITY_MAP[f"{prefix}_{u_port}"] = bw

                        v_prefixes = {raw_v_str, name_v_clean, name_v_clean.lstrip("s")}
                        if int_v > 0:
                            v_prefixes.update([str(int_v), f"s{int_v}", f"{int_v:016x}"])
                        if hex_v:
                            v_prefixes.add(hex_v.lower())
                        for prefix in v_prefixes:
                            _PORT_CAPACITY_MAP[f"{prefix}_{v_port}"] = bw

                        raw_delay = lk.get("delay")
                        link_port_keys = [f"{name_u_clean}_{u_port}", f"{name_v_clean}_{v_port}"]
                        if int_u > 0:
                            link_port_keys.extend([f"{int_u}_{u_port}", f"s{int_u}_{u_port}"])
                        if int_v > 0:
                            link_port_keys.extend([f"{int_v}_{v_port}", f"s{int_v}_{v_port}"])

                        for up in u_prefixes:
                            for vp in v_prefixes:
                                _LINK_PORTS_MAP[f"{up}-{vp}"] = link_port_keys
                                _LINK_PORTS_MAP[f"{vp}-{up}"] = link_port_keys
                                _LINK_PORTS_MAP[f"{up}:{u_port}-{vp}:{v_port}"] = link_port_keys
                                _LINK_PORTS_MAP[f"{vp}:{v_port}-{up}:{u_port}"] = link_port_keys
                        if int_u > 0 and int_v > 0:
                            _LINK_PORTS_MAP[f"{min(int_u, int_v)}-{max(int_u, int_v)}"] = link_port_keys
                            _LINK_PORTS_MAP[f"{max(int_u, int_v)}-{min(int_u, int_v)}"] = link_port_keys

                        if raw_delay is not None:
                            delay_ms = _parse_delay_str(raw_delay)
                            for up in u_prefixes:
                                for vp in v_prefixes:
                                    _LINK_DELAY_MAP[f"{up}-{vp}"] = delay_ms
                                    _LINK_DELAY_MAP[f"{vp}-{up}"] = delay_ms
                                    _LINK_DELAY_MAP[f"{up}:{u_port}-{vp}:{v_port}"] = delay_ms
                                    _LINK_DELAY_MAP[f"{vp}:{v_port}-{up}:{u_port}"] = delay_ms
                            if int_u > 0 and int_v > 0:
                                _LINK_DELAY_MAP[f"{min(int_u, int_v)}-{max(int_u, int_v)}"] = delay_ms
                        elif not is_host_link:
                            err_msg = (
                                f"[Metadata Error] Thiếu cấu hình độ trễ (delay) trong topology_metadata.json "
                                f"cho liên kết {name_u}-{name_v}. Cấm phỏng đoán theo Principle VIII."
                            )
                            logger.error(err_msg)
                            raise KeyError(err_msg)

                    # Nạp dung lượng băng thông cho các cổng switch kết nối Endpoint (Host, Server, Cloud)
                    for dev_k, dev_v in meta.get("devices", {}).items():
                        attached_sw = dev_v.get("attached_switch")
                        attached_port = dev_v.get("attached_port")
                        if not attached_sw or attached_port is None:
                            continue
                        try:
                            p_num = int(attached_port)
                        except (ValueError, TypeError) as e:
                            logger.error(f"[Metadata Error] attached_port không hợp lệ cho thiết bị {dev_k}: {attached_port} ({e})")
                            continue

                        hex_sw, int_sw, name_sw = _parse_dpid(attached_sw)
                        sw_name_clean = name_sw.lower()

                        # Yêu cầu bắt buộc mọi endpoint device phải có trường bandwidth tường minh trong topology_metadata.json
                        if "bandwidth" in dev_v:
                            dev_bw = _parse_bandwidth_str(dev_v["bandwidth"])
                        else:
                            err_msg = (
                                f"[Metadata Error] Thiết bị '{dev_k}' nối vào {name_sw}:{p_num} thiếu trường 'bandwidth' "
                                f"trong topology_metadata.json! Bắt buộc khai báo tường minh theo Principle VIII & X (SSOT), "
                                f"tuyệt đối cấm suy đoán tự động."
                            )
                            logger.error(err_msg)
                            raise KeyError(err_msg)

                        sw_prefixes = {str(attached_sw).strip().lower(), sw_name_clean, sw_name_clean.lstrip("s")}
                        if int_sw > 0:
                            sw_prefixes.update([str(int_sw), f"s{int_sw}", f"{int_sw:016x}"])
                        if hex_sw:
                            sw_prefixes.add(hex_sw.lower())

                        for prefix in sw_prefixes:
                            _PORT_CAPACITY_MAP[f"{prefix}_{p_num}"] = dev_bw

                    _BASELINE_PORT_CAPACITY_MAP.clear()
                    _BASELINE_PORT_CAPACITY_MAP.update(_PORT_CAPACITY_MAP)
                    _LOADED_METADATA_PATH = os.path.abspath(p)
                    _METADATA_LOADED = True
                    break
                except Exception as e:
                    logger.error(f"[Metadata Error] Không thể tải topology_metadata.json từ {p}: {e}", exc_info=True)
    finally:
        _LOADING_METADATA = False


def _node_port_prefixes(node_id: Any) -> set:
    """Sinh tập khóa định danh đa hình cho node_id mà không cắt chuỗi tùy tiện."""
    raw = str(node_id).strip()
    prefixes = {raw, raw.lower()}
    try:
        hex_id, int_id, short_name = _parse_dpid(raw)
        prefixes.update({hex_id.lower(), str(int_id), short_name.lower(), f"s{int_id}"})
    except ValueError as e:
        logger.debug(f"[DPID Utils] Endpoint '{raw}' không phải switch DPID ({e}); giữ khóa định danh nguyên bản.")
    return prefixes


def update_link_port_capacity(
    src: Any,
    src_port: int,
    dst: Any,
    dst_port: int,
    rate_mbps: float,
) -> None:
    """Cập nhật đồng bộ dung lượng runtime (Mbps) cho cả 2 đầu cổng của một liên kết trong _PORT_CAPACITY_MAP."""
    rate_f = float(rate_mbps)
    if rate_f <= 0.0:
        raise ValueError(f"[DPID Utils ERROR] rate_mbps phải > 0.0, nhận: {rate_mbps}")

    if not _METADATA_LOADED and not _LOADING_METADATA:
        load_dpid_metadata()

    src_p = int(src_port)
    dst_p = int(dst_port)
    with _PORT_CAP_LOCK:
        for prefix in _node_port_prefixes(src):
            _PORT_CAPACITY_MAP[f"{prefix}_{src_p}"] = rate_f
        for prefix in _node_port_prefixes(dst):
            _PORT_CAPACITY_MAP[f"{prefix}_{dst_p}"] = rate_f


def reset_link_port_capacities() -> None:
    """Khôi phục toàn bộ _PORT_CAPACITY_MAP về dung lượng gốc trong topology_metadata.json."""
    if not _METADATA_LOADED and not _LOADING_METADATA:
        load_dpid_metadata()

    with _PORT_CAP_LOCK:
        _PORT_CAPACITY_MAP.clear()
        _PORT_CAPACITY_MAP.update(_BASELINE_PORT_CAPACITY_MAP)


load_dpid_metadata()


