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
    extract_feature_matrix,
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

    def test_08_segmented_inst_split_and_finetune_from_pretrained(self):
        """Kiểm thử finetune từ checkpoint pretrained với chia tập theo inst_id (lookback=20, horizon_steps=10)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Tạo checkpoint pretrained với lookback=10, horizon_steps=1
            t_pre = np.linspace(0, 10 * np.pi, 140)
            pre_csv = os.path.join(tmpdir, "pretrain.csv")
            pd.DataFrame({"bandwidth_mbps": 20.0 + 10.0 * np.sin(t_pre)}).to_csv(pre_csv, index=False)
            pre_ckpt = os.path.join(tmpdir, "pretrained.pt")
            train_model(
                data_path=pre_csv,
                save_path=pre_ckpt,
                feature_mode="bw_delta",
                scale_mode="window_max",
                residual=True,
                lookback=10,
                horizon_steps=1,
                horizon_seconds=5,
                hidden_size=16,
                num_layers=2,
                epochs=2,
                batch_size=16,
                seed=42,
            )

            # 2. Tạo segmented CSV mô phỏng các kịch bản Mininet riêng biệt
            rows = []
            for inst_id, scale in (("s1", 20.0), ("s2_a", 30.0), ("s2_b", 35.0)):
                for i in range(60):
                    bw = scale * (0.5 + 0.4 * np.sin(i * 0.2))
                    rows.append({
                        "inst_id": inst_id,
                        "segment_id": 0,
                        "id_time": i,
                        "bandwidth_mbps": float(bw),
                    })
            seg_csv = os.path.join(tmpdir, "segments.csv")
            pd.DataFrame(rows).to_csv(seg_csv, index=False)

            # Overlap hoặc inst_id không tồn tại phải fail-fast
            ft_ckpt = os.path.join(tmpdir, "finetuned.pt")
            with self.assertRaises(ValueError):
                train_model(
                    data_path=seg_csv,
                    save_path=ft_ckpt,
                    pretrained_path=pre_ckpt,
                    train_inst_ids=["s1", "s2_a"],
                    val_inst_ids=["s2_a"],
                    hidden_size=16,
                    num_layers=2,
                    epochs=2,
                    seed=42,
                )
            with self.assertRaises(ValueError):
                train_model(
                    data_path=seg_csv,
                    save_path=ft_ckpt,
                    pretrained_path=pre_ckpt,
                    train_inst_ids=["s1"],
                    val_inst_ids=["missing_inst"],
                    hidden_size=16,
                    num_layers=2,
                    epochs=2,
                    seed=42,
                )

            # Kiến trúc không khớp phải fail-fast
            with self.assertRaises(ValueError):
                train_model(
                    data_path=seg_csv,
                    save_path=ft_ckpt,
                    pretrained_path=pre_ckpt,
                    train_inst_ids=["s1", "s2_a"],
                    val_inst_ids=["s2_b"],
                    hidden_size=32,
                    num_layers=2,
                    epochs=2,
                    seed=42,
                )

            # 3. Finetune hợp lệ 20 -> 10 bước
            ckpt = train_model(
                data_path=seg_csv,
                save_path=ft_ckpt,
                pretrained_path=pre_ckpt,
                feature_mode="bw_delta",
                scale_mode="window_max",
                residual=True,
                lookback=20,
                horizon_steps=10,
                horizon_seconds=5,
                hidden_size=16,
                num_layers=2,
                epochs=2,
                batch_size=16,
                lr=3e-4,
                train_inst_ids=["s1", "s2_a"],
                val_inst_ids=["s2_b"],
                seed=42,
            )
            self.assertEqual(ckpt["data_config"]["lookback"], 20)
            self.assertEqual(ckpt["data_config"]["horizon_steps"], 10)
            self.assertEqual(ckpt["data_config"]["pretrained_path"], pre_ckpt)
            self.assertIsNone(ckpt["metrics"]["test_rmse"])

            predictor = TrafficPredictor(checkpoint_path=ft_ckpt)
            self.assertEqual(predictor.lookback, 20)
            self.assertEqual(predictor.horizon_seconds, 5)
            pred = predictor.predict([15.0 + i * 0.3 for i in range(20)])
            self.assertGreaterEqual(pred, 0.0)


if __name__ == "__main__":
    unittest.main()
