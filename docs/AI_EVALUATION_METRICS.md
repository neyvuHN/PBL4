# Metrics Đánh giá Mô hình AI Dự báo & Cấp phát Băng thông Động

**Dự án:** PBL4 — SDN AI Network Orchestrator  
**Phạm vi:** Khối AI Dự báo Lưu lượng (Traffic Forecasting) & Cấp phát Băng thông Động (Dynamic Resource Allocation / Proactive Scaling)  
**Tham chiếu kiến trúc hệ thống:**  
- [`backend_ai/ai/predictor.py`](../backend_ai/ai/predictor.py) — Bộ suy luận chuỗi thời gian (LSTM / GRU Forecaster)  
- [`backend_ai/decision/policy.py`](../backend_ai/decision/policy.py) — Policy Engine ra quyết định mở rộng/thu hồi tài nguyên và chuyển hướng tuyến  
- [`backend_ai/config/topology_metadata.json`](../backend_ai/config/topology_metadata.json) — Cấu hình ngưỡng dung lượng danh định các liên kết WAN  

---

## 1. Bản chất 2 pha của khối AI trong hệ thống

Mô hình AI trong đề tài giải quyết một bài toán khép kín gồm **hai pha phụ thuộc mật thiết**:

1. **Pha 1 — Dự báo chuỗi thời gian (Forecasting Phase):**  
   Mô hình học máy (LSTM/GRU) quan sát chuỗi lưu lượng quá khứ ($t-k, \dots, t$) để dự đoán trước lưu lượng tại tương lai gần ($t + \Delta t$).
2. **Pha 2 — Ra quyết định cấp phát tài nguyên (Dynamic Allocation / Decision Phase):**  
   Dựa trên dự báo ở Pha 1, Policy Engine chủ động **Scale Up** (nâng băng thông/chuyển tuyến dự phòng WAN3/WAN1) trước khi nghẽn xảy ra, hoặc **Scale Down** (hạ băng thông/khôi phục tuyến chính WAN2) khi lưu lượng giảm nhằm tiết kiệm chi phí.

> [!IMPORTANT]
> **Nguyên tắc tinh gọn (Metric Parsimony):**  
> Việc đưa ra quá nhiều metrics sẽ gây trùng lặp thông tin và loãng kết luận. Ta không cần chọn tất cả danh sách ban đầu, vì nhiều metrics phản ánh cùng một bản chất (ví dụ: biết *SLA Improvement* và *Tổng chi phí* thì đã phản ánh trọn vẹn kết quả của *Thời gian ở mức capacity tăng thêm* và *Dung lượng cấp phát*).  
> Dưới đây là **4 metrics cốt lõi duy nhất** được chắt lọc, chia đều cho 2 pha: **Chất lượng dự báo** và **Hiệu quả kinh tế - kỹ thuật thực tế**.

---

## 2. Bảng chắt lọc Metrics cốt lõi (Core Metrics Selection)

| STT | Tên Metric | Pha đánh giá | Bản chất kỹ thuật | Loại bỏ metric dư thừa tương đương |
|:---:|:---|:---:|:---|:---|
| **M1** | **RMSE** *(Root Mean Square Error)* | Dự báo (AI Model) | Đo sai số tuyệt đối có trọng số phạt nặng cho độ lệch lớn (đỉnh tải) | Thay thế MAE |
| **M2** | **Early Warning Time** *(Thời gian cảnh báo sớm)* | Dự báo $\to$ Hành động | Khoảng thời gian AI phát hiện trước nguy cơ nghẽn trước khi nghẽn thật xảy ra | Thay thế Khả năng dự báo đỉnh tải thô |
| **M3** | **Bandwidth Cost Saving Ratio** *(Tỷ lệ tiết kiệm chi phí băng thông)* | Cấp phát tài nguyên | So sánh diện tích băng thông cấp phát thực tế giữa Cấp phát Tĩnh vs. Cấp phát Động | Thay thế Tổng dung lượng tích lũy & Thời gian giữ mức tăng |
| **M4** | **Churn Rate / Scale Flapping** *(Tần suất biến động mở rộng/thu hồi)* | Độ ổn định hệ thống | Đo số lần Scale Up / Scale Down không cần thiết hoặc gây dao động mạng | Kết hợp với False Alarms |

---

## 3. Diễn giải chi tiết từng Metric & Lý do lựa chọn

---

