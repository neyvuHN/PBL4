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
Tầng trung tâm nhận số liệu telemetry từ SDN Controller, xử lý AI inference, tổng hợp đồ thị Topo động và phân phối xuống Frontend qua REST / WebSocket.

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

---

### TẦNG 1: MININET & RYU SDN CONTROLLER (DATA PLANE & CONTROL PLANE)
Nơi sinh tải thực, chuyển tiếp gói tin thực trên Switch OpenFlow, đo đạc Port Stats và gửi lên Backend.

#### 1.1. Telemetry Client & Thu Thập Chỉ Số
* [controller/client.py](file:///home/pbl4/PBL4/controller/client.py)  
  * **Vai trò:** Client định kỳ truy vấn Ryu REST API và đẩy JSON telemetry lên `:8000/api/network/telemetry`.
  * **Dạng rủi ro:** Hàm `detect_active_path_profile()` tự động gán đường mặc định `"PRIMARY"` khi không tìm thấy flow cài đặt trên switch (vi phạm quy định mạng idle phải trả về `[]`).
* [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py)  
  * **Vai trò:** Thư viện giao tiếp Ryu REST (`/stats/port`, `/stats/flow`, `/v1.0/topology/switches`).
  * **Dạng rủi ro:** Chứa nhiều khối `except: pass` hoặc trả về 0.0 khi REST API lỗi, có nguy cơ che giấu việc Ryu không phản hồi.

#### 1.2. Flow Manager & Controller Logic
* [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py)  
  * **Vai trò:** Đẩy Flow Mod rule (chuyển tuyến WAN, QoS) xuống switch qua Ryu REST API.
  * **Dạng rủi ro:** Hardcode `match_fields = {"in_port": 1}` mặc định; cần kiểm tra báo lỗi trung thực khi lệnh flow mod thất bại.
* [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py)  
  * **Vai trò:** Ứng dụng điều khiển SDN chính chạy trên ryu-manager (LLDP discovery, ARP learning, packet-in handling).
  * **Dạng rủi ro:** Rà soát xem có switch port nào bị hardcode hoặc flow path nào bị ép cứng bỏ qua thuật toán động.
* [controller/ryu_app_strategy.py](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py)  
  * **Vai trò:** Phiên bản nâng cao áp dụng Strategy Pattern cho phép chuyển đổi linh hoạt các giải thuật định tuyến.
* [controller/baseline_controller.py](file:///home/pbl4/PBL4/controller/baseline_controller.py) & [controller/baseline_least_loaded_controller.py](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py)  
  * **Vai trò:** Controller đối chứng Baseline 0 (Dijkstra/OSPF) và Baseline 1 (Least-Loaded Dynamic).
* [controller/routing/base.py](file:///home/pbl4/PBL4/controller/routing/base.py), [dijkstra.py](file:///home/pbl4/PBL4/controller/routing/dijkstra.py), [least_loaded.py](file:///home/pbl4/PBL4/controller/routing/least_loaded.py)  
  * **Vai trò:** Các thuật toán tính toán đường đi trên đồ thị mạng Ryu.

#### 1.3. Mininet Topology & Công Cụ Sinh Tải
* [network/topo_v1.py](file:///home/pbl4/PBL4/network/topo_v1.py) & [topo_v1.py](file:///home/pbl4/PBL4/topo_v1.py)  
  * **Vai trò:** Khởi tạo mạng Mininet 17 switch OVS và 17 host, thiết lập băng thông và độ trễ TCLink thực tế.
  * **Dạng rủi ro:** Phải bảo đảm hoàn toàn đồng nhất với `topology_metadata.json`, tránh việc Mininet chạy một đằng nhưng Backend/Frontend hiển thị một nẻo.
* [network/config.py](file:///home/pbl4/PBL4/network/config.py)  
  * **Vai trò:** Tệp cấu hình mạng tập trung (IP Controller, dpid, port constants).
* [network/traffic_generator.py](file:///home/pbl4/PBL4/network/traffic_generator.py)  
  * **Vai trò:** Sinh tiến trình `iperf3` và `ping` thực tế trên các host Mininet.
  * **Dạng rủi ro:** Phải đảm bảo sinh tải thực tế qua tiến trình OS, không dùng hàm giả lập tốc độ.
* [network/scenario_engine.py](file:///home/pbl4/PBL4/network/scenario_engine.py)  
  * **Vai trò:** Đọc kịch bản YAML và điều phối vòng đời luồng mạng Mininet.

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

## 4. Ba Điểm "Cắt Đứt" Luồng Dữ Liệu Thực Cần Lưu Ý
Trong quá trình rà soát, 3 vị trí sau đây là nơi dữ liệu thực bị "đánh tráo" nhiều nhất trước khi đến mắt người dùng:
1. **Next.js Route Proxy Handler (`frontend/src/app/api/network/route.ts` & `topology/route.ts`):**  
   Khi backend có độ trễ hoặc lỗi kết nối, proxy lập tức trả về `simulator` state và `defaultTopology` thay vì hiển thị thông báo lỗi mạng cho người dùng.
2. **Frontend Simulator Engine (`frontend/src/lib/simulator.ts`):**  
   Chứa toàn bộ các thuật toán sinh số liệu giả (sine wave, noise, random bandwidth) phục vụ buổi báo cáo ý tưởng.
3. **Trạng Thái Idle Mạng Ở Controller Client (`controller/client.py` & `backend_ai/api/websocket.py`):**  
   Khi mạng không có lưu lượng, thay vì thông báo trung thực là danh sách luồng rỗng (`[]`), code lại tự động fallback về gán nhãn `"PRIMARY"` kèm latency/bandwidth danh định.
