# --- CELL 1 ---# 1. Khai báo các thư viện chuẩn
import os
import sys
import json
import random
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score

# Cố định random seed để kết quả có tính tái lập (Reproducibility)
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

print(f"✅ Đã nạp thành công các thư viện!")
print(f" - PyTorch Version: {torch.__version__}")
print(f" - Thiết bị tính toán: {'CUDA GPU' if torch.cuda.is_available() else 'CPU (Được khuyến nghị cho SDN)'}")
# --- CELL 2 ---# ==============================================================================
# 📁 CẤU HÌNH DỮ LIỆU ĐẦU VÀO
# ==============================================================================
# Đường dẫn tới file CSV chứa dữ liệu chuỗi thời gian mạng
# (Mặc định sử dụng dataset đo đạc thực tế của hệ thống Mininet nếu có, hoặc trỏ tới file mới)
DATASET_PATH = "../data/processed/traffic_dataset.csv"

# Tên cột chứa giá trị băng thông cần dự đoán trong CSV (ví dụ: 'throughput_mbps', 'bandwidth', 'bytes')
TARGET_COLUMN = "throughput_mbps"

# ==============================================================================
# ⏱️ CẤU HÌNH CỬA SỔ CHUỖI THỜI GIAN (LOOKBACK & HORIZON)
# ==============================================================================
LOOKBACK = 10     # Số bước quan sát quá khứ (ví dụ 10 giây gần nhất)
HORIZON = 5       # Dự báo trước bao nhiêu bước (5 giây tiếp theo, T+5s)
TRAIN_RATIO = 0.8 # Tỷ lệ tập huấn luyện (80% train, 20% validation/test)

# ==============================================================================
# 🧠 CẤU HÌNH SIÊU THAM SỐ MÔ HÌNH GRU
# ==============================================================================
INPUT_SIZE = 1     # Đơn biến: chỉ dự báo từ chuỗi băng thông
HIDDEN_SIZE = 64   # Số lượng nơ-ron trạng thái ẩn của GRU
NUM_LAYERS = 2     # Số tầng GRU xếp chồng
DROPOUT = 0.1      # Tỷ lệ Dropout chống overfitting
LEARNING_RATE = 0.002
EPOCHS = 35        # Số vòng lặp huấn luyện
BATCH_SIZE = 16    # Kích thước mỗi batch

# ==============================================================================
# 💾 ĐƯỜNG DẪN XUẤT MÔ HÌNH (Sử dụng trực tiếp cho Backend SDN)
# ==============================================================================
CHECKPOINT_SAVE_PATH = "../data/checkpoints/gru_model.pt"
SCALER_SAVE_PATH = "../data/checkpoints/scaler_params.json"

print("✅ Đã thiết lập xong toàn bộ siêu tham số cấu hình!")
# --- CELL 3 ---if not os.path.exists(DATASET_PATH):
    print(f"⚠️ Không tìm thấy tệp tại: {DATASET_PATH}")
    print("👉 Vui lòng tải/đặt file CSV dữ liệu của bạn vào thư mục dự án và cập nhật lại biến DATASET_PATH ở Bước 2.")
    df = None
else:
    df = pd.read_csv(DATASET_PATH)
    print(f"✅ Nạp thành công tệp dữ liệu: {DATASET_PATH}")
    print(f" - Tổng số dòng dữ liệu: {len(df):,} mẫu")
    print(f" - Danh sách các cột: {list(df.columns)}")
    
    # Hiển thị 5 dòng đầu
    print(df.head())
    
    # Thống kê mô tả cột mục tiêu
    if TARGET_COLUMN in df.columns:
        stats = df[TARGET_COLUMN].describe()
        print(f"\n📈 Thống kê cột mục tiêu '{TARGET_COLUMN}':")
        print(f"  • Min:   {stats['min']:.2f} Mbps")
        print(f"  • Max:   {stats['max']:.2f} Mbps")
        print(f"  • Mean:  {stats['mean']:.2f} Mbps")
        print(f"  • Std:   {stats['std']:.2f} Mbps")
        
        # Vẽ đồ thị chuỗi thời gian gốc
        plt.figure(figsize=(14, 4))
        plt.plot(df[TARGET_COLUMN].values, color="#7c3aed", lw=1.5, label="Chuỗi băng thông thực tế")
        plt.title("Biểu đồ lưu lượng băng thông gốc theo thời gian", fontsize=13, fontweight="bold")
        plt.xlabel("Mốc thời gian (giây / mẫu)")
        plt.ylabel("Băng thông (Mbps)")
        plt.grid(True, linestyle="--", alpha=0.5)
        plt.legend()
        plt.tight_layout()
        # plt.show()
    else:
        print(f"❌ Cột '{TARGET_COLUMN}' không có trong file CSV. Vui lòng kiểm tra lại tên cột!")
