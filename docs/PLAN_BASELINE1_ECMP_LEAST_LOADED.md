# KẾ HOẠCH TRIỂN KHAI THUẬT TOÁN ĐỐI CHỨNG
## BASELINE 1: CÂN BẰNG TẢI CƠ BẢN (ECMP & LEAST-LOADED DYNAMIC ROUTING)

**Đối tượng triển khai:** Thuật toán đối chứng số 1 (**Baseline 1**): Cân bằng tải đa đường truyền cơ bản (Equal-Cost Multi-Path / Least-Loaded Routing).  
**Nhánh Git làm việc (Active Branch):** `feat/baseline1-ecmp-leastloaded`  
**Thời gian lập kế hoạch:** 14/11/2026  

---

## 1. PHÂN TÍCH BẢN CHẤT KỸ THUẬT BASELINE 1 (PROBLEM ANALYSIS)

### 1.1. Vị trí của Baseline 1 trong nghiên cứu
Trong quản trị mạng viễn thông và SDN Traffic Engineering, sau khi có **Baseline 0** (Định tuyến tĩnh Dijkstra chỉ đi 1 đường duy nhất), bước phát triển tiếp theo của các hệ thống truyền thống là **Cân bằng tải đa đường (Multi-path Load Balancing)**:
*   **Baseline 0:** Chỉ đi duy nhất 1 đường ngắn nhất (Dijkstra) $\implies$ Đường chính nghẽn nặng trong khi các đường khác hoàn toàn bỏ phí.
*   **Baseline 1 (Cân bằng tải cơ bản ECMP / Least-Loaded):**
    *   Chia đều lưu lượng qua nhiều đường sẵn có (ECMP qua hàm băm 5-tuple).
    *   Hoặc tự động chọn đường có tải thấp nhất thời điểm hiện tại (**Least-Loaded** dựa trên residual bandwidth).
    *   Hàng đợi switch: Vẫn chạy FIFO tiêu chuẩn.
*   **Giải pháp đề xuất (Adaptive AI / MARL):** Dự đoán trước xu hướng lưu lượng (Predictive) và điều phối tối ưu thông minh theo hàm thưởng đa mục tiêu QoS.

```
   [Baseline 0]                     [Baseline 1]                    [Proposed Solution]
   Dijkstra tĩnh               ECMP / Least-Loaded                Adaptive MARL (DQN + Q-Learning)
  (1 đường duy nhất)          (Cân bằng tải cơ bản)                  (Học máy & Dự đoán chủ động)
         │                              │                                      │
         ▼                              ▼                                      ▼
• Chỉ ép vào WAN2              • Băm luồng qua WAN1, WAN2, WAN3       • Dự báo lưu lượng T+5s
• Bỏ phí WAN1, WAN3            • Hoặc chọn link ít tải nhất           • Nhận diện 4 lớp QoS
• Không cân bằng               • Phản ứng thụ động sau khi có tải     • Tối ưu trễ & mất gói toàn diện
```

---

### 1.2. Hai cơ chế cốt lõi của Baseline 1

#### A. Cơ chế ECMP (Equal-Cost Multi-Path Hashing)
*   **Nguyên lý:** Khi có nhiều đường song song đi từ nguồn tới đích (như 3 đường WAN: WAN1 20M, WAN2 50M, WAN3 10M nối giữa Edge SW $s_{12}/s_{14}$ và Core SW $s_7/s_8$):
    *   Controller sử dụng hàm băm 5-tuple:
        $$\text{Hash} = \text{hash}(\text{IP}_{\text{src}}, \text{IP}_{\text{dst}}, \text{Port}_{\text{src}}, \text{Port}_{\text{dst}}, \text{Protocol}) \pmod N$$
    *   Phân phối các luồng lưu lượng khác nhau đi qua các cổng WAN khác nhau.
    *   **Ưu điểm:** Khai thác được tất cả các đường truyền song song thay vì chỉ dùng 1 đường.
    *   **Hạn chế của ECMP truyền thống:** Băm "mù" theo số lượng luồng chứ không quan tâm đến kích thước luồng (Flow size / Elephant flow). Nếu 2 luồng tải nặng vô tình bị băm vào cùng một đường hẹp $\implies$ Vẫn xảy ra nghẽn!

#### B. Cơ chế Least-Loaded (Định tuyến theo đường tải thấp nhất)
*   **Nguyên lý:**
    *   Controller thu thập định kỳ thông lượng hiện tại trên từng đường WAN: $BW_{\text{wan1}}, BW_{\text{wan2}}, BW_{\text{wan3}}$ (qua OpenFlow Port Stats).
    *   Khi có luồng mới đến, Controller tính **Dung lượng còn trống (Residual Capacity)** hoặc **Mức sử dụng (Utilization %)**:
        $$\text{Residual Capacity} = \text{Capacity}_{\text{link}} - \text{Traffic}_{\text{current}}$$
    *   Tự động gán luồng mới vào đường truyền **đang có mức tải thấp nhất (Least-Loaded)**.

---

## 2. KẾ HOẠCH TRIỂN KHAI CHI TIẾT (3 PHASES)

Kế hoạch tập trung vào 3 Phase thực hiện trực tiếp:

```mermaid
flowchart TD
    Phase1["Phase 1: Xây dựng Controller Baseline 1 (controller/baseline_ecmp_controller.py)"]
    Phase2["Phase 2: Tích hợp logic ECMP Hash & Least-Loaded Selection"]
    Phase3["Phase 3: Tích hợp chế độ BASELINE_1 vào Backend API & Dashboard"]

    Phase1 --> Phase2 --> Phase3
```

