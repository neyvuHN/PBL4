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

  # Khởi chạy Ryu Controller App cùng REST Engine & Topology Discovery
  ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology --verbose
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

## 🔥 4. Kịch Bản Sinh Lưu Lượng & Gây Quá Tải Dữ Liệu (Traffic Overload)

---

### 🎯 Kịch Bản Quá Tải Mạng `topo_v1` (Multipath WAN)
- Đường truyền **Path A (`s15`)** có giới hạn **20 Mbps**.
- Mục tiêu: Bơm **65 Mbps** từ Host `h_traf_a` tới Web Server `h_web1` (IP `10.0.4.11`) để làm ngập tuyến Path A và kích hoạt bẻ tuyến tự động sang **Path B (`s16` - 50 Mbps)**.

#### Bước 1: Khởi chạy iPerf3 Server tại Web Server `h_web1`
Trong **Terminal 2 (Mininet CLI `mininet>`)**:
```bash
mininet> h_web1 iperf3 -s &
```

#### Bước 2: Tạo lưu lượng tải nền bình thường (~5 Mbps)
```bash
mininet> h_a1 iperf3 -c 10.0.4.11 -b 5M -t 300 &
```

#### Bước 3: Kích hoạt LƯU LƯỢNG QUÁ TẢI (Surge Traffic 65 Mbps)
```bash
mininet> h_traf_a iperf3 -c 10.0.4.11 -u -b 65M -t 60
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

## ❓ 6. Xử Lý Lỗi Thường Gặp (Troubleshooting)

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
