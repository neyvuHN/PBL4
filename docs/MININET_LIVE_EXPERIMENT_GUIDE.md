# Sổ Tay Hướng Dẫn Thực Nghiệm SDN Mininet: Thu Thập Dữ Liệu, 3 Thuật Toán Điều Phối & Test Suite

> **Dự án**: PBL4 - Điều Phối Lưu Lượng Mạng SDN Dựa Trên Trí Tuệ Nhân Tạo  
> **Tuân thủ**: Nguyên tắc Hiến pháp dự án (`AGENTS.md` & `.specify/memory/constitution.md`)  
> **Cấu hình Topology**: `network/topo_v1.py` & `backend_ai/config/topology_metadata.json`  

---

## 📌 Mục Lục
1. [Tổng Quan Kiến Trúc Thực Nghiệm (3 Terminals)](#1-tổng-quan-kiến-trúc-thực-nghiệm-3-terminals)
2. [Thiết Lập Môi Trường Chuẩn Bị](#2-thiết-lập-môi-trường-chuẩn-bị)
3. [Thực Nghiệm 3 Thuật Toán Điều Phối Lưu Lượng](#3-thực-nghiệm-3-thuật-toán-điều-phối-lưu-lượng)
   - [3.1 Baseline 0: Static Dijkstra (OSPF Cost tĩnh)](#31-baseline-0-static-dijkstra-ospf-cost-tĩnh)
   - [3.2 Baseline 1: Least-Loaded Dynamic Routing](#32-baseline-1-least-loaded-dynamic-routing)
   - [3.3 Proposed Method: Cost-Based & Elephant Flow Rerouting](#33-proposed-method-cost-based--elephant-flow-rerouting)
4. [Các Kịch Bản Bắn Dữ Liệu Thực Tế Trên Mininet](#4-các-kịch-bản-bắn-dữ-liệu-thực-tế-trên-mininet)
   - [Kịch bản 1: Tải nền bình thường (Normal Workday)](#kịch-bản-1-tải-nền-bình-thường-normal-workday)
   - [Kịch bản 2: Xung đột biến gây nghẽn & Bẻ luồng (Surge Congestion)](#kịch-bản-2-xung-đột-biến-gây-nghẽn--bẻ-luồng-surge-congestion)
   - [Kịch bản 3: Luồng voi đối đầu luồng chuột (Elephant vs Mice Flows)](#kịch-bản-3-luồng-voi-đối-đầu-luồng-chuột-elephant-vs-mice-flows)
   - [Kịch bản 4: Quá tải kép WAN2 & WAN1 (Thử thách tuyến WAN3 Backup)](#kịch-bản-4-quá-tải-kép-wan2--wan1-thử-thách-tuyến-wan3-backup)
5. [Thu Thập Dữ Liệu & Đo Đạc Telemetry](#5-thu-thập-dữ-liệu--đo-đạc-telemetry)
6. [Chạy Test Suite & Benchmark Tự Động](#6-chạy-test-suite--benchmark-tự-động)
7. [Bảng Tra Cứu Nhanh IP, MAC & Switch Trong Topo](#7-bảng-tra-cứu-nhanh-ip-mac--switch-trong-topo)

---

## 1. Tổng Quan Kiến Trúc Thực Nghiệm (3 Terminals)

Để quan sát trực quan quá trình điều phối luồng và số liệu mạng, bạn nên mở **3 Terminal SSH/Console**:

| Terminal | Mục đích | Vai trò |
| :--- | :--- | :--- |
| **Terminal 1 (Controller)** | Khởi chạy Ryu SDN Controller | Theo dõi log phát hiện nghẽn, tính toán Cost, Flow Mod bẻ luồng |
| **Terminal 2 (Mininet)** | Khởi chạy Topology ảo hóa | Môi trường Mininet CLI (`mininet>`) tạo host, switch, link |
| **Terminal 3 (Traffic/API)** | Bắn lưu lượng tự động / Gọi REST API | Chạy script traffic kịch bản, curl REST API, audit logs |

```text
 ┌──────────────────────┐        OpenFlow 1.3        ┌──────────────────────┐
 │ Terminal 1: Ryu App  │ ◄────────────────────────► │ Terminal 2: Mininet  │
 │ (Strategy / Baseline)│      Port 6653 (REST 8080) │ (Topo V1: 17 SWs)    │
 └──────────┬───────────┘                            └──────────┬───────────┘
            │                                                   │
            │ REST API / Topology State                         │ iperf3 / ping
            ▼                                                   ▼
 ┌──────────────────────────────────────────────────────────────────────────┐
 │ Terminal 3: Traffic Generator & Telemetry Verification                   │
 └──────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Thiết Lập Môi Trường Chuẩn Bị

Trước khi chạy bất kỳ thực nghiệm nào, hãy đảm bảo Mininet cũ được dọn dẹp sạch sẽ:

```bash
# Tại thư mục gốc dự án: ~/PBL4
cd ~/PBL4

# 1. Dọn sạch OpenFlow switch và namespace mạng cũ
sudo mn -c

# 2. Đảm bảo môi trường ảo Python có đầy đủ dependencies
source .venv/bin/activate
```

---

## 3. Thực Nghiệm 3 Thuật Toán Điều Phối Lưu Lượng

### 3.1 Baseline 0: Static Dijkstra (OSPF Cost tĩnh)
* **Nguyên lý**: Tuyến đường được tính toán 1 lần duy nhất theo Dijkstra với trọng số OSPF Cost tĩnh:
  $$\text{Cost} = \frac{\text{Reference Bandwidth}}{\text{Link Bandwidth}}$$
* **Đặc tính**: Tuyến đường cố định. Khi nghẽn mạng xảy ra, thuật toán **không** can thiệp bẻ tuyến, dẫn tới nghẽn tích tụ và mất gói cao.

#### Cách chạy:
* **Terminal 1 (Controller)**:
  ```bash
  cd ~/PBL4
  source .venv/bin/activate
  ryu-manager controller/baseline_controller.py
  ```
  *(Log báo: `[Baseline 0 Controller] Khởi tạo thành công! Kế thừa 54 liên kết OSPF Cost tĩnh...`)*

* **Terminal 2 (Mininet)**:
  ```bash
  cd ~/PBL4
  sudo mn --custom topo_v1.py --topo topo_v1 --controller=remote,ip=127.0.0.1,port=6653 --mac
  ```

* **Terminal 2 (Mininet CLI)** - Kiểm tra thông mạng cơ bản:
  ```bash
  mininet> pingall
  ```

---

### 3.2 Baseline 1: Least-Loaded Dynamic Routing
* **Nguyên lý**: Định tuyến động chọn đường đi có dung lượng khả dụng lớn nhất (hoặc tỷ lệ chiếm dụng thấp nhất $U_p$ nhỏ nhất).
* **Đặc tính**: Cân bằng tải phân tán dựa trên dung lượng trống, tuy nhiên chưa có trọng số Delay và không phân loại Elephant vs Mice flows.

#### Cách chạy:
* **Terminal 1 (Controller)**:
  ```bash
  cd ~/PBL4
  source .venv/bin/activate
  ryu-manager controller/baseline_least_loaded_controller.py
  ```
  *(Log báo: `[Baseline 1 Controller] Khởi tạo Bộ điều khiển Đối chứng: Least-Loaded Dynamic Routing...`)*

* **Terminal 2 (Mininet)**:
  ```bash
  cd ~/PBL4
  sudo mn --custom topo_v1.py --topo topo_v1 --controller=remote,ip=127.0.0.1,port=6653 --mac
  ```

---

### 3.3 Proposed Method: Cost-Based & Elephant Flow Rerouting
* **Nguyên lý**: 
  1. Hàm mục tiêu đa chỉ số: $\text{Cost}(p) = \alpha U_p + \beta D_p + \gamma L_p$ ($\alpha=0.5, \beta=0.3, \gamma=0.2$).
  2. Cơ chế **Selective Elephant Flow Rerouting**: Khi liên kết vượt ngưỡng 80% tải, Controller gửi `OFPFlowStatsRequest` nhận diện chính xác luồng có bitrate lớn nhất (Elephant Flow) và bẻ riêng luồng này sang đường dự phòng với `priority=20`, giữ nguyên Mice flows trên tuyến mặc định `priority=10`.

#### Cách chạy:
* **Terminal 1 (Controller)**:
  ```bash
  cd ~/PBL4
  source .venv/bin/activate
  ROUTING_STRATEGY=cost_based ryu-manager controller/ryu_app_strategy.py
  ```
  *(Log báo: `[Traffic Orchestrator] Luồng giám sát định kỳ khởi chạy (Chu kỳ: 2.0s, Ngưỡng nghẽn: 80%)...`)*

* **Terminal 2 (Mininet)**:
  ```bash
  cd ~/PBL4
  sudo mn --custom topo_v1.py --topo topo_v1 --controller=remote,ip=127.0.0.1,port=6653 --mac
  ```

---

## 4. Các Kịch Bản Bắn Dữ Liệu Thực Tế Trên Mininet

Sau khi Terminal 1 (Controller) và Terminal 2 (Mininet) đã sẵn sàng, bạn thực hiện các kịch bản sau:

### Kịch bản 1: Tải nền bình thường (Normal Workday)
* **Mục tiêu**: Kiểm tra tính ổn định, độ trễ thấp khi mạng hoạt động dưới ngưỡng nghẽn.
* **Lưu lượng**: 
  - `h_a1` bắn TCP 8 Mbps về `h_web1` (port 5201)
  - `h_b1` bắn TCP 7 Mbps về `h_web1` (port 5202)
  - Tổng tải 15 Mbps (nhỏ hơn dung lượng 50 Mbps của tuyến chính WAN2).

**Thao tác trong Mininet CLI (Terminal 2)**:
```bash
# 1. Bật 2 iperf3 server tại Web Server 1
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -s -p 5202 -D

# 2. Bắn lưu lượng nền từ Chi nhánh A và B
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 8M -t 30 &
mininet> h_b1 iperf3 -c 10.0.4.11 -p 5202 -b 7M -t 30 &

# 3. Đo độ trễ ICMP đồng thời
mininet> h_a2 ping -c 10 -i 1 10.0.4.11
```
* **Kết quả quan sát**:
  - Không có cảnh báo nghẽn mạng trên Terminal 1.
  - Ping RTT ổn định ~10–12 ms. Mất gói 0%.

---

### Kịch bản 2: Xung đột biến gây nghẽn & Bẻ luồng (Surge Congestion)
* **Mục tiêu**: Kích hoạt bộ điều phối bẻ luồng khi tải đạt $\ge 80\%$ dung lượng tuyến chính.
* **Lưu lượng**:
  - `h_a1`: Lưu lượng nền 10 Mbps.
  - `h_traf_a`: Bắn luồng voi UDP đột biến 45 Mbps (Tổng tải 55 Mbps vượt quá 50 Mbps WAN2).

**Thao tác trong Mininet CLI (Terminal 2)**:
```bash
# 1. Khởi động iperf3 server
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -s -p 5202 -D

# 2. Bắn lưu lượng nền
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 10M -t 60 &

# 3. Bắn luồng voi UDP gây nghẽn tuyến s12 -> s16
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5202 -u -b 45M -t 30
```

* **Kết quả quan sát trên Terminal 1 (Controller)**:
  ```text
  [Congestion Alert] ⚠️ Phát hiện nghẽn liên kết s12 -> s16 (Cổng 3)!
                     Tải: 96.0% (48.00/50 Mbps) | Mất gói: 0.00%
  [Elephant Flow Detected] 🐘 Luồng Voi lớn nhất: 10.0.5.30 -> 10.0.4.11
                           Bitrate: 45.00 Mbps | Bytes: ...
  [Selective Reroute] 🚀 Bẻ luồng voi 10.0.5.30 -> 10.0.4.11 sang tuyến dự phòng Cost(p) tối ưu!
                      Tuyến mới: [12, 15, 7, 9] (Cost: 61.00)
  ```
  *(Luồng voi được bẻ sang WAN1 `s15` ngay trong chu kỳ giám sát kế tiếp, giải phóng hoàn toàn tuyến chính cho các luồng dịch vụ khác).*

---

### Kịch bản 3: Luồng voi đối đầu luồng chuột (Elephant vs Mice Flows)
* **Mục tiêu**: Chứng minh thuật toán bảo vệ luồng nhạy cảm độ trễ (Mice flows) không bị jitter hay drop gói khi có luồng sao lưu nặng (Elephant flow).

**Thao tác trong Mininet CLI (Terminal 2)**:
```bash
mininet> h_web1 iperf3 -s -p 5201 -D

# 1. Bắn luồng voi sao lưu dữ liệu lớn
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5201 -b 42M -t 40 &

# 2. Đồng thời kiểm tra Mice ping tần suất cao từ h_a1
mininet> h_a1 ping -c 30 -i 0.2 10.0.4.11
```
* **Kết quả so sánh**:
  - **Baseline 0**: Luồng chuột bị bufferbloat, RTT tăng vọt từ 10ms lên >80ms, drop gói xuất hiện.
  - **Proposed Method**: Luồng voi bị bẻ sang tuyến phụ, luồng chuột giữ nguyên tuyến chính, RTT ổn định dưới 15ms.

---

### Kịch bản 4: Quá tải kép WAN2 & WAN1 (Thử thách tuyến WAN3 Backup)
* **Mục tiêu**: Kiểm tra khả năng khai thác toàn diện cả 3 tuyến WAN đa luồng (WAN2 50M, WAN1 20M, WAN3 10M Backup).

**Thao tác trong Mininet CLI (Terminal 2)**:
```bash
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -s -p 5202 -D
mininet> h_web1 iperf3 -s -p 5203 -D

# Bắn ngập đồng thời WAN2 và WAN1
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5201 -u -b 45M -t 45 &
mininet> h_traf_b iperf3 -c 10.0.4.11 -p 5202 -u -b 18M -t 45 &

# Luồng thứ 3 sẽ được điều phối thông minh sang WAN3 Backup
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5203 -b 8M -t 30
```

---

## 5. Thu Thập Dữ Liệu & Đo Đạc Telemetry

Hệ thống cung cấp sẵn các công cụ trích xuất dữ liệu đo đạc trực tiếp từ Controller REST API hoặc từ bên ngoài:

### 5.1 Kiểm tra bảng trạng thái liên kết & thông lượng tức thời (Terminal 3)
```bash
# Lấy danh sách thiết bị và trạng thái topology
curl -s http://127.0.0.1:8080/v1/topology | jq .

# Lấy thống kê port bandwidth & loss rate
curl -s http://127.0.0.1:8080/v1/telemetry/ports | jq .

# Xem lịch sử bẻ luồng Elephant Flow
curl -s http://127.0.0.1:8080/v1/orchestration/reroutes | jq .
```

### 5.2 Kiểm chứng độ chính xác đo lường (Telemetry Accuracy)
Script nghiệm thu tự động đối chiếu số liệu đo của Ryu với kết quả thực tế của iPerf3 và Ping (đảm bảo sai số $\le 5\%$ theo Hiến pháp dự án):
```bash
cd ~/PBL4
.venv/bin/python tests/verify_telemetry_accuracy.py
```
* **Báo cáo đầu ra**: Lưu tự động tại `docs/telemetry_accuracy_results.json` và `docs/TELEMETRY_ACCURACY_REPORT.md`.

---

## 6. Chạy Test Suite & Benchmark Tự Động

Toàn bộ logic định tuyến, phân tách luồng, tính toán ma trận và chuẩn hóa DPID đều được bảo vệ bởi test suite tự động:

### 6.1 Chạy toàn bộ 32 Unit Tests
```bash
cd ~/PBL4
.venv/bin/python -m unittest discover tests
```
* **Yêu cầu kết quả**: `Ran 32 tests in ...s - OK`.

### 6.2 Chạy Benchmark So Sánh Cả 3 Thuật Toán (Tri-Algorithm Benchmark)
Script tự động mô phỏng 4 cấp độ tải (Idle, Low, Medium, Bottleneck Surge) trên cả 3 thuật toán và tổng hợp bảng so sánh:
```bash
cd ~/PBL4
.venv/bin/python tests/run_tri_algorithm_benchmark.py
```
* **Báo cáo kết quả**: Xuất trực tiếp tại `docs/BENCHMARK_TRI_ALGORITHM_REPORT.md` và `docs/benchmark_tri_algorithm_results.json`.

---

## 7. Bảng Tra Cứu Nhanh IP, MAC & Switch Trong Topo

Để thuận tiện gõ lệnh trong Mininet CLI, tra cứu nhanh thông số các host:

| Host Name | IPv4 | Địa chỉ MAC | Switch kết nối | Cổng | Vai trò |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `h_web1` | `10.0.4.11` | `00:00:00:00:04:11` | `s9` (Data Center) | 1 | Web Server chính |
| `h_web2` | `10.0.4.12` | `00:00:00:00:04:12` | `s9` (Data Center) | 2 | Web Server phụ |
| `h_db` | `10.0.4.21` | `00:00:00:00:04:21` | `s10` (Data Center) | 1 | Database Server |
| `h_a1` | `10.0.5.10` | `00:00:00:00:05:10` | `s11` (Branch A) | 1 | Client Chi nhánh A |
| `h_a2` | `10.0.5.20` | `00:00:00:00:05:20` | `s11` (Branch A) | 2 | Client Chi nhánh A |
| `h_traf_a` | `10.0.5.30` | `00:00:00:00:05:30` | `s11` (Branch A) | 3 | **Traffic Generator A (Tạo voi/nghẽn)** |
| `h_b1` | `10.0.6.10` | `00:00:00:00:06:10` | `s13` (Branch B) | 1 | Client Chi nhánh B |
| `h_traf_b` | `10.0.6.30` | `00:00:00:00:06:30` | `s13` (Branch B) | 3 | **Traffic Generator B (Tạo voi/nghẽn)** |

### Thông số các tuyến WAN:
* **Tuyến WAN 2 (Primary B)**: `s12 <-> s16` | Băng thông: **50 Mbps** | Delay: **10 ms** (Tuyến mặc định tối ưu nhất)
* **Tuyến WAN 1 (Path A)**: `s12 <-> s15` | Băng thông: **20 Mbps** | Delay: **20 ms** (Tuyến dự phòng 1)
* **Tuyến WAN 3 (Backup)**: `s12 <-> s17` | Băng thông: **10 Mbps** | Delay: **30 ms** (Tuyến dự phòng khẩn cấp)

---
*Tài liệu được sinh tự động và chuẩn hóa theo quy chuẩn Spec-Kit SDD của đề tài.*
