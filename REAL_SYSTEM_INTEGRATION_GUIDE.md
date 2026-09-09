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
|  - AI Predictor Server: Chạy mô hình LSTM dự báo lưu lượng T+5s         |
|  - Orchestrator Engine: Ra quyết định & gửi lệnh OpenFlow               |
+-------------------------------------------------------------------------+
         |                                                 |
         | Lấy flow stats (port/bytes)                     | Lệnh FlowMod (Change Path/QoS)
         v                                                 v
+------------------------------------+    +-------------------------------+
|         RYU SDN CONTROLLER         |    |    AI MODEL SERVER (PyTorch)  |
|     (OpenFlow 1.3 REST Engine)     |    |   (LSTM / GRU / XGBoost)      |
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
| **Mô hình AI** | Thuật toán Holt-Winters / Trend Extrapolation | Mô hình **LSTM / GRU (PyTorch/TensorFlow)** train trên dữ liệu iPerf3 |
| **Thao tác Điều phối** | Đổi cờ `activePath = 'BACKUP'` trên Canvas | Gửi lệnh **FlowMod REST API** tới Ryu Controller để sửa bảng chuyển tiếp (Flow Table) |
| **Dashboard UI** | **Next.js Dashboard** (Đã tạo sẵn ở code này) | **Giữ nguyên 100% Next.js Dashboard**, chỉ cần sửa đường dẫn API từ `/api/network` tới Python Middleware |

---

## 3. Lộ Trình 5 Bước Chi Tiết Để Triển Khai Hệ Thống Thật

### 🔹 BƯỚC 1: Cài Đặt Môi Trường Mạng Mininet & Ryu Controller (Linux / WSL2)

1. Cài đặt Mininet và công cụ Virtual Environment:
   ```bash
   sudo apt update
   sudo apt install -y mininet openvswitch-switch python3-pip python3-venv
   ```

2. Khởi tạo & Kích hoạt Virtual Environment (Môi trường ảo cô lập cho project):
   ```bash
   # Tạo môi trường ảo .venv tại thư mục gốc của project
   python3 -m venv .venv
   source .venv/bin/activate

   # Cài đặt Ryu SDN Framework & các thư viện dự án vào .venv
   pip install ryu
   pip install -r requirements.txt
   ```

   Cấu trúc môi trường ảo cô lập trong project:
   ```text
   ~/pbl-network/
   └── .venv/
       ├── bin/
       │   └── ryu-manager
       └── lib/python3.10/site-packages/
   ```

3. Tạo File Kịch Bản Topo Mạng (`topology.py`):
   ```python
   from mininet.net import Mininet
   from mininet.node import RemoteController, OVSKernelSwitch
   from mininet.cli import CLI

   net = Mininet(controller=RemoteController, switch=OVSKernelSwitch)
   c0 = net.addController('c0', ip='127.0.0.1', port=6653)

   h1 = net.addHost('h1', ip='10.0.0.1')
   h2 = net.addHost('h2', ip='10.0.0.2')
   h3 = net.addHost('h3', ip='10.0.0.3')

   s1 = net.addSwitch('s1')
   s2 = net.addSwitch('s2')
   s3 = net.addSwitch('s3')

   # Primary Path: S1 -> S2 -> H3
   # Backup Path:  S1 -> S3 -> H3
   net.addLink(h1, s1)
   net.addLink(h2, s1)
   net.addLink(s1, s2)
   net.addLink(s2, h3)
   net.addLink(s1, s3)
   net.addLink(s3, h3)

   net.start()
   CLI(net)
   net.stop()
   ```
4. Chạy Ryu Controller bằng ryu-manager thuộc Virtual Environment của project:
   ```bash
   # Khởi chạy Ryu REST App mặc định:
   ./.venv/bin/ryu-manager ryu.app.simple_switch_13 ryu.app.ofctl_rest

   # Hoặc khởi chạy Ryu Controller App chuyên biệt của dự án:
   ./.venv/bin/ryu-manager controller/ryu_app.py --verbose
   ```

---

### 🔹 BƯỚC 2: Thu Thập Băng Thông Bằng Ryu REST API

Thu thập chỉ số lưu lượng thực tế qua HTTP API của Ryu (Port 8080):

- Endpoint lấy thống kê flow:
  `GET http://localhost:8080/stats/flow/1` (DPID 1 = Switch S1)

- Công thức tính Băng thông (Mbps):
  $$\text{Bandwidth (Mbps)} = \frac{(\text{bytes}_{t_2} - \text{bytes}_{t_1}) \times 8}{(t_2 - t_1) \times 10^6}$$

---

### 🔹 BƯỚC 3: Train Mô Hình AI Dự Đoán (PyTorch LSTM)

Ví dụ Script Python cho mô hình LSTM dự báo băng thông:

```python
import torch
import torch.nn as nn

class LSTMForecaster(nn.Module):
    def __init__(self, input_size=1, hidden_size=64, num_layers=2):
        super(LSTMForecaster, self).__init__()
        self.lstm = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True)
        self.fc = nn.Linear(hidden_size, 1)

    def forward(self, x):
        out, _ = self.lstm(x)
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
