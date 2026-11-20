# HƯỚNG DẪN KẾT NỐI VÀ CHUYỂN ĐỔI PROTOTYPE THÀNH SẢN PHẨM THẬT (PBL4)

Tài liệu này hướng dẫn chi tiết cách kết nối bản **Prototype Next.js** (đã xây dựng) với **môi trường thật (Mininet + Ryu SDN Controller + PyTorch AI Model)** để biến thành sản phẩm Đồ án PBL4 hoàn chỉnh.

---

## 1. Sơ Đồ Kiến Trúc Hệ Thống Thật (Real SDN System Architecture)

```
+-------------------------------------------------------------------------+
|                        GIAO DIỆN QUẢN TRỊ (NOC)                         |
|                 Next.js Dashboard (React + Chart.js)                    |
+-------------------------------------------------------------------------+
                                    ^
                                    | REST API / WebSockets
                                    v
+-------------------------------------------------------------------------+
|                       PYTHON CENTRAL MIDDLEWARE                         |
|  - API Fetcher: Gọi Ryu REST API lấy chỉ số Băng thông/Packet (mỗi 1s)   |
|  - AI Predictor Server: Chạy mô hình AI Time-Series dự báo lưu lượng T+5s   |
|  - Orchestrator Engine: Ra quyết định & gửi lệnh OpenFlow               |
+-------------------------------------------------------------------------+
         |                                                 |
         | Lấy flow stats (port/bytes)                     | Lệnh FlowMod (Change Path/QoS)
         v                                                 v
+------------------------------------+    +-------------------------------+
|         RYU SDN CONTROLLER         |    |    AI MODEL SERVER (PyTorch)  |
|     (OpenFlow 1.3 REST Engine)     |    |   (GRU / XGBoost / Time-Series)|
+------------------------------------+    +-------------------------------+
                 ^
                 | OpenFlow 1.3 Protocol
                 v
+-------------------------------------------------------------------------+
|                   MÔ TRƯỜNG MẠNG MININET (Linux/WSL2)                    |
|   Open vSwitch S1  <---- Primary Link (S2) ---->  Server Host H3        |
|                    <---- Backup Link  (S3) ---->                        |
|   Traffic Generator: iPerf3 / h2 (DDoS/Surge Generator)                 |
+-------------------------------------------------------------------------+
```

---

## 2. Bảng Đối Chiếu: Prototype Mẫu vs. Hệ Thống Thật

| Thành phần | Trong Prototype Mẫu (Đang chạy) | Trong Hệ Thống Thật (Cần bổ sung) |
| :--- | :--- | :--- |
| **Môi trường mạng** | Class `NetworkSimulator` (mô phỏng toán học dữ liệu băng thông) | **Mininet** (chạy trên Ubuntu/WSL2) với **Open vSwitch (OVS)** |
| **Sinh lưu lượng** | Hàm `setSpike(true)` tạo dữ liệu ~100Mbps | **iPerf3** hoặc **Scapy / hping3** sinh gói tin thực giữa các Host `h1, h2 -> h3` |
| **Giám sát mạng** | Tự cập nhật mảng `history` trong RAM Node.js | **Ryu REST API** (`/stats/flow/<dpid>`) đọc `byte_count`, `packet_count` từ Switch |
| **Mô hình AI** | Thuật toán Holt-Winters / Trend Extrapolation | Mô hình **Time-Series / GRU (PyTorch/TensorFlow)** train trên dữ liệu iPerf3 |
| **Thao tác Điều phối** | Đổi cờ `activePath = 'BACKUP'` trên Canvas | Gửi lệnh **FlowMod REST API** tới Ryu Controller để sửa bảng chuyển tiếp (Flow Table) |
| **Dashboard UI** | **Next.js Dashboard** (Đã tạo sẵn ở code này) | **Giữ nguyên 100% Next.js Dashboard**, chỉ cần sửa đường dẫn API từ `/api/network` tới Python Middleware |

---

## 3. Lộ Trình 5 Bước Chi Tiết Để Triển Khai Hệ Thống Thật

### 🔹 BƯỚC 1: Cài Đặt Môi Trường Mạng Mininet & Ryu Controller (Linux / WSL2)

1. Cài đặt các gói phụ thuộc bắt buộc cho Ubuntu/WSL2:
   ```bash
   sudo apt update
   sudo apt install -y mininet openvswitch-switch python3.12-venv python3-pip
   ```

2. Tự động khởi tạo Virtual Environment (`ryu-env`) & Patch sửa lỗi Ryu Controller:
   ```bash
   # Chạy script tự động cấu hình môi trường chuẩn cho dự án:
   bash setup_env.sh
   ```

