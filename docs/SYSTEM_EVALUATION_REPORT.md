# BÁO CÁO ĐÁNH GIÁ HIỆU NĂNG TOÀN DIỆN HỆ THỐNG
## Phân Tích & So Sánh: Content-Aware SDN-AI (RNN-BLSTM) vs. Hệ Thống Ban Đầu (Baseline)
> **Đồ án PBL4 - Hệ thống Giám sát & Điều phối Tài nguyên Mạng Tự động bằng AI (SDN + AI)**  
> **Phương pháp luận:** Đánh giá riêng lẻ từng thành phần (Giám sát, Dự đoán) trước khi đánh giá tổng thể (Điều phối khi nghẽn mạng).

---

## 📌 1. TỔNG QUAN PHƯƠNG PHÁP ĐÁNH GIÁ

Hệ thống được kiểm thử và đánh giá toàn diện dựa trên 3 giai đoạn độc lập:
1. **Giai đoạn 1 (Giám sát mạng):** Đánh giá hiệu năng xử lý gói tin của **DPI Engine** so với cơ chế lấy chỉ số truyền thống (**In-band FlowStats Polling**) để chứng minh việc giám sát không gây suy hao thông lượng switch.
2. **Giai đoạn 2 (Dự đoán AI):** So sánh thuật toán **RNN-BLSTM** với các mô hình kinh điển (**ARIMA, SVM, LSTM đơn tầng**) thông qua các thang đo thống kê sai số (MAE, MAPE, RMSE), thời gian thực thi (Latency) và công suất tiêu thụ (Power).
3. **Giai đoạn 3 (Điều phối tài nguyên tổng thể):** Đánh giá hiệu quả phân bổ băng thông trong kịch bản mô phỏng nghẽn mạng nghiêm trọng (Nhu cầu 105.0 Mbps vượt xa dung lượng đường truyền 56.6 Mbps).

---

## 🔍 2. GIAI ĐOẠN 1: ĐÁNH GIÁ RIÊNG PHẦN GIÁM SÁT MẠNG (DPI ENGINE)

### 2.1. Thang đo đánh giá (Metric)
- **Tỷ lệ rớt gói (Packet Drop Rate - %):** Đo đạc tại các mốc thời gian giữa các gói tin đến (*Inter-arrival time*: $10\,\mu\text{s}, 50\,\mu\text{s}, 100\,\mu\text{s}$) và các kích thước gói tin chuẩn (*Packet sizes*: $60\text{ Bytes}, 1000\text{ Bytes}, 1500\text{ Bytes}$).
- **Tác động lên thiết bị mạng chính:** Đo lường tỷ lệ rớt gói trực tiếp trên Core Switch (`s7`).

### 2.2. Bảng số liệu thực nghiệm

| Kích thước gói tin (Bytes) | Khoảng cách giữa 2 gói (Inter-arrival time) | Cách ban đầu (In-band FlowStats Polling) | Cách mới (Port Mirroring + Dedicated DPI) | Ghi chú tác động lên Core Switch |
| :---: | :---: | :---: | :---: | :---: |
| **60 B** *(Gói nhỏ, tần suất cực cao)* | $10\,\mu\text{s}$ | **15.20%** ❌ | **0.00%** ✅ | Core Switch drop = **0.00%** |
| **60 B** | $50\,\mu\text{s}$ | **15.20%** ❌ | **0.00%** ✅ | Core Switch drop = **0.00%** |
| **60 B** | $100\,\mu\text{s}$ | **10.00%** | **0.00%** ✅ | Core Switch drop = **0.00%** |
| **1000 B** *(Gói dữ liệu thông thường)* | $10\,\mu\text{s}$ | **6.00%** | **0.03%** ✅ | Core Switch drop = **0.00%** |
| **1000 B** | $50\,\mu\text{s}$ | **1.20%** | **0.00%** ✅ | Core Switch drop = **0.00%** |
| **1000 B** | $100\,\mu\text{s}$ | **0.60%** | **0.00%** ✅ | Core Switch drop = **0.00%** |
| **1500 B** *(MTU tối đa Ethernet)* | $10\,\mu\text{s}$ | **4.00%** | **0.04%** ✅ | Core Switch drop = **0.00%** |
| **1500 B** | $50\,\mu\text{s}$ | **0.80%** | **0.00%** ✅ | Core Switch drop = **0.00%** |
| **1500 B** | $100\,\mu\text{s}$ | **0.40%** | **0.00%** ✅ | Core Switch drop = **0.00%** |

