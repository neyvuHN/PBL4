# PBL4: Hệ Thống Giám Sát Lưu Lượng và Tự Động Điều Phối Tài Nguyên Mạng Dựa Trên Dự Đoán Bằng AI

> **Đồ án PBL4 - Khoa Công Nghệ Thông Tin / Điện Tử Viễn Thông**  
> *AI-Driven Network Traffic Monitoring & Dynamic Resource Orchestration System (SDN + AI)*

---

**NHỚ FIX LẠI CÁCH TÌM ĐƯỜNG ĐI GIỮA CÁC NODE BẰNG DYNAMIC TRAFFIC ENGINEERING: ở file mine/Roadmap_AI_Traffic_Engineering**

## 📌 Sơ Đồ Cấu Trúc Dự Án (5 Phân Hệ Chuyên Biệt)

Dự án được chuẩn hóa và phân chia thành **5 phân hệ chức năng riêng biệt** giúp tối ưu hóa làm việc nhóm và bảo trì:

```text
.
├── data/                         # Phân hệ Dữ liệu huấn luyện & Weights
│   ├── raw/                      # Dataset CSV tải về (Kaggle / GÉANT)
│   ├── processed/                # Dữ liệu sau khi làm sạch và định dạng
│   └── checkpoints/              # File weights mô hình đã train (.pt / .onnx)
│
├── network/                      # Phân hệ Giả lập Mạng (Network Member)
│   ├── topo_v1.py                # Script khởi tạo topology mạng Mininet (17 Switches & WAN)
│   ├── traffic_generator.py      # Script chạy iPerf3 / Scapy tạo lưu lượng động
│   └── config.py                 # Cấu hình IP, Port, băng thông mặc định & ngưỡng chuyển mạch
│
├── controller/                   # Phân hệ SDN Controller (Network Member)
│   ├── ryu_app.py                # File chính chạy Ryu Controller (OpenFlow 1.3)
│   ├── monitor.py                # Thu thập thông số (Flow stats, Port stats, Throughput)
│   ├── flow_manager.py           # Đẩy Flow Rule xuống OpenFlow Switch (bẻ tuyến, QoS)
│   └── client.py                 # Client định kỳ gửi chỉ số telemetry lên Backend API
│
├── backend_ai/                   # Phân hệ Backend & AI Engine (AI/Backend Member)
│   ├── main.py                   # Khởi tạo ứng dụng FastAPI & Middleware CORS
│   ├── api/
│   │   ├── routes.py             # Endpoints REST: nhận telemetry, lấy trạng thái, manual override
│   │   └── websocket.py          # WebSocket server đẩy luồng telemetry 1Hz lên Dashboard
│   ├── ai/
│   │   ├── model.py              # Định nghĩa kiến trúc mạng thần kinh (PyTorch Time-Series Forecaster)
│   │   ├── predictor.py          # Nạp model từ checkpoints và thực thi suy luận real-time
│   │   └── train.py              # Script tiền xử lý dữ liệu và huấn luyện mô hình
│   ├── decision/
│   │   └── policy.py             # Logic ra quyết định tự trị (Rule-based: ngưỡng băng thông 85%)
│   └── schemas.py                # Pydantic models (chuẩn hóa dữ liệu JSON đầu vào/đầu ra)
│
├── frontend/                     # Phân hệ Giao diện Dashboard Web NOC (Frontend Member)
│   ├── public/                   # Static assets
│   └── src/
│       ├── components/           # Biểu đồ (TrafficChart), thẻ Metric, sơ đồ Topo Canvas, Console
│       ├── services/             # Client gọi REST API & WebSocket kết nối backend FastAPI
│       └── app/                  # Next.js App Router (Dashboard trung tâm)
│
├── requirements.txt              # Thư viện Python tổng hợp cho dự án
├── docker-compose.yml            # Containerize Backend AI + Frontend Dashboard
└── README.md                     # Hướng dẫn chi tiết vận hành từng phân hệ
```

---

## 🛠️ Hướng Dẫn Vận Hành Từng Phân Hệ

### 1. Phân hệ Backend & AI (`backend_ai/`)

Khởi chạy REST API và WebSocket Realtime Engine bằng FastAPI:

```bash
# 1. Khởi tạo & kích hoạt Virtual Environment (cô lập thư viện cho project)
python3 -m venv .venv
source .venv/bin/activate  # Trên Linux/WSL2
# Hoặc trên Windows PowerShell: .venv\Scripts\Activate.ps1

# 2. Cài đặt các thư viện Python
pip install -r requirements.txt

# 3. Khởi chạy FastAPI Backend Server
python -m backend_ai.main
# Hoặc: uvicorn backend_ai.main:app --host 0.0.0.0 --port 8000 --reload
```
- API Documentation (Swagger UI): `http://localhost:8000/docs`
- REST Endpoint Telemetry: `http://localhost:8000/api/network/status`
- WebSocket Telemetry Feed: `ws://localhost:8000/ws/telemetry`

