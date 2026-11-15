# KẾ HOẠCH TRIỂN KHAI THUẬT TOÁN ĐỐI CHỨNG
## BASELINE 1: ĐỊNH TUYẾN ĐỘNG THEO TẢI THẤP NHẤT (LEAST-LOADED DYNAMIC ROUTING)

**Đối tượng triển khai:** Thuật toán đối chứng số 1 (**Baseline 1**): Cân bằng tải động theo đường tải thấp nhất (Least-Loaded Dynamic Routing / Least Bottleneck First).  
**Nhánh Git làm việc (Active Branch):** `feat/baseline1-ecmp-leastloaded`  
**Cập nhật quy chuẩn:** Tuân thủ 100% Hiến pháp dự án [`.specify/memory/constitution.md`](../.specify/memory/constitution.md), đặc biệt **Nguyên tắc VIII (Tuyệt đối không Hardcode, không Silent Fallback, không Mock Data)**.  
**Thời gian hoàn thiện:** 15/11/2026  

---

## 1. PHÂN TÍCH BẢN CHẤT KỸ THUẬT VÀ LÝ DO LOẠI BỎ ECMP

### 1.1. Vị trí của Baseline 1 trong cây phân cấp nghiên cứu
Trong nghiên cứu Traffic Engineering và SDN Resource Orchestration, hệ thống được đánh giá qua 3 nấc thang tiến hóa:

1. **Baseline 0 (Tĩnh truyền thống - Static Dijkstra / OSPF FIFO):**
   * Định tuyến cố định dựa trên trọng số tĩnh (Cost = 100 / Capacity).
   * 100% lưu lượng bị ép vào đường chính (WAN2 50M). Tuyệt đối không phản ứng hay bẻ luồng khi nghẽn mạng xảy ra.
2. **Baseline 1 (Cân bằng tải phản ứng động - Least-Loaded Dynamic Routing):**
   * Thuật toán kinh điển phản ứng theo trạng thái tải thực tế của mạng (Reactive Traffic Engineering / LBM).
   * Đo đạc thông lượng tức thời (Throughput) trên các cổng vật lý qua OpenFlow Port Statistics.
   * Khi thiết lập luồng mới, tự động đánh giá các tuyến đường ứng viên (Candidate Paths) và chọn tuyến có **mức tải thắt cổ chai thấp nhất (Lowest Bottleneck Utilization)** hoặc **dung lượng khả dụng lớn nhất (Maximum Residual Bandwidth)**.
   * Không sử dụng mô hình học máy hay dự đoán tương lai (Pure Heuristic, không Predictive AI).
3. **Giải pháp đề xuất (Chủ động dự báo - Adaptive MARL AI Orchestrator):**
   * Dự báo lưu lượng tương lai ($T+5s$) bằng Deep Learning (LSTM/GRU/Transformer).
   * Điều phối chủ động (Proactive Steering) kết hợp nhận diện mức độ ưu tiên QoS 4 lớp, tối ưu đa mục tiêu (RTT, Packet Loss, Throughput, SLA).

```
   [Baseline 0]                     [Baseline 1]                    [Proposed Solution]
   Dijkstra tĩnh               Least-Loaded Routing               Adaptive MARL (DQN/PPO/MARL)
  (1 đường duy nhất)           (Cân bằng tải động)                (Dự đoán chủ động + QoS)
         │                              │                                      │
         ▼                              ▼                                      ▼
• Chỉ ép vào WAN2              • Đánh giá tải thực tế WAN1/2/3        • Dự báo lưu lượng T+5s
• Bỏ phí WAN1, WAN3            • Chọn tuyến ít tải nhất               • Nhận diện 4 lớp QoS
• Không cân bằng               • Phản ứng sau khi đo Port Stats       • Tối ưu trễ & mất gói toàn diện
```

---

### 1.2. Lý do loại bỏ hoàn toàn cơ chế băm ECMP (Equal-Cost Multi-Path)
Phiên bản sơ khai dự kiến kết hợp cả ECMP Hashing và Least-Loaded. Tuy nhiên, qua phân tích chuyên sâu theo Hiến pháp SDN và thực tế topology mạng, **cơ chế ECMP bắt buộc phải bị loại bỏ** vì các lý do sau:

