# Metrics Đánh giá Module Điều phối Lưu lượng SDN

**Dự án:** PBL4 — SDN AI Network Orchestrator  
**Phạm vi:** Module Điều phối Lưu lượng (Traffic Orchestration Engine)  
**Tham chiếu mã nguồn:**  
- [`controller/ryu_app_strategy.py`](../controller/ryu_app_strategy.py) — Orchestration Engine (Elephant Flow Rerouting, Failover)  
- [`controller/routing/dijkstra.py`](../controller/routing/dijkstra.py) — Baseline 0: Static Dijkstra OSPF Cost  
- [`controller/routing/least_loaded.py`](../controller/routing/least_loaded.py) — Baseline 1: Least-Loaded (Min Max Utilization)  
- [`controller/routing/cost_based.py`](../controller/routing/cost_based.py) — Proposed: Cost-Based Multi-Objective $Cost(p) = \alpha U_p + \beta D_p + \gamma L_p$  

---

## 1. Tổng quan & Kiến trúc Thuật toán Điều phối

Module điều phối thực hiện **3 loại hành động** trên mạng SDN:

| Hành động | Khi nào kích hoạt | Cơ chế |
|:---|:---|:---|
| **Initial Routing** | Gói tin mới đến Controller (PacketIn) | `find_path()` → `install_path_flows()` — cài flow rule dọc tuyến đường |
| **Elephant Flow Rerouting** | Giám sát phát hiện link utilization ≥ 80% hoặc loss ≥ 5% | `_inspect_bottlenecks_and_reroute()` → `_reroute_elephant_flow()` — bẻ riêng luồng voi sang tuyến dự phòng (priority=20, idle_timeout=15s) |
| **Failover Rerouting** | Switch gửi `OFPT_PORT_STATUS` báo link DOWN | `delete_flows_for_link()` → `install_path_flows()` — xóa flow cũ, tái cài đặt toàn bộ tuyến mới |

### 3 chiến lược định tuyến so sánh trong đề tài

| Strategy | Đặc điểm | Vai trò trong đề tài |
|:---|:---|:---|
| **Dijkstra OSPF** | Cost tĩnh = 1000/BW. Không thích ứng tải. | Baseline 0 (truyền thống) |
| **Least-Loaded** | Chọn tuyến có bottleneck utilization nhỏ nhất. Chỉ xét BW. | Baseline 1 (cải tiến 1 chiều) |
| **Cost-Based** | $Cost(p) = \alpha U_p + \beta D_p + \gamma L_p$. Xét đồng thời BW + Delay + Loss. | Proposed Method |

---

## 2. Sơ đồ Thuật toán Điều phối theo Hàm Chi phí (Cost-Based Orchestration Flowchart)

Dưới đây là sơ đồ chu trình điều phối tự trị khép kín, thể hiện chi tiết các điều kiện rẽ nhánh và các bước xử lý từ lúc giám sát mạng đến khi cài đặt flow:

