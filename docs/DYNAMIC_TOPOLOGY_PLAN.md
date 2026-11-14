# KẾ HOẠCH & THIẾT KẾ KIẾN TRÚC: CHUYỂN ĐỔI SANG TOPOLOGY ĐỘNG (DYNAMIC TOPOLOGY)

> **Dự án**: PBL4 – AI-based Network Traffic Monitoring and Dynamic Resource Orchestration  
> **Tác giả tài liệu**: Đội ngũ phát triển kiến trúc hệ thống  
> **Mục tiêu**: Xây dựng kiến trúc đồ thị mạng động hướng cấu hình (Config-driven Dynamic Topology), loại bỏ hoàn toàn việc hardcode vị trí thiết bị trong mã nguồn Frontend, đảm bảo hệ thống tự động nhận diện và thích ứng khi thay đổi file mô phỏng Mininet.

---

## 📑 MỤC LỤC
1. [Bối Cảnh & Phân Tích Vấn Đề (Problem Statement)](#1-bối-cảnh--phân-tích-vấn-đề-problem-statement)
2. [Phân Tích Nghiệp Vụ Từng Quyết Định Kiến Trúc (Architectural Decisions)](#2-phân-tích-nghiệp-vụ-từng-quyết-định-kiến-trúc-architectural-decisions)
3. [Thiết Kế Chi Tiết Metadata Schema (Metadata Specification)](#3-thiết-kế-chi-tiết-metadata-schema-metadata-specification)
4. [Ánh Xạ Dữ Liệu: Ryu Discovery ➔ Metadata ➔ UI Response](#4-ánh-xạ-dữ-liệu-ryu-discovery--metadata--ui-response)
5. [Thiết Kế API Contract (Backend REST API)](#5-thiết-kế-api-contract-backend-rest-api)
6. [Thuật Toán Bố Trí Bố Cục Tự Động Theo Phân Vùng (Zone-Constrained Layout Engine)](#6-thuật-toán-bố-trí-bố-cục-tự-động-theo-phân-vùng-zone-constrained-layout-engine)
7. [Kế Hoạch Triển Khai 4 Giai Đoạn (Implementation Roadmap)](#7-kế-hoạch-triển-khai-4-giai-đoạn-implementation-roadmap)
8. [Quản Trị Rủi Ro & Kịch Bản Dự Phòng (Risk & Mitigation)](#8-quản-trị-rủi-ro--kịch-bản-dự-phòng-risk--mitigation)

---

## 1. Bối Cảnh & Phân Tích Vấn Đề (Problem Statement)

### 1.1. Hiện trạng triển khai hiện tại
Trong phiên bản hiện tại, toàn bộ sơ đồ mạng trên giao diện hiển thị tại [frontend/src/components/TopologyCanvas.tsx](file:///d:/02_Coding_Workspaces/Learn/School/Semester%205/PBL4/frontend/src/components/TopologyCanvas.tsx) đang sử dụng 2 mảng cố định:
* Mảng `nodesV1`: Định nghĩa chết 17 switches, 17 hosts với tọa độ tĩnh `x`, `y` tỉ lệ phần trăm trên màn hình.
* Mảng `linksV1`: Định nghĩa chết danh sách các cặp kết nối.
* Luồng bẻ đường (Rerouting particles): Bị cố định chỉ chạy từ `s12` sang `s16` (Primary) hoặc `s17` (Backup).

### 1.2. Hạn chế cốt lõi
1. **Vi phạm nguyên tắc Single Source of Truth (SSOT)**: Khi thay đổi cấu hình mạng trong Mininet (ví dụ: thêm switch `s18`, ngắt link giữa `s7` và `s9`), người lập trình bắt buộc phải vào mã nguồn React để sửa tọa độ và thêm đường link. Nếu không sửa, UI sẽ hiển thị sai lệch hoàn toàn so với mạng thực tế đang chạy dưới Linux.
2. **Không phản ánh tính động (Live State) của mạng**: Nếu một đường link vật lý bị đứt hoặc một switch bị sập, UI không thể tự động gỡ bỏ hoặc đổi trạng thái link sang màu đỏ/đứt đoạn.
3. **Thiếu khả năng mở rộng (Scalability)**: Không thể áp dụng hệ thống này để giám sát một topo bất kỳ khác ngoài `topo_v1.py`.

---

## 2. Phân Tích Nghiệp Vụ Từng Quyết Định Kiến Trúc (Architectural Decisions)

Để xây dựng một hệ thống chuyên nghiệp đạt chuẩn thực tế, chúng ta không được triển khai một cách tự do hay chắp vá, mà cần tuân thủ các quyết định thiết kế sau:

### Quyết định 1: Mô hình 3 lớp phân tách trách nhiệm (3-Tier Separation of Concerns)
* **Tầng 1 - Discovery (Ryu Controller)**: Chỉ chịu trách nhiệm khám phá đồ thị kết nối vật lý thuần túy (Raw Network Graph) thông qua giao thức LLDP/BDDP và ARP Snoop. Ryu **không** quan tâm màn hình máy tính có độ phân giải bao nhiêu và **không** quan tâm switch thuộc phòng ban nào.
* **Tầng 2 - Semantic Aggregation & Telemetry (Backend FastAPI)**: Đóng vai trò cầu nối nghiệp vụ (Business Orchestrator). Tầng này nhận đồ thị thô từ Ryu, đối chiếu với cơ sở dữ liệu Metadata để gán nhãn, bổ sung chỉ số hiệu năng (Throughput, Loss, Latency từ `monitor.py`), và quyết định các luồng điều phối của AI.
* **Tầng 3 - Visualization & Auto-Layout (Frontend Next.js)**: Nhận payload JSON tổng hợp từ Backend và tự động tính toán vị trí hiển thị, vẽ đường bao phân vùng, render hạt lưu lượng chuyển động mà không cần lưu bất kỳ tọa độ tĩnh nào trong code UI.

> **Lý do**: Đảm bảo Controller giữ nguyên vai trò OpenFlow thuần túy, Backend tập trung xử lý dữ liệu và AI, Frontend tập trung vào trải nghiệm thị giác.

---

### Quyết định 2: Tách biệt "Khám Phá Vật Lý" và "Ngữ Nghĩa Nghiệp Vụ" (Config-driven Semantics)
* **Bản chất**: Ryu chỉ nhìn thấy số hex: `DPID: 0000000000000009` và `Port: 1`. Ryu không thể tự biết đây là `"DC SDN Switch 1"` đặt tại `"DATA CENTER"`.
* **Giải pháp**: Thiết kế một tệp Metadata độc lập (`config/topology_metadata.json`).
  * Tệp này đóng vai trò như một **Hệ thống Quản lý Tài sản (Asset Inventory Database)** trong doanh nghiệp.
  * Khi có thiết bị mới xuất hiện trên mạng, hệ thống sẽ tra cứu vào Metadata để lấy tên đẹp, icon, và vùng mạng.

---

### Quyết định 3: Nguyên tắc "Zero-Config Fallback & Active Warning" (Dung Lỗi Kết Hợp Cảnh Báo Chủ Động)
* **Kịch bản đặt ra**: Nếu một sinh viên hoặc kỹ sư mạng thêm một switch `s99` vào Mininet nhưng **quên** không khai báo trong tệp Metadata thì sao?
* **Quy tắc thiết kế kết hợp 2 tầng**:
  1. **Không làm gãy hệ thống (No Crash)**: Hệ thống vẫn duy trì hiển thị để không làm gián đoạn buổi demo hoặc phiên giám sát.
     * Backend tự động kích hoạt **Inference Rule** (Quy tắc suy luận tự động):
       * Tên hiển thị mặc định: `Switch-{dpid}` hoặc `Host-{mac}`.
       * Phân vùng mặc định: Gán vào vùng `UNASSIGNED` (Vùng chờ phân loại).
       * Phân loại thiết bị: Switch OpenFlow -> icon `switch` xám; Host -> icon `host`.
       * Đánh dấu cờ: `is_unconfigured: true`.
  2. **Cảnh báo & Nhắc nhở chủ động (Active Warning Notification)**:
     * **Tại Backend**:
       * In log cảnh báo màu vàng tại Terminal: `[WARN] Phát hiện thiết bị mới chưa định danh (DPID: {dpid}). Tự động fallback và yêu cầu bổ sung metadata.`
       * Trả về danh sách cảnh báo trong API payload: trường `warnings: ["Thiết bị s99 (DPID: 00...99) chưa được khai báo trong topology_metadata.json"]`.
     * **Tại Frontend (UI Web NOC)**:
       * Node đó trên sơ đồ sẽ có **viền nét đứt màu vàng hổ phách (amber dashed ring)** kèm biểu tượng cảnh báo ⚠️.
       * Khi di chuột (Hover Tooltip) vào node: Hiển thị dòng nhắc nhở: *"⚠️ Thiết bị chưa cấu hình Metadata. Hãy thêm vào backend_ai/config/topology_metadata.json để gán Zone và nhãn nghiệp vụ"*.
       * Đẩy một thông báo cảnh báo mức độ `WARNING` vào **Event Console** thời gian thực để kỹ sư NOC nhận biết ngay lập tức.
       * Header thanh công cụ hiển thị huy hiệu: `⚠️ 1 Thiết bị chưa cấu hình`.


---

### Quyết định 4: Bố cục tự động giới hạn theo phân vùng (Zone-Constrained Layout Engine)
* **Tại sao không dùng Pure Force-Directed Layout (như đồ thị D3 bay tự do)?**
  * Trong mạng viễn thông / doanh nghiệp, sơ đồ mạng bắt buộc phải có tính phân cấp (Hierarchical): Luồng truy cập đi từ *DMZ/Edge* qua *WAN* vào *Core* và kết thúc tại *Data Center*.
  * Nếu để đồ thị bay tự do hoàn toàn, các server sẽ bay lộn xộn sang cạnh switch Internet, gây mất tính logic nghiệp vụ khi thuyết trình và giám sát.
* **Giải pháp lựa chọn**: **Thuật toán Zone-Constrained Grid Layout**.
  * Trục ngang chia thành các cột Zone cố định theo luồng nghiệp vụ:
    `DMZ (0% - 25%)` ➔ `WAN (25% - 50%)` ➔ `CORE LAN (50% - 75%)` ➔ `DATA CENTER (75% - 100%)`.
  * Trong mỗi Zone, vị trí các node được tự động sắp xếp đối xứng dọc theo trục Y dựa trên số lượng node thực tế có mặt. Không cần hardcode bất kỳ số `x, y` cụ thể nào!

---

### Quyết định 5: Trực quan hóa luồng đa tuyến theo danh sách (Path Links Array)
* **Hiện tại**: `activePath = 'PRIMARY' | 'BACKUP'` (Chỉ 2 trạng thái nhị phân).
* **Mới**: Biểu diễn dạng **Active Flow Paths Array**:
  ```json
  "active_paths": [
    {
      "flow_id": "flow_site_a_to_dc",
      "source": "s12",
      "destination": "h_web1",
      "path_nodes": ["s12", "s16", "s7", "s9", "h_web1"],
      "status": "NORMAL",
      "color": "#3b82f6"
    }
  ]
  ```
  Frontend chỉ cần duyệt qua các liên kết trong `path_nodes` để phát sáng và kích hoạt hạt bay. Bất kỳ đường đi nào được AI chọn (kể cả có 5 hay 10 đường dự phòng), UI đều vẽ chính xác tuyến đường đó.

---

## 3. Thiết Kế Chi Tiết Metadata Schema (Metadata Specification)

Tệp cấu hình sẽ được lưu tại `backend_ai/config/topology_metadata.json`. Cấu trúc chuẩn hóa gồm 3 phần: `zones`, `devices`, và `link_profiles`.

### 3.1. Phân Vùng Mạng (`zones`)
Quy định danh sách và thứ tự các phân vùng logic trong hệ thống:

```json
{
  "zones": {
    "DMZ": {
      "display_name": "DMZ / Internet Edge",
      "order": 1,
      "color_theme": "blue",
      "description": "Vùng biên tiếp nhận lưu lượng từ người dùng Internet và Firewall"
    },
    "REMOTE_A": {
      "display_name": "Remote Branch Site A",
      "order": 2,
      "color_theme": "emerald",
      "description": "Chi nhánh A bao gồm máy trạm nhân viên và nguồn traffic spike"
    },
    "REMOTE_B": {
      "display_name": "Remote Branch Site B",
      "order": 2,
      "color_theme": "purple",
      "description": "Chi nhánh B phụ trách khối văn phòng phụ trợ"
    },
    "WAN": {
      "display_name": "SDN Multipath WAN",
      "order": 3,
      "color_theme": "amber",
      "description": "Hạ tầng truyền dẫn liên kết chi nhánh với trung tâm dữ liệu"
    },
    "MAIN_OFFICE": {
      "display_name": "Main Site Core LAN",
      "order": 4,
      "color_theme": "indigo",
      "description": "Mạng lõi trụ sở chính và các phòng ban HR, Sales, IT"
    },
    "DATA_CENTER": {
      "display_name": "Enterprise Data Center",
      "order": 5,
      "color_theme": "cyan",
      "description": "Khu vực máy chủ ứng dụng, ERP, Database nội bộ"
    },
    "UNASSIGNED": {
      "display_name": "Discovered / Unassigned Zone",
      "order": 6,
      "color_theme": "gray",
      "description": "Vùng đệm chứa các thiết bị mới tự động phát hiện chưa phân loại"
    }
  }
}
```

### 3.2. Từ Điển Thiết Bị (`devices`)
Ánh xạ định danh định danh kỹ thuật (DPID hoặc Host Name/MAC) thành thông tin nghiệp vụ:

| Tên trường (Field) | Kiểu dữ liệu | Bắt buộc | Mục đích nghiệp vụ | Giá trị mặc định nếu thiếu |
| :--- | :--- | :---: | :--- | :--- |
| `id` | `string` | **Có** | Khóa duy nhất (Key), trùng với DPID dạng số nguyên/chuỗi hoặc hostname host | Lấy từ ID khám phá của Ryu |
| `label` | `string` | **Có** | Tên hiển thị người dùng (Display Name) trên giao diện | `"Device " + id` |
| `sublabel` | `string` | Không | Mô tả chức năng kỹ thuật phụ (ví dụ: `20M / 20ms` hoặc `Public Web`) | `""` |
| `type` | `enum` | **Có** | `host` \| `switch` \| `core` \| `firewall` \| `lb` \| `server` \| `wan` | `switch` (nếu là switch), `host` (nếu là host) |
| `zone` | `string` | **Có** | Khóa ngoại trỏ đến danh sách `zones` bên trên để gom cụm hiển thị | `"UNASSIGNED"` |
| `ip` | `string` | Không | Địa chỉ IP cố định (dành cho host) | Lấy từ ARP Cache của Ryu |
| `mac` | `string` | Không | Địa chỉ MAC vật lý của card mạng | Lấy từ Ryu Discovery |
| `tier` | `integer` | Không | Bậc ưu tiên trong Zone (1: Ingress, 2: Access, 3: Distribution) | `1` |
| `is_critical` | `boolean` | Không | Đánh dấu thiết bị trọng yếu, cần cảnh báo đỏ khi đứt link | `false` |

**Ví dụ cấu hình mẫu cho một số thiết bị:**
```json
{
  "devices": {
    "1": {
      "label": "ISP / Internet GW",
      "sublabel": "Edge S1",
      "type": "switch",
      "zone": "DMZ",
      "tier": 1
    },
    "7": {
      "label": "Core SDN SW1",
      "sublabel": "Master Core",
      "type": "core",
      "zone": "MAIN_OFFICE",
      "tier": 3,
      "is_critical": true
    },
    "15": {
      "label": "WAN1 (Path A)",
      "sublabel": "20Mbps • 20ms",
      "type": "wan",
      "zone": "WAN",
      "tier": 2
    },
    "16": {
      "label": "WAN2 (Path B)",
      "sublabel": "50Mbps • 10ms",
      "type": "wan",
      "zone": "WAN",
      "tier": 2
    },
    "17": {
      "label": "WAN3 (Backup)",
      "sublabel": "10Mbps • 30ms",
      "type": "wan",
      "zone": "WAN",
      "tier": 2
    },
    "h_web1": {
      "label": "Web Server 1",
      "sublabel": "Public HTTP",
      "type": "server",
      "zone": "DATA_CENTER",
      "ip": "10.0.4.11",
      "mac": "00:00:00:00:04:11"
    }
  }
}
```

### 3.3. Hồ Sơ Đặc Tính Liên Kết (`link_profiles`)
Quy định thông số vật lý danh định (Nominal Capacity) để vẽ nhãn băng thông và so sánh quá tải:

```json
{
  "link_profiles": {
    "12-15": { "bandwidth": "20M", "delay": "20ms", "role": "WAN_PRIMARY_A" },
    "12-16": { "bandwidth": "50M", "delay": "10ms", "role": "WAN_PRIMARY_B" },
    "12-17": { "bandwidth": "10M", "delay": "30ms", "role": "WAN_BACKUP" },
    "default_access": { "bandwidth": "100M", "delay": "1ms", "role": "ACCESS" },
    "default_core": { "bandwidth": "1000M", "delay": "0.1ms", "role": "CORE" }
  }
}
```

---

## 4. Ánh Xạ Dữ Liệu: Ryu Discovery ➔ Metadata ➔ UI Response

Bảng dưới đây mô tả chính xác cách dữ liệu được hình thành từ 3 nguồn:

```
[1. Ryu LLDP/REST API]  +  [2. Metadata Config]  +  [3. Telemetry Monitor]
                           ↓
              [FastAPI Topology Aggregator]
                           ↓
             [Unified Graph JSON Payload]
```

| Trường trong UI Payload | Nguồn cung cấp (Source) | Cơ chế xử lý tại Backend |
| :--- | :--- | :--- |
| `id` | Ryu Controller (`/stats/switches`) | Chuẩn hóa DPID thành số nguyên chuỗi (ví dụ: `"7"` hoặc `"0000000000000007"`) |
| `label`, `sublabel` | Metadata (`devices[id]`) | Tra cứu theo `id`. Nếu không có -> Fallback về `"Switch " + id` |
| `type`, `zone` | Metadata (`devices[id]`) | Tra cứu theo `id`. Nếu không có -> Fallback về `"switch"`, `"UNASSIGNED"` |
| `status` (Online/Offline) | Ryu Controller | Nếu có trong mảng switch hoạt động -> `"online"`, ngược lại -> `"offline"` |
| `current_utilization` | Controller Monitor (`monitor.py`) | Tính toán delta byte/giây trên port nối với switch này |
| `links[i].source`, `target` | Ryu Controller (`/v1.0/topology/links`) | Cặp nguồn - đích phát hiện qua gói tin LLDP giữa các switch |
| `links[i].bandwidth_mbps` | Metadata kết hợp Ryu Telemetry | Lấy băng thông danh định từ `link_profiles`, đo lưu lượng thời gian thực |
| `active_paths` | AI Policy Engine (`routes.py`) | Danh sách đường dẫn hiện tại đang được bẻ luồng bởi OpenFlow `FLOW_MOD` |

---

## 5. Thiết Kế API Contract (Backend REST API)

Backend FastAPI sẽ cung cấp một Endpoint duy nhất chịu trách nhiệm cung cấp toàn bộ bức tranh đồ thị:

### Endpoint: `GET /api/network/topology`

#### Response Payload (JSON Chuẩn):
```json
{
  "timestamp": 1729987200.123,
  "is_live_connected": true,
  "zones": [
    { "id": "DMZ", "name": "DMZ / Internet Edge", "order": 1, "color": "blue" },
    { "id": "REMOTE_A", "name": "Remote Branch Site A", "order": 2, "color": "emerald" },
    { "id": "WAN", "name": "SDN Multipath WAN", "order": 3, "color": "amber" },
    { "id": "MAIN_OFFICE", "name": "Main Site Core LAN", "order": 4, "color": "indigo" },
    { "id": "DATA_CENTER", "name": "Enterprise Data Center", "order": 5, "color": "cyan" }
  ],
  "warnings": [
    "Thiết bị mới phát hiện 's99' (DPID: 0000000000000099) chưa có cấu hình trong topology_metadata.json. Đang áp dụng thiết lập mặc định."
  ],
  "nodes": [
    {
      "id": "s12",
      "dpid": "0000000000000012",
      "label": "Edge SW A",
      "sublabel": "Switch S12",
      "type": "switch",
      "zone": "REMOTE_A",
      "status": "online",
      "load_percent": 45,
      "is_unconfigured": false
    },
    {
      "id": "s99",
      "dpid": "0000000000000099",
      "label": "Switch-99",
      "sublabel": "Chưa cấu hình",
      "type": "switch",
      "zone": "UNASSIGNED",
      "status": "online",
      "load_percent": 0,
      "is_unconfigured": true,
      "warning_message": "Chưa khai báo trong topology_metadata.json"
    }
  ],
  "links": [
    {
      "id": "link_s12_s16",
      "source": "s12",
      "target": "s16",
      "src_port": 2,
      "dst_port": 1,
      "capacity": "50M",
      "current_traffic_mbps": 39.5,
      "is_congested": false
    }
  ],
  "active_flow_paths": [
    {
      "flow_id": "main_traffic_stream",
      "source": "s12",
      "target": "s9",
      "links": [
        { "from": "s12", "to": "s16" },
        { "from": "s16", "to": "s7" },
        { "from": "s7", "to": "s9" }
      ],
      "state": "REROUTED_BACKUP",
      "highlight_color": "#f59e0b"
    }
  ]
}
```

---

## 6. Thuật Toán Bố Trí Bố Cục Tự Động Theo Phân Vùng (Zone-Constrained Layout Engine)

Để loại bỏ các con số tọa độ tĩnh `x: 0.14, y: 0.41`, Frontend sẽ chạy một hàm tính toán vị trí tự động (Pure Math Function) mỗi khi nhận được danh sách `nodes` từ API.

### Thuật toán:
1. **Bước 1 (Nhóm theo Zone)**: Duyệt danh sách `nodes`, gom các node có cùng `zone` vào một mảng con.
2. **Bước 2 (Xác định cột X cho từng Zone)**: 
   * Dựa vào `order` của Zone (từ 1 đến 5), tính dải tọa độ ngang:
     $$\text{ZoneX}_{\min} = \frac{\text{order} - 1}{\text{Total Zones}}, \quad \text{ZoneX}_{\max} = \frac{\text{order}}{\text{Total Zones}}$$
   * Tọa độ trung tâm $X$ của các node trong Zone:
     $$X_{\text{node}} = \frac{\text{ZoneX}_{\min} + \text{ZoneX}_{\max}}{2}$$
   *(Nếu trong Zone có nhiều tier như Switch Access và Host, chia tiếp $X$ thành 2 cột con: Host nằm bên trái, Switch nằm bên phải).*
3. **Bước 3 (Rải đều hàng Y)**:
   * Nếu Zone có $N$ node, khoảng cách giữa các node là $\Delta Y = \frac{1.0}{N + 1}$.
   * Node thứ $i$ ($i = 1 \dots N$) sẽ có tọa độ dọc:
     $$Y_i = i \times \Delta Y$$
4. **Kết quả**:
   * Khi thêm 1 hay 5 node vào Zone bất kỳ, thuật toán tự động co giãn khoảng cách $\Delta Y$ và đặt các node cách đều nhau thẳng hàng.
   * Hoàn toàn không còn một dòng code `x: 0.07, y: 0.33` nào trong mã nguồn Frontend!

---

## 7. Kế Hoạch Triển Khai 4 Giai Đoạn (Implementation Roadmap)

```
[Giai Đoạn 1]               [Giai Đoạn 2]               [Giai Đoạn 3]               [Giai Đoạn 4]
Kích hoạt Ryu              Xây dựng Metadata &         Nâng cấp Frontend           Kiểm thử biến động
Topology Discovery    ➔    Backend Aggregator     ➔    Auto-Layout Canvas     ➔    Topo & Tải lưu lượng
(Controller Layer)         (Backend API Layer)         (Frontend Layer)            (E2E Testing)
```

---

### Giai Đoạn 1: Controller Layer – Kích Hoạt Ryu Topology Discovery
* **Mục tiêu**: Lấy dữ liệu link và switch động từ Mininet qua OpenFlow LLDP.
* **Các bước thực hiện**:
  1. Kiểm tra tích hợp module `ryu.topology.api` và ứng dụng `ryu.app.rest_topology` vào lệnh khởi động Controller:
     ```bash
     ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology
     ```
  2. Xác minh các endpoint mặc định của Ryu hoạt động:
     * `http://localhost:8080/v1.0/topology/switches`
     * `http://localhost:8080/v1.0/topology/links`
  3. Cập nhật file [controller/monitor.py](file:///d:/02_Coding_Workspaces/Learn/School/Semester%205/PBL4/controller/monitor.py) bổ sung hàm `get_raw_topology()` để đọc link và port kết nối thực tế.

---

### Giai Đoạn 2: Backend Layer – Xây Dựng Metadata Engine & Topology Resolver
* **Mục tiêu**: Xử lý logic gán nhãn nghiệp vụ và cung cấp API `/api/network/topology`.
* **Các bước thực hiện**:
  1. Tạo tệp [backend_ai/config/topology_metadata.json](file:///d:/02_Coding_Workspaces/Learn/School/Semester%205/PBL4/backend_ai/config/topology_metadata.json) theo schema chuẩn tại Mục 3.
  2. Tạo module `backend_ai/services/topology_service.py`:
     * Đọc đồ thị thô từ Ryu (`controller/monitor.py`).
     * Hợp nhất với `topology_metadata.json`.
     * Áp dụng luật **Zero-Config Fallback** cho các node chưa có nhãn.
     * Gắn trạng thái luồng chuyển động `active_flow_paths` từ AI Policy Engine.
  3. Mở endpoint mới `@router.get("/topology")` trong [backend_ai/api/routes.py](file:///d:/02_Coding_Workspaces/Learn/School/Semester%205/PBL4/backend_ai/api/routes.py).

---

### Giai Đoạn 3: Frontend Layer – Thay Thế Canvas Tĩnh Bằng Auto-Layout Canvas
* **Mục tiêu**: Xóa bỏ các mảng tĩnh `nodesV1`, `linksV1` trong React, chuyển sang vẽ động.
* **Các bước thực hiện**:
  1. Cập nhật [frontend/src/app/api/network/route.ts](file:///d:/02_Coding_Workspaces/Learn/School/Semester%205/PBL4/frontend/src/app/api/network/route.ts) để chuyển tiếp (proxy) dữ liệu từ `/api/network/topology`.
  2. Viết hàm tính toán bố cục `computeDynamicLayout(nodes, zones, width, height)` trong [frontend/src/components/TopologyCanvas.tsx](file:///d:/02_Coding_Workspaces/Learn/School/Semester%205/PBL4/frontend/src/components/TopologyCanvas.tsx).
  3. Cập nhật hệ thống vẽ hạt `particlesRef`:
     * Duyệt qua mảng `active_flow_paths` nhận từ Backend thay vì fix cứng `s12 -> s16`.
     * Hạt tự động bay qua danh sách các node trung gian của đường đi.

---

### Giai Đoạn 4: Kiểm Thử Đồ Thị Động (Validation & E2E Testing)
* **Kịch bản kiểm thử 1 (Ngắt kết nối vật lý)**:
  * Trong Mininet CLI: Chạy lệnh `link s12 s16 down`.
  * **Kỳ vọng**: Sau 1 chu kỳ quét, đường link giữa `s12` và `s16` trên Web chuyển sang màu xám đứt đoạn hoặc biến mất; AI phát hiện và đổi tuyến hạt sang `s12 -> s17`.
* **Kịch bản kiểm thử 2 (Thay đổi file Topo Mininet)**:
  * Tạo một file `network/topo_simple.py` chỉ có 4 switch nối vòng tròn.
  * Khởi chạy Mininet với topo mới.
  * **Kỳ vọng**: Không sửa bất kỳ dòng code nào trên Frontend, Web tự động vẽ lại đúng 4 switch nối vòng tròn và rải đều trên màn hình.

---

## 8. Quản Trị Rủi Ro & Kịch Bản Dự Phòng (Risk & Mitigation)

| Rủi ro kỹ thuật | Mức độ | Hậu quả tiềm ẩn | Giải pháp khắc phục (Mitigation) |
| :--- | :---: | :--- | :--- |
| **Ryu LLDP không tìm thấy Host** | Trung bình | Ryu Topology chỉ khám phá được Switch-to-Switch qua LLDP; các Host Linux không chạy LLDP nên Ryu không thấy Host | **Khắc phục**: Dùng cơ chế **ARP Snooping**. Khi host gửi gói ARP đầu tiên lên controller, Ryu lưu vị trí `(dpid, port, mac, ip)` vào bảng `host_locations` (đã có sẵn trong `ryu_app.py`). Backend sẽ kết hợp switch discovery + host locations. |
| **Ryu Controller bị treo / Khởi động lại** | Cao | API `/topology` trả về lỗi kết nối, UI bị trống trơn | **Khắc phục**: Backend lưu một bản **Cache Topology gần nhất** vào RAM. Nếu mất kết nối Ryu, Backend vẫn trả về topo cũ kèm trạng thái `"status": "stale_disconnected"`, UI hiển thị thông báo "Reconnecting to SDN Controller...". |
| **Zone có quá nhiều thiết bị gây tràn dọc** | Thấp | Nếu một zone có 15 node, xếp một hàng dọc sẽ bị đè chữ lên nhau | **Khắc phục**: Thuật toán layout tự động bẻ thành **2 hoặc 3 cột con** (Sub-columns) nếu số lượng node trong Zone vượt quá 6 node. |
| **Xung đột tương thích với các view khác** | Trung bình | `DeviceInventoryView.tsx` và `DeviceHeatmap.tsx` cũng đang dùng danh sách thiết bị cố định | **Khắc phục**: Các view này sẽ cùng tiêu thụ chung API `/api/network/topology` thay vì tự khai báo mảng riêng. |

---

## 9. Kết Luận
Bản kế hoạch này đảm bảo dự án PBL4 giải quyết triệt để vấn đề "giao diện bị đóng đinh", đưa hệ thống tiệm cận với kiến trúc của các phần mềm quản trị mạng công nghiệp (NOC/SDN Orchestrator thực thụ). Mọi quyết định đều có căn cứ kỹ thuật rõ ràng và tính khả thi 100% trên nền tảng công nghệ hiện tại của nhóm.
