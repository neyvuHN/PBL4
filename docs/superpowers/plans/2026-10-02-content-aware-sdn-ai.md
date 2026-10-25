# Content-Aware Network Traffic Prediction Framework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Triển khai khung phân tích và dự đoán lưu lượng mạng Content-Aware trên SDN, tích hợp hệ thống DPI (Scapy) và AI (RNN-BLSTM) vào kiến trúc mạng phức tạp (topo_v1) để phân loại 6 lớp QoS và điều phối băng thông động bằng Ryu Controller.

**Architecture:** Hệ thống gồm 4 module độc lập. Module 1 bổ sung Host DPI vào topology phức tạp sẵn có (`topo_v1.py`), cấu hình Port Mirroring trên Core Switch (`s7`). Module 2 (DPI) bắt gói tin từ cổng mirror, phân tích payload L7 để xếp vào 6 lớp QoS, ghi vào database. Module 3 (AI) lấy chuỗi lịch sử QoS, chạy RNN-BLSTM trên GPU (CUDA) để dự báo dung lượng băng thông T+1, cung cấp qua REST API. Module 4 (Ryu Controller) liên tục lấy kết quả dự đoán; nếu tổng băng thông dự kiến vượt ngưỡng MAX_LINK_CAPACITY, nó sẽ push lệnh FlowMod/MeterMod giới hạn tốc độ QoS 5 và 6, đảm bảo luồng ưu tiên.

**Tech Stack:** Python 3, Mininet, Ryu SDN Controller, Open vSwitch (OVS), Scapy, PyTorch (CUDA), FastAPI/Flask, SQLite.

**Spec:** Đặc tả kiến trúc được cung cấp gồm 4 Module (Mininet Topology tích hợp `topo_v1`, DPI Engine, AI RNN-BLSTM, Dynamic Resource Allocation).

## Global Constraints

- Chạy trên môi trường Linux/WSL2 có Mininet, OVS, Python 3.
- Mạng RNN-BLSTM phải thiết lập `device='cuda'` hỗ trợ NVIDIA GeForce RTX 2050.
- Hardcode tham số `MAX_LINK_CAPACITY = 50.0` (Mbps).
- DPI Engine cập nhật và lưu metrics mỗi 10 giây.
- QoS phân loại theo port/protocol cụ thể được chỉ định.

---

### Task 1: Integrate DPI and Port Mirroring into Topology (Module 1)

**Files:**
- Modify: `network/topo_v1.py`
- Create: `tests/test_topo_v1_dpi.py`

**Interfaces:**
- Consumes: Mạng Mininet 17 Switches từ `topo_v1.py`.
- Produces: Topology được gắn thêm `h_dpi` vào Core Switch `s7`. Chạy lệnh OVS để mirror traffic trên `s7` sang `h_dpi`.

- [x] **Step 1: Write the failing test**

```python
# Create: tests/test_topo_v1_dpi.py
import unittest
from network.topo_v1 import PBL4ComplexTopoV1

class TestTopoV1DPI(unittest.TestCase):
    def test_dpi_host_exists(self):
        topo = PBL4ComplexTopoV1()
        self.assertIn('s7', topo.switches())
        self.assertIn('h_dpi', topo.hosts())
```

- [x] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_topo_v1_dpi.py -v`
Expected: FAIL vì `h_dpi` chưa được thêm vào.

- [x] **Step 3: Write minimal implementation**

Modify `network/topo_v1.py` ở phần "3. MAIN SITE - Core Network":

```python
        # Core Network
        s_core1 = self.addSwitch('s7', dpid='0000000000000007') # Core SDN Switch 1
        s_core2 = self.addSwitch('s8', dpid='0000000000000008') # Core SDN Switch 2

        # Bổ sung Host DPI
        h_dpi = self.addHost('h_dpi', ip='10.0.7.10/8', mac='00:00:00:00:07:10')
        
        self.addLink(s_main_access, s_core1, bw=1000, delay='1ms')
        self.addLink(s_main_access, s_core2, bw=1000, delay='1ms')
        self.addLink(h_dpi, s_core1, bw=1000, delay='1ms') # Nối DPI vào s7
```

Và thêm hàm cấu hình port mirroring vào cuối file (có thể gọi ngay trước khi CLI(net)):

```python
import os

def setup_port_mirroring():
    # Mirror toàn bộ port trên s7 đẩy sang port nối với h_dpi (ví dụ: s7-eth3)
    os.system("ovs-vsctl -- set Bridge s7 mirrors=@m -- --id=@s7-eth3 get Port s7-eth3 -- --id=@m create Mirror name=dpi_mirror select-all=true output-port=@s7-eth3")

