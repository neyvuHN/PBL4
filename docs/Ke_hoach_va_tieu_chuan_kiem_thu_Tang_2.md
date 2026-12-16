# Kế Hoạch & Tiêu Chuẩn Kiểm Thử Nghiệm Thu Tầng 2: Backend AI & Orchestration Services

> **Tài liệu chuẩn hóa:** Phục vụ công tác kiểm thử độc lập, đảm bảo Tầng 2 (Backend AI & Orchestration Middleware) đạt chuẩn 100% theo các nguyên tắc trong [`.specify/memory/constitution.md`](../.specify/memory/constitution.md) và [`.specify/memory/agent_mistakes_anti_patterns_audit.md`](../.specify/memory/agent_mistakes_anti_patterns_audit.md) trước khi tích hợp lên Tầng 3 (Frontend Web NOC).

---

## 1. Mục Đích Tối Thượng Của Tầng 2 (Backend AI & Orchestration Middleware)

Trong toàn bộ chuỗi luồng dữ liệu 3 tầng:
$$\text{TẦNG 1 (Mininet / OVS / Ryu)} \longrightarrow \text{TẦNG 2 (FastAPI / AI Services)} \longrightarrow \text{TẦNG 3 (Frontend Web NOC)}$$

Tầng 2 đóng vai trò là **"Bộ Não Trung Tâm & Cầu Nối Chuẩn Hóa" (Central Intelligence & Normalization Gateway)**. Tầng 2 tiếp nhận sự thật thực nghiệm (Ground Truth) từ SDN Controller Tầng 1, tính toán suy luận AI, chuẩn hóa cấu trúc đồ thị mạng, đưa ra quyết định điều phối tự trị và phân phối dữ liệu chuẩn tắc xuống Frontend qua REST & WebSocket.

### Bốn Trụ Cột Trách Nhiệm Của Tầng 2:
1. **Chuẩn hóa đồ thị mạng động & Bất khả tri Topology (`topology_service.py`):**
   * Hợp nhất cấu trúc liên kết LLDP từ Ryu với metadata chuẩn tắc (`topology_metadata.json`).
   * Phân bổ thông số metric băng thông, độ trễ trên từng link vật lý dựa trên lý thuyết đồ thị tổng quát $G = (V, E)$, tuyệt đối không phụ thuộc vào tiền tố tên node (`"s"`) hay loại hình topo cố định.
2. **Quan sát mạng tuần tự, Zero Stale Data & Ngăn chặn Data Race (`telemetry_service.py`):**
   * Thực thi chu kỳ PULL định kỳ tuần tự nghiêm ngặt (Strict Sequential Execution), chống chồng lấn chu kỳ (Overlapping Polling Protection).
   * Quản lý bộ đệm lịch sử an toàn luồng, cô lập trạng thái mạng qua Atomic Snapshot.
   * Khi mất kết nối Controller: Lập tức chuyển trạng thái `is_controller_connected = False`, triệt tiêu dữ liệu đọng (Zero Stale Data), cấm lưu giữ số liệu cũ hay tự bịa số liệu mẫu.
3. **Suy luận AI thời gian thực & Hàm mục tiêu chi phí (`predictor.py`, `policy.py`, `cost_math.py`):**
   * Dự báo xu hướng lưu lượng ngắn hạn dựa trên dữ liệu lịch sử thực tế; nếu thiếu dữ liệu phải thông báo rõ trạng thái fallback heuristic có kiểm soát.
   * Đánh giá chi phí toàn diện trên tập $N$ đường đi ($P_1, \dots, P_N$) qua hàm mục tiêu chuẩn tắc, trích xuất 5-tuple của luồng voi (Elephant Flow) và ra lệnh nắn tuyến đối xứng.
4. **Phân phối API & WebSocket trung thực (`routes.py`, `websocket.py`):**
   * Cung cấp các endpoint RESTful và luồng WebSocket thời gian thực (1Hz) tuân thủ chặt chẽ Pydantic schemas, không che giấu lỗi hệ thống.

---

## 2. Danh Mục Các File Tầng 2 Cần Nghiệm Thu

