# KẾ HOẠCH TRIỂN KHAI THỰC NGHIỆM
## TASK: KIỂM CHỨNG ĐỘ CHÍNH XÁC CỦA HỆ THỐNG GIÁM SÁT SDN (TELEMETRY ACCURACY VALIDATION)

> **Mục tiêu kỹ thuật:** Đối chiếu số liệu Throughput và RTT do Ryu SDN Controller thu thập với công cụ đo chuẩn công nghiệp (`iPerf3` cho Throughput, `ping` cho RTT), chứng minh sai số định lượng đạt mức **$\le 5\%$**.  
> **Quy chuẩn bắt buộc:** Tuân thủ 100% Hiến pháp dự án [`.specify/memory/constitution.md`](../.specify/memory/constitution.md).

---

## 1. PHÂN TÍCH BẢN CHẤT CÔNG CỤ ĐO (TẠI SAO PHẢI KẾT HỢP IPERF3 & PING)

Trong kiểm thử mạng và SDN Traffic Engineering:
* **`iPerf3`:** Công cụ chuẩn công nghiệp đo **Thông lượng (Throughput)** và **Jitter/Loss**. `iPerf3` bơm lưu lượng ở tầng Transport (TCP/UDP) và đếm chính xác số bit/byte thực tế chuyển qua socket.
* **`ping`:** Công cụ chuẩn công nghiệp đo **Độ trễ khứ hồi (RTT - Round Trip Time)** ở tầng Network qua gói tin ICMP Echo.
* **Hệ thống giám sát Ryu SDN:**
  * **Throughput:** Thu thập từ phần cứng/vSwitch qua OpenFlow `OFPPortStatsRequest` (đếm biến thiên `tx_bytes`).
  * **RTT & Packet Loss:** Thu thập qua **Active Probing Engine** (bắn gói tin Ethernet nhị phân tùy biến Ethertype `0x07C3` chu kỳ 3 giây).

👉 **Kết luận:** Bắt buộc phải phối hợp cả hai:
1. **Kiểm chứng Throughput:** So sánh `iPerf3` vs `Ryu OpenFlow Port Stats`.
2. **Kiểm chứng RTT:** So sánh `ping` vs `Ryu Active Probing Engine`.

---

## 2. MA TRẬN ĐỐI SOÁT HIẾN PHÁP DỰ ÁN (CONSTITUTION COMPLIANCE)

| Điều khoản Hiến pháp | Yêu cầu kỹ thuật | Giải pháp triển khai trong kịch bản |
| :--- | :--- | :--- |
| **Principle I: Tách biệt Kịch bản & Định tuyến** | Scenario không hardcode đường đi switch. | Kịch bản chỉ định nghĩa Host nguồn (`h_a1`) và Host đích (`h_web1`), đường truyền do Controller tự quyết định. |
| **Principle II: Trung thực với Topology** | Kiểm tra thông số link khớp `topo_v1.py` và `topology_metadata.json`. | Mọi địa chỉ IP, MAC và dung lượng link (WAN2 50M, WAN1 20M, WAN3 10M) được trích xuất động từ cấu hình. |
| **Principle V: Đồng bộ Thời gian & Timeout** | Observation window `0.5s`, timeout `60s`. Phải có Warm-up, Sustained, Cooldown. Cấp phát cổng iPerf3 tránh "server busy". | Chạy kịch bản $30\text{s}$ (Warm-up $5\text{s}$, Steady-state $20\text{s}$, Cooldown $5\text{s}$). Cấp phát port tách biệt (`5201`, `5202`). |
| **Principle VI: Đo thắt cổ chai đúng tầm vực** | So sánh thông lượng đúng dung lượng link thay vì so sánh toàn cục. | So sánh số đo trên chính cổng nối WAN2 ($s_{12} \leftrightarrow s_{16}$ và $s_{16} \leftrightarrow s_7$). |
| **Principle VII: Vòng đời sạch (Clean Lifecycle)** | Diệt sạch tiến trình zombie trước và sau khi test, trả lưu lượng về $0\text{ Mbps}$. | Sử dụng cấu trúc `try...finally` đảm bảo chạy `killall -9 iperf3 ping` trước khi bắt đầu và ngay khi kết thúc. |
| **Principle VIII: Cấm Hardcode, Silent Fallback, Mock** | Tuyệt đối cấm hardcode, cấm số liệu giả lập, cấm nuốt lỗi. | Đọc JSON trực tiếp từ `iperf3 -J` và `ping`, so khớp với REST API thật của Ryu. Khẳng định bằng `assert` có thông báo lỗi. |

---

## 3. MÔ HÌNH TOÁN HỌC & CÔNG THỨC TÍNH SAI SỐ

### 3.1. Sai số Thông lượng (Throughput Error Rate)
* **Số đo chuẩn từ `iPerf3`:**
  $$B_{\text{iperf}} = \frac{\text{sum\_bytes\_received} \times 8}{\text{duration\_sec} \times 10^6} \quad (\text{Mbps})$$
* **Số đo thực tế từ Ryu OpenFlow Port Stats:**
  $$B_{\text{ryu}} = \frac{(\text{tx\_bytes}_{t_2} - \text{tx\_bytes}_{t_1}) \times 8}{(t_2 - t_1) \times 10^6} \quad (\text{Mbps})$$
* **Sai số tương đối Throughput:**
  $$\epsilon_{\text{Throughput}} = \frac{|B_{\text{ryu}} - B_{\text{iperf}}|}{B_{\text{iperf}}} \times 100\%$$