1. **Không tương thích với Topology không đồng nhất (Asymmetric WAN Capacities):**
   * Trong topology `topo_v1.py` và `topology_metadata.json`, 3 tuyến WAN có băng thông chênh lệch lớn:
     * WAN1: 20 Mbps (delay 20ms)
     * WAN2: 50 Mbps (delay 10ms)
     * WAN3: 10 Mbps (delay 30ms)
   * ECMP thuần túy băm luồng dựa trên 5-tuple: $\text{Hash} \pmod N$. Cơ chế này chia đều số lượng luồng (1:1:1) mà hoàn toàn không quan tâm đến dung lượng link.
   * Hậu quả: Đường 10 Mbps phải gánh lượng luồng ngang ngửa đường 50 Mbps $\implies$ Gây nghẽn nhân tạo tức thì trên WAN3 trong khi WAN2 vẫn còn thừa dung lượng.
2. **Hiện tượng Elephant Flow trong ECMP:**
   * Khi 2 luồng lưu lượng lớn (ví dụ backup dữ liệu hoặc video stream 15-20 Mbps) vô tình rơi vào cùng một giá trị băm hash, ECMP sẽ dồn cả hai vào cùng một đường dẫn hẹp, dẫn đến rớt gói nghiêm trọng.
3. **Đảm bảo tính trong sáng của phương pháp đối chứng (Scientific Benchmark Rigor):**
   * Baseline 1 đại diện chuẩn xác cho lớp thuật toán **Least-Loaded Routing (LLR / LBM)** – tiêu chuẩn vàng của cân bằng tải động phản ứng (Reactive Dynamic Routing) trong mạng SDN.

---

### 1.3. Nguyên lý toán học của Least-Loaded Dynamic Routing

Cho đồ thị mạng $G = (V, E)$, với tập các switch $V$ và tập các liên kết có hướng $E$.
Mỗi liên kết $e = (u, v) \in E$ có:
* Dung lượng thiết kế (Capacity): $C(e)$ (Mbps), trích xuất từ `topology_metadata.json`.
* Thông lượng tải thực tế đo được tại thời điểm $t$: $B_t(e)$ (Mbps), thu thập từ OpenFlow Port Stats.
* Tỷ lệ sử dụng (Link Utilization):
  $$\text{Util}_t(e) = \frac{B_t(e)}{C(e)}$$
* Băng thông khả dụng còn trống (Residual Bandwidth):
  $$\text{ResBW}_t(e) = \max\left(0, \, C(e) - B_t(e)\right)$$

Với cặp switch nguồn - đích $(s, d)$, gọi $\mathcal{P}_{s,d}$ là tập hợp các đường đi ứng viên không lặp chu trình (Candidate Loop-free Paths) có độ dài hop tối ưu (trong phạm vi $h_{\min} + 1$).
Với mỗi đường đi $P \in \mathcal{P}_{s,d}$, nút thắt cổ chai của tuyến được xác định bởi:
* Mức độ sử dụng lớn nhất trên tuyến (Bottleneck Utilization):
  $$\text{Util}_{\text{bottleneck}}(P) = \max_{e \in P} \text{Util}_t(e)$$
* Dung lượng khả dụng nhỏ nhất trên tuyến (Path Residual Bandwidth):
  $$\text{ResBW}_{\text{bottleneck}}(P) = \min_{e \in P} \text{ResBW}_t(e)$$

**Quy tắc chọn đường Least-Loaded (Path Selection Policy):**
Tuyến đường tối ưu $P^*$ được lựa chọn theo thứ tự ưu tiên đa cấp:
$$P^* = \arg\min_{P \in \mathcal{P}_{s,d}} \left( \text{Util}_{\text{bottleneck}}(P), \, -\text{ResBW}_{\text{bottleneck}}(P), \, \text{Cost}_{\text{base}}(P) \right)$$
1. **Tiêu chí 1 (Chính):** Chọn đường có $\text{Util}_{\text{bottleneck}}$ nhỏ nhất.
2. **Tiêu chí 2 (Phá vỡ thế hòa khi cùng tải, ví dụ khi mạng rảnh 0% tải):** Chọn đường có dung lượng còn trống $\text{ResBW}_{\text{bottleneck}}$ lớn nhất (ưu tiên WAN2 50M hơn WAN1 20M và WAN3 10M).
3. **Tiêu chí 3 (Khi dung lượng bằng nhau):** Chọn đường có chi phí OSPF tĩnh $\text{Cost}_{\text{base}}$ nhỏ nhất.