3. **Khởi chạy Ryu SDN Controller (Terminal 1)**:
   ```bash
   # Kích hoạt môi trường ảo ryu-env
   source ryu-env/bin/activate

   # Khởi chạy Ryu Controller App cùng REST API & Topology Discovery Engine chuyên biệt của dự án:
   ryu-manager controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology --verbose
   ```
   *(Ryu Controller sẽ mở cổng Listening 6653 cho OpenFlow Switch và 8080 cho REST API & Topology Discovery).*

4. **Khởi chạy Mạng Mô Phỏng Mininet Topology (Terminal 2)**:
   * Bấm dấu **`+`** ở góc trên thanh tab terminal để mở thêm **1 Tab WSL mới**.
   * Copy 2 dòng lệnh sau dán vào tab mới:
   ```bash
   cd "/mnt/d/02_Coding_Workspaces/Learn/School/Semester 5/PBL4" (tùy thư mục mỗi người)
   sudo PYTHONPATH=. python3 network/topo_v1.py 
   ```

5. **Kiểm tra & Sinh lưu lượng trong Mininet CLI (Terminal 2)**:
   ```bash
   # Kiểm tra kết nối mạng giữa các Host (h1, h2, h3)
   mininet> pingall

   # Sinh lưu lượng băng thông thử nghiệm từ h1 sang h3 (Server)
   mininet> h3 iperf -s &
   mininet> h1 iperf -c 10.0.0.3 -b 50M -t 30
   ```

---

### 🔹 BƯỚC 2: Thu Thập Băng Thông Bằng Ryu REST API

Thu thập chỉ số lưu lượng thực tế qua HTTP API của Ryu (Port 8080):

- Endpoint lấy thống kê flow:
  `GET http://localhost:8080/stats/flow/1` (DPID 1 = Switch S1)

- Công thức tính Băng thông (Mbps):
  $$\text{Bandwidth (Mbps)} = \frac{(\text{bytes}_{t_2} - \text{bytes}_{t_1}) \times 8}{(t_2 - t_1) \times 10^6}$$

---

### 🔹 BƯỚC 3: Train Mô Hình AI Dự Đoán (PyTorch)

Mô hình học máy chuỗi thời gian (như GRUForecaster) quan sát băng thông để dự báo trước $T+5s$:

```python
import torch
import torch.nn as nn

class GRUForecaster(nn.Module):
    def __init__(self, input_size=1, hidden_size=64, num_layers=2):
        super(GRUForecaster, self).__init__()
        self.gru = nn.GRU(input_size, hidden_size, num_layers, batch_first=True)
        self.fc = nn.Linear(hidden_size, 1)

    def forward(self, x):
        out, _ = self.gru(x)
        return self.fc(out[:, -1, :])

# Load model weights & return prediction for next T+5 seconds
```

---

### 🔹 BƯỚC 4: Ra Lệnh Điều Phối Lưu Lượng (OpenFlow FlowMod)

Khi AI dự báo lưu lượng vượt 75 Mbps, Middleware gửi lệnh đẩy Flow Entry mới vào Switch S1 qua Ryu REST API để chuyển hướng sang Switch S3:

```python
import requests

# Lệnh điều phối chuyển luồng (Reroute Traffic to Backup Path S3)
flow_entry = {
    "dpid": 1,
    "idle_timeout": 30,
    "hard_timeout": 60,
    "priority": 100,
    "match": {
        "in_port": 1, # Traffic from h1/h2
        "eth_type": 2048 # IPv4
    },
    "actions": [
        {
            "type": "OUTPUT",
            "port": 3 # Output port leading to Backup Switch S3
        }
    ]
}

requests.post('http://localhost:8080/stats/flowentry/add', json=flow_entry)
```

---

### 🔹 BƯỚC 5: Đấu Nối Vào Dashboard Next.js

Chỉ cần cập nhật duy nhất file `src/app/api/network/route.ts` trong dự án Next.js hiện tại:

```typescript
// Trong src/app/api/network/route.ts
export async function GET() {
  // Thay vì lấy dữ liệu mô phỏng, gọi tới Python Middleware/Ryu REST API thật:
  const ryuRes = await fetch('http://localhost:5000/api/real-network-stats');
  const realData = await ryuRes.json();
  
  return NextResponse.json(realData);
}
```

---

## 4. Kết Luận & Giá Trị Của Bản Prototype Này

1. **Giai đoạn 1 (Báo cáo sơ bộ với Thầy)**: Bạn trình chiếu trực tiếp bản **Next.js Prototype** này. Thầy sẽ thấy đầy đủ biểu đồ thời gian thực, AI dự báo, sơ đồ mạng hạt chuyển động sống động và khả năng giả lập tải đột biến.
2. **Giai đoạn 2 (Hoàn thiện đồ án)**: Bạn chỉ cần dựng Mininet + Ryu trên Linux theo đúng 5 bước ở tài liệu này, sau đó trỏ API về là toàn bộ giao diện Next.js này hoạt động với mạng thật 100%!
