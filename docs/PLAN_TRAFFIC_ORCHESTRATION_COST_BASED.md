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

3. **Khung Đối chứng Ba Thuật toán (Tri-Algorithm Comparative Benchmark):**
   - **Baseline 0:** Định tuyến tĩnh theo OSPF Cost chuẩn ($Cost = \frac{\text{Ref\_BW}}{\text{Link\_BW}}$), không bẻ tuyến khi nghẽn.
   - **Baseline 1:** Cân bằng tải động cơ bản (Least-Loaded / Least Bottleneck First).
   - **Proposed Method (Cost-based Smart Orchestrator):** Định tuyến theo hàm chi phí đa mục tiêu $Cost(p)$ kết hợp bẻ luồng thông minh chọn lọc luồng voi.

---

## 2. Chi tiết Kế hoạch Thực hiện (Task Breakdown)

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

## 3. Kế hoạch Kiểm tra & Nghiệm thu (Verification & Acceptance Criteria)

| Tiêu chí | Điều kiện nghiệm thu | Phương pháp kiểm tra |
| :--- | :--- | :--- |
| **Tính toán $Cost(p)$** | Tuyến được chọn luôn có giá trị $\alpha U + \beta D + \gamma L$ nhỏ nhất | Unit test so sánh với ma trận chi phí giải tích |
| **Bẻ luồng chọn lọc** | Chỉ luồng voi bị bẻ tuyến; các luồng chuột giữ nguyên tuyến cũ | Bắn đồng thời 1 Elephant flow (40 Mbps) và 3 Mice flows (5 Mbps); kiểm tra flow table |
| **Giảm nghẽn WAN** | Mức sử dụng liên kết nghẽn giảm từ $>80\%$ về mức an toàn $<60\%$ | Đo đạc OpenFlow Port Stats trước và sau bẻ tuyến |
| **Tri-Algorithm Benchmark** | Proposed Method giảm Packet Loss và Latency so với Baseline 0 và Baseline 1 | Benchmark script tự động xuất file JSON đối chiếu |
| **Tuân thủ Hiến chương** | 100% không hardcode DPID/port, không mock data | Quét mã nguồn và kiểm tra logs hệ thống |