### Metric 1: RMSE (Root Mean Square Error) — Sai số Dự báo Lệch Đỉnh

#### Công thức toán học
$$\text{RMSE} = \sqrt{\frac{1}{N} \sum_{i=1}^{N} (y_i - \hat{y}_i)^2}$$

Trong đó:
- $y_i$: Lưu lượng thực tế đo được tại thời điểm $i$ (Mbps).
- $\hat{y}_i$: Lưu lượng dự báo do mô hình LSTM/GRU đưa ra (Mbps).
- $N$: Tổng số mẫu kiểm thử.

#### Tại sao chọn RMSE thay vì MAE?
- **MAE** ($\frac{1}{N}\sum |y_i - \hat{y}_i|$) tính trung bình tuyến tính mọi sai số: sai số 1 Mbps ở trạng thái rảnh cũng bị tính ngang hàng với sai số 10 Mbps ngay tại đỉnh nghẽn.
- Trong bài toán mạng SDN, **dự báo sai ở vùng bình thường chỉ làm lãng phí một chút tài nguyên**, nhưng **dự báo hụt 5–10 Mbps ngay tại đỉnh tải sẽ trực tiếp làm tràn hàng đợi (Queue Overflow) và rớt gói hàng loạt**.
- Nhờ phép bình phương $(y_i - \hat{y}_i)^2$, RMSE **phạt cực nặng các sai số lớn ở đỉnh tải**. Do đó, mô hình đạt RMSE thấp đồng nghĩa với việc nó bắt đỉnh tải (Peak Traffic) rất chuẩn xác mà không cần thêm một metric đếm đỉnh riêng lẻ.

#### Ý nghĩa đối với việc thay đổi hệ thống
- Nếu RMSE quá lớn $\to$ Tín hiệu dự báo không tin cậy $\to$ Cần tăng số bước quan sát quá khứ (Lookback window), tăng số hidden units trong LSTM, hoặc bổ sung đặc trưng Trend/First-order Difference vào vector đầu vào.

---

### Metric 2: Early Warning Time ($T_\text{warn}$) — Thời gian Cảnh Báo Sớm Hữu Ích

#### Định nghĩa & Phương pháp đo
$$T_\text{warn} = t_\text{actual\_congestion} - t_\text{ai\_predicted\_congestion}$$

- $t_\text{ai\_predicted\_congestion}$: Thời điểm AI dự báo lưu lượng sẽ vượt ngưỡng an toàn (ví dụ: $\ge 85\%$ link capacity 50 Mbps $\to 42.5$ Mbps).
- $t_\text{actual\_congestion}$: Thời điểm lưu lượng thực tế chạm mốc ngưỡng đó.
- Đơn vị tính: **Giây (s)**.

```
Lưu lượng
  ▲
  │                                    [Nghẽn thực tế]
  │                                        ▼
42.5M├─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ╭───────── (Thực tế)
  │                         ╭ - - - - - - ─╯
  │           [AI phát hiện]│ (Đường dự báo AI)
  │                 ▼       │
  │─────────────────●───────┼──────────────┼─────────────► Thời gian (s)
                    t_pred                 t_actual
                    └──────────┬───────────┘
                           T_warn
```

#### Tại sao metric này quyết định sống còn?
1. **Dự báo chính xác nhưng đến muộn là vô nghĩa:** Nếu mô hình dự báo cực chuẩn (RMSE rất nhỏ) nhưng chỉ báo trước $0.1$ giây, Controller sẽ không kịp hoàn tất chuỗi xử lý: tính đường dẫn Dijkstra, gửi gói tin OpenFlow `OFPFlowMod` qua kết nối TCP, và switch phần cứng nạp xong Flow Table.
2. **Cửa sổ can thiệp an toàn (Actionable Window):** Trong hệ thống SDN thực tế, việc cài đặt flow mất khoảng $50 - 200\text{ ms}$. Do đó, $T_\text{warn}$ lý tưởng phải nằm trong khoảng **$2.0 - 5.0\text{ giây}$**. Con số này đủ dài để Controller chủ động nắn dòng (Proactive Steering) êm dịu mà không làm rớt gói in-flight, nhưng không quá xa để bị suy hao độ chính xác dự báo dài hạn.

