# Metrics Đánh giá Module Giám sát SDN

**Dự án:** PBL4 — SDN AI Network Orchestrator  
**Phạm vi:** Module Giám sát Mạng (Passive + Active Monitoring)  
**Tham chiếu mã nguồn:**  
- [`controller/monitor.py`](../controller/monitor.py) — Passive Monitoring Engine (OpenFlow Port Stats / Flow Stats)  
- [`controller/ryu_app.py`](../controller/ryu_app.py) — Active Probing Engine (Probe RTT/Loss, `OFPT_PORT_STATUS`)  

---

## 1. Tổng quan: Hệ thống đang giám sát cái gì?

Hệ thống giám sát SDN của đề tài PBL4 bao gồm **hai cơ chế bổ sung** nhau, mỗi cơ chế có vai trò và hạn chế riêng:

### 1.1. Giám sát thụ động (Passive Monitoring)

> Nguồn dữ liệu: **OpenFlow Port Stats** (`/stats/port/<dpid>`) và **OpenFlow Flow Stats** (`/stats/flow/<dpid>`) — Controller polling định kỳ.

| Chỉ số thu thập | Phương pháp tính | Mục đích |
|:---|:---|:---|
| **Throughput per-port (Mbps)** | $\dfrac{\Delta\text{tx\_bytes} \times 8}{\Delta t \times 10^6}$ (delta giữa 2 lần poll) | Đo lưu lượng thực tế qua từng cổng switch |
| **Port Utilization (%)** | $\dfrac{\text{Throughput}_\text{port}}{\text{Capacity}_\text{port}} \times 100$ | Phát hiện cổng quá tải (bottleneck) |
| **Packet Loss (%)** | $\dfrac{\text{rx\_dropped} + \text{tx\_dropped} + \text{rx\_errors} + \text{tx\_errors}}{\text{total\_packets}} \times 100$ | Phát hiện mất gói bất thường trên toàn mạng |
| **Top Heavy Flows** | Flow Delta Rate (biến thiên `byte_count` giữa 2 snapshot) | Xác định luồng lưu lượng "ngốn" băng thông nhất (elephant flow) |
| **Topology Discovery** | REST API `/v1.0/topology/switches`, `/v1.0/topology/links`, `/v1.0/topology/hosts` | Khám phá đồ thị mạng thực tế (switch, link, host) |

### 1.2. Giám sát chủ động (Active Monitoring)

> Nguồn dữ liệu: **Active Probing Engine** — Controller chủ động bắn gói thăm dò Ethernet (Ethertype `0x07C3`) qua từng liên kết vật lý mỗi 3 giây.

| Chỉ số thu thập | Phương pháp đo | Mục đích |
|:---|:---|:---|
| **RTT per-link (ms)** | Chênh lệch `time.time()` giữa lúc gửi và nhận gói probe, cửa sổ trung bình 20 mẫu (60s) | Đo độ trễ thực tế trên từng liên kết |
| **Probe Loss per-link (%)** | $\dfrac{\text{sent} - \text{recv}}{\text{sent}} \times 100$ | Phát hiện suy hao gói trên từng liên kết vật lý |
| **Link UP/DOWN Event** | `EventOFPPortStatus` (OFPT_PORT_STATUS message, event-driven, không polling) | Phát hiện tức thời đứt cáp hoặc khôi phục liên kết |

---

## 2. Chốt Metrics Đánh giá Khách quan Module Giám sát

Dưới đây là **5 metric cốt lõi**, được chọn vì mỗi metric đánh giá một khía cạnh thiết yếu khác nhau của module giám sát — từ **độ chính xác dữ liệu** (cơ sở tin cậy cho AI), **tốc độ phản ứng** (giá trị thực tiễn), đến **chi phí vận hành** (tính khả thi triển khai thực tế).

---

