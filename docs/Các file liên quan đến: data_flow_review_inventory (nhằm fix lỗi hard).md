# Báo Cáo Rà Soát Toàn Diện: Danh Mục Các File Trong Luồng Dữ Liệu 3 Tầng & Nguy Cơ Vi Phạm Principle VIII

> **Mục tiêu:** Rà soát toàn bộ hệ thống để nhận diện 100% các file tham gia hoặc ảnh hưởng trực tiếp đến chuỗi truyền dẫn dữ liệu:
> **Mininet (Mạng thực/Sinh tải) $\rightarrow$ Ryu SDN Controller $\rightarrow$ Backend AI (FastAPI) $\rightarrow$ Frontend Web NOC (Next.js)**  
> Nhằm phục vụ công tác thanh lọc các tàn dư Mock Data, Hardcoded Values và Silent Fallback (vốn được dựng tạm trước đó để demo ý tưởng giao diện), đảm bảo tính trung thực dữ liệu tuyệt đối theo **Principle VIII** của Hiến pháp dự án.

---

## 1. Sơ Đồ Luồng Dữ Liệu 3 Tầng & Các Điểm Chuyển Tiếp

```mermaid
flowchart TD
    subgraph T1["TẦNG 1: Mininet & SDN Control Plane"]
        MN["Mininet Hosts (iperf3, ping)<br/><i>network/topo_v1.py</i><br/><i>network/traffic_generator.py</i>"]
        OVS["OpenFlow OVS Switches (s1 - s17)<br/><i>Kernel TCLink & OVS Queues</i>"]
        RYU["Ryu SDN Controller (:8080)<br/><i>controller/ryu_app.py</i><br/><i>controller/ryu_app_strategy.py</i>"]
        MON["Controller Monitor & Client<br/><i>controller/monitor.py</i><br/><i>controller/client.py</i>"]
        FM["Flow Manager (Flow Mod REST)<br/><i>controller/flow_manager.py</i>"]
        
        MN -->|Gói tin thực tế| OVS
        OVS -->|OpenFlow 1.3 Port/Flow Stats| RYU
        RYU -->|REST API /stats/port, /stats/flow| MON
        MON -->|HTTP POST Telemetry| B_API
        FM -->|HTTP POST Flow Mod Rule| RYU
    end

    subgraph T2["TẦNG 2: Backend AI & Orchestration"]
        B_API["FastAPI REST Routes (:8000)<br/><i>backend_ai/api/routes.py</i>"]
        B_WS["WebSocket Realtime Stream (:8000)<br/><i>backend_ai/api/websocket.py</i>"]
        TOPO["Topology & Path Services<br/><i>backend_ai/services/topology_service.py</i><br/><i>backend_ai/services/path_tracer.py</i>"]
        AI["AI Predictor & Policy Engine<br/><i>backend_ai/ai/predictor.py</i><br/><i>backend_ai/decision/policy.py</i>"]
        SCH["Data Schemas & Metadata<br/><i>backend_ai/schemas.py</i><br/><i>backend_ai/config/topology_metadata.json</i>"]

        B_API --> TOPO
        B_API --> AI
        B_API --> SCH
        TOPO --> B_API
        AI -->|Lệnh Nắn Luồng REROUTE| FM
        B_API --> B_WS
    end

    subgraph T3["TẦNG 3: Frontend Web NOC Dashboard"]
        F_PROXY["Next.js Route Handlers (:3000)<br/><i>frontend/src/app/api/network/route.ts</i><br/><i>frontend/src/app/api/network/topology/route.ts</i>"]
        F_SVC["Client Network Service<br/><i>frontend/src/services/networkService.ts</i>"]
        F_MOCK["Mock & Fallback Engine<br/><i>frontend/src/lib/simulator.ts</i><br/><i>frontend/src/lib/defaultTopology.ts</i>"]
        F_PAGE["Core Dashboard Page<br/><i>frontend/src/app/page.tsx</i>"]
        F_UI["React UI Views & Components<br/><i>TopologyCanvas, MetricsCards, TrafficChart,...</i>"]

        F_SVC -->|Fetch /api/network hoặc WS| F_PROXY
        B_WS -.->|WebSocket Telemetry| F_SVC
        B_API -.->|REST Topology / Status| F_PROXY
        F_PROXY <-->|Fallbacks / Tàn dư Mock| F_MOCK
        F_PROXY --> F_PAGE
        F_PAGE --> F_UI
    end
```

---

## 2. Bảng Tổng Hợp Số Lượng File Theo Từng Phân Hệ

| Phân hệ / Tầng kiến trúc | Thư mục chính | Số lượng file | Mức độ rủi ro Principle VIII |
| :--- | :--- | :---: | :---: |
| **Tầng 3: Frontend (Presentation)** | `frontend/src/` | **22 files** | **CỰC KỲ CAO** (Tàn dư Mock Generator & Proxy Fallback) |
| **Tầng 2: Backend AI & Services** | `backend_ai/` | **10 files** | **CAO** (Silent Fallback & Synthetic WebSocket) |
| **Tầng 1: Mininet & SDN Controller** | `network/`, `controller/` | **14 files** | **TRUNG BÌNH - CAO** (Hardcode DPID/Port, Idle Fallback) |
| **Điều khiển kịch bản & Môi trường** | `scenarios/`, `Makefile` | **6 files** | **TRUNG BÌNH** (Tham số sinh tải thực) |
| **Kiểm thử & Đối chứng Telemetry** | `tests/` | **9 files** | **QUAN TRỌNG** (Bộ công cụ xác minh ground truth) |
| **TỔNG CỘNG HỆ THỐNG** | | **61 files** | |

---

## 3. Danh Mục Chi Tiết Từng Tầng

### TẦNG 3: FRONTEND WEB NOC (PRESENTATION LAYER)
Tầng này chịu trách nhiệm hiển thị dữ liệu cho người dùng. Đây là nơi chứa nhiều tàn dư nhất của lần chuẩn bị báo cáo ý tưởng (các hàm toán học sinh sóng sin, số ngẫu nhiên, và các khối `try/catch` âm thầm thế chỗ dữ liệu thật bằng dữ liệu mẫu).

#### 3.1. Nhóm Mock Simulator & Dữ Liệu Tĩnh Fallback
* [simulator.ts](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts)  
  * **Vai trò:** Engine mô phỏng số liệu nội bộ của Frontend.
  * **Dạng rủi ro:** Chứa logic sinh số ngẫu nhiên (`Math.sin`, `Math.random`), tự tạo mảng history metrics ảo, tự tính toán packet loss/latency thay vì dùng số liệu thật từ switch.