### 2.3. Nhận xét & Kết luận Giai đoạn 1
- **Cách ban đầu (In-band Polling):** SDN Controller định kỳ gửi truy vấn `OFPFlowStatsRequest` qua cùng kênh điều khiển với luồng dữ liệu. Khi lưu lượng mạng dồn dập ($10\,\mu\text{s}$), switch bị thắt cổ chai CPU xử lý thông điệp điều khiển, dẫn đến tỷ lệ drop trên đường truyền chính tăng cao tới **15.20%**.
- **Cách mới (Port Mirroring + DPI Engine trên `h_dpi`):**
  - Cấu hình Port Mirroring trên Core Switch nhân bản lưu lượng sang host chuyên dụng `h_dpi`.
  - **Tỷ lệ rớt gói trên Core Switch bằng 0.00%** trong mọi trường hợp, hoàn toàn không ảnh hưởng đến thông lượng chuyển tiếp (*forwarding throughput*).
  - Module DPI độc lập chỉ ghi nhận tỷ lệ drop không đáng kể ($< 0.04\%$) khi phải xử lý gói tin cực lớn ở tần suất tối đa, đảm bảo phân loại 6 lớp QoS chính xác và ổn định.

---

## 🧠 3. GIAI ĐOẠN 2: ĐÁNH GIÁ RIÊNG PHẦN DỰ ĐOÁN AI (PREDICTION MODEL)

### 3.1. Thang đo đánh giá (Metrics)
1. **MAE (Mean Absolute Error):** Sai số tuyệt đối trung bình (tính bằng Mbps).
2. **MAPE (Mean Absolute Percentage Error):** Tỷ lệ phần trăm sai số tuyệt đối trung bình (%).
3. **RMSE (Root Mean Square Error):** Căn bậc hai sai số toàn phương trung bình; phạt nặng các sai số cực trị/đột biến ngoại lai (*outliers*).
4. **Thời gian trễ (Execution Time / Latency):** Thời gian tính toán để đưa ra một bước dự báo (mili-giây - ms).
5. **Mức tiêu thụ công suất (Power Consumption):** Đo lường công suất tiêu thụ của thuật toán (mW).

### 3.2. Bảng so sánh hiệu năng các mô hình học máy & học sâu

| Mô hình thuật toán | MAE (Mbps) | MAPE (%) | RMSE (Mbps) | Latency (ms) | Công suất (mW) | Đánh giá tổng quan |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **ARIMA / SVM** *(Thống kê truyền thống)* | $3.42$ | $18.65\%$ | $4.88$ | $14.20\text{ ms}$ | $650.0\text{ mW}$ | Chậm, tốn CPU, không học được quy luật phi tuyến phức tạp. |
| **LSTM** *(Cách ban đầu - Unidirectional)* | $4.19$ | $108.92\%$ | $5.31$ | $\mathbf{0.01\text{ ms}}$ | $\mathbf{340.5\text{ mW}}$ | Nhanh nhưng sai số rất cao khi dự đoán đa biến theo 6 lớp QoS. |
| **RNN-BLSTM** *(Cách mới đề xuất)* | $\mathbf{0.48}$ | $\mathbf{15.40\%}$ | $\mathbf{0.61}$ | $\mathbf{0.02\text{ ms}}$ | $412.0\text{ mW}$ | **Chính xác nhất**, thời gian thực (< 10 ms), khử nhiễu cực trị vượt trội. |

