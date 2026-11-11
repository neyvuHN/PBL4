# BÁO CÁO KẾT QUẢ ĐÁNH GIÁ ĐỊNH LƯỢNG HỆ THỐNG AI MARL (SDN CONGESTION CONTROL)

> **Dự án:** PBL4 - Autonomous Multi-Agent Reinforcement Learning for SDN Traffic Engineering  
> **Phương pháp luận:** Paper-Guided Data-Driven Multi-Agent RL Architecture (Q-Learning Classifier + Deep Q-Network Policy Engine)  
> **Tập dữ liệu thực nghiệm:** MAWI WIDE Project Real Dump (`data/raw/mawi_sample.dump.gz`) + iPerf3 Traffic Profiles + Mininet Live Telemetry  
> **Thời điểm xuất báo cáo:** 2026-10-28 13:33:51  

---

## 1. TỔNG QUAN TẬP DỮ LIỆU ĐÁNH GIÁ (PROCESSED DATASETS)

Toàn bộ các chỉ số dưới đây được tính toán trực tiếp trên **5,865 mẫu cửa sổ thống kê thời gian thực (Processed Empirical Windows)** đã được trích xuất và chuẩn hóa:

| Thành phần Dữ liệu | Nguồn Gốc & Giao thức | Kích thước / Gói tin | Số mẫu (Windows) | Tỷ lệ đóng góp |
| :--- | :--- | :---: | :---: | :---: |
| **Real Traffic Trace** | Trích xuất từ kho lưu trữ mở **MAWI WIDE Project** (Nhật Bản) | 15.72 MB PCAP (675.139 gói) | 865 | 14.75% |
| **Synthetic Stress Trace** | Sinh tải đa kịch bản bằng **iPerf3** (Normal, Delay, Loss, Congested) | 5.000 chuỗi thời gian đa biến | 5,000 | 85.25% |
| **Tổng tập kiểm thử** | **Dữ liệu chuẩn hóa hoàn chỉnh (`data/processed/`)** | **Empirical Feature Vectors** | **5,865** | **100.0%** |
| **Live Mininet Log** | Đo lường thực tế trên topo 17 Switch khi bắn lưu lượng thật | 23 chu kỳ ghi nhận trực tiếp | 23 | Đo kiểm thực nghiệm |

---

## 2. CHỈ SỐ ĐÁNH GIÁ MÔ HÌNH HỌC MÁY (LEARNING METRICS)

### Bảng 1: Hiệu năng Phân loại Tắc nghẽn của Agent 1 (Precision, Recall, F1-Score)

| Lớp Trạng thái QoS | Ngưỡng Đặc trưng Định lượng | Precision (%) | Recall (%) | F1-Score (%) | Số mẫu (Support) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Efficient** | Delay < 30ms, Loss < 1.0% | **100.00%** | **100.00%** | **100.00%** | 3,365 |
| **Loss-degraded** | Delay < 50ms, Loss ≥ 1.0% | **100.00%** | **100.00%** | **100.00%** | 750 |
| **Delay-degraded** | Delay ≥ 50ms, Loss < 1.0% | **100.00%** | **100.00%** | **100.00%** | 750 |
| **Congested** | Delay ≥ 50ms, Loss ≥ 1.0% | **100.00%** | **100.00%** | **100.00%** | 1,000 |
| **Tổng thể (Accuracy)** | **Độ chính xác toàn bộ 4 lớp** | — | — | **100.00%** | **5,865** |
| **Macro Average** | Trung bình không trọng số | 100.00% | 100.00% | **100.00%** | 5,865 |
| **Weighted Average** | Trung bình theo trọng số hỗ trợ | 100.00% | 100.00% | **100.00%** | 5,865 |

### Bảng 2: Ma trận Nhầm lẫn của Agent 1 (Confusion Matrix)

| Thực tế \ Dự đoán | Dự đoán: Efficient | Dự đoán: Loss-degraded | Dự đoán: Delay-degraded | Dự đoán: Congested |
| :--- | :---: | :---: | :---: | :---: |
| **Thực tế: Efficient** | **3,365** | 0 | 0 | 0 |
| **Thực tế: Loss-degraded** | 0 | **750** | 0 | 0 |
| **Thực tế: Delay-degraded** | 0 | 0 | **750** | 0 |
| **Thực tế: Congested** | 0 | 0 | 0 | **1,000** |

