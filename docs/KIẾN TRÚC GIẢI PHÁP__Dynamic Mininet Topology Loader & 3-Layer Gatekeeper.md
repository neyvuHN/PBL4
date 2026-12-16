# Kiến Trúc Giải Pháp: Dynamic Mininet Topology Loader & 3-Layer Gatekeeper

> **Tài liệu lưu trữ thiết kế hệ thống (Architectural Blueprint)**  
> **Mục tiêu:** Chuyển đổi mô hình định nghĩa mạng Mininet sang chuẩn Infrastructure as Code (IaC), biến `topology_metadata.json` thành Nguồn Chân Lý Duy Nhất (Single Source of Truth - SSOT), và thiết lập hàng rào phòng thủ 3 lớp đảm bảo an toàn tuyệt đối trước mọi tác động/input từ bên ngoài.

---

## 1. Bối Cảnh & Vấn Đề Cần Giải Quyết

### 1.1. Hiện trạng kiến trúc cũ (2 nguồn chân lý song song - Duplication Anti-Pattern)
* **File 1 (`network/topo_v1.py`)**: Script thực thi Mininet, hardcode thủ công từng switch, host và link bằng Python API (`addSwitch`, `addHost`, `addLink`).
* **File 2 (`backend_ai/config/topology_metadata.json`)**: File JSON chứa toàn bộ thông tin sơ đồ mạng cung cấp cho Frontend UI, Backend API, Ryu Controller và AI Policy Engine.

### 1.2. Hậu quả của kiến trúc cũ
1. **Lệch pha nhận thức (Reality vs. Model Desynchronization)**: Khi sửa đổi băng thông/độ trễ trên một file mà quên file còn lại, AI Policy Engine sẽ tính sai độ chiếm dụng (% utilization), dẫn đến không nhận biết được mạng nghẽn hoặc chuyển tuyến sớm gây rung lắc mạng (Route Flapping).
2. **Vi phạm Principle X (Single Source of Truth) & Principle XI (Zero-Code-Modification)**: Muốn thử nghiệm một topology mới (Spine-Leaf, Mesh, Ring), kỹ sư buộc phải code lại file Python Mininet thay vì chỉ nạp file dữ liệu.
3. **Bẫy so khớp từ khóa (String Heuristics Trap)**: Đoạn mã kiểm tra `if dev.get("type") in ("switch", "core", "wan")` sẽ bỏ sót hoàn toàn các thiết bị có `type: "firewall"` (`s3`), `type: "load_balancer"` (`s5`), hoặc `type: "cloud"` (`h_cloud`).

---

## 2. Thiết Kế Giải Pháp Tổng Thể

Hệ thống được tái cấu trúc thành mô hình **Declarative Network Infrastructure**:

```
+-----------------------------------------------------------------------------------+
|               NGUỒN CHÂN LÝ DUY NHẤT (SINGLE SOURCE OF TRUTH)                     |
|                   backend_ai/config/topology_metadata.json                         |
|               (Định nghĩa toàn bộ Devices, Links, Profiles, Zones)                |
+-----------------------------------------------------------------------------------+
                                          │
                  ┌───────────────────────┴───────────────────────┐
                  ▼                                               ▼
+-----------------------------------+           +-----------------------------------+
|     TẦNG CONTROL & AI PLANE       |           |        TẦNG DATA PLANE            |
| - Frontend Dashboard (Next.js)    |           | - Mininet Runner (topo_v1.py)     |
| - Backend REST API (FastAPI)      |           | - Kernel Traffic Control (tc)     |
| - AI Policy & Steering Engine     |           | - Open vSwitch Datapaths          |
| - Ryu Controller Telemetry        |           |                                   |
| (Đọc trực tiếp JSON để tính toán) |           | (Tự động nạp động 100% từ JSON)   |
+-----------------------------------+           +-----------------------------------+
```

---

## 3. Kiến Trúc Phòng Thủ 3 Lớp (The 3-Layer Defense Gatekeeper)

Vì `topology_metadata.json` là tệp đầu vào có thể bị chỉnh sửa bởi con người, REST API hoặc kịch bản thử nghiệm bên ngoài, hệ thống áp dụng nguyên tắc: **"Never Trust User Input — Validate Early, Fail-Fast at the Gate"**.

