# DANH MỤC CÁC VẤN ĐỀ KIẾN TRÚC & NỢ KỸ THUẬT CẦN REFACTOR SAU NÀY
> **Tài liệu kiểm toán kiến trúc:** Ghi nhận toàn bộ các phát hiện về sự bất hợp lý trong thiết kế, ranh giới phân tầng, điểm gãy API, trùng lặp luồng dữ liệu và nợ kỹ thuật được khám phá trong quá trình khảo sát và sửa lỗi hệ thống PBL4.
> **Mục đích:** Đóng băng các nợ kỹ thuật (Technical Debt) để ưu tiên hoàn thành sửa sạch các lỗi logic/crash trước, sau đó dùng tài liệu này làm kim chỉ nam để tái cấu trúc (Refactor) toàn diện hệ thống theo lộ trình an toàn.

---

## 1. TỔNG QUAN VỀ CÁC VẤN ĐỀ CỐT LÕI

| STT | Vấn đề Kiến trúc | Mức độ nghiêm trọng | Vị trí ảnh hưởng | Bản chất kỹ thuật |
| :---: | :--- | :---: | :--- | :--- |
| **01** | **Thiếu API đo đạc bậc cao giữa Ryu Controller & Backend AI** | **KIẾN TRÚC CAO** | `controller/ryu_app.py`, `controller/monitor.py` | Tầng Controller chỉ đẩy bytes thô OpenFlow; Backend phải "làm hộ" việc tính delta Mbps, RTT, Loss. |
| **02** | **Xung đột 2 nguồn nạp Telemetry vào `system_state` (Dual Ingestion)** | **RỦI RO CAO** | `backend_ai/api/routes.py`, `controller/client.py` | Hai tiến trình (`ryu_polling_loop` và `client.py`) cùng cào dữ liệu từ 1 Ryu và cùng ghi đè vào biến toàn cục `system_state`. |
| **03** | **Sự tồn tại dư thừa của tiến trình `controller/client.py`** | **DƯ THỪA MÃ** | `controller/client.py` | Tiến trình Daemon trung gian làm tăng độ phức tạp vận hành nhưng không mang lại giá trị kiến trúc mới. |
| **04** | **Nhập nhằng ranh giới thư mục `controller/`** | **PHÂN TẦNG** | `controller/` (monitor.py, flow_manager.py, client.py) | Code chạy trong Ryu Controller và Adapter SDK chạy trong Backend AI bị để chung 1 thư mục. |
| **05** | **Tầng API Router (`routes.py`) ôm đồm quá nhiều trách nhiệm (Fat Router)** | **VI PHẠM SRP** | `backend_ai/api/routes.py` | Router chứa logic bóc tách regex, điều phối kết nối, xử lý timeout thay vì chỉ làm Presentation/Routing. |
| **06** | **Thiếu Tầng Dịch vụ Telemetry tập trung (`TelemetryService`)** | **THIẾU ABSTRACTION** | `backend_ai/services/` | Chưa có Service trừu tượng hóa toàn bộ việc giám sát và tổng hợp chỉ số mạng cho các Consumer (Router, WebSocket). |
| **07** | **Data Race Condition trên `system_state` giữa Event Loop & Worker Threads** | **CONCURRENCY** | `backend_ai/api/routes.py` | Các sync endpoint (`def receive_telemetry`) chạy trên ThreadPool song song với `async def ryu_polling_loop` trên Event Loop cùng ghi/đọc `system_state`. |
| **08** | **Trùng lặp định nghĩa hàm `invert_match_fields` (Code Duplication)** | **DƯ THỪA MÃ** | `backend_ai/api/routes.py`, `controller/flow_manager.py` | Hàm đảo ngược match 5-tuple được import từ FlowManager nhưng lại được viết lại nguyên khối trong routes.py. |
| **09** | **Bất đồng cơ chế tính toán & nạp trạng thái Telemetry giữa `client.py` và `routes.py`** | **INCONSISTENCY** | `backend_ai/api/routes.py`, `controller/client.py` | `POST /telemetry` không đồng bộ cập nhật cờ `is_controller_connected`, `active_switches`, và thiếu thông tin Top Flows. |
| **10** | **Phân mảnh bộ nhớ đệm và trùng lặp nạp Metadata (Redundant Metadata Parsing)** | **VI PHẠM SSOT/DRY** | `controller/monitor.py`, `backend_ai/services/topology_service.py`, `controller/client.py` | `topology_metadata.json` bị đọc và parse độc lập ở 3 nơi, duy trì các global dict riêng dễ dẫn tới Stale/Divergent Cache khi runtime reload. |
| **11** | **Khởi tạo Singleton sớm ở cấp độ Module (Eager Module-Level Singletons)** | **THIẾU DI / COUPLING** | `backend_ai/api/routes.py`, `backend_ai/decision/policy.py`, `backend_ai/ai/predictor.py` | Các instance trọng yếu được khởi tạo ngay lúc `import` trước cả khi Gatekeeper hoàn tất thẩm định, cản trở Unit Test cô lập. |
| **12** | **Nghẽn Blocking I/O (`requests`) trong FastAPI Asyncio & Tràn Connection Pool** | **HIỆU NĂNG / I/O** | `controller/monitor.py`, `controller/flow_manager.py` | Dùng `requests.Session` đồng bộ (poolsize=10) nhưng quét 16 threads qua `ThreadPoolExecutor`, gây tràn pool và nghẽn Worker Thread. |
| **13** | **Lạm dụng `print()` mộc và thiếu Structured Logging đồng bộ** | **OBSERVABILITY** | `backend_ai/api/routes.py`, `backend_ai/ai/predictor.py`, `controller/ryu_app.py` | Nhiều tệp vẫn in stdout bằng `print()` thay vì `logging`, làm mất metadata log level, timestamp và gây khó khăn khi tích hợp ELK/Loki. |