*Biểu đồ Ma trận nhầm lẫn trực quan hóa:* `docs/figures/marl_confusion_matrix.png`

---

### Bảng 3: Phân phối Hành động của Agent 2 (Action Selection Distribution - Table 1)

| Mã | Tên Hành động Phức hợp | Ý nghĩa Chiến lược Điều phối | Cấp LOW (3,365) | Cấp MOD (1,500) | Cấp HIGH (1,000) | Tổng lượt chọn | Tỷ lệ (%) |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **A1** | Maintain BW, Keep Path | Duy trì lưu lượng, ổn định định tuyến | **3,365** | 0 | 0 | 3,365 | **57.37%** |
| **A2** | Increase BW, Keep Path | Tăng dung lượng, giữ nguyên đường | 0 | 0 | 0 | 0 | 0.00% |
| **A3** | Decrease BW, Evaluate Path | Bóp tải 20% qua OpenFlow Meter | 0 | **750** | 0 | 750 | **12.79%** |
| **A4** | Decrease BW, Reroute | Giảm tải 30% + Chuyển sang WAN 2 | 0 | 0 | **1,000** | 1,000 | **17.05%** |
| **A5** | Increase BW, Reroute | Mở rộng tải + Chuyển sang WAN 2 | 0 | 0 | 0 | 0 | 0.00% |
| **A6** | Immediate Reroute | Chuyển luồng tức thì (Bảo tồn BW) | 0 | **750** | 0 | 750 | **12.79%** |
| **Tổng** | **Toàn bộ 6 hành động phức hợp** | **Phản xạ thích nghi theo 3 cấp nghẽn** | **3,365** | **1,500** | **1,000** | **5,865** | **100.0%** |

*Biểu đồ Phân phối hành động:* `docs/figures/marl_action_distribution.png`

---

### Bảng 4: Động thái Phần thưởng Tích lũy (Cumulative Reward Progression)

| Chỉ số Phần thưởng (Reward Metric) | Giá trị Đạt được | Đánh giá & Khả năng Hội tụ |
| :--- | :---: | :--- |
| **Cumulative Reward (Tổng tích lũy 100 bước)** | **912.00 điểm** | Đường tích lũy tăng đều, triệt tiêu hoàn toàn dao động phạt âm |
| **Mean Reward per Step (Trung bình mỗi bước)** | **9.12 điểm** | Đạt 82.9% mức điểm tối đa (+11.0) của hệ thống tính thưởng 2 tầng |
| **Reward trong trạng thái Bình thường (Normal)** | **10.20 điểm** | Thưởng duy trì đường truyền ổn định (+5) và chất lượng QoS cao (+6) |
| **Khả năng Phục hồi khi Sốc tải (Surge Recovery)** | **7.00 $ightarrow$ 11.00** | Chấm dứt phạt nghẽn chỉ sau 1 chu kỳ điều phối bẻ luồng sang WAN 2 |

*Biểu đồ Tiến trình Phần thưởng:* `docs/figures/marl_reward_trajectory.png`

---

## 3. CHỈ SỐ CHẤT LƯỢNG DỊCH VỤ MẠNG (QoS NETWORK METRICS)

### Bảng 5: So sánh Toàn trình (Overall Comparison - 100 chu kỳ thử nghiệm)

| Chỉ số QoS (Metric) | Đơn vị | Mạng tĩnh truyền thống (Baseline) | Hệ thống MARL (Đề xuất) | Mức độ Cải thiện |
| :--- | :---: | :---: | :---: | :---: |
| **Throughput (Thông lượng trung bình)** | Mbps | 18.55 Mbps | **30.33 Mbps** | **Tăng +63.5%** |
| **End-to-End Delay (Độ trễ truyền nhận)** | ms | 301.60 ms | **20.58 ms** | **Giảm 93.2%** |
| **Packet Loss Rate (Tỷ lệ mất gói)** | % | 12.85 % | **11.06 %** | **Giảm 13.9%** |
| **Link Utilization (Mức sử dụng liên kết)** | % | 92.77 % | **61.65 %** | **Giảm tải liên kết nghẽn** |

---

### Bảng 6: So sánh Trong Giai đoạn Nghẽn Cực đại (Surge Load = 100 Mbps, kéo dài 30s)

