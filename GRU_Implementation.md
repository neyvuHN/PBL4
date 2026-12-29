# TRIỂN KHAI MÔ HÌNH DỰ ĐOÁN BĂNG THÔNG BẰNG GRU (STEP-BY-STEP)

> **Phạm vi:** Trình bày chi tiết từng bước triển khai mô hình dự báo lưu lượng mạng `GRUForecaster` trong hệ thống PBL4 — từ trích xuất đặc trưng, kiến trúc mạng PyTorch, quy trình huấn luyện/finetune, suy luận thời gian thực (Inference) đến tích hợp vào vòng lặp điều phối SDN (`AUTO_AI`).

---

## Tổng quan kiến trúc Pipeline GRU

```text
Telemetry (Ryu OFPPortStatsReply)
   │
   ▼ (Chuỗi lịch sử bandwidth_mbps độ dài = lookback)
1. Feature Engineering (backend_ai/ai/features.py)
   ├── feature_mode: 'bw_only' (1D) hoặc 'bw_delta' (2D: [bw, delta_bw])
   └── scale_mode: 'zscore' (FeatureScaler) hoặc 'window_max' (WindowMaxScaler)
   │
   ▼ Tensor shape (1, lookback, input_size)
2. GRUForecaster (backend_ai/ai/model.py)
   └── nn.GRU (nhiều tầng) -> nn.Linear(hidden_size, 1) [+ Residual Skip Connection]
   │
   ▼ Inverse Transform về Mbps
3. TrafficPredictor (backend_ai/ai/predictor.py)
   └── Trả về predicted_bw_mbps tại T + horizon_seconds (Zero Fallback)
   │
   ▼
4. Decision & Orchestration (backend_ai/api/routes.py)
   └── AUTO_AI dùng predicted_bw_mbps để kích hoạt REROUTE / AUTO_SCALE sớm trước khi nghẽn
```

---

## Bước 1: Trích xuất đặc trưng & Chuẩn hóa dùng chung (`backend_ai/ai/features.py`)

**Mục đích:** Đảm bảo logic tiền xử lý dữ liệu **giống nhau 100%** giữa lúc huấn luyện (`train.py`) và lúc suy luận (`predictor.py`), triệt tiêu hoàn toàn lỗi *train-serve skew*.

1. **Hai chế độ đặc trưng (`FEATURE_MODES`):**
   - `'bw_only'` (`input_size = 1`): Chỉ dùng chuỗi băng thông `[bandwidth_mbps]`.
   - `'bw_delta'` (`input_size = 2`): Dùng cặp `[bandwidth_mbps, delta_bw]` với sai phân bậc 1 nhân quả ($\Delta bw_t = bw_t - bw_{t-1}$), giúp GRU bắt nhạy tốc độ tăng/giảm đột biến.
2. **Hai chế độ chuẩn hóa (`SCALE_MODES`):**
   - `'zscore'`: Chuẩn hóa theo `mean` và `std` của tập huấn luyện.
   - `'window_max'`: Chuẩn hóa theo giá trị lớn nhất trong cửa sổ `lookback` hiện tại.

```python
# backend_ai/ai/features.py
def extract_feature_matrix(window: Sequence[float], feature_mode: str) -> np.ndarray:
    mode = validate_feature_mode(feature_mode)
    bw = np.asarray(window, dtype=np.float32)
    if mode == "bw_only":
        return bw.reshape(-1, 1)

    # mode == "bw_delta": Sai phân bậc 1 nhân quả (delta[0] = 0.0, delta[t] = bw[t] - bw[t-1])
    delta = np.diff(bw, prepend=bw[0])
    return np.column_stack((bw, delta)).astype(np.float32)
```

---

## Bước 2: Định nghĩa kiến trúc mạng `GRUForecaster` (`backend_ai/ai/model.py`)

**Mục đích:** Xây dựng mạng nơ-ron hồi quy GRU đa tầng dự báo giá trị băng thông tại tương lai $T + \text{horizon}$.

- **Cấu trúc:**
  - `self.gru = nn.GRU(input_size, hidden_size=64, num_layers=2, batch_first=True, dropout=0.1)`
  - `self.fc = nn.Linear(hidden_size, 1)`: Lấy vector ẩn ở bước thời gian cuối cùng (`out[:, -1, :]`) đưa qua lớp Linear để xuất ra 1 giá trị dự báo.
  - **Residual Skip-Connection (`residual=True`):** Cộng phần dư dự báo vào giá trị băng thông đã chuẩn hóa ở bước cuối cùng (`x[:, -1, 0:1] + pred`), giúp mô hình hội tụ nhanh và bám sát xu hướng tuyến tính khi tải biến thiên mạnh.

