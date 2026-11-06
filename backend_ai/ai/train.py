"""
PBL4: Training & Evaluation Pipeline for SDN AI Models
Huấn luyện 2 mô hình cốt lõi của đề tài từ dữ liệu thực tế:
1. RNN_BLSTM_Model (Mô hình đề xuất chính): Dự báo đa biến 6 lớp QoS đồng thời
2. LSTMForecaster (Mô hình cơ sở so sánh): Dự báo tổng băng thông
Lưu checkpoint vào `data/checkpoints/` cùng tham số chuẩn hóa (scaler_params.json).
"""

import os
import sys
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
import json
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, TensorDataset
import numpy as np
import pandas as pd

from backend_ai.ai.model import LSTMForecaster
from backend_ai.ai.model_rnn_blstm import RNN_BLSTM_Model


def create_sequences(data: np.ndarray, seq_len: int = 10):
    """
    Tạo các cửa sổ trượt (sliding window) cho dữ liệu chuỗi thời gian.
    X: (N, seq_len, num_features)
    y: (N, num_features)
    """
    xs, ys = [], []
    for i in range(len(data) - seq_len):
        x = data[i:i + seq_len]
        y = data[i + seq_len]
        xs.append(x)
        ys.append(y)
    return np.array(xs), np.array(ys)


def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray):
    """Tính toán MAE, RMSE, MAPE."""
    mae = np.mean(np.abs(y_true - y_pred))
    rmse = np.sqrt(np.mean((y_true - y_pred) ** 2))
    mape = np.mean(np.abs((y_true - y_pred) / np.maximum(y_true, 0.005))) * 100.0
    return round(float(mae), 4), round(float(rmse), 4), round(float(mape), 2)


