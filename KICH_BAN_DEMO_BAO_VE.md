# Kịch Bản Tổng Hợp Demo Bảo Vệ & Triển Khai Thực Tế (PBL4 SDN-AI)

> Tài liệu dùng chung cho cả nhóm để điều phối buổi Demo bảo vệ (cấu hình 3 Laptop: **Huyền – Như – Trinh**) và trả lời câu hỏi về **triển khai thực tế vào mạng trường học / doanh nghiệp**.

---

## PHẦN 1. PHÂN BIỆT 2 CÁCH TRIỂN KHAI KHI MẠNG TRƯỜNG LÀ SWITCH/ROUTER TRUYỀN THỐNG (KHÔNG CÓ OPENFLOW)

Khi hội đồng hỏi *"Nếu đưa code cho mạng trường đang dùng Cisco / Ruijie / MikroTik bình thường (không có OpenFlow) thì triển khai thế nào?"*, có 2 hướng tiếp cận hoàn toàn khác nhau về phạm vi, mức độ chỉnh sửa code và tính khả thi:

| Tiêu chí so sánh | Cách A: Dùng Open vSwitch (OVS) làm Gateway / Overlay cho 1 phân khu thử nghiệm | Cách B: Thay tầng Adapter sang SNMP/LLDP + NetFlow & NETCONF/SD-WAN API |
|---|---|---|
| **Ý tưởng cốt lõi** | Đặt 1–vài máy chủ Linux cài **OVS** làm cổng biên/overlay cho riêng một khu vực thử nghiệm (phòng Lab, khoa), giữ nguyên switch cũ làm tầng truyền dẫn L2 thuần bên dưới. | Giữ nguyên toàn bộ switch/router truyền thống ở mọi tầng và viết lại lớp giao tiếp của Controller để nói chuyện bằng các giao thức mạng truyền thống thay cho OpenFlow. |
| **Có phải sửa code đồ án không?** | **Gần như KHÔNG sửa code lõi** (chỉ chỉnh/thêm `topology_metadata.json`). Toàn bộ `ryu_app.py`, `FlowMod`, `PortStats` chạy nguyên bản trên OVS. | **Phải viết mới tầng Control/Adapter** (`controller_monitor.py`, `flow_manager.py`, thay thế Ryu OpenFlow bằng SNMP/NetFlow collector + NETCONF/RESTCONF/API driver); **giữ nguyên** tầng AI GRU, `PolicyEngine` và Web NOC. |
| **Tốc độ thu thập Telemetry** | **Nhanh (`0.5s`)**, đo trực tiếp từ bộ đếm OpenFlow của OVS, sai số thấp, có `Active Probe` đo RTT/Loss. | **Chậm hơn (`5s–60s`)** do SNMP polling nặng và NetFlow tổng hợp theo chu kỳ; độ trễ phản ứng với micro-burst cao hơn. |
| **Khả năng điều phối (Bẻ tuyến / Scale)** | Bẻ từng luồng 5-tuple (`FlowMod`) và giới hạn/mở rộng băng thông (`tc`/QoS) trực tiếp tại các node OVS. | Phụ thuộc thiết bị hãng có mở API (NETCONF/RESTCONF/SD-WAN API) không; thường điều phối theo tuyến/policy thô (PBR/BGP/SD-WAN) chứ khó bẻ mịn từng flow như OpenFlow. |
| **Rủi ro với mạng trường đang chạy** | **Rủi ro rất thấp** vì cô lập trong phạm vi phân khu Lab/Overlay, không đụng cấu hình switch trục đang vận hành của trường. | **Rủi ro cao hơn** nếu can thiệp cấu hình trực tiếp vào router/switch sản xuất của trường (cần quyền quản trị sâu và kiểm thử theo từng hãng thiết bị). |
| **Khi nào nên chọn?** | **Giai đoạn thử nghiệm / Pilot nhanh** để chứng minh hiệu quả AI-SDN ngay trên hạ tầng sẵn có mà không tốn tiền thay switch. | **Giai đoạn thương mại hóa / mở rộng quy mô toàn trường** (Hướng phát triển tương lai của đề tài). |

