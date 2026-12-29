# Báo Cáo Kết Quả Thử Nghiệm Tối Ưu GRU (Residual Prediction & Cosine LR Scheduler)

Tài liệu này ghi nhận kết quả thực nghiệm phiên bản **Optimized GRU** (`residual=True`, `scheduler="cosine"`) chạy trên [train_gru.ipynb](./train_gru.ipynb) và đối chứng khoa học với **Baseline GRU** ([gru_baseline_report.md](./gru_baseline_report.md)).

---

## 1. Cấu Hình & Thay Đổi So Với Baseline

- **Checkpoint lưu mới:** `data/checkpoints/gru_model.pt` (`158,117` bytes)
- **Checkpoint đối chứng:** `data/checkpoints/gru_model_baseline.pt` (`157,861` bytes)
- **Dataset & Phân chia:** `data/processed/all_clean_segments.csv` (`471.2 MB`, `train=5,231,449`, `val=1,059,455`, `test=1,084,270`)
- **Thiết bị:** `NVIDIA GeForce RTX 2050` (CUDA, PyTorch `2.7.1+cu118`)
- **Các cải tiến áp dụng:**
  - `residual = True`: Skip-connection $\hat{y} = x_t + \Delta_{\text{GRU}}$ thay cho dự báo trực tiếp giá trị tuyệt đối.
  - `scheduler = "cosine"` (`CosineAnnealingLR`): Giảm dần `lr` từ `1.00e-03` xuống `1.00e-05` theo 15 epochs (`min_lr = 1e-5`).
  - Các tham số còn lại giữ cố định để đảm bảo so sánh công bằng (`feature_mode="bw_delta"`, `scale_mode="window_max"`, `loss_fn="smooth_l1"`, `lookback=10`, `horizon_steps=1`, `hidden_size=64`, `num_layers=2`, `dropout=0.1`, `batch_size=1024`, `seed=42`).

---

## 2. Tiến Trình Huấn Luyện (15 Epochs)

| Epoch | LR | Train Loss (`SmoothL1`) | Val RMSE (Mbps) | Best Val RMSE (Mbps) | Time (s) |
|---:|---:|---:|---:|---:|---:|
| 1/15 | 1.00e-03 | 0.190421 | 15.4904 | 15.4904 | 71.60 |
| 2/15 | 9.89e-04 | 0.189945 | 15.4467 | 15.4467 | 75.68 |
| **3/15** | **9.57e-04** | **0.189878** | **15.2645** | **15.2645** | **60.86** |
| 4/15 | 9.05e-04 | 0.189843 | 15.4392 | 15.2645 | 86.68 |
| 5/15 | 8.36e-04 | 0.189822 | 15.3854 | 15.2645 | 100.97 |
| 6/15 | 7.52e-04 | 0.189803 | 15.4286 | 15.2645 | 106.02 |
| 7/15 | 6.58e-04 | 0.189787 | 15.4627 | 15.2645 | 82.82 |
| 8/15 | 5.57e-04 | 0.189766 | 15.3098 | 15.2645 | 54.73 |
| 9/15 | 4.53e-04 | 0.189752 | 15.4432 | 15.2645 | 54.35 |
| 10/15 | 3.52e-04 | 0.189734 | 15.4724 | 15.2645 | 54.70 |
| 11/15 | 2.58e-04 | 0.189721 | 15.4437 | 15.2645 | 54.28 |
| 12/15 | 1.74e-04 | 0.189709 | 15.4249 | 15.2645 | 54.35 |
| 13/15 | 1.05e-04 | 0.189699 | 15.4018 | 15.2645 | 54.33 |
| 14/15 | 5.28e-05 | 0.189693 | 15.4315 | 15.2645 | 56.65 |
| 15/15 | 2.08e-05 | 0.189687 | 15.4203 | 15.2645 | 89.72 |

**Metrics tổng kết trên checkpoint:**
- `val_rmse` (tốt nhất tại Epoch 3): **`15.2645` Mbps**
- `test_rmse`: **`9.9792` Mbps**
- `confidence_score`: **`0.5498`**

![Đồ thị Train Loss và Validation RMSE của Optimized GRU](./assets/gru_optimized_training_curve.png)

---

## 3. Bảng Benchmark Toàn Diện Trên Tập Test (`1,084,270` Mẫu)