---

## 2. ĐỐI SOÁT VÀ TUÂN THỦ HIẾN PHÁP DỰ ÁN (CONSTITUTION COMPLIANCE)

| Điều khoản Hiến pháp | Yêu cầu bắt buộc | Giải pháp thiết kế cho Baseline 1 |
| :--- | :--- | :--- |
| **Principle I: Tách biệt Kịch bản & Định tuyến** | Không hardcode đường đi của switch trong scenario traffic generator. | Controller tự động khám phá và tính toán đường Least-Loaded động dựa trên Packet-In và Port Stats. |
| **Principle II: Trung thực với Topology** | Kiểm tra link, port, capacity khớp 100% với `topo_v1.py` và `topology_metadata.json`. | Nạp trực tiếp link profiles và devices từ file JSON metadata; tự động phân loại zone `WAN`, không suy diễn. |
| **Principle III: Trọng tâm Điều phối SDN** | Tập trung giám sát lưu lượng và điều phối tài nguyên; không đưa kịch bản tấn công mạng vào. | Baseline 1 tập trung tối ưu phân phối tải qua 3 đường WAN khi có đột biến lưu lượng (Surge). |
| **Principle IV: Kiểm soát Ngẫu nhiên & Tái lập** | Thuật toán có tính tất định hoặc seed kiểm soát được. | Quy tắc so sánh Least-Loaded có thứ tự ưu tiên rõ ràng (Util $\to$ ResBW $\to$ Base Cost $\to$ Hops) đảm bảo tính tất định. |
| **Principle V: Đồng bộ Thời gian & Timeout** | Chu kỳ lấy mẫu và Flow timeout (`idle_timeout=60s`, `hard_timeout=120s`). | Cài đặt Flow Rules với `idle_timeout=60`, `hard_timeout=120`. Polling chu kỳ Port Stats 1.0 giây/lần. |
| **Principle VI: Đo thắt cổ chai đúng tầm vực** | Đo đạc đúng link capacity thay vì so sánh global. | Đo lường tỷ lệ tải theo đúng capacity của từng liên kết con trên đường truyền. |
| **Principle VII: Vòng đời sạch & Đo lường định lượng** | Thu dọn sạch tiến trình, xuất các chỉ số định lượng: Reaction Time, Flapping, Packet Loss, RTT. | Baseline 1 ghi nhận nhật ký chuyển luồng và cung cấp API trạng thái phục vụ xuất số liệu so sánh. |
| **Principle VIII: Cấm Hardcode, Silent Fallback, Mock** | Tuyệt đối cấm hardcode DPID/port/capacity, cấm fake telemetry, cấm nuốt lỗi `except: pass`. | Tự động đọc toàn bộ metadata, đo Port Stats thực tế qua OpenFlow, fail-fast có thông báo khi thiếu dữ liệu. |

---

## 3. KẾ HOẠCH TRIỂN KHAI CHI TIẾT (5 PHASES)

```mermaid
flowchart TD
    P1["Phase 1: Xây dựng Controller Baseline 1 (controller/baseline_least_loaded_controller.py)"]
    P2["Phase 2: Bộ máy Thu thập OpenFlow Port Stats thực tế (Real Telemetry, Zero Mock)"]
    P3["Phase 3: Giải thuật Đánh giá Tuyến ít tải nhất (Least Bottleneck Evaluation)"]
    P4["Phase 4: Cài đặt Flow Rules & Đồng bộ Backend API / Dashboard"]
    P5["Phase 5: Kiểm thử Tự động & Đo lường Định lượng (Automated Unit & Integration Tests)"]

    P1 --> P2 --> P3 --> P4 --> P5
```

