# Báo Cáo Kết Quả Baseline GRU (`gru_model_baseline.pt`)

Tài liệu này lưu lại toàn bộ cấu hình, lịch sử huấn luyện, bảng số liệu benchmark và các biểu đồ trực quan của phiên bản **Baseline GRU** từ [train_gru.ipynb](./train_gru.ipynb), phục vụ đối chứng trước/sau khi tối ưu mô hình (`Baseline GRU vs. Optimized GRU`) trong báo cáo PBL4.

---

## 1. Thông Tin Checkpoint & Cấu Hình Huấn Luyện

- **Checkpoint sao lưu:** `data/checkpoints/gru_model_baseline.pt` (`157,861` bytes)
- **Dataset:** `data/processed/all_clean_segments.csv` (`471.2 MB`, `251` tổ chức sạch sau lọc)
- **Thiết bị huấn luyện:** `NVIDIA GeForce RTX 2050` (CUDA, PyTorch `2.7.1+cu118`)
- **Phân chia tập dữ liệu (theo `id_time`):**
  - `train_samples`: `5,231,449`
  - `val_samples`: `1,059,455`
  - `test_samples`: `1,084,270`
- **Cấu hình mô hình & siêu tham số:**
  - `model_type`: `GRU` (`input_size=2`, `hidden_size=64`, `num_layers=2`, `dropout=0.1`)
  - `feature_mode`: `bw_delta` (`[bandwidth_mbps, delta_bw]`)
  - `scale_mode`: `window_max` (`min_window_scale=0.05` Mbps)
  - `loss_fn`: `smooth_l1` (`nn.SmoothL1Loss()`)
  - `lookback`: `10` | `horizon_steps`: `1` | `stride`: `1`
  - `epochs`: `15` | `batch_size`: `1024` | `lr`: `0.001` | `seed`: `42`

---

## 2. Tiến Trình Huấn Luyện (15 Epochs)

| Epoch | Train Loss (`SmoothL1`) | Val RMSE (Mbps) | Best Val RMSE (Mbps) | Time (s) |
|---:|---:|---:|---:|---:|
| 1/15 | 0.190388 | 15.5770 | 15.5770 | 69.71 |
| 2/15 | 0.189901 | 15.4776 | 15.4776 | 83.18 |
| 3/15 | 0.189833 | 15.3545 | 15.3545 | 80.21 |
| 4/15 | 0.189797 | 15.6130 | 15.3545 | 54.48 |
| 5/15 | 0.189779 | 15.7425 | 15.3545 | 57.14 |
| 6/15 | 0.189765 | 15.4524 | 15.3545 | 59.83 |
| 7/15 | 0.189761 | 15.3334 | 15.3334 | 69.77 |
| 8/15 | 0.189745 | 15.3645 | 15.3334 | 54.52 |
| 9/15 | 0.189736 | 15.7372 | 15.3334 | 71.56 |
| 10/15 | 0.189734 | 15.5254 | 15.3334 | 93.34 |
| 11/15 | 0.189723 | 15.3023 | 15.3023 | 75.51 |
| 12/15 | 0.189724 | 15.5349 | 15.3023 | 69.59 |
| 13/15 | 0.189718 | 15.6226 | 15.3023 | 86.68 |
| 14/15 | 0.189712 | 15.4513 | 15.3023 | 70.93 |
| **15/15** | **0.189707** | **15.2517** | **15.2517** | **93.29** |

**Metrics tổng kết trên checkpoint:**
- `val_rmse`: **`15.2517` Mbps**
- `test_rmse`: **`9.9557` Mbps**
- `confidence_score`: **`0.5508`**

![Đồ thị Train Loss và Validation RMSE của Baseline GRU](./assets/gru_baseline_training_curve.png)

---

## 3. Bảng Benchmark So Sánh (Naive / Moving Average vs. Baseline GRU)

Đánh giá công bằng trên cùng **`1,084,270` mẫu Test**:

| Model | RMSE (Mbps) | MAE (Mbps) | sMAPE (%) | R² Score | Eval Time (s) | RMSE vs Naive | MAE vs Naive |
|:---|---:|---:|---:|---:|---:|:---|:---|
| Naive (Last Value) | 12.5363 | 2.6391 | 72.80 | 0.6801 | 0.0001 | +0.00% | +0.00% |
| Moving Average (MA-5) | 10.2897 | 2.2938 | 74.26 | 0.7845 | 0.0115 | +17.92% | +13.08% |
| Moving Average (MA-10) | 10.0641 | 2.2913 | 78.45 | 0.7938 | 0.0126 | +19.72% | +13.18% |
| **Baseline GRU (`bw_delta`)** | **9.9557** | **2.2169** | **74.19** | **0.7982** | 2.3570 | **+20.59%** | **+16.00%** |

**Điểm nổi bật:**
- Giảm **`20.59%`** `RMSE` và **`16.00%`** `MAE` so với **Naive**.
- Giảm **`1.08%`** `RMSE` và **`3.25%`** `MAE` so với **Moving Average (MA-10)**.

![Biểu đồ cột so sánh RMSE và MAE trên tập Test](./assets/gru_baseline_benchmark_chart.png)

---

## 4. Kiểm Chứng Suy Luận Thực Tế (`TrafficPredictor` & `inst_3`)

- **Mẫu tăng tải (`[40, 42, ..., 58]` Mbps, `surge_threshold_mbps=42.5`):**
  - `predicted_bandwidth`: **`56.9` Mbps**, `surge_risk`: **`True`**, `confidence_score`: **`0.5508`**
- **Mẫu mạng rảnh (`0.0` Mbps $\times 10$):** **`0.0` Mbps**

![So sánh Thực tế vs GRU Dự báo trên 120 bước cuối inst_3](./assets/gru_baseline_inst3_comparison.png)

---

## 5. Khung Đối Chứng Cho Lần Tối Ưu Tiếp Theo (Baseline GRU vs. Optimized GRU)

| Chỉ số đánh giá (Test Set `1,084,270` mẫu) | Baseline GRU (`gru_model_baseline.pt`) | Optimized GRU (`Res + Cosine`) | Chênh lệch / Cải thiện |
|:---|---:|---:|---:|
| Best Val RMSE (Mbps) | **`15.2517`** | `15.2645` | +0.0128 Mbps |
| Test RMSE (Mbps) | **`9.9557`** | `9.9792` | +0.0235 Mbps |
| Test MAE (Mbps) | **`2.2169`** | `2.2461` | +0.0292 Mbps |
| sMAPE (%) | **`74.19`** | `75.71` | +1.52% |
| R² Score | **`0.7982`** | `0.7973` | -0.0009 |
| Confidence Score | **`0.5508`** | `0.5498` | -0.0010 |

*(Xem phân tích chi tiết tại [gru_optimized_report.md](./gru_optimized_report.md).)*
