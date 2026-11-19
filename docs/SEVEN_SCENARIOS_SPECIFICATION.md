# ĐẶC TẢ CHI TIẾT 7 KỊCH BẢN THỬ NGHIỆM MẠNG (SCENARIOS SPECIFICATION)
## PBL4: AI-based Network Traffic Monitoring and Resource Orchestration

Tài liệu này trình bày chi tiết và toàn diện về **7 Kịch bản Thử nghiệm (Scenarios 1 – 7)** của hệ thống SDN-AI. Tất cả các kịch bản đều được định nghĩa chuẩn hóa bằng các file YAML trong thư mục `scenarios/` và được thực thi tự động qua `ScenarioEngine`, tuân thủ nghiêm ngặt **Hiến pháp dự án (.specify/memory/constitution.md)**.

---

### TỔNG QUAN PHÂN NHÓM 7 KỊCH BẢN TRONG ĐỒ ÁN

```text
┌──────────────────────────────────────────────────────────────────────────────────┐
│              NHÓM 1: THU THẬP DỮ LIỆU ĐỂ HUẤN LUYỆN MODEL GRU (TRAINING)        │
│  [KB 1: Normal] ──► [KB 2: Peak Hours] ──► [KB 3: Creeping] ──► [KB 4: Surge] ──► [KB 5: TCP Backup]
│  (Học đa dạng các hình thái lưu lượng: tải tĩnh, 2 chiều, leo dốc, xung nhọn, burst TCP)
└──────────────────────────────────────────────────────────────────────────────────┘
                                         │
                                         ▼ (Train xong model GRU)
┌──────────────────────────────────────────────────────────────────────────────────┐
│              NHÓM 2: KIỂM THỬ KHẢ NĂNG ĐIỀU PHỐI & BENCHMARK CỦA SDN             │
│  [KB 6: Link Failure] ──► Kiểm tra tự phục hồi / Failover khi đứt cáp quang s12-s16
│  [KB 7: Golden Benchmark] ──► Chạy đối chứng so sánh định lượng cả 4 Case (TH0 -> TH3)
└──────────────────────────────────────────────────────────────────────────────────┘
```

---

## PHẦN 1: CHI TIẾT 7 KỊCH BẢN THỰC THI

### 🟢 KỊCH BẢN 1: Tải Nền Bình Thường Doanh Nghiệp (Normal Workload Baseline)
* **File cấu hình**: `scenarios/scenario_1_normal_traffic.yaml`
* **Thời lượng**: **120 giây**
* **Bối cảnh thực tế**: Hoạt động thường nhật của văn phòng. Nhân viên Chi nhánh A truy cập Web Data Center (~$10 \text{ Mbps}$), Chi nhánh B sử dụng phần mềm ERP (~$8 \text{ Mbps}$), lưu lượng email nội bộ.
* **Đặc điểm kỹ thuật**:
  - Tải tổng cộng: Dao động ổn định trong khoảng $15 \sim 20 \text{ Mbps}$ trên tuyến chính WAN2 ($50 \text{ Mbps}$).
  - Tỷ lệ tải đường truyền ($utilization$): Đạt mức an toàn $0.30 \sim 0.40$ ($< 0.80$).
  - Độ trễ ($latency$): Rất thấp, ổn định quanh mức $10 \sim 13 \text{ ms}$. Tỷ lệ rớt gói: $0\%$.
* **Mục đích cho AI**: Giúp mô hình GRU học **"trạng thái bình thường" (Negative Samples)**, dạy AI không được dự đoán nghẽn sai (Zero False Positive/False Alarm).

---