---

### Phase 1: Kiến trúc Controller Baseline 1 (`controller/baseline_least_loaded_controller.py`)
1. **Kế thừa `AutonomousSdnController` (`controller/ryu_app.py`):**
   * Tái sử dụng bảng ARP Proxy động, bảng chuyển tiếp địa chỉ IP/MAC.
   * Tự động gọi `_load_topology_config()` để đọc `topology_metadata.json`.
2. **Khám phá Động các Tuyến WAN và Băng thông liên kết (Không Hardcode DPID/Port):**
   * Quét toàn bộ `metadata["devices"]` để tìm các switch có `zone == "WAN"` hoặc `type == "wan"`.
   * Trích xuất `link_capacities` cho từng cặp `(u, v)` từ `link_profiles`. Nếu thiếu thông tin băng thông, ném ngoại lệ tường minh `ValueError` (Tuân thủ Principle VIII.1 & VIII.2).

---

### Phase 2: Bộ máy Thu thập OpenFlow Port Stats Thực tế (Zero Mock Data)
1. **Khởi chạy Greenlet giám sát định kỳ:**
   * Sử dụng Ryu `hub.spawn(self._monitor_port_stats_loop)` với chu kỳ $T = 1.0\text{ s}$.
   * Gửi `OFPPortStatsRequest` tới tất cả các datapath đang kết nối.
2. **Xử lý sự kiện `EventOFPPortStatsReply`:**
   * Tính toán biến thiên byte truyền nhận: $\Delta \text{bytes} = \text{tx\_bytes}_t - \text{tx\_bytes}_{t-\Delta t}$.
   * Tính thông lượng thực tế tức thời:
     $$\text{Rate (Mbps)} = \frac{\Delta \text{bytes} \times 8}{\Delta t \times 10^6}$$
   * Lưu trữ vào bộ nhớ tra cứu `self.port_bandwidth_map[(dpid, port_no)]`.
   * **Tuyệt đối không dùng dữ liệu giả lập (No Mock Data)** như biến cộng dồn ảo `estimated_flow_bw = 5.0`.

---

### Phase 3: Thuật toán Đánh giá Tuyến ít tải nhất (Least-Loaded Evaluation)
1. **Tìm kiếm Đồ thị Tuyến đường Ứng viên (`get_candidate_paths`):**
   * Tìm toàn bộ các đường đi không lặp chu trình giữa switch nguồn `src_dpid` và đích `dst_dpid`.
   * Giới hạn độ dài trong khoảng $[h_{\min}, h_{\min} + 1]$ để loại bỏ các đường vòng không hợp lý.
2. **Tính toán Tải trên từng Tuyến (`evaluate_path_load`):**
   * Với mỗi đường $P = [v_0, v_1, \dots, v_k]$:
     * Quét qua từng chặng $(v_i, v_{i+1})$, xác định cổng ra `out_port` và dung lượng `cap`.
     * Đọc thông lượng thực tế `current_bw` từ `self.port_bandwidth_map`.
     * Xác định $\text{Util}(v_i, v_{i+1}) = \frac{\text{current\_bw}}{\text{cap}}$.
     * Ghi nhận $\text{Util}_{\text{bottleneck}}(P) = \max \text{Util}$ và $\text{ResBW}_{\text{bottleneck}}(P) = \min (\text{cap} - \text{current\_bw})$.
3. **Ghi đè hàm tìm đường `find_path(src_dpid, dst_dpid)`:**
   * Sắp xếp các ứng viên theo: `(util_bottleneck, -residual_bw, total_cost, len(path))`.
   * Trả về tuyến đường tối ưu có tải thấp nhất.
   * Ghi log tường minh quyết định định tuyến:
     `[Baseline 1 Least-Loaded] Tuyến được chọn cho s{src} -> s{dst}: {path} (Tải nút thắt: {util*100:.1f}%, Băng thông dư: {res} Mbps)`

---

