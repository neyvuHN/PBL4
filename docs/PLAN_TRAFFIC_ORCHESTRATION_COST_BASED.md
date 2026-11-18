# Kế hoạch Thực hiện: Thuật toán Điều phối Lưu lượng (Traffic Orchestration) & Bẻ Luồng Thông Minh

> **Tài liệu tham chiếu:** Mục 3.2 Đề cương Dự án PBL4 & Hiến chương [`.specify/memory/constitution.md`](../.specify/memory/constitution.md)  
> **Nguyên tắc cốt lõi (Principle VIII):** Tuyệt đối không hardcode link/switch, không nuốt ngoại lệ (no silent fallbacks), không sinh metric giả (no mock data). Toàn bộ tham số và topo được nạp tự động từ `topology_metadata.json` và telemetry OpenFlow thực tế.

---

## 1. Mục tiêu và Kiến trúc Tổng quan

Thực hiện toàn diện thuật toán Điều phối lưu lượng (Traffic Orchestration) trên nền tảng **Strategy Pattern** đã xây dựng:
1. **Hàm Chi phí Tuyến đường Thực tế (Cost-based Dynamic Routing):**
   $$Cost(p) = \alpha U_p + \beta D_p + \gamma L_p$$
   - $U_p$: Mức sử dụng băng thông chuẩn hóa ($U_p = \max_{(u,v) \in p} \frac{\text{BW}_{(u,v)}}{\text{Cap}_{(u,v)}}$, hoặc tổng mức tải nút thắt).
   - $D_p$: Độ trễ tích lũy toàn tuyến ($D_p = \sum_{(u,v) \in p} \text{Delay}_{(u,v)}$ theo ms chuẩn hóa).
   - $L_p$: Tỷ lệ mất gói trên tuyến ($L_p = 1 - \prod_{(u,v) \in p} (1 - \text{Loss}_{(u,v)})$ từ Port Stats `tx_dropped/rx_dropped`).
   - $\alpha, \beta, \gamma$: Hệ số trọng số chuẩn hóa ($\alpha + \beta + \gamma = 1.0$), cấu hình linh hoạt theo profile dịch vụ (QoS Profile: Video/Voice nhạy độ trễ $\beta \uparrow$, Bulk Data nhạy băng thông $\alpha \uparrow$).

2. **Cơ chế Bẻ Luồng Thông Minh (Intelligent Selective Flow Rerouting):**
   - **Phát hiện ngưỡng nghẽn:** Định kỳ giám sát các liên kết; khi liên kết $(u,v)$ vượt ngưỡng an toàn $U_{th}$ (mặc định $80\%$ capacity) hoặc $L_{(u,v)} > L_{th}$:
   - **Chọn luồng voi (Elephant Flow Extraction):** Truy vấn `OFPFlowStatsRequest` trên switch nghẽn, tính toán byte-rate/packet-rate của từng luồng. Chọn luồng có bitrate lớn nhất (Elephant flow) đang chạy qua liên kết nghẽn.
   - **Chuyển hướng chọn lọc (Targeted Rerouting):**
     - Giữ nguyên các luồng nhỏ (Mice flows) để bảo tồn tính ổn định, không gây xáo trộn và jitter toàn mạng.
     - Tính toán tuyến dự phòng có $Cost(p)$ thấp nhất cho riêng luồng voi đó.
     - Cài đặt Flow Mod mới với priority cao hơn (`priority=20` so với `priority=10` mặc định) trên toàn tuyến mới, đồng thời gửi Flow Mod sửa/xóa rule cũ để chuyển tiếp liền mạch (Seamless Handover).

---

## 2. Sơ đồ Thuật toán Điều phối theo Hàm Chi phí (Cost-Based Orchestration Flowchart)

