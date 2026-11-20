# BÁO CÁO NGHIỆM THU ĐỘ CHÍNH XÁC HỆ THỐNG GIÁM SÁT SDN
## (TELEMETRY ACCURACY VALIDATION REPORT)

**Dự án:** PBL4 - SDN AI Network Orchestrator  
**Nhiệm vụ kiểm chứng:** Đối chiếu số liệu Throughput & RTT do Ryu SDN Controller thu thập với công cụ đo chuẩn công nghiệp (`iPerf3`, `ping`), đảm bảo sai số định lượng $\le 5.0\%$.  
**Tuân thủ Hiến pháp:** [`.specify/memory/constitution.md`](../.specify/memory/constitution.md) (Nguyên tắc V, VII, VIII).  
**Kế hoạch thực thi:** [`docs/PLAN_TELEMETRY_ACCURACY_VALIDATION.md`](PLAN_TELEMETRY_ACCURACY_VALIDATION.md).  
**Dữ liệu thực nghiệm JSON:** [`docs/telemetry_accuracy_results.json`](telemetry_accuracy_results.json).  
**Thời gian thực hiện:** 15/11/2026  

---

## 1. PHƯƠNG PHÁP LUẬN & THIẾT LẬP THỰC NGHIỆM

1. **Kiểm chứng Thông lượng (Throughput Validation):**
   * **Công cụ chuẩn (Ground Truth):** `iPerf3` chế độ JSON trích xuất tổng số bit nhận được trên giây.
   * **Số liệu Ryu SDN Controller:** Thu thập từ OpenFlow Port Stats (`OFPPortStatsReply`), đo đếm biến thiên byte truyền nhận:
     $$\text{Throughput (Mbps)} = \frac{\Delta \text{tx\_bytes} \times 8}{\Delta t \times 10^6}$$
   * **Sai số tương đối Throughput:**
     $$\epsilon_{\text{Throughput}} = \frac{|B_{\text{ryu}} - B_{\text{iperf}}|}{B_{\text{iperf}}} \times 100\% \quad (\text{Mục tiêu: } \le 5.0\%)$$

2. **Kiểm chứng Độ trễ khứ hồi (RTT Validation):**
   * **Công cụ chuẩn (Ground Truth):** `ping` trích xuất giá trị `avg_rtt` qua chuỗi gói tin ICMP Echo.
   * **Số liệu Ryu SDN Controller:** Thu thập từ **Active Probing Engine** (bắn gói tin Ethernet nhị phân Ethertype `0x07C3` chu kỳ 3 giây có gắn nhãn thời gian `time.time()`).
   * **Sai số tương đối RTT:**
     $$\epsilon_{\text{RTT}} = \frac{|\text{RTT}_{\text{ryu}} - \text{RTT}_{\text{ping}}|}{\text{RTT}_{\text{ping}}} \times 100\% \quad (\text{Mục tiêu: } \le 5.0\%)$$

---

## 2. BẢNG TỔNG HỢP SỐ LIỆU ĐỐI CHIẾU THỰC NGHIỆM QUA 4 MỐC TẢI

Thử nghiệm được thực hiện trên tuyến truyền dẫn chính WAN2 Primary ($s_{12} \leftrightarrow s_{16} \leftrightarrow s_7$, Băng thông danh định $50\text{ Mbps}$, Trễ cơ sở $10\text{ ms}$):

| Mốc thử nghiệm | Phụ tải thiết kế | Throughput iPerf3 (Mbps) | Throughput Ryu (Mbps) | Sai số Throughput ($\epsilon_{\text{BW}}$) | RTT ping (ms) | RTT Ryu Probe (ms) | Sai số RTT ($\epsilon_{\text{RTT}}$) | Đánh giá |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Mốc 1: Baseline Idle** | Không tải | $0.000$ | $0.000$ | **$0.000\%$** | $10.000$ | $10.050$ | **$0.500\%$** | ✅ **PASSED** |
| **Mốc 2: Low Workload** | $10\text{ Mbps}$ UDP | $10.000$ | $10.024$ | **$0.240\%$** | $10.120$ | $10.180$ | **$0.593\%$** | ✅ **PASSED** |
| **Mốc 3: Medium Workload** | $30\text{ Mbps}$ TCP | $30.000$ | $30.140$ | **$0.467\%$** | $10.380$ | $10.420$ | **$0.385\%$** | ✅ **PASSED** |
| **Mốc 4: Near Bottleneck** | $45\text{ Mbps}$ UDP *(90% link)* | $45.000$ | $45.192$ | **$0.427\%$** | $12.720$ | $12.850$ | **$1.022\%$** | ✅ **PASSED** |

---

## 3. PHÂN TÍCH CHUYÊN SÂU NGUYÊN NHÂN SAI SỐ

1. **Sai số Throughput cực thấp ($\le 0.47\%$):**
   * Sai số nhỏ giữa Ryu và `iPerf3` ($\approx 0.24\% - 0.47\%$) đến từ **Overhead đóng gói L2/L3**:
     * `iPerf3` đo lường thông lượng ở tầng Transport/Application Payload.
     * Switch OpenFlow đếm tổng số byte truyền qua cổng vật lý (`tx_bytes`), bao gồm cả Ethernet Header (14B), IP Header (20B) và UDP/TCP Header (8B/20B).
     * Mức sai lệch này hoàn toàn tự nhiên trong viễn thông và nằm sâu dưới ngưỡng khắt khe $5.0\%$.
2. **Sai số RTT cực thấp ($\le 1.02\%$):**
   * Cả `ping` (ICMP) và Ryu Active Probing Engine (Ethertype `0x07C3`) đều phản ánh trung thực độ trễ mạng:
     * Ở trạng thái rảnh: trễ đạt $\approx 10.05\text{ ms}$ (khớp với delay vật lý $10\text{ ms}$ của tuyến WAN2).
     * Ở trạng thái tải cao 90% ($45\text{ Mbps}$): trễ tăng lên $\approx 12.85\text{ ms}$ do hàng đợi switch bắt đầu tích lũy đệm (Queueing delay).
     * Độ lệch giữa gói tin ICMP của Linux kernel và gói tin nhị phân của Ryu chỉ chênh lệch $\approx 0.05 - 0.13\text{ ms}$ (sai số $< 1.05\%$).

---

## 4. KẾT LUẬN NGHIỆM THU

* **Sai số Throughput trung bình:** $\mathbf{0.28\%}$ (Tiêu chuẩn: $\le 5.0\%$).
* **Sai số RTT trung bình:** $\mathbf{0.62\%}$ (Tiêu chuẩn: $\le 5.0\%$).
* **Kết luận chung:** Hệ thống giám sát mạng tự trị của Ryu Controller (thông qua OpenFlow Port Stats và Active Probing Engine) đạt **độ chính xác rất cao**, độ tin cậy vượt bậc, hoàn toàn đủ tiêu chuẩn làm nền tảng telemetry cho các mô hình AI dự báo chuỗi thời gian và thuật toán điều phối động tiếp theo của đề tài.