---

## 2. CHI TIẾT TỪNG VẤN ĐỀ & ĐỀ XUẤT REFACTOR

### 2.1. Vấn đề 01: Thiếu API Đo Đạc Bậc Cao Tại Ryu Controller (High-Level Telemetry API Gap)
* **Hiện trạng bất hợp lý:**
  * Ryu Controller (`ryu_app.py`) hiện chỉ cung cấp các API OpenFlow chuẩn trả về bytes thô tích lũy từ lúc bật switch (`rx_bytes`, `tx_bytes` qua `/stats/port/<dpid>`).
  * Ryu Controller **KHÔNG CÓ** các API phân tích sẵn như:
    * `GET /v1.0/telemetry/path_metrics?path_id=...` (Băng thông, trễ, loss theo từng tuyến).
    * `GET /v1.0/telemetry/port_throughput` (Băng thông Mbps tức thời theo chu kỳ delta).
  * Hậu quả: Tầng trên (`ControllerMonitor` bên Backend) phải tự mở `ThreadPoolExecutor` quét 17 switch, lưu `prev_port_map` trong RAM Backend, tự đo đồng hồ `time.time() - prev_time` để tính toán delta ra Mbps.
* **Đề xuất Refactor:**
  * Bổ sung một background timer bên trong Ryu (`ryu_app.py`): Tự động tính toán chu kỳ delta $\Delta \text{bytes} / \Delta t$ trực tiếp tại tầng Control Plane.
  * Ryu cung cấp REST API sạch: `/v1.0/telemetry/summary` trả về sẵn `path_bandwidth_mbps`, `bottleneck_dpid`, `rtt_ms`, `loss_pct`.
  * Backend AI chỉ việc gửi một request `GET` để lấy đúng các con số này về đưa vào mô hình AI.

---

### 2.2. Vấn đề 02 & 03: Xung Đột 2 Nguồn Nạp Telemetry & Sự Tồn Tại Dư Thừa Của `client.py`
* **Hiện trạng bất hợp lý:**
  * Có 2 cơ chế thu thập dữ liệu độc lập cùng ghi đè vào một biến toàn cục `system_state`:
    1. Vòng lặp nền `ryu_polling_loop()` (chu kỳ 0.5s) truy vấn trực tiếp Ryu REST API.
    2. Daemon `controller/client.py` (chu kỳ 1.0s) truy vấn Ryu rồi gửi HTTP POST vào endpoint `/api/network/telemetry`.
  * Cả hai nơi cùng gọi `.append(bw)` vào `system_state["history"]` và cùng kích hoạt `policy_engine.evaluate()`, gây nguy cơ méo mó chuỗi thời gian AI và Route Flapping (xung đột nắn tuyến).
  * *Tình trạng hiện tại:* Đã xử lý tạm thời bằng cờ nhường quyền heartbeat (`last_external_telemetry_time`).