```mermaid
flowchart TD
    Start([Bắt đầu: Controller khởi chạy luồng giám sát]) --> PollLoop[Chu kỳ giám sát định kỳ: 2 giây]
    
    %% BƯỚC 1: GIÁM SÁT & ĐIỀU KIỆN KÍCH HOẠT
    PollLoop --> ReadStats[Đọc Port Stats & tính delta giữa 2 chu kỳ:<br/>- Băng thông BW_mbps<br/>- Tải Util = BW / Cap<br/>- Tỷ lệ mất gói Loss_rate]
    
    ReadStats --> Cond1{ĐIỀU KIỆN 1: Cảnh báo quá tải?<br/>Util ≥ 80% HOẶC Loss ≥ 5%<br/>trên liên kết u ➔ v?}
    Cond1 -- KHÔNG --> Sleep[Nghỉ 2 giây: hub.sleep] --> PollLoop
    
    %% BƯỚC 2: TRÍCH XUẤT LUỒNG VOI (ELEPHANT FLOW)
    Cond1 -- CÓ --> ReqFlows[Gửi OFPFlowStatsRequest tới Switch u]
    ReqFlows --> ParseFlows[Lọc các Flow Entries có output = out_port_nghẽn<br/>Loại trừ priority 0 và probe packets]
    
    ParseFlows --> CalcBitrate[Tính Bitrate tức thời của từng Flow:<br/>Bitrate = Δbytes * 8 / Δt]
    CalcBitrate --> Cond2{ĐIỀU KIỆN 2: Có Flow hợp lệ<br/>đang gây nghẽn không?}
    Cond2 -- KHÔNG --> Sleep
    
    Cond2 -- CÓ --> PickElephant[Sắp xếp giảm dần theo Bitrate:<br/>Trích xuất Luồng Voi lớn nhất]
    
    %% BƯỚC 3: TÍNH TOÁN TUYẾN DỰ PHÒNG COST-BASED
    PickElephant --> GenGraph[Tạo đồ thị lọc Filtered Graph:<br/>Tạm thời loại bỏ liên kết nghẽn u ➔ v]
    GenGraph --> FindCandidates[Dùng BFS tìm tập đường đi ứng viên loop-free:<br/>Hops p ≤ Shortest_Hops + max_extra_hops]
    
    FindCandidates --> Cond3{ĐIỀU KIỆN 3: Có ứng viên<br/>tránh được đoạn nghẽn?}
    Cond3 -- KHÔNG --> LogSkip[Bỏ qua: Không có đường tránh khả thi] --> Sleep
    
    Cond3 -- CÓ --> EvalPaths[Với mỗi tuyến đường ứng viên p:<br/>1. U_p = max Util_link trên tuyến p<br/>2. D_p = tổng delay ms trên tuyến p<br/>3. L_p = 1 - tích xác suất 1 - Loss_link<br/>4. Cost p = α*U_p + β*D'_p + γ*L_p]
    
    EvalPaths --> PickBestPath[Chọn tuyến p* có Cost p* nhỏ nhất<br/>Ưu tiên số hop ngắn hơn khi hòa điểm]
    
    %% BƯỚC 4: THỰC THI BẺ LUỒNG VỚI ĐIỀU KIỆN AN TOÀN
    PickBestPath --> MakeBeforeBreak[Cài đặt OFPFlowMod trên toàn bộ tuyến mới p*:<br/>- Match: 5-tuple của riêng luồng voi<br/>- Priority: 20 đè lên rule 10 mặc định<br/>- Idle_timeout: 15s tự giải phóng khi xong]
    
    MakeBeforeBreak --> KeepMice[Giữ nguyên toàn bộ Luồng Nhỏ Mice Flows<br/>chạy trên tuyến cũ theo rule priority 10]
    KeepMice --> AuditRecord[Ghi nhật ký reroute_history phục vụ audit REST API]
    AuditRecord --> Sleep
```

---

## 3. Giải thích Chi tiết các Điều kiện Ràng buộc & Đi kèm

Để thuật toán vận hành an toàn và không gây xáo trộn mạng (Routing Chaos), thuật toán ràng buộc **5 điều kiện kỹ thuật chặt chẽ**:

### Điều kiện 1: Ngưỡng kích hoạt cảnh báo nghẽn (Congestion Trigger Condition)
- **Biểu thức điều kiện:**  
  $$\text{Util}(u, \text{out\_port}) \ge U_\text{th} \ (80\%) \quad \lor \quad \text{Loss}(u, \text{out\_port}) \ge L_\text{th} \ (5\%)$$
- **Ý nghĩa kỹ thuật:**  
  - Ngưỡng $80\%$ là ranh giới an toàn tiêu chuẩn trong mạng viễn thông. Dưới $80\%$, hàng đợi FIFO của switch hoạt động ổn định. Vượt quá $80\%$, độ trễ hàng đợi (Queueing delay) bắt đầu tăng theo hàm mũ (mô hình M/M/1).
  - Kết hợp điều kiện mất gói $\ge 5\%$ nhằm phát hiện sớm các liên kết bị suy hao phần cứng hoặc lỗi cáp (degraded link) dù tải chưa đạt $80\%$.

### Điều kiện 2: Định danh và chọn lọc Luồng Voi (Elephant Flow Filter Condition)
- **Biểu thức điều kiện:**
  $$\text{Flow}^* = \arg\max_{f \in \text{Flows}(\text{out\_port})} \big( \text{Bitrate}(f), \ \text{ByteCount}(f) \big)$$
- **Điều kiện loại trừ:**
  - Bỏ qua rule `priority = 0` (Table-Miss rule).
  - Bỏ qua các rule thăm dò nội bộ Controller (Ethertype `0x07C3`).
  - Chỉ lọc các luồng có trường `instructions/actions` chỉ định cổng ra trùng với cổng đang nghẽn.
- **Ý nghĩa kỹ thuật:** Thay vì nắn toàn bộ lưu lượng (Coarse-grained), thuật toán bóc tách đúng luồng chiếm dụng băng thông áp đảo nhất để di dời, giải tỏa tức thì cho liên kết nghẽn mà không làm ảnh hưởng các luồng nhỏ khác.

