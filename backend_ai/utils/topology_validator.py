"""
Topology Metadata Validator & Runtime Gatekeeper (Principle VIII, X, XI)
Thực thi kiểm tra tính hợp lệ và bảo mật của topology_metadata.json theo 13 định luật đồ thị.
Ngăn chặn toàn bộ mã giả lập, giá trị mặc định ngầm định (Silent Fallback), và lỗi xung đột cấu hình.
"""

import json
import os
import re
from typing import Dict, List, Tuple, Any, Union


# Biểu thức chính quy cho các định dạng chuẩn
DPID_REGEX = re.compile(r"^[0-9a-f]{16}$")
MAC_REGEX = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
CIDR_IP_REGEX = re.compile(r"^(\d{1,3}\.){3}\d{1,3}/(8|16|24|28|30|32)$")
IPV4_REGEX = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")
HEX_COLOR_REGEX = re.compile(r"^#[0-9a-fA-F]{6}$")
BW_REGEX = re.compile(r"^[0-9]+(\.[0-9]+)?\s*(M|G|Mbps|Gbps)?$", re.IGNORECASE)
DELAY_REGEX = re.compile(r"^[0-9]+(\.[0-9]+)?\s*(ms|s)?$", re.IGNORECASE)


def parse_bandwidth_mbps(val: Union[str, int, float]) -> float:
    """
    Quy đổi các biểu diễn băng thông ('100M', '1G', '10Mbps', 100) về đơn vị chuẩn Mbps (float).
    Fail-fast nếu chuỗi không hợp lệ.
    """
    if isinstance(val, (int, float)):
        if val <= 0:
            raise ValueError(f"Băng thông phải lớn hơn 0, nhận được: {val}")
        return float(val)
    
    val_str = str(val).strip().upper()
    if not val_str:
        raise ValueError("Giá trị băng thông rỗng")
    
    if val_str.endswith("GBPS") or val_str.endswith("G"):
        num_part = val_str.replace("GBPS", "").replace("G", "").strip()
        return float(num_part) * 1000.0
    elif val_str.endswith("MBPS") or val_str.endswith("M"):
        num_part = val_str.replace("MBPS", "").replace("M", "").strip()
        return float(num_part)
    else:
        # Số thuần túy ở dạng chuỗi
        return float(val_str)


def parse_delay_ms(val: Union[str, int, float]) -> str:
    """
    Quy đổi các biểu diễn độ trễ ('1ms', '20ms', '0.5s', 1) về định dạng chuỗi chuẩn cho Mininet (ví dụ '1ms').
    Fail-fast nếu chuỗi không hợp lệ.
    """
    if isinstance(val, (int, float)):
        if val < 0:
            raise ValueError(f"Độ trễ không thể là số âm, nhận được: {val}")
        return f"{val}ms"
    
    val_str = str(val).strip().lower()
    if not val_str:
        raise ValueError("Giá trị độ trễ rỗng")
    
    if val_str.endswith("ms"):
        num = float(val_str.replace("ms", "").strip())
        if num < 0:
            raise ValueError(f"Độ trễ không thể âm: {val_str}")
        return f"{int(num) if num.is_integer() else num}ms"
    elif val_str.endswith("s"):
        num = float(val_str[:-1].strip()) * 1000.0
        if num < 0:
            raise ValueError(f"Độ trễ không thể âm: {val_str}")
        return f"{int(num) if num.is_integer() else num}ms"
    else:
        num = float(val_str)
        if num < 0:
            raise ValueError(f"Độ trễ không thể âm: {val_str}")
        return f"{int(num) if num.is_integer() else num}ms"