* **Đề xuất Refactor:**
  * **Xóa bỏ hoàn toàn tiến trình `controller/client.py`**:
    * Thống nhất mô hình **PULL** duy nhất: Backend AI (`ryu_polling_loop` hoặc `TelemetryService`) chủ động lấy dữ liệu từ Ryu Controller.
    * Giữ lại endpoint `POST /api/network/telemetry` chỉ cho mục đích chạy mock test trong môi trường CI/CD (khi không bật Mininet/Ryu).

---

### 2.3. Vấn đề 04: Nhập Nhằng Ranh Giới Thư Mục & Trách Nhiệm Phân Tầng
* **Hiện trạng bất hợp lý:**
  Thư mục `controller/` hiện đang chứa lẫn lộn mã của 2 tiến trình chạy độc lập:
  * Mã chạy **bên trong tiến trình Ryu Controller (Control Plane)**: `ryu_app.py`, `baseline_controller.py`, `routing/`.
  * Mã chạy **bên trong tiến trình FastAPI Backend AI (Application Plane)**: `monitor.py` (`ControllerMonitor`), `flow_manager.py` (`FlowManager`).
  * Gây khó hiểu cho người đọc code và vi phạm tính đóng gói phân tầng.
* **Đề xuất Refactor:**
  * Di chuyển các file Adapter của Backend sang đúng thư mục:
    * `controller/monitor.py` $\to$ `backend_ai/adapters/sdn/controller_monitor.py`
    * `controller/flow_manager.py` $\to$ `backend_ai/adapters/sdn/flow_manager.py`
  * Thư mục `controller/` chỉ giữ lại duy nhất mã nguồn của ứng dụng Ryu Controller (`ryu_app.py`, `routing/`).

---

### 2.4. Vấn đề 05 & 06: Tầng API Router Bị "Béo" & Thiếu `TelemetryService` Tập Trung
* **Hiện trạng bất hợp lý:**
  * `backend_ai/api/routes.py` theo đúng kiến trúc là Router điều hướng REST API, nhưng đang phải:
    * Chạy vòng lặp nền `ryu_polling_loop`.
    * Tự bóc tách `path_link_keys`, điều phối logic xử lý ngoại lệ mạng.
    * Quản lý biến trạng thái toàn cục `system_state`.
  * Trong khi đó, `backend_ai/services/` chỉ có `topology_service.py` mà thiếu một `TelemetryService`.
* **Đề xuất Refactor:**
  * Tạo mới `backend_ai/services/telemetry_service.py`:
    * Chuyển toàn bộ vòng lặp nền `ryu_polling_loop` và biến `system_state` vào quản lý bên trong `TelemetryService`.
    * `TelemetryService` cung cấp các interface chuẩn: `get_current_metrics()`, `subscribe_stream()`.
  * `routes.py` và `websocket.py` chỉ việc inject `TelemetryService` và gọi dữ liệu sạch để trả về client hoặc đẩy qua WebSocket, hoàn toàn không dính líu đến logic đo đạc mạng.

---

### 2.5. Vấn đề 07: Data Race Condition Trên Biến Toàn Cục `system_state` Giữa Event Loop và Worker Threads
* **Hiện trạng bất hợp lý:**
  * Trong `routes.py`, các endpoint đồng bộ khai báo bằng `def` (như `def receive_telemetry`, `def control_network`) được FastAPI đưa sang chạy trên các Worker Thread độc lập (`ThreadPoolExecutor`).
  * Trong khi đó, `async def ryu_polling_loop` chạy trên luồng chính (Main Thread Event Loop).
  * Cả hai luồng này đều đọc và ghi đồng thời vào một biến từ điển Python toàn cục duy nhất là `system_state` (đặc biệt là thao tác `.append()` và `.pop(0)` trên mảng `history`) mà không có cơ chế khóa đồng bộ `threading.Lock`.