* [defaultTopology.ts](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts)  
  * **Vai trò:** Định nghĩa sẵn đồ thị 34 thiết bị và 6 zones tĩnh.
  * **Dạng rủi ro:** Dùng làm fallback khi backend offline hoặc chưa có LLDP discovery, dẫn đến UI luôn vẽ được mạng hoàn chỉnh dù mạng thực chưa chạy.
* [constants.ts](file:///home/pbl4/PBL4/frontend/src/lib/constants.ts)  
  * **Vai trò:** Khai báo hằng số mặc định (`PRIMARY_CAPACITY_MBPS`, `BACKUP_CAPACITY_MBPS`, `SURGE_THRESHOLD_MBPS`).
  * **Dạng rủi ro:** Nguy cơ UI lấy các hằng số này để tính phần trăm tải thay vì lấy thông số động từ backend.

#### 3.2. Nhóm API Route Handlers (Proxy Trung Chuyển)
* [frontend/src/app/api/network/route.ts](file:///home/pbl4/PBL4/frontend/src/app/api/network/route.ts)  
  * **Vai trò:** Next.js Server Handler định tuyến request `/api/network` xuống FastAPI `:8000`.
  * **Dạng rủi ro:** Nuốt ngoại lệ khi Backend offline và tự động lấy `state = simulator.getState()`, `getDefaultTopology()` đắp vào response. Nuốt lỗi POST lệnh điều khiển bằng `.catch(() => {})`.
* [frontend/src/app/api/network/topology/route.ts](file:///home/pbl4/PBL4/frontend/src/app/api/network/topology/route.ts)  
  * **Vai trò:** Proxy riêng cho API Topo `/api/network/topology`.
  * **Dạng rủi ro:** Bọc `try { fetch(...) } catch (err)` và trả về `getDefaultTopology('PRIMARY')` khi lỗi kết nối.

#### 3.3. Nhóm State Management & Client Services
* [frontend/src/app/page.tsx](file:///home/pbl4/PBL4/frontend/src/app/page.tsx)  
  * **Vai trò:** Trang Dashboard chính, quản lý polling loop 500ms, điều khiển theme, điều phối dữ liệu xuống toàn bộ components con.
  * **Dạng rủi ro:** Gọi vào `/api/network` (nơi đang bị mock bọc lót), có cơ chế chuyển đổi data source (LIVE_SDN vs OFFLINE_FALLBACK).
* [frontend/src/services/networkService.ts](file:///home/pbl4/PBL4/frontend/src/services/networkService.ts)  
  * **Vai trò:** Client service kết nối trực tiếp REST và WebSocket tới `:8000`.
  * **Dạng rủi ro:** Cần kiểm tra xử lý lỗi kết nối WebSocket và cơ chế thông báo trạng thái rỗng/lỗi cho UI.

#### 3.4. Toàn Bộ 16 UI Views & Components
Dù đang được import trực tiếp hay là tàn dư chưa import, toàn bộ các file này đều tham gia vào hiển thị thông số 3 tầng:
1. [TopologyCanvas.tsx](file:///home/pbl4/PBL4/frontend/src/components/TopologyCanvas.tsx) — Canvas vẽ đồ thị mạng, link load, active paths.
2. [MetricsCards.tsx](file:///home/pbl4/PBL4/frontend/src/components/MetricsCards.tsx) — Các thẻ hiển thị Bandwidth, Latency, Loss, Active Path.
3. [TrafficChart.tsx](file:///home/pbl4/PBL4/frontend/src/components/TrafficChart.tsx) — Biểu đồ thời gian thực Actual vs Predicted Bandwidth.
4. [DeviceHeatmap.tsx](file:///home/pbl4/PBL4/frontend/src/components/DeviceHeatmap.tsx) — Ma trận heatmap tải của các switch.
5. [DeviceInventoryView.tsx](file:///home/pbl4/PBL4/frontend/src/components/DeviceInventoryView.tsx) — Bảng liệt kê thiết bị mạng.
6. [AiPredictionView.tsx](file:///home/pbl4/PBL4/frontend/src/components/AiPredictionView.tsx) — Giao diện hiển thị dự báo lưu lượng AI.
7. [TrafficEngineeringView.tsx](file:///home/pbl4/PBL4/frontend/src/components/TrafficEngineeringView.tsx) — Bảng điều phối lưu lượng WAN.
8. [EventConsole.tsx](file:///home/pbl4/PBL4/frontend/src/components/EventConsole.tsx) — Console log các sự kiện hệ thống.
9. [Header.tsx](file:///home/pbl4/PBL4/frontend/src/components/Header.tsx) — Hiển thị huy hiệu trạng thái nguồn dữ liệu (Live / Simulation).
10. [SettingsModal.tsx](file:///home/pbl4/PBL4/frontend/src/components/SettingsModal.tsx) — Modal cấu hình thông số kết nối.
11. [ControlPanel.tsx](file:///home/pbl4/PBL4/frontend/src/components/ControlPanel.tsx) — *(Component tàn dư)* Bảng điều khiển kích tải spike / chuyển chế độ.
12. [DeviceUtilizationTable.tsx](file:///home/pbl4/PBL4/frontend/src/components/DeviceUtilizationTable.tsx) — *(Component tàn dư)* Bảng tải chi tiết cổng.
13. [ManualOrchestrationView.tsx](file:///home/pbl4/PBL4/frontend/src/components/ManualOrchestrationView.tsx) — *(Component tàn dư)* Điều phối đường đi thủ công.
14. [ReportsHistoryView.tsx](file:///home/pbl4/PBL4/frontend/src/components/ReportsHistoryView.tsx) — *(Component tàn dư)* Lịch sử báo cáo.
15. [SdnControlView.tsx](file:///home/pbl4/PBL4/frontend/src/components/SdnControlView.tsx) — *(Component tàn dư)* Trực quan hóa Flow Table.
16. [SettingsView.tsx](file:///home/pbl4/PBL4/frontend/src/components/SettingsView.tsx) — *(Component tàn dư)* Tab cài đặt hệ thống.
17. [TrafficMonitoringView.tsx](file:///home/pbl4/PBL4/frontend/src/components/TrafficMonitoringView.tsx) — *(Component tàn dư)* View giám sát lưu lượng phụ.

---

### TẦNG 2: BACKEND AI & ORCHESTRATION SERVICES (MIDDLEWARE)
Tầng trung tâm nhận số liệu telemetry từ SDN Controller, xử lý AI inference, tổng hợp đồ thị Topo động và phân phối xuống Frontend qua REST / WebSocket. Đây là nơi xảy ra các lỗi nghiêm trọng về logic đo đạc (phạm vi thắt cổ chai sai lệch), hardcode trạng thái kết nối, và các giá trị fallback tĩnh.

---

**DANH SÁCH CÁC FILE Ở TẦNG NÀY:**

* [backend_ai/main.py](file:///home/pbl4/PBL4/backend_ai/main.py)  
  * **Vai trò:** Khởi chạy FastAPI server, quản lý lifespan và task nền `ryu_polling_loop`.
  * **Dạng rủi ro:** Vòng lặp nền có bắt lỗi đúng cách khi Ryu chưa bật hay âm thầm giữ nguyên `system_state` mặc định.
* [backend_ai/api/routes.py](file:///home/pbl4/PBL4/backend_ai/api/routes.py)  
  * **Vai trò:** Các endpoint `/api/network/status`, `/api/network/topology`, `/api/network/telemetry`, `/api/network/control`.
  * **Dạng rủi ro:** Chứa `system_state` khởi tạo với số liệu gán sẵn (`latency_ms: 10.0`), logic `apply_path_steering` hardcode trực tiếp DPID switch `s12`, `s14` và port cố định.
* [backend_ai/api/websocket.py](file:///home/pbl4/PBL4/backend_ai/api/websocket.py)  
  * **Vai trò:** Endpoint WebSocket `/ws/telemetry` cung cấp luồng đẩy 1Hz.
  * **Dạng rủi ro:** Đoạn comment và logic đẩy dữ liệu mô phỏng (`# Tự động phát sinh dòng telemetry mô phỏng nếu không có controller thật kết nối`).
* [backend_ai/schemas.py](file:///home/pbl4/PBL4/backend_ai/schemas.py)  
  * **Vai trò:** Pydantic models cho Telemetry, Topology, Flow, Control request.
  * **Dạng rủi ro:** Định nghĩa các giá trị `default` có nguy cơ che giấu việc thiếu trường dữ liệu (`latency_ms = 12.0`, `packet_loss = 0.01`, `active_path = "PRIMARY"`).
* [backend_ai/services/topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py)  
  * **Vai trò:** Dịch vụ nòng cốt hợp nhất cấu trúc vật lý LLDP từ Ryu với `topology_metadata.json` và phân bổ metric trên từng link.
  * **Dạng rủi ro:** Cơ chế fallback sang `default_core`, `default_access` khi link chưa định nghĩa; nguy cơ tạo phantom flow khi mạng rảnh rỗi.
* [backend_ai/services/path_tracer.py](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py)  
  * **Vai trò:** Truy vết đường truyền hop-by-hop dựa vào OpenFlow flow table thực tế.
  * **Dạng rủi ro:** Cần đảm bảo nếu không khớp flow rule thì trả về rỗng, tuyệt đối không đoán mò hoặc fallback sang flow mặc định.
* [backend_ai/decision/policy.py](file:///home/pbl4/PBL4/backend_ai/decision/policy.py)  
  * **Vai trò:** Động cơ AI Policy đánh giá ngưỡng lưu lượng và phát lệnh REROUTE / RESTORE.
  * **Dạng rủi ro:** Rà soát ngưỡng dung lượng (capacity), ngưỡng kích hoạt (surge threshold) có bị hardcode tĩnh hay được cập nhật động.
* [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py)  
  * **Vai trò:** Dự báo lưu lượng T+5s bằng mô hình PyTorch.
  * **Dạng rủi ro:** Kiểm tra khi thiếu checkpoint hoặc thiếu dữ liệu lịch sử có fallback tạo số dự báo giả định hay không.
* [backend_ai/ai/model.py](file:///home/pbl4/PBL4/backend_ai/ai/model.py) & [backend_ai/ai/train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py)  
  * **Vai trò:** Kiến trúc mạng LSTM/GNN và script huấn luyện.
* [backend_ai/config/topology_metadata.json](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json)  
  * **Vai trò:** Nguồn sự thật định danh thông số toạ độ, băng thông danh định, độ trễ và vai trò của 17 Switch / 17 Host.

**CHI TIẾT LỖI TIỀM ẨN**

#### 2.1. [backend_ai/api/routes.py](file:///home/pbl4/PBL4/backend_ai/api/routes.py) (Mức Độ Rủi Ro: CỰC KỲ CAO)
* **Vai trò:** Cung cấp REST endpoints (`/status`, `/topology`, `/telemetry`, `/control`) và quản lý vòng lặp nền `ryu_polling_loop()` cập nhật `system_state`.
* **Các vi phạm Hiến pháp nghiêm trọng:**
  1. **Vi phạm Principle VI (Scoped Bottleneck Measurement - CỰC KỲ NGUY HIỂM):**
     * *Vị trí code:* [routes.py#L67-L71](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L67-L71) và [routes.py#L112-L116](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L112-L116)
     * *Mã nguồn vi phạm:*
       ```python
       bw = telemetry.get("max_bandwidth_mbps", 0.0)
       ...
       system_state["current_bandwidth"] = bw
       ...
       action, meta = policy_engine.evaluate(
           current_bw=bw,
           predicted_bw=predicted,
           current_path=system_state["active_path"]
       )
       ```
     * *Phân tích kỹ thuật:* `max_bandwidth_mbps` là băng thông cực đại đo được trên **bất kỳ cổng nào của toàn bộ 17 switches**. Khi có lưu lượng nội bộ giữa 2 Core Switch (ví dụ `s7` và `s9`) đạt 200 Mbps trên đường truyền Core 1000 Mbps (tải mới chỉ 20%), biến `bw` lập tức nhận giá trị 200 Mbps. Khi đưa vào `policy_engine.evaluate()`, hệ thống so sánh 200 Mbps với ngưỡng 42.5 Mbps của WAN Primary (`s12-eth3` 50 Mbps), dẫn đến việc kích hoạt lệnh **REROUTE oan uổng**, bẻ luồng sang WAN Backup trong khi tuyến WAN Primary hoàn toàn không hề có tải!
     * *Giải pháp khắc phục:* Băng thông đánh giá Policy và hiển thị tải đường truyền thắt cổ chai phải được đo đạc và lọc cục bộ riêng cho cổng ra WAN của Edge Switch (`s12-eth3` cho Primary WAN2 và `s12-eth4` cho Backup WAN3) thay vì lấy giá trị cực đại toàn mạng.
  2. **Vi phạm Principle VIII.1 & VIII.3 (Hardcoded Active Switches & Fake Connection State):**
     * *Vị trí code:* [routes.py#L146-L150](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L146-L150) và [routes.py#L218-L219](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L218-L219)
     * *Mã nguồn vi phạm:*
       ```python
       if has_recent_simulation:
           system_state["status"] = "online"
           system_state["is_controller_connected"] = True
           system_state["active_switches"] = 17
       ...
       # Trong receive_telemetry():
       system_state["is_controller_connected"] = True
       system_state["active_switches"] = 17
       ```
     * *Phân tích kỹ thuật:* Số lượng active switches bị gán chết là `17`. Đồng thời, chỉ cần bất kỳ client nào (kể cả script kiểm thử hay simulator) gửi request HTTP POST tới `/telemetry`, cờ `is_controller_connected` lập tức bị ép thành `True`, giả mạo trạng thái Ryu Controller vẫn online dù Ryu tiến trình thực tế đã bị tắt.
     * *Giải pháp khắc phục:* Số lượng switch phải đếm động từ `len(telemetry.get("switches", []))` từ Ryu LLDP REST API. Trạng thái kết nối phải căn cứ vào heartbeat thực tế tới cổng `8080` của Ryu.
  3. **Vi phạm Principle VIII.2 (Stale Telemetry Residue / Thiếu cơ chế Reset Latency):**
     * *Vị trí code:* [routes.py#L47](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L47) và [routes.py#L151-L158](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L151-L158)
     * *Mã nguồn vi phạm:*
       ```python
       # Khởi tạo:
       "latency_ms": 10.0,
       ...
       # Khi Controller mất kết nối:
       system_state["status"] = "controller_disconnected"
       system_state["is_controller_connected"] = False
       system_state["active_switches"] = 0
       system_state["current_bandwidth"] = 0.0
       system_state["predicted_bandwidth"] = 0.0
       system_state["packet_loss"] = 0.0
       # LỖI: latency_ms không được reset!
       ```
     * *Phân tích kỹ thuật:* Khi Ryu mất kết nối, hệ thống reset bandwidth và packet loss về 0.0 nhưng bỏ quên `latency_ms`. Điều này khiến Dashboard hiển thị độ trễ cũ (stale RTT) hoặc giá trị khởi tạo `10.0ms` giả định.
     * *Giải pháp khắc phục:* Reset `latency_ms = 0.0` hoặc `None` khi controller ngắt kết nối.
  4. **Vi phạm Principle I & VIII.1 (Hardcoded Switch DPID và Port trong Path Steering):**
     * *Vị trí code:* [routes.py#L25-L38](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L25-L38)
     * *Mã nguồn vi phạm:*
       ```python
       def apply_path_steering(target_path: str) -> None:
           target_port = BACKUP_PATH_PORT if target_path == "BACKUP" else PRIMARY_PATH_PORT
           ok_a = flow_manager_instance.reroute_path(dpid="12", target_port=target_port)
           ok_b = flow_manager_instance.reroute_path(dpid="14", target_port=target_port)
       ```
     * *Phân tích kỹ thuật:* Hàm nắn luồng hardcode cố định danh sách switch biên là `12` và `14`. Nếu kịch bản mở rộng thêm site biên mới (ví dụ `s11`, `s13`), hàm này sẽ không bao phủ được. Cần tra cứu động từ danh sách Edge switches trong `topology_metadata.json`.

---

#### 2.2. [backend_ai/api/websocket.py](file:///home/pbl4/PBL4/backend_ai/api/websocket.py) (Mức Độ Rủi Ro: CAO)
* **Vai trò:** WebSocket Server đẩy dữ liệu thời gian thực 1Hz xuống Frontend Dashboard.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle VIII.2 & VIII.3 (Tàn dư phát sinh dòng Telemetry mô phỏng):**
     * *Vị trí code:* [websocket.py#L55-L73](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L55-L73)
     * *Mã nguồn vi phạm:*
       ```python
       # Tự động phát sinh dòng telemetry mô phỏng nếu không có controller thật kết nối
       current_bw = system_state["current_bandwidth"]
       predicted_bw = system_state["predicted_bandwidth"]
       ...
       await websocket.send_json(telemetry_payload)
       ```
     * *Phân tích kỹ thuật:* Mặc dù payload lấy từ `system_state`, nhưng do `system_state` chứa các giá trị khởi tạo cứng và có thể bị nuôi dữ liệu bởi REST `/telemetry` POST ảo, WebSocket vẫn đều đặn broadcast các gói tin "bình thường", làm Frontend không nhận diện được hệ thống đang mất kết nối Ryu thực tế nếu không kiểm tra chặt chẽ cờ `is_controller_connected`.
     * *Giải pháp khắc phục:* Bổ sung rõ trường `is_controller_connected` trong payload WebSocket và loại bỏ hoàn toàn các comment định hướng mô phỏng.

---

#### 2.3. [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py) (Mức Độ Rủi Ro: TRUNG BÌNH - CAO)
* **Vai trò:** Dự báo lưu lượng T+5s bằng mô hình PyTorch LSTM hoặc thuật toán suy luận nhanh.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle VIII.4 & VIII.6 (Untagged Heuristic Formula & Magic Numbers):**
     * *Vị trí code:* [predictor.py#L61-L68](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L61-L68)
     * *Mã nguồn vi phạm:*
       ```python
       # Heuristic Predictor (Moving Average + Trend Growth)
       if len(recent_sequence) >= 2:
           trend = (recent_sequence[-1] - recent_sequence[0]) / len(recent_sequence)
       else:
           trend = 0.0

       predicted = last_bw + (trend * 1.5) + (2.5 if last_bw > 5.0 else 0.5)
       return max(0.0, round(predicted, 1))
       ```
     * *Phân tích kỹ thuật:* Khi thiếu file checkpoint PyTorch, code chuyển sang công thức dự báo Heuristic dựa trên các hằng số không căn cứ (`1.5`, `2.5`, `5.0`, `0.5`). Toàn bộ đoạn logic này hoàn toàn **chưa được gắn tag `# WARNING: HARDCODED / MOCK / FALLBACK - [AI_HEURISTIC_PREDICTOR]`** theo Principle VIII.4.
     * *Giải pháp khắc phục:* Gắn tag cảnh báo chính thức theo quy định Hiến pháp, xuất cờ `has_ai_checkpoint: False` ra API để Frontend hiển thị rõ nhãn "Dự báo Heuristic (Chưa nạp AI Model Thật)".

---

#### 2.4. [backend_ai/schemas.py](file:///home/pbl4/PBL4/backend_ai/schemas.py) (Mức Độ Rủi Ro: CAO)
* **Vai trò:** Định nghĩa Pydantic Schemas cho toàn bộ REST API contracts giữa Backend với Controller và Frontend.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle VIII.2 (Default Fake Values che giấu việc thiếu trường dữ liệu):**
     * *Vị trí code:* [schemas.py#L14-L16](file:///home/pbl4/PBL4/backend_ai/schemas.py#L14-L16)
     * *Mã nguồn vi phạm:*
       ```python
       class TelemetryData(BaseModel):
           dpid: str = Field(default="1", description="Switch Datapath ID")
           bandwidth_mbps: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
           latency_ms: float = Field(default=12.0, description="Độ trễ phản hồi (ms)")
           packet_loss: float = Field(default=0.01, description="Tỷ lệ mất gói (0.0 - 1.0)")
           active_path: str = Field(default="PRIMARY", description="Tuyến đường đang dùng (PRIMARY/BACKUP)")
       ```
     * *Phân tích kỹ thuật:* Việc đặt `default=12.0` cho latency, `default=0.01` cho packet loss, và `default="PRIMARY"` tạo ra Silent Fallback nguy hiểm: Nếu client gửi payload thiếu dữ liệu, Pydantic tự động gán giá trị giả thay vì raise lỗi Validation Error.
  2. **Vi phạm Principle II & VIII.2 (Thiếu trường bóc tách Telemetry cho từng đường truyền WAN):**
     * *Vị trí code:* [schemas.py#L59-L77](file:///home/pbl4/PBL4/backend_ai/schemas.py#L59-L77)
     * *Phân tích kỹ thuật:* `NetworkStatusResponse` chỉ định nghĩa một biến vô hướng duy nhất `current_bandwidth: float`, không có các trường `primary_path_bw_mbps`, `backup_path_bw_mbps`, `primary_path_load`, `backup_path_load`. Điều này làm thất thoát độ trung thực dữ liệu, buộc Frontend phải tự phỏng đoán hoặc gán 0.0 Mbps cho tuyến đường còn lại.

---

#### 2.5. [backend_ai/services/topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py) (Mức Độ Rủi Ro: TRUNG BÌNH)
* **Vai trò:** Hợp nhất đồ thị LLDP từ Controller với Metadata và phân bổ lưu lượng trên liên kết.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle VIII.1 & VIII.2 (Synthetic Traffic Overwrite onto Path Links):**
     * *Vị trí code:* [topology_service.py#L652-L653](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L652-L653)
     * *Mã nguồn vi phạm:*
       ```python
       elif is_in_path and current_bandwidth > 0 and lk_entry["current_traffic_mbps"] == 0.0:
           lk_entry["current_traffic_mbps"] = round(current_bandwidth, 1)
       ```
     * *Phân tích kỹ thuật:* Khi Ryu Port Stats chưa kịp cập nhật hoặc một liên kết trong path đo được 0.0 Mbps, logic trên tự tiện gán đè giá trị `current_bandwidth` vào liên kết đó. Đây là hành vi làm sai lệch ground truth của từng hop mạng.
     * *Giải pháp khắc phục:* Chỉ hiển thị đúng băng thông đọc được từ OpenFlow Port Stats của cổng tương ứng; nếu bằng 0.0 Mbps thì giữ nguyên 0.0 Mbps kèm trạng thái đang đợi cập nhật.

---

#### 2.6. [backend_ai/services/path_tracer.py](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py) (Mức Độ Rủi Ro: CAO)
* **Vai trò:** Truy vết đường truyền hop-by-hop dựa trên OpenFlow Flow Table và Topology Graph.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle VIII.1 & VIII.2 (Hardcoded Fallback IP, Switch Name & Silent Guessing Next Hop):**
     * *Vị trí code:* [path_tracer.py#L151](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py#L151), [path_tracer.py#L239](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py#L239), [path_tracer.py#L325-L327](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py#L325-L327)
     * *Mã nguồn vi phạm:*
       ```python
       # Dòng 151: Silent fallback chọn bừa neighbor đầu tiên khi Dijkstra không tới đích:
       return valid_neighbors[0]
       ...
       # Dòng 239: Hardcode IP fallback:
       if not target_ip:
           target_ip = tgt_node.get("ip", "10.0.4.11")
       ...
       # Dòng 325-327: Hardcode nhận diện tuyến Backup bằng tên switch 's17' và màu tĩnh:
       is_backup = "s17" in path_nodes
       state_label = "REROUTED_BACKUP" if is_backup else "NORMAL_PRIMARY"
       color = "#f59e0b" if is_backup else "#3b82f6"
       ```
     * *Phân tích kỹ thuật:*
       * Tại dòng 151, khi thuật toán tìm đường Dijkstra không thể đến đích, hàm `_find_next_hop_on_graph` lại tự ý lấy láng giềng đầu tiên `valid_neighbors[0]` gán làm next hop, tạo ra đường đi "ma" (phantom path) sai lệch hoàn toàn với thực tế.
       * Tại dòng 239, IP đích tự fallback về `"10.0.4.11"` (h_web1).
       * Tại dòng 325, logic kiểm tra tuyến Backup bằng cách gán cứng `"s17" in path_nodes` thay vì đọc trường `is_backup` từ metadata, dẫn đến nếu đổi sơ đồ mạng sang switch WAN khác thì nhận diện tuyến bị gãy hoàn toàn.
     * *Giải pháp khắc phục:* Bỏ hardcode IP, loại bỏ việc đoán bừa `valid_neighbors[0]` (nếu không tìm thấy đường phải trả về rỗng và log ERROR), và tra cứu thuộc tính backup động từ metadata.

---

#### 2.7. [backend_ai/ai/train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py) (Mức Độ Rủi Ro: CỰC KỲ CAO)
* **Vai trò:** Script huấn luyện mô hình PyTorch LSTM và lưu file checkpoint `data/checkpoints/lstm_model.pt`.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle VIII.3 (Tạo Checkpoint AI Bằng Dữ Liệu Ngẫu Nhiên / Mock Data):**
     * *Vị trí code:* [train.py#L24-L36](file:///home/pbl4/PBL4/backend_ai/ai/train.py#L24-L36)
     * *Mã nguồn vi phạm:*
       ```python
       # Giả lập vòng lặp huấn luyện ngắn để tạo sẵn file checkpoint
       for epoch in range(epochs):
           # Dummy data sequence: batch_size=16, seq_len=10, feature=1
           dummy_inputs = torch.randn(16, 10, 1)
           dummy_targets = torch.randn(16, 1)

           optimizer.zero_grad()
           outputs = model(dummy_inputs)
           loss = criterion(outputs, dummy_targets)
           loss.backward()
           optimizer.step()
       ```
     * *Phân tích kỹ thuật:* Script sinh file checkpoint bằng cách cho mô hình học từ dữ liệu ngẫu nhiên thuần túy (`torch.randn`). Khi `TrafficPredictor` nạp checkpoint này, mô hình sẽ đưa ra các giá trị dự báo rác (học từ Gaussian noise), gây nguy cơ ra quyết định bẻ tuyến sai lầm. Đây là hành vi vi phạm trắng trợn **Principle VIII.3 (Cấm tuyệt đối Mock Data)**.
     * *Giải pháp khắc phục:* Huấn luyện mô hình bắt buộc phải đọc từ tập dữ liệu đo đạc thực tế tại `data/processed/traffic_dataset.csv` thu thập từ Mininet iperf3. Nếu chưa có dataset thực tế, hệ thống phải báo cờ `has_ai_checkpoint: False` để người dùng biết chứ không được tạo checkpoint giả mạo.

---

### TẦNG 1: MININET & RYU SDN CONTROLLER (DATA PLANE & CONTROL PLANE)
Nơi sinh tải thực, chuyển tiếp gói tin thực trên Switch OpenFlow, đo đạc Port Stats và gửi lên Backend. Đây là tầng gốc rễ của Ground Truth, nếu phát sinh hardcode hoặc silent fallback sẽ làm sai lệch toàn bộ 2 tầng phía trên.

---

#### 1.1. [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py) (Mức Độ Rủi Ro: CỰC KỲ CAO)
* **Vai trò:** Thư viện giao tiếp Ryu REST API (`/stats/port`, `/stats/flow`, `/v1.0/topology/switches`), tính toán băng thông và RTT.
* **Các vi phạm Hiến pháp nghiêm trọng:**
  1. **Vi phạm Principle VIII.1 & VIII.8 (Hardcoded Fallback Capacities Theo Số Hiệu Switch):**
     * *Vị trí code:* [monitor.py#L116-L124](file:///home/pbl4/PBL4/controller/monitor.py#L116-L124)
     * *Mã nguồn vi phạm:*
       ```python
       else:
           if u in (7, 8, 9, 10) or v in (7, 8, 9, 10) or (u == 6 and v in (7, 8)):
               bw = 1000.0
           elif 16 in (u, v):
               bw = 50.0
           elif 15 in (u, v):
               bw = 20.0
           elif 17 in (u, v):
               bw = 10.0
       ```
     * *Phân tích kỹ thuật:* Khi một liên kết không tìm thấy profile trong `topology_metadata.json`, thay vì fail-fast hoặc báo lỗi, hàm `_load_dpid_metadata` lại tự tiện phỏng đoán dung lượng dựa trên số đuôi DPID (`16` gán 50M, `15` gán 20M, `17` gán 10M, `7-10` gán 1000M). Đoạn code này hoàn toàn không có tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK`.
     * *Giải pháp khắc phục:* Buộc phải đọc trực tiếp từ `topology_metadata.json` hoặc cấu hình chuẩn từ `network/config.py`. Nếu thiếu liên kết, phải ném lỗi hoặc gắn nhãn rõ ràng `UNCONFIGURED_CAPACITY`.
  2. **Vi phạm Principle VIII.2 (Silent Fallback Parsing Bandwidth):**
     * *Vị trí code:* [monitor.py#L40, L50, L57, L63, L69](file:///home/pbl4/PBL4/controller/monitor.py#L40)
     * *Phân tích kỹ thuật:* Trong hàm `_parse_bandwidth_str`, khi gặp lỗi parse chuỗi (như giá trị `None` hoặc định dạng sai), hàm âm thầm trả về `100.0` hoặc `1000.0` Mbps mà không làm gián đoạn hay cảnh báo nghiêm túc tới hệ thống.
  3. **Vi phạm Principle VIII.1 & VIII.8 (Hardcoded Fallback Topology Trong Controller Monitor):**
     * *Vị trí code:* [monitor.py#L314-L400](file:///home/pbl4/PBL4/controller/monitor.py#L314-L400) và [monitor.py#L521](file:///home/pbl4/PBL4/controller/monitor.py#L521)
     * *Mã nguồn vi phạm:*
       ```python
       def get_default_fallback_topology(self) -> Dict[str, Any]:
           # Tự sinh 17 switch (s1..s17), 29 links, và 18 hosts với MAC/IP fix cứng:
           switches = [{"dpid": f"{i:016x}", "dpid_int": i, "name": f"s{i}", ...} for i in range(1, 18)]
           hosts_spec = [("00:00:00:00:01:10", ["10.0.1.10"], 1, 1), ...]
           ...
           return {"switches": switches, "links": links, "hosts": hosts, ...}

       # Tại get_raw_topology():
       if not raw_switches:
           ...
           return self.get_default_fallback_topology()
       ```
     * *Phân tích kỹ thuật:* Khi Ryu Controller offline hoặc chưa bật, `get_raw_topology()` tự động trả về `get_default_fallback_topology()` với 34 nodes tĩnh được gán cứng trong code Python. Dữ liệu tĩnh này được `backend_ai/services/topology_service.py` đọc vào, khiến API Backend `/api/network/topology` và Frontend Dashboard luôn vẽ được mạng 34 nút giả mạo dù không có controller nào đang chạy!
     * *Giải pháp khắc phục:* Khi không kết nối được Ryu Controller, phải trả về `switches: [], links: [], hosts: []` kèm cờ `is_live_connected: False` và cảnh báo tường minh, từ chối nạp mạng giả lập.
  4. **Vi phạm Principle VIII.4 & VIII.6 (Mô Hình Trễ Hàng Đợi M/M/1 Heuristic Không Gắn Tag Cảnh Báo):**
     * *Vị trí code:* [monitor.py#L982-L1003](file:///home/pbl4/PBL4/controller/monitor.py#L982-L1003)
     * *Mã nguồn vi phạm:*
       ```python
       # Fallback sang mô hình xếp hàng M/M/1
       utilization = min(0.98, throughput_mbps / max(0.1, link_capacity_mbps))
       queueing_delay = (utilization / max(0.02, 1.0 - utilization)) * 2.0  # ms
       total_latency = base_latency_ms + queueing_delay
       ```
     * *Phân tích kỹ thuật:* Khi chưa có kết quả Active Probing thực tế, code tự tính toán độ trễ hàng đợi bằng công thức M/M/1 với hệ số nhân `* 2.0 ms` (magic number). Đoạn code này hoàn toàn chưa có tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK - [MM1_QUEUE_MODEL]`.

---

#### 1.2. [controller/client.py](file:///home/pbl4/PBL4/controller/client.py) (Mức Độ Rủi Ro: CAO)
* **Vai trò:** Client định kỳ truy vấn Ryu REST API và đẩy JSON telemetry lên `:8000/api/network/telemetry`.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle II & VIII.2 (Gán Tuyến PRIMARY Ảo Khi Mạng Đang Idle):**
     * *Vị trí code:* [client.py#L97-L101](file:///home/pbl4/PBL4/controller/client.py#L97-L101)
     * *Mã nguồn vi phạm:*
       ```python
       # Trường hợp mạng mới khởi tạo chưa có flow cài đặt trên switch:
       # Lấy profile WAN Primary từ topology_metadata.json làm mốc cấu hình ban đầu
       for dev_id, prof in self.wan_profiles.items():
           if not prof["is_backup"]:
               return "PRIMARY", prof["delay"], prof["bw"]
       ```
     * *Phân tích kỹ thuật:* Khi mạng hoàn toàn chưa phát sinh luồng dữ liệu (mạng rảnh rỗi/idle), hàm `detect_active_path_profile()` lại tự tiện trả về tuyến `"PRIMARY"` cùng thông số độ trễ và băng thông của Primary. Điều này vi phạm nguyên tắc mạng rảnh rỗi phải trả về trạng thái rỗng hoặc `"IDLE"` để người dùng phân biệt được luồng đã được thiết lập hay chưa.

---

#### 1.3. [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py) (Mức Độ Rủi Ro: TRUNG BÌNH - CAO)
* **Vai trò:** Đẩy Flow Mod rule (chuyển tuyến WAN, QoS) xuống switch qua Ryu REST API.
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle V & VI (Nguy Cơ Flapping Tuyến Do Hết Hạn Hard Timeout):**
     * *Vị trí code:* [flow_manager.py#L46-L47](file:///home/pbl4/PBL4/controller/flow_manager.py#L46-L47) và [flow_manager.py#L70-L71](file:///home/pbl4/PBL4/controller/flow_manager.py#L70-L71)
     * *Mã nguồn vi phạm:*
       ```python
       def reroute_path(
           self,
           dpid: Any,
           target_port: int,
           match_fields: Optional[Dict[str, Any]] = None,
           priority: int = 200,
           idle_timeout: int = 60,
           hard_timeout: int = 120
       ) -> bool:
       ```
     * *Phân tích kỹ thuật:* Cài đặt `hard_timeout = 120` giây cho flow nắn luồng bẻ tuyến. Trong các kịch bản nghẽn kéo dài (như Scenario 5 - Golden Benchmark kéo dài 190s), khi vượt quá 120s, rule trên switch sẽ tự động bị xóa, luồng sẽ tự động nhảy ngược lại (flap) về tuyến Primary đang nghẽn do Backend AI không có vòng lặp định kỳ gia hạn rule (proactive keep-alive flow renewal).

---

#### 1.4. [network/topo_v1.py](file:///home/pbl4/PBL4/network/topo_v1.py) & [topo_v1.py](file:///home/pbl4/PBL4/topo_v1.py) (Mức Độ Rủi Ro: TRUNG BÌNH)
* **Vai trò:** Script Mininet dựng 17 Switch OVS, 17 Hosts và cấu hình băng thông TCLink thực tế.
* **Dạng rủi ro:** Phải đảm bảo 100% các giá trị băng thông (50M cho WAN2, 10M cho WAN3, 20M cho WAN1) khớp từng bit với `backend_ai/config/topology_metadata.json` và `network/config.py` để tránh hiện tượng Mininet nghẽn ở một ngưỡng nhưng Backend AI lại phán đoán ở ngưỡng khác.

#### 1.5. [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py) & [controller/ryu_app_strategy.py](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py) (Mức Độ Rủi Ro: CAO)
* **Vai trò:** Ứng dụng điều khiển SDN nòng cốt (LLDP Discovery, ARP Proxy, Multi-switch BFS/Dijkstra Routing, Active Probing Engine).
* **Các vi phạm Hiến pháp:**
  1. **Vi phạm Principle V (Observation Window & Timing Alignment - Cumulative Loss Bias):**
     * *Vị trí code:* [ryu_app.py#L552](file:///home/pbl4/PBL4/controller/ryu_app.py#L552) và [ryu_app.py#L665](file:///home/pbl4/PBL4/controller/ryu_app.py#L665)
     * *Mã nguồn vi phạm:*
       ```python
       # Tính Loss %:
       sent = stat.get("sent", 1)
       stat["loss_pct"] = round(max(0.0, (sent - stat["recv"]) / float(sent) * 100.0), 2)
       ```
     * *Phân tích kỹ thuật:* Biến `sent` và `recv` được cộng dồn tích lũy vĩnh viễn từ khi Controller khởi chạy mà không có cửa sổ trượt (sliding window) như `rtt_list`. Hậu quả: Nếu có một sự cố đứt cáp hoặc nghẽn tạm thời làm rớt 3 gói probe, thì trong suốt thời gian dài sau đó (khi mạng đã phục hồi hoàn toàn), `loss_pct` vẫn luôn bị kẹt ở mức dương (`(sent - recv) > 0`) chứ không bao giờ trở về 0.00%. Tỷ lệ rơi gói bị bóp méo, không phản ánh trạng thái tức thời của mạng.
     * *Giải pháp khắc phục:* Áp dụng sliding window kích thước 20 mẫu cho cả `sent` và `recv` để tính tỷ lệ rơi gói trong cửa sổ 60 giây gần nhất thay vì tích lũy toàn bộ vòng đời tiến trình.

#### 1.6. [controller/baseline_controller.py](file:///home/pbl4/PBL4/controller/baseline_controller.py) & [controller/baseline_least_loaded_controller.py](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py)
* **Vai trò:** Controller đối chứng Baseline 0 (Static OSPF/Dijkstra) và Baseline 1 (Least-Loaded Dynamic).
* **Dạng rủi ro:** Cần đảm bảo thuật toán tính đường đi phản ánh đúng trạng thái tải thực tế từ Port Stats của Ryu mà không dùng trọng số giả định.

#### 1.7. [network/traffic_generator.py](file:///home/pbl4/PBL4/network/traffic_generator.py) & [network/scenario_engine.py](file:///home/pbl4/PBL4/network/scenario_engine.py)
* **Vai trò:** Sinh tiến trình `iperf3` và `ping` thực tế trên các host Mininet theo kịch bản YAML.
* **Dạng rủi ro:** Đảm bảo toàn bộ lưu lượng sinh ra từ tiến trình hệ điều hành (OS Process), không can thiệp giả lập bitrate trong bộ nhớ.

---

### TẦNG KỊCH BẢN & ĐIỀU KHIỂN HỆ THỐNG
Các file này quy định trực tiếp lưu lượng mạng thực sự được tiêm vào tầng Mininet:

* [scenarios/scenario_1_normal_traffic.yaml](file:///home/pbl4/PBL4/scenarios/scenario_1_normal_traffic.yaml) — Tải nền bình thường.
* [scenarios/scenario_2_peak_hours.yaml](file:///home/pbl4/PBL4/scenarios/scenario_2_peak_hours.yaml) — Giờ cao điểm đa luồng & chiều về Downstream.
* [scenarios/scenario_3_network_congestion.yaml](file:///home/pbl4/PBL4/scenarios/scenario_3_network_congestion.yaml) — Quá tải và nghẽn mạng WAN.
* [scenarios/scenario_4_link_failure.yaml](file:///home/pbl4/PBL4/scenarios/scenario_4_link_failure.yaml) — Đứt cáp quang s12-s16 và phục hồi.
* [scenarios/scenario_5_ai_rerouting_benchmark.yaml](file:///home/pbl4/PBL4/scenarios/scenario_5_ai_rerouting_benchmark.yaml) — Golden Benchmark đối chứng 190s.
* [Makefile](file:///home/pbl4/PBL4/Makefile) — Quản lý lệnh khởi chạy đồng bộ 5 terminal và điều phối mở rộng băng thông động (`make case-3`).

---

### TẦNG KIỂM THỬ XÁC MINH GROUND TRUTH (VERIFICATION SUITE)
Các file kiểm thử dùng để phát hiện sai lệch số liệu giữa Mininet ground truth và Telemetry hiển thị:

* [tests/test_telemetry_accuracy.py](file:///home/pbl4/PBL4/tests/test_telemetry_accuracy.py) & [tests/verify_telemetry_accuracy.py](file:///home/pbl4/PBL4/tests/verify_telemetry_accuracy.py) — So khớp băng thông Ryu đo được với iperf3 thực.
* [tests/test_topology_service.py](file:///home/pbl4/PBL4/tests/test_topology_service.py) — Kiểm tra khám phá đồ thị mạng không bị fallback.
* [tests/test_path_tracer.py](file:///home/pbl4/PBL4/tests/test_path_tracer.py) — Kiểm tra tính trung thực của truy vết flow hop-by-hop.
* [tests/test_raw_topology.py](file:///home/pbl4/PBL4/tests/test_raw_topology.py) — Kiểm tra tính nguyên vẹn dữ liệu thô từ Ryu REST.
* [tests/run_baseline_comparison_benchmark.py](file:///home/pbl4/PBL4/tests/run_baseline_comparison_benchmark.py) — Benchmark định lượng không phụ thuộc mock.
* [tests/test_scenario_engine.py](file:///home/pbl4/PBL4/tests/test_scenario_engine.py) — Kiểm tra tính toàn vẹn khi nạp kịch bản.
* [tests/test_passive_monitoring.py](file:///home/pbl4/PBL4/tests/test_passive_monitoring.py) — Kiểm tra đo đạc thụ động qua port stats.
* [tests/test_baseline_controller.py](file:///home/pbl4/PBL4/tests/test_baseline_controller.py) & [tests/test_baseline_least_loaded.py](file:///home/pbl4/PBL4/tests/test_baseline_least_loaded.py) — Kiểm thử các controller đối chứng.
* [tests/test_ryu_strategy_pattern.py](file:///home/pbl4/PBL4/tests/test_ryu_strategy_pattern.py) — Kiểm thử tính tương thích cơ chế strategy.

---

## 4. Năm Điểm Cắt Đứt / Làm Sai Lệch Luồng Dữ Liệu Thực Toàn Hệ Thống

Trong toàn bộ chuỗi truyền dẫn 3 tầng, 5 vị trí sau đây là nơi dữ liệu ground truth bị biến dạng hoặc đánh tráo nghiêm trọng nhất:

1. **Phạm Vi Đo Đạc Bottleneck Bị Trộn Lẫn Toàn Mạng (`backend_ai/api/routes.py`):**  
   Lấy `max_bandwidth_mbps` của 17 switch gán cho tải đường truyền WAN Primary `s12-eth3`, khiến lưu lượng mạng nội bộ Core làm kích hoạt bẻ tuyến WAN sai mục đích (Vi phạm Principle VI).
2. **Next.js Proxy Nuốt Lỗi & Kích Hoạt Offline Fallback (`frontend/src/app/api/network/route.ts`):**  
   Khi FastAPI Backend có độ trễ hoặc lỗi mạng, proxy tự động gắp `simulator.getState()` hoặc `defaultTopology` đắp vào, làm người dùng tưởng mạng vẫn đang thông suốt.
3. **Hardcode Trạng Thái Kết Nối & Switch Count (`backend_ai/api/routes.py`):**  
   Tự động gán `active_switches = 17` và `is_controller_connected = True` khi có client gọi `/telemetry`, che giấu hoàn toàn sự cố Ryu Controller ngắt kết nối.
4. **Hardcode Fallback Capacities Theo Số Switch (`controller/monitor.py`):**  
   Tự gán băng thông 1000M, 50M, 20M, 10M dựa trên số hiệu switch thay vì đọc cấu hình metadata chuẩn (Vi phạm Principle VIII.1 & VIII.8).
5. **Gán Nhãn Tuyến Đang Hoạt Động Khi Mạng Idle (`controller/client.py`):**  
   Mạng rảnh rỗi chưa có gói tin thực tế nào đi qua nhưng hệ thống vẫn tự động gán nhãn `"PRIMARY"` kèm độ trễ và băng thông danh định thay vì thông báo trung thực mạng đang ở trạng thái rỗng (`IDLE`).
