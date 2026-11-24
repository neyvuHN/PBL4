# DANH MỤC CÁC VẤN ĐỀ KIẾN TRÚC & NỢ KỸ THUẬT CẦN REFACTOR

> **Tài liệu kiểm toán kiến trúc:** Ghi nhận toàn bộ các phát hiện về sự bất hợp lý trong thiết kế, ranh giới phân tầng, điểm gãy API, sự trùng lặp luồng dữ liệu và bất đồng nhất thuật toán được khám phá trong quá trình khảo sát hệ thống PBL4.
> **Mục đích:** Đóng băng các nợ kỹ thuật (Technical Debt) để làm kim chỉ nam tái cấu trúc (Refactor) toàn diện hệ thống. Phần chi tiết từng vấn đề được **sắp xếp chuẩn xác theo đúng thứ tự các bước thực hiện từ dưới lên (Bottom-Up Step-by-Step)** để đội ngũ kỹ sư triển khai tuần tự mà không gây lỗi dây chuyền.

---

## 0. SO SÁNH CẤU TRÚC TỔ CHỨC & TRUYỀN NHẬN DỮ LIỆU (DATA FLOW ARCHITECTURE)

### 0.1. Cấu Trúc Hiện Tại (Trước Refactor - Trùng Lặp & Xung Đột Luồng)

```mermaid
flowchart TD
    subgraph Data_Plane [Mininet Data Plane]
        MN_SW[17 OVS Switches]
    end

    subgraph Control_Plane [Ryu SDN Controller :8080]
        RYU[ryu_app.py / baseline_*.py]
        OF_REST[ofctl_rest: /stats/port, /stats/flow]
        RYU --> OF_REST
    end

    subgraph Dual_Ingestion_Conflict [XUNG ĐỘT 2 NGUỒN NẠP TELEMETRY]
        CLIENT["controller/client.py (Daemon PUSH chu kỳ 1.0s)<br/>- Monitor.get_network_telemetry()<br/>- Tự parse metadata<br/>- HTTP POST /api/network/telemetry"]
        POLL_LOOP["routes.py: ryu_polling_loop() (PULL chu kỳ 0.5s)<br/>- Monitor.get_network_telemetry()<br/>- Đọc system_state['history']<br/>- Đánh cờ né 2.5s (Patchy Workaround)"]
    end

    subgraph Backend_Fat_Router [FastAPI Backend AI :8000]
        STATE[("Biến toàn cục system_state (Dict)<br/>* Data Race giữa Main Event Loop & ThreadPool *")]
        ROUTER["backend_ai/api/routes.py (Fat Router 665 lines)<br/>- Vừa làm REST API<br/>- Vừa chạy ryu_polling_loop<br/>- Vừa bóc tách 5-tuple luồng voi<br/>- Vừa gọi FlowManager nắn tuyến"]
        PRED["AI TrafficPredictor (LSTM / Heuristic)"]
        POLICY["AutonomousPolicyEngine (Hàm Cost riêng biệt)"]
        WS["WebSocket /ws/telemetry"]
    end

    subgraph Frontend_Presentation [Web NOC Next.js :3000]
        UI[Dashboard Web NOC]
    end

    MN_SW -->|OpenFlow 1.3 TCP:6653| RYU
    OF_REST -->|HTTP GET /stats/* (Quét 17 switch)| CLIENT
    OF_REST -->|HTTP GET /stats/* (Quét 17 switch)| POLL_LOOP

    CLIENT -->|HTTP POST: PUSH 1.0s (Mù top_flows, offline ảo)| STATE
    POLL_LOOP -->|Direct Ingestion: PULL 0.5s| STATE

    STATE <-->|Đọc / Ghi history không có Lock| PRED
    STATE <-->|Đọc / Ghi trạng thái nắn luồng| POLICY

    ROUTER -->|Trích xuất snapshot| STATE
    WS -->|Lấy snapshot từ routes.py| UI
    ROUTER -->|REST JSON| UI
```

> **Hạn chế cấu trúc hiện tại:**
> 1. **Hai tiến trình cùng cào dữ liệu từ 1 Ryu:** Gây lãng phí CPU, gửi 34 HTTP req/s sang Ryu.
> 2. **Xung đột 2 nguồn nạp (Dual Ingestion):** Chuỗi `system_state["history"]` bị ghi đè hỗn loạn, méo mó nhịp thời gian nuôi mô hình AI.
> 3. **Fat Router & Data Race:** `routes.py` vừa làm Controller vừa làm Producer; các worker threads (`def`) và event loop (`async def`) đọc ghi đồng thời vào một biến từ điển toàn cục mà không có Lock.

---

### 0.2. Cấu Trúc Đích Sau Refactor (Chuẩn Hóa Phân Tầng & Luồng PULL Duy Nhất)

```mermaid
flowchart TD
    subgraph Data_Plane [Mininet Data Plane]
        MN_SW[17 OVS Switches]
    end

    subgraph Control_Plane [Ryu SDN Controller :8080]
        RYU[controller/ryu_app.py / baseline_*.py]
        SUM_API["API Mới: /v1.0/telemetry/summary (Bước 7)<br/>Tính sẵn Delta Mbps, RTT, Loss tại Ryu Core"]
        RYU --> SUM_API
    end

    subgraph SDN_Adapters [backend_ai/adapters/sdn/ (Bước 4)]
        ADAPTER_MON["controller_monitor.py (Kèm Retry Backoff)<br/>- Ưu tiên gọi /telemetry/summary (1 req duy nhất)<br/>- Hấp thụ logic tìm bottleneck_dpid từ client.py"]
        ADAPTER_FM["flow_manager.py (Kèm Retry Backoff)<br/>- Độc quyền quản lý FlowMod OpenFlow 1.3 đối xứng"]
    end

    subgraph Service_Layer [backend_ai/services/ - Phân Định Rõ Ranh Giới (Bước 5)]
        TEL_SVC["TelemetryService (Singleton Thuần Quan Sát)<br/>- Vòng lặp PULL tuần tự không chồng lấn (Interval 0.5s)<br/>- Quản lý quan sát thực tế (BW, Latency, Loss)<br/>- Hấp thụ logic nhận diện IDLE từ client.py<br/>- Cấp phát Clean Atomic Telemetry Snapshot"]
        
        AI_PRED_SVC["PredictionService / TrafficPredictor (Bước 5.1)<br/>- Nhận chuỗi lịch sử từ Telemetry deque<br/>- Suy luận LSTM / Trend Heuristic<br/>- Xuất PredictionSnapshot kèm horizon & confidence"]
        
        ORCH_ENGINE["AutonomousPolicyEngine & SteeringService (Bước 5.2 & Bước 6)<br/>- Tiếp nhận cả Telemetry Snapshot & Prediction Snapshot<br/>- Đánh giá max_bw = max(current_bw, predicted_bw)<br/>- Tra cứu Cost(p) từ cost_math.py (Bước 3)<br/>- Ra lệnh nắn tuyến Forward/Reverse qua flow_manager"]
        
        TOPO_SVC["TopologyService: Chuyên trách đồ thị mạng & Path Discovery"]
        CORE_MATH["backend_ai/decision/cost_math.py (Bước 3 - SSOT Math)"]
    end

    subgraph Presentation_Layer [Thin Router & WebSocket (Bước 6)]
        THIN_ROUTES["backend_ai/api/routes.py (Thin Router Async 100%)<br/>- Chỉ validate schema Pydantic<br/>- Delegate trực tiếp sang TelemetryService / Orchestration<br/>- POST /telemetry chỉ giữ làm Mock Unit Test"]
        WS["backend_ai/api/websocket.py: Lấy Clean Snapshot từ TelemetryService & Prediction"]
    end

    subgraph Frontend_Presentation [Web NOC Next.js :3000]
        UI[Dashboard Web NOC]
    end

    MN_SW -->|OpenFlow 1.3 TCP:6653| RYU
    SUM_API -->|1 Request / Chu kỳ 0.5s| ADAPTER_MON

    ADAPTER_MON -->|Telemetry thực tế| TEL_SVC
    TEL_SVC -->|Lịch sử quan sát sạch| AI_PRED_SVC
    
    TEL_SVC -->|Realtime Snapshot| ORCH_ENGINE
    AI_PRED_SVC -->|Prediction Snapshot| ORCH_ENGINE
    
    ORCH_ENGINE -->|Gọi hàm chuẩn hóa| CORE_MATH
    ORCH_ENGINE -->|FlowMod đối xứng| ADAPTER_FM
    ADAPTER_FM -->|HTTP POST FlowMod (Cookie 100)| RYU

    TEL_SVC -->|Clean Atomic Snapshot| THIN_ROUTES
    TEL_SVC -->|Clean Atomic Snapshot| WS
    AI_PRED_SVC -.->|Prediction Info| WS

    THIN_ROUTES -->|REST JSON Response| UI
    WS -->|WebSocket Push /ws/telemetry| UI
```

