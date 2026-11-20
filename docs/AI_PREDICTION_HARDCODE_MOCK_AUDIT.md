# Báo Cáo Rà Soát & Kiểm Kê: Mock Data và Hardcode trong Khối AI Dự Báo (AI Traffic Prediction)

> **Căn cứ thực hiện:** Nguyên tắc Hiến pháp **Principle VIII (Absolute Prohibition of Hardcoding, Silent Fallbacks & Mock Data)** theo [constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md).  
> **Thời điểm rà soát:** Sau khi dọn sạch hoàn toàn các thành phần của mô hình cũ (LSTM).

---

## 📌 Tổng Quan Rà Soát

Sau khi loại bỏ toàn bộ các tham chiếu liên quan đến mô hình cũ (LSTM) trên toàn hệ thống (Backend, Frontend, Docs), chúng tôi thực hiện kiểm toán sâu tầng 2 (Backend AI Engine) và tầng 3 (Frontend Web NOC) để phát hiện các vị trí còn tồn tại dữ liệu giả lập (Mock Data), hằng số bù cứng (Hardcoded Bias), hoặc văn bản mô phỏng tĩnh (Mock UI Text).

---

## 📋 Chi Tiết Các Điểm Phát Hiện & Đề Xuất Xử Lý

### ⚠️ Điểm 1: Dữ Liệu Giả Lập Ngẫu Nhiên trong [train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py)