* **Tiêu chuẩn nghiệm thu:** $\epsilon_{\text{Throughput}} \le 5.0\%$.

### 3.2. Sai số Độ trễ khứ hồi (RTT Error Rate)
* **Số đo chuẩn từ `ping`:**
  $$\text{RTT}_{\text{ping}} = \text{ping avg rtt} \quad (\text{ms})$$
* **Số đo thực tế từ Ryu Active Probing Engine (`/v1.0/probe/link_metrics`):**
  $$\text{RTT}_{\text{ryu}} = \sum_{e \in \text{Path}} \text{avg\_rtt\_ms}(e) \quad (\text{ms})$$
* **Sai số tương đối RTT:**
  $$\epsilon_{\text{RTT}} = \frac{|\text{RTT}_{\text{ryu}} - \text{RTT}_{\text{ping}}|}{\text{RTT}_{\text{ping}}} \times 100\%$$
* **Tiêu chuẩn nghiệm thu:** $\epsilon_{\text{RTT}} \le 5.0\%$.

---

## 4. THIẾT KẾ KỊCH BẢN THỬ NGHIỆM ĐỊNH LƯỢNG (4 MỐC KIỂM THỬ)

Thử nghiệm trên tuyến chính WAN2 ($s_{12} \leftrightarrow s_{16} \leftrightarrow s_7$, Băng thông $50\text{ Mbps}$, Trễ cơ sở $10\text{ ms}$):

| Mốc kiểm thử | Phụ tải bơm (`iPerf3`) | Đặc tả lưu lượng | Mục tiêu kiểm chứng |
| :--- | :---: | :--- | :--- |
| **Mốc 1: Baseline Idle** | $0\text{ Mbps}$ (Không tải) | Chỉ bắn `ping` và Ryu Active Probe | Kiểm chứng độ trễ cơ sở không có hàng đợi (đạt $\approx 10\text{ ms}$). |
| **Mốc 2: Low Workload** | $10\text{ Mbps}$ UDP | `iperf3 -u -b 10M -t 20` | Kiểm tra độ nhạy của bộ đếm byte Ryu ở dải thông lượng thấp. |
| **Mốc 3: Medium Workload** | $30\text{ Mbps}$ TCP | `iperf3 -b 30M -t 20` | Kiểm tra độ ổn định đo đạc khi có cửa sổ trượt TCP Windowing. |
| **Mốc 4: Near Bottleneck** | $45\text{ Mbps}$ UDP | `iperf3 -u -b 45M -t 20` (90% link 50M) | Kiểm chứng đo đạc khi xuất hiện trễ hàng đợi (Queueing delay gia tăng). |

---

## 5. KẾ HOẠCH TRIỂN KHAI CHI TIẾT (4 GIAI ĐOẠN)

```mermaid
flowchart TD
    Phase1["Phase 1: Lập Kế hoạch Chi tiết (docs/PLAN_TELEMETRY_ACCURACY_VALIDATION.md)"]
    Phase2["Phase 2: Xây dựng Script Thực nghiệm Tự động (tests/verify_telemetry_accuracy.py)"]
    Phase3["Phase 3: Chạy Kiểm thử & Đối soát Định lượng trên Mininet"]
    Phase4["Phase 4: Xuất Báo cáo Kết quả Nghiệm thu (docs/TELEMETRY_ACCURACY_REPORT.md)"]

    Phase1 --> Phase2 --> Phase3 --> Phase4
```

### Phase 1: Lập Kế hoạch & Đặc tả Chuẩn hóa
* Đã hoàn thiện và lưu trữ tại file này: `docs/PLAN_TELEMETRY_ACCURACY_VALIDATION.md`.

### Phase 2: Xây dựng Script Kiểm thử Tự động (`tests/verify_telemetry_accuracy.py`)
1. **Lớp `TelemetryAccuracyValidator`:**
   * Tự động kết nối tới Ryu REST API (`http://localhost:8080`).
   * Tự động khởi chạy iPerf3 Server tại `h_web1` và Client tại `h_a1`.
   * Lấy kết quả JSON từ `iperf3 -J` và phân tích thống kê `ping`.
   * Truy vấn đồng thời `stats/port/12` và `v1.0/probe/link_metrics` từ Controller.
2. **Cơ chế Clean Lifecycle:**
   * Tự động dọn sạch process cũ trước khi chạy.
   * Dọn sạch toàn bộ socket sau khi test hoàn tất (kể cả khi gặp exception).

### Phase 3: Thực thi Kiểm thử Định lượng
* Chạy qua 4 mốc phụ tải.
* Tự động assert điều kiện: `assert err_bw <= 5.0` và `assert err_rtt <= 5.0`.

### Phase 4: Xuất Báo cáo Nghiệm thu (`docs/TELEMETRY_ACCURACY_REPORT.md`)
* Bảng số liệu chi tiết qua từng kịch bản đo.
* Đồ thị/Bảng đối chiếu phần trăm sai số phục vụ báo cáo bảo vệ đồ án.

---

## 6. DANH MỤC TỆP TIN BÀN GIAO (DELIVERABLES)

1. `docs/PLAN_TELEMETRY_ACCURACY_VALIDATION.md` (Tài liệu kế hoạch này).
2. `tests/verify_telemetry_accuracy.py` (Script kiểm chứng tự động).
3. `docs/TELEMETRY_ACCURACY_REPORT.md` (Báo cáo kết quả đo đạc nghiệm thu).
4. `docs/telemetry_accuracy_results.json` (Dữ liệu số đo thực nghiệm thô).