def train_models(csv_path: str = "data/processed/traffic_dataset.csv",
                 checkpoint_dir: str = "data/checkpoints",
                 seq_len: int = 10,
                 epochs: int = 25,
                 batch_size: int = 32,
                 learning_rate: float = 0.001):
    """
    Pipeline huấn luyện hoàn chỉnh trên dữ liệu thật.
    """
    print("=" * 80)
    print("[AI Train] KHỞI ĐỘNG PIPELINE HUẤN LUYỆN MÔ HÌNH DỰ BÁO LƯU LƯỢNG MẠNG")
    print("=" * 80)

    if not os.path.exists(csv_path):
        print(f"[AI Train Error] Không tìm thấy file dữ liệu tại '{csv_path}'!")
        print("Tự động kích hoạt script sinh dữ liệu thực tế...")
        from data.generate_dataset import generate_realistic_network_data
        generate_realistic_network_data()

    os.makedirs(checkpoint_dir, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[*] Thiết bị huấn luyện: {device} ({torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'})")

    # 1. Đọc dữ liệu
    df = pd.read_csv(csv_path)
    feature_cols = ['qos1', 'qos2', 'qos3', 'qos4', 'qos5', 'qos6']
    raw_qos_data = df[feature_cols].values.astype(np.float32)
    raw_total_data = df[['total_bandwidth']].values.astype(np.float32)

    num_samples = len(raw_qos_data)
    print(f"[*] Tổng số mẫu dữ liệu: {num_samples} bước thời gian.")

    # 2. Chuẩn hóa dữ liệu (Min-Max Scaling [0, 1])
    qos_min = raw_qos_data.min(axis=0)
    qos_max = raw_qos_data.max(axis=0)
    qos_scaled = (raw_qos_data - qos_min) / (qos_max - qos_min + 1e-8)

    total_min = raw_total_data.min(axis=0)
    total_max = raw_total_data.max(axis=0)
    total_scaled = (raw_total_data - total_min) / (total_max - total_min + 1e-8)

    # Lưu tham số chuẩn hóa để Predictor dùng khi suy luận
    scaler_params = {
        "qos_min": qos_min.tolist(),
        "qos_max": qos_max.tolist(),
        "total_min": total_min.tolist(),
        "total_max": total_max.tolist(),
        "feature_names": feature_cols,
        "seq_len": seq_len
    }

    effective_seq_len = seq_len
    if num_samples <= 15:
        effective_seq_len = max(2, num_samples // 4)
    elif num_samples <= 35:
        effective_seq_len = max(3, num_samples // 4)
    scaler_params["seq_len"] = effective_seq_len

    scaler_file = os.path.join(checkpoint_dir, "scaler_params.json")
    with open(scaler_file, "w") as f:
        json.dump(scaler_params, f, indent=2)
    print(f"[+] Đã lưu tham số chuẩn hóa: {scaler_file} (seq_len={effective_seq_len})")

    # 3. Tạo chuỗi thời gian (Sliding Window)
    X_qos, y_qos = create_sequences(qos_scaled, seq_len=effective_seq_len)
    X_tot, y_tot = create_sequences(total_scaled, seq_len=effective_seq_len)

    # Chia tập Train (80%) và Test (20%)
    split_idx = max(1, int(len(X_qos) * 0.8))
    if split_idx >= len(X_qos):
        split_idx = max(1, len(X_qos) - 1)

    X_train_qos = torch.tensor(X_qos[:split_idx], dtype=torch.float32).to(device)
    y_train_qos = torch.tensor(y_qos[:split_idx], dtype=torch.float32).to(device)
    X_test_qos = torch.tensor(X_qos[split_idx:], dtype=torch.float32).to(device)
    y_test_qos = torch.tensor(y_qos[split_idx:], dtype=torch.float32).to(device)

    X_train_tot = torch.tensor(X_tot[:split_idx], dtype=torch.float32).to(device)
    y_train_tot = torch.tensor(y_tot[:split_idx], dtype=torch.float32).to(device)
    X_test_tot = torch.tensor(X_tot[split_idx:], dtype=torch.float32).to(device)
    y_test_tot = torch.tensor(y_tot[split_idx:], dtype=torch.float32).to(device)

    actual_batch_size = min(batch_size, max(1, len(X_train_qos)))
    train_loader_qos = DataLoader(TensorDataset(X_train_qos, y_train_qos), batch_size=actual_batch_size, shuffle=True)
    train_loader_tot = DataLoader(TensorDataset(X_train_tot, y_train_tot), batch_size=actual_batch_size, shuffle=True)

    criterion = nn.MSELoss()

    # =========================================================================
    # A. Huấn luyện Mô hình Đề xuất: RNN_BLSTM_Model (6 QoS classes)
    # =========================================================================
    print("\n" + "-" * 70)
    print(">>> 1. HUẤN LUYỆN MÔ HÌNH CHÍNH: RNN-BLSTM (Dự đoán 6 lớp QoS)")
    print("-" * 70)

    model_blstm = RNN_BLSTM_Model(input_size=6, hidden_size=64, num_layers=2).to(device)
    optimizer_blstm = optim.Adam(model_blstm.parameters(), lr=learning_rate)

    for epoch in range(1, epochs + 1):
        model_blstm.train()
        total_loss = 0.0
        for batch_x, batch_y in train_loader_qos:
            optimizer_blstm.zero_grad()
            outputs = model_blstm(batch_x)
            loss = criterion(outputs, batch_y)
            loss.backward()
            optimizer_blstm.step()
            total_loss += loss.item() * len(batch_x)

        train_loss = total_loss / len(X_train_qos)

        if epoch % 5 == 0 or epoch == epochs:
            model_blstm.eval()
            with torch.no_grad():
                val_outputs = model_blstm(X_test_qos)
                val_loss = criterion(val_outputs, y_test_qos).item()
            print(f"Epoch [{epoch:02d}/{epochs:02d}] - Train MSE: {train_loss:.6f} | Val MSE: {val_loss:.6f}")

    # Đánh giá trên tập test (quy đổi ngược về đơn vị Mbps gốc)
    model_blstm.eval()
    with torch.no_grad():
        preds_qos_norm = model_blstm(X_test_qos).cpu().numpy()
        actual_qos_norm = y_test_qos.cpu().numpy()

    preds_qos = preds_qos_norm * (qos_max - qos_min) + qos_min
    actual_qos = actual_qos_norm * (qos_max - qos_min) + qos_min

    mae_blstm, rmse_blstm, mape_blstm = calculate_metrics(actual_qos, preds_qos)
    print(f"\n[Kết quả Test - RNN-BLSTM]: MAE = {mae_blstm:.2f} Mbps | RMSE = {rmse_blstm:.2f} Mbps | MAPE = {mape_blstm:.2f}%")

    blstm_save_path = os.path.join(checkpoint_dir, "rnn_blstm.pt")
    torch.save(model_blstm.state_dict(), blstm_save_path)
    print(f"[+] Đã lưu checkpoint RNN-BLSTM: {blstm_save_path}")

    # =========================================================================
    # B. Huấn luyện Mô hình Cơ sở: LSTMForecaster (Tổng băng thông)
    # =========================================================================
    print("\n" + "-" * 70)
    print(">>> 2. HUẤN LUYỆN MÔ HÌNH CƠ SỞ: LSTM Forecaster (Dự đoán tổng băng thông)")
    print("-" * 70)

    model_lstm = LSTMForecaster(input_size=1, hidden_size=64, num_layers=2).to(device)
    optimizer_lstm = optim.Adam(model_lstm.parameters(), lr=learning_rate)

    for epoch in range(1, epochs + 1):
        model_lstm.train()
        total_loss = 0.0
        for batch_x, batch_y in train_loader_tot:
            optimizer_lstm.zero_grad()
            outputs = model_lstm(batch_x)
            loss = criterion(outputs, batch_y)
            loss.backward()
            optimizer_lstm.step()
            total_loss += loss.item() * len(batch_x)

        train_loss = total_loss / len(X_train_tot)

        if epoch % 5 == 0 or epoch == epochs:
            model_lstm.eval()
            with torch.no_grad():
                val_outputs = model_lstm(X_test_tot)
                val_loss = criterion(val_outputs, y_test_tot).item()
            print(f"Epoch [{epoch:02d}/{epochs:02d}] - Train MSE: {train_loss:.6f} | Val MSE: {val_loss:.6f}")

    model_lstm.eval()
    with torch.no_grad():
        preds_tot_norm = model_lstm(X_test_tot).cpu().numpy()
        actual_tot_norm = y_test_tot.cpu().numpy()

    preds_tot = preds_tot_norm * (total_max - total_min) + total_min
    actual_tot = actual_tot_norm * (total_max - total_min) + total_min

    mae_lstm, rmse_lstm, mape_lstm = calculate_metrics(actual_tot, preds_tot)
    print(f"\n[Kết quả Test - LSTM Forecaster]: MAE = {mae_lstm:.2f} Mbps | RMSE = {rmse_lstm:.2f} Mbps | MAPE = {mape_lstm:.2f}%")

    lstm_save_path = os.path.join(checkpoint_dir, "lstm_model.pt")
    torch.save(model_lstm.state_dict(), lstm_save_path)
    print(f"[+] Đã lưu checkpoint LSTM: {lstm_save_path}")

    print("\n" + "=" * 80)
    print("[AI Train] HOÀN TẤT QUY TRÌNH HUẤN LUYỆN THÀNH CÔNG!")
    print(f"- RNN-BLSTM (6 lớp QoS): {blstm_save_path} (MAE: {mae_blstm:.2f} Mbps, MAPE: {mape_blstm:.2f}%)")
    print(f"- LSTM (Tổng băng thông): {lstm_save_path} (MAE: {mae_lstm:.2f} Mbps, MAPE: {mape_lstm:.2f}%)")
    print(f"- Scaler Params: {scaler_file}")
    print("=" * 80)
    return True


if __name__ == "__main__":
    train_models()
