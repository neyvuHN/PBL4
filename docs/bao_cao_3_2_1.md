### 3.2.1. Phương pháp đo lường và bộ chỉ số đánh giá

#### 3.2.1.1. Module giám sát

**a. Phương pháp đo lường**
Module giám sát của hệ thống hoạt động dựa trên sự kết hợp giữa hai cơ chế bổ trợ: **giám sát thụ động** (thu thập thống kê cổng/luồng qua OpenFlow Port/Flow Stats và lắng nghe sự kiện `OFPT_PORT_STATUS`) và **giám sát chủ động** (gửi gói tin thăm dò định kỳ Ethertype `0x07C3`). Để kiểm chứng độ tin cậy của nguồn dữ liệu đầu vào trước khi cung cấp cho mô hình AI, quá trình thực nghiệm được thiết lập trên môi trường giả lập Mininet ở chế độ `MANUAL` nhằm cố định tuyến đường truyền dẫn.

Các phép đo đối chứng được thực hiện song song giữa **công cụ đo lường chuẩn (`iPerf3`, `Ping`)** và **bộ điều khiển Ryu** thông qua các kịch bản sinh tải của hệ thống. Cụ thể, `iPerf3` được dùng để đối chứng độ chính xác thông lượng và thời điểm phát hiện nghẽn của cơ chế giám sát thụ động; `Ping` dùng để đối chứng độ trễ của cơ chế giám sát chủ động; thao tác ngắt liên kết vật lý dùng để đo độ trễ phát hiện sự cố; đồng thời đo lường tài nguyên hệ thống (CPU, RAM, lưu lượng probe) để đánh giá chi phí vận hành. Toàn bộ dữ liệu được xuất log đồng bộ theo dấu thời gian để tính toán.

**b. Bộ chỉ số đánh giá**

*Bảng 3.1: Bộ chỉ số đánh giá Module Giám sát (Thụ động, Chủ động và Chi phí vận hành)*

| Cơ chế giám sát | Tên chỉ số (Metric) | Công thức / Cách đo | Ngưỡng tham khảo | Ý nghĩa đánh giá |
| :--- | :--- | :--- | :---: | :--- |
| **Thụ động** *(Polling)* | **Sai số tương đối Thông lượng ($\epsilon_{\text{BW}}$)** | $\epsilon_{\text{BW}} = \dfrac{\|B_{\text{ryu}} - B_{\text{iperf}}\|}{B_{\text{iperf}}} \times 100\%$ | $\le 5.0\%$ | Đánh giá độ trung thực của dữ liệu thông lượng đầu vào cho AI |
| **Thụ động** *(Polling)* | **Thời gian phát hiện nghẽn ($T_{\text{congestion}}$)** | $T_{\text{congestion}} = t_{\text{system\_alert}} - t_{\text{congestion\_start}}$ | $\approx T_{\text{poll\_interval}}$ (2–5s) | Đánh giá tốc độ phản ứng với sự cố mềm (quá tải cục bộ) |
| **Thụ động** *(Event-driven)* | **Thời gian phát hiện sự cố ($T_{\text{detect}}$)** | $T_{\text{detect}} = t_{\text{port\_status\_event}} - t_{\text{link\_down\_injected}}$ | $< 100\text{ ms}$ | Đánh giá tốc độ phản ứng tức thời với sự cố đứt cáp vật lý |
| **Chủ động** *(Active Probe)* | **Sai số tương đối Độ trễ ($\epsilon_{\text{RTT}}$)** | $\epsilon_{\text{RTT}} = \dfrac{\|\text{RTT}_{\text{probe}} - \text{RTT}_{\text{ping}}\|}{\text{RTT}_{\text{ping}}} \times 100\%$ | $\le 5.0\%$ | Đánh giá độ chính xác của độ trễ khứ hồi đo bằng gói thăm dò |
| **Cả hai cơ chế** | **Chi phí tài nguyên giám sát (Monitoring Overhead)** | Đo mức tăng CPU (%), RAM (MB) của Controller và băng thông gói Probe (Kbps) | CPU $< 5\%$, RAM $< 50\text{ MB}$, Probe $< 0.1\%$ BW | Đánh giá tính khả thi và hiệu suất khi triển khai thực tế |

---

#### 3.2.1.2. Module dự báo lưu lượng GRU

**a. Phương pháp đo lường**
Mô hình học sâu GRU được đánh giá trên tập dữ liệu kiểm thử (Test set) tách biệt hoàn toàn với tập huấn luyện, sử dụng cùng cấu hình cửa sổ trượt (sliding window) như khi vận hành thời gian thực. Quá trình đánh giá được thực hiện khép kín qua 2 pha:
- **Pha dự báo chuỗi thời gian:** So sánh trực tiếp chuỗi lưu lượng dự báo ($\hat{y}_i$) với chuỗi lưu lượng thực tế ($y_i$) tại từng bước thời gian.
- **Pha ra quyết định cấp phát động:** Đánh giá khả năng cảnh báo sớm trước khi nghẽn xảy ra, hiệu quả tiết kiệm tài nguyên và độ ổn định khi đóng/mở băng thông.

**b. Bộ chỉ số đánh giá**

*Bảng 3.2: Bộ chỉ số đánh giá Mô hình AI Dự báo (GRU) & Cấp phát Động*

| Pha đánh giá | Tên chỉ số (Metric) | Công thức / Cách đo | Ý nghĩa đánh giá |
| :--- | :--- | :--- | :--- |
| **Dự báo (AI Model)** | **RMSE** *(Root Mean Square Error)* | $\text{RMSE} = \sqrt{\dfrac{1}{N}\sum_{i=1}^{N}(y_i - \hat{y}_i)^2}$ | Đo độ chính xác dự báo, phạt nặng các sai số lớn tại vùng đỉnh tải |
| **Dự báo $\rightarrow$ Hành động** | **Thời gian cảnh báo sớm ($T_{\text{warn}}$)** | $T_{\text{warn}} = t_{\text{actual\_congestion}} - t_{\text{ai\_predicted\_congestion}}$ | Khoảng thời gian AI phát hiện trước nguy cơ nghẽn trước khi nghẽn thật xảy ra |
| **Cấp phát tài nguyên** | **Tỷ lệ tiết kiệm chi phí băng thông** *(Bandwidth Cost Saving Ratio)* | So sánh tổng dung lượng cấp phát thực tế giữa Cấp phát Động và Cấp phát Tĩnh | Đánh giá hiệu quả kinh tế của việc mở rộng/thu hồi băng thông theo nhu cầu |
| **Độ ổn định hệ thống** | **Tần suất dao động** *(Churn Rate / Scale Flapping)* | Đếm số lần kích hoạt Scale-Up / Scale-Down không cần thiết | Đánh giá độ ổn định của tín hiệu dự báo và vùng đệm Hysteresis |