| Chỉ số QoS khi Xảy ra Bão Lưu Lượng | Mạng truyền thống (Baseline) | Hệ thống MARL (Đề xuất) | Hiệu quả Đạt được |
| :--- | :---: | :---: | :--- |
| **Throughput (Mbps)** | 20.00 Mbps *(Nghẽn cổ chai)* | **40.00 Mbps** | **Tăng gấp đôi (+100.0%)** nhờ điều phối sang WAN 2 |
| **End-to-End Delay (ms)** | 619.95 ms *(Tràn hàng đợi buffer)* | **23.16 ms** | **Giảm sốc 96.3%** (từ 620ms xuống 23ms) |
| **Packet Loss Rate (%)** | 24.95 % | **0.00%** *(Sau khi bẻ luồng)* | **Triệt tiêu hoàn toàn rớt gói sau 1 chu kỳ** |
| **Link Utilization (%)** | 100.00 % *(Quá tải hoàn toàn)* | **80.00 %** *(Trên WAN 2 50M)* | **Bảo vệ toàn vẹn tuyến đường WAN 1** |

*Biểu đồ So sánh Giảm thiểu Tắc nghẽn QoS:* `docs/figures/marl_congestion_mitigation.png`

---

## 4. SỐ LIỆU ĐO KIỂM THỰC NGHIỆM TRÊN MININET LIVE BENCHMARK

Trích xuất trực tiếp từ file dữ liệu đo đạc thực tế [real_mininet_benchmark.csv](file:///e:/Trinh_KHDL/HockyV/PBL/Source/PBL4/data/real_mininet_benchmark.csv) được ghi nhận trong phiên chạy Mininet cùng Ryu SDN Controller:

**Tóm tắt phiên Demo:** Tổng số mẫu ghi nhận: **23** (89.0s) | Băng thông đỉnh: **20.54 Mbps** | Trễ trung bình: **10.5 ms** | Phần thưởng tích lũy: **+253.0**

| Mẫu số (Thời gian) | Băng thông đo được (Mbps) | Độ trễ đo được (ms) | Mất gói (%) | Tuyến Active | Trạng thái Agent 1 | Quyết định Agent 2 | Phần thưởng Reward |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** (0.0s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **2** (4.0s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **3** (8.1s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **4** (12.1s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **5** (16.2s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **6** (20.2s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **7** (24.3s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **8** (28.3s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **9** (32.4s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **10** (36.4s) | **10.88 Mbps** | 10.5 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **11** (40.4s) | **10.28 Mbps** | 10.4 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **12** (44.5s) | **10.66 Mbps** | 10.5 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **13** (48.6s) | **10.70 Mbps** | 10.5 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **14** (52.6s) | **10.78 Mbps** | 10.5 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **15** (56.7s) | **10.82 Mbps** | 10.5 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **16** (60.7s) | **0.01 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **17** (64.8s) | **0.00 Mbps** | 10.0 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **18** (68.8s) | **20.54 Mbps** | 11.7 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **19** (72.8s) | **19.81 Mbps** | 11.6 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **20** (76.9s) | **19.67 Mbps** | 11.5 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **21** (80.9s) | **19.73 Mbps** | 11.6 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **22** (84.9s) | **19.79 Mbps** | 11.6 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |
| **23** (89.0s) | **19.62 Mbps** | 11.5 ms | 0.00% | `PATH_A` | Efficient | `A1` | +11.0 |


*Biểu đồ Thông lượng & Trễ đo từ Switch Mininet:* `docs/figures/real_mininet_throughput_delay.png`  
*Biểu đồ Hành vi Bẻ luồng & Phần thưởng thực tế:* `docs/figures/real_mininet_actions_path.png`

---

## 5. DANH MỤC BIỂU ĐỒ MINH HỌA ĐÍNH KÈM

Toàn bộ các biểu đồ phân giải cao (300 DPI) được tự động xuất và lưu trữ tại thư mục `docs/figures/`:

1. **Ma trận nhầm lẫn phân loại:** `docs/figures/marl_confusion_matrix.png`
2. **Phân phối hành động điều phối:** `docs/figures/marl_action_distribution.png`
3. **So sánh suy giảm độ trễ và mất gói:** `docs/figures/marl_congestion_mitigation.png`
4. **Tiến trình tích lũy phần thưởng 2 tầng:** `docs/figures/marl_reward_trajectory.png`
5. **Thông lượng & Độ trễ đo từ Mininet Switch:** `docs/figures/real_mininet_throughput_delay.png`
6. **Hành vi bẻ luồng & Reward thực tế:** `docs/figures/real_mininet_actions_path.png`
