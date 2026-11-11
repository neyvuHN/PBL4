# HƯỚNG DẪN KHỞI CHẠY 4 TERMINAL MÔ PHỎNG MẠNG MININET & QUÁ TẢI LƯU LƯỢNG (PBL4)

> **Dự án PBL4**: AI-Driven Network Traffic Monitoring & Dynamic Resource Orchestration System  
> **Tài liệu hướng dẫn nội bộ chuẩn dùng cho toàn bộ dự án ( Topology topo_v1 với 17 Switches).**

---

## 📌 1. Tổng Quan Kiến Trúc 4 Terminal

Hệ thống được chia thành 4 phân hệ chính chạy trên 4 Terminal riêng biệt (trên môi trường Linux / WSL2):

```
┌─────────────────────────────────────────┐      ┌─────────────────────────────────────────┐
│        TERMINAL 1: RYU CONTROLLER       │      │       TERMINAL 2: MININET TOPOLOGY      │
│  - Điều khiển chuyển mạch OpenFlow 1.3  │      │  - Sơ đồ mạng chuẩn topo_v1 (17 Switches)│
│  - Cung cấp REST API (Port 8080)        │      │  - topo_v1.py / network/topo_v1.py      │
└────────────────────┬────────────────────┘      └────────────────────┬────────────────────┘
                     │                                                │
                     ▼                                                ▼
┌─────────────────────────────────────────┐      ┌─────────────────────────────────────────┐
│       TERMINAL 3: BACKEND AI ENGINE     │      │        TERMINAL 4: FRONTEND NOC         │
│  - FastAPI REST API & WebSocket Feed    │      │  - Giao diện Dashboard Next.js          │
│  - PyTorch LSTM Predictor & Policy Engine│     │  - Giám sát luồng mạng & bẻ tuyến Realtime│
└─────────────────────────────────────────┘      └─────────────────────────────────────────┘
```

---

## 🛠️ 2. Chuẩn Bị Môi Trường Trước Khi Chạy

1. **Yêu cầu hệ thống**: Linux Ubuntu 22.04 LTS hoặc Windows 11 tích hợp WSL2 (Ubuntu).
2. **Cài đặt dependencies cơ bản**:
   ```bash
   sudo apt update
   sudo apt install -y mininet openvswitch-switch iperf3 python3-pip python3-venv
   ```
3. **Đồng bộ môi trường tự động**:
   ```bash
   # Tạo ryu-env và tự động sửa lỗi tương thích Ryu Controller
   bash setup_env.sh

   # Khởi tạo virtualenv cho Backend AI
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

---

## 🚀 3. Hướng Dẫn Chi Tiết Khởi Chạy 4 Terminal

---

### 1️⃣ Terminal 1: Khởi Chạy Ryu SDN Controller
* **Mục đích**: Chạy Ryu Controller (OpenFlow 1.3) điều khiển Open vSwitch và mở HTTP REST API lắng nghe tại port `8080`.
* **Thực thi**:
  ```bash
  # Kích hoạt venv Ryu
  source ryu-env/bin/activate

  # Khởi chạy Ryu Controller App cùng REST Engine
  ryu-manager controller/ryu_app.py ryu.app.ofctl_rest --verbose
  ```
  *(Khi khởi chạy thành công, Terminal 1 sẽ báo lắng nghe trên port 6653 và 8080).*

---

### 2️⃣ Terminal 2: Khởi Chạy Mạng Mô Phỏng Mininet (`topo_v1` - 17 Switches)

Topology nâng cao chính thức của dự án gồm 17 OpenFlow Switches, 14 Hosts và hệ thống đường truyền Multipath WAN:
- **Path A (`s15`)**: Băng thông **20 Mbps**, Delay 20ms
- **Path B (`s16`)**: Băng thông **50 Mbps**, Delay 10ms
- **Backup Path (`s17`)**: Băng thông **10 Mbps**, Delay 30ms

* **Thực thi**:
  ```bash
  sudo PYTHONPATH=. python3 topo_v1.py
  # Hoặc: sudo PYTHONPATH=. python3 network/topo_v1.py
  ```

*(Sau khi khởi chạy thành công, Terminal 2 dừng lại tại con trỏ lệnh `mininet>`. Terminal 3 sẽ báo `Switches: 17`)*.

---

### 3️⃣ Terminal 3: Khởi Chạy Backend AI & Telemetry Collector
* **Mục đích**: Chạy server FastAPI, thu thập số liệu telemetry thời gian thực (1s/lần), thực thi mô hình PyTorch LSTM để dự báo lưu lượng và ra quyết định chuyển tuyến tự động.
* **Thực thi**:
  ```bash
  # Kích hoạt venv Backend AI
  source .venv/bin/activate

  # Chạy FastAPI Backend Server
  python -m backend_ai.main
  ```
  *(REST API: `http://localhost:8000/docs` | WebSocket: `ws://localhost:8000/ws/telemetry`)*