### Phase 4: Cài đặt Flow Rules & Tích hợp Backend API
1. **Cài đặt Flow Rules chính xác:**
   * Ghi đè `install_path_flows` với `match = parser.OFPMatch(eth_src=src_mac, eth_dst=dst_mac)`.
   * Áp dụng OpenFlow timeouts đúng Hiến pháp: `idle_timeout=60`, `hard_timeout=120`.
   * Phân biệt các cặp luồng khác nhau để phân tải độc lập khi các luồng mới xuất hiện.
2. **Cập nhật Backend API (`backend_ai/api/routes.py`):**
   * Đồng bộ mô tả chế độ `BASELINE_1`: Chế độ Định tuyến động theo đường tải thấp nhất (Least-Loaded Dynamic Routing).
   * Tự động kích hoạt chuyển đổi trạng thái khi tải vượt ngưỡng mà không dùng dự báo AI.

---

### Phase 5: Kiểm thử Tự động & Đo lường Định lượng
1. **Kiểm thử Đơn vị (`tests/test_baseline_least_loaded.py`):**
   * Kiểm tra nạp metadata tự động, phát hiện link capacities đầy đủ.
   * Kiểm tra thuật toán tìm đường khi mạng không tải: Chọn WAN2 (50M) do dung lượng dư lớn nhất.
   * Kiểm tra thuật toán khi WAN2 bị nghẽn tải (ví dụ 45/50 Mbps = 90%): Tự động chuyển luồng mới sang WAN1 (20M).
   * Kiểm tra khi WAN1 cũng nghẽn: Tự động chuyển sang WAN3 (10M).
   * Kiểm tra xử lý ngoại lệ khi thiếu metadata (Fail-Fast, không silent fallback).

---

## 4. BẢNG SO SÁNH HIỆU NĂNG ĐỐI CHỨNG DỰ KIẾN (KỊCH BẢN SURGE 65M)

| Tiêu chuẩn Kỹ thuật | Baseline 0 (Static Dijkstra) | Baseline 1 (Least-Loaded Routing) | Đề xuất (Adaptive MARL AI) |
| :--- | :---: | :---: | :---: |
| **Nguyên lý Điều phối** | Tĩnh cố định (Shortest Path) | Động phản ứng (Reactive Port Stats) | Chủ động dự báo (Proactive AI + QoS) |
| **Sử dụng Tuyến WAN** | Chỉ duy nhất 1 đường (WAN2) | **Linh hoạt cả 3 đường (WAN1, WAN2, WAN3)** | Đa tuyến tối ưu theo SLA từng lớp dịch vụ |
| **Hành vi khi có Tải Đột biến** | Nghẽn 100%, rớt gói kéo dài | **Phát hiện quá tải và đẩy luồng mới sang WAN1/3** | Dự đoán trước 5s, chuyển tuyến trước khi rớt gói |
| **Thời gian phản ứng (Reaction Time)** | $\infty$ (Không bao giờ chuyển tuyến) | $\approx 1.0\text{ s} - 2.0\text{ s}$ (sau chu kỳ đo Port Stats) | $\mathbf{< 0.1\text{ s}}$ (chuyển trước điểm nghẽn) |
| **Tỷ lệ mất gói (Packet Loss)** | $20\% - 35\%$ | **$3\% - 8\%$** (giảm mạnh nhờ dàn tải) | **$< 0.5\%$** (Tối ưu nhất) |
| **Độ trễ trung bình RTT** | $80 - 150\text{ ms}$ | **$20 - 35\text{ ms}$** | **$12 - 20\text{ ms}$** |

---

## 5. DANH MỤC TỆP TIN ĐẦU RA (DELIVERABLES)

1. `docs/PLAN_BASELINE1_LEAST_LOADED.md`: Tài liệu Kế hoạch Triển khai Chuẩn hóa (file này).
2. `controller/baseline_least_loaded_controller.py`: Mã nguồn Controller Baseline 1 chuẩn hóa, chạy thuần túy Least-Loaded Dynamic Routing.
3. `backend_ai/api/routes.py`: Đồng bộ định danh chế độ `BASELINE_1` thành Least-Loaded Dynamic Routing.
4. `tests/test_baseline_least_loaded.py`: Bộ kịch bản kiểm thử tự động xác thực giải thuật Least-Loaded.