> **Quy Chuẩn Ranh Giới & Khắc Phục Các Điểm Trùng Lặp/Ôm Đồm:**
> 1. **Triệt tiêu trùng lặp node `SteeringService`:** `SteeringService` và `AutonomousPolicyEngine` được hợp nhất thành một khối điều phối duy nhất (**Orchestration & Steering Engine**), nhận 2 luồng dữ liệu (Thực tế từ `TelemetryService` và Dự báo từ `PredictionService`).
> 2. **Giải phóng `TelemetryService` khỏi nguy cơ ôm đồm:** 
>    - `TelemetryService` **chỉ thuần túy quản lý quan sát thực tế** (Current BW, Latency, Loss, IDLE state) và cấp phát Atomic Snapshot.
>    - **Không giao** việc dự báo hay đánh giá chính sách cho `TelemetryService`.
> 3. **Ranh giới rõ ràng giữa AI Dự Báo và Quyết Định Điều Phối:**
>    - **AI Predictor:** Chỉ làm nhiệm vụ toán học (Inference dự báo $T+5\text{s}$, tính điểm confidence score, không can thiệp chính sách mạng).
>    - **AutonomousPolicyEngine:** Độc quyền quyết định `REROUTE`/`RESTORE` dựa trên `max(current_bw, predicted_bw)` so với ngưỡng Hysteresis và hàm chi phí `Cost(p)`.
> 4. **Cơ chế vòng lặp PULL tuần tự chống nghẽn (Strict Sequential Polling):**
>    - Dùng cờ `_is_polling` hoặc `asyncio.Lock()`: Nếu một chu kỳ PULL chưa hoàn thành (do Ryu chậm/timeout), **tuyệt đối KHÔNG spawn chu kỳ tiếp theo chồng lấn**.
>    - Khi Ryu mất kết nối: Đánh dấu `is_controller_connected = False`, trả `status = "controller_disconnected"`, đưa `current_bandwidth = 0.0`, không dùng dữ liệu rác.
>    - Khi Ryu phục hồi: Tự động kích hoạt cơ chế `Clean State Recovery` (gỡ bỏ toàn bộ flow reroute mồ côi cookie 100 và trả về trạng thái mặc định sạch).

---

## 1. TỔNG QUAN MA TRẬN CÁC VẤN ĐỀ THEO THỨ TỰ THỰC HIỆN

| Thứ Tự Bước | Vấn Đề Giải Quyết | Mức Độ | Vị Trí Ảnh Hưởng | Người Phụ Trách (Nếu 2 người) |
| :---: | :--- | :---: | :--- | :---: |
| **BƯỚC 1** | **Trùng lặp định nghĩa hàm `invert_match_fields` (Code Duplication)** | DƯ THỪA MÃ | `backend_ai/api/routes.py`, `controller/flow_manager.py` | Người 2 |
| **BƯỚC 2** | **Xung đột 2 nguồn nạp Telemetry & Khai tử `client.py` thừa** (DONE) | RỦI RO CAO | `backend_ai/api/routes.py`, `controller/client.py` | Người 1 & Người 2 |
| **BƯỚC 3** | **Bất đồng nhất thuật toán Cost-Based giữa Backend và Controller** | CRITICAL (MATH) | `backend_ai/decision/policy.py`, `controller/routing/cost_based.py` | Người 1 & Người 2 |
| **BƯỚC 4** | **Nhập nhằng ranh giới thư mục `controller/` & Thêm Retry** (DONE) | PHÂN TẦNG | `controller/monitor.py`, `flow_manager.py` | Người 1 |
| **BƯỚC 5** | **Thiếu `TelemetryService` tập trung & Data Race trên `system_state`** | CONCURRENCY | `backend_ai/services/`, `backend_ai/api/routes.py` | Người 2 |
| **BƯỚC 6** | **Tầng API Router (`routes.py`) ôm đồm quá nhiều trách nhiệm (Fat Router)** | VI PHẠM SRP | `backend_ai/api/routes.py`, `backend_ai/main.py` | Người 2 |
| **BƯỚC 7** | **Thiếu API đo đạc bậc cao giữa Ryu Controller & Backend AI** | KIẾN TRÚC CAO | `controller/ryu_app.py`, `controller/monitor.py` | Người 1 |
| **BƯỚC 8** | **Phân mảnh bộ nhớ đệm & Trùng lặp nạp Metadata (Redundant Metadata Parsing)** | VI PHẠM SSOT/DRY | `controller/monitor.py`, `backend_ai/services/topology_service.py` | Người 1 & Người 2 |
| **BƯỚC 9** | **Khởi tạo Singleton sớm ở cấp độ Module (Eager Module-Level Singletons)** | THIẾU DI / COUPLING | `backend_ai/api/routes.py`, `backend_ai/decision/policy.py`, `backend_ai/ai/predictor.py` | Người 2 |
| **BƯỚC 10** | **Nghẽn Blocking I/O (`requests`) trong FastAPI & Tràn Connection Pool** | HIỆU NĂNG / I/O | `controller/monitor.py`, `controller/flow_manager.py` | Người 1 |
| **BƯỚC 11** | **Lạm dụng `print()` mộc và thiếu Structured Logging đồng bộ** | OBSERVABILITY | `backend_ai/api/routes.py`, `backend_ai/ai/predictor.py`, `controller/ryu_app.py` | Người 2 |

---

## 2. CHI TIẾT TỪNG VẤN ĐỀ THEO ĐÚNG THỨ TỰ CÁC BƯỚC THỰC HIỆN

---

