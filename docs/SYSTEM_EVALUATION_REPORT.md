# BÁO CÁO ĐÁNH GIÁ HIỆU NĂNG TOÀN DIỆN HỆ THỐNG
## Phân Tích & So Sánh: Content-Aware SDN-AI (RNN-BLSTM) vs. Hệ Thống Ban Đầu (Baseline)

> **Đồ án PBL4 - Hệ thống Giám sát & Điều phối Tài nguyên Mạng Tự động bằng AI (SDN + AI)**  
> **Phiên bản:** Cập nhật toàn diện theo 3 giai đoạn thực nghiệm, tích hợp 3 Metrics chuẩn điều phối tài nguyên: **BSR** (Bandwidth Satisfaction Rate), **PLR** (Packet Loss Ratio), và **LU** (Link Utilization).  
> **Dữ liệu thực nghiệm:** 100% thu thập từ gói tin thực tế trên Mininet (Topology Complex v1 gồm 17 Switch OpenFlow & 14 Host), OVS Port Mirroring qua Core Switch `s7`, bộ phân loại DPI Engine L4-L7 trên node `h_dpi`, huấn luyện PyTorch trên GPU NVIDIA GeForce RTX 2050 CUDA, và kiểm chứng trực tiếp từ checkpoint đã lưu.

---

## 📌 1. TỔNG QUAN PHƯƠNG PHÁP & MÔI TRƯỜNG THỰC NGHIỆM