| File thực thi | Trách nhiệm chính trong Tầng 2 | Nguy cơ vi phạm cần triệt tiêu |
| :--- | :--- | :--- |
| `backend_ai/main.py` | FastAPI App entrypoint, lifespan quản lý vòng lặp nền | Chạy task nền đè chồng, nuốt lỗi khi Ryu offline |
| `backend_ai/api/routes.py` | REST API routes (`/status`, `/topology`, `/telemetry`, `/control`) | Hardcode DPID switch, gán trạng thái mạng mặc định giả tạo |
| `backend_ai/api/websocket.py` | WebSocket streaming (`/ws/telemetry`), security frame & rate limit | Sinh telemetry giả lập khi mất kết nối controller |
| `backend_ai/schemas.py` | Pydantic data contracts cho Telemetry, Topology, Flow, Control | Giá trị default che giấu việc thiếu trường dữ liệu thực |
| `backend_ai/services/telemetry_service.py` | Singleton quản lý PULL tuần tự, state lock, idle detection | Chồng lấn chu kỳ polling, stale metrics khi ngắt controller |
| `backend_ai/services/topology_service.py` | Xây dựng đồ thị mạng động, phân bổ metric link, path discovery | Hardcode tên switch (`"s"`), fallback về fake core/access |
| `backend_ai/decision/policy.py` | Động cơ Autonomous Policy đánh giá ngưỡng và quyết định nắn tuyến | Giả định nhị phân `PRIMARY`/`BACKUP`, nắn luồng 1 chiều |
| `backend_ai/decision/cost_math.py` | SSOT tính toán hàm chi phí $Cost(p) = \alpha \cdot U + \beta \cdot D + \gamma \cdot H$ | Trùng lặp công thức toán hoặc không chuẩn hóa |
| `backend_ai/ai/predictor.py` | Dự báo lưu lượng T+5s bằng LSTM / Heuristic | Sinh số ảo ngẫu nhiên khi chưa đủ điểm dữ liệu |
| `backend_ai/adapters/sdn/controller_monitor.py` | Adapter giao tiếp Ryu REST có retry backoff | Nuốt lỗi hoặc trả về số liệu giả định |
| `backend_ai/adapters/sdn/flow_manager.py` | Adapter cài đặt FlowMod nắn tuyến đối xứng 2 chiều | Nắn tuyến 1 chiều, hardcode cổng chuyển tiếp |

---

## 3. Năm Nhóm Tiêu Chí Bắt Buộc Phải Thỏa Mãn (Acceptance Criteria)

```mermaid
flowchart LR
    C1["1. TOPOLOGY-AGNOSTIC<br/>(Principle XI & X)"]
    C2["2. ZERO MOCK & FAIL-FAST<br/>(Principle VIII)"]
    C3["3. CONCURRENCY & ZERO STALE<br/>(Principle VIII & IX)"]
    C4["4. MULTI-PATH & SYMMETRIC<br/>(Principle XI.2 & XI.3)"]
    C5["5. PULL LOOP INTEGRITY<br/>(Principle VIII & IX)"]

    C1 --- C2 --- C3 --- C4 --- C5
```

### Tiêu Chí 1: Bất Khả Tri Topology Tuyệt Đối (Principle XI & X)
- [ ] **Zero Hardcoded Nodes/Ports:** Không có bất kỳ switch name/dpid (`"s12"`, `"s14"`, `"s16"`, `12`, `14`) hay số cổng (`port=3`, `port=4`) cố định trong mã nguồn. Mọi cổng và target switch phải được phát hiện động từ topology metadata và OpenFlow flow table.
- [ ] **Device-Name-Agnostic:** Code phải chạy đúng trên đồ thị với định danh switch bất kỳ (`"sw_A"`, `"core_01"`, `"spine-1"`, `"node_99"`), cấm dùng `.replace("s", "")` để ép kiểu.
- [ ] **Cấm định kiến miền (No Multi-WAN Framing):** Hệ thống không đòi hỏi node phải có nhãn `"wan"` hay `"transit"`, hoạt động chuẩn xác trên đồ thị bất kỳ ($G = (V, E)$).
- [ ] **Chuẩn hóa ID đa hình (Polymorphism Normalization):** DPID ở bất kỳ dạng biểu diễn nào (`"0x0c"`, `"s12"`, `"12"`, `12`, `"000000000000000c"`) đều phải được parse thành công, không phát sinh `ValueError`.

### Tiêu Chí 2: Chống Mock Data & Cấm Silent Fallback (Principle VIII)
- [ ] **Trạng thái Mạng Idle trung thực:** Khi không có lưu lượng, danh sách flow trả về rỗng `[]`, tải trả về `0.0 Mbps`. Cấm tự bịa flow danh định hoặc gán nhãn `"PRIMARY"` khi mạng rảnh rỗi.
- [ ] **Cấm Nuốt Lỗi (`except: pass`):** 100% các khối `except` phải bắt biến `as e` và ghi log `logger.error(..., exc_info=True)`. Cấm việc bắt ngoại lệ rồi âm thầm trả về `0.0` hay `1000.0` mà không log.
- [ ] **Fail-Fast khi thiếu thuộc tính cấu hình:** Khi `topology_metadata.json` thiếu các thuộc tính bắt buộc (`capacity_mbps`, `base_delay_ms`), hệ thống phải lập tức ném ngoại lệ `KeyError` hoặc `ValueError`, cấm dùng fallback gán ngầm giá trị mặc định.
- [ ] **Báo cáo trung thực khi Ryu Offline:** Khi Controller ngắt kết nối, API phải trả về mã lỗi thích hợp (503 Service Unavailable hoặc trạng thái `is_controller_connected=False`), không trả về dữ liệu mẫu hay trạng thái giả định bình thường.