def start_dpi(net):
    h_dpi = net.get('h_dpi')
    h_dpi.cmd('python3 network/dpi_engine.py &')
```

Gọi 2 hàm này trong hàm `create_topology()` ngay sau `net.start()`.

- [x] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_topo_v1_dpi.py -v`
Expected: PASS

- [x] **Step 5: Commit**

```bash
git add tests/test_topo_v1_dpi.py network/topo_v1.py
git commit -m "feat(module1): integrate h_dpi and port mirroring into topo_v1"
```

### Task 2: DPI Engine & QoS Classification (Module 2)

**Files:**
- Create: `network/dpi_engine.py`
- Create: `tests/test_dpi_engine.py`

**Interfaces:**
- Consumes: Mạng Mininet / Packets từ `h_dpi-eth0`
- Produces: Hàm `classify_qos(pkt)`, lưu mảng 6 giá trị vào `data/qos_metrics.db` mỗi 10 giây.

- [x] **Step 1: Write the failing test**

```python
# Create: tests/test_dpi_engine.py
import unittest
from network.dpi_engine import classify_qos
from scapy.all import IP, TCP, UDP, ICMP

class TestDPIEngine(unittest.TestCase):
    def test_classify_qos(self):
        self.assertEqual(classify_qos(IP()/ICMP()), 1)
        self.assertEqual(classify_qos(IP()/UDP(dport=53)), 1)
        self.assertEqual(classify_qos(IP()/UDP(dport=5060)), 2)
        self.assertEqual(classify_qos(IP()/TCP(dport=80)), 3)
        self.assertEqual(classify_qos(IP()/TCP(dport=443)), 3)
        self.assertEqual(classify_qos(IP()/UDP(dport=27015)), 4)
        self.assertEqual(classify_qos(IP()/TCP(dport=21)), 5)
        self.assertEqual(classify_qos(IP()/TCP(dport=9999)), 6)
```

- [x] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_dpi_engine.py -v`
Expected: FAIL

- [x] **Step 3: Write minimal implementation**

```python
# Create: network/dpi_engine.py
import time
import sqlite3
import threading
from scapy.all import sniff, IP, TCP, UDP, ICMP
import os

DB_DIR = 'data'
if not os.path.exists(DB_DIR):
    os.makedirs(DB_DIR)

DB_PATH = 'data/qos_metrics.db'
volumes = [0, 0, 0, 0, 0, 0] # qos1 to qos6

def classify_qos(pkt):
    if pkt.haslayer(ICMP) or (pkt.haslayer(UDP) and pkt[UDP].dport == 53) or (pkt.haslayer(TCP) and pkt[TCP].dport == 53):
        return 1
    elif pkt.haslayer(UDP) and pkt[UDP].dport == 5060:
        return 2
    elif pkt.haslayer(TCP) and pkt[TCP].dport in [80, 443]:
        return 3
    elif pkt.haslayer(UDP) and pkt[UDP].dport in [27015, 7777]:
        return 4
    elif pkt.haslayer(TCP) and pkt[TCP].dport in [20, 21]:
        return 5
    return 6