### Metric 1: Sai số Throughput so với phép đo đối chứng iPerf3

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Throughput Relative Error ($\epsilon_\text{BW}$) |
| **Công thức** | $\epsilon_\text{BW} = \dfrac{\lvert B_\text{ryu} - B_\text{iperf}\rvert}{B_\text{iperf}} \times 100\%$ |
| **Phương pháp** | Chạy `iPerf3` ở nhiều mức tải (10%, 30%, 60%, 90% link capacity) giữa 2 host, đồng thời đọc `tx_bytes`/`rx_bytes` từ OpenFlow Port Stats tại cổng switch tương ứng. So sánh throughput tính từ Port Stats vs. throughput báo cáo bởi iPerf3. |
| **Ngưỡng chấp nhận** | $\epsilon_\text{BW} \le 5.0\%$ |
| **Giải thích** | Metric này đánh giá **độ trung thực của nguồn dữ liệu telemetry chính** — nền tảng mà toàn bộ module AI (dự đoán chuỗi thời gian, MARL tối ưu) phụ thuộc vào. Nếu throughput đo sai, mọi quyết định AI đều dựa trên dữ liệu nhiễu, khiến việc điều phối lưu lượng mất ý nghĩa. |
| **Khía cạnh đánh giá** | **Độ chính xác dữ liệu (Data Accuracy)** — Giám sát thụ động |
| **Kết quả thực nghiệm** | Sai số trung bình $0.28\%$ qua 4 mốc tải ✅ ([chi tiết](TELEMETRY_ACCURACY_REPORT.md)) |

> [!IMPORTANT]
> Đây là metric quan trọng nhất. Nếu dữ liệu telemetry không chính xác, mọi metric khác và mọi quyết định AI đều mất nền tảng tin cậy.

---

### Metric 2: Sai số RTT so với phép đo đối chứng Ping

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | RTT Relative Error ($\epsilon_\text{RTT}$) |
| **Công thức** | $\epsilon_\text{RTT} = \dfrac{\lvert \text{RTT}_\text{probe} - \text{RTT}_\text{ping}\rvert}{\text{RTT}_\text{ping}} \times 100\%$ |
| **Phương pháp** | Trên cùng liên kết, đồng thời: (1) `ping` liên tục giữa 2 host trích `avg_rtt`, (2) đọc `avg_rtt_ms` từ Active Probing Engine (`/v1.0/probe/link_metrics`). So sánh RTT probe vs. RTT ping. |
| **Ngưỡng chấp nhận** | $\epsilon_\text{RTT} \le 5.0\%$ |
| **Giải thích** | Đánh giá **độ chính xác của cơ chế giám sát chủ động** — thành phần duy nhất đo được RTT thực nghiệm (không phải mô hình ước lượng). RTT là input quan trọng cho bài toán QoS và cost function của thuật toán định tuyến. |
| **Khía cạnh đánh giá** | **Độ chính xác dữ liệu (Data Accuracy)** — Giám sát chủ động |
| **Kết quả thực nghiệm** | Sai số trung bình $0.62\%$ qua 4 mốc tải ✅ ([chi tiết](TELEMETRY_ACCURACY_REPORT.md)) |

---