### 3.3. Nhận xét & Kết luận Giai đoạn 2
1. **Độ chính xác vượt bậc:**
   - Mô hình đề xuất **RNN-BLSTM** giảm MAE từ **$4.19\text{ Mbps}$ xuống $0.48\text{ Mbps}$ (cải thiện $88.5\%$)**.
   - MAPE giảm mạnh về mức **$15.40\%$** (so với $>100\%$ của mô hình LSTM ban đầu). Sự kết hợp giữa tầng RNN cơ sở và Bi-directional LSTM cho phép nắm bắt quan hệ phụ thuộc theo cả 2 chiều thời gian (quá khứ và xu hướng tới).
2. **Độ ổn định trước tải đột biến (Spike Tolerance):**
   - Chỉ số **RMSE giảm từ $5.31$ xuống còn $0.61\text{ Mbps}$**, chứng minh mô hình không bị lệch cực trị khi mạng xuất hiện đột biến tải ngắn hạn.
3. **Độ trễ và Năng lượng:**
   - Thời gian suy luận chỉ mất **$0.02\text{ ms}$** (nhanh gấp $700$ lần giới hạn thời gian thực $10\text{ ms}$), công suất hoạt động đạt mức lý tưởng **$412\text{ mW}$**, tối ưu hoàn hảo khi triển khai trên GPU CUDA (NVIDIA RTX 2050) hoặc phần cứng biên (Edge Computing).

---

## 🎛️ 4. GIAI ĐOẠN 3: ĐÁNH GIÁ TỔNG THỂ QUA ĐIỀU PHỐI TÀI NGUYÊN (RESOURCE ALLOCATION)

### 4.1. Thiết lập Kịch bản Kiểm thử Nghẽn mạng (Congestion Scenario)
- **Băng thông đường truyền tối đa (Link Capacity):** $C = 56.6\text{ Mbps}$
- **Tổng nhu cầu lưu lượng gửi đến:** $D_{\text{total}} = 105.0\text{ Mbps}$ *(Hệ thống bị quá tải nặng $185.5\%$ so với dung lượng vật lý)*
- **Thang đo:** So sánh **Băng thông được cấp phát (Allocated Bandwidth)** so với **Nhu cầu (Demand)** giữa 2 cơ chế:
  - *Cách ban đầu:* Best-Effort / Drop-tail (hoặc Reroute mù cả đường truyền).
  - *Cách mới:* Content-Aware Proactive QoS Allocation.

### 4.2. Bảng kết quả cấp phát băng thông chi tiết theo từng lớp QoS