#### Ý nghĩa đối với việc thay đổi hệ thống
- Nếu $T_\text{warn} \le 0$: Mô hình phản ứng trễ (Reactive chứ không phải Proactive) $\to$ Phải tăng Horizon dự báo ($t+1 \to t+3$ bước).
- Nếu $T_\text{warn}$ quá lớn ($> 30\text{ s}$) nhưng đi kèm nhiều cảnh báo sai (False Alarms) $\to$ Rút ngắn tầm nhìn dự báo để đảm bảo độ tin cậy.

---

### Metric 3: Bandwidth Cost Saving Ratio ($\eta_\text{cost}$) — Tỷ lệ Tiết Kiệm Chi Phí Băng Thông

#### Công thức toán học
$$\eta_\text{cost} = \frac{\int_{0}^{T} C_\text{static}(t) \, dt - \int_{0}^{T} C_\text{dynamic}(t) \, dt}{\int_{0}^{T} C_\text{static}(t) \, dt} \times 100\%$$

Trong đó:
- $C_\text{static}(t)$: Mức dung lượng cấp phát tĩnh liên tục (Over-provisioning) để đảm bảo không bao giờ nghẽn, thường là cố định ở mức đỉnh tối đa (ví dụ cấp cứng $50\text{ Mbps}$ hoặc thuê bao kênh truyền max công suất liên tục $24/7$).
- $C_\text{dynamic}(t)$: Mức dung lượng do AI tự động co giãn theo thời gian (Scale Up khi có tải, Scale Down về Baseline khi tải thấp).
- Tích phân $\int C(t) dt$ chính là **Tổng dung lượng tài nguyên tiêu thụ theo thời gian (Mbps $\times$ giờ)**.

```
Capacity (Mbps)
  ▲
50├───────────────────────────────────────────────── (Cấp phát tĩnh - Static)
  │                     ╭──────────╮
  │                     │ Cấp động │
30├───────╭─────────────╯ (AI)     ╰─────────────── (Mức cơ sở)
  │       │                                │
  │───────┴────────────────────────────────┴────────► Thời gian
          └─────────────┬──────────────────┘
                 Phần diện tích tiết kiệm
```

#### Tại sao metric này thay thế toàn bộ nhóm metrics dung lượng?
- Nếu chỉ đo *Tổng dung lượng cấp phát* hoặc *Thời gian ở mức capacity tăng thêm*, người đánh giá không có hệ quy chiếu để so sánh: "5000 MB là nhiều hay ít?".
- Metric **Bandwidth Cost Saving Ratio** đặt bài toán lên bàn cân kinh tế rõ ràng:  
  *"So với phương án cấp phát tĩnh truyền thống, thuật toán AI tiết kiệm được bao nhiêu phần trăm chi phí băng thông mà vẫn giữ an toàn mạng?"*
- Metric này đại diện trực tiếp cho **hiệu quả sử dụng tài nguyên (Resource Efficiency)** của đề tài.

#### Ý nghĩa đối với việc thay đổi hệ thống
- Nếu $\eta_\text{cost}$ thấp ($< 5\%$): Thuật toán cấp phát quá dè dặt, giữ mức dung lượng cao quá lâu sau khi hết đỉnh tải $\to$ Cần hạ ngưỡng khôi phục `restore_ratio` từ $0.60$ xuống $0.50$ hoặc giảm `idle_timeout` giải phóng luồng.

---

### Metric 4: Churn Rate / Scale Flapping ($N_\text{scale}$) — Tần suất Biến động Cấp phát

#### Định nghĩa & Phương thức đo
$$N_\text{scale} = \text{Số lần thực hiện hành động (Scale Up} \leftrightarrow \text{Scale Down)} \text{ trong cửa sổ thời gian } T$$

- Đo lường số lần Policy Engine chuyển đổi trạng thái giữa `REROUTE` (kích hoạt kênh dung lượng cao/tuyến phụ) và `RESTORE` (thu hồi về tuyến chính).

#### Mối quan hệ mật thiết với False Alarms
- Khi AI dự báo sai (False Positive / False Alarm: báo có đột biến nhưng thực tế không có), hệ thống sẽ Scale Up nhầm, rồi ngay sau đó nhận ra tải thấp và Scale Down lại.
- Hành vi này tạo ra hiện tượng **Scale Flapping (dao động con lắc)**: Băng thông liên tục co giãn, Flow Rules liên tục bị cài/xóa trên switch.
- Do đó, thay vì theo dõi một chỉ số rời rạc là số cảnh báo sai, ta đo trực tiếp **Churn Rate**. Nếu Churn Rate cao, chắc chắn mô hình đang bị nhiễu và dính nhiều False Alarms.

