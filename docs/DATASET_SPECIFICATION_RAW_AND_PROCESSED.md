# ĐẶC TẢ DỮ LIỆU THÔ (RAW DATA) VÀ TIỀN XỬ LÝ (PROCESSED DATA) CHO MODEL GRU (PBL4 SDN-AI)

Tài liệu này xác lập cấu trúc chuẩn của tập dữ liệu thô (**Raw Data**) thu thập trực tiếp từ mạng Mininet & Ryu Controller và tập dữ liệu đã qua tính toán (**Processed Data**) dùng để huấn luyện mô hình học sâu GRU dự báo tắc nghẽn.

---

## PHẦN 1: BẢNG THỐNG KÊ CÁC TRƯỜNG DỮ LIỆU THÔ (RAW DATA) THU THẬP TRỰC TIẾP

Đây là các con số mộc thu thập trực tiếp từ OpenFlow Switch và bộ đo probe, hoàn toàn chưa qua tính toán vi phân hay chuẩn hóa:

| STT | Tên trường thô cụ thể | Nguồn / Giao thức thu thập | Dùng để tính toán ra cột nào trong Processed Data |
| :---: | :--- | :--- | :--- |
| **1** | `system_time`: Mốc thời gian thực của máy tính (`datetime.now()`) | Hệ điều hành / Module Python `collect_dataset.py` | Tạo cột `timestamp` (ISO 8601) |
| **2** | `tick_counter`: Bộ đếm giây của vòng lặp thu thập | Module Python `collect_dataset.py` | Tạo cột `second` ($0, 1, 2, ...$) |
| **3** | `tx_bytes`: Tổng số byte cổng đã truyền đi | Bản tin OpenFlow: `OFPPortStatsReply` từ Switch `s16` (qua REST API: `/stats/port/<dpid>`) | Tính `throughput_mbps` (băng thông tức thời) và `utilization` ($[0.0, 1.0]$) |
| **4** | `rx_bytes`: Tổng số byte cổng đã nhận về | Bản tin OpenFlow: `OFPPortStatsReply` từ Switch `s16` (qua REST API: `/stats/port/<dpid>`) | Giám sát chiều Downstream / Kiểm tra Full-duplex |
| **5** | `duration_sec`: Thời gian cổng đã hoạt động | Bản tin OpenFlow: `OFPPortStatsReply` từ Switch `s16` (qua REST API: `/stats/port/<dpid>`) | Tính khoảng thời gian vi phân $\Delta t$ giữa 2 lần lấy mẫu |
| **6** | `t_sent`: Thời điểm bắn gói tin thăm dò (Echo/Probe packet) | Module Giám sát chủ động *(Active Probing)* | Tính `latency_ms` (Độ trễ RTT) |
| **7** | `t_recv`: Thời điểm nhận gói tin phản hồi | Module Giám sát chủ động *(Active Probing)* | Tính `latency_ms` (Độ trễ RTT) |
| **8** | `tx_dropped`: Số gói tin bị vứt bỏ ở hàng đợi của cổng | Bản tin OpenFlow: `OFPPortStatsReply` từ Switch `s16` | Tính `packet_loss_pct` (Tỷ lệ rớt gói %) |
| **9** | `link_capacity`: Dung lượng băng thông tối đa của cổng ($50.0 \text{ Mbps}$, hoặc $120.0 \text{ Mbps}$ khi scale) | File cấu hình `topology_metadata.json` | Cung cấp `capacity_mbps`, làm mẫu số chia ra `utilization`, và xác định ngưỡng nghẽn `is_congested` |

### Cấu trúc File Raw Data CSV (`data/raw/raw_dataset.csv`):
```csv
system_time,tick_counter,tx_bytes,rx_bytes,duration_sec,t_sent,t_recv,tx_dropped,link_capacity
2026-11-17T08:00:20,20,100500000,8200000,20,1731830420.100,1731830420.110,0,50.0
2026-11-17T08:00:21,21,102800000,8350000,21,1731830421.100,1731830421.111,0,50.0
2026-11-17T08:00:25,25,115400000,9100000,25,1731830425.100,1731830425.113,0,50.0
2026-11-17T08:00:26,26,120200000,9400000,26,1731830426.100,1731830426.122,0,50.0
2026-11-17T08:00:27,27,126050000,9800000,27,1731830427.100,1731830427.146,12,50.0
```

---

## PHẦN 2: BẢNG ĐẶC TẢ CÁC CỘT TRONG FILE PROCESSED DATA (8 CỘT CHUẨN)

Từ các thông số của `raw_data`, module tiền xử lý tính toán và xuất ra file `data/processed/traffic_dataset.csv` với đúng 8 cột:

| STT | Tên cột (Header) | Kiểu dữ liệu | Ví dụ thực tế | Nguồn gốc / Công thức tính từ Raw Data | Ý nghĩa & Mục đích sử dụng |
| :---: | :--- | :---: | :---: | :--- | :--- |
| **1** | `timestamp` | `string` | `2026-11-17T08:00:25` | Lấy từ `system_time`. | Mốc thời gian thực khi thu thập mẫu (ISO-8601). Dùng để đối soát và vẽ đồ thị thời gian. |
| **2** | `second` | `int` | `25` | Lấy từ `tick_counter`. | Giây thứ mấy trong kịch bản ($0, 1, 2, ...$). Đảm bảo dữ liệu là chuỗi thời gian liên tục. |
| **3** | `throughput_mbps` | `float` | `38.50` | $$\frac{(tx\_bytes_t - tx\_bytes_{t-1}) \times 8}{(duration\_sec_t - duration\_sec_{t-1}) \times 10^6}$$ | Băng thông đo được thực tế chạy qua liên kết trong 1 giây đó (Mbps). |
| **4** | `capacity_mbps` | `float` | `50.0` | Lấy từ `link_capacity`. | Dung lượng tối đa của liên kết đó (hỗ trợ cả lúc mở rộng băng thông lên 120M). |
| **5** | **`utilization`** | **`float`** | **`0.77`** | $$utilization = \frac{throughput\_mbps}{capacity\_mbps}$$ | **ĐẶC TRƯNG CỐT LÕI (Feature & Target cho AI):**<br>Chuẩn hóa sẵn về $[0.0, 1.0]$. AI học mẫu hình biến thiên của cột này để dự đoán $\hat{U}_{t+5}$. |
| **6** | `latency_ms` | `float` | `18.4` | $$(t\_recv - t\_sent) \times 1000 \text{ ms}$$ | Độ trễ RTT đo được xuyên qua liên kết (ms). Giúp nhận biết khi hàng đợi switch bắt đầu bị ứ đọng. |
| **7** | `packet_loss_pct` | `float` | `0.0` | $$\frac{\Delta tx\_dropped}{\Delta tx\_packets + \Delta tx\_dropped} \times 100\%$$ | Tỷ lệ rớt gói (%). Phản ánh chất lượng mạng khi hàng đợi bị tràn hoặc link gặp sự cố. |
| **8** | `is_congested` | `int` | `0` hoặc `1` | $$is\_congested = \begin{cases} 1 & \text{nếu } utilization \ge 0.80 \\ 0 & \text{nếu } utilization < 0.80 \end{cases}$$ | **Nhãn cảnh báo (Ground Truth):**<br>• `0`: Bình thường ($utilization < 0.80$).<br>• `1`: Nghẽn mạng ($utilization \ge 0.80$). |

### Cấu trúc File Processed Data CSV (`data/processed/traffic_dataset.csv`):
```csv
timestamp,second,throughput_mbps,capacity_mbps,utilization,latency_ms,packet_loss_pct,is_congested
2026-11-17T08:00:20,20,15.20,50.0,0.304,10.2,0.0,0
2026-11-17T08:00:21,21,18.40,50.0,0.368,11.5,0.0,0
2026-11-17T08:00:25,25,28.50,50.0,0.570,12.8,0.0,0
2026-11-17T08:00:26,26,38.10,50.0,0.762,22.4,0.0,0
2026-11-17T08:00:27,27,46.80,50.0,0.936,45.6,2.1,1
```

---

## PHẦN 3: CẤU TRÚC MA TRẬN TENSOR ĐƯA VÀO HUẤN LUYỆN GRU

Khi huấn luyện với kỹ thuật Cửa sổ trượt (Sliding Window `seq_len = 20` giây):

* **Input Tensor $\mathbf{X}$ (Kích thước: `(Batch_Size, 20, 3)`):**
  $$\mathbf{X}_t = [\text{utilization}, \text{latency\_ms (chuẩn hóa)}, \text{loss\_pct (chuẩn hóa)}]_{t-19 \rightarrow t}$$
* **Target Tensor $\mathbf{y}$ (Kích thước: `(Batch_Size, 1)`):**
  $$\mathbf{y}_t = utilization_{t+5} \quad (\in [0.0, 1.0])$$

* **Tích hợp vào Ryu Controller:** Ryu lấy $\hat{U}_{t+5}$ nạp vào hàm chi phí điều phối:
  $$Cost(p) = \alpha \mathbf{\hat{U}_{t+5}} + \beta D_t + \gamma L_t$$
  Giúp hệ thống phát hiện và kích hoạt chuyển hướng luồng voi trước 5 giây, bảo vệ mạng an toàn tuyệt đối!
