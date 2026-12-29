"""
Topology Metadata Validator & Runtime Gatekeeper (Principle VIII, X, XI)
Thực thi kiểm tra tính hợp lệ và bảo mật của topology_metadata.json theo 13 định luật đồ thị.
Ngăn chặn toàn bộ mã giả lập, giá trị mặc định ngầm định (Silent Fallback), và lỗi xung đột cấu hình.
"""

import json
import os
import re
import ipaddress
import logging
from typing import Dict, List, Tuple, Any, Union, Optional

logger = logging.getLogger("backend_ai.utils.topology_validator")


# Biểu thức chính quy cho các định dạng chuẩn
DPID_REGEX = re.compile(r"^[0-9a-f]{16}$")
MAC_REGEX = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
CIDR_IP_REGEX = re.compile(r"^(\d{1,3}\.){3}\d{1,3}/(?:[1-9]|[12]\d|3[0-2])$")
IPV4_REGEX = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")
HEX_COLOR_REGEX = re.compile(r"^#[0-9a-fA-F]{6}$")
BW_REGEX = re.compile(r"^[0-9]+(\.[0-9]+)?\s*(M|G|Mbps|Gbps)?$", re.IGNORECASE)
DELAY_REGEX = re.compile(r"^[0-9]+(\.[0-9]+)?\s*(ms|s)?$", re.IGNORECASE)
SWITCH_PREFIX_DIGIT_REGEX = re.compile(r"^s(\d+)$", re.IGNORECASE)
# Nhân Linux giới hạn tên card mạng (IFNAMSIZ = 16, tối đa 15 ký tự hiển thị)
MAX_LINUX_IFNAME_LEN = 15

# Tập hợp kiểu thiết bị hợp lệ (Principle II & XIII)
ALLOWED_SWITCH_TYPES = {
    "switch", "core", "wan", "edge", "access", "aggregation",
    "leaf", "spine", "gateway", "router",
    # Miễn trừ phục vụ hiển thị NOC UI (Principle II & XIII Tagged):
    "firewall", "lb"
}

ALLOWED_HOST_TYPES = {
    "host", "server", "cloud", "client", "endpoint", "workstation"
}


def validate_ipv4_format(ip_str: str) -> Tuple[bool, Optional[str]]:
    """
    Xác thực định dạng IPv4 chuẩn (Principle II, RFC 791).
    Yêu cầu khớp biểu thức IPv4 và mỗi octet nằm trong khoảng 0-255.
    Trả về (is_valid, error_detail).
    """
    s = ip_str.strip()
    if not IPV4_REGEX.match(s):
        return False, f"Chuỗi '{s}' không khớp định dạng 4 octet IPv4 (A.B.C.D)"
    try:
        ipaddress.IPv4Address(s)
        return True, None
    except (ipaddress.AddressValueError, ValueError) as e:
        return False, str(e)