```python
# backend_ai/ai/model.py
class GRUForecaster(nn.Module):
    def __init__(self, input_size: int = 1, hidden_size: int = 64, num_layers: int = 2,
                 dropout: float = 0.1, residual: bool = False):
        super(GRUForecaster, self).__init__()
        self.gru = nn.GRU(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.fc = nn.Linear(hidden_size, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.gru(x)
        pred = self.fc(out[:, -1, :])
        if self.residual:
            return x[:, -1, 0:1] + pred
        return pred
```

---

## Bước 3: Huấn luyện & Finetune (`backend_ai/ai/train.py`)

**Mục đích:** Huấn luyện từ đầu hoặc finetune từ checkpoint có sẵn trên dữ liệu chuỗi thời gian thật (CSV / NPY), lưu ra file checkpoint chuẩn (mặc định `data/checkpoints/gru_model.pt` hoặc `gru_model_finetuned.pt`).

- **Quy trình:**
  1. Nạp dữ liệu chuỗi thời gian, cắt thành các cửa sổ trượt `(X, y)` với độ dài `lookback` và bước nhảy dự báo `horizon_seconds`.
  2. Khởi tạo `GRUForecaster`; nếu finetune thì gọi `_load_pretrained_gru_weights()` (kiểm tra `ckpt.get("model_type") == "GRU"`, Fail-Fast nếu lệch kiến trúc).
  3. Huấn luyện với hàm mất mát (MSE/SmoothL1), lưu kèm đầy đủ metadata vào checkpoint: `model_state_dict`, `model_type: "GRU"`, `feature_mode`, `scale_mode`, `lookback`, `horizon_seconds`, `scaler_state`.

---

## Bước 4: Suy luận thời gian thực (`backend_ai/ai/predictor.py`)

**Mục đích:** Nạp checkpoint GRU và thực hiện dự báo băng thông `T + horizon_seconds` trong môi trường production với nguyên tắc **Zero Fallback (Principle VIII)**.

- **Cơ chế hoạt động của `TrafficPredictor`:**
  1. **Nạp Checkpoint:** Đọc `AI_GRU_CHECKPOINT_PATH` (mặc định `data/checkpoints/gru_model_finetuned.pt`), khôi phục đúng `feature_mode`, `scale_mode`, `lookback`, `horizon_seconds` và `scaler`.
  2. **Kiểm tra Warm-up (`InsufficientHistoryError`):** Nếu chuỗi lịch sử từ `TelemetryService` chưa đủ độ dài `lookback`, hệ thống **lập tức ném `InsufficientHistoryError`** chứ không tự bịa số liệu hay dùng heuristic thay thế.
  3. **Dự báo:** Trích xuất ma trận đặc trưng qua `extract_feature_matrix()`, chuẩn hóa bằng `scaler`, chạy `model(tensor)` trong `torch.no_grad()`, rồi giải chuẩn hóa (inverse transform) về đơn vị `Mbps`.

---

## Bước 5: Tích hợp vào vòng lặp điều phối `AUTO_AI` (`backend_ai/api/routes.py`)

**Mục đích:** Dùng giá trị dự báo `predicted_bw_mbps` để **chủ động phòng ngừa nghẽn** trước khi nghẽn thực sự xảy ra (`T + horizon_seconds`).

- **Phân biệt 4 chế độ trong `routes.py` (L709–L712):**
  - **Case 3 (`AUTO_AI` / `AUTO_AI_SCALE`):** Dùng **GRU Forecast** (`predicted_bw_mbps`) + **Cost Steering** + **Dynamic Bandwidth Scaling**.
  - **Case 2 (`AUTO_AI_STEER`):** Dùng **GRU Forecast** + **Cost Steering** (tắt Scaling).
  - **Case 1 (`BASELINE_1`):** Reactive Cost Steering theo `current_bw` (bỏ qua GRU).
  - **Least-Loaded (`BASELINE_LEAST_LOADED`):** Reactive thuần tải nghẽn $U_p$ theo `current_bw` (bỏ qua GRU).