---

### 4️⃣ Terminal 4: Khởi Chạy Web NOC Dashboard (Giao Diện)
* **Mục đích**: Hiển thị sơ đồ mạng động, đồ thị băng thông thời gian thực và log cảnh báo quá tải cho quản trị viên.
* **Thực thi**:
  ```bash
  cd frontend
  npm run dev
  ```
  👉 Truy cập Dashboard tại trình duyệt: `http://localhost:3000`

---

## 🔥 4. Bộ 5 Kịch Bản Thử Nghiệm Chuyên Sâu Trong Mininet (Advanced Test Scenarios)

Hệ thống cung cấp công cụ tự động [`network/scenario_runner.sh`](file:///e:/Trinh_KHDL/HockyV/PBL/Source/PBL4/network/scenario_runner.sh) tích hợp sẵn 5 kịch bản mạng chuyên sâu, đa luồng để kiểm chứng toàn diện khả năng thích nghi của mô hình MARL:

```
┌────────────────────────────────────────────────────────────────────────┐
│             BỘ 5 KỊCH BẢN THỬ NGHIỆM CHUYÊN SÂU TRONG MININET          │
├────────────────────────────────────────────────────────────────────────┤
│  Kịch bản 1: Sốc tải Xung nhịp (Pulse Wave & Micro-Burst Dynamics)     │
│  Kịch bản 2: Cạnh tranh Luồng Đa Chi nhánh (Site A + Site B + Main)    │
│  Kịch bản 3: Thử thách 4 Phân lớp Suy hao QoS (Delay, Loss, Jitter)    │
│  Kịch bản 4: Vết Lưu Lượng Thực Tế MAWI Project (Dynamic Trace)        │
│  Kịch bản 5: Chu trình Đo kiểm 120s Toàn diện (Full Automated Pipeline)│
└────────────────────────────────────────────────────────────────────────┘
```

---

### 🎯 Kịch bản 1: Sốc Tải Xung Nhịp Đột Biến (Pulse Wave & Micro-Burst)
* **Mục tiêu**: Kiểm tra phản xạ tức thời và độ ổn định (tránh hiện tượng bẻ tuyến sai lệch khi gặp xung nhịp ngắn hạn).
* **Tiến trình**: 15s tải bình thường (15M) $\rightarrow$ 15s nổ xung cực đại (65M) $\rightarrow$ 10s hạ nhiệt (10M) $\rightarrow$ 15s đợt bão thứ hai (90M).
* **Lệnh chạy trong Mininet (Terminal 2)**:
  ```bash
  mininet> h_traf_a bash network/scenario_runner.sh 1
  ```

---

### 🎯 Kịch bản 2: Cạnh Tranh Luồng Đồng Thời Đa Chi Nhánh (Multi-Site Contention)
* **Mục tiêu**: Giả lập môi trường thực tế khi 3 chi nhánh cùng đổ dữ liệu về Data Center:
  - **Site A (`h_traf_a`)**: 30 Mbps truyền tệp lớn tới File Server (`10.0.4.23`).
  - **Site B (`h_traf_b`)**: 25 Mbps truy vấn Cơ sở dữ liệu (`10.0.4.21`).
  - **Main Site (`h_sales`)**: 15 Mbps giao dịch ứng dụng Web/ERP (`10.0.4.11`).
* **Tổng tải**: **70 Mbps** dồn vào Core switch (vượt xa dung lượng 20 Mbps của WAN Path A).
* **Kỳ vọng MARL**: Agent 2 phân tách luồng Site A sang Path B (50 Mbps), giữ luồng Site B trên Path A, bảo vệ toàn vẹn dịch vụ nghiệp vụ.
* **Lệnh chạy trong Mininet (Terminal 2)**:
  ```bash
  mininet> h_traf_a bash network/scenario_runner.sh 2
  ```

---

### 🎯 Kịch bản 3: Kiểm Thử 4 Phân Lớp Suy Hao QoS (Q-Learning Classifier Matrix)
* **Mục tiêu**: Thử thách khả năng nhận dạng của Agent 1 qua đủ 4 phân lớp của bài báo:
  1. **Efficient**: Tải chuẩn 10 Mbps (Delay < 30ms, Loss < 1%) $\rightarrow$ Action `A1` (Duy trì).
  2. **Delay-degraded**: Tải gói tin kích thước lớn 1400B dồn dập $\rightarrow$ Action `A6` (Bẻ tuyến tức thì).
  3. **Loss-degraded**: Bơm UDP gói nhỏ 256B dồn dập gây rớt hàng đợi $\rightarrow$ Action `A3` (Bóp tải qua Meter).
  4. **Congested**: Bão lưu lượng 80 Mbps $\rightarrow$ Action `A4` (Bóp tải + Bẻ tuyến sang WAN 2).
* **Lệnh chạy trong Mininet (Terminal 2)**:
  ```bash
  mininet> h_traf_a bash network/scenario_runner.sh 3
  ```

---

### 🎯 Kịch bản 4: Vết Lưu Lượng Thực Tế MAWI WIDE Project (Dynamic Speed Replay)
* **Mục tiêu**: Bắn 60.000 gói tin thực tế trích xuất từ Internet gateway Nhật Bản theo các nấc tốc độ tăng dần:
  - 15 Mbps (Tải thực bình thường) $\rightarrow$ 45 Mbps (Quá tải thực) $\rightarrow$ 70 Mbps (Bão tải cực đại).
* **Lệnh chạy trong Mininet (Terminal 2)**:
  ```bash
  mininet> h_traf_a bash network/scenario_runner.sh 4
  ```

---

### 🎯 Kịch bản 5: Chu Trình Đo Kiểm 120s Toàn Diện (Full Automated Suite)
* **Mục tiêu**: Tự động chạy tuần tự toàn bộ chu trình 120 giây liên hoàn (Baseline $\rightarrow$ Surge $\rightarrow$ Multi-site $\rightarrow$ MAWI PCAP $\rightarrow$ Cooldown).
* **Tự động xuất báo cáo**: Ngay khi kết thúc 120 giây, hệ thống tự động xuất toàn bộ số liệu và đồ thị vào:
  - Markdown: `docs/MARL_EVALUATION_REPORT.md`
  - Web HTML: `docs/MARL_EVALUATION_REPORT.html`
* **Lệnh chạy trong Mininet (Terminal 2)**:
  ```bash
  mininet> h_traf_a bash network/scenario_runner.sh 5
  ```

---

## 📊 5. Diễn Biến Hoạt Động & Kiểm Tra Hệ Thống

1. **Terminal 2 (Mininet)**: Luồng iPerf3 65M vượt ngưỡng 20M của Path A gây ra mất gói và tăng latency.
2. **Terminal 3 (Backend AI)**:
   - Telemetry Collector ghi nhận throughput chạm ngưỡng 65.00 Mbps.
   - PyTorch LSTM Predictor cảnh báo quá tải trong $T+5s$.
   - Decision Engine gửi lệnh OpenFlow `FlowMod` tới Ryu Controller.
3. **Terminal 1 (Ryu Controller)**: Gửi thông điệp Flow Entry xuống OVS Switch để điều hướng luồng dữ liệu từ `s15` (Path A) sang `s16` (Path B - 50 Mbps).
4. **Terminal 4 (Dashboard Web)**:
   - Đồ thị băng thông hiển thị đỉnh nhọn màu đỏ.
   - Trạng thái đường truyền đổi từ `PRIMARY` sang `BACKUP` / `PATH_B`.
   - Log ghi nhận: `[AUTONOMOUS ACTION] Traffic rerouted successfully`.

---

## ⚡ 5. Quy Trình Bắn Mạng & Ghi Lại Số Liệu Thực Tế (MARL Live Benchmark Logging)

Để ghi lại toàn bộ số liệu đo đạc thực tế từ Switch Open vSwitch và tự động xuất biểu đồ thực nghiệm:

1. **Khởi chạy bộ ghi dữ liệu thực tế (Terminal 4 hoặc Terminal riêng)**:
   ```bash
   python backend_ai/marl/record_live_benchmark.py --duration 90
   ```
   *(Script sẽ theo dõi và hiển thị bảng dữ liệu thời gian thực từng giây: Throughput thật, Độ trễ thật, Mất gói thật, Tuyến đường, Action của Agent 2)*.

2. **Thực hiện bắn tải trong Mininet CLI (Terminal 2)**:
   * **Bật iPerf Server**:
     ```bash
     mininet> h_fileser iperf3 -s -D
     ```
   * **30 giây đầu - Bắn tải bình thường (20 Mbps)**:
     ```bash
     mininet> h_traf_a iperf3 -c 10.0.4.23 -b 20M -t 30
     ```
   * **30 giây tiếp theo - Bắn tải sốc nghẽn (100 Mbps)**:
     ```bash
     mininet> h_traf_a iperf3 -c 10.0.4.23 -b 100M -t 30
     ```

3. **Tự động xuất kết quả thực nghiệm thật**:
   Sau khi hết 90 giây (hoặc khi bạn nhấn `Ctrl+C`), script sẽ:
   * Lưu toàn bộ số liệu thật vào: `data/real_mininet_benchmark.csv`.
   * Tự động vẽ và xuất 2 biểu đồ thực nghiệm thật độ phân giải cao:
     * `docs/figures/real_mininet_throughput_delay.png` (Thông lượng & Trễ đo từ switch).
     * `docs/figures/real_mininet_actions_path.png` (Hành vi bẻ luồng sang Path B & phần thưởng thực tế).

---

## 🌐 6. Kịch Bản 5: Bắn Lưu Lượng Thực Tế MAWI PCAP Replay (Data-Driven SDN Demo)

> **Điểm nổi bật của Kịch bản 5**:  
> Thay vì sinh lưu lượng nhân tạo (synthetic traffic) đơn điệu bằng iPerf thông thường, Kịch bản 5 phát lại **60,000 gói tin thực tế** trích xuất từ tập dữ liệu quốc tế **MAWI WIDE Project** (chuẩn hóa địa chỉ IP nguồn `10.0.5.30` và IP đích `10.0.4.23`).  
> Điều này kiểm chứng khả năng của mô hình **MARL** khi đối mặt với phân phối kích thước gói tin (Packet Size) và khoảng cách thời gian giữa các gói (Inter-Arrival Time) phức tạp của Internet thực tế.

### 📌 1. Chuẩn bị file dữ liệu PCAP (Nếu chưa có)
File `data/processed/mawi_replay.pcap` (4.62 MB, 60,000 gói tin IPv4 hợp lệ 100%) đã được tạo sẵn. Nếu muốn tạo lại bất kỳ lúc nào:
```bash
python backend_ai/marl/prepare_mawi_replay.py
```

---

### 🚀 2. Các Bước Thực Hiện Demo Kịch Bản 5

#### Bước 1: Khởi chạy bộ ghi dữ liệu Benchmark thời gian thực (Terminal 4 hoặc Terminal riêng)
```powershell
.\run_benchmark.ps1
# Hoặc: python backend_ai/marl/record_live_benchmark.py --duration 90 --interval 0.5
```

#### Bước 2: Trong Terminal 2 (Mininet CLI `mininet>`), thực hiện phát lưu lượng thực tế

**Cách A — Sử dụng Script tiện ích tự động (Khuyến nghị):**
* **Chế độ 1: Tải bình thường (15 Mbps - Normal Traffic)**
  ```bash
  mininet> h_traf_a bash network/replay_mawi.sh normal
  ```
  *(Lưu lượng chạy mượt mà trên tuyến Path A - giới hạn 20 Mbps, Agent 2 duy trì A1/PATH_A)*.

* **Chế độ 2: Tải quá tải gây nghẽn (40 Mbps - Congestion Trigger)**
  ```bash
  mininet> h_traf_a bash network/replay_mawi.sh overload
  ```
  *(Lưu lượng vượt ngưỡng 20 Mbps của Path A -> Agent 1 cảnh báo nghẽn -> Agent 2 lập tức bẻ tuyến sang Path B dung lượng 50 Mbps)*.

* **Chế độ 3: Phát liên tục không giới hạn (Dành cho quay video/trình diễn hội đồng)**
  ```bash
  mininet> h_traf_a bash network/replay_mawi.sh continuous 35
  ```
  *(Phát liên tục ở tốc độ 35 Mbps; bấm `Ctrl + C` bất cứ lúc nào để dừng lại)*.

* **Chế độ 4: Bão lưu lượng cực đại (Burst Topspeed)**
  ```bash
  mininet> h_traf_a bash network/replay_mawi.sh burst
  ```

---

**Cách B — Bắn trực tiếp bằng lệnh `tcpreplay` trong Mininet CLI:**
```bash
# Bắn 30 Mbps, lặp lại 10 vòng
mininet> h_traf_a tcpreplay --intf1=h_traf_a-eth0 --mbps=30 --loop=10 data/processed/mawi_replay.pcap
```

---

### 🎯 3. Quan Sát và Kiểm Tra Kết Quả
1. **Terminal Mininet (Terminal 2)**:
   - Hiển thị thống kê `Actual: X packets sent ... Rated: ... Mbps`.
   - `Successful packets: 100%`, `Failed packets: 0`.
2. **Terminal Backend AI (Terminal 3)**:
   - Log ghi nhận: `[Backend MARL] BW: ~40.0M | Class: Congested / Efficient | Action: A2 | Path: PATH_B`.
   - Tốc độ lấy mẫu 0.2s - 0.5s ghi nhận tức thì sự biến thiên lưu lượng thực.
3. **Web NOC Dashboard (`http://localhost:3000`)**:
   - Biểu đồ thời gian thực hiển thị đường cong biến thiên theo đúng dạng sóng gói tin MAWI.
   - Sơ đồ topo hiển thị luồng dữ liệu chuyển hướng rực rỡ sang đường truyền `PATH_B` (Switch `s16`).
4. **Terminal Benchmark (Terminal 4)**:
   - Tự động xuất số liệu đo đạc thật vào `data/real_mininet_benchmark.csv`.
   - Tự động vẽ 2 biểu đồ thực nghiệm sắc nét tại thư mục `docs/figures/`.

---

## ❓ 7. Xử Lý Lỗi Thường Gặp (Troubleshooting)

### 🔴 Lỗi: `Switches: 3` hoặc `Switches: 4` ở Terminal Backend
* **Nguyên nhân**: Mininet cũ chưa được dọn dẹp sạch.
* **Khắc phục**: 
  1. Trong Mininet CLI gõ `exit`.
  2. Chạy lệnh dọn dẹp: `sudo mn -c`.
  3. Khởi chạy lại: `sudo PYTHONPATH=. python3 topo_v1.py`.

### 🔴 Lỗi: `ImportError: No module named mininet` khi chạy topo
* **Nguyên nhân**: Chưa thiết lập biến môi trường `PYTHONPATH` khi chạy lệnh `sudo`.
* **Khắc phục**: Thêm `PYTHONPATH=.` trước lệnh:
  ```bash
  sudo PYTHONPATH=. python3 topo_v1.py
  ```

### 🔴 Lỗi: `iperf3: command not found` trong Mininet CLI
* **Nguyên nhân**: Môi trường Linux chưa cài đặt công cụ iPerf3.
* **Khắc phục**: Chạy lệnh cài đặt trên Terminal Linux:
  ```bash
  sudo apt install -y iperf3
  ```