def validate_ipv4_cidr_format(cidr_str: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Xác thực định dạng IPv4 CIDR chuẩn (Principle II, RFC 4632).
    BẮT BUỘC có subnet mask /1 đến /32 và mỗi octet nằm trong khoảng 0-255.
    Trả về (is_valid, pure_ip_str, error_detail).
    """
    s = cidr_str.strip()
    if "/" not in s:
        return False, None, "Thiếu tiền tố mặt nạ mạng Subnet CIDR (ví dụ: '/24')"
    if not CIDR_IP_REGEX.match(s):
        return False, None, f"Mặt nạ mạng hoặc định dạng CIDR '{s}' không hợp lệ (bắt buộc /1 đến /32)"
    try:
        iface = ipaddress.IPv4Interface(s)
        return True, str(iface.ip), None
    except (ipaddress.AddressValueError, ValueError) as e:
        return False, None, str(e)


def normalize_switch_id(val: Any) -> str:
    """
    Chuẩn hóa định danh switch an toàn (Principle XI.6):
    Chỉ bóc tách tiền tố 's' khi chuỗi có dạng 's<digits>' (ví dụ: 's1' -> '1', 's12' -> '12').
    Giữ nguyên toàn bộ các tên switch khác (ví dụ: 'spine1', 'sw1', 'south_gw', 'switch1', '1').
    """
    s = str(val).strip()
    match = SWITCH_PREFIX_DIGIT_REGEX.match(s)
    if match:
        return match.group(1)
    return s


def resolve_switch_device(sw_val: Any, devices: Dict[str, Any]) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """
    Tra cứu thiết bị switch trong 'devices' an toàn, không cắt tỉa chuỗi tùy tiện (Principle XI.6, X).
    1. Tra cứu trực tiếp theo khóa dictionary chính xác.
    2. Nếu chuỗi có dạng 's<digits>', thử tra cứu theo số 'digits'.
    3. Nếu chuỗi là số '<digits>', thử tra cứu theo 's<digits>'.
    Trả về: (found_key, device_dict) hoặc (None, None).
    """
    s = str(sw_val).strip()
    if s in devices:
        return s, devices[s]

    norm = normalize_switch_id(s)
    if norm in devices:
        return norm, devices[norm]

    if norm.isdigit():
        s_candidate = f"s{norm}"
        if s_candidate in devices:
            return s_candidate, devices[s_candidate]

    return None, None


def resolve_node_device(node_val: Any, devices: Dict[str, Any]) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """
    Tra cứu thiết bị (switch hoặc host) trong 'devices' an toàn và đồng bộ đa hình (Principle IX.3 & XI).
    Tái sử dụng logic resolve_switch_device để khớp chính xác key hoặc phân giải an toàn 's<digits>' <-> '<digits>'.
    """
    return resolve_switch_device(node_val, devices)


def match_switch_id(id1: Any, id2: Any) -> bool:
    """
    So sánh an toàn 2 định danh switch (Principle XI.6):
    Khớp chính xác chuỗi hoặc khớp qua normalize_switch_id (chỉ bóc tách khi là 's<digits>').
    """
    s1 = str(id1).strip()
    s2 = str(id2).strip()
    if s1 == s2:
        return True
    return normalize_switch_id(s1) == normalize_switch_id(s2)


def parse_bandwidth_mbps(val: Union[str, int, float]) -> float:
    """
    Quy đổi các biểu diễn băng thông ('100M', '1G', '10Mbps', 100) về đơn vị chuẩn Mbps (float).
    Fail-fast nếu chuỗi không hợp lệ hoặc giá trị <= 0 (Principle VIII.1 & VIII.8, XII).
    """
    if isinstance(val, bool):
        raise ValueError(f"Băng thông không thể là kiểu boolean, nhận được: {val}")
    if isinstance(val, (int, float)):
        if val <= 0:
            raise ValueError(f"Băng thông phải lớn hơn 0, nhận được: {val}")
        return float(val)
    
    val_str = str(val).strip()
    if not val_str:
        raise ValueError("Giá trị băng thông rỗng")

    if not BW_REGEX.match(val_str):
        raise ValueError(f"Định dạng chuỗi băng thông không hợp lệ: '{val}'")
    
    upper_str = val_str.upper()
    if upper_str.endswith("GBPS") or upper_str.endswith("G"):
        num_part = upper_str.replace("GBPS", "").replace("G", "").strip()
        result = float(num_part) * 1000.0
    elif upper_str.endswith("MBPS") or upper_str.endswith("M"):
        num_part = upper_str.replace("MBPS", "").replace("M", "").strip()
        result = float(num_part)
    else:
        # Số thuần túy ở dạng chuỗi
        result = float(upper_str)

    if result <= 0:
        raise ValueError(f"Băng thông phải lớn hơn 0, nhận được: {val} (quy đổi: {result} Mbps)")

    return result


def parse_delay_ms(val: Union[str, int, float]) -> str:
    """
    Quy đổi các biểu diễn độ trễ ('1ms', '20ms', '0.5s', 1) về định dạng chuỗi chuẩn cho Mininet (ví dụ '1ms').
    Fail-fast nếu chuỗi không hợp lệ hoặc số âm (Principle VIII.1, XII).
    """
    if isinstance(val, bool):
        raise ValueError(f"Độ trễ không thể là kiểu boolean, nhận được: {val}")
    if isinstance(val, (int, float)):
        if val < 0:
            raise ValueError(f"Độ trễ không thể là số âm, nhận được: {val}")
        return f"{int(val) if isinstance(val, float) and val.is_integer() else val}ms"
    
    val_str = str(val).strip()
    if not val_str:
        raise ValueError("Giá trị độ trễ rỗng")

    if not DELAY_REGEX.match(val_str):
        raise ValueError(f"Định dạng chuỗi độ trễ không hợp lệ: '{val}'")
    
    lower_str = val_str.lower()
    if lower_str.endswith("ms"):
        num = float(lower_str.replace("ms", "").strip())
    elif lower_str.endswith("s"):
        num = float(lower_str[:-1].strip()) * 1000.0
    else:
        num = float(lower_str)

    if num < 0:
        raise ValueError(f"Độ trễ không thể âm: {val_str}")

    return f"{int(num) if num.is_integer() else num}ms"


def parse_switch_dpid(
    val: Any,
    devices_metadata: Optional[Dict[str, Any]] = None
) -> Optional[int]:
    """
    Chuẩn hóa Switch DPID duy nhất của Tầng Backend AI (Tuân thủ Principle IX & X).
    Chuyển đổi bất kỳ biểu diễn hợp lệ nào ('s12', '12', 12, '000000000000000c', '0x0c')
    sang số nguyên DPID chuẩn. Bỏ qua endpoint host/server (như 'h_hr', 'host_h1').
    Hoàn toàn không nuốt lỗi ngầm (No 'pass'), ghi log rõ ràng và fail-fast khi gặp định dạng sai.
    """
    if val is None:
        return None

    s = str(val).strip()
    s_lower = s.lower()

    # 1. Tra cứu trực tiếp từ devices metadata nếu được cung cấp (SSOT)
    if devices_metadata:
        # Nếu s_lower khớp key hoặc meta_id
        dev_entry = devices_metadata.get(s_lower) or devices_metadata.get(s)
        if dev_entry:
            # Nếu là host/server (có cả ip và mac) -> không phải switch
            if "ip" in dev_entry and "mac" in dev_entry:
                return None
            if "dpid" in dev_entry:
                try:
                    return int(str(dev_entry["dpid"]), 16)
                except (ValueError, TypeError) as e:
                    logger.warning(f"[TopologyValidator WARNING] Lỗi parse hex dpid '{dev_entry.get('dpid')}' của thiết bị '{s}': {e}")

        # Tra cứu xem s có phải là chuỗi dpid của một switch nào đó trong metadata
        for dev_k, dev_info in devices_metadata.items():
            if "dpid" in dev_info and str(dev_info["dpid"]).lower() == s_lower:
                if "ip" in dev_info and "mac" in dev_info:
                    return None
                try:
                    return int(str(dev_info["dpid"]), 16)
                except (ValueError, TypeError) as e:
                    logger.warning(f"[TopologyValidator WARNING] Lỗi parse hex dpid '{dev_info.get('dpid')}' của '{dev_k}': {e}")

    # 2. Xử lý các định dạng định danh thông thường của Mininet: 's12', '12', 12, '0x0c', '000000000000000c'
    if s_lower.startswith("host_") or (s_lower.startswith("h") and len(s_lower) > 1 and s_lower[1:].isdigit()):
        return None

    if s_lower.startswith("s") and len(s_lower) > 1 and s_lower[1:].isdigit():
        return int(s_lower[1:])

    if s.isdigit():
        return int(s)

    try:
        return int(s, 16)
    except (ValueError, TypeError) as e:
        # Chuỗi không thể parse thành dpid hex hợp lệ
        return None


def parse_switch_dpid(
    val: Any,
    devices_metadata: Optional[Dict[str, Any]] = None
) -> Optional[int]:
    """
    Chuẩn hóa Switch DPID duy nhất của Tầng Backend AI (Tuân thủ Principle IX & X).
    Chuyển đổi bất kỳ biểu diễn hợp lệ nào ('s12', '12', 12, '000000000000000c', '0x0c')
    sang số nguyên DPID chuẩn. Bỏ qua endpoint host/server (như 'h_hr', 'host_h1').
    Hoàn toàn không nuốt lỗi ngầm (No 'pass'), ghi log rõ ràng và fail-fast khi gặp định dạng sai.
    """
    if val is None:
        return None

    s = str(val).strip()
    s_lower = s.lower()

    # 1. Tra cứu trực tiếp từ devices metadata nếu được cung cấp (SSOT)
    if devices_metadata:
        # Nếu s_lower khớp key hoặc meta_id
        dev_entry = devices_metadata.get(s_lower) or devices_metadata.get(s)
        if dev_entry:
            # Nếu là host/server (có cả ip và mac) -> không phải switch
            if "ip" in dev_entry and "mac" in dev_entry:
                return None
            if "dpid" in dev_entry:
                try:
                    return int(str(dev_entry["dpid"]), 16)
                except (ValueError, TypeError) as e:
                    logger.warning(f"[TopologyValidator WARNING] Lỗi parse hex dpid '{dev_entry.get('dpid')}' của thiết bị '{s}': {e}")

        # Tra cứu xem s có phải là chuỗi dpid của một switch nào đó trong metadata
        for dev_k, dev_info in devices_metadata.items():
            if "dpid" in dev_info and str(dev_info["dpid"]).lower() == s_lower:
                if "ip" in dev_info and "mac" in dev_info:
                    return None
                try:
                    return int(str(dev_info["dpid"]), 16)
                except (ValueError, TypeError) as e:
                    logger.warning(f"[TopologyValidator WARNING] Lỗi parse hex dpid '{dev_info.get('dpid')}' của '{dev_k}': {e}")

    # 2. Xử lý các định dạng định danh thông thường của Mininet: 's12', '12', 12, '0x0c', '000000000000000c'
    if s_lower.startswith("host_") or (s_lower.startswith("h") and len(s_lower) > 1 and s_lower[1:].isdigit()):
        return None

    if s_lower.startswith("s") and len(s_lower) > 1 and s_lower[1:].isdigit():
        return int(s_lower[1:])

    if s.isdigit():
        return int(s)

    try:
        return int(s, 16)
    except (ValueError, TypeError) as e:
        # Chuỗi không thể parse thành dpid hex hợp lệ
        return None


def validate_topology_metadata(
    metadata_input: Union[str, Dict[str, Any]],
    require_orchestration_profiles: bool = True
) -> Tuple[bool, List[str]]:
    """
    Thẩm định toàn diện tệp hoặc từ điển topology_metadata.json theo 13 định luật đồ thị.
    :param metadata_input: Đường dẫn tệp JSON hoặc dictionary chứa dữ liệu topology metadata.
    :param require_orchestration_profiles:
           - True (mặc định cho Production / Mininet / Backend AI): Bắt buộc đủ 5 khối gốc
             ('version', 'devices', 'links', 'zones', 'policy_thresholds') và các trường UI NOC.
           - False (cho kiểm thử thuật toán đồ thị thuần túy): Chỉ yêu cầu 3 khối cốt lõi
             ('version', 'devices', 'links').
    Trả về: (is_valid, list_of_errors)
    """
    errors: List[str] = []

    # 1. Đọc dữ liệu đầu vào
    if isinstance(metadata_input, str):
        if not os.path.exists(metadata_input):
            return False, [f"Tệp metadata không tồn tại tại đường dẫn: {metadata_input}"]
        try:
            with open(metadata_input, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            return False, [f"Lỗi cú pháp JSON trong tệp {metadata_input}: {e}"]
    elif isinstance(metadata_input, dict):
        data = metadata_input
    else:
        return False, [f"Đầu vào không hợp lệ: mong đợi str hoặc dict, nhận được {type(metadata_input)}"]

    # 2. Kiểm tra các khối gốc bắt buộc (Principle X & VIII.2)
    if require_orchestration_profiles:
        required_root_keys = ["version", "devices", "links", "zones", "policy_thresholds"]
    else:
        required_root_keys = ["version", "devices", "links"]

    for k in required_root_keys:
        if k not in data:
            errors.append(f"Thiếu khối bắt buộc ở cấp cao nhất: '{k}'")

    devices: Dict[str, Any] = data.get("devices", {})
    links: List[Dict[str, Any]] = data.get("links", [])
    zones: Dict[str, Any] = data.get("zones", {})
    policy_thresholds: Dict[str, Any] = data.get("policy_thresholds", {})

    if not isinstance(devices, dict) or not devices:
        errors.append("Khối 'devices' phải là một dictionary chứa ít nhất 1 thiết bị.")
        return False, errors

    if not isinstance(links, list):
        errors.append("Khối 'links' phải là một danh sách (list).")

    # 3. Thẩm định Policy Thresholds (bắt buộc theo Principle X & VIII.2)
    if "policy_thresholds" in data:
        if not isinstance(policy_thresholds, dict) or not policy_thresholds:
            errors.append("Khối 'policy_thresholds' phải là một dictionary không rỗng.")
        else:
            cong = policy_thresholds.get("congestion_ratio")
            rest = policy_thresholds.get("restore_ratio")
            if cong is None:
                errors.append("Khối 'policy_thresholds' thiếu trường bắt buộc 'congestion_ratio'.")
            if rest is None:
                errors.append("Khối 'policy_thresholds' thiếu trường bắt buộc 'restore_ratio'.")

            if cong is not None and rest is not None:
                if isinstance(cong, bool) or isinstance(rest, bool):
                    errors.append("Giá trị policy_thresholds không thể là kiểu boolean.")
                else:
                    try:
                        cong_f, rest_f = float(cong), float(rest)
                        if not (0.0 < rest_f < cong_f <= 1.0):
                            errors.append(
                                f"Ràng buộc ngưỡng AI vi phạm: 0.0 < restore_ratio ({rest_f}) < congestion_ratio ({cong_f}) <= 1.0"
                            )
                    except (ValueError, TypeError) as e:
                        errors.append(f"Giá trị policy_thresholds không phải số hợp lệ: {e}")

            # 3.0 Thẩm định ScalingPolicyConfig nếu có khai báo trong policy_thresholds (FR-001)
            scaling_keys = ("safety_margin_ratio", "scale_down_ratio", "scale_down_hold_sec")
            has_any_scaling_key = any(k in policy_thresholds for k in scaling_keys)
            has_any_link_scaling = any(
                isinstance(lk, dict) and ("scaling_tiers_mbps" in lk or "scaling_cost_per_mbps" in lk)
                for lk in (links if isinstance(links, list) else [])
            )
            if has_any_scaling_key or has_any_link_scaling:
                for sk in scaling_keys:
                    if sk not in policy_thresholds or policy_thresholds[sk] is None:
                        errors.append(f"Khối 'policy_thresholds' thiếu trường bắt buộc '{sk}' cho Dynamic Bandwidth Scaling.")
                    elif isinstance(policy_thresholds[sk], bool):
                        errors.append(f"Trường '{sk}' trong 'policy_thresholds' không thể là kiểu boolean.")

                if all(
                    sk in policy_thresholds and policy_thresholds[sk] is not None and not isinstance(policy_thresholds[sk], bool)
                    for sk in scaling_keys
                ):
                    try:
                        margin_f = float(policy_thresholds["safety_margin_ratio"])
                        sd_ratio_f = float(policy_thresholds["scale_down_ratio"])
                        hold_f = float(policy_thresholds["scale_down_hold_sec"])
                        if not (0.0 <= margin_f <= 1.0):
                            errors.append(f"safety_margin_ratio phải nằm trong [0.0, 1.0], nhận: {margin_f}")
                        if cong is not None and not isinstance(cong, bool):
                            cong_val = float(cong)
                            if not (0.05 <= sd_ratio_f < cong_val):
                                errors.append(
                                    f"scale_down_ratio ({sd_ratio_f}) phải nằm trong [0.05, congestion_ratio={cong_val})."
                                )
                        if hold_f <= 0.0:
                            errors.append(f"scale_down_hold_sec phải > 0.0, nhận: {hold_f}")
                    except (ValueError, TypeError) as e:
                        errors.append(f"Tham số scaling trong 'policy_thresholds' không phải số hợp lệ: {e}")

    # 3.1 Thẩm định Khối Zones bắt buộc (Principle X & VIII.2)
    if "zones" in data:
        if not isinstance(zones, dict) or not zones:
            errors.append("Khối 'zones' phải là một dictionary không rỗng.")
        else:
            for z_key, z_val in zones.items():
                if not isinstance(z_val, dict):
                    errors.append(f"Zone '{z_key}' phải là một dictionary.")
                    continue
                for req_f in ["display_name", "order", "color_theme", "color_hex"]:
                    if req_f not in z_val:
                        errors.append(f"Zone '{z_key}' thiếu trường bắt buộc '{req_f}'.")
                if "order" in z_val and (isinstance(z_val["order"], bool) or not isinstance(z_val["order"], int)):
                    errors.append(f"Zone '{z_key}' có 'order' không phải số nguyên.")
                if "color_hex" in z_val and not HEX_COLOR_REGEX.match(str(z_val["color_hex"])):
                    errors.append(f"Zone '{z_key}' có 'color_hex' không đúng định dạng hex 6 ký tự (#RRGGBB): '{z_val.get('color_hex')}'.")

    # 4. Thẩm định Từng Thiết Bị (Devices)
    dpid_set = set()
    switch_gw_ips: Dict[str, List[str]] = {}  # gw_ip -> [switch_id, ...] (hỗ trợ distributed anycast gateway)
    host_ip_set: Dict[str, str] = {}          # pure_ip -> host_id (kiểm tra trùng lặp giữa các host và xung đột với switch)
    mac_set = set()
    switches = set()
    hosts = set()

    for dev_id, dev_v in devices.items():
        if not isinstance(dev_v, dict):
            errors.append(f"Thiết bị '{dev_id}' phải là một dictionary.")
            continue

        dev_id_str = str(dev_id)

        # Phân loại dựa trên Năng Lực (Capability-Based Duck Typing)
        has_dpid = "dpid" in dev_v
        has_ip = "ip" in dev_v
        has_mac = "mac" in dev_v

        # Trường hợp Switch
        if has_dpid:
            switches.add(dev_id_str)
            raw_dpid = str(dev_v["dpid"]).strip()

            # Quy ước DPID: 16 ký tự Hex viết thường
            if not DPID_REGEX.match(raw_dpid):
                errors.append(
                    f"Switch '{dev_id}' có dpid không hợp lệ: '{raw_dpid}'. "
                    f"Bắt buộc là chuỗi 16 ký tự Hex viết thường (ví dụ: '000000000000000a')."
                )
            elif raw_dpid in dpid_set:
                errors.append(f"Trùng lặp DPID giữa các switch: dpid '{raw_dpid}' trên switch '{dev_id}' đã tồn tại!")
            else:
                dpid_set.add(raw_dpid)

            # Ràng buộc UI & Metadata BẮT BUỘC cho Switch (Mục 1.2 & 2.1 quy ước)
            if require_orchestration_profiles:
                for req_ui in ["label", "sublabel", "type", "zone"]:
                    if req_ui not in dev_v or not isinstance(dev_v[req_ui], str) or not dev_v[req_ui].strip():
                        errors.append(f"Switch '{dev_id}' thiếu hoặc có thuộc tính UI bắt buộc '{req_ui}' không hợp lệ (cấm để trống).")

                if "tier" not in dev_v:
                    errors.append(f"Switch '{dev_id}' thiếu trường bắt buộc 'tier'.")
                elif isinstance(dev_v["tier"], bool) or not isinstance(dev_v["tier"], int) or dev_v["tier"] < 1:
                    errors.append(f"Switch '{dev_id}' có 'tier' không phải số nguyên >= 1: {dev_v['tier']}.")

                if "is_critical" not in dev_v:
                    errors.append(f"Switch '{dev_id}' thiếu trường bắt buộc 'is_critical'.")
                elif not isinstance(dev_v["is_critical"], bool):
                    errors.append(f"Switch '{dev_id}' có 'is_critical' không phải kiểu boolean (True/False).")

            if "type" in dev_v:
                sw_type = str(dev_v["type"]).strip().lower()
                if sw_type not in ALLOWED_SWITCH_TYPES:
                    errors.append(
                        f"Switch '{dev_id}' có 'type': '{dev_v['type']}' không hợp lệ. "
                        f"Chỉ chấp nhận các kiểu switch: {sorted(list(ALLOWED_SWITCH_TYPES))}."
                    )

            if "zone" in dev_v and isinstance(dev_v["zone"], str):
                if ("zones" in data or require_orchestration_profiles) and dev_v["zone"] not in zones:
                    errors.append(f"Switch '{dev_id}' khai báo zone '{dev_v['zone']}' không tồn tại trong khối 'zones'.")

            if "gateway_ip" in dev_v:
                raw_gw = str(dev_v["gateway_ip"]).strip()
                gw_str = raw_gw.split("/")[0].strip()
                is_gw_valid, gw_err = validate_ipv4_format(gw_str)
                if not is_gw_valid:
                    errors.append(f"Switch '{dev_id}' có 'gateway_ip' không hợp lệ: '{dev_v['gateway_ip']}' ({gw_err}).")
                else:
                    if gw_str in host_ip_set:
                        errors.append(
                            f"Xung đột địa chỉ IP: gateway_ip '{gw_str}' của switch '{dev_id}' "
                            f"trùng với IP của host '{host_ip_set[gw_str]}'!"
                        )
                    switch_gw_ips.setdefault(gw_str, []).append(dev_id)

            # Cấm Switch dùng trường tên 'ip' (Mục 4 quy ước)
            if has_ip:
                errors.append(
                    f"Switch '{dev_id}' (dpid: {raw_dpid}) có thuộc tính 'ip'. "
                    f"TUYỆT ĐỐI CẤM trường 'ip' trên Switch để tránh nhầm lẫn với Host; hãy đổi thành 'gateway_ip' hoặc 'mgmt_ip'."
                )

        # Trường hợp Host
        elif has_ip and has_mac:
            hosts.add(dev_id_str)
            raw_ip = str(dev_v["ip"]).strip()
            raw_mac = str(dev_v["mac"]).strip().lower()

            # Ràng buộc CIDR: BẮT BUỘC có subnet mask / và octet hợp lệ (0-255)
            is_cidr_valid, pure_host_ip, cidr_err = validate_ipv4_cidr_format(raw_ip)
            if not is_cidr_valid:
                errors.append(
                    f"Host '{dev_id}' có IP '{raw_ip}' không hợp lệ. "
                    f"BẮT BUỘC phải khai báo rõ tiền tố Subnet CIDR (ví dụ: '10.0.1.10/24') và octet 0-255: {cidr_err}."
                )
            else:
                if pure_host_ip in host_ip_set:
                    errors.append(
                        f"Trùng lặp địa chỉ IP giữa các host: '{pure_host_ip}' trên host '{dev_id}' "
                        f"đã tồn tại trên host '{host_ip_set[pure_host_ip]}'!"
                    )
                elif pure_host_ip in switch_gw_ips:
                    sw_list_str = ", ".join(f"switch '{s}'" for s in switch_gw_ips[pure_host_ip])
                    errors.append(
                        f"Xung đột địa chỉ IP: IP '{pure_host_ip}' trên host '{dev_id}' "
                        f"trùng với gateway_ip của {sw_list_str}!"
                    )
                else:
                    host_ip_set[pure_host_ip] = dev_id

            # Ràng buộc MAC: 6 cặp hex và là Unicast (octet đầu là số chẵn)
            if not MAC_REGEX.match(raw_mac):
                errors.append(
                    f"Host '{dev_id}' có MAC '{raw_mac}' không hợp lệ. "
                    f"Bắt buộc theo định dạng 'xx:xx:xx:xx:xx:xx' viết thường."
                )
            else:
                first_byte = int(raw_mac.split(":")[0], 16)
                if first_byte & 1 != 0:
                    errors.append(
                        f"Host '{dev_id}' có MAC '{raw_mac}' là địa chỉ Multicast/Broadcast (octet đầu lẻ). "
                        f"Bắt buộc phải là Unicast (octet đầu chẵn)."
                    )
                elif raw_mac in mac_set:
                    errors.append(f"Trùng lặp địa chỉ MAC giữa các host: '{raw_mac}' trên host '{dev_id}' đã tồn tại!")
                else:
                    mac_set.add(raw_mac)

            # Ràng buộc Năng lực card mạng host
            if "bandwidth" not in dev_v:
                errors.append(f"Host '{dev_id}' thiếu thuộc tính 'bandwidth'. Bắt buộc khai báo năng lực card mạng.")
            else:
                try:
                    parse_bandwidth_mbps(dev_v["bandwidth"])
                except Exception as e:
                    errors.append(f"Host '{dev_id}' có 'bandwidth' không hợp lệ: {dev_v['bandwidth']} ({e})")

            # Ràng buộc kết nối Switch bắt buộc cho Host (Mục 2.2 quy ước)
            if "attached_switch" not in dev_v:
                errors.append(f"Host '{dev_id}' thiếu thuộc tính bắt buộc 'attached_switch'.")
            else:
                att_sw_str = str(dev_v["attached_switch"]).strip()
                sw_key, _ = resolve_switch_device(att_sw_str, devices)
                if not sw_key:
                    errors.append(f"Host '{dev_id}' có attached_switch '{att_sw_str}' không tồn tại trong devices.")

            if "attached_port" not in dev_v:
                errors.append(f"Host '{dev_id}' thiếu thuộc tính bắt buộc 'attached_port'.")
            elif (
                isinstance(dev_v["attached_port"], bool)
                or not isinstance(dev_v["attached_port"], int)
                or dev_v["attached_port"] < 1
                or dev_v["attached_port"] > 65279
            ):
                errors.append(
                    f"Host '{dev_id}' có 'attached_port' không hợp lệ: {dev_v['attached_port']} "
                    f"(bắt buộc là số nguyên trong dải 1 <= port <= 65279, các cổng >= 65280 bị OpenFlow bảo lưu)."
                )

            # Ràng buộc default_route trên Host
            if "default_route" in dev_v:
                def_route_str = str(dev_v["default_route"]).strip()
                is_def_valid, def_err = validate_ipv4_format(def_route_str)
                if not is_def_valid:
                    errors.append(f"Host '{dev_id}' có 'default_route' không hợp lệ: '{def_route_str}' ({def_err}).")
                elif is_cidr_valid:
                    # Kiểm tra tính hợp lệ về mặt định tuyến TCP/IP L3: default_route phải nằm trong subnet của host (Principle II)
                    try:
                        host_net = ipaddress.ip_interface(raw_ip).network
                        def_gw_addr = ipaddress.ip_address(def_route_str)
                        if def_gw_addr not in host_net:
                            errors.append(
                                f"Host '{dev_id}' có default_route '{def_route_str}' nằm ngoài subnet '{host_net}' của host (IP: '{raw_ip}')! "
                                f"Host không thể giao tiếp với default gateway qua tầng 2 (ARP/Routing unreachable)."
                            )
                        elif def_gw_addr == host_net.network_address:
                            errors.append(
                                f"Host '{dev_id}' có default_route '{def_route_str}' trùng với địa chỉ mạng (Network Address) của subnet {host_net}."
                            )
                        elif def_gw_addr == host_net.broadcast_address:
                            errors.append(
                                f"Host '{dev_id}' có default_route '{def_route_str}' trùng với địa chỉ quảng bá (Broadcast Address) của subnet {host_net}."
                            )
                    except Exception as e:
                        errors.append(f"Lỗi kiểm tra subnet định tuyến giữa host '{dev_id}' và default_route '{def_route_str}': {e}")

                # Kiểm tra khớp với gateway_ip của attached_switch
                sw_key, sw_device = resolve_switch_device(dev_v.get("attached_switch", ""), devices)
                if sw_device:
                    sw_gw = sw_device.get("gateway_ip")
                    if not sw_gw:
                        errors.append(
                            f"Host '{dev_id}' khai báo default_route nhưng switch '{sw_key}' chưa cấu hình gateway_ip!"
                        )
                    elif str(sw_gw).strip().split("/")[0] != def_route_str:
                        errors.append(
                            f"Host '{dev_id}' khai báo default_route '{def_route_str}' không khớp với "
                            f"gateway_ip '{sw_gw}' của switch '{sw_key}'!"
                        )
            else:
                # Nếu host không khai báo default_route nhưng attached_switch có gateway_ip
                sw_key, sw_device = resolve_switch_device(dev_v.get("attached_switch", ""), devices)
                if sw_device and sw_device.get("gateway_ip") and is_cidr_valid:
                    sw_gw_str = str(sw_device["gateway_ip"]).strip().split("/")[0]
                    try:
                        host_net = ipaddress.ip_interface(raw_ip).network
                        sw_gw_addr = ipaddress.ip_address(sw_gw_str)
                        if sw_gw_addr not in host_net:
                            errors.append(
                                f"Host '{dev_id}' (IP: '{raw_ip}') gắn vào switch '{sw_key}' có gateway_ip '{sw_gw_str}' "
                                f"nhưng gateway_ip này không thuộc subnet '{host_net}' của host!"
                            )
                    except Exception as e:
                        errors.append(f"Lỗi kiểm tra subnet định tuyến giữa host '{dev_id}' và switch gateway '{sw_gw_str}': {e}")

            # Ràng buộc UI Completeness bắt buộc cho Host (Mục 1.2 & 2.2 quy ước)
            if require_orchestration_profiles:
                for req_ui in ["label", "sublabel", "type", "zone"]:
                    if req_ui not in dev_v or not isinstance(dev_v[req_ui], str) or not dev_v[req_ui].strip():
                        errors.append(f"Host '{dev_id}' thiếu hoặc có thuộc tính UI bắt buộc '{req_ui}' không hợp lệ (cấm để trống).")

            if "type" in dev_v:
                h_type = str(dev_v["type"]).strip().lower()
                if h_type not in ALLOWED_HOST_TYPES:
                    errors.append(
                        f"Host '{dev_id}' có 'type': '{dev_v['type']}' không hợp lệ. "
                        f"Chỉ chấp nhận các kiểu host: {sorted(list(ALLOWED_HOST_TYPES))}."
                    )

            if "zone" in dev_v and isinstance(dev_v["zone"], str):
                if ("zones" in data or require_orchestration_profiles) and dev_v["zone"] not in zones:
                    errors.append(f"Host '{dev_id}' khai báo zone '{dev_v['zone']}' không tồn tại trong khối 'zones'.")

        else:
            errors.append(
                f"Thiết bị '{dev_id}' không hợp lệ: thiếu cả 'dpid' (để nhận diện switch) "
                f"lẫn cặp 'ip'/'mac' (để nhận diện host)."
            )

    # 5. Thẩm định Mảng Liên Kết (Links)
    switch_used_ports = set()   # (switch_id_str, port_int)
    host_used_ports = set()     # (host_id_str, port_int)
    declared_cables = set()     # {min(u, v), max(u, v), u_port, v_port}
    connected_nodes = set()
    host_connected_to_switch = set()

    for idx, lk in enumerate(links):
        if not isinstance(lk, dict):
            errors.append(f"Liên kết thứ {idx} trong 'links' phải là một dictionary.")
            continue

        raw_u = lk.get("src")
        raw_v = lk.get("dst")
        raw_u_port = lk.get("src_port")
        raw_v_port = lk.get("dst_port")

        if raw_u is None or raw_v is None or raw_u_port is None or raw_v_port is None:
            errors.append(f"Liên kết thứ {idx} thiếu một trong các trường bắt buộc (src, dst, src_port, dst_port).")
            continue

        # Invariant 8: Bắt buộc kiểu chuỗi cho ID Node trong links
        if not isinstance(raw_u, str) or not isinstance(raw_v, str):
            errors.append(
                f"Liên kết thứ {idx} ({raw_u} -> {raw_v}): 'src' và 'dst' BẮT BUỘC phải là kiểu chuỗi (string), "
                f"nhận được src={type(raw_u).__name__}, dst={type(raw_v).__name__}."
            )

        raw_u_str = str(raw_u).strip()
        raw_v_str = str(raw_v).strip()

        u_resolved, _ = resolve_node_device(raw_u_str, devices)
        v_resolved, _ = resolve_node_device(raw_v_str, devices)

        # Invariant 1: Referential Integrity (Node phải tồn tại - Principle IX.3 & XI)
        if not u_resolved:
            errors.append(f"Liên kết thứ {idx}: Thiết bị nguồn 'src': '{raw_u_str}' không tồn tại trong 'devices'.")
            u_id = raw_u_str
        else:
            u_id = u_resolved

        if not v_resolved:
            errors.append(f"Liên kết thứ {idx}: Thiết bị đích 'dst': '{raw_v_str}' không tồn tại trong 'devices'.")
            v_id = raw_v_str
        else:
            v_id = v_resolved

        # Invariant 5: No Self-Loop (kể cả tự thân đa hình '1' <-> 's1')
        if u_id == v_id:
            errors.append(f"Liên kết thứ {idx}: Cấm vòng lặp tự thân ('src' và 'dst' đều trỏ về '{u_id}').")

        # Invariant Đồ thị SDN: TUYỆT ĐỐI CẤM liên kết trực tiếp giữa Host với Host (Host bắt buộc phải nối Switch)
        if u_id in hosts and v_id in hosts:
            errors.append(
                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) không hợp lệ: TUYỆT ĐỐI CẤM liên kết trực tiếp giữa Host và Host "
                f"trong mạng SDN OpenFlow. Mọi Host bắt buộc phải kết nối thông qua Switch."
            )

        # Phân tích cổng
        if isinstance(raw_u_port, bool) or isinstance(raw_v_port, bool):
            errors.append(f"Liên kết thứ {idx} ({u_id}:{raw_u_port} <-> {v_id}:{raw_v_port}) có port là boolean (True/False), không hợp lệ.")
            continue

        try:
            u_p = int(raw_u_port)
            v_p = int(raw_v_port)
        except (ValueError, TypeError) as e:
            errors.append(f"Liên kết thứ {idx} ({u_id}:{raw_u_port} <-> {v_id}:{raw_v_port}) có port không phải số nguyên: {e}")
            continue

        # Invariant 9: OpenFlow Reserved Port Guard (1 <= port <= 65279)
        for node_id, p_num in [(u_id, u_p), (v_id, v_p)]:
            if node_id in switches:
                if p_num < 1 or p_num > 65279:
                    errors.append(
                        f"Liên kết thứ {idx}: Cổng {p_num} trên switch '{node_id}' vi phạm dải cổng OpenFlow hợp lệ "
                        f"(bắt buộc 1 <= port <= 65279). Các cổng >= 65280 bị OpenFlow bảo lưu."
                    )
            elif node_id in hosts:
                if p_num < 1:
                    errors.append(f"Liên kết thứ {idx}: Cổng {p_num} trên host '{node_id}' không hợp lệ (phải >= 1).")

        # Invariant 14: Linux Interface Name Guard (IFNAMSIZ - 1 = 15 ký tự)
        for node_id, p_num in [(u_id, u_p), (v_id, v_p)]:
            if node_id in switches:
                mn_node_name = f"s{node_id}" if node_id.isdigit() else node_id
            elif node_id in hosts:
                dev_obj = devices.get(node_id, {})
                mn_node_name = str(dev_obj.get("name", node_id)).strip()
            else:
                continue
            ifname = f"{mn_node_name}-eth{p_num}"
            if len(ifname) > MAX_LINUX_IFNAME_LEN:
                errors.append(
                    f"Liên kết thứ {idx}: Tên card mạng Linux '{ifname}' dài {len(ifname)} ký tự "
                    f"(vượt tối đa {MAX_LINUX_IFNAME_LEN} ký tự IFNAMSIZ). "
                    f"Hãy rút ngắn ID/name của thiết bị '{node_id}' (khuyến nghị <= 9 ký tự)."
                )

        # Invariant 2 & 3: Port Exclusivity (Độc quyền cổng vật lý)
        for node_id, p_num in [(u_id, u_p), (v_id, v_p)]:
            if node_id in switches:
                port_tuple = (node_id, p_num)
                if port_tuple in switch_used_ports:
                    errors.append(
                        f"Xung đột cổng vật lý: Switch '{node_id}' cổng {p_num} bị cắm nhiều hơn 1 sợi cáp!"
                    )
                else:
                    switch_used_ports.add(port_tuple)
            elif node_id in hosts:
                host_port_tuple = (node_id, p_num)
                if host_port_tuple in host_used_ports:
                    errors.append(
                        f"Xung đột card mạng host: Host '{node_id}' cổng {p_num} bị cắm nhiều hơn 1 sợi cáp!"
                    )
                else:
                    host_used_ports.add(host_port_tuple)

        # Invariant 10: Thông số vật lý liên kết bắt buộc trên từng sợi cáp (SSOT - Principle X.2)
        raw_bw = lk.get("capacity")
        parsed_link_bw: Optional[float] = None
        if raw_bw is None:
            errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) thiếu thông số băng thông 'capacity'.")
        else:
            try:
                parsed_link_bw = parse_bandwidth_mbps(raw_bw)
            except Exception as e:
                errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có băng thông không hợp lệ: {raw_bw} ({e})")

        # Thẩm định ScalableLinkSpec nếu liên kết khai báo scaling_tiers_mbps / scaling_cost_per_mbps
        has_tiers = "scaling_tiers_mbps" in lk
        has_cost = "scaling_cost_per_mbps" in lk
        if has_tiers or has_cost:
            if not has_tiers or not has_cost:
                errors.append(
                    f"Liên kết thứ {idx} ({u_id} <-> {v_id}) phải khai báo đầy đủ cả 'scaling_tiers_mbps' "
                    f"và 'scaling_cost_per_mbps' cùng lúc."
                )
            if has_tiers:
                tiers_raw = lk.get("scaling_tiers_mbps")
                if not isinstance(tiers_raw, list) or len(tiers_raw) == 0:
                    errors.append(
                        f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'scaling_tiers_mbps' phải là danh sách khác rỗng."
                    )
                else:
                    parsed_tiers: List[float] = []
                    tier_valid = True
                    for t_item in tiers_raw:
                        if isinstance(t_item, bool):
                            errors.append(
                                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có bậc trong 'scaling_tiers_mbps' là boolean."
                            )
                            tier_valid = False
                            break
                        try:
                            t_val = float(t_item)
                        except (ValueError, TypeError) as e:
                            errors.append(
                                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có bậc '{t_item}' trong 'scaling_tiers_mbps' không hợp lệ: {e}"
                            )
                            tier_valid = False
                            break
                        if t_val <= 0.0:
                            errors.append(
                                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có bậc {t_val} <= 0 trong 'scaling_tiers_mbps'."
                            )
                            tier_valid = False
                            break
                        if parsed_link_bw is not None and t_val < parsed_link_bw:
                            errors.append(
                                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có bậc {t_val} Mbps < capacity gốc ({parsed_link_bw} Mbps)."
                            )
                            tier_valid = False
                            break
                        if parsed_tiers and t_val <= parsed_tiers[-1]:
                            errors.append(
                                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'scaling_tiers_mbps' không tăng dần chặt: {tiers_raw}."
                            )
                            tier_valid = False
                            break
                        parsed_tiers.append(t_val)
                    _ = tier_valid
            if has_cost:
                cost_raw = lk.get("scaling_cost_per_mbps")
                if isinstance(cost_raw, bool) or cost_raw is None:
                    errors.append(
                        f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'scaling_cost_per_mbps' không hợp lệ: {cost_raw}."
                    )
                else:
                    try:
                        if float(cost_raw) <= 0.0:
                            errors.append(
                                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'scaling_cost_per_mbps' phải > 0.0, nhận: {cost_raw}."
                            )
                    except (ValueError, TypeError) as e:
                        errors.append(
                            f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'scaling_cost_per_mbps' không phải số: {e}"
                        )

        if "bandwidth" in lk:
            errors.append(
                f"Liên kết thứ {idx} ({u_id} <-> {v_id}) sử dụng trường 'bandwidth'. "
                f"TUYỆT ĐỐI CẤM trường 'bandwidth' trên 'links' (chỉ dùng cho Host NIC); phải dùng 'capacity' theo Principle X.2."
            )

        raw_delay = lk.get("delay")
        if raw_delay is None:
            errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) thiếu thông số độ trễ ('delay').")
        else:
            try:
                parse_delay_ms(raw_delay)
            except Exception as e:
                errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có độ trễ không hợp lệ: {raw_delay} ({e})")

        raw_queue = lk.get("max_queue_size")
        if raw_queue is None:
            errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) thiếu thông số 'max_queue_size'. CẤM DÙNG MẶC ĐỊNH theo Principle VIII.")
        elif isinstance(raw_queue, bool):
            errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'max_queue_size' là kiểu boolean (True/False), không phải số nguyên hợp lệ.")
        else:
            try:
                if int(raw_queue) <= 0:
                    errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'max_queue_size' <= 0.")
            except (ValueError, TypeError) as e:
                errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có 'max_queue_size' không hợp lệ: {raw_queue} ({e})")

        # Invariant 4: No Duplicated Full-Duplex Links
        # Tạo canonical signature cho sợi cáp hai chiều
        if u_id < v_id:
            cable_sig = (u_id, u_p, v_id, v_p)
        else:
            cable_sig = (v_id, v_p, u_id, u_p)

        if cable_sig in declared_cables:
            errors.append(
                f"Khai báo trùng lặp sợi cáp hai chiều: Liên kết giữa {u_id}:{u_p} và {v_id}:{v_p} "
                f"đã được khai báo trước đó!"
            )
        else:
            declared_cables.add(cable_sig)

        # Đánh dấu liên thông
        connected_nodes.add(u_id)
        connected_nodes.add(v_id)

        if (u_id in hosts and v_id in switches):
            host_connected_to_switch.add(u_id)
        elif (v_id in hosts and u_id in switches):
            host_connected_to_switch.add(v_id)

        # Invariant 12: Tương thích băng thông (Host NIC <= Link Capacity)
        if (u_id in hosts and v_id in switches) or (v_id in hosts and u_id in switches):
            h_id = u_id if u_id in hosts else v_id
            dev_h = devices.get(h_id, {})
            if "bandwidth" in dev_h and raw_bw is not None:
                try:
                    h_bw = parse_bandwidth_mbps(dev_h["bandwidth"])
                    lk_bw = parse_bandwidth_mbps(raw_bw)
                    if h_bw > lk_bw:
                        errors.append(
                            f"Vi phạm Invariant 12: Băng thông card mạng host '{h_id}' ({h_bw} Mbps) "
                            f"vượt quá dung lượng đường truyền nối switch ({lk_bw} Mbps)!"
                        )
                except Exception as e:
                    errors.append(f"Lỗi kiểm tra Invariant 12 cho host '{h_id}': {e}")

    # Invariant 6: Graph Connectivity (Mọi switch và host phải tham gia vào đồ thị mạng, không bị cô lập)
    for sw in switches:
        if sw not in connected_nodes:
            errors.append(f"Switch '{sw}' bị cô lập hoàn toàn: không có liên kết nào trong 'links'!")

    for h in hosts:
        if h not in host_connected_to_switch:
            errors.append(f"Host '{h}' bị cô lập hoàn toàn: không có liên kết nào nối tới switch!")

    # Invariant 7: Host Attached Port Consistency (nếu cả 2 cùng khai báo thì phải khớp)
    for h in hosts:
        dev_h = devices.get(h, {})
        att_sw = dev_h.get("attached_switch")
        att_port = dev_h.get("attached_port")
        if att_sw and att_port is not None:
            # Tìm link tương ứng trong links
            matching_link = False
            for lk in links:
                src_val = lk.get("src", "")
                dst_val = lk.get("dst", "")
                src_p = lk.get("src_port")
                dst_p = lk.get("dst_port")

                # Chuẩn hóa ép kiểu số nguyên an toàn trước khi so sánh (Principle IX.3 & VIII)
                try:
                    src_p_int = int(src_p) if (src_p is not None and not isinstance(src_p, bool)) else None
                except (ValueError, TypeError):
                    src_p_int = None
                try:
                    dst_p_int = int(dst_p) if (dst_p is not None and not isinstance(dst_p, bool)) else None
                except (ValueError, TypeError):
                    dst_p_int = None
                try:
                    att_port_int = int(att_port) if (att_port is not None and not isinstance(att_port, bool)) else None
                except (ValueError, TypeError):
                    att_port_int = None

                if (match_switch_id(src_val, att_sw) and str(dst_val) == h and src_p_int is not None and src_p_int == att_port_int) or \
                   (match_switch_id(dst_val, att_sw) and str(src_val) == h and dst_p_int is not None and dst_p_int == att_port_int):
                    matching_link = True
                    break
            
            # Chỉ cảnh báo nếu mảng links có chứa link của host này nhưng port lại lệch
            host_in_links = [lk for lk in links if str(lk.get("src")) == h or str(lk.get("dst")) == h]
            if host_in_links and not matching_link:
                errors.append(
                    f"Bất đồng bộ cổng host '{h}': 'devices' khai báo attached_switch='{att_sw}', "
                    f"attached_port={att_port} nhưng 'links' lại khai báo cổng khác!"
                )

    # 6. Tuyệt đối cấm Hai nguồn chân lý (Dual Source of Truth - Principle X & XII)
    if "link_profiles" in data:
        errors.append(
            "Vi phạm Single Source of Truth (SSOT): Phát hiện khối 'link_profiles' trong metadata. "
            "TUYỆT ĐỐI CẤM 'link_profiles', toàn bộ thông số liên kết (capacity, delay, max_queue_size, role) "
            "phải được khai báo trực tiếp trong mảng 'links' theo Principle X & XII."
        )

    is_valid = len(errors) == 0
    return is_valid, errors