```
[ Input: File topology_metadata.json ]
                    │
                    ▼
     ┌─────────────────────────────┐
     │   LỚP 1: JSON SCHEMA        │ ── IDE IntelliSense & gạch chân đỏ khi gõ
     └─────────────────────────────┘
                    │ (Hợp lệ cú pháp)
                    ▼
     ┌─────────────────────────────┐
     │   LỚP 2: GRAPH VALIDATOR    │ ── Kiểm tra Logic Đồ thị (Trùng port, link ma)
     └─────────────────────────────┘
                    │ (Hợp lệ đồ thị)
                    ▼
     ┌─────────────────────────────┐
     │   LỚP 3: RUNTIME GATEKEEPER │ ── Chặn Mininet & Backend chạy nếu có lỗi
     └─────────────────────────────┘
                    │
                    ▼ (AN TOÀN 100%)
     [ Khởi chạy Mạng & Controller ]
```

### 3.1. Lớp 1: Khống Chế Tại Thời Điểm Soạn Thảo (JSON Schema)
* **File đặc tả:** `backend_ai/config/topology_metadata.schema.json`.
* Tích hợp trực tiếp vào đầu file JSON:
  ```json
  {
    "$schema": "./topology_metadata.schema.json",
    "version": "1.0.0"
  }
  ```
* **Chức năng:**
  * IDE (VS Code, Antigravity) tự động kiểm tra định dạng và cảnh báo lỗi cú pháp ngay khi người dùng gõ phím.
  * Tự động gợi ý các trường bắt buộc (`dpid`, `ip`, `mac`, `src_port`, `dst_port`).

### 3.2. Lớp 2: Trình Thẩm Định Tính Toàn Vẹn Đồ Thị (`topology_validator.py`)
Schema JSON chỉ kiểm tra được kiểu dữ liệu, không thể kiểm tra tính logic của đồ thị mạng. Do đó, một module Python độc lập được thiết lập tại `backend_ai/utils/topology_validator.py` để quét qua các ràng buộc logic:
1. **Kiểm tra tính độc nhất (Uniqueness)**: Đảm bảo không trùng DPID giữa các switch, không trùng IP/MAC giữa các host.
2. **Kiểm tra tham chiếu (Referential Integrity)**: `src` và `dst` trong mọi liên kết bắt buộc phải tồn tại trong danh sách `devices`.
3. **Kiểm tra độc quyền cổng vật lý (Port Exclusivity)**: Trên một switch, mỗi cổng chỉ được cắm duy nhất 1 liên kết vật lý (tránh lỗi cắm 2 dây cáp vào cùng 1 cổng).
4. **Kiểm tra liên thông (Graph Connectivity)**: Đảm bảo không có switch hoặc host nào bị cô lập lơ lửng ngoài mạng.
5. **Kiểm tra vòng lặp tự thân (No Self-Loop)**: `src != dst`.

### 3.3. Lớp 3: Cổng Chặn Thực Thi Độc Lập (Runtime Gatekeeper)
* **Tại Mininet (`network/topo_v1.py`)**: Trước khi khởi tạo mạng, Mininet tự động gọi `validate_topology_metadata()`. Nếu phát hiện bất kỳ lỗi nào, script sẽ in thông báo lỗi chi tiết ra console và thoát ngay lập tức (`sys.exit(1)`). Tuyệt đối không khởi động dở dang làm rác kernel Linux và Open vSwitch.
* **Tại Backend API (FastAPI)**: Khi người dùng tải lên sơ đồ mạng mới qua REST API (`POST /api/topology/upload`), validator sẽ thẩm định trước. Nếu vi phạm, trả về mã `HTTP 422 Unprocessable Entity` kèm danh sách lỗi chính xác.

---

## 4. Thiết Kế Trình Nạp Động Mininet (`PBL4DynamicTopo`)

File `network/topo_v1.py` được tối giản hóa từ 280 dòng code hardcode xuống còn ~60 dòng code nạp tự động, dựa trên nguyên tắc **Capability-Based Duck Typing**:

```python
import sys
import json
from mininet.topo import Topo

class PBL4DynamicTopo(Topo):
    """Trình nạp mạng Mininet tự động từ topology_metadata.json (Zero Hardcoding)."""

    def build(self, metadata_path="backend_ai/config/topology_metadata.json"):
        # 1. Gọi Runtime Gatekeeper thẩm định file JSON
        from backend_ai.utils.topology_validator import validate_topology_metadata
        is_valid, errors = validate_topology_metadata(metadata_path)
        if not is_valid:
            sys.stderr.write("\n❌ [MININET ABORT] Metadata không hợp lệ:\n")
            for err in errors:
                sys.stderr.write(f"  - {err}\n")
            sys.exit(1)

        with open(metadata_path, "r", encoding="utf-8") as f:
            meta = json.load(f)

        node_map = {}

        # 2. Dựng thiết bị dựa trên NĂNG LỰC KỸ THUẬT (Không so khớp chuỗi type/role)
        for dev_id, dev in meta.get("devices", {}).items():
            if "dpid" in dev:
                # Có dpid -> 100% là Switch OpenFlow (bất kể role là gì)
                sw_name = f"s{dev_id}"
                node_map[str(dev_id)] = self.addSwitch(sw_name, dpid=str(dev["dpid"]).lower())
            elif "ip" in dev and "mac" in dev:
                # Có ip và mac -> 100% là Endpoint Host
                # IP bắt buộc đã có tiền tố CIDR chuẩn từ metadata (e.g. "10.0.1.10/24")
                # Tuyệt đối không tự động đệm "/8" (Principle VIII - Zero Silent Fallbacks)
                h_name = dev.get("name", str(dev_id))
                node_map[str(dev_id)] = self.addHost(h_name, ip=str(dev["ip"]), mac=str(dev["mac"]).lower())
            else:
                raise KeyError(f"Thiết bị '{dev_id}' thiếu cả 'dpid' lẫn 'ip/mac'!")

        # 3. Dựng liên kết với KHÓA CỔNG CHÍNH XÁC và THÔNG SỐ VẬT LÝ TCLINK
        link_profiles = meta.get("link_profiles", {})
        for lk in meta.get("links", []):
            u_id, v_id = str(lk["src"]), str(lk["dst"])
            u_port, v_port = int(lk["src_port"]), int(lk["dst_port"])

            pair_key = f"{min(u_id, v_id)}-{max(u_id, v_id)}"
            port_key = f"{u_id}:{u_port}-{v_id}:{v_port}"
            prof = link_profiles.get(port_key) or link_profiles.get(pair_key, {})

            bw_val = self._parse_bw(prof.get("bandwidth", lk.get("capacity", 100)))
            delay_val = str(prof.get("delay", lk.get("delay", "1ms")))
            q_limit = int(prof.get("max_queue_size", lk.get("max_queue_size", 100)))

            # Khóa cứng số cổng trong Mininet để đồng bộ tuyệt đối với OpenFlow Flow Rules
            self.addLink(
                node_map[u_id], node_map[v_id],
                port1=u_port, port2=v_port,
                bw=bw_val, delay=delay_val,
                max_queue_size=q_limit
            )

    @staticmethod
    def _parse_bw(val):
        if isinstance(val, (int, float)):
            return float(val)
        clean = str(val).upper().replace("MBPS", "").replace("M", "").replace("G", "000").strip()
        return float(clean)
```

---

## 5. Lợi Ích Đạt Được & Lộ Trình Triển Khai

1. **Thống nhất Nguồn Chân Lý (Principle X)**: Chỉ duy nhất 1 file cấu hình, xóa bỏ hoàn toàn nguy cơ lệch pha tham số.
2. **Khả năng Mở rộng Tuyệt đối (Principle XI)**: Mininet trở thành Universal Runner, hỗ trợ kiểm thử bất kỳ topology nào chỉ bằng cách trỏ tới file JSON tương ứng.
3. **An toàn Vận hành (Fail-Fast)**: Bắt gọn mọi lỗi nhập liệu, trùng cổng, sai định dạng DPID trước khi hệ thống bắt đầu chạy.