### Metric 3: Thời gian phát hiện Link Down (Fault Detection Latency)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Link Failure Detection Time ($T_\text{detect}$) |
| **Công thức** | $T_\text{detect} = t_\text{port\_status\_event} - t_\text{link\_down\_injected}$ |
| **Phương pháp** | (1) Dùng Mininet CLI `link s7 s9 down` hoặc `ip link set <intf> down` để chủ động ngắt một liên kết tại thời điểm $t_\text{inject}$ đã biết trước. (2) Đọc `timestamp` trong bản ghi `port_events_log` (REST API `/v1.0/topology/port_events`). (3) Tính chênh lệch $T_\text{detect}$. Lặp lại ≥ 5 lần lấy trung bình và phương sai. |
| **Ngưỡng tham khảo** | $T_\text{detect} < 100\text{ ms}$ (phản ứng tức thời — event-driven OFPT_PORT_STATUS) |
| **Giải thích** | Metric này đánh giá **tốc độ phản ứng của hệ thống trước sự cố vật lý** — yếu tố quyết định tới thời gian gián đoạn dịch vụ (service downtime). Với cơ chế event-driven (`EventOFPPortStatus`), Controller nhận tin nhắn `OFPT_PORT_STATUS` trực tiếp từ switch ngay khi trạng thái cổng thay đổi, không cần chờ polling. Giá trị $T_\text{detect}$ cho biết "từ lúc cáp đứt đến lúc Controller biết" mất bao lâu, từ đó kích hoạt Fast Reroute. |
| **Khía cạnh đánh giá** | **Khả năng phản ứng (Responsiveness / Fault Sensitivity)** — Giám sát thụ động event-driven |

> [!NOTE]
> `OFPT_PORT_STATUS` là message bất đồng bộ do switch chủ động gửi lên Controller, khác với giám sát thụ động kiểu polling. Tuy phân loại kỹ thuật là "passive" (Controller không chủ động thăm dò), nhưng tính chất event-driven làm cho thời gian phát hiện rất nhanh (thường < 50 ms trong Mininet).

---

### Metric 4: Thời gian phát hiện Nghẽn / Quá tải (Congestion Detection Latency)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Congestion Detection Time ($T_\text{congestion}$) |
| **Công thức** | $T_\text{congestion} = t_\text{system\_alert} - t_\text{congestion\_start}$ |
| **Phương pháp** | (1) Trên một liên kết WAN có capacity 50 Mbps, bắt đầu truyền iPerf3 ở 48 Mbps (96% utilization) tại thời điểm $t_\text{start}$ đã biết. (2) Hệ thống giám sát tính `port_utilization > ngưỡng` (ví dụ 85%) tại thời điểm $t_\text{alert}$ qua chu kỳ poll Port Stats tiếp theo. (3) $T_\text{congestion} = t_\text{alert} - t_\text{start}$. Lặp lại ≥ 5 lần. |
| **Ngưỡng tham khảo** | $T_\text{congestion} \approx T_\text{poll\_interval}$ (khoảng 2–5 giây, phụ thuộc chu kỳ poll) |
| **Giải thích** | Khác với Link Down (event-driven tức thời), **congestion chỉ được phát hiện qua polling** — Controller phải đợi đến lần poll Port Stats tiếp theo mới thấy utilization tăng. Metric này lượng hóa "điểm mù" (blind spot) giữa 2 chu kỳ poll, từ đó đánh giá khách quan **giới hạn tốc độ phản ứng** của giám sát thụ động với sự cố mềm (soft failure). Nếu $T_\text{congestion}$ quá lớn, hệ thống AI sẽ ra quyết định chậm, lưu lượng bị nghẽn kéo dài trước khi được tái định tuyến. |
| **Khía cạnh đánh giá** | **Khả năng phản ứng (Responsiveness)** — Giám sát thụ động polling-based |

> [!TIP]
> Metric 3 và Metric 4 bổ sung lẫn nhau: Metric 3 đo khả năng phản ứng trước **hard failure** (sự cố vật lý, event-driven), Metric 4 đo khả năng phản ứng trước **soft failure** (quá tải, polling-based). Cả hai cùng trả lời câu hỏi: *"Hệ thống giám sát có đủ nhanh để cung cấp dữ liệu cho AI ra quyết định kịp thời không?"*

---

