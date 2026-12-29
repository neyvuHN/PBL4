# PBL4: Hệ Thống Giám Sát Lưu Lượng và Điều Phối Tài Nguyên Mạng SDN Tự Động Dựa Trên Dự Đoán AI

> **Đồ án PBL4 — Khoa Công Nghệ Thông Tin / Điện Tử Viễn Thông**  
> *AI-Driven Network Traffic Monitoring & Dynamic Resource Orchestration System (Mininet + Open vSwitch + Ryu OpenFlow 1.3 + FastAPI/GRU + Next.js Web NOC)*

---

## 1. Kiến Trúc & Cấu Trúc Dự Án

Hệ thống tuân thủ thiết kế **Single Source of Truth (SSOT)** và **Topology-Agnostic** (toàn bộ thông số thiết bị, băng thông, độ trễ, ngưỡng chính sách và vùng hiển thị được nạp từ file metadata JSON, không gán cứng trong code):

```text
.
├── backend_ai/                 # FastAPI Server, WebSocket 0.5s, GRU Predictor, PolicyEngine & Experiment Recorder
│   ├── ai/                     # Kiến trúc GRU dự báo băng thông ngắn hạn (T+2s) & loader checkpoint
│   ├── api/                    # REST API (/api/network/*) & WebSocket (/ws/telemetry)
│   ├── config/                 # Metadata topology SSOT (mặc định, leaf-spine 3x3, large 59 nodes)
│   ├── decision/               # PolicyEngine: BASELINE_0 / BASELINE_1 / AUTO_AI_STEER / AUTO_AI_SCALE / MANUAL
│   └── services/               # TopologyService, TelemetryService, ScenarioRunner, MininetControlClient
├── controller/                 # Ryu OpenFlow 1.3 Controllers (Weighted Dijkstra, Active Probe, FlowMod đối xứng)
├── network/                    # Mininet Topology Loader (topo_v1.py), Traffic Generator, Scaling Agent (tc)
├── frontend/                   # Next.js Web NOC Dashboard (Topology Map @xyflow/react, TrafficChart, Scenario Lab)
├── scenarios/                  # 6 kịch bản kiểm thử YAML tái lập theo seed (KB1..KB5 + Leaf-Spine)
├── data/checkpoints/           # Trọng số mô hình GRU đã huấn luyện (.pt)
├── scripts/                    # Công cụ vẽ biểu đồ so sánh từ CSV thực nghiệm (plot_ui_telemetry_csv.py)
├── tests/                      # Bộ kiểm thử tự động pytest cho Policy, Topology, Validator, Predictor, Recorder
└── Makefile                    # Tập lệnh khởi chạy, đối chứng 4 Case, kịch bản & dọn dẹp hệ thống
```

---

## 2. Hướng Dẫn Khởi Chạy Nhanh (Dành Cho Giảng Viên Chấm & Test Trên Máy Ảo Ubuntu)

> Máy ảo bàn giao cài sẵn **Ubuntu 22.04 LTS Server** (không có trình duyệt GUI bên trong) cùng toàn bộ môi trường (`uv`, `.venv`, `node_modules`, `frontend/.env.local`, Open vSwitch, Mininet, `iperf3`, `socat`).
>
> - **Mạng & Port dịch vụ:** Card `ens34` dùng **NAT (`VMnet8`)** tự cấp IP động; card `ens33` (**Bridged**) chỉ dùng khi demo nhiều máy thật. Các port nội bộ: Web NOC `3000`, FastAPI/WebSocket `8000`, Ryu OpenFlow `6653`, Ryu REST `8080`, Mininet Scaling Control `8090`. Web Dashboard không yêu cầu đăng nhập; tài khoản Ubuntu/`sudo` (`pbl4`) xem trong `HuongDanChay.txt` gửi kèm Drive.

### Bước 1: Kết nối vào máy ảo & mở Web NOC trên trình duyệt Windows
1. Mở máy ảo trên VMware, đăng nhập Ubuntu và gõ lệnh lấy IP card NAT (`ens34`):
   ```bash
   ip -br addr show ens34
   ```