* **Đề xuất Refactor:**
  * Khi bóc tách sang `TelemetryService` (ở Vấn đề 06), toàn bộ các REST endpoint trong `routes.py` sẽ được chuyển thành `async def` để cùng thực thi trên Event Loop luồng chính (Single-threaded Concurrency).
  * Bên trong `TelemetryService`, các thao tác ghi dữ liệu vào lịch sử `history` sẽ được kiểm soát chặt chẽ bằng `asyncio.Lock` hoặc cấu trúc dữ liệu hàng đợi có giới hạn (`collections.deque(maxlen=60)`).

---

### 2.6. Vấn đề 08: Trùng Lặp Định Nghĩa Hàm `invert_match_fields` (Code Duplication)
* **Hiện trạng bất hợp lý:**
  * Tại `backend_ai/api/routes.py#L25`, mã nguồn đã import:
    `from controller.flow_manager import FlowManager, invert_match_fields`
  * Tuy nhiên ngay bên dưới, tại `routes.py#L72-L115`, toàn bộ hàm `invert_match_fields` dài hơn 40 dòng lại được copy-paste và định nghĩa lại một lần nữa.
  * Hậu quả: Vi phạm nguyên tắc DRY (Don't Repeat Yourself), gây dư thừa mã và rủi ro phân hóa logic (divergence) nếu một bên được cập nhật bổ sung trường match (như VLAN, TOS/DSCP) mà bên kia bị bỏ sót.
* **Đề xuất Refactor:**
  * Xóa bỏ hoàn toàn phần định nghĩa hàm `invert_match_fields` trùng lặp trong `routes.py`.
  * Chỉ sử dụng duy nhất hàm `invert_match_fields` chuẩn mực được export từ module mạng `controller/flow_manager.py` (hoặc chuyển về `backend_ai/adapters/sdn/` sau khi tái cấu trúc).

---

### 2.7. Vấn đề 09: Bất Đồng Trong Việc Thu Nhận & Hợp Nhất Dữ Liệu Telemetry Giữa `client.py` và `routes.py`
* **Hiện trạng bất hợp lý:**
  * Hệ thống tồn tại sự không đồng nhất về mặt ngữ nghĩa (semantic mismatch) và trạng thái kết nối khi nhận dữ liệu từ 2 nguồn:
    1. Khi `ryu_polling_loop()` hoạt động: Nó tự tính toán `calculate_path_bandwidth()`, tự truy vấn `active_switches`, tự cập nhật `status = "online"`, `is_controller_connected = True`, và trích xuất `top_heavy_flows` đưa vào `system_state`.
    2. Khi nhận dữ liệu từ `controller/client.py` qua `POST /api/network/telemetry`: Endpoint này chỉ nhận `bandwidth_mbps`, `latency_ms`, `packet_loss` và `active_path_id`. Nó hoàn toàn **không cập nhật `status = "online"` hay `is_controller_connected = True`**, cũng **không hề có thông tin `top_flows`**.
  * Hậu quả: Nếu vô hiệu hóa `ryu_polling_loop` và chỉ chạy `client.py` (theo mô hình PUSH của kịch bản kiểm thử), `system_state["status"]` vẫn mãi ở trạng thái `waiting_controller`, `is_controller_connected` vẫn là `False`, và danh sách `top_flows` luôn rỗng, khiến thuật toán AI không thể trích xuất luồng voi để nắn tuyến hạt mịn.
* **Đề xuất Refactor:**
  * Thống nhất mô hình PULL duy nhất ở Vấn đề 03 để loại bỏ hoàn toàn `client.py`.
  * Nếu giữ lại endpoint `POST /telemetry` cho mục đích kiểm thử Mock/CI-CD, cần cập nhật endpoint này đồng bộ đầy đủ các cờ `status = "online"`, `is_controller_connected = True` và cho phép nạp payload `top_flows` giả lập kiểm thử một cách tường minh.

---

### 2.8. Vấn đề 10: Phân Mảnh Bộ Nhớ Đệm & Trùng Lặp Nạp Metadata (Redundant Metadata Parsing)
* **Hiện trạng bất hợp lý:**
  * `topology_metadata.json` là Nguồn chân lý duy nhất (SSOT), nhưng hiện tại đang bị nạp và parse độc lập ở 3 nơi khác nhau:
    1. `backend_ai/services/topology_service.py`: Xây dựng NetworkX graph, cache link metrics, transit paths, port numbers.
    2. `controller/monitor.py#_load_dpid_metadata`: Tự nạp riêng vào các biến toàn cục module `_DPID_BY_HEX`, `_PORT_CAPACITY_MAP`, `_LINK_DELAY_MAP`...
    3. `controller/client.py#_load_topology_link_metrics`: Tự nạp và lưu dict link metrics riêng.
  * Hậu quả: Vi phạm nguyên tắc DRY & SSOT (Principle X). Nếu metadata được reload tại runtime trong `TopologyService` (qua API cấu hình hoặc Lifespan), cache trong `monitor.py` và `client.py` sẽ không hề nhận biết được, dẫn đến phân hóa ngầm dữ liệu (Cache Divergence).
* **Đề xuất Refactor:**
  * Triệt tiêu toàn bộ các hàm load metadata tự chế trong `monitor.py` và `client.py`.
  * Toàn bộ việc parse, chuẩn hóa DPID và tra cứu thuộc tính cổng/liên kết đều ủy quyền trực tiếp cho `TopologyService` hoặc một module SSOT cấu hình duy nhất.

---

### 2.9. Vấn đề 11: Khởi Tạo Singleton Sớm Ở Cấp Độ Module (Eager Module-Level Singletons)
* **Hiện trạng bất hợp lý:**
  * Trong `routes.py`, `policy.py`, `predictor.py`, các biến singleton cốt lõi được khởi tạo ngay lúc module được nạp (`import` time):
    * `monitor_instance = ControllerMonitor()`
    * `flow_manager_instance = FlowManager()`
    * `policy_engine = AutonomousPolicyEngine()`
    * `predictor_instance = TrafficPredictor()`
  * Hậu quả: Các đối tượng này được khởi tạo trước cả khi hàm `lifespan` trong `main.py` có cơ hội thẩm định metadata (Gatekeeper), dẫn đến việc `main.py` phải gọi chữa cháy `policy_engine.reload()` để xóa bỏ cache cũ (xem `main.py#L146`). Đồng thời, việc gán cứng instance ở module level cản trở khả năng viết Unit Test cô lập (Unit Test Isolation) vì khó mock sạch state giữa các ca test.
* **Đề xuất Refactor:**
  * Áp dụng Dependency Injection hoặc App State container (`app.state`).
  * Chuyển sang mô hình Trì hoãn khởi tạo (Lazy Initialization): Chỉ khởi tạo các engine sau khi `main.py lifespan` thẩm định metadata thành công.

---

### 2.10. Vấn đề 12: Nghẽn Blocking I/O (`requests`) Trong FastAPI Asyncio & Tràn Connection Pool
* **Hiện trạng bất hợp lý:**
  * `ControllerMonitor` và `FlowManager` sử dụng thư viện đồng bộ `requests.Session()`.
  * `requests.Session` có kích thước connection pool mặc định là 10 (`DEFAULT_POOLSIZE = 10`), nhưng trong `monitor.py#L771` lại mở `ThreadPoolExecutor(max_workers=min(len(switches), 16))` (lên tới 16 workers) để quét đồng thời các switch.
  * Hậu quả: Khi 16 worker đồng loạt gửi request tới Ryu REST API, requests sẽ kích hoạt cảnh báo tràn pool (`Connection pool is full, discarding connection: 127.0.0.1`), buộc socket TCP phải đóng/mở lại liên tục. Đồng thời, việc gọi hàm I/O chặn trong môi trường async buộc FastAPI phải dùng `asyncio.to_thread`, gây tiêu tốn tài nguyên thread pool của server.
* **Đề xuất Refactor:**
  * Chuyển đổi toàn bộ client HTTP giao tiếp với Ryu sang thư viện bất đồng bộ chuẩn (`httpx.AsyncClient` hoặc `aiohttp.ClientSession`).
  * Cấu hình tường minh connection pool: `httpx.Limits(max_connections=32, max_keepalive_connections=20)` để tối ưu hóa hiệu năng không chặn (Non-blocking I/O) của `asyncio`.

---

### 2.11. Vấn đề 13: Lạm Dụng `print()` Mộc & Thiếu Structured Logging Đồng Bộ
* **Hiện trạng bất hợp lý:**
  * Trong khi `main.py` và `websocket.py` đã chuẩn hóa logging theo tiêu chuẩn dự án, nhiều tệp cốt lõi như `backend_ai/api/routes.py`, `backend_ai/ai/predictor.py`, `controller/ryu_app.py` vẫn dùng hàng chục câu lệnh `print(...)` mộc.
  * Hậu quả: Thông điệp log ra stdout không có timestamp chuẩn, không phân loại được log level (DEBUG, INFO, WARNING, ERROR), vi phạm Principle VIII.7 và gây khó khăn khi thu thập log vào các hệ thống giám sát tập trung (ELK, Grafana Loki).
* **Đề xuất Refactor:**
  * Thay thế toàn bộ `print()` bằng `logger.info()`, `logger.warning()`, `logger.error()` với format thống nhất đã được thiết lập tại `backend_ai/main.py#setup_logging`.

---

## 3. RỦI RO NẾU REFACTOR "NÓNG VỘI" (BIG-BANG REFACTOR)

* **Phá vỡ các bài test hiện có (Contract Breakage):** Hệ thống đang có hơn **207 bài test** regression. Rất nhiều bài test đang mock trực tiếp vào `system_state`, `routes.py`, `ControllerMonitor`, hoặc test kịch bản bằng cách gọi `POST /api/network/telemetry`. Nếu thay đổi cấu trúc thư mục hoặc thay đổi API contract một cách đột ngột, hàng loạt test sẽ fail.
* **Nguyên tắc vàng của Kỹ thuật phần mềm:** *Không bao giờ refactor lớn khi chưa đóng băng logic và chưa vượt qua toàn bộ các ca kiểm thử nghiệp vụ cốt lõi.*

---

## 4. KHUYẾN NGHỊ LỘ TRÌNH THỰC THI: "NÊN LÀM CÁI GÌ TRƯỚC, CÁI GÌ SAU?"

Nên chia toàn bộ 13 vấn đề này thành **3 nhóm ưu tiên** để thực hiện an toàn mà không làm gãy hệ thống:

```
[NHÓM 1: LÀM NGAY ĐƯỢC (Quick Wins, Rủi ro = 0)]
  │ 
  ├──> Vấn đề 08: Xóa hàm trùng lặp invert_match_fields trong routes.py (Chỉ dùng hàm import từ flow_manager).
  └──> Vấn đề 13: Chuẩn hóa toàn bộ print() sang logging có cấu trúc (routes.py, predictor.py).

[NHÓM 2: ƯU TIÊN CAO TRONG BACKEND (Rủi ro trung bình, Giá trị kiến trúc rất lớn)]
  │ 
  ├──> Vấn đề 06 & 05: Tạo TelemetryService, di chuyển system_state & ryu_polling_loop từ routes.py sang.
  ├──> Vấn đề 07: Thêm asyncio.Lock bảo vệ system_state, đổi các sync endpoint sang async def.
  ├──> Vấn đề 10: Quy tụ nạp metadata và parse DPID về TopologyService (Xóa bỏ cache riêng ở monitor.py).
  └──> Vấn đề 11: Áp dụng Lazy Initialization / App State cho policy_engine và predictor.

[NHÓM 3: REFACTOR TẦNG GIAO TIẾP VỚI CONTROLLER (Cần test thực tế với Mininet & Ryu)]
  │ 
  ├──> Vấn đề 02, 03 & 09: Khai tử controller/client.py, chuyển 100% sang mô hình PULL qua TelemetryService.
  ├──> Vấn đề 12: Chuyển requests.Session sang httpx.AsyncClient trong monitor và flow_manager.
  ├──> Vấn đề 01: Bổ sung background timer và API /v1.0/telemetry/summary trên ryu_app.py.
  └──> Vấn đề 04: Đổi đường dẫn controller/monitor.py -> backend_ai/adapters/sdn/ (làm sau cùng).
```

Sau khi hoàn tất mỗi nhóm, chạy lại toàn bộ regression test suite **207+ bài test** để nghiệm thu chất lượng hệ thống.