### 2. Phân hệ Giao diện Web NOC (`frontend/`)

```bash
# 1. Di chuyển vào thư mục frontend
cd frontend

# 2. Cài đặt các gói npm
npm install

# 3. Khởi chạy server giao diện Next.js
npm run dev
```
Trang Dashboard sẽ chạy tại: `http://localhost:3000`

### 3. Phân hệ SDN Controller (`controller/`)

Cài đặt & Đồng bộ môi trường Ryu Controller tự động:
```bash
# 1. Chuyển vào thư mục đồ án trong WSL2
cd /mnt/d/Learn/School/PBL4

# 2. Khởi chạy script cài đặt tự động (Cài dependencies & tự sửa lỗi ALREADY_HANDLED)
bash setup_env.sh

# 3. Kích hoạt môi trường ryu-env
source ryu-env/bin/activate
```

Khởi chạy Ryu OpenFlow 1.3 Controller:

```bash
# Chạy trực tiếp qua ryu-manager trong ryu-env
ryu-env/bin/ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology --verbose

# Hoặc khi đã activate venv (source ryu-env/bin/activate):
ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology --verbose
```

### 4. Phân hệ Giả Lập Mạng Mininet (`network/`)

Lưu ý: Yêu cầu môi trường Linux/WSL2 có quyền `root` (sudo) và đã cài đặt Mininet & iPerf3.

```bash
# 1. Khởi tạo Topology Mininet 17 Switches (topo_v1)
sudo PYTHONPATH=. python3 topo_v1.py

# 2. Sinh lưu lượng tải đột biến trong Mininet CLI
mininet> h_traf_a iperf3 -c 10.0.4.11 -u -b 65M -t 60
```

---

## 🐳 Khởi Chạy Nhanh Với Docker Compose

```bash
# Khởi chạy toàn bộ hệ thống Backend AI & Frontend Web NOC trong Container
docker-compose up --build
```

- **Web Dashboard NOC**: `http://localhost:3000`
- **Backend FastAPI Docs**: `http://localhost:8000/docs`

---

## 🌐 Kiến Trúc Tái Hiện Tuyến & Giám Sát Topology (Controller-Authoritative Architecture)

Hệ thống tuân thủ nghiêm ngặt **Hiến chương SDN (Constitution Principle VIII)** về việc cấm tuyệt đối Hardcode, Silent Fallback và Mock Data. Cơ chế hiển thị tuyến đường trên Dashboard được xây dựng theo kiến trúc **Controller-Authoritative Pipeline**:

```mermaid
flowchart LR
    subgraph Data_Control_Plane["Tầng Mạng & Điều Khiển SDN"]
        Host["Host phát lưu lượng"] --> Ryu["Ryu Controller (Weighted Dijkstra)"]
        Ryu -->|Cài FlowMod| OVS["Switch OVS"]
        Ryu -->|Lưu tuyến thực tế| Routes["self.installed_routes"]
    end

    subgraph Management_Plane["Tầng Quản Lý & Trực Quan Hóa (Dashboard)"]
        Routes -->|REST: /v1.0/topology/active_routes| Monitor["ControllerMonitor"]
        Monitor --> TopoService["TopologyService (Semantic Resolver)"]
        Meta["topology_metadata.json (Zones, Profiles, Colors)"] --> TopoService
        TopoService -->|REST: /api/v1/topology| Canvas["Frontend Topology Canvas"]
    end
```

### Nguyên Lý Vận Hành:
1. **Single Source of Truth (Điểm Tựa Chân Lý Duy Nhất)**:
   - Ryu Controller là bộ não tính toán đường đi (Weighted Dijkstra) và trực tiếp quản lý bảng `self.installed_routes`.
   - Ryu xuất endpoint chuẩn: `GET /v1.0/topology/active_routes`.
2. **Không Dò Ngược Mù Mờ (No Hop-by-Hop Reverse Tracing)**:
   - Thay vì đi hỏi từng Switch OpenFlow (dễ đứt gãy do race condition hoặc flow timeout), `TopologyService` đọc trực tiếp danh sách tuyến từ Ryu Controller.
   - Khi mạng IDLE: `active_flow_paths = []`, tuyệt đối không sinh luồng "ma" từ bất kỳ chi nhánh nào.
   - Khi có lưu lượng: Dashboard vẽ chính xác 100% từng bước nhảy mà Ryu đã cài đặt vào phần cứng.
3. **Phân Tách Rõ Ràng Cấu Hình & Nghiệp Vụ (Separation of Concerns)**:
   - Toàn bộ mã màu (`color_hex`), nhãn hiển thị và vai trò liên kết được nạp tự động từ `topology_metadata.json`.
   - `TopologyService` và `FlowPathTracer` thuần túy xử lý logic nghiệp vụ, không chứa bất kỳ chuỗi ID hay từ điển màu sắc gán cứng nào.