2. Chọn **1 trong 2 cách** sau tùy công cụ đang dùng (để trình duyệt Windows mở được `http://localhost:3000`):
   - **Cách A — Dùng VS Code Remote-SSH *(Khuyên dùng, không cần chạy thêm lệnh forward)*:**
     Kết nối VS Code tới `pbl4@<IP_ENS34>` và chạy 4 lệnh ở Bước 2 ngay trong Terminal của VS Code. VS Code sẽ **tự động forward sẵn** cổng `3000` và `8000` ra `localhost` của Windows.
   - **Cách B — Chỉ dùng màn hình đen VMware hoặc PowerShell/CMD Windows *(không mở VS Code)*:**
     Vì Ubuntu Server không có trình duyệt bên trong, hãy mở thêm 1 cửa sổ PowerShell/CMD trên Windows chạy lệnh nối 2 cổng về máy Windows (giữ cửa sổ đó chạy nền):
     ```bash
     ssh -L 3000:127.0.0.1:3000 -L 8000:127.0.0.1:8000 pbl4@<IP_ENS34>
     ```
3. Sau khi chạy đủ 4 dịch vụ ở Bước 2, mở Chrome/Edge trên Windows tại:
   - **Web NOC Dashboard:** `http://localhost:3000`
   - **Backend Swagger API:** `http://localhost:8000/docs`

### Bước 2: Khởi chạy 4 phân hệ (mở 4 terminal trong `/home/pbl4/PBL4`)

```bash
# Terminal 1 — SDN Controller (Ryu OpenFlow 1.3 + Active Probe)
make ryu

# Terminal 2 — Backend AI & Policy Engine (FastAPI + GRU + WebSocket)
make backend

# Terminal 3 — Hạ tầng mạng Mininet (17 OVS switches, 3 đường WAN, cần quyền sudo)
make topo

# Terminal 4 — Giao diện Web NOC (Next.js)
make frontend
```

> **Dọn dẹp giữa các lần test** (khi muốn đổi chế độ controller hoặc đổi topology): bấm `Ctrl+C` ở các terminal đang chạy rồi chạy `make clean-all`.

### (Tùy chọn) Nếu cài mới từ GitHub trên máy Ubuntu khác
```bash
git clone -b Huyen-dev https://github.com/neyvuHN/PBL4.git
cd PBL4
uv sync --extra ai --extra dev
cd frontend && npm install && cp .env.example .env.local
```
> **Lưu ý:** File `frontend/.env.local` bị `.gitignore` bỏ qua và bắt buộc phải có các biến `BACKEND_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL` (theo [frontend/src/lib/config.ts](frontend/src/lib/config.ts)).

---

## 3. Hướng Dẫn Kiểm Thử Đầy Đủ Tất Cả Chức Năng

### Chức năng 1: 4 Chế Độ Điều Phối & Dự Báo AI (`BASELINE_0` → `AUTO_AI_SCALE`)
Trên Web NOC (`http://localhost:3000`), thanh **AI & Traffic Control** hỗ trợ 5 chế độ:
- `BASELINE_0`: Định tuyến tĩnh OSPF / Weighted Dijkstra (dồn vào tuyến ngắn nhất, không bẻ tuyến khi nghẽn).
- `BASELINE_1`: Điều phối phản ứng (*Reactive*) — chỉ bẻ tuyến khi tải thực tế chạm ngưỡng `85%`.
- `AUTO_AI_STEER`: Điều phối chủ động bằng GRU — dự báo trước `T+2s` và chuyển sang tuyến dự phòng với Hysteresis tránh dao động tuyến (*route-flapping*).
- `AUTO_AI_SCALE`: Kết hợp AI Steering + **Dynamic Bandwidth Scaling** (`SCALE_UP` đường WAN rẻ nhất lên mức đáp ứng kèm biên an toàn `20%` khi toàn bộ WAN quá tải, tự động `SCALE_DOWN` sau `30s` hạ nhiệt dưới `60%`).
- `MANUAL`: Khóa AI để quản trị viên tự bấm `REROUTE` / `RESTORE` thủ công.