### Tiêu Chí 3: An Toàn Đồng Thời & Triệt Tiêu Dữ Liệu Đọng (Zero Stale Data - Principle VIII & IX)
- [ ] **Chống chồng lấn chu kỳ PULL (Overlapping Polling Protection):** `TelemetryService` sử dụng `_poll_lock` và cờ `_is_polling` để đảm bảo nếu một chu kỳ PULL kéo dài hơn `TELEMETRY_POLL_INTERVAL_SEC`, chu kỳ tiếp theo sẽ không chạy chồng lấn gây nghẽn socket và bão hòa CPU.
- [ ] **Atomic Snapshot Isolation:** Toàn bộ dữ liệu cấp phát ra ngoài (cho REST route, WebSocket stream) phải là bản sao snapshot độc lập (sao chép an toàn qua Thread Lock), không gây data race với luồng cập nhật.
- [ ] **Zero Stale Data khi đứt kết nối:** Ngay khi mất kết nối Controller, `latency_ms` và `packet_loss` chuyển thành `None`, `current_bandwidth = 0.0`, không lưu giữ số liệu cũ gây ngộ nhận mạng đang hoạt động.

### Tiêu Chí 4: Đánh Giá Đa Tuyến & Nắn Tuyến Đối Xứng (Principle XI.2 & XI.3)
- [ ] **Không giả định nhị phân `PRIMARY` / `BACKUP`:** Lựa chọn đường truyền phải đánh giá trên tập $N$ đường đi ($P_1, \dots, P_N$) thông qua hàm chi phí tổng quát $Cost(p)$, không phụ thuộc vào chuỗi tên hay cờ chuyển mạch 2 vị trí.
- [ ] **Nắn luồng đối xứng 2 chiều (Bidirectional Symmetric Steering):** Khi nắn luồng qua đường mới, `FlowManager` phải cài đặt đồng thời:
  * Forward Rule: Edge SW nguồn $\rightarrow$ Transit SW $\rightarrow$ Core/Edge SW đích.
  * Reverse Rule: Đảo ngược 5-tuple (`ipv4_src <-> ipv4_dst`, `tcp_src <-> tcp_dst`) từ đích $\rightarrow$ Transit SW $\rightarrow$ nguồn.
- [ ] **Selective Granularity:** Nắn luồng dựa trên 5-tuple của luồng voi (Elephant Flow), không bẻ thô toàn bộ cổng gây xáo trộn các luồng bình thường.

### Tiêu Chí 5: Tính Toàn Vẹn Của Luồng Đẩy WebSocket & Bảo Vệ Tài Nguyên
- [ ] **Strict Security & Rate Limit:** WebSocket stream `/ws/telemetry` phải từ chối các frame vượt kích thước (Message Size Limit) và ngắt kết nối khi client gửi ping dồn dập (Rate Limiting Protection).
- [ ] **Zero Mock WebSocket:** Khi mất kết nối Controller thật, luồng WebSocket tuyệt đối không phát sinh dữ liệu ngẫu nhiên/sóng sin, mà phải gửi snapshot trung thực với cờ `is_controller_connected: false`.

---

## 4. Kế Hoạch & Ma Trận Kiểm Thử Nghiệm Thu Tầng 2

### 4.1. Ma Trận Test Cấp Độ 1: Unit & Component Isolation Tests
* `tests/test_topology_service.py`: Kiểm thử xây dựng topo, link metrics, path discovery trên topo thực và topo tùy ý.
* `tests/test_telemetry_service.py`: Kiểm thử vòng lặp PULL tuần tự, chống chồng lấn, phát hiện IDLE, cơ chế Zero Stale Data.
* `tests/test_policy_engine.py`: Kiểm thử đánh giá $N$ đường đi, tính hàm chi phí, ra quyết định reroute/restore.
* `tests/test_cost_based_routing.py` & `tests/test_unit_routing_math.py`: Kiểm thử tính toán toán học của hàm chi phí.
* `tests/test_predictor.py`: Kiểm thử mô hình dự báo AI, kiểm tra hành vi an toàn khi thiếu checkpoint hoặc lịch sử ngắn.
* `tests/test_arbitrary_topology_layer2.py` *(Mới)*: Kiểm thử Tầng 2 độc lập hoàn toàn với bất kỳ topo lạ nào (Triangle 3 nodes, Ring 5 nodes, Mesh không có tiền tố `"s"`).

### 4.2. Ma Trận Test Cấp Độ 2: API & Contract Integration Tests
* `tests/test_main.py`: Kiểm thử vòng đời FastAPI, khởi tạo lifespan, xử lý ngoại lệ toàn cục.
* `tests/test_websocket_feed.py`: Kiểm thử kết nối WebSocket, bảo mật frame size, rate limit ping, và tính trung thực của snapshot stream.
* `tests/test_flow_manager.py`: Kiểm thử tính năng nắn luồng đối xứng Forward + Reverse, bắt lỗi khi Ryu offline.

### 4.3. Ma Trận Test Cấp Độ 3: Tích Hợp End-to-End với Tầng 1
* Khởi chạy đồng bộ Ryu Controller + Mininet (Tầng 1) và FastAPI Backend (Tầng 2).
* Kiểm tra FastAPI PULL trực tiếp Port Stats thực từ Ryu.
* Bắn tải iperf3 thực và kiểm tra quyết định nắn luồng tự trị của Tầng 2 tác động ngược xuống switch OVS của Tầng 1.
