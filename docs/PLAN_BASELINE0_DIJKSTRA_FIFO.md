# KẾ HOẠCH TRIỂN KHAI THUẬT TOÁN ĐỐI CHỨNG
## BASELINE 0: ĐỊNH TUYẾN TĨNH DIJKSTRA (OSPF) & HÀNG ĐỢI FIFO TAIL DROP

**Đối tượng triển khai:** Thuật toán đối chứng cơ bản **Baseline 0** (Mạng truyền thống không điều phối).  
**Nhánh Git làm việc (Active Branch):** `feat/baseline0-dijkstra-fifo`  
**Thời gian lập kế hoạch:** 14/11/2026  

---

## 1. PHÂN TÍCH VẤN ĐỀ HIỆN TẠI (PROBLEM ANALYSIS)

### 1.1. Hiện trạng hệ thống
- Hệ thống hiện tại đang sử dụng bộ điều khiển tự trị SDN (`ryu_app.py`) kết hợp giải thuật tìm đường BFS và logic bẻ luồng tự động (`AutonomousPolicyEngine` / MARL) sang tuyến dự phòng (WAN3 Backup) khi phát hiện nghẽn hoặc đứt cáp.
- **Vấn đề thiếu sót trong nghiên cứu & đánh giá:**
  1. **Thiếu một Baseline đối chứng chuẩn truyền thống:** Để chứng minh tính ưu việt của giải pháp AI/MARL, trong nghiên cứu viễn thông bắt buộc phải có một baseline đại diện cho mạng định tuyến tĩnh IP/OSPF truyền thống để so sánh hiệu năng trực tiếp (A/B Testing).
  2. **Bản chất của Baseline 0 (Mạng truyền thống không điều phối):**
     - **Định tuyến (Routing):** Sử dụng giải thuật **Dijkstra** tính toán đường đi ngắn nhất theo chi phí tĩnh ($Cost = 1$ hoặc $Cost = 100 / \text{Băng thông danh định}$). Gói tin **luôn luôn đi theo đường ngắn nhất** bất kể đường đó có đang bị quá tải, nghẽn mạng hay rớt gói.
     - **Hàng đợi (Queueing):** Thuật toán hàng đợi mặc định là **FIFO (First In, First Out)** kết hợp **Tail Drop**. Switch không có cơ chế quản lý hàng đợi chủ động (AQM) hay phân luồng QoS ưu tiên; khi hàng đợi đầy $100\%$, switch vứt bỏ mù quáng mọi gói tin tiếp theo ở đuôi hàng đợi.
     - **Điều phối (Orchestration):** Hoàn toàn **thụ động (No Orchestration)**. Khi xảy ra tải đột biến (Surge traffic vượt ngưỡng dung lượng liên kết), hệ thống không thực hiện bất kỳ hành vi thích ứng nào.

### 1.2. Bảng so sánh bản chất giữa Baseline 0 và Giải pháp đề xuất
| Tiêu chí | Baseline 0 (Mạng truyền thống) | Giải pháp đề xuất (Adaptive SDN + AI) |
| :--- | :--- | :--- |
| **Thuật toán tìm đường** | Dijkstra tĩnh (OSPF) theo Metric/Hops cố định. | Dynamic Multi-path Routing (BFS / AI Policy). |
| **Phản ứng khi quá tải (Surge)** | **Không bẻ tuyến.** Ép toàn bộ lưu lượng qua tuyến chính đang nghẽn. | **Tự động chuyển hướng (Reroute / Failover)** sang tuyến phụ WAN3. |
| **Cơ chế hàng đợi** | **FIFO + Tail Drop** (Vứt bỏ gói mù quáng khi đầy đệm). | Quản lý lưu lượng thông minh, điều chỉnh tốc độ hoặc chuyển luồng tránh tràn đệm. |
| **Hệ quả khi nghẽn ($> 50\text{ Mbps}$)** | Rớt gói $20\% - 30\%$, RTT tăng vọt do Bufferbloat. | Rớt gói $< 1\%$, duy trì RTT ổn định. |

---

## 2. KẾ HOẠCH TRIỂN KHAI CHI TIẾT (IMPLEMENTATION PLAN)

Kế hoạch được chia thành **4 giai đoạn (4 Phases)**:

```mermaid
flowchart TD
    Phase1["Phase 1: Xây dựng Controller Baseline 0 (controller/baseline_controller.py)"]
    Phase2["Phase 2: Cấu hình Switch Queue FIFO & Tail Drop (Mininet TCLink)"]
    Phase3["Phase 3: Tích hợp chế độ BASELINE_0 vào Backend AI API & Dashboard"]
    Phase4["Phase 4: Xây dựng Benchmark đối đầu tự động (Baseline 0 vs Adaptive AI)"]

    Phase1 --> Phase2 --> Phase3 --> Phase4
```

---