**Cách test nhanh trên Web NOC:**
1. Chọn chế độ **`AUTO_AI_SCALE`**.
2. Mở mục **Scenario & Fault Lab**, chạy kịch bản **`scenario_5_ai_rerouting_benchmark.yaml`** (hoặc chạy CLI từ terminal ngoài: `make scenario-5`).
3. Quan sát trên `TrafficChart` & `Topology Map`:
   - Đường dự báo tím (`T+2s`) bám sát xu hướng tải.
   - Đợt tải vừa (`~65 Mbps`): hệ thống chuyển sang `STEERED` qua tuyến dự phòng (**chi phí scale = 0 VNĐ**).
   - Đợt cao điểm (`~115 Mbps`): khi tất cả WAN quá tải, hệ thống tự kích hoạt `SCALE_UP` (đường ngưỡng tím trên biểu đồ tăng theo năng lực mới) và tự `SCALE_DOWN` khi tải giảm.
4. Theo dõi khối **Session Economic & Technical KPI Summary** và bấm **Export CSV** để xuất dữ liệu chuỗi thời gian `0.5s`.
5. *(Tùy chọn CLI đối chứng 4 Case)*: Dùng `make case-0`, `make case-1`, `make case-2`, `make ryu` kèm `RECORD_RUN=<ten_phien>` và vẽ biểu đồ so sánh bằng `make plot-ui-csv` / `make plot-ui-compare` (chi tiết lệnh trong `make help`).

### Chức năng 2: Chịu Lỗi & Phục Hồi Khi Đứt Cáp (`Link Failure & Failover`)
1. Chạy kịch bản `scenario_4_link_failure.yaml` trên Web NOC (hoặc `make scenario-4`), hoặc khi đang có lưu lượng hãy bấm **Set Link DOWN** cho tuyến **`s12 <-> s16`** trong *Scenario & Fault Lab*.
2. Kết quả quan sát: liên kết chuyển đỏ `DOWN`, lưu lượng tự động chuyển sang tuyến WAN khả dụng; khi nối lại (`Set Link UP`), hệ thống giữ ổn định trong `link_up_hold_sec` rồi phục hồi sạch sẽ.

### Chức năng 3: Kiểm Chứng Tầng Kernel Linux & Nguyên Tắc "Zero Fake Data"
1. **Kiểm chứng quy tắc OpenFlow & băng thông kernel thật** (gõ ở terminal khi đang ở trạng thái `STEERED` hoặc `SCALE_UP`):
   ```bash
   # Xem luật FlowMod đối xứng đã đẩy xuống switch biên s12
   sudo ovs-ofctl -O OpenFlow13 dump-flows s12 | grep cookie=0x64
   # Xem giới hạn băng thông Linux tc thực tế trên cổng s12-eth3
   tc qdisc show dev s12-eth3
   ```
2. **Kiểm chứng không bịa số ảo khi mất kết nối:** Bấm `Ctrl+C` tắt tạm `make backend` hoặc `make ryu` vài giây → Web NOC lập tức hiện cảnh báo `OFFLINE`, đóng băng biểu đồ và chuyển chỉ số sang `N/A` thay vì tự sinh số giả.

### Chức năng 4: Kiến Trúc Topology-Agnostic (Đổi Topo Không Sửa Code)
1. Kiểm tra bộ kiểm định 14 ràng buộc đồ thị (*Runtime Gatekeeper*):
   ```bash
   make validate-topo
   make validate-topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json
   make validate-topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json
   ```
2. Chạy thử **Data Center Leaf–Spine 3×3** (15 nodes, 18 links, hoàn toàn không có nhãn `wan`):
   ```bash
   make clean-all
   # Mở 4 terminal chạy:
   make ryu-leaf-spine
   make backend-leaf-spine
   make scenario-leaf-spine
   make frontend
   ```
3. Chạy thử **Topology doanh nghiệp quy mô lớn (59 thiết bị, 84 liên kết, 4 tuyến WAN)**:
   ```bash
   make ryu TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json
   make backend TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json
   make topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json
   ```