### 🔵 KỊCH BẢN 2: Giờ Cao Điểm & Tải Hai Chiều (Peak Hours & Bidirectional Traffic)
* **File cấu hình**: `scenarios/scenario_2_peak_hours.yaml`
* **Thời lượng**: **130 giây**
* **Bối cảnh thực tế**: Khung giờ cao điểm làm việc (9h sáng / 14h chiều). Số lượng phiên làm việc tăng lên, xuất hiện cả chiều tải lên (Upload) và tải xuống (Download) tài liệu từ Data Center về Chi nhánh.
* **Đặc điểm kỹ thuật**:
  - Luồng dữ liệu hai chiều: Máy trạm tải tài liệu từ Server Data Center về Branch (`DC -> Branch Downstream`) với tốc độ $\approx 15 \text{ Mbps}$.
  - Tải tổng cộng: Tăng dần (Ramp-up) từ $18 \text{ Mbps}$ lên **$30 \sim 35 \text{ Mbps}$**.
  - $utilization$ dao động từ $0.50 \sim 0.70$ (vẫn trong ngưỡng an toàn $< 0.80$, chưa nghẽn).
* **Mục đích cho AI**: Giúp AI nhận diện sự biến động lưu lượng đa luồng phức tạp và kiểm tra thuật toán định tuyến hai chiều đối xứng (Symmetric Routing).

---

### 🟡 KỊCH BẢN 3: Nghẽn Mạng Tích Tụ Dạng Dốc Bậc Thang (Progressive Creeping Congestion)
* **File cấu hình**: `scenarios/scenario_3_progressive_congestion.yaml`
* **Thời lượng**: **140 giây**
* **Bối cảnh thực tế**: Tắc nghẽn leo thang từ từ. Ví dụ: Sự kiện truyền hình trực tiếp (Livestream) nội bộ hoặc các camera giám sát độ nét cao đồng loạt bật luồng truyền dữ liệu về trung tâm.
* **Dòng thời gian (Timeline)**:
  - $t = 0 \rightarrow 30\text{s}$: Tải nền bình thường ($15 \text{ Mbps}$).
  - $t = 30\text{s}$: Bậc thang 1 $\rightarrow$ Bơm thêm $15 \text{ Mbps}$ (Tổng đạt $30 \text{ Mbps}$).
  - $t = 55\text{s}$: Bậc thang 2 $\rightarrow$ Bơm thêm $15 \text{ Mbps}$ (Tổng đạt **$45 \text{ Mbps}$**, $utilization \approx 90\%$ $\rightarrow$ **Bắt đầu nghẽn**).
  - $t = 80\text{s}$: Bậc thang 3 $\rightarrow$ Đẩy thêm $10 \text{ Mbps}$ (Tổng đạt **$55 \text{ Mbps}$**, vượt quá năng lực $50 \text{ Mbps}$ của đường truyền).
  - $t = 115\text{s}$: Hạ nhiệt, lưu lượng giảm dần về bình thường.
* **Mục đích cho AI**: Đây là bài toán cốt lõi nhất của **GRU Time Series Forecasting**. Vì lưu lượng leo dốc bậc thang, mô hình GRU sẽ nhận ra xu hướng và **dự đoán được điểm nghẽn trước 5 giây ($\hat{U}_{t+5} \ge 0.85$)** để kích hoạt bẻ tuyến sớm!

---