### Phase 1: Xây dựng Ryu Controller cho Baseline 0 (`controller/baseline_controller.py`)
**Mục tiêu:** Tạo một bộ điều khiển SDN hoạt động thuần túy theo cơ chế truyền thống, tuân thủ nghiêm ngặt Nguyên tắc VIII (Không hardcode, không silent fallback).
1. Khởi tạo `Baseline0DijkstraController` kế thừa `AutonomousSdnController` (`controller/ryu_app.py`).
2. Tự động nạp bảng trọng số OSPF Cost động từ `topology_metadata.json` theo chuẩn viễn thông:
   $$\text{Cost} = \max\left(1, \, \text{int}\left(\frac{\text{Reference\_BW}}{\text{Link\_BW}}\right)\right)$$
   * WAN2 Primary (50 Mbps) $\to$ Cost = 20 (Đường ngắn nhất được ưu tiên mặc định).
   * WAN1 Path A (20 Mbps) $\to$ Cost = 50.
   * WAN3 Backup (10 Mbps) $\to$ Cost = 100.
   * Core LAN (1000 Mbps) $\to$ Cost = 1.
   * **Tuyệt đối không hardcode DPID hay giá trị Cost** trong mã nguồn controller.
3. Cài đặt thuật toán **Dijkstra** tìm đường ngắn nhất giữa các switch dựa trên đồ thị OSPF Cost tĩnh.
4. **Không can thiệp điều phối hay bẻ luồng khi quá tải**: Dù lưu lượng vượt ngưỡng băng thông, gói tin vẫn bị ép đi qua cùng một cổng ra duy nhất.
5. Vẫn duy trì thu thập telemetry thụ động để ghi nhận dữ liệu phục vụ so sánh.

---

### Phase 2: Cấu hình Switch Queue FIFO & Tail Drop trên Mininet
**Mục tiêu:** Đảm bảo môi trường vật lý/mô phỏng hoạt động đúng đặc tính hàng đợi FIFO Tail Drop.
1. Trong file cấu hình mạng `network/topo_v1.py`:
   - Xác định liên kết thắt cổ chai trọng yếu: $s_{12} \leftrightarrow s_{16}$ (WAN2 Primary: dung lượng $50\text{ Mbps}$, trễ $10\text{ ms}$).
   - Bổ sung tham số cấu hình hàng đợi `max_queue_size=100` (hoặc `limit` phù hợp) thông qua `mininet.link.TCLink`.
2. Xác nhận cơ chế hàng đợi mặc định của Linux TC là `pfifo` (Packet FIFO) thực hiện vứt bỏ gói ở đuôi hàng đợi khi đầy (Tail Drop thuần túy, không dùng RED/CoDel).

---

### Phase 3: Tích hợp chế độ BASELINE_0 vào Backend API & Dashboard
**Mục tiêu:** Hỗ trợ người dùng/hội đồng chuyển đổi chế độ để quan sát sự khác biệt ngay trên Web NOC.
1. Cập nhật `backend_ai/schemas.py`: Bổ sung chế độ `"BASELINE_0"` vào `ControlRequest.mode`.
2. Cập nhật `backend_ai/api/routes.py`:
   - Khi nhận `mode == "BASELINE_0"`: Vô hiệu hóa `policy_engine.evaluate()`.
   - Khóa cứng tuyến đường ở `PRIMARY` (WAN2), không cho phép bẻ luồng tự động sang `BACKUP` dù băng thông đo đạc vượt xa dung lượng tối đa.
3. Cập nhật WebSocket để thông báo trạng thái hoạt động hiện tại là Baseline 0.

---

### Phase 4: Xây dựng Script Benchmark Tự động Đối đầu (Head-to-Head Evaluation)
**Mục tiêu:** Thu thập số liệu thực nghiệm chứng minh sự vượt trội của hệ thống đề xuất so với Baseline 0.
1. Tạo script kiểm thử tự động: `network/benchmark_baseline_comparison.py`.
2. Kịch bản chạy thử nghiệm gồm 2 đợt:
   * **Đợt 1 (Chạy Baseline 0):** Bơm tải bình thường $15\text{ Mbps}$, sau đó kích hoạt xung đột biến $65\text{ Mbps}$ (vượt ngưỡng $50\text{ Mbps}$ của đường WAN2). Ghi nhận RTT và tỷ lệ mất gói khi không có điều phối.
   * **Đợt 2 (Chạy Adaptive AI):** Bơm tải tương tự, kích hoạt AI phát hiện nghẽn và tự động bẻ luồng sang đường WAN3 Backup.
3. Thu thập và so sánh 4 chỉ số đo lường chính:
   - **Throughput hữu ích (Mbps)**
   - **Độ trễ khứ hồi RTT trung bình (ms)**
   - **Tỷ lệ mất gói tin (Packet Loss %)**
   - **Mức sử dụng đường truyền (Link Utilization %)**
4. Xuất báo cáo kết quả nghiệm thu dưới dạng bảng Markdown và biểu đồ so sánh.

---

## 3. CÁC TỆP TIN ĐẦU RA DỰ KIẾN (DELIVERABLES)
1. `docs/PLAN_BASELINE0_DIJKSTRA_FIFO.md` (Tài liệu kế hoạch này).
2. `controller/baseline_controller.py` (Mã nguồn Controller Baseline 0).
3. `network/benchmark_baseline_comparison.py` (Mã nguồn kịch bản benchmark tự động đối đầu).
4. `docs/BASELINE0_EVALUATION_REPORT.md` (Báo cáo kết quả so sánh định lượng nghiệm thu).