#### Tại sao metric này đặc biệt quan trọng trong SDN?
- Mọi lần Scale Up / Scale Down đều kéo theo chi phí điều khiển (Control Plane Overhead): CPU Controller phải tính toán, gửi `OFPFlowMod`, làm gián đoạn tạm thời bảng chuyển tiếp phần cứng (TCAM update).
- Một giải pháp AI tốt phải thỏa mãn tính chất: **Chỉ scale khi thực sự cần thiết, và duy trì trạng thái ổn định lâu nhất có thể**.

#### Ý nghĩa đối với việc thay đổi hệ thống
- Nếu $N_\text{scale}$ quá cao: Xuất hiện hiện tượng dao động $\to$ Cần áp dụng **vùng đệm trễ (Hysteresis)** giữa ngưỡng kích hoạt ($85\%$) và ngưỡng giải phóng ($60\%$), hoặc yêu cầu dự báo vượt ngưỡng phải kéo dài liên tiếp $k \ge 2$ chu kỳ mới được hành động.

---

## 4. Ma trận tóm tắt & Mối liên hệ nhân quả giữa các Metrics

Dưới đây là sơ đồ suy luận cho thấy tại sao chỉ cần 4 metrics này là đủ bao quát toàn bộ hiệu năng của hệ thống AI:

```mermaid
flowchart TD
    subgraph "PHA 1: DỰ BÁO LƯU LƯỢNG (AI FORECASTING)"
        M1["M1: RMSE<br/>(Sai số dự báo phạt nặng đỉnh)"]
        M2["M2: Early Warning Time (T_warn)<br/>(Thời gian cảnh báo sớm)"]
    end

    subgraph "PHA 2: RA QUYẾT ĐỊNH CẤP PHÁT (ORCHESTRATION)"
        M3["M3: Bandwidth Cost Saving Ratio<br/>(Tỷ lệ tiết kiệm chi phí băng thông)"]
        M4["M4: Churn Rate / Flapping<br/>(Độ ổn định điều phối)"]
    end

    subgraph "HỆ QUẢ TẤT YẾU (KHÔNG CẦN ĐO RỜI RẠC)"
        C1["Khả năng dự báo đỉnh tải"]
        C2["SLA Improvement / Mất gói"]
        C3["Tổng dung lượng cấp phát tích lũy"]
        C4["False Alarms (Cảnh báo sai)"]
    end

    M1 -.->|"Suy ra được"| C1
    M2 -.->|"Quyết định"| C2
    M3 -.->|"Suy ra từ"| C3
    M4 -.->|"Bắt nguồn từ"| C4
```

### Bảng tổng kết đối chiếu mục tiêu

| Metric | Giá trị kỳ vọng | Hệ thống thay đổi điều gì khi metric không đạt? |
|:---|:---:|:---|
| **M1: RMSE** | Càng nhỏ càng tốt ($\le 2.0\text{ Mbps}$) | Tinh chỉnh siêu tham số mô hình AI (LSTM layers, Lookback sequence length). |
| **M2: Early Warning Time** | Đủ lớn trong ngưỡng ($2.0\text{s} \le T_\text{warn} \le 5.0\text{s}$) | Tăng horizon dự báo thời gian thực ($t + \Delta t$). |
| **M3: Bandwidth Cost Saving** | Tiết kiệm từ $20\% - 45\%$ | Điều chỉnh ngưỡng giải phóng tài nguyên và idle timeout của luồng. |
| **M4: Churn Rate (Flapping)** | Tối thiểu ($\le 2 \text{ lần / 5 phút thử nghiệm}$) | Bổ sung cơ chế trễ Hysteresis và bộ lọc làm mịn chuỗi dự báo (Exponential Moving Average). |

---

> **Kết luận:**  
> Thay vì dùng danh sách dàn trải gồm 8–10 chỉ số gây chồng chéo, việc tập trung vào bộ tứ **[RMSE — Early Warning Time — Bandwidth Cost Saving — Churn Rate]** cung cấp một bức tranh toàn vẹn, khoa học và chặt chẽ nhất:  
> - **M1 & M2** chứng minh mô hình AI thông minh và nhạy bén.  
> - **M3 & M4** chứng minh quyết định cấp phát mang lại giá trị kinh tế thực tế và giữ vững sự ổn định của mạng SDN.