def validate_topology_metadata(metadata_input: Union[str, Dict[str, Any]]) -> Tuple[bool, List[str]]:
    """
    Thẩm định toàn diện tệp hoặc từ điển topology_metadata.json theo 13 định luật đồ thị.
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

    # 2. Kiểm tra các khối gốc bắt buộc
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

    # 3. Thẩm định Policy Thresholds (nếu có)
    if policy_thresholds:
        cong = policy_thresholds.get("congestion_ratio")
        rest = policy_thresholds.get("restore_ratio")
        if cong is not None and rest is not None:
            try:
                cong_f, rest_f = float(cong), float(rest)
                if not (0.0 < rest_f < cong_f <= 1.0):
                    errors.append(
                        f"Ràng buộc ngưỡng AI vi phạm: 0.0 < restore_ratio ({rest_f}) < congestion_ratio ({cong_f}) <= 1.0"
                    )
            except (ValueError, TypeError) as e:
                errors.append(f"Giá trị policy_thresholds không phải số hợp lệ: {e}")

    # 3.1 Thẩm định Khối Zones bắt buộc (Mục 2.5)
    if zones:
        if not isinstance(zones, dict):
            errors.append("Khối 'zones' phải là một dictionary.")
        else:
            for z_key, z_val in zones.items():
                if not isinstance(z_val, dict):
                    errors.append(f"Zone '{z_key}' phải là một dictionary.")
                    continue
                for req_f in ["display_name", "order", "color_theme", "color_hex"]:
                    if req_f not in z_val:
                        errors.append(f"Zone '{z_key}' thiếu trường bắt buộc '{req_f}'.")
                if "order" in z_val and not isinstance(z_val["order"], int):
                    errors.append(f"Zone '{z_key}' có 'order' không phải số nguyên.")
                if "color_hex" in z_val and not HEX_COLOR_REGEX.match(str(z_val["color_hex"])):
                    errors.append(f"Zone '{z_key}' có 'color_hex' không đúng định dạng hex 6 ký tự (#RRGGBB): '{z_val.get('color_hex')}'.")

    # 4. Thẩm định Từng Thiết Bị (Devices)
    dpid_set = set()
    ip_set = set()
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
            for req_ui in ["label", "sublabel", "type", "zone"]:
                if req_ui not in dev_v or not isinstance(dev_v[req_ui], str) or not dev_v[req_ui].strip():
                    errors.append(f"Switch '{dev_id}' thiếu hoặc có thuộc tính UI bắt buộc '{req_ui}' không hợp lệ (cấm để trống).")

            if "zone" in dev_v and isinstance(dev_v["zone"], str) and zones and dev_v["zone"] not in zones:
                errors.append(f"Switch '{dev_id}' khai báo zone '{dev_v['zone']}' không tồn tại trong khối 'zones'.")

            if "tier" not in dev_v:
                errors.append(f"Switch '{dev_id}' thiếu trường bắt buộc 'tier'.")
            elif not isinstance(dev_v["tier"], int) or dev_v["tier"] < 1:
                errors.append(f"Switch '{dev_id}' có 'tier' không phải số nguyên >= 1: {dev_v['tier']}.")

            if "is_critical" not in dev_v:
                errors.append(f"Switch '{dev_id}' thiếu trường bắt buộc 'is_critical'.")
            elif not isinstance(dev_v["is_critical"], bool):
                errors.append(f"Switch '{dev_id}' có 'is_critical' không phải kiểu boolean (True/False).")

            if "gateway_ip" in dev_v:
                gw_str = str(dev_v["gateway_ip"]).strip().split("/")[0]
                if not IPV4_REGEX.match(gw_str):
                    errors.append(f"Switch '{dev_id}' có 'gateway_ip' không hợp lệ: '{dev_v['gateway_ip']}'.")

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

            # Ràng buộc CIDR: BẮT BUỘC có subnet mask /
            if "/" not in raw_ip or not CIDR_IP_REGEX.match(raw_ip):
                errors.append(
                    f"Host '{dev_id}' có IP '{raw_ip}' không hợp lệ. "
                    f"BẮT BUỘC phải khai báo rõ tiền tố Subnet CIDR (ví dụ: '10.0.1.10/24'). Cấm IP trần không có mặt nạ mạng."
                )
            elif raw_ip in ip_set:
                errors.append(f"Trùng lặp địa chỉ IP giữa các host: '{raw_ip}' trên host '{dev_id}' đã tồn tại!")
            else:
                ip_set.add(raw_ip)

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
                att_sw_id = att_sw_str.lstrip("s")
                if att_sw_id not in devices and att_sw_str not in devices:
                    errors.append(f"Host '{dev_id}' có attached_switch '{att_sw_str}' không tồn tại trong devices.")

            if "attached_port" not in dev_v:
                errors.append(f"Host '{dev_id}' thiếu thuộc tính bắt buộc 'attached_port'.")
            elif not isinstance(dev_v["attached_port"], int) or dev_v["attached_port"] < 1:
                errors.append(f"Host '{dev_id}' có 'attached_port' không hợp lệ: {dev_v['attached_port']} (phải là số nguyên >= 1).")

            # Ràng buộc default_route trên Host
            if "default_route" in dev_v:
                def_route_str = str(dev_v["default_route"]).strip()
                if not IPV4_REGEX.match(def_route_str):
                    errors.append(f"Host '{dev_id}' có 'default_route' không hợp lệ: '{def_route_str}'.")

                # Kiểm tra khớp với gateway_ip của attached_switch
                att_sw_id = str(dev_v.get("attached_switch", "")).strip().lstrip("s")
                if att_sw_id in devices:
                    sw_gw = devices[att_sw_id].get("gateway_ip")
                    if sw_gw and str(sw_gw).strip().split("/")[0] != def_route_str:
                        errors.append(
                            f"Host '{dev_id}' khai báo default_route '{def_route_str}' không khớp với "
                            f"gateway_ip '{sw_gw}' của switch '{att_sw_id}'!"
                        )

            # Ràng buộc UI Completeness bắt buộc cho Host (Mục 1.2 & 2.2 quy ước)
            for req_ui in ["label", "sublabel", "type", "zone"]:
                if req_ui not in dev_v or not isinstance(dev_v[req_ui], str) or not dev_v[req_ui].strip():
                    errors.append(f"Host '{dev_id}' thiếu hoặc có thuộc tính UI bắt buộc '{req_ui}' không hợp lệ (cấm để trống).")

            if "zone" in dev_v and isinstance(dev_v["zone"], str) and zones and dev_v["zone"] not in zones:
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

        u_id = str(raw_u).strip()
        v_id = str(raw_v).strip()

        # Invariant 1: Referential Integrity (Node phải tồn tại)
        if u_id not in devices:
            errors.append(f"Liên kết thứ {idx}: Thiết bị nguồn 'src': '{u_id}' không tồn tại trong 'devices'.")
        if v_id not in devices:
            errors.append(f"Liên kết thứ {idx}: Thiết bị đích 'dst': '{v_id}' không tồn tại trong 'devices'.")

        # Invariant 5: No Self-Loop
        if u_id == v_id:
            errors.append(f"Liên kết thứ {idx}: Cấm vòng lặp tự thân ('src' và 'dst' đều là '{u_id}').")

        # Phân tích cổng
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

        # Invariant 10: Thông số vật lý liên kết bắt buộc trên từng sợi cáp (SSOT)
        raw_bw = lk.get("capacity") or lk.get("bandwidth")
        if raw_bw is None:
            errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) thiếu thông số băng thông ('capacity' hoặc 'bandwidth').")
        else:
            try:
                parse_bandwidth_mbps(raw_bw)
            except Exception as e:
                errors.append(f"Liên kết thứ {idx} ({u_id} <-> {v_id}) có băng thông không hợp lệ: {raw_bw} ({e})")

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

    # Invariant 6: Graph Connectivity (Mọi host phải nối tới ít nhất 1 switch)
    for h in hosts:
        # Nếu host có khai báo attached_switch trong devices thì cũng được tính
        dev_h = devices.get(h, {})
        att_sw = dev_h.get("attached_switch")
        if h not in host_connected_to_switch and not att_sw:
            errors.append(f"Host '{h}' bị cô lập hoàn toàn: không có liên kết nào nối tới switch!")

    # Invariant 7: Host Attached Port Consistency (nếu cả 2 cùng khai báo thì phải khớp)
    for h in hosts:
        dev_h = devices.get(h, {})
        att_sw = dev_h.get("attached_switch")
        att_port = dev_h.get("attached_port")
        if att_sw and att_port is not None:
            # Chuẩn hóa tên switch để so sánh
            att_sw_str = str(att_sw).strip().lstrip("s")
            # Tìm link tương ứng trong links
            matching_link = False
            for lk in links:
                src_str = str(lk.get("src", "")).strip().lstrip("s")
                dst_str = str(lk.get("dst", "")).strip().lstrip("s")
                src_p = lk.get("src_port")
                dst_p = lk.get("dst_port")

                if (src_str == att_sw_str and str(lk.get("dst")) == h and src_p == att_port) or \
                   (dst_str == att_sw_str and str(lk.get("src")) == h and dst_p == att_port):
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