### Metric 5: Monitoring Overhead (Chi phí tài nguyên do giám sát)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Monitoring Overhead |
| **Thành phần đo** | (a) **CPU Overhead (%)**: mức chiếm dụng CPU của tiến trình Ryu Controller khi giám sát hoạt động vs. khi tắt giám sát. (b) **RAM Overhead (MB)**: bộ nhớ tăng thêm do lưu cache `prev_port_map`, `probe_stats`, `port_bandwidth_map`, v.v. (c) **Probe Traffic Overhead (Kbps)**: lưu lượng mạng sinh ra bởi gói probe (Ethertype `0x07C3`) trên tổng bandwidth mạng. |
| **Phương pháp** | (1) Khởi chạy topology Mininet 17 switch + Controller **không bật** Active Probe → ghi `CPU_base`, `RAM_base`. (2) Bật Active Probe + Passive Polling → ghi `CPU_monitor`, `RAM_monitor`. (3) Tính delta. (4) Đếm số gói probe/giây × kích thước gói (20 bytes payload + 14 bytes Ethernet header) × số link để tính Probe Traffic Overhead. |
| **Ngưỡng tham khảo** | CPU Overhead < 5%, RAM Overhead < 50 MB, Probe Traffic < 0.1% tổng bandwidth |
| **Giải thích** | Metric này đánh giá **tính khả thi thực tiễn** của module giám sát: liệu chi phí tài nguyên do giám sát tạo ra có "đáng" so với lợi ích thông tin thu được không? Trong mạng sản xuất, Controller có thể quản lý hàng trăm switch — overhead giám sát phải đủ thấp để không trở thành bottleneck. |
| **Khía cạnh đánh giá** | **Hiệu suất / Tính khả thi triển khai (Efficiency / Scalability)** |

> [!WARNING]
> Active Probing Engine gửi 1 gói probe mỗi 3 giây × mỗi liên kết (29 link × 2 chiều = 58 gói/chu kỳ). Với topology nhỏ (17 switch), overhead rất nhỏ, nhưng cần đánh giá khi scale lên.

---

## 3. Ma trận tổng hợp: Metric — Khía cạnh — Ý nghĩa

| # | Metric | Cơ chế giám sát | Khía cạnh đánh giá | Câu hỏi trả lời |
|:---:|:---|:---:|:---|:---|
| 1 | $\epsilon_\text{BW}$ (Throughput Error) | Thụ động (Port Stats) | **Độ chính xác dữ liệu** | *Dữ liệu throughput có đáng tin để AI đưa ra quyết định đúng?* |
| 2 | $\epsilon_\text{RTT}$ (RTT Error) | Chủ động (Active Probe) | **Độ chính xác dữ liệu** | *RTT đo chủ động có phản ánh đúng trạng thái mạng thực?* |
| 3 | $T_\text{detect}$ (Link Down) | Thụ động (Event-driven) | **Tốc độ phản ứng — Hard failure** | *Controller biết đứt cáp sau bao lâu? Failover có kịp thời?* |
| 4 | $T_\text{congestion}$ (Congestion) | Thụ động (Polling-based) | **Tốc độ phản ứng — Soft failure** | *Mất bao lâu để phát hiện nghẽn? Polling có đủ nhanh cho AI?* |
| 5 | Monitoring Overhead | Cả hai | **Hiệu suất / Chi phí** | *Giám sát có "tốn" quá nhiều tài nguyên Controller không?* |

---

## 4. Đánh giá tổng thể và Hướng cải tiến

```mermaid
flowchart LR
    subgraph "Giám sát Thụ động (Passive)"
        PS["OpenFlow Port Stats<br/>(Polling 2-5s)"]
        FS["OpenFlow Flow Stats<br/>(Polling 5-10s)"]
        PE["OFPT_PORT_STATUS<br/>(Event-driven)"]
    end
    subgraph "Giám sát Chủ động (Active)"
        AP["Active Probe Engine<br/>(Ethertype 0x07C3, 3s)"]
    end
    subgraph "Metrics Đánh giá"
        M1["M1: Throughput Error ε_BW"]
        M2["M2: RTT Error ε_RTT"]
        M3["M3: Link Down Detection T_detect"]
        M4["M4: Congestion Detection T_congestion"]
        M5["M5: Monitoring Overhead"]
    end

    PS --> M1
    PS --> M4
    FS --> M4
    PE --> M3
    AP --> M2
    PS --> M5
    AP --> M5
```

