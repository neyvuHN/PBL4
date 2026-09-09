# PBL4 - Backend: SDN & AI Autonomous Orchestration Engine

Hệ thống phân hệ Backend xử lý Giám sát lưu lượng (Telemetry), Dự đoán nghẽn mạng bằng AI (Time-series LSTM), và Tự động điều phối tài nguyên mạng (OpenFlow/tc Orchestrator).

---

## 🏛️ Kiến Trúc Thiết Kế

Hệ thống được thiết kế theo sự kết hợp của:
1. **MAPE-K Loop** (Monitor - Analyze - Plan - Execute over Knowledge Base)
2. **Clean Architecture (Hexagonal / Ports & Adapters)**
3. **Event-Driven Architecture (Pub/Sub Event Bus)**

---

## 📂 Sơ Đồ Cấu Trúc Mã Nguồn

```text
backend/
├── src/
│   ├── domain/                  # 1. CORE DOMAIN (Độc lập, không phụ thuộc thư viện ngoại vi)
│   │   ├── entities/            # Thực thể Flow, Link, Topology
│   │   ├── value_objects/       # FiveTuple, QoSProfile (Hard QoS vs Best Effort)
│   │   └── ports/               # Interfaces trừu tượng (ISdnDriver, ITrafficPredictor, ITelemetryCollector)
│   │
│   ├── application/             # 2. APPLICATION USE CASES (Logic vòng lặp MAPE-K)
│   │   ├── use_cases/
│   │   │   ├── collect_telemetry.py   # [M - Monitor] Thu thập chỉ số theo sliding window
│   │   │   ├── predict_traffic.py     # [A - Analyze] Dự báo lưu lượng T+5s bằng AI
│   │   │   ├── allocate_resources.py  # [P - Plan] Ra quyết định hành động điều phối
│   │   │   └── execute_policy.py      # [E - Execute] Đẩy luật xuống Data Plane
│   │   └── services/
│   │       ├── orchestration_engine.py# Điều phối toàn bộ vòng lặp MAPE-K
│   │       └── state_manager.py       # [K - Knowledge] Quản lý State Space và Logs
│   │
│   ├── infrastructure/          # 3. ADAPTERS NGOẠI VI (Kết nối các thư viện & công nghệ cụ thể)
│   │   ├── telemetry/           # RyuTelemetryAdapter (Đọc thống kê lưu lượng)
│   │   ├── sdn/                 # RyuSdnAdapter (FlowMod OpenFlow) & LinuxTcAdapter
│   │   ├── ai/                  # PyTorchLSTMAdapter (Tải model và suy diễn thời gian thực)
│   │   ├── messaging/           # EventBus (Truyền tin bất đồng bộ)
│   │   └── persistence/         # InMemoryMetricsRepository (Ring buffer lưu chuỗi thời gian)
│   │
│   └── api/                     # 4. ENTRY POINTS & GIAO TIẾP FRONTEND
│       ├── main.py              # FastAPI Application Server
│       ├── routes_telemetry.py  # REST API endpoints cho Web Dashboard
│       └── websocket_feed.py    # WebSocket đẩy dữ liệu thời gian thực
│
├── ai_models/                   # Mô hình học máy & kịch bản huấn luyện
│   ├── lstm_model.py            # Khởi tạo mạng nơ-ron PyTorch LSTM
│   └── train_lstm.py            # Huấn luyện mô hình từ dữ liệu log
│
├── network_env/                 # Môi trường mạng mô phỏng (Mininet)
│   ├── topology.py              # Kịch bản Mininet (S1, S2, S3, H1, H2, H3)
│   └── traffic_generator.py     # Sinh tải mạng bình thường & đột biến (iPerf3)
│
└── requirements.txt             # Danh sách thư viện Python
```

---

## 🚀 Hướng Dẫn Cài Đặt & Khởi Chạy Backend

1. **Tạo môi trường ảo Python**:
   ```bash
   python -m venv venv
   # Windows:
   .\venv\Scripts\activate
   # Linux/MacOS:
   source venv/bin/activate
   ```

2. **Cài đặt thư viện**:
   ```bash
   pip install -r backend/requirements.txt
   ```

3. **Khởi chạy FastAPI Server**:
   ```bash
   uvicorn backend.src.api.main:app --host 0.0.0.0 --port 8000 --reload
   ```
   API Docs Swagger UI: `http://localhost:8000/docs`