### Điều kiện 3: Giới hạn độ dài tuyến ứng viên (`max_extra_hops = 1`)
- **Biểu thức điều kiện:**
  $$\text{Len}(p) \le \text{Shortest\_Len}(src, dst) + 1 \quad \land \quad \text{Loop-Free}(p)$$
- **Ý nghĩa kỹ thuật:**  
  - Khi tìm tuyến tránh đoạn nghẽn $(u, v)$, thuật toán cấm tuyệt đối việc chọn những đường vòng quá dài (ví dụ: vòng qua 4–5 switch trung gian).
  - Giới hạn $+1\text{ hop}$ đảm bảo tuyến dự phòng có độ dài tương đương tuyến chính, triệt tiêu nguy cơ bùng nổ độ trễ gói tin (Tail Latency Spike).

### Điều kiện 4: Chuẩn hóa không gian chi phí $(\alpha, \beta, \gamma)$
- **Biểu thức điều kiện:**
  $$\alpha + \beta + \gamma = 1.0 \quad (\alpha, \beta, \gamma \ge 0)$$
  Trong đó:
  - $U_p \in [0, 1]$: Mức tải nút thắt cổ chai lớn nhất trên tuyến.
  - $D'_p = \frac{\sum \text{Delay}}{D_\text{max}} \in [0, 1]$ (với $D_\text{max} = 50.0\text{ ms}$).
  - $L_p = 1 - \prod (1 - \text{Loss}) \in [0, 1]$.
- **Ý nghĩa kỹ thuật:** Đưa 3 đại lượng vật lý khác biệt (Mbps, ms, %) về cùng một miền giá trị $[0, 1]$. Cấu hình trọng số linh hoạt theo profile dịch vụ (ví dụ: Voice/Video ưu tiên $\beta \uparrow$, Bulk Data ưu tiên $\alpha \uparrow$).

### Điều kiện 5: Cơ chế chuyển tiếp an toàn không gián đoạn (Make-Before-Break & Priority Override)
- **Quy tắc cài đặt rule:**
  - Tuyến mới được cài đặt với `priority = 20` (cao hơn rule mặc định `priority = 10`).
  - Gán thời gian sống `idle_timeout = 15` giây.
- **Ý nghĩa kỹ thuật:**  
  - **Không xóa rule cũ:** Giúp luồng voi chuyển sang đường mới tức thì mà không tạo ra khoảng trống thời gian (Transient Gap).
  - **Bảo vệ luồng nhỏ (Mice Flows):** Các luồng nhỏ vẫn tiếp tục chạy bình thường trên tuyến cũ theo rule `priority = 10`.
  - **Tự động thu hồi (Auto-Revert):** Khi luồng voi kết thúc (sau 15s không có gói), switch tự hủy rule 20 để giải phóng bộ nhớ TCAM.

---

## 4. Chốt Metrics Đánh giá Cốt lõi của Module Điều phối

> [!NOTE]
> Đã tinh giản các metric tổng hợp mang tính chất quy ước hợp đồng dịch vụ (như **SLA Violation Rate**), tập trung vào **5 metrics kỹ thuật mạng trực tiếp và khách quan nhất**.

---

### Metric 1: Goodput (Thông lượng hữu ích tầng ứng dụng)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Goodput (Application-level Useful Throughput) |
| **Định nghĩa** | Lượng dữ liệu hữu ích được truyền thành công đến ứng dụng đích trong một đơn vị thời gian, **không tính** overhead đóng gói (Ethernet/IP/TCP Header), gói tin điều khiển, retransmission và gói bị drop. |
| **Công thức** | $\text{Goodput} = \dfrac{\text{Bytes nhận thành công tại Application layer}}{\text{Thời gian truyền}}$ |
| **Phương pháp đo** | iPerf3 chế độ TCP (`-c <dst> -t 60 -J`): trường `sum_received.bits_per_second` trong JSON output chính là Goodput. Đo đồng thời trên nhiều cặp host dưới các kịch bản tải khác nhau. |
| **Đơn vị** | Mbps |
| **Giải thích** | Khác với Throughput đo thô ở cổng Switch (bao gồm cả header và gói phát lại), Goodput đo dữ liệu thực sự đến đích. Nếu điều phối reroute hiệu quả (tránh được điểm nghẽn, giảm retransmission), Goodput toàn mạng sẽ tăng rõ rệt. |
| **Khía cạnh đánh giá** | **Hiệu quả điều phối tổng thể (Overall Performance)** |
| **Khi kết quả xấu** | Throughput cổng cao nhưng Goodput thấp $\to$ Băng thông bị lãng phí do TCP retransmit nhiều $\to$ Điều phối nắn luồng qua tuyến không ổn định. |

