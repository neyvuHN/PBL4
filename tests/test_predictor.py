"""
Unit tests for backend_ai/ai/ (Strict GRU Only - Zero Heuristic Fallback).
Tests GRUForecaster, dual-mode features ('bw_only' & 'bw_delta'), fail-fast validation
on missing/corrupted checkpoints and short sequences, and PredictionService contract.
"""

import os
import tempfile
import time
import unittest

import numpy as np
import pandas as pd
import torch

from backend_ai.ai.features import (
    FEATURE_INPUT_SIZES,
    FeatureScaler,
    WindowMaxScaler,
    extract_feature_matrix,
    scaler_from_dict,
)
from backend_ai.ai.model import GRUForecaster
from backend_ai.ai.predictor import TrafficPredictor, PredictionService
from backend_ai.ai.train import load_bandwidth_series, train_model
from backend_ai.schemas import PredictionResponse


class TestPredictionService(unittest.TestCase):
    """Kiểm thử toàn diện PredictionService với mô hình GRU thuần túy (Zero Fallback)."""

    def test_01_missing_checkpoint_fails_fast(self):
        """Khởi tạo TrafficPredictor khi thiếu checkpoint phải ném FileNotFoundError (không fallback)."""
        with self.assertRaises(FileNotFoundError):
            TrafficPredictor(checkpoint_path="non_existent_model.pt")

    def test_02_corrupted_or_non_gru_checkpoint_fails_fast(self):
        """Khi checkpoint bị lỗi định dạng hoặc không phải GRU, phải ném ValueError (không fallback)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_ckpt = os.path.join(tmpdir, "bad_gru.pt")
            torch.save({"model_type": "NOT_GRU"}, bad_ckpt)
            with self.assertRaises(ValueError):
                TrafficPredictor(checkpoint_path=bad_ckpt)

    def test_03_alias_consistency(self):
        """Xác thực PredictionService là alias của TrafficPredictor."""
        self.assertIs(PredictionService, TrafficPredictor)

    def test_04_gru_model_and_dual_features_shapes(self):
        """Kiểm thử kiến trúc GRUForecaster và trích xuất feature cho cả 2 chế độ."""
        seq = [10.0, 12.5, 15.0, 18.0, 22.0]
        for mode, expected_in in FEATURE_INPUT_SIZES.items():
            mat = extract_feature_matrix(seq, mode)
            self.assertEqual(mat.shape, (len(seq), expected_in))
            if mode == "bw_delta":
                self.assertAlmostEqual(float(mat[0, 1]), 0.0)
                self.assertAlmostEqual(float(mat[1, 1]), 2.5)

            model = GRUForecaster(input_size=expected_in, hidden_size=16, num_layers=2, dropout=0.1)
            batch_tensor = torch.from_numpy(mat).unsqueeze(0)
            out = model(batch_tensor)
            self.assertEqual(tuple(out.shape), (1, 1))

    def test_05_train_fail_fast_without_dataset(self):
        """Principle VIII: train.py phải fail-fast khi thiếu file dataset hoặc sai tên cột."""
        with self.assertRaises(FileNotFoundError):
            load_bandwidth_series("non_existent_dataset.csv")

        with tempfile.TemporaryDirectory() as tmpdir:
            bad_csv = os.path.join(tmpdir, "bad.csv")
            pd.DataFrame({"wrong_col": [1.0, 2.0, 3.0]}).to_csv(bad_csv, index=False)
            with self.assertRaises(KeyError):
                load_bandwidth_series(bad_csv, target_col="bandwidth_mbps")

    def test_06_end_to_end_gru_strict_both_modes_and_fail_fast_inputs(self):
        """Kiểm thử luồng train -> checkpoint -> TrafficPredictor cho cả 'bw_only' và 'bw_delta' (zero fallback)."""
        t = np.linspace(0, 12 * np.pi, 160)
        bw_series = 25.0 + 15.0 * np.sin(t) + 0.05 * np.arange(len(t))

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "traffic.csv")
            pd.DataFrame({"bandwidth_mbps": bw_series}).to_csv(csv_path, index=False)

            for mode in ("bw_only", "bw_delta"):
                ckpt_path = os.path.join(tmpdir, f"gru_{mode}.pt")
                ckpt = train_model(
                    data_path=csv_path,
                    save_path=ckpt_path,
                    feature_mode=mode,
                    lookback=6,
                    horizon_steps=2,
                    horizon_seconds=5,
                    hidden_size=16,
                    num_layers=1,
                    epochs=3,
                    batch_size=16,
                    seed=42,
                )
                self.assertEqual(ckpt["model_type"], "GRU")
                self.assertEqual(ckpt["data_config"]["feature_mode"], mode)

                predictor = TrafficPredictor(checkpoint_path=ckpt_path)
                self.assertTrue(predictor.has_checkpoint)
                self.assertEqual(predictor.feature_mode, mode)
                self.assertEqual(predictor.lookback, 6)

                # Chuỗi rỗng hoặc ngắn hơn lookback phải ném ValueError (không fallback Heuristic)
                with self.assertRaises(ValueError):
                    predictor.predict([])
                with self.assertRaises(ValueError):
                    predictor.predict([20.0, 22.0, 24.0])

                # Chuỗi đủ lookback -> suy luận GRU và khớp PredictionResponse contract
                now_before = time.time()
                full_detail = predictor.predict_detailed(
                    [20.0, 22.0, 25.0, 28.0, 30.0, 32.0],
                    surge_threshold_mbps=0.1,
                )
                now_after = time.time()

                self.assertEqual(full_detail["model_type"], "GRU")
                self.assertEqual(full_detail["feature_mode"], mode)
                self.assertTrue(full_detail["has_ai_checkpoint"])
                self.assertEqual(full_detail["current_bandwidth"], 32.0)
                self.assertEqual(full_detail["horizon_seconds"], 5)
                self.assertTrue(now_before <= full_detail["timestamp"] <= now_after)
                self.assertIsInstance(full_detail["predicted_bandwidth"], float)
                self.assertGreaterEqual(full_detail["predicted_bandwidth"], 0.0)

                resp = PredictionResponse(
                    current_bandwidth=full_detail["current_bandwidth"],
                    predicted_bandwidth=full_detail["predicted_bandwidth"],
                    confidence_score=full_detail["confidence_score"],
                    surge_risk=full_detail["surge_risk"],
                    horizon_seconds=full_detail["horizon_seconds"],
                )
                self.assertEqual(resp.current_bandwidth, 32.0)

    def test_07_scaler_validation(self):
        """Kiểm thử FeatureScaler khớp kích thước feature và khôi phục từ dict."""
        scaler = FeatureScaler.fit(
            np.array([[[10.0, 0.0], [12.0, 2.0]], [[14.0, 2.0], [16.0, 2.0]]], dtype=np.float32),
            np.array([[18.0], [20.0]], dtype=np.float32),
        )
        restored = FeatureScaler.from_dict(scaler.to_dict())
        sample = extract_feature_matrix([10.0, 12.0], "bw_delta")
        scaled = restored.transform_features(sample)
        self.assertEqual(scaled.shape, (2, 2))

    def test_08_window_max_scaler_and_factory(self):
        """Kiểm thử WindowMaxScaler: lọc scale < min_window_scale, chuẩn hóa/khôi phục và scaler_from_dict."""
        scaler = WindowMaxScaler(min_window_scale=0.05)
        x = np.array(
            [
                [[0.01, 0.0], [0.02, 0.01]],  # max=0.02 < 0.05 -> bị lọc
                [[10.0, 0.0], [20.0, 10.0]],  # max=20.0 >= 0.05 -> giữ lại
            ],
            dtype=np.float32,
        )
        y = np.array([[0.03], [25.0]], dtype=np.float32)

        x_valid, y_valid, scales = scaler.filter_valid_windows(x, y)
        self.assertEqual(len(x_valid), 1)
        self.assertAlmostEqual(float(scales[0]), 20.0)

        x_scaled = scaler.transform_features_batch(x_valid, scales)
        y_scaled = scaler.transform_target_batch(y_valid, scales)
        self.assertAlmostEqual(float(x_scaled[0, 0, 0]), 0.5)
        self.assertAlmostEqual(float(x_scaled[0, 1, 0]), 1.0)
        self.assertAlmostEqual(float(x_scaled[0, 1, 1]), 0.5)
        self.assertAlmostEqual(float(y_scaled[0, 0]), 1.25)
        self.assertAlmostEqual(float(scaler.inverse_transform_target(y_scaled[0, 0], float(scales[0]))), 25.0)

        restored = scaler_from_dict(scaler.to_dict())
        self.assertIsInstance(restored, WindowMaxScaler)
        self.assertAlmostEqual(restored.min_window_scale, 0.05)

        with self.assertRaises(ValueError):
            scaler_from_dict({"method": "unknown_method"})

    def test_09_segmented_training_window_max_and_callback(self):
        """Kiểm thử train đa đoạn (inst_id, segment_id, id_time) với window_max, SmoothL1Loss và callback."""
        rows = []
        # Inst 0: hai đoạn tách biệt có gap id_time (0..49 và 60..109)
        for seg_id, t_start in ((0, 0), (1, 60)):
            for step in range(50):
                t = t_start + step
                bw = 30.0 + 10.0 * np.sin(step / 4.0)
                rows.append({"inst_id": "0", "segment_id": seg_id, "id_time": t, "bandwidth_mbps": float(bw)})

        # Inst 1: dải băng thông khác (200..300 Mbps) + một đoạn nhiễu < 0.05 Mbps
        for step in range(110):
            bw = 0.01 if step < 20 else 220.0 + 30.0 * np.cos(step / 5.0)
            rows.append({"inst_id": "1", "segment_id": 0, "id_time": step, "bandwidth_mbps": float(bw)})

        epoch_events = []
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "segments.csv")
            ckpt_path = os.path.join(tmpdir, "gru_seg.pt")
            pd.DataFrame(rows).to_csv(csv_path, index=False)

            ckpt = train_model(
                data_path=csv_path,
                save_path=ckpt_path,
                feature_mode="bw_delta",
                scale_mode="window_max",
                min_window_scale=0.05,
                loss_fn="smooth_l1",
                lookback=5,
                horizon_steps=1,
                hidden_size=16,
                num_layers=1,
                epochs=2,
                batch_size=16,
                device="cpu",
                seed=42,
                progress_callback=epoch_events.append,
            )

            self.assertEqual(len(epoch_events), 2)
            self.assertEqual(ckpt["data_config"]["scale_mode"], "window_max")
            self.assertEqual(ckpt["scaler"]["method"], "window_max")

            predictor = TrafficPredictor(checkpoint_path=ckpt_path)
            self.assertEqual(predictor.scale_mode, "window_max")
            pred_active = predictor.predict([20.0, 22.0, 25.0, 28.0, 30.0])
            self.assertGreater(pred_active, 0.0)
            self.assertEqual(predictor.predict([0.0, 0.0, 0.0, 0.0, 0.0]), 0.0)

    def test_10_residual_gru_forecaster_math(self):
        """Kiểm thử skip-connection residual=True trong GRUForecaster cộng đúng với bước cuối x[:, -1, 0:1]."""
        model = GRUForecaster(input_size=2, hidden_size=8, num_layers=1, dropout=0.0, residual=True)
        with torch.no_grad():
            model.fc.weight.zero_()
            model.fc.bias.zero_()
        x = torch.tensor([[[0.2, 0.0], [0.5, 0.3], [0.8, 0.3]]], dtype=torch.float32)
        out = model(x)
        self.assertEqual(tuple(out.shape), (1, 1))
        self.assertAlmostEqual(float(out.item()), 0.8, places=6)

    def test_11_residual_and_lr_scheduler_training(self):
        """Kiểm thử train với residual=True và LR scheduler ('cosine' / 'plateau') lưu & nạp đúng checkpoint."""
        t = np.linspace(0, 10 * np.pi, 140)
        bw_series = 30.0 + 12.0 * np.sin(t) + 0.1 * np.arange(len(t))

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "traffic.csv")
            pd.DataFrame({"bandwidth_mbps": bw_series}).to_csv(csv_path, index=False)

            for sched in ("cosine", "plateau"):
                ckpt_path = os.path.join(tmpdir, f"gru_{sched}.pt")
                ckpt = train_model(
                    data_path=csv_path,
                    save_path=ckpt_path,
                    feature_mode="bw_delta",
                    scale_mode="window_max",
                    residual=True,
                    scheduler=sched,
                    min_lr=1e-5,
                    lookback=6,
                    horizon_steps=1,
                    hidden_size=16,
                    num_layers=1,
                    epochs=4,
                    batch_size=16,
                    lr=1e-3,
                    device="cpu",
                    seed=42,
                )
                self.assertTrue(ckpt["model_config"]["residual"])
                self.assertEqual(ckpt["data_config"]["scheduler"], sched)
                self.assertIn("lr", ckpt["history"][0])
                if sched == "cosine":
                    self.assertLess(ckpt["history"][-1]["lr"], ckpt["history"][0]["lr"])

                predictor = TrafficPredictor(checkpoint_path=ckpt_path)
                self.assertTrue(predictor.model.residual)
                pred = predictor.predict([25.0, 27.0, 29.0, 31.0, 33.0, 35.0])
                self.assertGreater(pred, 0.0)


if __name__ == "__main__":
    unittest.main()