* **Vị trí tệp:** [backend_ai/ai/train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py#L38-L45)
* **Hiện trạng mã nguồn:**
  ```python
  # Trong hàm train_model():
  for epoch in range(epochs):
      # Sequence data: batch_size=16, seq_len=10, feature=1
      dummy_inputs = torch.randn(16, 10, 1)
      dummy_targets = torch.randn(16, 1)

      optimizer.zero_grad()
      outputs = model(dummy_inputs)
      loss = criterion(outputs, dummy_targets)
      loss.backward()
      optimizer.step()
  ```
* **Bản chất vi phạm (Principle VIII):**
  * Script huấn luyện trước đây sử dụng `torch.randn` để sinh tensor ngẫu nhiên (Gaussian Noise / Mock Data) nhằm tạo nhanh checkpoint mô hình, thay vì đọc và tiền xử lý dữ liệu đo đạc thực tế từ tệp [traffic_dataset.csv](file:///home/pbl4/PBL4/data/processed/traffic_dataset.csv).
  * Điều này dẫn đến việc mô hình PyTorch được nạp vào hệ thống chỉ học các trọng số từ nhiễu ngẫu nhiên, không có khả năng dự đoán chính xác diễn biến mạng thực tế.
* **Khuyến nghị & Hướng giải quyết:**
  * Khi quyết định chọn kiến trúc mô hình mới (ví dụ **GRU**), ta sẽ tái cấu trúc `train.py`:
    1. Sử dụng thư viện `pandas` nạp dữ liệu từ [traffic_dataset.csv](file:///home/pbl4/PBL4/data/processed/traffic_dataset.csv).
    2. Chuẩn hóa chuỗi dữ liệu (MinMaxScaler/StandardScaler).
    3. Tạo các cặp chuỗi quan sát $X = [x_{t-k}, \dots, x_t]$ và nhãn $y = x_{t+\text{horizon}}$.
    4. Huấn luyện mô hình và lưu trọng số thực nghiệm ra `data/checkpoints/gru_model.pt`.

---

### ⚠️ Điểm 2: Hằng Số Cộng Bù Cứng (Hardcoded Bias) trong [predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py)

* **Vị trí tệp:** [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L48-L57)
* **Hiện trạng mã nguồn:**
  ```python
  # Heuristic Predictor (Moving Average + Trend Growth)
  if len(recent_sequence) >= 2:
      trend = (recent_sequence[-1] - recent_sequence[0]) / len(recent_sequence)
  else:
      trend = 0.0

  predicted = last_bw + (trend * 1.5) + (2.5 if last_bw > 5.0 else 0.5)
  return max(0.0, round(predicted, 1))
  ```
* **Bản chất vi phạm (Principle VIII):**
  * Phần `+ (2.5 if last_bw > 5.0 else 0.5)` là một giá trị cộng bù cố định (Hardcoded Bias) được cài đặt để mô phỏng sự tăng tải ảo trong kịch bản demo.
  * Nếu lưu lượng mạng hoàn toàn đi ngang (băng thông phẳng với $\text{trend} = 0.0$, ví dụ $10.0\text{ Mbps}$ liên tục), công thức này vẫn tự ý cộng thêm $2.5\text{ Mbps}$, khiến dự báo sai lệch thành $12.5\text{ Mbps}$ ở mỗi chu kỳ 1s.
* **Khuyến nghị & Hướng giải quyết:**
  * Chuẩn hóa lại công thức Heuristic ngoại suy tuyến tính thuần toán học dựa trên xu hướng thực tế của chuỗi quan sát:
    $$\text{trend} = \frac{x_n - x_0}{n}, \quad \hat{y} = \max\left(0.0, \, x_n + \text{trend} \times \Delta t\right)$$
  * Tuyệt đối không dùng các hằng số bù cứng tùy tiện (`2.5`, `0.5`).

---

### ⚠️ Điểm 3: Văn Bản và Chỉ Số Tĩnh (Mock UI / Static Text) trên Frontend [AiPredictionView.tsx](file:///home/pbl4/PBL4/frontend/src/components/AiPredictionView.tsx)

* **Vị trí tệp:** [frontend/src/components/AiPredictionView.tsx](file:///home/pbl4/PBL4/frontend/src/components/AiPredictionView.tsx)
* **Hiện trạng mã nguồn:**
  1. **Thẻ 1 — Link được dự báo nghẽn (Dòng 74–82):**
     * Text gán cứng: `"WAN2 Path B (S16)"` và `"Remote Edge S12 -> Core S7"`.
     * Khi hệ thống chạy trên topology khác hoặc chuyển hướng sang Path khác, giao diện vẫn hiển thị link cứng này.
  2. **Thẻ 4 — Độ tin cậy mô hình & Sai số (Dòng 107–115 & 150):**
     * Con số gán tĩnh: `"94.8% Confidence"`, `"MAE = 1.82 Mbps"`, `"RMSE 2.41"`.
     * Các số này không được tính toán động từ checkpoint hay kết quả suy luận thực tế.
  3. **Khối giải thích suy luận AI — AI Explanation (Dòng 134–144):**
     * Cố định 3 đoạn văn bản mô phỏng:
       * *"Băng thông trên tuyến S12 -> S16 tăng liên tục trong 5 cửa sổ đo gần nhất (+4.2 Mbps/s)."*
       * *"Mô hình AI nhận diện mẫu lưu lượng có biên độ tương tự sự kiện Traffic Surge lịch sử."*
       * *"Kích hoạt tự động chính sách AUTO-REROUTE chuyển hướng luồng sang đường dự phòng WAN3 (S17)..."*
* **Bản chất vi phạm (Principle VIII):**
  * Các chuỗi văn bản và số liệu trên là nội dung mẫu (Mock Presentation) phục vụ giai đoạn dựng khung giao diện ban đầu (Proof of Concept).
* **Khuyến nghị & Hướng giải quyết:**
  * Đọc động thông tin tuyến từ `system_state["active_path"]` và topology metadata.
  * Tự động sinh nội dung giải thích (Explanation generation) dựa trên giá trị độ dốc tăng trưởng `trend` thực tế và hành động đề xuất từ `policy_engine`.

---

## 🛠️ Kế Hoạch Khắc Phục (Action Plan)

| Hạng mục | Tệp bị ảnh hưởng | Mức độ ưu tiên | Hành động xử lý |
| :--- | :--- | :---: | :--- |
| **Công thức Heuristic** | `backend_ai/ai/predictor.py` | Cao | Loại bỏ hằng số bù `+ 2.5`, chuyển sang ngoại suy xu hướng thuần toán học $\hat{y} = x_n + \text{trend} \cdot \Delta t$. |
| **Dữ liệu huấn luyện** | `backend_ai/ai/train.py` | Trung bình (Chờ chọn GRU) | Viết `Dataset` class đọc từ `data/processed/traffic_dataset.csv`. |
| **Dynamic Explanation UI** | `frontend/src/components/AiPredictionView.tsx` | Trung bình | Ràng buộc các thẻ giải thích với telemetry props từ Backend thay vì text tĩnh. |