```mermaid
flowchart TD
    Start([Bắt đầu: Controller khởi chạy luồng giám sát định kỳ]) --> PollLoop[Chu kỳ giám sát định kỳ: 2 giây]
    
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

## 3. Giải thích Chi tiết các Điều kiện Ràng buộc Đi kèm (Constraint Specifications)

Để thuật toán vận hành an toàn và không gây dao động hay xáo trộn mạng, hệ thống áp đặt **5 điều kiện kỹ thuật chặt chẽ**:

### Điều kiện 1: Ngưỡng kích hoạt cảnh báo nghẽn (Congestion Trigger Threshold)
- **Biểu thức:**  
  $$\text{Util}(u, \text{out\_port}) \ge U_\text{th} \ (80\%) \quad \lor \quad \text{Loss}(u, \text{out\_port}) \ge L_\text{th} \ (5\%)$$
- **Ý nghĩa kỹ thuật:**  
  - Ngưỡng $80\%$ là ranh giới an toàn tiêu chuẩn trong mạng viễn thông. Dưới $80\%$, hàng đợi FIFO của switch hoạt động ổn định. Vượt quá $80\%$, độ trễ hàng đợi (Queueing delay) bắt đầu tăng theo hàm mũ (mô hình M/M/1).
  - Kết hợp điều kiện mất gói $\ge 5\%$ nhằm phát hiện sớm các liên kết bị suy hao phần cứng hoặc lỗi cáp (degraded link) dù tải chưa chạm mốc $80\%$.

### Điều kiện 2: Định danh và chọn lọc Luồng Voi (Elephant Flow Filter Condition)
- **Biểu thức:**
  $$\text{Flow}^* = \arg\max_{f \in \text{Flows}(\text{out\_port})} \big( \text{Bitrate}(f), \ \text{ByteCount}(f) \big)$$
- **Điều kiện loại trừ:**
  - Bỏ qua rule `priority = 0` (Table-Miss rule).
  - Bỏ qua các rule thăm dò nội bộ Controller (Ethertype `0x07C3`).
  - Chỉ lọc các luồng có trường `instructions/actions` chỉ định cổng ra trùng với cổng đang nghẽn.
- **Ý nghĩa kỹ thuật:** Thay vì nắn toàn bộ lưu lượng (Coarse-grained), thuật toán bóc tách đúng luồng chiếm dụng băng thông áp đảo nhất để di dời, giải tỏa tức thì cho liên kết nghẽn mà không làm ảnh hưởng các luồng nhỏ khác.

### Điều kiện 3: Giới hạn độ dài tuyến ứng viên (`max_extra_hops = 1`)
- **Biểu thức:**
  $$\text{Len}(p) \le \text{Shortest\_Len}(src, dst) + 1 \quad \land \quad \text{Loop-Free}(p)$$
- **Ý nghĩa kỹ thuật:**  
  - Khi tìm tuyến tránh đoạn nghẽn $(u, v)$, thuật toán cấm tuyệt đối việc chọn những đường vòng quá dài (ví dụ: vòng qua 4–5 switch trung gian).
  - Giới hạn $+1\text{ hop}$ đảm bảo tuyến dự phòng có độ dài tương đương tuyến chính, triệt tiêu nguy cơ bùng nổ độ trễ gói tin (Tail Latency Spike).

### Điều kiện 4: Chuẩn hóa không gian chi phí $(\alpha, \beta, \gamma)$
- **Biểu thức:**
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

3. **Khung Đối chứng Ba Thuật toán (Tri-Algorithm Comparative Benchmark):**
   - **Baseline 0:** Định tuyến tĩnh theo OSPF Cost chuẩn ($Cost = \frac{\text{Ref\_BW}}{\text{Link\_BW}}$), không bẻ tuyến khi nghẽn.
   - **Baseline 1:** Cân bằng tải động cơ bản (Least-Loaded / Least Bottleneck First).
   - **Proposed Method (Cost-based Smart Orchestrator):** Định tuyến theo hàm chi phí đa mục tiêu $Cost(p)$ kết hợp bẻ luồng thông minh chọn lọc luồng voi.

---

## 4. Chi tiết Kế hoạch Thực hiện (Task Breakdown)

### Giai đoạn 1: Hiện thực hóa Strategy Định tuyến theo Hàm Chi phí
- [ ] **Tạo file `controller/routing/cost_based.py`:**
  - Kế thừa `BaseRoutingStrategy` từ `controller/routing/base.py`.
  - Triển khai thuật toán tìm đường tối ưu theo hàm chi phí đa mục tiêu $Cost(p) = \alpha U_p + \beta D_p + \gamma L_p$.
  - Tích hợp telemetry thời gian thực:
    - Băng thông $U_p$: Trích xuất từ `context.port_bandwidth_map` và `context.link_capacities`.
    - Độ trễ $D_p$: Đọc từ link delay metadata (và RTT active probing nếu có).
    - Mất gói $L_p$: Tính từ chênh lệch `rx_dropped`, `tx_dropped` trên `context.port_stats`.
  - Cập nhật `controller/routing/__init__.py` để expose `CostBasedRoutingStrategy`.

### Giai đoạn 2: Hiện thực hóa Cơ chế Bẻ Luồng Thông Minh (Selective Flow Rerouting)
- [ ] **Mở rộng `controller/ryu_app_strategy.py`:**
  - Bổ sung luồng kiểm tra định kỳ (Periodic Bottleneck Inspector / Congestion Handler):
    - Quét toàn bộ 27 liên kết mạng.
    - Nhận diện liên kết vượt ngưỡng an toàn ($Utilization \ge 80\%$).
  - **Hàm `identify_elephant_flow(dpid, port)`:**
    - Gửi OpenFlow Flow Stats Request tới switch đầu vào của liên kết nghẽn.
    - Tìm luồng có lưu lượng byte tăng nhanh nhất trong khoảng chu kỳ giám sát $\Delta t$.
  - **Hàm `reroute_single_flow(flow_match, current_path, new_path)`:**
    - Tính toán đường đi mới có $Cost(p)$ thấp nhất mà **không đi qua liên kết nghẽn hiện tại**.
    - Cài đặt Flow Entry mới (ưu tiên cao hơn) dọc theo tuyến mới.
    - Ghi log sự kiện bẻ luồng chi tiết (Luồng nào, IP nguồn, IP đích, Tuyến cũ $\to$ Tuyến mới, Giảm tải liên kết bao nhiêu %).

### Giai đoạn 3: Tích hợp vào API Backend & Bảng điều khiển Web
- [ ] **Mở rộng REST Endpoint & System State trong `backend_ai/api/routes.py`:**
  - Thêm endpoint `POST /api/v1/routing/strategy` cho phép chuyển đổi tức thì giữa 3 thuật toán:
    1. `static_dijkstra` (Baseline 0)
    2. `least_loaded` (Baseline 1)
    3. `cost_based_orchestration` (Thuật toán đề xuất)
  - Cung cấp telemetry trạng thái các lần bẻ luồng (Reroute Events History) cho Frontend Web UI.

### Giai đoạn 4: Bộ Kiểm thử Tự động & Benchmark Đối chứng
- [ ] **Unit Tests:**
  - Tạo `tests/test_cost_based_routing.py`: Kiểm thử tính toán hàm $Cost(p)$ trong các điều kiện băng thông, độ trễ, và tỷ lệ mất gói khác nhau.
  - Tạo `tests/test_selective_rerouting.py`: Kiểm thử logic bẻ riêng luồng voi khi nghẽn mạng, xác nhận các luồng nhỏ giữ nguyên tuyến.
- [ ] **Kịch bản Thử nghiệm Đối chứng 3 Thuật toán (Benchmark Script):**
  - Cập nhật `tests/run_baseline_comparison_benchmark.py` để chạy cùng lúc 3 thuật toán trên Kịch bản Nghẽn biến động (Surge + Elephant vs Mice flows).
  - Thu thập các chỉ số so sánh:
    1. **Thông lượng trung bình (Throughput - Mbps)**
    2. **Độ trễ gói tin (RTT Latency - ms)**
    3. **Tỷ lệ rớt gói (Packet Loss - %)**
    4. **Độ xáo trộn luồng (Network Jitter & Flow Reroute Overhead)**
  - Xuất báo cáo nghiệm thu tự động tại `docs/BENCHMARK_TRI_ALGORITHM_REPORT.md` và `docs/benchmark_tri_algorithm_results.json`.

---

## 5. Kế hoạch Kiểm tra & Nghiệm thu (Verification & Acceptance Criteria)

| Tiêu chí | Điều kiện nghiệm thu | Phương pháp kiểm tra |
| :--- | :--- | :--- |
| **Tính toán $Cost(p)$** | Tuyến được chọn luôn có giá trị $\alpha U + \beta D + \gamma L$ nhỏ nhất | Unit test so sánh với ma trận chi phí giải tích |
| **Bẻ luồng chọn lọc** | Chỉ luồng voi bị bẻ tuyến; các luồng chuột giữ nguyên tuyến cũ | Bắn đồng thời 1 Elephant flow (40 Mbps) và 3 Mice flows (5 Mbps); kiểm tra flow table |
| **Giảm nghẽn WAN** | Mức sử dụng liên kết nghẽn giảm từ $>80\%$ về mức an toàn $<60\%$ | Đo đạc OpenFlow Port Stats trước và sau bẻ tuyến |
| **Tri-Algorithm Benchmark** | Proposed Method giảm Packet Loss và Latency so với Baseline 0 và Baseline 1 | Benchmark script tự động xuất file JSON đối chiếu |
| **Tuân thủ Hiến chương** | 100% không hardcode DPID/port, không mock data | Quét mã nguồn và kiểm tra logs hệ thống |