---

## PHẦN 2. SƠ ĐỒ PHÂN VAI 3 LAPTOP KHI BÁO CÁO (KHÔNG CẦN SERVER RỜI)

- **Mạng kết nối tại phòng bảo vệ:** Dùng **1 Mobile Hotspot điện thoại** (hoặc router Wi-Fi riêng của nhóm) nối chung cả 3 laptop để tránh *Client Isolation* trên Wi-Fi trường. Trên VMware máy Huyền bật card **`Bridged` (`ens33`)** và chạy `sudo dhclient -r ens33 && sudo dhclient ens33`.
- **Vai trò 3 thành viên:**
  1. **Huyền (Laptop 1 + VMware Ubuntu):** Chạy toàn bộ lõi hệ thống (`make ryu`, `make topo`, `make backend`, `make frontend`), bật cầu `socat` + `nsenter`, chiếu **Web NOC** lên máy chiếu, thao tác kịch bản/ngắt cáp/đổi topo.
  2. **Như (Laptop 2 Windows):** Chạy HTTP Media & File Server (`C:\demo_dc`, port `:9000` với `trekkingg.mp4` và `test_500MB.bin`), theo dõi log request server và cầm bảng số liệu đối chứng 4 Case (`telemetry.csv`) hỗ trợ trả lời phản biện.
  3. **Trinh (Laptop 3 Windows):** Đóng vai **End-User thật**, mở trình duyệt vào `http://<IP_VM_HUYEN>:9001` để phát/tua video và tải `test_500MB.bin` trực tiếp trước hội đồng.

---

## PHẦN 3. TỔNG HỢP CÁC MỤC NÊN DEMO TRƯỚC HỘI ĐỒNG

> Gợi ý sắp xếp theo mức độ **Bắt buộc (Core)** → **Điểm cộng (Bonus)** → **Kiểm chứng độ tin cậy (Trust & Depth)** để chủ động co giãn theo thời lượng hội đồng cho phép (5–10 phút).

### Mục 1 [Bắt buộc] — Demo truyền dữ liệu người dùng thật qua 3 Laptop (`Session Continuity`)
- **Mục tiêu:** Chứng minh gói tin ứng dụng thật chạy xuyên qua OpenFlow/OVS và chịu tác động trực tiếp từ chính sách băng thông + failover (chi tiết lệnh ở [`docs/REAL_DEVICE_DEMO_GUIDE.md`](docs/REAL_DEVICE_DEMO_GUIDE.md)).
- **Thao tác:**
  1. **Trinh** mở `http://<IP_VM_HUYEN>:9001`, bấm tải `test_500MB.bin` (hoặc xem video 1080p).
  2. Chỉ cho hội đồng thấy tốc độ tải trên Chrome của Trinh (`~5–6 MB/s` $\approx 40–50\text{ Mbps}$ qua `WAN2`) **khớp thời gian thực** với biểu đồ & `Top Flows` trên Web NOC của **Huyền**.
  3. **Huyền** bấm **ngắt cáp `s12 <-> s16`** (`Set Link DOWN` trong *Scenario & Fault Lab*) ngay khi Trinh đang tải dở file:
     - Trên Web NOC: link `s12-s16` chuyển đỏ `DOWN`, luồng chuyển sang `WAN1 (20M)`.
     - Trên màn hình **Trinh**: thanh tải file **không bị đứt / không lỗi `Network Error`**, chỉ hạ tốc độ về `~2.4 MB/s` rồi tải xong nguyên vẹn.
  4. *(Tùy chọn)* Tại `mininet>`, chạy `h_traf_b iperf3 -c 10.0.4.22 -p 5201 -u -b 55M -t 45 &` (sau khi mở `h_erp iperf3 -s -p 5201 &`) để kích hoạt `AUTO_AI` tự `SCALE_UP`.