### BƯỚC 1: Xóa Bỏ Định Nghĩa Hàm `invert_match_fields` Trùng Lặp (Code Duplication) (DONE)
* **Vị trí ảnh hưởng:** `backend_ai/api/routes.py#L72-L116` và `controller/flow_manager.py#L26-L70`.
* **Hiện trạng bất hợp lý:**
  * Tại `routes.py#L25`, mã nguồn đã import:
    `from controller.flow_manager import FlowManager, invert_match_fields`
  * Tuy nhiên ngay bên dưới, tại `routes.py#L72-L116`, toàn bộ hàm `invert_match_fields` dài hơn 44 dòng lại được copy-paste và định nghĩa lại một lần nữa.
  * Hậu quả: Vi phạm nguyên tắc DRY (Don't Repeat Yourself), gây dư thừa mã và rủi ro phân hóa logic (divergence) nếu một bên được cập nhật bổ sung trường match mà bên kia bị bỏ sót.
* **Cần làm gì cụ thể:**
  1. Xóa bỏ hoàn toàn khối định nghĩa hàm `def invert_match_fields(...)` trùng lặp tại `routes.py#L72-L116`.
  2. Sử dụng trực tiếp hàm `invert_match_fields` chuẩn mực đã được import từ `controller.flow_manager` tại dòng 25.
* **Thứ tự thực hiện:** **BƯỚC 1** (Quick Win - làm ngay đầu tiên).
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Không phụ thuộc vào bất kỳ bước nào khác.
  * *Ảnh hưởng sau:* Ảnh hưởng nội bộ các lệnh nắn tuyến đối xứng trong `routes.py`. Rủi ro 0% vì hai hàm có cùng chữ ký và cùng mã nguồn.

---

### BƯỚC 2: Thống Nhất Luồng Nạp PULL, Khai Tử `client.py` & Chuẩn Hóa `POST /telemetry` (DONE)
* **Vị trí ảnh hưởng:** `controller/client.py`, `backend_ai/api/routes.py#L240-L245`, `backend_ai/api/routes.py#L489-L520`, `Makefile#L31,#L84`, `tests/test_phase4_telemetry_scenario.py`.
* **Hiện trạng bất hợp lý:**
  * Có 2 cơ chế thu thập dữ liệu độc lập cùng ghi đè vào một biến toàn cục `system_state`:
    1. Vòng lặp nền `ryu_polling_loop()` (chu kỳ 0.5s) truy vấn trực tiếp Ryu REST API (PULL).
    2. Daemon `controller/client.py` (chu kỳ 1.0s) truy vấn Ryu rồi gửi HTTP POST vào endpoint `/api/network/telemetry` (PUSH).
  * Cả hai nơi cùng gọi `.append(bw)` vào `system_state["history"]` và cùng kích hoạt `policy_engine.evaluate()`, gây nguy cơ méo mó chuỗi thời gian AI và Route Flapping (xung đột nắn tuyến).
  * Hiện tại đang xử lý tạm bợ bằng cờ nhường quyền heartbeat (`last_external_telemetry_time` chênh lệch 2.5s).
  * Khi nhận dữ liệu từ `client.py` qua `POST /telemetry`: Endpoint này chỉ nhận `bandwidth_mbps`, `latency_ms`, `packet_loss` và `active_path_id`. Nó hoàn toàn **không cập nhật `status = "online"` hay `is_controller_connected = True`**, cũng **không hề có thông tin `top_flows`** (mù thông tin luồng voi).
* **Cần làm gì cụ thể:**
  1. **Hấp thụ 2 logic khác biệt hữu ích của `client.py` (Không tạo file riêng thừa thãi):**
     - **Logic xác định Switch cổ chai (`bottleneck_dpid`):** Đẩy vào `ControllerMonitor` (`monitor.py`). Thêm hàm `get_bottleneck_switch(path_links)` quét cổng có `% util` cao nhất trên tuyến từ `port_utilization_map` đã có sẵn.
     - **Logic nhận diện mạng rảnh rỗi (`IDLE`):** Đẩy vào `TelemetryService` (`telemetry_service.py`). Khi không có active routes hoặc `current_bandwidth == 0.0`, tự động gán `active_path_id = "IDLE"`.
  2. **Xóa bỏ hoàn toàn tiến trình `controller/client.py`**: Di chuyển vào `backup/client.py` (hoặc lưu trữ kiểm thử) và cập nhật `tests/test_phase4_telemetry_scenario.py` sang kiểm thử trực tiếp logic tính toán của `TopologyService` và `ControllerMonitor` trên cấu hình đồ thị mạng thật (Tuyệt đối không dùng mock data, tuân thủ nghiêm ngặt Principle VIII); loại bỏ target `make client` trong `Makefile`.
  3. **Thống nhất 100% mô hình PULL duy nhất**: Trong `routes.py#L240-L245`, xóa bỏ biến `last_external_telemetry_time` và đoạn rẽ nhánh `await asyncio.sleep(0.5); continue`. Vòng lặp `ryu_polling_loop` chạy liên tục, nhịp nhàng 0.5s.
  4. **Chuẩn hóa endpoint `POST /telemetry`**: Đóng vai trò là cổng tiếp nhận telemetry chuẩn hóa từ các agent/probe đo đạc ngoại vi (External Telemetry Probe Ingestion). Khi tiếp nhận dữ liệu telemetry hợp lệ từ bên ngoài, tự động cập nhật:
     ```python
     system_state["status"] = "online"
     system_state["is_controller_connected"] = True
     ```
* **Thứ tự thực hiện:** **BƯỚC 2**.
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Sau Bước 1.
  * *Ảnh hưởng sau:* Bớt đi 1 tiến trình vận hành (loại bỏ SPOF), đảm bảo chuỗi thời gian nuôi mô hình AI đều đặn đúng nhịp 0.5s và Dashboard Frontend không bị hiện tượng offline ảo. Đồng thời cập nhật `tests/test_phase4_telemetry_scenario.py` và `Makefile` để không bị đứt gãy.

---

### BƯỚC 3: Đồng Nhất Hóa Thuật Toán Cost-Based Giữa Backend và Controller (Math Divergence) (DONE)
* **Vị trí ảnh hưởng:** `backend_ai/decision/policy.py#L133-L200` và `controller/routing/cost_based.py#L120-L160`.
* **Hiện trạng bất hợp lý:**
  * Cả Backend (`policy.py`) và Controller (`cost_based.py`) đều triển khai thuật toán tính chi phí đường truyền đa mục tiêu:
    $$\text{Cost}(p) = \alpha \cdot U_p + \beta \cdot D'_p + \gamma \cdot L_p$$
  * Nhưng mã nguồn ở 2 nơi đang bị **lệch pha toán học nghiêm trọng**:
    1. **Tải $U_p$:** Bên Backend khi $U > 1.0$ có nhân hệ số phạt quá tải $\times 5.0$, bên Controller thì không (giữ nguyên $U$ tuyến tính).
    2. **Độ trễ $D'_p$:** Bên Backend chuẩn hóa theo trần SLA ($D / \text{SLA}$) và phạt $\times 2.0$ khi vượt trần SLA, bên Controller lại chuẩn hóa theo tổng trễ tham chiếu topo ($D / \text{denom\_delay}$) và không có phạt SLA.
    3. **Mất gói $L_p$:** Bên Backend lấy Max Loss của điểm nghẽn ($\max(\text{loss})$), bên Controller lại tính xác suất nhân nối tiếp toàn tuyến ($1 - \prod (1 - L_i)$).
  * Hậu quả: Khi chạy benchmark đối chứng giữa Đề tài (Backend AI) và Baseline 2 (Controller Cost-Based), kết quả mất tính khách quan khoa học vì 2 bên dùng 2 công thức tính điểm khác nhau.
* **Cần làm gì cụ thể:**
  1. Tạo module toán học dùng chung duy nhất (Core Math SSOT): `backend_ai/decision/cost_math.py`.
  2. Đóng gói hàm chuẩn hóa:
     ```python
     def compute_multi_objective_cost(
         utilization: float,
         delay_ms: float,
         loss_pct: float,
         alpha: float,
         beta: float,
         gamma: float,
         sla_delay_ms: float
     ) -> float:
         ...
     ```
  3. Cả `policy.py` và `cost_based.py` đều import và gọi chung hàm này. Controller nạp số đo quá khứ, Backend nạp số đo dự đoán tương lai của AI.
* **Thứ tự thực hiện:** **BƯỚC 3**.
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Có thể làm độc lập ngay sau Bước 2.
  * *Ảnh hưởng sau:* Ảnh hưởng trực tiếp tới quyết định chọn đường của cả `AutonomousPolicyEngine` và `BaselineCostBasedController`. Đảm bảo tính nhất quán khoa học 100% cho các bài kiểm thử Benchmark.

---

### BƯỚC 4: Chuẩn Hóa Ranh Giới Thư Mục `controller/` & Thêm Cơ Chế Retry cho Adapters (DONE)
* **Vị trí ảnh hưởng:** `controller/monitor.py`, `controller/flow_manager.py`.
* **Hiện trạng bất hợp lý:**
  * Thư mục `controller/` hiện đang chứa lẫn lộn mã của 2 tiến trình chạy độc lập:
    - Mã chạy **bên trong tiến trình Ryu Controller (Control Plane)**: `ryu_app.py`, `baseline_controller.py`, `routing/`.
    - Mã chạy **bên trong tiến trình FastAPI Backend AI (Application Plane)**: `monitor.py` (`ControllerMonitor`), `flow_manager.py` (`FlowManager`).
    - Gây khó hiểu cho người đọc code và vi phạm tính đóng gói phân tầng.
  * Các session gọi HTTP sang Ryu (`requests.Session()`) chưa được cấu hình cơ chế retry có backoff khi gặp lỗi mạng tạm thời (Transient Errors).
* **Cần làm gì cụ thể:**
  1. Tạo thư mục mới: `backend_ai/adapters/sdn/` kèm `__init__.py`.
  2. Di chuyển các file Adapter của Backend sang đúng thư mục:
     - `controller/monitor.py` $\to$ `backend_ai/adapters/sdn/controller_monitor.py`
     - `controller/flow_manager.py` $\to$ `backend_ai/adapters/sdn/flow_manager.py`
  3. Cấu hình `HTTPAdapter` có retry cho `self.session`:
     ```python
     retries = Retry(total=2, backoff_factor=0.1, status_forcelist=[502, 503, 504])
     self.session.mount("http://", HTTPAdapter(max_retries=retries))
     ```
  4. **Tạo tệp Shim tương thích ngược tại vị trí cũ (BẮT BUỘC ĐỂ KHÔNG GÃY MÃ):**
     - Tại `controller/monitor.py`:
       ```python
       from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor, _parse_dpid
       __all__ = ["ControllerMonitor", "_parse_dpid"]
       ```
     - Tại `controller/flow_manager.py`:
       ```python
       from backend_ai.adapters.sdn.flow_manager import FlowManager, invert_match_fields
       __all__ = ["FlowManager", "invert_match_fields"]
       ```
  5. Thư mục `controller/` chỉ giữ lại duy nhất mã nguồn của ứng dụng Ryu Controller (`ryu_app.py`, `routing/`).
  > [!NOTE] **Lý do giữ Shim tạm thời & Lịch trình xóa vĩnh viễn:**
  > - Hai tệp Shim này đóng vai trò là "cầu nối chuyển tiếp an toàn" (Strangler Fig Pattern) để tiến trình Ryu Controller (`ryu_app.py`, `routing/base.py` cần `_parse_dpid`) và 207 Unit Tests không bị gãy chéo `ImportError`.
  > - **Lịch trình xóa bỏ triệt để:** Hai tệp Shim này sẽ được **xóa sổ vĩnh viễn tại BƯỚC 8**, sau khi `_parse_dpid` và metadata cache được quy tụ về một nơi duy nhất.
* **Thứ tự thực hiện:** **BƯỚC 4**.
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Sau Bước 2 và 3.
  * *Ảnh hưởng sau:* Tất cả các file import `ControllerMonitor` và `FlowManager` (nhờ có Shim nên không bị lỗi `ImportError` ở bất kỳ đâu).

---

### BƯỚC 5: Xây Dựng `TelemetryService` Tập Trung & Triệt Tiêu Data Race Trên `system_state` (DONE)
* **Trạng thái:** ĐÃ HOÀN THÀNH TRIỆT ĐỂ (DONE).
* **Kết quả thực hiện:**
  - Đã xây dựng `TelemetryService` tại `backend_ai/services/telemetry_service.py` tách bạch 100% ranh giới Quan sát thực tế (Telemetry Observer) khỏi Dự báo AI và Điều phối chính sách:
    1. **Strict Sequential Execution & Overlapping Protection:** Bảo vệ bằng cờ `_is_polling`. Khi một chu kỳ PULL chưa hoàn tất (do I/O chậm hoặc timeout), tick tiếp theo sẽ tự động skip để ngăn chặn tích lũy hay nghẽn event loop/threads.
    2. **Deque History:** Lưu lịch sử đo đạc bằng `collections.deque(maxlen=20)` an toàn luồng tự nhiên.
    3. **Zero Stale Data on Disconnect:** Khi mất kết nối Ryu, lập tức gán `current_bandwidth = 0.0`, `latency_ms = None`, `packet_loss = None`, `bottleneck_dpid = None`, xóa sạch history bị gián đoạn.
    4. **Clean State Recovery on Reconnect:** Khi Ryu kết nối lại, tự động gọi `flow_manager.clear_all_reroute_flows()` gỡ bỏ toàn bộ flow rule mồ côi và đưa về default path.
    5. **Clean Atomic Snapshot:** Cung cấp `get_latest_snapshot()` có khóa `_state_lock`, phục vụ REST Router và WebSocket streamer không tính lặp đồ thị Dijkstra.
    6. **Decoupled AI Hook:** Kết nối với AI Predictor và Autonomous Policy Engine qua cơ chế hook tự trị (`set_update_hook`).
    7. **PredictionService Contract:** Đã nâng cấp `backend_ai/ai/predictor.py` cung cấp `predict_detailed()` trả về đầy đủ metadata chuỗi thời gian (`timestamp`, `horizon_seconds=5`, `confidence_score` không mock), alias `PredictionService`, và chuẩn hóa Structured Logging.
  - Đã xuất bản `TelemetryService` và `telemetry_service` trong `backend_ai/services/__init__.py`.
  - Đã xuất bản `PredictionService` và `prediction_service` trong `backend_ai/ai/__init__.py`.
  - Đã chuyển giao vòng lặp PULL trong `backend_ai/api/routes.py` và `main.py` sang `telemetry_service`.
  - Toàn bộ 220 tests unit test pass 100% (`tests/test_telemetry_service.py`, `tests/test_predictor.py`).
* **Vị trí ảnh hưởng:** `backend_ai/services/`, `backend_ai/api/routes.py#L208-L370`.
* **Hiện trạng bất hợp lý & Ranh giới trách nhiệm:**
  * Hiện tại `routes.py` đang ôm đồm toàn bộ vòng lặp nạp, tự lưu mảng `history`, tự gọi `predictor_instance.predict`, tự so sánh `policy_engine.evaluate` và tự gọi FlowMod.
  * Nếu dồn toàn bộ các việc này vào `TelemetryService` sẽ biến nó thành một "God Service" mới: vi phạm ranh giới giữa **Thu thập dữ liệu quan sát thực tế**, **Mô hình dự báo AI**, và **Chính sách điều phối mạng**.
  * Cần quy định rõ quyền sở hữu vòng lặp PULL và các kịch bản bất thường mạng:
    1. **Chống chồng lấn chu kỳ (Overlapping Polling Protection):** Nếu chu kỳ PULL trước đó bị timeout/chậm, chu kỳ sau có bị gọi chồng lên không?
    2. **Chống bão request khi Retry:** HTTPAdapter Retry có làm bùng nổ nhiều request đồng thời lên Ryu không?
    3. **Hành vi khi Ryu mất kết nối:** Giữ dữ liệu cũ hay đánh dấu mất kết nối?
    4. **Hành vi khi Ryu phục hồi:** Cơ chế Clean State Recovery hoạt động thế nào để không sót flow rác?
* **Cần làm gì cụ thể (Quy tắc thiết kế chuẩn xác):**
  1. **Tách bạch 3 ranh giới trách nhiệm rõ ràng:**
     - **`TelemetryService` (backend_ai/services/telemetry_service.py):** **CHỈ THUẦN TÚY** làm nhiệm vụ quan sát mạng thời gian thực:
       - Vòng lặp PULL tuần tự nhịp 0.5s với cơ chế tuần tự nghiêm ngặt (Strict Sequential Execution): Dùng cờ `_is_polling: bool` (hoặc `asyncio.Lock`). **Nếu một chu kỳ trước chưa hoàn thành (do I/O chậm hoặc timeout), chu kỳ tiếp theo TUYỆT ĐỐI KHÔNG khởi chạy chồng lấn**.
       - Hấp thụ logic nhận diện mạng rảnh rỗi (`IDLE` khi `current_bandwidth == 0.0` hoặc không có active routes).
       - Quản lý mảng lịch sử `history` thực tế bằng `collections.deque(maxlen=20)` an toàn luồng tự nhiên.
       - Cấp phát `Clean Atomic Telemetry Snapshot` cho các Consumer.
     - **`PredictionService` (backend_ai/ai/predictor.py):** Quản lý chuỗi thời gian dự báo:
       - Tách biệt hoàn toàn trạng thái: Dữ liệu dự báo được gắn `timestamp`, `horizon_seconds = 5`, `confidence_score`.
       - Không lưu chung đụng làm bẩn telemetry thực tế.
       - Khi mô hình PyTorch lỗi/không có checkpoint: Tự động fallback sang thuật toán Trend Heuristic mà không làm đứt chuỗi dữ liệu.
     - **`AutonomousPolicyEngine` (backend_ai/decision/policy.py):** Khối ra quyết định điều phối độc lập:
       - Tiếp nhận 2 nguồn đầu vào độc lập: `current_bw` (từ TelemetryService) và `predicted_bw` (từ PredictionService).
       - Quyết định kích hoạt bẻ tuyến theo giá trị lớn nhất: $\text{max\_bw} = \max(\text{current\_bw}, \text{predicted\_bw})$.
       - Nếu dự báo AI thất bại/không có: PolicyEngine tự động sử dụng $\text{current\_bw}$ thực tế để đánh giá, đảm bảo tính liên tục của hệ thống.
  2. **Giải quyết triệt để 4 câu hỏi về độ tin cậy vòng lặp PULL:**
     - *Chồng lấn:* Có cờ bảo vệ `_is_polling`. Khi `await asyncio.to_thread(monitor.get_network_telemetry)` đang chạy, timer tiếp theo sẽ bỏ qua (skip tick) để không sinh nghẽn hàng đợi thread.
     - *Bão request do Retry:* Session adapter giới hạn `max_retries=2, backoff_factor=0.1, status_forcelist=[502, 503, 504]` với timeout chặt chẽ (0.8s), ngăn chặn tích lũy request đồng thời.
     - *Khi Ryu mất kết nối:* `TelemetryService` **KHÔNG BAO GIỜ giữ lại số liệu cũ (chống Stale Data)**. Lập tức đánh dấu:
       ```python
       self._state["status"] = "controller_disconnected"
       self._state["is_controller_connected"] = False
       self._state["current_bandwidth"] = 0.0
       self._state["active_switches"] = 0
       self._state["latency_ms"] = None
       self._state["packet_loss"] = None
       ```
     - *Khi Ryu phục hồi kết nối:* Tự động kích hoạt cơ chế `Clean State Recovery` (đã kiểm chứng tại `routes.py#L251-L257`):
       1. Gọi `flow_manager.clear_all_reroute_flows()` để gỡ bỏ toàn bộ flow rule bẻ tuyến mồ côi (Cookie 100) còn sót lại trong bảng flow table của các switch.
       2. Đưa `active_path_id = default_path_id` và `routing_state = "DEFAULT"`.
       3. Xóa `history` cũ bị gián đoạn, bắt đầu tích lũy lại chuỗi đo đạc mới tinh khiết.
* **Thứ tự thực hiện:** **BƯỚC 5**.
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Cần có Adapter đã chuẩn hóa ở Bước 4.
  * *Ảnh hưởng sau:* Triệt tiêu 100% rủi ro Data Race; đảm bảo tính phân ranh rõ ràng giữa Quan sát thực tế - Dự báo AI - Điều phối chính sách; cấp dữ liệu an toàn cho REST Router và WebSocket.

---

### BƯỚC 6: Tinh Gọn Tầng Router `routes.py` Thành Thin Router & Chuyển Sang Async 100% (DONE)
* **Vị trí ảnh hưởng:** `backend_ai/api/routes.py`, `backend_ai/main.py`.
* **Hiện trạng bất hợp lý:**
  * `backend_ai/api/routes.py` theo đúng kiến trúc là Router điều hướng REST API, nhưng đang bị "béo" (Fat Router), dài hơn 660 dòng code, ôm đồm:
    - Chạy vòng lặp nền `ryu_polling_loop`.
    - Tự bóc tách `path_link_keys`, điều phối logic xử lý ngoại lệ mạng.
    - Quản lý biến trạng thái toàn cục `system_state`.
  * Các hàm endpoint đồng bộ (`def`) gọi HTTP POST sang Ryu chiếm giữ worker thread khi thực hiện nắn tuyến.
  * `get_network_status()` tự tính lại đồ thị và Pydantic object từ đầu thay vì lấy Atomic Snapshot có sẵn.
* **Cần làm gì cụ thể:**
  1. Trong `main.py`: Lifespan chuyển sang điều khiển `await telemetry_service.start()` và `await telemetry_service.stop()`.
  2. Trong `routes.py`:
     - Xóa biến toàn cục `system_state` và hàm `ryu_polling_loop` (đã chuyển sang `TelemetryService`).
     - Chuyển toàn bộ các REST endpoint sang `async def` mỏng (Thin Controller):
       - `async def get_network_status()`: Trả về trực tiếp snapshot từ `telemetry_service.get_latest_snapshot()`, không build lại đồ thị lặp lại.
       - `async def receive_telemetry(...)`: Chuyển tiếp cho `telemetry_service.ingest_external_telemetry(...)`.
       - `async def control_network(...)`: Nắn tuyến không block qua `await asyncio.to_thread(apply_path_steering, ...)`.
  3. `routes.py` và `websocket.py` chỉ việc inject `TelemetryService` và gọi dữ liệu sạch để trả về client hoặc đẩy qua WebSocket, hoàn toàn không dính líu đến logic đo đạc mạng.
* **Thứ tự thực hiện:** **BƯỚC 6**.
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Phải hoàn thành `TelemetryService` ở Bước 5.
  * *Ảnh hưởng sau:* Tầng Presentation trở nên nhẹ nhàng, chuẩn REST API, triệt tiêu nguy cơ nghẽn Worker Threads của FastAPI.

---

### BƯỚC 7: Nâng Cấp API Đo Đạc Bậc Cao Tại Ryu Controller (High-Level Telemetry API Gap) (DONE)
* **Vị trí ảnh hưởng:** `controller/ryu_app.py`, `backend_ai/adapters/sdn/controller_monitor.py`.
* **Hiện trạng bất hợp lý:**
  * Ryu Controller (`ryu_app.py`) hiện chỉ cung cấp các API OpenFlow chuẩn trả về bytes thô tích lũy từ lúc bật switch (`rx_bytes`, `tx_bytes` qua `/stats/port/<dpid>`).
  * Ryu Controller **KHÔNG CÓ** các API phân tích sẵn như:
    * `GET /v1.0/telemetry/path_metrics?path_id=...` (Băng thông, trễ, loss theo từng tuyến).
    * `GET /v1.0/telemetry/port_throughput` (Băng thông Mbps tức thời theo chu kỳ delta).
  * Hậu quả: Tầng trên (`ControllerMonitor` bên Backend) phải tự mở `ThreadPoolExecutor` quét 17 switch, lưu `prev_port_map` trong RAM Backend, tự đo đồng hồ `time.time() - prev_time` để tính toán delta ra Mbps. Gây lãng phí CPU và gửi tới 17 HTTP requests mỗi chu kỳ 0.5s.
* **Cần làm gì cụ thể:**
  1. Bổ sung một background greenthread timer bên trong Ryu (`ryu_app.py`): Tự động tính toán chu kỳ delta $\Delta \text{bytes} / \Delta t$ trực tiếp tại tầng Control Plane.
  2. Ryu cung cấp REST API sạch: `/v1.0/telemetry/summary` trả về sẵn `path_bandwidth_mbps`, `bottleneck_dpid`, `rtt_ms`, `loss_pct`.
  3. Trong `ControllerMonitor`: Ưu tiên gọi `/v1.0/telemetry/summary` (chỉ gửi 1 request duy nhất thay vì 17 requests); nếu Controller chạy baseline không có API này, tự động fallback về quét port stats như cũ.
* **Thứ tự thực hiện:** **BƯỚC 7** (Bước nâng cao tối ưu hiệu năng I/O).
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Thực hiện sau khi hệ thống PULL ở Backend đã chạy ổn định (Bước 6).
  * *Ảnh hưởng sau:* Giảm 90% số lượng HTTP request giữa Backend và Ryu (từ 34 req/s xuống còn 2 req/s).

---

### BƯỚC 8: Quy Tụ Nạp Metadata & Chuẩn Hóa DPID về `TopologyService` / `network.dpid_utils` (SSOT/DRY) (DONE)
* **Vị trí ảnh hưởng:** `controller/monitor.py#_load_dpid_metadata`, `backend_ai/services/topology_service.py`, `controller/client.py`.
* **Hiện trạng bất hợp lý (Vấn đề 10):**
  * `topology_metadata.json` là Nguồn chân lý duy nhất (SSOT), nhưng hiện tại đang bị nạp và parse độc lập ở nhiều nơi khác nhau:
    1. `backend_ai/services/topology_service.py`: Xây dựng NetworkX graph, cache link metrics, transit paths, port numbers.
    2. `controller/monitor.py#_load_dpid_metadata`: Tự nạp riêng vào các biến toàn cục module `_DPID_BY_HEX`, `_PORT_CAPACITY_MAP`, `_LINK_DELAY_MAP`...
    3. `controller/client.py#_load_topology_link_metrics`: Tự nạp và lưu dict link metrics riêng.
  * Hậu quả: Vi phạm nguyên tắc DRY & SSOT (Principle X). Nếu metadata được reload tại runtime trong `TopologyService` (qua API cấu hình hoặc Lifespan), cache trong `monitor.py` và `client.py` không nhận biết được, dẫn đến phân hóa ngầm dữ liệu (Cache Divergence).
* **Cần làm gì cụ thể:**
  1. Triệt tiêu toàn bộ các hàm load metadata và dict cache module tự chế trong `monitor.py` và `client.py`.
  2. Toàn bộ việc parse, chuẩn hóa DPID và tra cứu thuộc tính cổng/liên kết đều ủy quyền trực tiếp cho `TopologyService` hoặc một module SSOT cấu hình duy nhất.
  3. **Khai tử và xóa vĩnh viễn 2 tệp Shim tại `controller/` (Hoàn tất dọn dẹp Bước 4):**
     - Đưa hàm `_parse_dpid` thành module tiện ích mạng chung (hoặc nằm tại `network/` / `controller/utils.py` để Ryu Controller không bị phụ thuộc ngược vào `backend_ai`).
     - Cập nhật dứt điểm các câu lệnh import và target `@patch` trong toàn bộ test suite.
     - **Xóa sổ hoàn toàn** 2 tệp Shim: `controller/monitor.py` và `controller/flow_manager.py`. Trả lại thư mục `controller/` 100% tinh khiết chỉ chứa mã nguồn của Ryu Control Plane.
* **Kết quả đã xử lý thực tế:**
  1. Tạo module trung lập `network/dpid_utils.py` làm SSOT chuẩn hóa DPID đa hình (`hex_16`, `int`, `short_name`) cho cả Ryu Control Plane và Backend AI, giải quyết triệt để nguy cơ phụ thuộc chéo.
  2. Toàn bộ Ryu controllers (`ryu_app.py`, `baseline_least_loaded_controller.py`, `routing/base.py`) và backend adapters (`controller_monitor.py`) chuyển sang ủy quyền cho `network.dpid_utils.parse_dpid`.
  3. Xóa sổ vĩnh viễn 2 tệp Shim tại `controller/` (`controller/monitor.py` và `controller/flow_manager.py`), trả lại thư mục `controller/` 100% tinh khiết cho Ryu Controller.
  4. Cập nhật dứt điểm các import và target `@patch` trong test suite (`tests/test_flow_manager.py`, `tests/test_passive_monitoring.py`, `tests/test_raw_topology.py`, `tests/test_live_mininet_layer1.py`). Toàn bộ 207 test cases vượt qua thành công.
* **Thứ tự thực hiện:** **BƯỚC 8** (DONE).
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Bước 2 (Khai tử client.py), Bước 4 (Chuyển adapter).
  * *Ảnh hưởng sau:* Đảm bảo tính nhất quán dữ liệu runtime 100%, xóa sạch stale cache.

---

### BƯỚC 9: Trì Hoãn Khởi Tạo Singleton (Lazy Initialization) & App State (DONE)
* **Vị trí ảnh hưởng:** `backend_ai/api/routes.py`, `backend_ai/decision/policy.py`, `backend_ai/ai/predictor.py`, `backend_ai/main.py`.
* **Hiện trạng bất hợp lý (Vấn đề 11):**
  * Trong `routes.py`, `policy.py`, `predictor.py`, các biến singleton cốt lõi được khởi tạo ngay lúc module được nạp (`import` time):
    * `monitor_instance = ControllerMonitor()`
    * `flow_manager_instance = FlowManager()`
    * `policy_engine = AutonomousPolicyEngine()`
    * `predictor_instance = TrafficPredictor()`
  * Hậu quả: Các đối tượng này được khởi tạo trước cả khi hàm `lifespan` trong `main.py` có cơ hội thẩm định metadata (Gatekeeper), dẫn đến việc `main.py` phải gọi chữa cháy `policy_engine.reload()` để xóa bỏ cache cũ (xem `main.py#L146`). Đồng thời, việc gán cứng instance ở module level cản trở khả năng viết Unit Test cô lập (Unit Test Isolation) vì khó mock sạch state giữa các ca test.
* **Cần làm gì cụ thể:**
  1. Áp dụng Dependency Injection hoặc gắn instance vào App State container (`app.state`).
  2. Chuyển sang mô hình Trì hoãn khởi tạo (Lazy Initialization): Chỉ khởi tạo các engine sau khi `main.py lifespan` thẩm định metadata thành công.
* **Thứ tự thực hiện:** **BƯỚC 9**.
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Bước 5 & Bước 6 (Khi routes.py được tinh gọn thành Thin Router).
  * *Ảnh hưởng sau:* Giúp unit test dễ mock, loại bỏ hoàn toàn việc gọi `.reload()` chữa cháy trong `main.py`.

---

### BƯỚC 10: Chuyển Đổi Sang Non-blocking Async HTTP Client (`httpx`) & Mở Rộng Connection Pool (DONE)
* **Vị trí ảnh hưởng:** `controller/monitor.py`, `controller/flow_manager.py`.
* **Hiện trạng bất hợp lý (Vấn đề 12):**
  * `ControllerMonitor` và `FlowManager` sử dụng thư viện đồng bộ `requests.Session()`.
  * `requests.Session` có kích thước connection pool mặc định là 10 (`DEFAULT_POOLSIZE = 10`), nhưng trong `monitor.py#L771` lại mở `ThreadPoolExecutor(max_workers=min(len(switches), 16))` (lên tới 16 workers) để quét đồng thời các switch.
  * Hậu quả: Khi 16 worker đồng loạt gửi request tới Ryu REST API, requests sẽ kích hoạt cảnh báo tràn pool (`Connection pool is full, discarding connection: 127.0.0.1`), buộc socket TCP phải đóng/mở lại liên tục. Đồng thời, việc gọi hàm I/O chặn trong môi trường async buộc FastAPI phải dùng `asyncio.to_thread`, gây tiêu tốn tài nguyên thread pool của server.
* **Cần làm gì cụ thể:**
  1. Chuyển đổi toàn bộ client HTTP giao tiếp với Ryu sang thư viện bất đồng bộ chuẩn (`httpx.AsyncClient` hoặc `aiohttp.ClientSession`).
  2. Cấu hình tường minh connection pool: `httpx.Limits(max_connections=32, max_keepalive_connections=20)` để tối ưu hóa hiệu năng không chặn (Non-blocking I/O) của `asyncio`.
* **Thứ tự thực hiện:** **BƯỚC 10**.
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * *Phụ thuộc trước:* Bước 4 (Khi monitor/flow_manager đã chuyển về `adapters/sdn/`).
  * *Ảnh hưởng sau:* Triệt tiêu cảnh báo tràn connection pool, tăng tốc độ quét telemetry lên gấp 3-4 lần.

---

### BƯỚC 11: Chuẩn Hóa Structured Logging Toàn Diện (Thay Thế `print()`) (DONE)
* **Vị trí ảnh hưởng:** `backend_ai/api/routes.py`, `backend_ai/ai/predictor.py`, `controller/ryu_app.py`.
* **Hiện trạng bất hợp lý (Vấn đề 13):**
  * Trong khi `main.py` và `websocket.py` đã chuẩn hóa logging theo tiêu chuẩn dự án, nhiều tệp cốt lõi như `backend_ai/api/routes.py`, `backend_ai/ai/predictor.py`, `controller/ryu_app.py` vẫn dùng hàng chục câu lệnh `print(...)` mộc.
  * Hậu quả: Thông điệp log ra stdout không có timestamp chuẩn, không phân loại được log level (DEBUG, INFO, WARNING, ERROR), vi phạm Principle VIII.7 và gây khó khăn khi thu thập log vào các hệ thống giám sát tập trung (ELK, Grafana Loki).
* **Cần làm gì cụ thể:**
  1. Thay thế toàn bộ lệnh `print()` bằng `logger.info()`, `logger.warning()`, `logger.error()` với format thống nhất đã được thiết lập tại `backend_ai/main.py#setup_logging`.
* **Thứ tự thực hiện:** **BƯỚC 11** (Làm đan xen trong các bước refactor từng file).
* **Phụ thuộc & Ảnh hưởng tới bên nào:**
  * Không phụ thuộc, có thể kết hợp làm song song khi chạm vào từng file ở các bước trên.

---

## 3. SƠ ĐỒ CÂY PHỤ THUỘC TỔNG THỂ (EXECUTION FLOWCHART)

```
[BƯỚC 1: Quick Win - Dọn mã trùng lặp]
   └── Vấn đề 08: Xóa invert_match_fields trùng lặp trong routes.py
         ↓
[BƯỚC 2: Thống nhất luồng nạp PULL & Khai tử client thừa]
   └── Vấn đề 02, 03, 09: Khai tử client.py, bỏ cờ né 2.5s, chuẩn hóa POST /telemetry
         ↓
[BƯỚC 3: Đồng nhất hóa Thuật toán Cost-Based]
   └── Vấn đề 10: Tạo cost_math.py, đồng bộ công thức phạt U, SLA delay, và Loss
         ↓
[BƯỚC 4: Chuẩn hóa ranh giới Adapter SDN & Cơ chế Retry]
   └── Vấn đề 04: Chuyển monitor/flow_manager sang adapters/sdn/ (kèm Shim alias tương thích ngược)
         ↓
[BƯỚC 5: Xây dựng TelemetryService đóng gói trạng thái & chống Race Condition]
   └── Vấn đề 06, 07: Tạo telemetry_service.py, chuyển system_state, ryu_polling_loop, deque
         ↓
[BƯỚC 6: Tinh gọn routes.py thành Thin Router & Async 100%]
   └── Vấn đề 05: routes.py delegate sang TelemetryService, đổi def -> async def
         ↓
[BƯỚC 7: Nâng cấp API đo đạc bậc cao tại Control Plane (Tối ưu I/O)]
   └── Vấn đề 01: Thêm endpoint /v1.0/telemetry/summary tại Ryu Controller
         ↓
[BƯỚC 8: Quy tụ Metadata về TopologyService (SSOT/DRY)]
   └── Vấn đề 10: Xóa bỏ cache metadata riêng ở monitor.py & client.py
         ↓
[BƯỚC 9: Trì hoãn khởi tạo Singleton (Lazy Init & App State)]
   └── Vấn đề 11: Không eager-init ở module level, chuyển vào app.state / lifespan
         ↓
[BƯỚC 10: Chuyển đổi sang Non-blocking Async HTTP Client (httpx)]
   └── Vấn đề 12: Đổi requests.Session sang httpx.AsyncClient, tăng max_connections=32
         ↓
[BƯỚC 11: Chuẩn hóa Structured Logging toàn diện]
   └── Vấn đề 13: Thay thế toàn bộ print() mộc bằng logger có cấu trúc
```

---

## 4. KẾ HOẠCH PHÂN CHIA KHI 2 NGƯỜI CÙNG SỬA SONG SONG

```
+---------------------+---------------------------------------------+----------------------------------------------+
| Phân vai            | NGƯỜI 1 (Tầng SDN Adapters & Controller)    | NGƯỜI 2 (Tầng Middleware & API Service)      |
+---------------------+---------------------------------------------+----------------------------------------------+
| **Nhánh Git**       | `refactor/sdn-adapters-controller`          | `refactor/middleware-telemetry-service`      |
| **Tệp sở hữu**      | - `controller/client.py`                    | - `backend_ai/api/routes.py`                 |
|                     | - `controller/monitor.py`                   | - `backend_ai/services/telemetry_service.py` |
|                     | - `controller/flow_manager.py`              | - `backend_ai/decision/cost_math.py`         |
|                     | - `controller/routing/cost_based.py`        | - `backend_ai/decision/policy.py`            |
|                     | - `backend_ai/adapters/sdn/` (Tạo mới)      | - `backend_ai/main.py`                       |
|                     | - `controller/ryu_app.py`                   |                                              |
| **Các Bước phụ trách| **Bước 2 (client.py), Bước 3 (cost_based),  | **Bước 1, Bước 2 (routes), Bước 3 (policy),  |
|                     |  Bước 4, Bước 7**                           |  Bước 5, Bước 6**                            |
+---------------------+---------------------------------------------+----------------------------------------------+
```

### Hai quy tắc vàng chống xung đột (Conflict-Free & Zero Breakage):
1. **Lớp bọc tương thích ngược (Shim Layer):** Khi Người 1 chuyển file ở Bước 4, bắt buộc để lại file Shim ở `controller/monitor.py` và `controller/flow_manager.py`. Nhờ đó, Người 2 đang viết `TelemetryService` ở nhánh bên kia vẫn import bình thường, không bao giờ bị lỗi thiếu module.
2. **Quy tắc Merge tuần tự:**
   - Người 1 merge vào nhánh chính trước (vì sửa tầng dưới và có sẵn Shim).
   - Người 2 rebase từ nhánh chính (`git fetch && git rebase origin/Huyen-dev`). Do hai người sở hữu các tệp tách biệt hoàn toàn, quá trình rebase sẽ diễn ra tự động 100% không có conflict.

---

## 5. BÁO CÁO KIỂM TOÁN KIẾN TRÚC TOÀN DIỆN & BẰNG CHỨNG XÁC MINH THỰC TẾ

> **Phương pháp kiểm toán:** Khảo sát toàn bộ 100% module từ Control Plane (Ryu), Data Plane (Mininet/Traffic Generator), Middleware (Adapters/Services/Decision Engine) đến Presentation/API (FastAPI, WebSocket, Pydantic). Mọi nhận định đều có trích dẫn mã nguồn thực tế, phân tích luồng dữ liệu (Data Flow) và đánh giá tác động phụ thuộc (Cross-Component Impact Analysis).

### 5.1. BẢN ĐỒ TRÁCH NHIỆM & LUỒNG NGHIỆP VỤ HỆ THỐNG (SYSTEM ARCHITECTURE MAP)

```mermaid
flowchart TD
    subgraph Mininet_Data_Plane [Data Plane - Mininet & Scenarios]
        TOPO["network/topo_v1.py<br/>(Dynamic IaC Topology Loader)"]
        SCENARIO["network/scenario_engine.py<br/>(Deterministic Timeline Dispatcher)"]
        TRAFFIC["network/traffic_generator.py<br/>(iPerf3 Process & Flow Records)"]
    end

    subgraph Ryu_Control_Plane [Control Plane - Ryu SDN Controller]
        RYU_APP["controller/ryu_app.py<br/>(AutonomousSdnController, ARP Proxy)"]
        BASELINES["controller/baseline_*.py<br/>(Baseline 0 OSPF, Baseline 1 Least-Loaded, Baseline 2 Cost-Based)"]
        ROUTING_STRATS["controller/routing/<br/>(dijkstra.py, least_loaded.py, cost_based.py)"]
        OFCTL["ryu.app.ofctl_rest & rest_topology<br/>(Port Stats & Flow Table REST)"]
    end

    subgraph Backend_Middleware [Application Plane - FastAPI Backend AI]
        MONITOR["controller/monitor.py (ControllerMonitor)<br/>- Polling 17 switches via ThreadPool<br/>- Delta Mbps, RTT, Loss calculation"]
        FM["controller/flow_manager.py (FlowManager)<br/>- Symmetric FlowMod Steering<br/>- Clean Reroute Rules (Cookie 100)"]
        TOPO_SVC["backend_ai/services/topology_service.py<br/>- Multi-Graph Path Discovery<br/>- Semantic Topology Aggregator"]
        POLICY["backend_ai/decision/policy.py (AutonomousPolicyEngine)<br/>- Multi-Objective Path Cost<br/>- Hysteresis Reroute / Restore"]
        AI_PRED["backend_ai/ai/predictor.py (TrafficPredictor)<br/>- LSTM Forecaster / Trend Heuristic"]
        ROUTES["backend_ai/api/routes.py (API Router)<br/>- ryu_polling_loop (Producer)<br/>- Global system_state dictionary"]
        WS["backend_ai/api/websocket.py (WebSocket Engine)<br/>- Realtime Telemetry Broadcast<br/>- Heartbeat & Rate Limiter"]
    end

    TOPO -->|OpenFlow 1.3 TCP:6653| RYU_APP
    RYU_APP --> ROUTING_STRATS
    BASELINES --> ROUTING_STRATS
    RYU_APP --> OFCTL

    OFCTL -->|HTTP GET /stats/* (Port/Flow thô)| MONITOR
    MONITOR -->|Dữ liệu telemetry sạch| ROUTES
    MONITOR -->|Cập nhật topology| TOPO_SVC
    ROUTES -->|Lịch sử băng thông| AI_PRED
    AI_PRED -->|Băng thông dự báo T+5s| ROUTES
    ROUTES -->|Đánh giá ngưỡng & chi phí| POLICY
    POLICY -->|Kế hoạch nắn tuyến| TOPO_SVC
    TOPO_SVC -->|Tập luật Forward/Reverse| ROUTES
    ROUTES -->|HTTP POST /stats/flowentry/add| FM
    FM -->|FlowMod OpenFlow 1.3| OFCTL
    ROUTES -->|Atomic Snapshot| WS
    WS -->|WebSocket Push /ws/telemetry| Frontend[Web NOC Dashboard Next.js]
```

---

### 5.2. MA TRẬN PHÂN LOẠI CÁC BẤT CẬP ĐÃ XÁC MINH (CLASSIFIED AUDIT FINDINGS)

Bảng tổng hợp phân loại theo tiêu chí kiểm toán: **Đã xác minh (Verified Defect)**, **Có dấu hiệu bất cập, cần kiểm tra thêm (Potential Smells)**, và **Không phải bất cập sau khi xem xét ngữ cảnh (Non-Defects Contextually Verified)**.

*(Lưu ý: Chi tiết các bước kỹ thuật của 7 vấn đề "Đã xác minh" được đối chiếu trực tiếp tại Mục 2 để tránh lặp nội dung)*.

| STT | Vấn đề / Bất cập | Phân loại | Vị trí code cụ thể | Tác động thực tế & Đối chiếu kế hoạch |
| :---: | :--- | :---: | :--- | :--- |
| **01** | Trùng lặp định nghĩa hàm `invert_match_fields` | **Đã xác minh** | `backend_ai/api/routes.py#L72-L116` & `controller/flow_manager.py#L26-L70` | Vi phạm DRY, thừa 44 dòng code sao chép nguyên khối. Giải pháp chi tiết tại **Bước 1**. |
| **02** | Xung đột 2 nguồn nạp Telemetry & Khai tử `client.py` | **Đã xác minh** | `controller/client.py` & `backend_ai/api/routes.py#L240-L245, L489-L530` | Xung đột ghi đè `system_state`, Route Flapping, cờ né 2.5s tạm bợ. Giải pháp chi tiết tại **Bước 2**. |
| **03** | Lệch pha công thức hàm Cost-Based giữa Backend và Controller | **Đã xác minh** | `backend_ai/decision/policy.py#L151-L191` & `controller/routing/cost_based.py#L116-L153` | Sai khác phạt quá tải, chuẩn hóa SLA delay và tích lũy loss; làm mất tính khách quan benchmark. Giải pháp chi tiết tại **Bước 3**. |
| **04** | Sai phân tầng thư mục `controller/` (Ryu App vs FastAPI SDK) | **Đã xác minh** | `controller/monitor.py`, `controller/flow_manager.py` | Lẫn lộn tiến trình Control Plane và Application Plane. Giải pháp chi tiết tại **Bước 4** (kèm Shim layer). |
| **05** | Fat Router (`routes.py`) ôm đồm vòng lặp đo đạc & nắn tuyến | **Đã xác minh** | `backend_ai/api/routes.py` (hơn 665 dòng) & `backend_ai/main.py` | Router kiêm nhiệm producer loop và xử lý mạng thay vì chỉ routing HTTP. Giải pháp chi tiết tại **Bước 6**. |
| **06** | Data Race Condition trên `system_state` giữa ThreadPool & Event Loop | **Đã xác minh** | `backend_ai/api/routes.py#L208, L278, L489, L568` | Sync endpoints `def` chạy trên Worker Threads đọc/ghi đồng thời với `ryu_polling_loop` không có Lock. Giải pháp chi tiết tại **Bước 5** (`TelemetryService` & `deque`). |
| **07** | Thiếu API đo đạc bậc cao tại Control Plane (Quét 17 HTTP/chu kỳ) | **Đã xác minh** | `controller/ryu_app.py` & `controller/monitor.py` | Ryu chỉ trả bytes thô; Backend gánh CPU tính delta rate. Giải pháp chi tiết tại **Bước 7** (`/v1.0/telemetry/summary`). |
| **08** | Phân mảnh bộ nhớ đệm và trùng lặp nạp Metadata (Redundant Metadata Parsing) | **Đã xác minh** | `controller/monitor.py`, `backend_ai/services/topology_service.py`, `controller/client.py` | Vi phạm SSOT/DRY; cache phân mảnh dễ lệch pha khi runtime reload. Giải pháp chi tiết tại **Bước 8**. |
| **09** | Khởi tạo Singleton sớm ở cấp độ Module (Eager Module-Level Singletons) | **Đã xác minh** | `backend_ai/api/routes.py`, `backend_ai/decision/policy.py`, `backend_ai/ai/predictor.py` | Init trước Gatekeeper thẩm định; cản trở test isolation. Giải pháp chi tiết tại **Bước 9**. |
| **10** | Nghẽn Blocking I/O (`requests`) & Tràn Connection Pool trong FastAPI | **Đã xác minh** | `controller/monitor.py`, `controller/flow_manager.py` | Poolsize=10 nhưng quét 16 workers gây tràn pool và nghẽn Worker Thread. Giải pháp chi tiết tại **Bước 10**. |
| **11** | Lạm dụng `print()` mộc và thiếu Structured Logging đồng bộ | **Đã xác minh** | `backend_ai/api/routes.py`, `backend_ai/ai/predictor.py`, `controller/ryu_app.py` | Mất log level, timestamp, vi phạm Principle VIII.7. Giải pháp chi tiết tại **Bước 11**. |
| **12** | Nguy cơ gãy test và make target khi khai tử `client.py` | **Cần kiểm tra thêm** | `tests/test_phase4_telemetry_scenario.py` & `Makefile#L31, L84` | File test và Makefile đang tham chiếu trực tiếp đến `ControllerClient`. Cần cập nhật đồng bộ ở Bước 2. |
| **13** | Tách riêng file `model.py` và `train.py` dù không có GPU thật | **Không phải bất cập** | `backend_ai/ai/model.py`, `backend_ai/ai/train.py`, `backend_ai/ai/predictor.py` | Thiết kế bọc an toàn (Graceful Degradation): tự động fallback Heuristic khi thiếu PyTorch, sẵn sàng cho môi trường production có GPU. |
| **14** | Tách riêng các class Router Strategy (`dijkstra.py`, `least_loaded.py`, `cost_based.py`) | **Không phải bất cập** | `controller/routing/` | Triển khai chuẩn Strategy Pattern (SOLID: OCP), cho phép mở rộng thuật toán mới độc lập mà không can thiệp lõi Ryu. |

---

### 5.3. BÁO CÁO KIỂM TOÁN TÌNH TRẠNG "FILE ĐA NHIỆM" (GOD FILES AUDIT & CLEAN LAYERING)

Qua kiểm toán thực tế số dòng code (`wc -l`), hệ thống đang tồn tại 5 "God Files" ôm đồm lẫn lộn giữa tầng API, Service nghiệp vụ và Adapter hạ tầng:

```
  1.499 dòng  backend_ai/services/topology_service.py   (Trộn đồ thị GraphX + UI Presenter)
  1.434 dòng  controller/monitor.py                     (Trộn REST stats + Active Probing)
  1.026 dòng  controller/ryu_app.py                     (Trộn OpenFlow core + ARP proxy + REST API)
    665 dòng  backend_ai/api/routes.py                  (Trộn REST Router + Worker loop + Steering)
    560 dòng  controller/client.py                      (Trộn Collector + Path detect + Daemon)
```

#### 1. Sự bất hợp lý trong phân công trách nhiệm:
- **`backend_ai/api/routes.py` (Fat Router):** Đáng lẽ chỉ làm tầng Presentation (nhận request HTTP, validate schema DTO, trả về JSON), nhưng lại tự chạy `ryu_polling_loop`, tự quản lý dictionary `system_state`, tự bóc tách 5-tuple của luồng voi (`extract_elephant_flow_match`) và tự điều phối nắn luồng OpenFlow.
- **`controller/monitor.py` (God Adapter):** Vừa làm client gọi Ryu REST, vừa mở `ThreadPoolExecutor` quét 17 switch, vừa tự tính $\Delta \text{bytes}/\Delta t$, vừa giả lập đo đạc Active Probing (RTT/Loss).
- **`backend_ai/services/topology_service.py` (God Service):** Vừa nạp và validate metadata, vừa chạy thuật toán tìm đường (Dijkstra/BFS), vừa sinh cấu trúc tọa độ Canvas cho Frontend Web NOC.
- **`controller/client.py`:** Tự đọc metadata, tự khám phá đường, tự tính toán số liệu rồi đẩy ngược lại Backend qua HTTP POST.

#### 2. Kiến trúc phân tầng chuẩn hóa sau Refactor (Clean Layered Architecture):
Mọi trách nhiệm sẽ được quy hoạch về đúng 4 tầng đơn nhiệm rõ ràng, không tạo thêm file rác mà tối ưu các tầng hiện có:

```
┌────────────────────────────────────────────────────────────────────────┐
│  1. PRESENTATION LAYER (routes.py, websocket.py)                       │
│     -> Thin Router thuần túy: Validate schema, map DTO, trả về JSON.   │
│     -> Triệt tiêu hoàn toàn vòng lặp ngầm và logic bẻ tuyến trong này. │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ (Ủy quyền / Delegate)
┌───────────────────────────────────▼────────────────────────────────────┐
│  2. DOMAIN & APPLICATION SERVICE LAYER (backend_ai/services/)          │
│     - TelemetryService (Tạo mới ở Bước 5): Quản lý Producer polling,   │
│       Atomic Snapshot, deque history, nhận diện IDLE.                  │
│     - TopologyService: Thuần túy xử lý đồ thị mạng và Candidate Paths. │
│     - Decision & Math (policy.py, cost_math.py): Đánh giá Cost(p).     │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ (Gọi giao tiếp hạ tầng)
┌───────────────────────────────────▼────────────────────────────────────┐
│  3. SDN ADAPTER LAYER (backend_ai/adapters/sdn/ - Bước 4)               │
│     - ControllerMonitor: Thu thập port stats và tìm bottleneck_dpid.   │
│     - FlowManager: Đẩy FlowMod OpenFlow 1.3 đối xứng (Cookie 100).     │
│     - Tích hợp HTTPAdapter Retry chống lỗi mạng chập chờn.            │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ (REST HTTP 8080 / OpenFlow 6653)
┌───────────────────────────────────▼────────────────────────────────────┐
│  4. CONTROL PLANE (controller/ryu_app.py & controller/routing/)        │
│     - Lõi Ryu SDN Controller, ARP Proxy Engine, Strategy Pattern.      │
│     - Bổ sung /v1.0/telemetry/summary để giảm tải cho Backend (Bước 7).│
└────────────────────────────────────────────────────────────────────────┘
```