# --- CELL 4 ---assert df is not None and TARGET_COLUMN in df.columns, "Vui lòng kiểm tra lại file dữ liệu trước khi tiếp tục!"

raw_values = df[TARGET_COLUMN].values.astype(np.float32)

# 1. Chuẩn hóa Min-Max Scaling
min_val = float(raw_values.min())
max_val = float(raw_values.max())
denom = max(1e-6, max_val - min_val)
normalized_values = (raw_values - min_val) / denom

# 2. Xây dựng cửa sổ trượt (Sliding Windows)
X_list, y_list = [], []
for i in range(len(normalized_values) - LOOKBACK - HORIZON + 1):
    X_list.append(normalized_values[i : i + LOOKBACK])
    y_list.append(normalized_values[i + LOOKBACK + HORIZON - 1])

X_all = np.array(X_list, dtype=np.float32)  # Shape: (N, LOOKBACK)
y_all = np.array(y_list, dtype=np.float32)  # Shape: (N,)

# 3. Tách tập Train và Test tuần tự theo thời gian
split_idx = int(len(X_all) * TRAIN_RATIO)
X_train, X_test = X_all[:split_idx], X_all[split_idx:]
y_train, y_test = y_all[:split_idx], y_all[split_idx:]

# Chuyển sang PyTorch Tensor với định dạng đầu vào (N, seq_len, 1)
X_train_tensor = torch.tensor(X_train).unsqueeze(-1)
y_train_tensor = torch.tensor(y_train).unsqueeze(-1)
X_test_tensor = torch.tensor(X_test).unsqueeze(-1)
y_test_tensor = torch.tensor(y_test).unsqueeze(-1)

# Tạo DataLoader
train_dataset = torch.utils.data.TensorDataset(X_train_tensor, y_train_tensor)
test_dataset = torch.utils.data.TensorDataset(X_test_tensor, y_test_tensor)

train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True)
test_loader = DataLoader(test_dataset, batch_size=BATCH_SIZE, shuffle=False)

print(f"✅ Tạo Sliding Windows thành công:")
print(f"  • Tập Train: {len(X_train)} mẫu (Input shape: {tuple(X_train_tensor.shape)})")
print(f"  • Tập Test:  {len(X_test)} mẫu (Input shape: {tuple(X_test_tensor.shape)})")
print(f"  • Tham số chuẩn hóa: min = {min_val:.2f}, max = {max_val:.2f}")
# --- CELL 5 ---class GRUForecaster(nn.Module):
    """
    Kiến trúc mạng thần kinh GRU dự báo chuỗi thời gian băng thông mạng.
    """
    def __init__(self, input_size=1, hidden_size=64, num_layers=2, dropout=0.1):
        super(GRUForecaster, self).__init__()
        self.gru = nn.GRU(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0
        )
        self.fc = nn.Linear(hidden_size, 1)

    def forward(self, x):
        # x có shape: (batch_size, seq_len, input_size)
        out, _ = self.gru(x)
        # Lấy hidden state ở bước cuối cùng out[:, -1, :]
        return self.fc(out[:, -1, :])

# Khởi tạo mô hình, hàm mất mát và tối ưu hóa
model = GRUForecaster(input_size=INPUT_SIZE, hidden_size=HIDDEN_SIZE, num_layers=NUM_LAYERS, dropout=DROPOUT)
criterion = nn.MSELoss()
optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE)