### Mục 2 [Bắt buộc] — Demo Điều phối AI Chủ động, Dynamic Scaling & KPI Kinh tế
- **Mục tiêu:** Chứng minh vòng lặp khép kín `Giám sát 0.5s → Dự báo GRU T+2s → Bẻ tuyến Hysteresis → SCALE_UP/SCALE_DOWN` và đối chiếu số liệu.
- **Thao tác trên Web NOC (`AI & Traffic Control`):**
  1. Chỉ nhanh các chế độ trên thanh chiến lược: `BASELINE_0`, `BASELINE_1`, `AUTO_AI_STEER`, `AUTO_AI_SCALE`, `MANUAL` (chứng minh khi đang ở `AUTO_AI`, nút `REROUTE`/`RESTORE` thủ công bị khóa để tránh xung đột với AI).
  2. Chọn `AUTO_AI_SCALE`, vào **Scenario & Fault Lab** chạy **`scenario_5_ai_rerouting_benchmark.yaml`** (hoặc kịch bản ramp nếu đã bổ sung) — chỉ trên `TrafficChart`:
     - Đường dự báo tím (`T+2s`) phản ứng sớm với xu hướng tải.
     - Đợt 1 (`~65 Mbps`): chỉ `STEERED` sang tuyến phụ (**chi phí scale = 0 VNĐ**).
     - Đợt 2 (`~115 Mbps`): khi toàn bộ WAN quá tải, hệ thống tự `SCALE_UP` (nâng ngưỡng đường tím trên chart lên mức mới) và tự `SCALE_DOWN` sau `30s` hạ nhiệt.
  3. Chỉ sang khối **`Session Economic & Technical KPI Summary`**: tổng thời gian nghẽn, số lần `REROUTE`/`SCALE_UP`, chi phí ước tính (`VNĐ`), Avg/P95 Latency & Packet Loss.
  4. Bấm **`Export CSV`** trên `TrafficChart` (và/hoặc nút Export KPI Report) để chứng minh dữ liệu xuất ra khớp với bảng đối chứng 4 Case trên slide.

### Mục 3 [Điểm cộng lớn] — Demo Topology-Agnostic & Mở rộng quy mô lớn (`59` thiết bị, `84` liên kết)
- **Mục tiêu:** Chứng minh kiến trúc **Single Source of Truth (SSOT)** — đổi cấu trúc mạng hoặc nâng quy mô lên nhiều lần mà **không sửa 1 dòng code Python/TypeScript**.
- **Thao tác:**
  1. Chạy nhanh `make validate-topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json` để cho hội đồng thấy cổng kiểm tra 14 định luật đồ thị (`Runtime Gatekeeper`).
  2. Bật hệ thống với cấu trúc mới:
     - **Mạng Data Center Leaf–Spine 3×3 (15 nodes, 18 links, không có nhãn `wan`):**
       ```bash
       make ryu-leaf-spine
       make backend-leaf-spine
       make scenario-leaf-spine
       ```
     - **Hoặc mạng Doanh nghiệp quy mô lớn (`59` thiết bị: 25 switch + 34 host, `84` liên kết, 4 chi nhánh + 4 tuyến WAN):**
       ```bash
       make ryu TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json
       make backend TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json
       make topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json
       ```
  3. Trên Web NOC: kéo, zoom, pan mượt trên 59 nodes / 84 links; chỉ cho hội đồng thấy Zone Layout tự động nhóm 9 vùng và backend tự khám phá đủ 4 tuyến `WAN` (`21..24`).

### Mục 4 [Điểm cộng] — Demo "Cắm nóng" Auto-Discovery thiết bị lạ (`UNASSIGNED`)
- **Mục tiêu:** Chứng minh khi có máy hoặc switch mới cắm vào mạng OpenFlow chưa khai báo trong metadata, hệ thống **tự quét ra** nhưng **không tự bịa thông số** (`capacity = 0M`).
- **Thao tác tại cửa sổ `mininet>`** (khi đang chạy `topology_metadata.json` mặc định):
  ```text
  mininet> py h_new = net.addHost('h_new', ip='10.0.5.99/24', mac='00:00:00:00:05:99', defaultRoute='via 10.0.5.1')
  mininet> py lk = net.addLink(h_new, s11, port2=5)
  mininet> py s11.attach(lk.intf2)
  mininet> py h_new.configDefault()
  mininet> h_new ping -c 2 10.0.4.11
  ```