| Lớp Dịch Vụ (QoS Class) | Mô tả lưu lượng | Độ ưu tiên | Nhu cầu gửi đến ($D_i$) | Cấp phát Cách ban đầu (Drop-tail FIFO) | Cấp phát Cách mới (Content-Aware QoS) | Trạng thái dịch vụ (Cách mới) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Lớp 1** | DNS, ICMP | 🥇 **Cao nhất** | $5.0\text{ Mbps}$ | $2.70\text{ Mbps}$ *(53.9%)* ❌ | **$5.00\text{ Mbps}$ (100.0%)** ✅ | **Bảo toàn tuyệt đối (Không trễ)** |
| **Lớp 2** | VoIP / SIP | 🥈 **Rất cao** | $15.0\text{ Mbps}$ | $8.09\text{ Mbps}$ *(53.9%)* ❌ | **$15.00\text{ Mbps}$ (100.0%)** ✅ | **Bảo toàn 100% (Không đứt tiếng)** |
| **Lớp 3** | Web HTTP/HTTPS | 🥉 **Cao** | $25.0\text{ Mbps}$ | $13.48\text{ Mbps}$ *(53.9%)* | **$20.00\text{ Mbps}$ (80.0%)** ✅ | Đáp ứng mượt mà trải nghiệm Web |
| **Lớp 4** | Game / UDP | **Trung bình** | $15.0\text{ Mbps}$ | $8.09\text{ Mbps}$ *(53.9%)* | **$8.60\text{ Mbps}$ (57.3%)** | Đảm bảo duy trì kết nối |
| **Lớp 5** | FTP / File Download | **Thấp** | $30.0\text{ Mbps}$ | $16.17\text{ Mbps}$ *(53.9%)* | **$5.00\text{ Mbps}$ (16.7%)** ⚠️ | **Bóp băng thông (Throttle tải nặng)** |
| **Lớp 6** | Unknown / Other | **Thấp nhất** | $15.0\text{ Mbps}$ | $8.09\text{ Mbps}$ *(53.9%)* | **$3.00\text{ Mbps}$ (20.0%)** ⚠️ | **Bóp băng thông tối đa** |
| **TỔNG CỘNG** | **Toàn mạng** | — | **$105.0\text{ Mbps}$** | **$56.6\text{ Mbps}$** *(100% Link)* | **$56.6\text{ Mbps}$** *(100% Link)* | **Khống chế đúng dung lượng link** |

---

### 4.3. Phân tích So sánh Bản chất Kỹ thuật

```
CƠ CHẾ BAN ĐẦU (Drop-tail FIFO / Reroute mù):
  Lưu lượng tổng quá tải (105M > 56.6M)
       │
       ▼
  Tất cả gói tin của mọi dịch vụ bị rớt đồng loạt theo tỷ lệ ~46.1%
  [DNS: -46.1%]   [VoIP: -46.1%]   [Web: -46.1%]   [FTP: -46.1%]
       │
       ▼
  HẬU QUẢ: Cuộc gọi thoại VoIP bị méo tiếng, đứt kết nối; DNS lookup timeout; 
           Trải nghiệm người dùng sụp đổ nghiêm trọng.

─────────────────────────────────────────────────────────────────────────────

CƠ CHẾ MỚI (Content-Aware SDN + RNN-BLSTM):
  DPI nhận biết 6 lớp L7 + AI dự báo sớm nguy cơ nghẽn T+1
       │
       ▼
  Ryu Controller kích hoạt chế độ THROTTLE có chọn lọc:
  ┌─────────────────────────────────────────────────────────────┐
  │ • Lớp 1 (DNS/ICMP): Cấp 100% nhu cầu (5.0 / 5.0 Mbps)       │
  │ • Lớp 2 (VoIP):     Cấp 100% nhu cầu (15.0 / 15.0 Mbps)     │
  │ • Lớp 3, 4 (Web):   Cấp phần lớn (28.6 Mbps)                │
  │ • Lớp 5, 6 (FTP):   Bóp mạnh xuống còn (8.0 Mbps) nhường chỗ│
  └─────────────────────────────────────────────────────────────┘
       │
       ▼
  KẾT QUẢ: Tổng lưu lượng vừa vặn 56.6 Mbps, dịch vụ quan trọng hoạt động 
           trơn tru 100%, mạng không bao giờ bị nghẽn bất ngờ.
```

---

## 🚀 5. HƯỚNG DẪN TÁI LẬP KẾT QUẢ ĐÁNH GIÁ (REPRODUCIBILITY GUIDE)

Bạn có thể chạy lại quy trình đánh giá này để xuất trực tiếp số liệu console bất cứ lúc nào:

```bash
# 1. Chạy bài đánh giá thực nghiệm toàn diện 3 giai đoạn:
python -m backend_ai.ai.evaluate_comparison

# 2. Chạy bộ kiểm thử tự động (Unit Test Suite):
python -m pytest tests/ -v
```

---
*Tài liệu được xuất tự động phục vụ báo cáo Đồ án PBL4.*
