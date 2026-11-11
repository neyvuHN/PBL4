# TÀI LIỆU KIẾN TRÚC HỆ THỐNG: PHÂN BIỆT 3 BÀI TOÁN & FLOW THỰC THI (TUẦN TỰ / SONG SONG)

> **Dự án**: AI-Driven Network Traffic Monitoring & Dynamic Resource Orchestration System (PBL4)  
> **Phiên bản kiến trúc**: MARL 2-Tier + SDN OpenFlow Controller (17 Switches)

---

## 📌 PHẦN 1: BẢNG SO SÁNH PHÂN BIỆT 3 BÀI TOÁN CỐT LÕI

```mermaid
flowchart LR
    A["1. BÀI TOÁN GIÁM SÁT\n(Telemetry Monitoring)"] -->|"Dữ liệu thực tế\n(QoS Metrics)"| B["2. BÀI TOÁN DỰ ĐOÁN\n(AI Forecasting & Classifier)"]
    B -->|"Dự báo & Nhãn nghẽn\n(State / Class)"| C["3. BÀI TOÁN ĐIỀU PHỐI\n(SDN Policy Orchestration)"]
    C -.->|"Tác động FlowMod / Meter\n(Hạ tải cho Switch)"| A
```

| Tiêu chí | 1. BÀI TOÁN GIÁM SÁT (Monitoring) | 2. BÀI TOÁN DỰ ĐOÁN (Forecasting / Classification) | 3. BÀI TOÁN ĐIỀU PHỐI (Orchestration / Control) |
| :--- | :--- | :--- | :--- |
| **Câu hỏi cần trả lời** | *Hệ thống mạng hiện tại đang diễn ra điều gì?* | *Sắp tới mạng sẽ như thế nào? Trạng thái mạng thuộc loại nghẽn nào?* | *Cần can thiệp hành động gì để mạng không bị nghẽn?* |
| **Bản chất toán học** | Thu thập thống kê bộ đếm byte/packet từ phần cứng Switch theo thời gian thực ($t$). | • Mô hình học sâu chuỗi thời gian (LSTM / GRU).<br>• Học tăng cường phân loại Q-Learning (Agent 1). | • Markov Decision Process (MDP - DQN Agent 2).<br>• Cài đặt OpenFlow FlowMod & Meter Table. |
| **File đảm nhiệm** | • `controller/ryu_app.py`<br>• `backend_ai/api/routes.py`<br>• `backend_ai/api/websocket.py` | • `backend_ai/ai/predictor.py` + `model.py`<br>• `backend_ai/marl/core/classifier_agent.py` | • `backend_ai/marl/core/decision_agent.py`<br>• `backend_ai/marl/orchestrator.py`<br>• `controller/flow_manager.py` |
| **Đầu vào (Input)** | Gói tin OpenFlow `OFPPortStatsReply` từ các Switch (`s1` $\to$ `s17`). | • Lịch sử 20 bước băng thông gần nhất.<br>• Vector 5 chỉ số QoS (Delay, Loss, Jitter, Throughput, Utilization). | • Nhãn nghẽn từ Agent 1 (`CongestionClass`).<br>• Vector trạng thái 12 chiều (`create_state_vector`). |
| **Đầu ra (Output)** | Các chỉ số thực: Throughput (Mbps), Latency (ms), Packet Loss (%), Link Util (%). | • Dự báo băng thông tại $t+1$ (Mbps).<br>• Phân loại 4 nhãn: `Efficient`, `Loss-degraded`, `Delay-degraded`, `Congested`. | Một trong 6 hành động (`A1` $\to$ `A6`): Duy trì, Tăng/Giảm Meter Rate, Bẻ tuyến (`Reroute` sang Path B). |

---

## 📌 PHẦN 2: PHÂN TÍCH CƠ CHẾ THỰC THI (SONG SONG vs TUẦN TỰ)

Hệ thống được thiết kế theo mô hình **Hybrid Event-Driven Architecture**:
1. **Các tiến trình độc lập chạy SONG SONG (Asynchronous Background Workers)** để không làm nghẽn (non-blocking) hệ thống.
2. **Bên trong mỗi chu kỳ điều khiển (Control Clock Cycle = 200ms) là một chuỗi xử lý TUẦN TỰ (Sequential Pipeline)**.