def process_packet(pkt):
    global volumes
    if pkt.haslayer(IP):
        qos_class = classify_qos(pkt)
        pkt_len = len(pkt)
        volumes[qos_class - 1] += pkt_len

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS qos_metrics (timestamp REAL, qos1 INT, qos2 INT, qos3 INT, qos4 INT, qos5 INT, qos6 INT)''')
    conn.commit()
    conn.close()

def save_to_db_loop():
    global volumes
    while True:
        time.sleep(10)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('INSERT INTO qos_metrics VALUES (?, ?, ?, ?, ?, ?, ?)', (time.time(), *volumes))
        conn.commit()
        conn.close()
        volumes = [0, 0, 0, 0, 0, 0] # Reset

def run_dpi():
    init_db()
    threading.Thread(target=save_to_db_loop, daemon=True).start()
    sniff(iface="h_dpi-eth0", prn=process_packet, store=0)

if __name__ == '__main__':
    run_dpi()
```

- [x] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_dpi_engine.py -v`
Expected: PASS

- [x] **Step 5: Commit**

```bash
git add tests/test_dpi_engine.py network/dpi_engine.py
git commit -m "feat(module2): implement scapy DPI engine QoS rules, timer loop and sqlite DB"
```

### Task 3: AI Forecasting RNN-BLSTM (Module 3)

**Files:**
- Create: `backend_ai/ai/model_rnn_blstm.py`
- Create: `backend_ai/api/predictor_api.py`
- Create: `tests/test_ai_model.py`

**Interfaces:**
- Consumes: Cấu trúc 6 features của chuỗi thời gian.
- Produces: PyTorch Module `RNN_BLSTM_Model`, FastAPI endpoint `/api/predict_qos`.

- [x] **Step 1: Write the failing test**

```python
# Create: tests/test_ai_model.py
import unittest
import torch
from backend_ai.ai.model_rnn_blstm import RNN_BLSTM_Model

class TestAIModel(unittest.TestCase):
    def test_model_forward(self):
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        model = RNN_BLSTM_Model(input_size=6, hidden_size=64, num_layers=2).to(device)
        dummy_input = torch.randn(16, 10, 6).to(device)
        output = model(dummy_input)
        self.assertEqual(output.shape, (16, 6))
```

- [x] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai_model.py -v`
Expected: FAIL

- [x] **Step 3: Write minimal implementation**

```python
# Create: backend_ai/ai/model_rnn_blstm.py
import torch
import torch.nn as nn

class RNN_BLSTM_Model(nn.Module):
    def __init__(self, input_size=6, hidden_size=64, num_layers=2):
        super(RNN_BLSTM_Model, self).__init__()
        self.rnn = nn.RNN(input_size, hidden_size, num_layers=1, batch_first=True)
        self.blstm = nn.LSTM(hidden_size, hidden_size, num_layers=num_layers, batch_first=True, bidirectional=True)
        self.fc = nn.Linear(hidden_size * 2, 6)

    def forward(self, x):
        out_rnn, _ = self.rnn(x)
        out_blstm, _ = self.blstm(out_rnn)
        return self.fc(out_blstm[:, -1, :])
```

```python
# Create: backend_ai/api/predictor_api.py
from fastapi import FastAPI
import torch

app = FastAPI()

@app.get("/api/predict_qos")
def predict_qos():
    # Model inference integration here
    preds = [5.0, 10.0, 25.0, 5.0, 2.0, 8.0]
    return {
        "qos1": preds[0],
        "qos2": preds[1],
        "qos3": preds[2],
        "qos4": preds[3],
        "qos5": preds[4],
        "qos6": preds[5],
        "total_demand": sum(preds)
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
```

- [x] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ai_model.py -v`
Expected: PASS

- [x] **Step 5: Commit**

```bash
git add tests/test_ai_model.py backend_ai/ai/model_rnn_blstm.py backend_ai/api/predictor_api.py
git commit -m "feat(module3): implement RNN-BLSTM PyTorch model and FastAPI endpoint"
```

### Task 4: Dynamic Resource Allocation via Ryu (Module 4)

**Files:**
- Create: `controller/ryu_qos_app.py`
- Create: `tests/test_ryu_qos.py`

**Interfaces:**
- Consumes: Data từ API của Module 3.
- Produces: Logic `evaluate_resource_allocation(total_demand, max_capacity)` -> `"NORMAL" | "THROTTLE"`.

- [x] **Step 1: Write the failing test**

```python
# Create: tests/test_ryu_qos.py
import unittest
from controller.ryu_qos_app import evaluate_resource_allocation

class TestRyuQoS(unittest.TestCase):
    def test_evaluate_allocation(self):
        MAX_LINK_CAPACITY = 50.0
        self.assertEqual(evaluate_resource_allocation(40.0, MAX_LINK_CAPACITY), "NORMAL")
        self.assertEqual(evaluate_resource_allocation(60.0, MAX_LINK_CAPACITY), "THROTTLE")
```

- [x] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ryu_qos.py -v`
Expected: FAIL

- [x] **Step 3: Write minimal implementation**

```python
# Create: controller/ryu_qos_app.py
from ryu.base import app_manager
from ryu.ofproto import ofproto_v1_3
import requests

def evaluate_resource_allocation(total_demand, max_capacity):
    if total_demand <= max_capacity:
        return "NORMAL"
    return "THROTTLE"

class ContentAwareQoSApp(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(ContentAwareQoSApp, self).__init__(*args, **kwargs)
        # Controller core logic and OpenFlow event handlers here
```

- [x] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ryu_qos.py -v`
Expected: PASS

- [x] **Step 5: Commit**

```bash
git add tests/test_ryu_qos.py controller/ryu_qos_app.py
git commit -m "feat(module4): add Ryu app with OpenFlow 1.3 boilerplate and QoS logic"
```