| Model | RMSE (Mbps) | MAE (Mbps) | sMAPE (%) | R² Score | Eval Time (s) | RMSE vs Naive | MAE vs Naive |
|:---|---:|---:|---:|---:|---:|:---|:---|
| Naive (Last Value) | 12.5363 | 2.6391 | 72.80 | 0.6801 | 0.0027 | +0.00% | +0.00% |
| Moving Average (MA-5) | 10.2897 | 2.2938 | 74.26 | 0.7845 | 0.0121 | +17.92% | +13.08% |
| Moving Average (MA-10) | 10.0641 | 2.2913 | 78.45 | 0.7938 | 0.0128 | +19.72% | +13.18% |
| **Baseline GRU** | **9.9557** | **2.2169** | **74.19** | **0.7982** | 2.3184 | **+20.59%** | **+16.00%** |
| GRU (`bw_delta`, Res) | 9.9792 | 2.2461 | 75.71 | 0.7973 | 1.9929 | +20.40% | +14.89% |

- **GRU (`bw_delta`, Res)** giảm **`20.40%`** `RMSE` và **`14.89%`** `MAE` so với **Naive**, giảm **`0.84%`** `RMSE` và **`1.97%`** `MAE` so với **MA-10**.

![Biểu đồ cột so sánh RMSE và MAE giữa các mô hình](./assets/gru_optimized_benchmark_chart.png)

---

## 4. Đối Chứng Trực Tiếp: Baseline GRU vs. GRU (Residual + Cosine)

| Chỉ số đánh giá (Test Set `1,084,270` mẫu) | Baseline GRU (`gru_model_baseline.pt`) | Optimized GRU (`Res + Cosine`) | Chênh lệch |
|:---|---:|---:|---:|
| Best Val RMSE (Mbps) | **15.2517** *(Epoch 15)* | 15.2645 *(Epoch 3)* | +0.0128 Mbps |
| Test RMSE (Mbps) | **9.9557** | 9.9792 | +0.0235 Mbps (+0.24%) |
| Test MAE (Mbps) | **2.2169** | 2.2461 | +0.0292 Mbps (+1.32%) |
| sMAPE (%) | **74.19** | 75.71 | +1.52% |
| R² Score | **0.7982** | 0.7973 | -0.0009 |
| Confidence Score | **0.5508** | 0.5498 | -0.0010 |
| Dự báo mẫu tăng tải (`40..58` Mbps) | 56.9 Mbps | **57.3 Mbps** | Bám đỉnh sát hơn (+0.4 Mbps) |
| Dự báo mạng rảnh (`0.0` Mbps $\times 10$) | 0.0 Mbps | 0.0 Mbps | Tương đương |

![So sánh Thực tế vs GRU Dự báo trên 120 bước cuối inst_3](./assets/gru_optimized_inst3_comparison.png)

---

## 5. Phân Tích Khoa Học & Kết Luận Lựa Chọn Mô Hình

1. **Tác động của Residual Prediction trên tập `agg_10_minutes`:**
   - Trên mẫu tăng tuyến tính mượt (`40..58` Mbps), skip-connection $\hat{y} = x_t + \Delta$ giúp dự báo bám sát đỉnh hơn (`57.3` Mbps so với `56.9` Mbps của Baseline, giảm xu hướng kéo tụt về trung bình).
   - Tuy nhiên, trên tập CESNET `agg_10_minutes` (mỗi điểm là tổng hợp 10 phút có nhiều xung nhiễu đơn lẻ: `Naive RMSE = 12.5363 Mbps` cao hơn nhiều so với `MA-10 RMSE = 10.0641 Mbps`), việc neo đầu ra trực tiếp vào bước cuối $x_t$ khiến mô hình hơi nhạy hơn với nhiễu tức thời ở bước cuối trên các tổ chức dao động mạnh, làm `Test RMSE` nhích nhẹ `0.0235 Mbps` (`9.9792` vs `9.9557`).
2. **Tác động của Cosine LR Scheduler:**
   - Nhờ `Residual + Cosine`, `Train Loss` cuối giảm sâu hơn (`0.189687` so với `0.189707`) và mô hình đạt `Best Val RMSE` rất sớm ngay tại **Epoch 3** (`15.2645` Mbps) khi `lr = 9.57e-04`, sau đó không vượt qua được mốc Epoch 3 khi `lr` giảm tiếp.
3. **Quyết định kỹ thuật cho bước tiếp theo:**
   - **Trên tập CESNET (`agg_10_minutes`):** Giữ **Baseline GRU (`gru_model_baseline.pt`)** làm phiên bản tốt nhất về mặt chỉ số (`RMSE = 9.9557`, `MAE = 2.2169`, `R² = 0.7982`).
   - **Khi chuyển sang dữ liệu Mininet thực tế (`0.5s/mẫu`):** Vì chuỗi `0.5s` có tính liên tục cao hơn nhiều so với bước `10 phút`, nên thử nghiệm lại cả 2 cấu hình (`residual=False` và `residual=True`) trên dữ liệu Mininet để chọn bản tối ưu nhất cho bài toán `T+5s`.