total_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
print(model)
print(f"\n🔥 Tổng số tham số có thể huấn luyện (Trainable Parameters): {total_params:,}")
# --- CELL 6 ---history = {"train_loss": [], "val_loss": []}
best_val_loss = float("inf")
best_model_state = None

print("🚀 Bắt đầu quá trình huấn luyện GRU...\n" + "="*60)

for epoch in range(1, EPOCHS + 1):
    # --- 1. PHA HUẤN LUYỆN (TRAINING) ---
    model.train()
    train_loss = 0.0
    for batch_x, batch_y in train_loader:
        optimizer.zero_grad()
        predictions = model(batch_x)
        loss = criterion(predictions, batch_y)
        loss.backward()
        optimizer.step()
        train_loss += loss.item() * len(batch_x)
    
    epoch_train_loss = train_loss / len(train_dataset)
    history["train_loss"].append(epoch_train_loss)
    
    # --- 2. PHA ĐÁNH GIÁ (VALIDATION) ---
    model.eval()
    val_loss = 0.0
    with torch.no_grad():
        for batch_x, batch_y in test_loader:
            val_preds = model(batch_x)
            v_loss = criterion(val_preds, batch_y)
            val_loss += v_loss.item() * len(batch_x)
            
    epoch_val_loss = val_loss / len(test_dataset)
    history["val_loss"].append(epoch_val_loss)
    
    # Lưu trạng thái mô hình tốt nhất (Best Model Checkpointing)
    if epoch_val_loss < best_val_loss:
        best_val_loss = epoch_val_loss
        best_model_state = model.state_dict().copy()
    
    if epoch % 5 == 0 or epoch == 1 or epoch == EPOCHS:
        print(f"Epoch [{epoch:02d}/{EPOCHS:02d}] | Train MSE: {epoch_train_loss:.6f} | Val MSE: {epoch_val_loss:.6f} | {'⭐️ Best Val' if epoch_val_loss == best_val_loss else ''}")

print("="*60 + f"\n🎉 Huấn luyện hoàn tất! Best Validation Loss: {best_val_loss:.6f}")

# Nạp lại trọng số tốt nhất
if best_model_state is not None:
    model.load_state_dict(best_model_state)
# --- CELL 7 ---plt.figure(figsize=(10, 4.5))
plt.plot(history["train_loss"], label="Training Loss (MSE)", color="#2563eb", lw=2)
plt.plot(history["val_loss"], label="Validation Loss (MSE)", color="#e11d48", lw=2, linestyle="--")
plt.title("Đường cong huấn luyện & Đánh giá (Learning Curves)", fontsize=13, fontweight="bold")
plt.xlabel("Epoch")
plt.ylabel("Mean Squared Error (MSE)")
plt.grid(True, linestyle=":", alpha=0.6)
plt.legend(fontsize=11)
plt.tight_layout()
# plt.show()
# --- CELL 8 ---model.eval()
with torch.no_grad():
    test_preds_norm = model(X_test_tensor).numpy().flatten()

# Giải mã ngược về đơn vị Mbps gốc
y_true_mbps = y_test * denom + min_val
y_pred_mbps = np.maximum(0.0, test_preds_norm * denom + min_val)

# 1. Tính toán các metrics chuẩn
mae = mean_absolute_error(y_true_mbps, y_pred_mbps)
rmse = np.sqrt(mean_squared_error(y_true_mbps, y_pred_mbps))
r2 = r2_score(y_true_mbps, y_pred_mbps)

# Tránh chia cho 0 khi tính MAPE với các điểm băng thông = 0
non_zero_mask = y_true_mbps > 0.5
if np.any(non_zero_mask):
    mape = np.mean(np.abs((y_true_mbps[non_zero_mask] - y_pred_mbps[non_zero_mask]) / y_true_mbps[non_zero_mask])) * 100.0
else:
    mape = 0.0

# Accuracy theo tỷ lệ dung sai sai số tuyệt đối <= 2.0 Mbps (Tolerance Accuracy)
tol_acc = np.mean(np.abs(y_true_mbps - y_pred_mbps) <= 2.0) * 100.0
mape_acc = max(0.0, 100.0 - mape)

