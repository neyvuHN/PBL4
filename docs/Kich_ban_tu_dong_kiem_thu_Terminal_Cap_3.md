# KỊCH BẢN TỰ ĐỘNG KIỂM THỬ TRÊN TERMINAL (CẤP ĐỘ 3)
## TÍCH HỢP TẦNG 1 (MININET / RYU) & TẦNG 2 (FASTAPI / AI ORCHESTRATOR)

> **Căn cứ:** Mục 4.3 trong [`docs/Ke_hoach_va_tieu_chuan_kiem_thu_Tang_2.md`](file:///home/pbl4/PBL4/docs/Ke_hoach_va_tieu_chuan_kiem_thu_Tang_2.md)  
> **Mục tiêu:** Cung cấp giải pháp chạy test tích hợp toàn diện trên Terminal:
> 1. Tự động hóa quá trình khởi chạy (Ryu + Mininet + FastAPI).
> 2. Bắn tải thực nghiệm (`iperf3`, `ScenarioEngine`).
> 3. Kiểm chứng phản ứng thời gian thực của Tầng 2 (PULL Telemetry từ Ryu $\to$ AI Inference $\to$ Policy Decision $\to$ FlowMod nắn dòng đối xứng trên OVS).
> 4. Tự động dọn dẹp sạch sẽ tài nguyên mạng sau khi hoàn thành.

---

## 1. KIẾN TRÚC ĐIỀU PHỐI 3 TIẾN TRÌNH TRÊN TERMINAL

```mermaid
sequenceDiagram
    autonumber
    participant Ryu as Terminal 1: Ryu SDN Controller (:8080, :6653)
    participant Mininet as Terminal 2: Mininet OVS Data Plane (17 SWs)
    participant Backend as Terminal 3: FastAPI AI Middleware (:8000)
    participant Tester as Terminal 4: Test Runner & Traffic Generator

    Note over Ryu,Tester: BƯỚC 1: KHỞI TẠO HỆ SINH THÁI
    Ryu->>Ryu: Lắng nghe OF1.3 (:6653) & REST (:8080)
    Mininet->>Ryu: Kết nối Switch OVS qua OpenFlow 1.3
    Ryu->>Mininet: Khám phá LLDP & lập bảng ARP Proxy
    Backend->>Ryu: PULL Topology & Port Stats định kỳ (:8080)
    Backend->>Backend: Khởi chạy AI Predictor & Policy Engine

    Note over Ryu,Tester: BƯỚC 2: BẮN TẢI THỰC NGHIỆM
    Tester->>Mininet: Bơm tải voi (Surge UDP/TCP) h_traf_a -> h_web1
    Mininet->>Ryu: OpenFlow Port Stats tăng vọt (> 80% Capacity)

    Note over Ryu,Tester: BƯỚC 3: PHẢN ỨNG TỰ TRỊ TẦNG 2
    Backend->>Ryu: PULL Telemetry phát hiện tắc nghẽn
    Backend->>Backend: AI dự báo + Đánh giá đa đường Cost Math
    Backend->>Ryu: POST /stats/flowentry/add (FlowMod đối xứng Forward + Reverse)
    Ryu->>Mininet: Cài đặt luồng ưu tiên 200 nắn voi sang WAN1/WAN3

    Note over Ryu,Tester: BƯỚC 4: XÁC MINH GROUND TRUTH & HẠ TẢI
    Tester->>Backend: GET /api/network/status xác nhận active_path_id đổi
    Tester->>Ryu: GET /stats/flow/{dpid} xác nhận rule 200 đã active
    Tester->>Mininet: Dừng tải, chờ Hysteresis phục hồi đường mặc định
```

---

## 2. HAI PHƯƠNG THỨC THỰC HIỆN TRÊN TERMINAL

### Cách 1: Tự Động Hoá Hoàn Toàn Bằng 1 Script CLI Duy Nhất (`scripts/run_layer1_layer2_e2e_test.sh`)
Phù hợp cho chạy test tự động, CI/CD hoặc kiểm tra nhanh. Script tự quản lý vòng đời (background processes, PID tracking, graceful shutdown).

### Cách 2: Vận Hành Từng Bước Trên 3-4 Cửa Sổ Terminal Độc Lập
Phù hợp cho việc theo dõi trực quan từng dòng log sự kiện của Controller và Backend.

---

## 3. CHI TIẾT KỊCH BẢN KIỂM THỬ TỪNG BƯỚC (STEP-BY-STEP TERMINAL)

### Bước 0: Chuẩn bị môi trường & Dọn dẹp tàn dư cũ
Chạy tại thư mục gốc `/home/pbl4/PBL4`:
```bash
sudo mn -c
sudo killall -9 ryu-manager uvicorn iperf3 ping 2>/dev/null || true
source .venv/bin/activate
```

---

### Bước 1: Khởi động Ryu SDN Controller (Terminal 1)
Khởi chạy bộ điều khiển Ryu hỗ trợ REST API và đo đạc Telemetry:
```bash
cd /home/pbl4/PBL4
source .venv/bin/activate
ryu-manager --observe-links \
    ryu.app.ofctl_rest \
    ryu.app.rest_topology \
    controller/ryu_app.py
```
> **Dấu hiệu thành công:** Terminal hiển thị `[Ryu SDN Controller] Khởi tạo Bộ Điều Khiển SDN Tự Trị...` và lắng nghe OpenFlow tại port 6653, REST tại `http://localhost:8080`.

---

### Bước 2: Khởi động Mininet Dynamic Topology (Terminal 2)
Cần quyền `sudo` để Mininet khởi tạo Open vSwitch và network namespaces:
```bash
cd /home/pbl4/PBL4
sudo .venv/bin/python network/topo_v1.py
```
*(Hoặc dùng lệnh ngắn: `sudo mn --custom network/topo_v1.py --topo topo_v1 --controller=remote,ip=127.0.0.1,port=6653 --mac`)*

Trong Mininet CLI, kiểm tra thông mạng ban đầu:
```bash
mininet> pingall
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -s -p 5203 -D
```
> **Dấu hiệu thành công:** Tỷ lệ ping thành công đạt 100% qua cơ chế ARP Proxy của Controller.

---

### Bước 3: Khởi động FastAPI Backend AI Middleware (Terminal 3)
```bash
cd /home/pbl4/PBL4
source .venv/bin/activate
export SYSTEM_MODE=AUTO_AI
uvicorn backend_ai.main:app --host 0.0.0.0 --port 8000 --log-level info
```
> **Dấu hiệu thành công:**
> - Log ghi nhận: `Topology metadata đã được thẩm định và đồng bộ thành công`.
> - `[TelemetryService] Bắt đầu vòng lặp PULL tuần tự nhịp 0.5s...`.
> - Gọi kiểm tra REST: `curl -s http://localhost:8000/api/network/status | jq .is_controller_connected` $\to$ trả về `true`.

---

### Bước 4: Bắn tải & Quan sát Nắn Tuyến Tự Động (Terminal 4 / Mininet CLI)

#### Pha A: Quan sát tải bình thường (Default Path)
- Tuyến mặc định giữa Site A (`s12`) và Data Center (`s4` qua `s16`) có băng thông $50\text{ Mbps}$.
- Bắn tải nhẹ $15\text{ Mbps}$:
  ```bash
  # Trong Mininet CLI (Terminal 2):
  mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 15M -t 20 &
  ```
- Kiểm tra qua Terminal 4:
  ```bash
  curl -s http://localhost:8000/api/network/status | jq '{active_path: .active_path_id, bw: .current_bandwidth, mode: .mode}'
  ```
  *Kỳ vọng:* `active_path` giữ nguyên ở tuyến mặc định.

#### Pha B: Bắn luồng voi gây nghẽn (Elephant Flow Surge)
- Bơm thêm luồng voi $45\text{ Mbps}$ (Tổng tải $\approx 60\text{ Mbps} > 50\text{ Mbps} \times 0.7 = 35\text{ Mbps}$):
  ```bash
  # Trong Mininet CLI (Terminal 2):
  mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5203 -u -b 45M -t 35 &
  ```
- Quan sát log tại Terminal 3 (FastAPI) và Terminal 1 (Ryu):
  - `[AI Predictor]` dự báo xu hướng tải vượt ngưỡng.
  - `[AutonomousPolicyEngine]` đánh giá chi phí đa đường và ra quyết định: `REROUTE`.
  - `[FlowManager]` gửi FlowMod nắn luồng đối xứng (Forward: `s12` $\to$ `s15` hoặc `s17`, Reverse: `s16` $\to$ `s15`/`s17`).
- Xác nhận trạng thái trên Terminal 4:
  ```bash
  # 1. Kiểm tra API Backend
  curl -s http://localhost:8000/api/network/status | jq '{active_path: .active_path_id, target: .target_path_id, action: .decision_action}'
  
  # 2. Kiểm tra Flow Table thực tế tại OVS s12 từ Ryu REST:
  curl -s http://localhost:8080/stats/flow/12 | jq '.["12"][] | select(.priority==200)'
  ```
  *Kỳ vọng:* Xuất hiện flow rule với `priority: 200`, khớp với 5-tuple của luồng `5203`.

#### Pha C: Hạ tải và kiểm chứng Hysteresis Auto-Restore
- Chờ luồng voi kết thúc (sau 35 giây). Tải giảm về mức bình thường ($< 17.5\text{ Mbps}$).
- Quan sát sau 3 chu kỳ liên tiếp:
  - Policy Engine ra quyết định: `RESTORE`.
  - Flow rule bẻ tuyến priority 200 được dọn sạch (`clear_all_reroute_flows`).
  - Hệ thống trở lại trạng thái `DEFAULT`.

---

## 4. KỊCH BẢN CHẠY BẰNG SCENARIO ENGINE TỰ ĐỘNG (KHÔNG CẦN GÕ TAY)

Nếu muốn chạy tự động hoàn toàn không cần can thiệp tay trong Mininet:
```bash
# Terminal 1: Ryu Controller
ryu-manager ryu.app.ofctl_rest ryu.app.rest_topology controller/ryu_app.py

# Terminal 2: FastAPI
uvicorn backend_ai.main:app --port 8000

# Terminal 3: Chạy Mininet kèm Scenario Engine
sudo .venv/bin/python network/topo_v1.py --scenario scenarios/scenario_2_peak_hours.yaml --headless
```
Hệ thống sẽ tự động phát tải theo đúng timeline YAML, tự log lại kết quả và tự dọn dẹp khi hoàn tất.