- **Kết quả quan sát sau ~2 giây:**
  - `Topology Map` tự xuất hiện zone **`UNASSIGNED`** chứa node mới viền vàng nét đứt (`Unconfigured`) nối về `s11`, `StatusBanner` bật cảnh báo thiết bị chưa cấu hình, nhưng `ping` tới `h_web1` (`10.0.4.11`) vẫn thông suốt.

### Mục 5 [Gợi ý bổ sung để ghi điểm tuyệt đối về độ trung thực & chiều sâu kỹ thuật]
Những màn demo ngắn 15–30 giây này trả lời trước các câu hỏi phản biện "khó" nhất của hội đồng:

1. **Chứng minh "Không vẽ số ảo / Zero Fake Data" khi mất kết nối:**
   - Thử bấm `Ctrl+C` tắt tạm `make backend` (hoặc `make ryu`) khoảng 5 giây trong lúc Web NOC đang mở.
   - Hội đồng thấy ngay: `StatusBanner` báo lỗi đỏ `BACKEND_OFFLINE` / `CONTROLLER_OFFLINE`, đồ thị **đóng băng** kèm vạch đánh dấu mất kết nối, toàn bộ chỉ số chuyển sang **`N/A`** (tuyệt đối không tự sinh số giả); bật lại thì hồi phục sạch.
2. **Demo thay đổi chi phí Dynamic Scaling (`VNĐ/Mbps`) trực tiếp trong `SettingsModal`:**
   - Mở **Settings**, sửa đơn giá `WAN2` cao hơn `WAN1`, bấm lưu (gọi `SET_SCALING_COSTS`).
   - Khi mạng vượt tổng tải các WAN, hội đồng thấy hệ thống **chọn `SCALE_UP` tuyến rẻ hơn theo bảng giá mới** — chứng minh thuật toán tối ưu chi phí vận hành theo thời gian thực.
3. **Đối chứng trực tiếp tầng Kernel Linux (`tc` & `ovs-ofctl`) để chứng minh "không phải diễn trên UI":**
   - Mở 1 terminal phụ trên máy Huyền khi hệ thống vừa `STEERED` hoặc `SCALE_UP`:
     ```bash
     # Chứng minh luật FlowMod đối xứng (cookie=100) thực sự được cài xuống switch biên s12
     sudo ovs-ofctl -O OpenFlow13 dump-flows s12 | grep cookie=0x64
     # Chứng minh trần băng thông Linux kernel thực sự thay đổi khi SCALE_UP
     tc qdisc show dev s12-eth3
     ```
4. **Kiểm tra chi tiết từng Node & Link (`NodeInspectorDrawer` + `Devices & Diagnostics`):**
   - Click vào một switch bất kỳ trên `Topology Map` (ví dụ `s12` hoặc `s16`) để mở `NodeInspectorDrawer`, chỉ rõ **Peak Port Load**, danh sách liên kết lân cận cùng **RTT & Packet Loss đo từ Active Probe**, và biểu diễn tính năng **Save / Restore Layout Versions** khi sắp xếp sơ đồ NOC.