---

### Metric 2: Latency P95 / P99 (Độ trễ phân vị cao)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | End-to-End Latency Percentiles (P95, P99) |
| **Định nghĩa** | Độ trễ RTT tại phân vị 95% và 99% trong tập hợp các gói tin được đo — tức 95% (hoặc 99%) số gói tin có độ trễ **thấp hơn hoặc bằng** giá trị này. |
| **Phương pháp đo** | `ping -c 1000 <dst>` $\to$ thu thập 1000 mẫu RTT $\to$ sắp xếp tăng dần $\to$ lấy giá trị tại vị trí thứ 950 (P95) và 990 (P99). |
| **Đơn vị** | ms |
| **Tại sao dùng P95/P99 thay vì trung bình?** | Độ trễ trung bình thường bị làm mờ bởi 90% gói tin bình thường. P95 và P99 phản ánh **Tail Latency** — những gói tin bị ảnh hưởng nặng nề nhất khi xảy ra nghẽn hàng đợi hoặc chuyển hướng đường truyền (micro-burst). |
| **Giải thích** | Khi reroute, có 2 mặt đối lập: (1) Tích cực: giải phóng hàng đợi ở link nghẽn cũ; (2) Tiêu cực: tuyến mới có thể nhiều hop hơn. P95/P99 cho thấy "trường hợp xấu nhất" mà thuật toán điều phối gây ra cho luồng lưu lượng. |
| **Khía cạnh đánh giá** | **Tác động phụ về mặt thời gian trễ (Tail Latency Overhead)** |
| **Khi kết quả xấu** | P99 tăng vọt sau khi reroute $\to$ Tuyến thay thế có số hop quá lớn $\to$ Cần siết chặt `max_extra_hops` hoặc tăng trọng số $\beta$ (Delay weight) trong Cost-Based. |

---

### Metric 3: Packet Loss Rate (Tỷ lệ rớt gói)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Packet Loss Rate |
| **Định nghĩa** | Tỷ lệ phần trăm gói tin bị mất trong quá trình truyền dẫn và chuyển đổi tuyến đường. |
| **Công thức** | $\text{Packet Loss (\%)} = \dfrac{\text{Packets Sent} - \text{Packets Received}}{\text{Packets Sent}} \times 100$ |
| **Phương pháp đo** | (1) iPerf3 UDP (`-u -b 45M`): đọc trực tiếp `lost_percent`. (2) `ping -c 1000`: đọc `packet loss %`. (3) Đối chiếu với `tx_dropped / tx_packets` từ OpenFlow Port Stats. |
| **Đơn vị** | % |
| **Giải thích** | Packet loss kiểm tra xem quá trình nắn luồng có làm rơi rụng gói tin hay không (do khoảng trống đồng bộ giữa các switch hoặc do tuyến dự phòng bị đầy hàng đợi). Trong thuật toán của đề tài, nhờ cơ chế **Make-Before-Break (cài rule priority=20 trước khi dòng lưu lượng chuyển hướng)**, packet loss khi reroute được giữ ở mức tối thiểu. |
| **Khía cạnh đánh giá** | **Độ tin cậy chuyển giao (Disruption Cost / Transition Reliability)** |
| **Khi kết quả xấu** | Loss $> 1\%$ trong lúc bẻ luồng $\to$ Tuyến dự phòng bị quá tải hoặc cần điều chỉnh `idle_timeout`. |

---

### Metric 4: Congestion Duration (Thời gian duy trì trạng thái nghẽn)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Congestion Duration |
| **Định nghĩa** | Tổng khoảng thời gian mà một liên kết vật lý duy trì trạng thái quá tải (Utilization $\ge 80\%$). |
| **Công thức** | $T_\text{congestion} = \sum_{i} \left(t_\text{end\_congestion}^{(i)} - t_\text{start\_congestion}^{(i)}\right)$ |
| **Phương pháp đo** | Ghi nhận chuỗi thời gian Utilization của từng cổng (chu kỳ 2 giây). Tính tổng thời gian mà đồ thị tải nằm ở hoặc vượt qua ngưỡng $80\%$. |
| **Đơn vị** | Giây (s) |
| **Giải thích** | Đây là thước đo trực tiếp **mục tiêu chính của điều phối**: Giải tỏa điểm nghẽn. Thuật toán điều phối tốt phải nhanh chóng kéo liên kết nghẽn về mức an toàn ($< 80\%$) bằng cách bẻ luồng voi đi nơi khác, rút ngắn $T_\text{congestion}$ về mức thấp nhất so với định tuyến tĩnh Dijkstra. |
| **Khía cạnh đánh giá** | **Khả năng giải tỏa quá tải (Congestion Mitigation Speed)** |
| **Khi kết quả xấu** | $T_\text{congestion}$ kéo dài $\to$ Bẻ luồng không giải phóng đủ tải, hoặc luồng voi chọn nhầm tuyến dự phòng cũng đang nghẽn. |