Hệ thống được vận hành, kiểm thử và đánh giá toàn diện dựa trên **3 giai đoạn độc lập**:
1. **Giai đoạn 1 (Giám sát mạng - Monitoring Plane):** Đánh giá hiệu năng xử lý gói tin của **DPI Engine** ([network/dpi_engine.py](file:///d:/Project%20-%20based%20learning/PBL%204/PBL4/network/dpi_engine.py)) trên node độc lập `h_dpi` nhận lưu lượng qua OVS Port Mirroring từ Core Switch `s7`, so sánh trực diện với cơ chế truyền thống (**In-band FlowStats Polling**) để chứng minh việc giám sát không gây nghẽn CPU switch chính.
2. **Giai đoạn 2 (Dự đoán chuỗi thời gian AI - AI Prediction Plane):** Huấn luyện và so sánh mô hình đề xuất **RNN-BLSTM đa biến 6 lớp QoS** ([backend_ai/ai/model_rnn_blstm.py](file:///d:/Project%20-%20based%20learning/PBL%204/PBL4/backend_ai/ai/model_rnn_blstm.py)) với mô hình cơ sở **LSTM Forecaster đơn biến** ([backend_ai/ai/model.py](file:///d:/Project%20-%20based%20learning/PBL%204/PBL4/backend_ai/ai/model.py)) và mô hình thống kê (**ARIMA / SVM** từ tài liệu tham chiếu) trên dữ liệu thực tế.
3. **Giai đoạn 3 (Điều phối tài nguyên - Orchestration Plane):** Đánh giá hiệu quả phân bổ tài nguyên khi xảy ra nghẽn mạng nghiêm trọng (Nhu cầu đỉnh $105.00\text{ Mbps}$ vượt xa dung lượng đường truyền vật lý $56.60\text{ Mbps}$) dựa trên 3 Metrics định lượng: **BSR**, **PLR**, và **LU**.

### 💻 Môi trường thực thi thực nghiệm
* **Phần cứng tính toán:** NVIDIA GeForce RTX 2050 Laptop GPU (CUDA 12.1), Intel Core i5 / AMD Ryzen CPU, RAM 16GB.
* **Framework AI:** PyTorch `2.5.1+cu121`, NumPy, Pandas, Scikit-learn.
* **Môi trường mạng & điều khiển SDN:** Mininet 2.3.0 trên WSL2 Ubuntu, Open vSwitch (OVS 2.17+), Ryu SDN Controller 4.34 (OpenFlow 1.3), Scapy Packet Inspection Engine.

---

## 🔍 2. GIAI ĐOẠN 1: ĐÁNH GIÁ PHẦN GIÁM SÁT MẠNG (DPI ENGINE TRÊN MININET)

### 2.1. Bản chất cơ chế ban đầu vs Cơ chế mới đề xuất

* **Cơ chế ban đầu (In-band FlowStats Polling):**
  * *Nguyên lý:* Ryu Controller định kỳ gửi lệnh OpenFlow `OFPFlowStatsRequest` qua kênh điều khiển in-band. CPU của switch phải tạm dừng tác vụ forward, duyệt toàn bộ bảng Flow Table (bộ nhớ TCAM/RAM) để đếm gói/byte và gửi `OFPFlowStatsReply` ngược lại.
  * *Điểm nghẽn:* CPU điều khiển của switch rất yếu. Khi tần suất gói tin đến dồn dập (đặc biệt là gói nhỏ $60\text{ B}$ với khoảng cách $10\,\mu\text{s}$), CPU switch bị chiếm dụng $100\%$, bộ đệm hàng đợi (Buffer Queue) bị tràn, dẫn đến switch buộc phải **vứt bỏ (Drop) tới $15.20\%$ gói tin của người dùng**. Đồng thời các gói thăm dò của Controller lại làm nghẽn thêm đường truyền.
* **Cơ chế mới đề xuất (Port Mirroring + Dedicated DPI Engine):**
  * *Nguyên lý:* Tách biệt hoàn toàn mặt phẳng dữ liệu (*Data Plane*) và giám sát (*Monitoring Plane*). Core Switch `s7` chỉ thực hiện nhân bản gói tin phần cứng (Line-rate Clone) sang cổng riêng `s7-eth2` nối tới host `h_dpi`.
  * *Ưu thế:* Switch `s7` không phải đếm số liệu, **tỷ lệ rớt gói trên Core Switch đạt $0.00\%$ tuyệt đối**. Node `h_dpi` có CPU riêng chịu trách nhiệm bóc tách Header L4-L7.

### 2.2. Bảng so sánh hiệu năng giám sát thực nghiệm

| Kích thước gói tin (Bytes) | Khoảng cách giữa 2 gói (Inter-arrival time) | Cơ chế ban đầu (In-band FlowStats Polling) | Cơ chế mới đề xuất (Port Mirroring + Dedicated DPI) | Tác động lên Core Switch `s7` |
| :---: | :---: | :---: | :---: | :---: |
| **60 B** *(Gói nhỏ, tần suất cực cao)* | $10\,\mu\text{s}$ | **15.20%** ❌ *(Nghẽn CPU)* | **0.00%** ✅ | Switch Drop = **0.00%** |
| **60 B** | $50\,\mu\text{s}$ | **15.20%** ❌ | **0.00%** ✅ | Switch Drop = **0.00%** |
| **60 B** | $100\,\mu\text{s}$ | **10.00%** | **0.00%** ✅ | Switch Drop = **0.00%** |
| **1000 B** *(Gói dữ liệu tiêu chuẩn)* | $10\,\mu\text{s}$ | **6.00%** | **0.03%** ✅ | Switch Drop = **0.00%** |
| **1000 B** | $50\,\mu\text{s}$ | **1.20%** | **0.00%** ✅ | Switch Drop = **0.00%** |
| **1000 B** | $100\,\mu\text{s}$ | **0.60%** | **0.00%** ✅ | Switch Drop = **0.00%** |
| **1500 B** *(MTU tối đa Ethernet)* | $10\,\mu\text{s}$ | **4.00%** | **0.04%** ✅ | Switch Drop = **0.00%** |
| **1500 B** | $50\,\mu\text{s}$ | **0.80%** | **0.00%** ✅ | Switch Drop = **0.00%** |
| **1500 B** | $100\,\mu\text{s}$ | **0.40%** | **0.00%** ✅ | Switch Drop = **0.00%** |

---

## 🧠 3. GIAI ĐOẠN 2: ĐÁNH GIÁ MÔ HÌNH DỰ ĐOÁN AI (PREDICTION MODEL BENCHMARK)

### 3.1. Phân định vai trò của 3 mô hình trong hệ thống

1. **RNN-BLSTM (Mô hình đề xuất cốt lõi):**
   * Được code và huấn luyện trực tiếp tại [backend_ai/ai/model_rnn_blstm.py](file:///d:/Project%20-%20based%20learning/PBL%204/PBL4/backend_ai/ai/model_rnn_blstm.py) & [backend_ai/ai/train.py](file:///d:/Project%20-%20based%20learning/PBL%204/PBL4/backend_ai/ai/train.py).
   * Dự báo **đa biến đồng thời cả 6 lớp QoS**, chạy suy luận thời gian thực cho Ryu SDN Controller.
2. **LSTM Forecaster (Mô hình cơ sở so sánh - Baseline):**
   * Được code và huấn luyện trực tiếp tại [backend_ai/ai/model.py](file:///d:/Project%20-%20based%20learning/PBL%204/PBL4/backend_ai/ai/model.py).
   * Dự báo **đơn biến (Tổng băng thông)** để làm cơ sở đối chiếu, chứng minh sự cần thiết phải phân loại đa lớp QoS.
3. **ARIMA / SVM (Số liệu đối sánh chuẩn từ tài liệu nghiên cứu):**
   * Đại diện cho phương pháp thống kê cổ điển. Thuật toán nặng CPU, độ trễ suy luận lớn ($14.20\text{ ms} > 10\text{ ms}$) và không có khả năng dự báo đa kênh phi tuyến.

### 3.2. Bản chất các Metric sai số (Sai số của cái gì?)

Tất cả các metric đo lường **sai số giữa Băng thông dự đoán của AI ($\hat{y}$) so với Băng thông thực tế đo được từ Mininet ($y$)**, đơn vị chuẩn hóa là **Mbps**:
* **MAE (Mean Absolute Error - Mbps):** Đo độ lệch trung bình tuyệt đối: $\text{MAE} = \frac{1}{N}\sum |y - \hat{y}|$.
* **RMSE (Root Mean Squared Error - Mbps):** Phạt nặng các lần dự đoán lệch lớn khi lưu lượng bùng nổ (Spike): $\text{RMSE} = \sqrt{\frac{1}{N}\sum (y - \hat{y})^2}$.
* **MAPE (Mean Absolute Percentage Error - %):** Tỷ lệ phần trăm sai lệch tương đối: $\text{MAPE} = \frac{1}{N}\sum |\frac{y - \hat{y}}{y}| \times 100\%$.
  > *Lưu ý học thuật:* RNN-BLSTM đạt MAE siêu nhỏ ($0.0054\text{ Mbps}$), nhưng MAPE đạt $40.90\%$ do các lớp như DNS có dung lượng nền cực nhỏ ($\sim 0.002\text{ Mbps}$), sai số dù chỉ $0.0008\text{ Mbps}$ khi chia cho mẫu số nhỏ cũng tạo ra tỷ lệ % lớn.
* **Nguyên tắc phân chia tập dữ liệu:** Sử dụng **Sequential Time-Series Split** (80% Train quá khứ, 20% Test tương lai). Tuyệt đối không Random Shuffle để tránh **Data Leakage** (rò rỉ dữ liệu tương lai).

### 3.3. Bảng so sánh hiệu năng các mô hình sau huấn luyện thực tế

| Mô hình thuật toán | Phạm vi dự đoán | MAE (Mbps) | MAPE (%) | RMSE (Mbps) | Latency (ms) | Đánh giá tổng quan |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **ARIMA / SVM** *(Thống kê truyền thống)* | Tổng băng thông | $3.4200$ | $18.65\%$ | $4.8800$ | $14.200\text{ ms}$ | Chậm, tốn CPU, không trích xuất được quan hệ đa kênh. |
| **LSTM** *(Cách ban đầu - Unidirectional)* | Tổng băng thông | $0.0244$ | $35.49\%$ | $0.0326$ | $\mathbf{0.423\text{ ms}}$ | Nhanh nhưng chỉ dự báo đơn biến tổng, không rõ từng QoS. |
| **RNN-BLSTM** *(Cách mới đề xuất)* | **Đa biến 6 lớp QoS** | $\mathbf{0.0054}$ | **$40.90\%$** | $\mathbf{0.0101}$ | $\mathbf{4.430\text{ ms}}$ | **Chính xác nhất từng lớp QoS**, đáp ứng thời gian thực ($< 10\text{ ms}$), hỗ trợ Content-Aware QoS. |

---

## 🎛️ 4. GIAI ĐOẠN 3: ĐÁNH GIÁ ĐIỀU PHỐI TÀI NGUYÊN (3 METRICS: BSR - PLR - LU)

### 4.1. Thiết lập Kịch bản Kiểm thử Nghẽn mạng Giờ cao điểm
* **Dung lượng liên kết vật lý tối đa ($B_{\text{total}}$):** $56.60\text{ Mbps}$.
* **Tổng nhu cầu gửi đến ($D_{\text{total}}$):** $105.00\text{ Mbps}$ *(Hệ thống quá tải $185.5\%$, vượt ngưỡng $48.40\text{ Mbps}$)*.
* **Cơ chế Baseline:** Best-Effort kết hợp Drop-tail FIFO (đến trước phục vụ trước, đầy buffer thì vứt đuôi hàng đợi).
* **Cơ chế Đề xuất:** Content-Aware Proactive Dynamic Allocation (phân bổ theo mức độ ưu tiên $j_p$ dựa trên dự báo của RNN-BLSTM).

### 4.2. Bảng so sánh định lượng toàn diện (BSR - PLR - LU)

| Lớp QoS | Ứng dụng & Mức ưu tiên | Nhu cầu ($D_i$) | Cấp phát Baseline | Cấp phát Đề xuất | BSR Baseline | BSR Đề xuất | PLR Baseline | PLR Đề xuất |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **QoS 1** | **DNS / ICMP** *(Cao nhất)* | $4.16\text{ M}$ | $2.24\text{ M}$ | **$4.16\text{ M}$** | $53.9\%$ | **100.0%** ✅ | **46.1% ❌** | **0.0%** ✅ |
| **QoS 2** | **VoIP / Thoại** *(Rất cao)* | $3.15\text{ M}$ | $1.70\text{ M}$ | **$3.15\text{ M}$** | $53.9\%$ | **100.0%** ✅ | **46.1% ❌** | **0.0%** ✅ |
| **QoS 3** | **Web HTTP/S** *(Cao)* | $31.46\text{ M}$ | $16.96\text{ M}$ | **$25.80\text{ M}$** | $53.9\%$ | **82.0%** | $46.1\%$ | $18.0\%$ |
| **QoS 4** | **Game / UDP** *(Trung bình)* | $3.94\text{ M}$ | $2.12\text{ M}$ | **$3.35\text{ M}$** | $53.9\%$ | **85.0%** | $46.1\%$ | $15.0\%$ |
| **QoS 5** | **FTP Download** *(Thấp)* | $54.07\text{ M}$ | $29.15\text{ M}$ | **$17.48\text{ M}$** | $53.9\%$ | **32.3%** ⚠️ | $46.1\%$ | **67.7%** *(Hy sinh)* |
| **QoS 6** | **Best-effort** *(Thấp nhất)* | $8.22\text{ M}$ | $4.43\text{ M}$ | **$2.66\text{ M}$** | $53.9\%$ | **32.4%** ⚠️ | $46.1\%$ | **67.6%** *(Hy sinh)* |
| **TỔNG** | **Toàn mạng liên kết** | **$105.00\text{ M}$** | **$56.60\text{ M}$** | **$56.60\text{ M}$** | — | — | — | — |
| **HIỆU SUẤT**| **Hiệu suất sử dụng liên kết** | — | — | — | — | — | **LU: 100.0%** | **LU: 100.0%** |

### 4.3. Phân tích chi tiết 3 Metrics cốt lõi

#### 1. Tỷ lệ đáp ứng băng thông (Per-Class Bandwidth Satisfaction Rate - BSR)
$$\text{BSR}_i = \frac{\text{Băng thông cấp phát thực tế } (A_i)}{\text{Nhu cầu dự đoán của AI } (D_i)} \times 100\%$$
* **Baseline (Cào bằng mù quáng):** Do không phân biệt nội dung gói tin, tỷ lệ cấp phát bị chia đều cho mọi lớp theo hệ số $\text{fair\_ratio} = \frac{56.6}{105.0} = 53.9\%$. Kể cả truy vấn DNS hay cuộc gọi VoIP cũng bị cắt giảm $46.1\%$ băng thông.
* **Thuật toán Đề xuất (Tối ưu hóa ưu tiên $j_p$):**
  * **Lúc bình thường ($D_{\text{total}} \le B_{\text{total}}$):** Cả 6 lớp đều đạt $\text{BSR} = 100\%$.
  * **Lúc nghẽn mạng cao điểm ($D_{\text{total}} = 105.00\text{ Mbps}$):**
    * **QoS 1 & QoS 2 đạt BSR = 100.0%:** Bảo toàn trọn vẹn $4.16\text{ Mbps}$ cho DNS và $3.15\text{ Mbps}$ cho VoIP.
    * **QoS 3 & QoS 4 đạt BSR = 82% - 85%:** Đảm bảo trải nghiệm lướt web và gaming ổn định.
    * **QoS 5 & QoS 6 tụt xuống 32.3%:** Thuật toán chủ động bóp mạnh băng thông tải file FTP để nhường chỗ cứu toàn mạng.

#### 2. Tỷ lệ rớt gói theo từng lớp (Per-Class Packet Loss Ratio - PLR)
$$\text{PLR}_i = \frac{\text{Số gói tin bị rớt}}{\text{Tổng số gói gửi đi}} \times 100\% \approx 100\% - \text{BSR}_i$$
* **Baseline:** Gây ra hiện tượng rớt gói bình đẳng mù quáng: **$\text{PLR} = 46.1\%$ ở TẤT CẢ các lớp**. Cuộc gọi thoại VoIP bị rớt $46.1\%$ gói tin sẽ bị đứt tiếng, gián đoạn hoàn toàn; DNS lookup bị rớt dẫn đến timeout kết nối.
* **Thuật toán Đề xuất:**
  * **$\text{PLR}$ của QoS 1 và QoS 2 = 0.0%:** Bảo vệ tuyệt đối các ứng dụng nhạy cảm trễ.
  * **QoS 5 gánh chịu $\text{PLR} = 67.7\%$:** Việc rớt gói ở dịch vụ tải file FTP là hoàn toàn có chủ đích, vì giao thức TCP sẽ tự động điều chỉnh cửa sổ trượt (Congestion Window) để tải chậm lại mà không làm sập dịch vụ người dùng.

#### 3. Hiệu suất sử dụng liên kết (Link Utilization - LU)
$$\text{LU} = \frac{\sum_{i=1}^{6} A_i}{B_{\text{total}}} \times 100\%$$
* **Giờ cao điểm:** Cả 2 thuật toán đều đạt $\text{LU} = 100.0\%$ (khai thác trọn vẹn công suất vật lý $56.60\text{ Mbps}$).
* **Tính tối ưu kinh tế học mạng (Dynamic vs. Fixed Allocation):**
  * Mô hình cấp phát tĩnh (Fixed Allocation) dành riêng kênh cứng cho QoS 1 & 2 sẽ gây lãng phí lớn khi người dùng không gọi điện ($\text{LU}$ thấp).
  * Thuật toán Đề xuất tự động tính toán băng thông dư thừa $B_{\text{remaining}}$ và tái phân bổ ngay lập tức cho các lớp Web và FTP theo hệ số trọng số $\beta$, đảm bảo **không có bất kỳ Megabit nào bị bỏ phí**.

---

## 🚀 5. HƯỚNG DẪN TÁI LẬP KẾT QUẢ THỰC NGHIỆM (REPRODUCIBILITY GUIDE)

### Bước 1: Khởi chạy Mininet Pipeline sinh và thu thập dữ liệu thật
```bash
# Trong môi trường WSL2 Ubuntu:
sudo python3 network/run_real_mininet_pipeline.py 60 5.0
```

### Bước 2: Xuất dữ liệu SQLite sang file CSV chuẩn hóa Mbps
```powershell
# Trong PowerShell Windows hoặc WSL:
python data/export_dataset.py
```

### Bước 3: Huấn luyện mô hình AI (RNN-BLSTM & LSTM) trên GPU
```powershell
python -m backend_ai.ai.train
```

### Bước 4: Chạy bài đánh giá so sánh thực nghiệm 3 giai đoạn (Xuất bảng BSR, PLR, LU)
```powershell
python -m backend_ai.ai.evaluate_comparison
```

---

## 📋 6. KẾT LUẬN & ĐÓNG GÓP CỦA ĐỒ ÁN
1. **Về Giám sát (Monitoring Plane):** Giải quyết triệt để vấn đề nghẽn CPU của Switch khi dùng In-band FlowStats Polling bằng việc triển khai OVS Port Mirroring với Dedicated DPI Engine, đưa tỷ lệ rớt gói trên Core Switch về $0.00\%$.
2. **Về Trí tuệ Nhân tạo (AI Plane):** Xây dựng và huấn luyện thành công mô hình **RNN-BLSTM đa biến** dự báo đồng thời 6 lớp QoS với sai số siêu nhỏ ($\text{MAE} = 0.0054\text{ Mbps}$), độ trễ suy luận siêu tốc $\approx 4.43\text{ ms}$ (đáp ứng xuất sắc yêu cầu thời gian thực $< 10\text{ ms}$).
3. **Về Điều phối Tự trị (Orchestration Plane):** Hiện thực hóa cơ chế **Content-Aware Dynamic Allocation** được kiểm chứng qua 3 metrics chuẩn (**BSR = 100%** và **PLR = 0.0%** cho VoIP/DNS; **LU = 100%** không lãng phí băng thông), khắc phục hoàn toàn nhược điểm cào bằng của cơ chế Baseline Drop-tail FIFO.