---

### Phase 1: Xây dựng `controller/baseline_ecmp_controller.py`
**Mục tiêu:** Tạo bộ điều khiển SDN chuyên trách cân bằng tải cơ bản ECMP & Least-Loaded.
1. **Kế thừa OOP chuẩn mực:** Kế thừa trực tiếp từ `AutonomousSdnController` (`controller/ryu_app.py`) để tái sử dụng toàn bộ topo 17 switches, ARP Proxy và packet filtering.
2. **Khai báo tập đường truyền đa tuyến (Multi-path WAN Pools):**
   - Định nghĩa 3 đường dẫn WAN nối Site A/B sang Core/DC:
     * **Path 1 (via WAN1 s15 - 20M/20ms):** Cổng ra 2 tại $s_{12}/s_{14}$.
     * **Path 2 (via WAN2 s16 - 50M/10ms):** Cổng ra 3 tại $s_{12}/s_{14}$.
     * **Path 3 (via WAN3 s17 - 10M/30ms):** Cổng ra 4 tại $s_{12}/s_{14}$.

---

### Phase 2: Cài đặt giải thuật ECMP Hashing & Least-Loaded Routing
**Mục tiêu:** Tự động phân chia luồng qua các đường WAN.
1. **Cài đặt hàm `select_path_ecmp(pkt, src_ip, dst_ip)`:**
   - Trích xuất 5-tuple từ gói tin (IP nguồn, IP đích, Port nguồn, Port đích, Protocol TCP/UDP).
   - Tính toán chỉ số băm để phân bổ đều các luồng vào danh sách các cổng WAN có sẵn:
     $$\text{selected\_wan\_dpid} = \text{wan\_pool}[\text{hash\_val} \pmod 3]$$
2. **Cài đặt hàm `select_path_least_loaded()`:**
   - Truy vấn thông lượng tức thời trên 3 cổng WAN từ `self.monitor` hoặc bộ đếm Port Stats cục bộ.
   - Tính tỷ lệ sử dụng $\text{Utilization} = \frac{\text{Current BW}}{\text{Link Capacity}}$.
   - Chọn đường có % Utilization thấp nhất để đẩy luồng tiếp theo vào.
3. **Cài đặt Flow Rules:** Khi quyết định được đường, gửi `OFPFlowMod` với Match chi tiết (gồm cả IP và L4 Port) để đảm bảo các gói tin cùng một luồng luôn đi đúng đường được phân bổ (tránh đảo lộn thứ tự gói packet reordering).

---

### Phase 3: Tích hợp chế độ `BASELINE_1` vào Backend API & Dashboard
**Mục tiêu:** Cho phép người dùng chuyển đổi chế độ và quan sát cân bằng tải trên Dashboard.
1. **Cập nhật `backend_ai/schemas.py`:**
   - Mở rộng enum chế độ: `mode: Literal["AUTO_AI", "MANUAL", "BASELINE_0", "BASELINE_1"]`.
2. **Cập nhật `backend_ai/api/routes.py`:**
   - Khi ở chế độ `"BASELINE_1"`:
     - Kích hoạt phân phối luồng theo cơ chế ECMP / Least-Loaded.
     - Vô hiệu hóa bộ đánh giá AI Policy (không can thiệp dự đoán AI).
3. **Đồng bộ WebSocket:** Gửi trạng thái `current_mode: "BASELINE_1 (ECMP / Least-Loaded)"` lên Web NOC Dashboard.

---

## 3. BẢNG SO SÁNH DỰ KIẾN HIỆU NĂNG 3 PHƯƠNG PHÁP (KHI TEST TẢI SURGE 65M)

| Tiêu chí kỹ thuật | Baseline 0 (Static Dijkstra) | Baseline 1 (ECMP / Least-Loaded) | Giải pháp đề xuất (Adaptive MARL AI) |
| :--- | :---: | :---: | :---: |
| **Số đường WAN sử dụng** | Duy nhất 1 đường (WAN2) | **Cả 3 đường song song (WAN1, WAN2, WAN3)** | Phối hợp linh hoạt theo trạng thái mạng |
| **Phân phối lưu lượng** | Ép toàn bộ vào 1 ống | **Chia đều theo hash / tải thấp nhất** | Tối ưu hóa theo dự báo và nhãn QoS |
| **Hiện tượng khi có Elephant Flow** | Nghẽn 100% đường chính | **Có thể bị nghẽn nếu 2 luồng lớn trùng hash** | AI chủ động phát hiện và bẻ luồng sớm |
| **Tỷ lệ mất gói (Packet Loss)** | $20\% - 30\%$ | **$5\% - 10\%$** (giảm đáng kể nhờ dàn trải tải) | **$< 1\%$** (Tối ưu nhất) |
| **Độ trễ trung bình RTT** | $80 - 150\text{ ms}$ | **$20 - 35\text{ ms}$** | **$15 - 25\text{ ms}$** |

---

## 4. TỆP TIN ĐẦU RA DỰ KIẾN (DELIVERABLES)
1. `docs/PLAN_BASELINE1_ECMP_LEAST_LOADED.md` (Tài liệu kế hoạch này).
2. `controller/baseline_ecmp_controller.py` (Mã nguồn Controller Baseline 1).
3. Cập nhật `backend_ai/schemas.py` & `backend_ai/api/routes.py` hỗ trợ chế độ `"BASELINE_1"`.