---

### Metric 5: Reroute Count & Route Flapping (Số lần chuyển hướng & Độ ổn định)

| Thuộc tính | Nội dung |
|:---|:---|
| **Tên** | Reroute Count / Route Flapping Frequency |
| **Định nghĩa** | Số lần hệ thống thực hiện chuyển đổi luồng dữ liệu sang tuyến khác trong suốt kịch bản thử nghiệm. |
| **Nguồn dữ liệu** | Đọc danh sách `reroute_history` từ Controller qua REST API `/v1.0/orchestration/reroutes`. |
| **Đơn vị** | Lần / kịch bản thử nghiệm |
| **Giải thích** | Đánh giá **độ ổn định của bộ điều phối**.  
- **Quá nhiều (Flapping):** Hệ thống nhảy qua nhảy lại liên tục giữa các tuyến $\to$ Gây mất ổn định, tăng jitter và tốn tài nguyên Control Plane.  
- **Vừa đủ:** Chỉ reroute khi có nghẽn thật sự và giữ nguyên khi mạng đang cân bằng. |
| **Khía cạnh đánh giá** | **Độ ổn định điều phối (Routing Stability & Control Overhead)** |
| **Khi kết quả xấu** | Số lần reroute tăng cao bất thường $\to$ Cần thêm khoảng trễ Hysteresis giữa ngưỡng kích hoạt (80%) và ngưỡng khôi phục (60%). |

---

## 5. Ma trận tổng hợp: 5 Metrics cốt lõi của Module Điều phối

| # | Metric | Khía cạnh đánh giá | Câu hỏi trả lời |
|:---:|:---|:---|:---|
| **1** | **Goodput** | Hiệu quả truyền dẫn | *Lưu lượng hữu ích đến đích thực tế có tăng lên không?* |
| **2** | **Latency P95/P99** | Tác động phụ tốc độ | *Reroute có làm trễ phân vị cao (tail latency) xấu đi không?* |
| **3** | **Packet Loss** | Tác động phụ độ tin cậy | *Chuyển tuyến có làm rơi rớt gói tin giữa chừng không?* |
| **4** | **Congestion Duration** | Khả năng giải tỏa tải | *Mạng có nhanh chóng thoát khỏi trạng thái nghẽn không?* |
| **5** | **Reroute Count** | Độ ổn định hệ thống | *Hệ thống có bị dao động con lắc (flapping) không?* |

---

## 6. Bảng so sánh kỳ vọng giữa 3 Chiến lược Định tuyến

| Metric | Baseline 0: Static Dijkstra | Baseline 1: Least-Loaded | Proposed: Cost-Based Multi-Objective |
|:---|:---:|:---:|:---:|
| **1. Goodput** | Thấp nhất *(nghẽn dồn cục bộ)* | Khá *(tránh được nút thắt)* | **Cao nhất** *(tối ưu tổng thể)* |
| **2. Latency P99** | Thấp khi rảnh, cực cao khi nghẽn | Trung bình *(có thể chọn đường xa)* | **Cân bằng & Ổn định** *(có xét delay trọng số $\beta$)* |
| **3. Packet Loss** | Cao khi nghẽn $(\ge 5\%)$ | Thấp $(< 1\%)$ | **Thấp nhất** *(xét cả $L_p$ trong hàm Cost)* |
| **4. Congestion Duration** | Dài nhất *(không tự giải tỏa)* | Ngắn | **Ngắn nhất** *(bẻ đúng luồng voi)* |
| **5. Reroute Count** | 0 *(tĩnh 100%)* | Có thể dao động | **Tối ưu** *(chỉ bẻ luồng voi, không flapping)* |

---

> **Kết luận:**  
> Module điều phối lưu lượng kết hợp hài hòa giữa **giám sát thời gian thực**, **lọc luồng voi thông minh**, và **hàm chi phí đa mục tiêu Cost-Based**. Nhờ các điều kiện ràng buộc chặt chẽ (ngưỡng 80%, max extra hops = 1, Make-Before-Break), hệ thống đảm bảo dập tắt nghẽn nhanh chóng mà không gây xáo trộn hay rớt gói trên mạng.