print("="*65)
print("           📊 BẢNG TỔNG KẾT CHỈ SỐ ĐO LƯỜNG (AI METRICS)")
print("="*65)
print(f"  1. MAE (Mean Absolute Error):         {mae:.3f} Mbps")
print(f"  2. RMSE (Root Mean Square Error):     {rmse:.3f} Mbps {'(ĐẠT CHUẨN <= 2.0 Mbps ✅)' if rmse <= 2.0 else '(Cần tinh chỉnh thêm ⚠️)'}")
print(f"  3. MAPE (Mean Absolute % Error):      {mape:.2f} %")
print(f"  4. R² Score (Hệ số tương quan):       {r2:.4f} / 1.0000")
print(f"  5. Accuracy (100 - MAPE):             {mape_acc:.2f} %")
print(f"  6. Tolerance Accuracy (Sai số <= 2M): {tol_acc:.2f} %")
print("="*65)
# --- CELL 9 ---plt.figure(figsize=(15, 8))

# Đồ thị 1: So sánh Actual vs Predicted trên tập Test
plt.subplot(2, 1, 1)
plt.plot(y_true_mbps, label="Băng thông thực tế (Ground Truth)", color="#0284c7", lw=2)
plt.plot(y_pred_mbps, label="GRU Dự báo trước T+5s (Forecast)", color="#9333ea", lw=2, linestyle="--")
plt.title(f"So sánh Băng thông thực tế vs. Mô hình GRU dự báo trước T+{HORIZON}s", fontsize=13, fontweight="bold")
plt.xlabel("Mốc thời gian kiểm thử (giây)")
plt.ylabel("Băng thông (Mbps)")
plt.grid(True, linestyle=":", alpha=0.6)
plt.legend(fontsize=11)

# Đồ thị 2: Biểu đồ sai số tức thời (Residuals = Actual - Predicted)
residuals = y_true_mbps - y_pred_mbps
plt.subplot(2, 1, 2)
plt.plot(residuals, color="#f43f5e", lw=1.2, label="Độ lệch sai số (Residuals = Actual - Predicted)")
plt.axhline(0, color="black", lw=1, linestyle="-")
plt.axhline(2.0, color="orange", lw=1, linestyle=":", label="Ngưỡng sai số cho phép (+/- 2.0 Mbps)")
plt.axhline(-2.0, color="orange", lw=1, linestyle=":")
plt.title("Độ lệch sai số tức thời trên từng chu kỳ đo đạc", fontsize=12, fontweight="bold")
plt.xlabel("Mốc thời gian kiểm thử (giây)")
plt.ylabel("Độ lệch (Mbps)")
plt.grid(True, linestyle=":", alpha=0.6)
plt.legend(fontsize=10)

plt.tight_layout()
# plt.show()
# --- CELL 10 ---os.makedirs(os.path.dirname(CHECKPOINT_SAVE_PATH), exist_ok=True)
os.makedirs(os.path.dirname(SCALER_SAVE_PATH), exist_ok=True)

# 1. Lưu trọng số mô hình PyTorch
torch.save(model.state_dict(), CHECKPOINT_SAVE_PATH)

# 2. Lưu tham số Min-Max Scaler để Backend giải mã chuẩn xác
scaler_params = {
    "min_val": min_val,
    "max_val": max_val,
    "lookback": LOOKBACK,
    "horizon": HORIZON,
    "rmse": float(rmse),
    "mae": float(mae),
    "model_type": "GRUForecaster"
}

with open(SCALER_SAVE_PATH, "w", encoding="utf-8") as f:
    json.dump(scaler_params, f, indent=2)

print("="*65)
print("🎉 XUẤT CHECKPOINT THÀNH CÔNG CHO HỆ THỐNG SDN!")
print(f"  • File Checkpoint Model:  {os.path.abspath(CHECKPOINT_SAVE_PATH)}")
print(f"  • File Tham Số Scaler:    {os.path.abspath(SCALER_SAVE_PATH)}")
print("="*65)
print("👉 Bây giờ Backend AI (FastAPI / WebSocket) sẽ tự động nhận diện mô hình GRU này!")