5. **Show & So sánh `Throughput` (tại Switch) vs. `Goodput` (tại Đầu cuối) bằng số liệu thật:**
   - **Cách xem `Throughput` (tổng lưu lượng L2 qua cổng Switch):**
     - *Web NOC Live:* Đường **`Actual Bandwidth (Mbps)`** trên biểu đồ `TrafficChart` và thông số `Mbps` trên từng cạnh của `Topology Map`.
     - *File CSV (`logs/experiments/<ten_phien>/telemetry.csv` khi bật `RECORD_RUN`, hoặc nút **Export CSV**):* Cột **`current_bandwidth_mbps`** (vẽ nhanh bằng `make plot-ui-csv CSV=... Y_MAX=170` hoặc `make plot-ui-compare`).
     - *Ryu REST API thô:* `curl http://127.0.0.1:8080/v1.0/telemetry/summary` (xem `port_bandwidth_map`, `port_utilization_map`, `max_bandwidth_mbps`).
   - **Cách xem `Goodput` (dữ liệu hữu ích đầu nhận tầng ứng dụng):**
     - *Log `iperf3` (`logs/experiments/<ten_phien>/iperf/*.log` khi bật `RECORD_RUN`):* Chạy lệnh `grep -E "sender|receiver" logs/experiments/<ten_phien>/iperf/*.log`, đối chiếu cột `Bitrate` ở dòng **`receiver`** (cùng `Retr` ở TCP hoặc `Lost/Total Datagrams` ở UDP).
     - *Trình duyệt Laptop 3 (Trinh):* Tốc độ `MB/s` lúc tải `test_500MB.bin` ($\times 8 \rightarrow \text{Mbps}$).
   - **Cách show & nói trước hội đồng:**
     - Mở song song biểu đồ/CSV **Throughput** và terminal chạy `grep -E "sender|receiver"` (**Goodput**). Nhấn mạnh: khi thông thoáng, Goodput đạt tối đa ~`96.4%` Throughput (trừ header L2–L4); khi nghẽn, **Throughput ở cổng switch vẫn chạm trần `50 Mbps`** (chứa toàn gói gửi lại) nhưng **Goodput ở `receiver` tụt mạnh**.
     - *Số liệu đối chứng sẵn có trong `logs/experiments/` (`seed=42`):*
       - **`case0_seed42`:** Luồng UDP `005_burst_h_traf_a_95.log` bắn `50.0 Mbps` nhưng `receiver` chỉ nhận **`29.3 Mbps`** (`41%` loss); luồng TCP nền `001_branch_a_web_workload.log` bị nghẽn tụt về `0.00 bits/sec` lúc `166s–177s` (`680 Retr`, Goodput trung bình `11.0 Mbps`).
       - **`case2_seed42` vs `case3_seed42`:** Trên cùng luồng `006_burst_h_traf_b_98.log` bắn `45.0 Mbps`, `case2_seed42` giữ được **`39.9 Mbps`** (`11%` loss) và `case3_seed42` nâng lên **`42.7 Mbps`** (loss giảm còn **`4.9%`**).

---

## PHẦN 4. LỊCH TRÌNH GỢI Ý NẾU CHỈ CÓ 5–7 PHÚT DEMO LIVE

| Thời gian | Nội dung |
|---|---|
| `0:00 – 2:00` | **Mục 1 (3 Laptop thật):** Trinh tải `test_500MB.bin` từ Như qua máy Huyền → Huyền ngắt `s12 <-> s16` chứng minh không rớt phiên, tốc độ chuyển sang `WAN1`. |
| `2:00 – 4:00` | **Mục 2 + Mục 5.3:** Chạy cao điểm `AUTO_AI_SCALE`, xem `STEERED` → `SCALE_UP` → `SCALE_DOWN`, mở `tc qdisc show` / `ovs-ofctl` chứng minh thay đổi thật dưới kernel + chỉ `SessionKpiSummary` & `Export CSV`. |
| `4:00 – 5:30` | **Mục 3 + Mục 4:** Chuyển sang `topology_metadata_large.json` (59 nodes / 84 links) chứng minh mở rộng & không hardcode; hoặc cắm nóng `h_new` vào `UNASSIGNED`. |
| `5:30 – 7:00` | **Slide tổng kết & Q&A:** Mở bảng/biểu đồ đối chứng 4 Case (`Case 0 → Case 3`) + sẵn sàng trả lời về triển khai mạng trường học (Phần 1). |
