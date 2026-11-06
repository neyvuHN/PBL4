"""
AI Inference Predictor Module (Pure Real-Data Mode)
Nạp mô hình đã huấn luyện từ checkpoint (`data/checkpoints/`) và chạy dự báo real-time:
1. Dự báo tổng băng thông (cho Flow Manager / SDN Controller)
2. Dự báo chi tiết 6 lớp QoS đồng thời bằng RNN-BLSTM từ các bản ghi DPI thực tế trong SQLite.
Không sử dụng bất kỳ dữ liệu mock/hardcoded nào.
"""

import os
import json
import sqlite3
import torch
import numpy as np
from typing import List, Dict, Any, Optional

from backend_ai.ai.model import LSTMForecaster
from backend_ai.ai.model_rnn_blstm import RNN_BLSTM_Model


class TrafficPredictor:
    """Class quản lý dự đoán lưu lượng mạng thời gian thực trên dữ liệu thật."""

    def __init__(self,
                 blstm_checkpoint: str = "data/checkpoints/rnn_blstm.pt",
                 lstm_checkpoint: str = "data/checkpoints/lstm_model.pt",
                 scaler_file: str = "data/checkpoints/scaler_params.json",
                 db_path: str = "data/qos_metrics.db"):
        self.blstm_checkpoint = blstm_checkpoint
        self.lstm_checkpoint = lstm_checkpoint
        self.scaler_file = scaler_file
        self.db_path = db_path

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        # Khởi tạo mô hình
        self.model_blstm = RNN_BLSTM_Model(input_size=6, hidden_size=64, num_layers=2).to(self.device)
        self.model_lstm = LSTMForecaster(input_size=1, hidden_size=64, num_layers=2).to(self.device)

        self.model_blstm.eval()
        self.model_lstm.eval()

        self.has_blstm_weights = False
        self.has_lstm_weights = False
        self.scaler = None

        self._load_scaler()
        self._load_weights()

    def _load_scaler(self):
        """Nạp tham số Min-Max Scaler nếu có."""
        if os.path.exists(self.scaler_file):
            try:
                with open(self.scaler_file, "r") as f:
                    self.scaler = json.load(f)
                print(f"[AI Predictor] Đã nạp scaler chuẩn hóa từ {self.scaler_file}")
            except Exception as e:
                print(f"[AI Predictor] Lỗi khi nạp scaler: {e}")

    def _load_weights(self):
        """Nạp trọng số từ checkpoint."""
        if os.path.exists(self.blstm_checkpoint):
            try:
                state_dict = torch.load(self.blstm_checkpoint, map_location=self.device, weights_only=True)
                self.model_blstm.load_state_dict(state_dict)
                self.has_blstm_weights = True
                print(f"[AI Predictor] Đã nạp thành công RNN-BLSTM từ {self.blstm_checkpoint}")
            except Exception as e:
                print(f"[AI Predictor] Lỗi khi nạp RNN-BLSTM: {e}")
        else:
            print(f"[AI Predictor] Chưa có checkpoint {self.blstm_checkpoint}.")

        if os.path.exists(self.lstm_checkpoint):
            try:
                state_dict = torch.load(self.lstm_checkpoint, map_location=self.device, weights_only=True)
                self.model_lstm.load_state_dict(state_dict)
                self.has_lstm_weights = True
                print(f"[AI Predictor] Đã nạp thành công LSTM từ {self.lstm_checkpoint}")
            except Exception as e:
                print(f"[AI Predictor] Lỗi khi nạp LSTM: {e}")
        else:
            print(f"[AI Predictor] Chưa có checkpoint {self.lstm_checkpoint}.")

    def get_real_qos_from_db(self, window: int = 10, interval_sec: float = 10.0) -> Optional[np.ndarray]:
        """
        Đọc trực tiếp 'window' bản ghi mới nhất từ SQLite do DPI Engine ghi nhận.
        Quy đổi byte count sang Mbps thực tế.
        """
        if not os.path.exists(self.db_path):
            return None

        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            query = f"""
            SELECT qos1, qos2, qos3, qos4, qos5, qos6 
            FROM qos_metrics 
            ORDER BY timestamp DESC 
            LIMIT {window}
            """
            c.execute(query)
            rows = c.fetchall()
            conn.close()

            if not rows or len(rows) == 0:
                return None

            # Đảo lại thứ tự thời gian tăng dần
            rows.reverse()

            # Quy đổi từ byte count trong 10s sang Mbps
            # Mbps = (bytes * 8) / (interval_sec * 1,000,000)
            factor = 8.0 / (interval_sec * 1_000_000.0)
            data_mbps = np.array(rows, dtype=np.float32) * factor
            return data_mbps
        except Exception as e:
            print(f"[AI Predictor] Không thể đọc SQLite '{self.db_path}': {e}")
            return None

    def predict(self, recent_sequence: List[float]) -> float:
        """
        Dự báo tổng băng thông (Mbps) cho bước thời gian tiếp theo (T + 1).
        Dựa trên chuỗi băng thông thật thu thập từ OpenFlow Switch.
        """
        if not recent_sequence or all(x == 0 for x in recent_sequence):
            return 0.0

        if self.has_lstm_weights and len(recent_sequence) >= 3:
            try:
                seq = np.array(recent_sequence[-10:], dtype=np.float32)
                # Đệm nếu chưa đủ 10 bước
                if len(seq) < 10:
                    pad = np.repeat(seq[0], 10 - len(seq))
                    seq = np.concatenate([pad, seq])

                if self.scaler and "total_min" in self.scaler:
                    t_min = float(self.scaler["total_min"][0])
                    t_max = float(self.scaler["total_max"][0])
                    seq_scaled = (seq - t_min) / (t_max - t_min + 1e-8)
                else:
                    seq_scaled = seq / 100.0

                tensor_in = torch.tensor(seq_scaled, dtype=torch.float32).unsqueeze(0).unsqueeze(-1).to(self.device)
                with torch.no_grad():
                    pred_norm = self.model_lstm(tensor_in).item()

                if self.scaler and "total_min" in self.scaler:
                    pred = pred_norm * (t_max - t_min) + t_min
                else:
                    pred = pred_norm * 100.0

                return max(0.0, round(float(pred), 2))
            except Exception:
                pass

        # Nếu mô hình gặp lỗi tính toán, trả về giá trị thực tế gần nhất
        return round(float(recent_sequence[-1]), 2)

    def predict_qos_classes(self, recent_matrix: Optional[List[List[float]]] = None) -> Dict[str, Any]:
        """
        Dự báo chi tiết nhu cầu băng thông của 6 lớp QoS (Mbps).
        Tự động lấy dữ liệu thực tế từ SQLite data/qos_metrics.db nếu recent_matrix=None.
        """
        # 1. Lấy dữ liệu thật
        if recent_matrix is not None:
            arr = np.array(recent_matrix, dtype=np.float32)
            source_info = "Provided Telemetry Stream"
        else:
            real_db_data = self.get_real_qos_from_db(window=10)
            if real_db_data is not None:
                arr = real_db_data
                source_info = f"DPI Engine SQLite Database ({self.db_path})"
            else:
                return {
                    "status": "waiting_for_dpi_data",
                    "message": "Chưa có dữ liệu bắt gói tin từ DPI Engine trong SQLite database. Băng thông hiện tại = 0.",
                    "qos1": 0.0, "qos2": 0.0, "qos3": 0.0, "qos4": 0.0, "qos5": 0.0, "qos6": 0.0,
                    "total_demand": 0.0,
                    "model_used": "None"
                }

        # 2. Suy luận bằng RNN-BLSTM
        if self.has_blstm_weights:
            try:
                # Đệm nếu thiếu bước
                if len(arr) < 10:
                    pad = np.repeat(arr[0:1], 10 - len(arr), axis=0)
                    arr = np.concatenate([pad, arr], axis=0)
                else:
                    arr = arr[-10:]

                # Chuẩn hóa
                if self.scaler and "qos_min" in self.scaler:
                    q_min = np.array(self.scaler["qos_min"], dtype=np.float32)
                    q_max = np.array(self.scaler["qos_max"], dtype=np.float32)
                    arr_scaled = (arr - q_min) / (q_max - q_min + 1e-8)
                else:
                    arr_scaled = arr / 100.0

                tensor_in = torch.tensor(arr_scaled, dtype=torch.float32).unsqueeze(0).to(self.device)
                with torch.no_grad():
                    out_norm = self.model_blstm(tensor_in).cpu().numpy()[0]

                if self.scaler and "qos_min" in self.scaler:
                    preds = out_norm * (q_max - q_min) + q_min
                else:
                    preds = out_norm * 100.0

                preds = [max(0.0, round(float(p), 2)) for p in preds]
                return {
                    "status": "active",
                    "source": source_info,
                    "qos1": preds[0],
                    "qos2": preds[1],
                    "qos3": preds[2],
                    "qos4": preds[3],
                    "qos5": preds[4],
                    "qos6": preds[5],
                    "total_demand": round(sum(preds), 2),
                    "model_used": "RNN_BLSTM_Model (PyTorch Checkpoint)"
                }
            except Exception as e:
                return {
                    "status": "inference_error",
                    "error": str(e),
                    "qos1": 0.0, "qos2": 0.0, "qos3": 0.0, "qos4": 0.0, "qos5": 0.0, "qos6": 0.0,
                    "total_demand": 0.0
                }

        return {
            "status": "no_model_checkpoint",
            "message": "Chưa tìm thấy checkpoint rnn_blstm.pt.",
            "qos1": 0.0, "qos2": 0.0, "qos3": 0.0, "qos4": 0.0, "qos5": 0.0, "qos6": 0.0,
            "total_demand": 0.0
        }


# Singleton predictor instance
predictor_instance = TrafficPredictor()