### Chức năng 5: Tự Động Phát Hiện Thiết Bị Lạ (`UNASSIGNED` Auto-Discovery)
Trong khi `make topo` đang chạy với cấu trúc mặc định, gõ vào cửa sổ `mininet>` để cắm nóng một host mới chưa khai báo trong JSON:
```text
mininet> py h_new = net.addHost('h_new', ip='10.0.5.99/24', mac='00:00:00:00:05:99', defaultRoute='via 10.0.5.1')
mininet> py lk = net.addLink(h_new, s11, port2=5)
mininet> py s11.attach(lk.intf2)
mininet> py h_new.configDefault()
mininet> h_new ping -c 2 10.0.4.11
```
Sau ~2 giây, `Topology Map` tự xuất hiện vùng **`UNASSIGNED`** chứa node mới viền nét đứt nối vào `s11`, đồng thời gói `ping` tới `10.0.4.11` vẫn thông suốt.

### Chức năng 6: Bộ Kiểm Thử Tự Động (`pytest`)
```bash
uv run pytest tests/test_policy_engine.py tests/test_topology_service.py tests/test_topology_validator.py tests/test_predictor.py tests/test_experiment_recorder.py
```

---

## 4. Kết Quả Đánh Giá Thực Nghiệm & Biểu Đồ Minh Chứng

Toàn bộ dữ liệu benchmark, notebook tái lập và biểu đồ so sánh giữa các chế độ (`Case 0` → `Case 4: AI + Dynamic Scaling`) và quá trình huấn luyện mô hình GRU đã được lưu sẵn trong repository:

| Hạng mục | Đường dẫn xem trực tiếp trên GitHub |
| :--- | :--- |
| **Bảng tổng hợp 6 chỉ số (5 Cases)** | [summary_6_metrics.csv](notebooks/assets/evaluation/summary_6_metrics.csv) |
| **Notebook tái lập & phân tích 5 Cases** | [evaluate_5_cases.ipynb](notebooks/evaluate_5_cases.ipynb) |
| **Biểu đồ timeline so sánh 5 chế độ** | [fig2_timeline_5_cases.png](notebooks/assets/evaluation/fig2_timeline_5_cases.png) |
| **Biểu đồ cột so sánh 6 chỉ số hiệu năng** | [fig4_6_metrics_comparison.png](notebooks/assets/evaluation/fig4_6_metrics_comparison.png) |
| **Phân tích Reactive vs AI & Tiết kiệm chi phí Scale** | [fig3_reactive_vs_ai_zoom.png](notebooks/assets/evaluation/fig3_reactive_vs_ai_zoom.png) · [fig5_case4_scaling_saving.png](notebooks/assets/evaluation/fig5_case4_scaling_saving.png) |
| **Độ chính xác giám sát & Failover đứt cáp** | [fig_monitoring_accuracy.svg](notebooks/assets/evaluation/fig_monitoring_accuracy.svg) · [fig_monitoring_sc4_failover.svg](notebooks/assets/evaluation/fig_monitoring_sc4_failover.svg) |
| **Huấn luyện & Đánh giá mô hình AI GRU** | [gru_optimized_training_curve.png](notebooks/assets/gru_optimized_training_curve.png) · [gru_optimized_benchmark_chart.png](notebooks/assets/gru_optimized_benchmark_chart.png) |

![So sánh 6 chỉ số hiệu năng giữa các chế độ điều phối](notebooks/assets/evaluation/fig4_6_metrics_comparison.png)

---

## 5. Tài Liệu Tham Khảo Nhanh
- **Kịch bản trình bày & đối chứng chi tiết trước hội đồng:** [KICH_BAN_DEMO_BAO_VE.md](KICH_BAN_DEMO_BAO_VE.md)
- **Demo truyền dữ liệu thật HTTP/Video qua nhiều máy tính ngoài (`socat` + `nsenter`):** [docs/REAL_DEVICE_DEMO_GUIDE.md](docs/REAL_DEVICE_DEMO_GUIDE.md)