### 4.1. Vì sao chọn 5 metric này?

| Nguyên tắc | Giải thích |
|:---|:---|
| **Đủ bao phủ** | 5 metric cover cả 2 cơ chế giám sát (thụ động + chủ động) và cả 3 khía cạnh cần đánh giá (accuracy, responsiveness, overhead). |
| **Có phương pháp đối chứng** | Mỗi metric đều có ground truth độc lập (iPerf3, ping, timestamp injection, `top`/`ps`) — không tự đánh giá bằng chính dữ liệu mình đo. |
| **Trả lời câu hỏi thực tiễn** | Mỗi metric tương ứng một quyết định thiết kế: *Nên giảm chu kỳ poll? Nên bật/tắt Active Probe? Nên dùng dữ liệu nào cho AI?* |
| **Tái lập được** | Mọi thực nghiệm đều chạy được trên Mininet + Ryu, không cần thiết bị phần cứng đặc biệt. |

### 4.2. Mỗi metric giúp hệ thống thay đổi gì?

| Metric | Nếu kết quả xấu → Cần điều chỉnh |
|:---|:---|
| $\epsilon_\text{BW}$ cao (> 5%) | Kiểm tra lại thời gian delta giữa 2 lần poll, loại trừ port LOCAL, xử lý counter overflow. |
| $\epsilon_\text{RTT}$ cao (> 5%) | Tối ưu Active Probe: giảm kích thước payload, tăng cửa sổ trung bình, kiểm tra jitter do hub.sleep(). |
| $T_\text{detect}$ lớn (> 100 ms) | Kiểm tra cấu hình `echo_interval` / `echo_timeout` của Ryu, kiểm tra độ trễ OpenFlow channel. |
| $T_\text{congestion}$ quá lớn | Giảm chu kỳ polling Port Stats (2s → 1s), hoặc bổ sung cơ chế event-driven cho threshold crossing. |
| Overhead cao | Giảm tần suất probe (3s → 5s), giảm số switch poll song song, tối ưu cache. |

---

## 5. Phương pháp thực nghiệm đề xuất

### 5.1. Chuẩn bị môi trường

```
Mininet Topology: topo_v1.py (17 switches, 29 links, 18 hosts)
Controller: Ryu + AutonomousSdnController (ryu_app.py)
Công cụ đối chứng: iPerf3 (throughput), ping (RTT), Mininet CLI (link injection)
Hệ điều hành: Ubuntu 22.04 trên máy ảo VMware (cấu hình cố định CPU/RAM)
```

### 5.2. Kịch bản thực nghiệm

| Kịch bản | Metric đánh giá | Hành động |
|:---|:---:|:---|
| **S1:** iPerf3 tại 4 mốc tải (10/30/45/50 Mbps) trên tuyến WAN2 | M1, M2 | So sánh Ryu throughput & RTT vs. iPerf3/ping |
| **S2:** `link s7 s9 down` → đo $T_\text{detect}$ → `link s7 s9 up` | M3 | Lặp 10 lần, ghi timestamp |
| **S3:** iPerf3 ramp-up từ 0 → 48 Mbps trên link 50 Mbps | M4 | Ghi thời điểm utilization vượt 85% trong hệ thống |
| **S4:** So sánh CPU/RAM Controller khi bật/tắt monitoring | M5 | Chạy 5 phút mỗi trạng thái, ghi trung bình tài nguyên |

---

> **Kết luận:** Bộ 5 metric trên cung cấp đánh giá toàn diện, khách quan, và có cơ sở thực nghiệm vững chắc cho module giám sát SDN — bao phủ cả khía cạnh **chất lượng dữ liệu** (M1, M2), **tốc độ phản ứng** (M3, M4), và **chi phí vận hành** (M5).