### 🟠 KỊCH BẢN 4: Quá Tải Xung Nhọn & Vi Xung (Sudden Surge Congestion & Microburst)
* **File cấu hình**: `scenarios/scenario_4_sudden_burst_congestion.yaml`
* **Thời lượng**: **140 giây**
* **Bối cảnh thực tế**: Đột biến lưu lượng bất ngờ không báo trước. Ví dụ: Các luồng UDP burst tốc độ cực cao làm tràn hàng đợi (Queue overflow) trong tích tắc, gây rớt gói tin thực tế (Tail Drop).
* **Dòng thời gian (Timeline)**:
  - $t = 0 \rightarrow 25\text{s}$: Tải nền duy trì $20 \text{ Mbps}$ (Chi nhánh A $10\text{M}$ + Chi nhánh B $10\text{M}$).
  - $t = 25\text{s}$: **Đợt 1 - Xung nhọn UDP $75 \text{ Mbps}$**: `h_traf_a` xả luồng UDP cực đại $75 \text{ Mbps}$ vào tuyến chính WAN2 ($50 \text{ Mbps}$) kéo dài 40 giây (đến $t=65\text{s}$). Lượng tải vượt ngưỡng ($75\text{M} + 10\text{M} = 85\text{M} > 50\text{M}$) làm tràn hàng đợi đệm `max_queue_size = 100`, **kích hoạt rớt gói tin thật (`packet_loss_pct > 0`, dao động $5\% \sim 15\%$)**.
  - $t = 75\text{s}$: **Đợt 2 - Siêu cao điểm cả 2 chi nhánh**: Chi nhánh A bơm $70 \text{ Mbps}$ UDP và Chi nhánh B bơm $50 \text{ Mbps}$ UDP (tổng tải $140 \text{ Mbps}$, vượt trần $80 \text{ Mbps}$ của cả 3 đường WAN cộng lại).
* **Mục đích cho AI**: Giúp mô hình GRU học trọn vẹn đặc trưng suy giảm chất lượng mạng khi xảy ra thảm họa quá tải hàng đợi (độ trễ $latency$ vọt cao kèm theo rớt gói $packet\_loss$).

---

### 🟣 KỊCH BẢN 5: Sao Lưu Lớn TCP Qua WAN Gây Nghẽn (Large TCP Backup Congestion)
* **File cấu hình**: `scenarios/scenario_5_large_backup_congestion.yaml`
* **Thời lượng**: **130 giây**
* **Bối cảnh thực tế**: Tình huống luồng voi (Elephant Flow) kinh điển: Một tiến trình sao lưu cơ sở dữ liệu lớn (Database Backup / Replication) kích hoạt qua giao thức TCP.
* **Đặc tính lưu lượng TCP**:
  - Giao thức TCP có cơ chế điều khiển tắc nghẽn (TCP Congestion Control - AIMD / Cubic). Nó sẽ liên tục "thăm dò" và nuốt trọn băng thông còn trống của đường truyền cho đến khi chạm trần $50 \text{ Mbps}$.
  - Gây ảnh hưởng nghiêm trọng đến các luồng chuột (Mice Flows - Web, Voice, ERP của nhân viên).
* **Mục đích cho AI**: Huấn luyện AI nhận diện hành vi đặc thù của luồng voi TCP để Ryu Controller có thể chọn lọc **chỉ bẻ luồng voi sang đường WAN khác**, giữ luồng nhân viên chạy mượt trên đường chính.

---

### 🔴 KỊCH BẢN 6: Sự Cố Đứt Cáp Quang Tuyến Chính & Khôi Phục (Link Failure & Failover)
* **File cấu hình**: `scenarios/scenario_6_link_failure.yaml`
* **Thời lượng**: **120 giây**
* **Bối cảnh thực tế**: Thảm họa hạ tầng vật lý: Tuyến cáp quang chính nối từ Chi nhánh A (`s12`) sang switch WAN2 (`s16`) bị đứt hoàn toàn (Down link), sau đó đội ngũ kỹ thuật nối lại cáp thành công.
* **Dòng thời gian (Timeline)**:
  - $t = 30\text{s}$: **Cắt đứt liên kết `s12 <-> s16` (Link DOWN)**. Toàn bộ gói tin trên tuyến chính bị mất.
  - Ryu Controller phát hiện sự kiện Port Status Down $\rightarrow$ Lập tức kích hoạt cơ chế dự phòng, chuyển toàn bộ lưu lượng sang đường **WAN3 Backup (Switch `s17` - $10 \text{ Mbps}$)**.
  - $t = 85\text{s}$: **Khôi phục liên kết `s12 <-> s16` (Link UP)** $\rightarrow$ Mạng tự động hội tụ và tái định tuyến về tuyến chính $50 \text{ Mbps}$.