```mermaid
sequenceDiagram
    autonumber
    participant SW as Mininet Switches (topo_v1)
    participant Ryu as Ryu Controller (Port 8080)
    participant Worker as Telemetry Worker (routes.py)
    participant Agent1 as Classifier Agent 1
    participant Agent2 as Decision Agent 2
    participant FlowMgr as Flow Manager
    participant NOC as Web NOC Dashboard

    Note over SW,Ryu: [TIẾN TRÌNH SONG SONG 1 & 2] Thu thập Port Stats liên tục
    Ryu->>SW: OFPPortStatsRequest (Mỗi 1s)
    SW-->>Ryu: OFPPortStatsReply (rx_bytes, tx_bytes, rx_dropped)

    Note over Worker,NOC: [TIẾN TRÌNH TUẦN TỰ TRONG 1 CHU KỲ POLLING (200ms)]
    Worker->>Ryu: GET /stats/port/{dpid} (BÀI TOÁN 1: GIÁM SÁT)
    Ryu-->>Worker: JSON Raw Port Counters
    Worker->>Worker: Tính Throughput, Delay, Loss, Link Util

    Worker->>Agent1: predict_class(QoS Vector) (BÀI TOÁN 2: DỰ ĐOÁN)
    Agent1-->>Worker: Nhãn nghẽn: Congested (HIGH)

    Worker->>Agent2: select_action(Congestion Class, QoS) (BÀI TOÁN 3: ĐIỀU PHỐI)
    Agent2-->>Worker: Hành động tối ưu: A4 / A6 (Reroute sang Path B)

    alt Có hành động Reroute hoặc Rate Limit
        Worker->>FlowMgr: reroute_traffic(target_path="PATH_B")
        FlowMgr->>Ryu: POST /stats/flowentry/modify (OFPFlowMod)
        Ryu->>SW: Đổi cổng Output Switch sang s16 (Path B)
    end

    Worker->>NOC: WebSocket Broadcast Telemetry + MARL Decision
```

---

## 📌 PHẦN 3: CHI TIẾT CÁC FILE TRONG FLOW VẬN HÀNH

### A. Vận hành Song Song (Parallel Execution)
* **Terminal 1 (`controller/ryu_app.py`)**: Lắng nghe sự kiện OpenFlow trên port `6653` và phục vụ REST API trên port `8080`. Chạy hoàn toàn độc lập với AI.
* **Terminal 2 (`topo_v1.py` / `traffic_generator.py`)**: Giả lập mạng 17 switches và bơm lưu lượng iperf3/MAWI liên tục.
* **Terminal 3 (`backend_ai/main.py`)**: Khởi chạy FastAPI server, quản lý WebSocket connections cho hàng chục clients mà không bị nghẽn.
* **Background Task (`ryu_polling_loop` trong `routes.py`)**: Vòng lặp `asyncio.sleep(0.2)` kích hoạt định kỳ 5 lần mỗi giây.

### B. Vận hành Tuần tự trong 1 chu kỳ (Sequential Pipeline)
Khi `ryu_polling_loop()` thức dậy mỗi 200ms, nó thực hiện các bước tuần tự bắt buộc:
1. **Bước 1 (Giám sát)**: Gọi REST API Ryu Controller để lấy bộ đếm `port_stats` $\to$ Chuẩn hóa thành các chỉ số mạng `calc_delay`, `calc_loss`, `calc_jitter`, `calc_util`.
2. **Bước 2 (Dự đoán)**:
   * Chạy `TrafficPredictor.predict()` lấy kết quả dự báo băng thông 1 giây tới.
   * Chuyển bộ chỉ số vào `CongestionClassifierAgent` (Agent 1) để phân loại trạng thái tắc nghẽn.
3. **Bước 3 (Điều phối)**:
   * Chuyển nhãn nghẽn vào `DQNDecisionAgent` (Agent 2) để chọn hành động tối ưu (`A1` $\to$ `A6`).
   * Nếu Agent 2 yêu cầu chuyển tuyến: Gọi `flow_manager.py` hoặc Ryu REST API để ghi đè bảng OpenFlow `FlowMod` ngay tức thì.
4. **Bước 4 (Hiển thị)**:
   * Đóng gói toàn bộ kết quả vào WebSocket JSON và bắn về Web NOC Dashboard.