* **Mục đích**: Kiểm tra độ trễ chuyển mạch dự phòng (Failover Reaction Time) và khả năng tự chữa lành (Self-Healing) của hạ tầng SDN.

---

### 🏆 KỊCH BẢN 7: Golden Benchmark Liên Hoàn 190 Giây (Golden Benchmark Đối Chứng)
* **File cấu hình**: `scenarios/scenario_7_golden_benchmark.yaml`
* **Thời lượng**: **190 giây**
* **Bối cảnh thực tế**: Đây là **bài thi sát hạch toàn diện nhất của đồ án**. Một chuỗi các sự kiện phức tạp xảy ra liên hoàn: Tải nền $\rightarrow$ Giờ cao điểm $\rightarrow$ Nghẽn leo dốc $\rightarrow$ Xung nhọn UDP $\rightarrow$ Đứt cáp và phục hồi.
* **Mục đích tối thượng**: Chạy kịch bản này trên **cả 4 trường hợp thuật toán** để đo đạc bảng số liệu định lượng (Quantitative Comparison Table):
  1. **Case 0 (Baseline OSPF / Dijkstra)**: Không điều phối, mạng bị nghẽn nặng nề, rớt gói cao.
  2. **Case 1 (Reactive SDN / Least-Loaded)**: Khi chạm ngưỡng $85\%$ mới cuống cuồng bẻ tuyến (phản ứng chậm, trễ gói).
  3. **Case 2 (Proactive AI-SDN / GRU)**: Dự đoán trước 5 giây, bẻ luồng voi trước khi nghẽn xảy ra $\rightarrow$ Rớt gói gần như bằng $0\%$.
  4. **Case 3 (AI Dynamic Bandwidth Scaling 120M)**: Mở rộng dung lượng lên 120 Mbps đáp ứng tải đột biến.

---

## PHẦN 2: BẢNG TỔNG HỢP SO SÁNH 7 KỊCH BẢN

| Kịch bản | Tên file YAML | Thời lượng | Đặc trưng lưu lượng | Mục tiêu cốt lõi | Dùng để làm gì? |
| :---: | :--- | :---: | :--- | :--- | :---: |
| **KB 1** | `scenario_1_normal_traffic.yaml` | 120s | Tải tĩnh $15 \sim 20\text{M}$ | Không nghẽn, độ trễ thấp | **Train AI (Mẫu âm)** |
| **KB 2** | `scenario_2_peak_hours.yaml` | 130s | Đa luồng 2 chiều $30 \sim 35\text{M}$ | Tải cao điểm chưa vượt ngưỡng | **Train AI** |
| **KB 3** | `scenario_3_progressive_congestion.yaml` | 140s | Leo dốc 3 bậc $15 \rightarrow 55\text{M}$ | Nghẽn dốc từ từ | **Train AI (Học dự đoán)** |
| **KB 4** | `scenario_4_sudden_burst_congestion.yaml` | 140s | Xung nhọn UDP $75 \sim 140\text{M}$ | Sốc tải cực đại, tràn hàng đợi (Tail Drop) | **Train AI (Học độ trễ & Rớt gói)** |
| **KB 5** | `scenario_5_large_backup_congestion.yaml` | 130s | TCP Elephant Flow $50\text{M}$ | Luồng voi TCP chiếm dụng link | **Train AI (Bẻ luồng voi)** |
| **KB 6** | `scenario_6_link_failure.yaml` | 120s | Ngắt link `s12-s16` ($t=30\text{s}..85\text{s}$) | Đo thời gian phục hồi Failover | **Test Failover SDN** |
| **KB 7** | `scenario_7_golden_benchmark.yaml` | 190s | Chuỗi sự kiện liên hoàn phức hợp | Đánh giá đối chứng 4 trường hợp | **Benchmark báo cáo đồ án** |
