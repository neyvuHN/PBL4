"""
Finetune GRUForecaster từ checkpoint pretrained (`gru_model.pt`) trên 7 kịch bản Mininet
(học 10s quá khứ = 20 bước -> dự đoán 5s tương lai = 10 bước, nhịp 0.5s) và đối chiếu
song song Pretrained vs Finetuned trên tập Validation + 2 file Test độc lập (`mininet_case0.csv`, `mininet_eval.csv`).
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, precision_recall_fscore_support, r2_score

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend_ai.ai.predictor import TrafficPredictor
from backend_ai.ai.train import train_model
from backend_ai.decision.policy import policy_engine
from scripts.prepare_mininet_finetune_data import resample_mininet_csv

TRAIN_INST_IDS = ["s1_seed101", "s2_seed102", "s3_seed103", "s5_seed105", "s5_seed205"]
VAL_INST_IDS = ["s2_seed202", "s3_seed203"]


def _evaluate_horizon_on_series(
    series_list: List[np.ndarray],
    pretrained: TrafficPredictor,
    finetuned: TrafficPredictor,
    lookback: int = 20,
    horizon_steps: int = 10,
    surge_threshold: float = 40.0,
) -> List[Dict[str, object]]:
    """Đánh giá công bằng các mô hình trên cùng tập mục tiêu t + horizon_steps (5s)."""
    trues: List[float] = []
    naive_preds: List[float] = []
    ma5_preds: List[float] = []
    pre_preds: List[float] = []
    ft_preds: List[float] = []

    for bw in series_list:
        if len(bw) < lookback + horizon_steps:
            continue
        for t_idx in range(lookback - 1, len(bw) - horizon_steps):
            win_20 = bw[t_idx - lookback + 1 : t_idx + 1].tolist()
            win_pre = win_20[-pretrained.lookback :]
            trues.append(float(bw[t_idx + horizon_steps]))
            naive_preds.append(float(win_20[-1]))
            ma5_preds.append(float(np.mean(win_20[-5:])))
            pre_preds.append(float(pretrained.predict(win_pre)))
            ft_preds.append(float(finetuned.predict(win_20)))

    y_true = np.asarray(trues, dtype=np.float64)
    y_true_surge = y_true >= surge_threshold
    rows: List[Dict[str, object]] = []
    for name, pred_list in (
        ("Naive (t)", naive_preds),
        ("MA-5 (2.5s)", ma5_preds),
        (f"Pretrained GRU (lb={pretrained.lookback})", pre_preds),
        (f"Finetuned GRU (lb={finetuned.lookback})", ft_preds),
    ):
        y_pred = np.asarray(pred_list, dtype=np.float64)
        rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
        mae = float(mean_absolute_error(y_true, y_pred))
        r2 = float(r2_score(y_true, y_pred)) if np.std(y_true) > 1e-6 else 0.0
        prec, rec, f1, _ = precision_recall_fscore_support(
            y_true_surge, y_pred >= surge_threshold, average="binary", zero_division=0
        )
        rows.append(
            {
                "model": name,
                "samples": len(y_true),
                "rmse": round(rmse, 3),
                "mae": round(mae, 3),
                "r2": round(r2, 4),
                "surge_p": round(float(prec), 3),
                "surge_r": round(float(rec), 3),
                "surge_f1": round(float(f1), 3),
            }
        )
    return rows


def _print_eval_table(title: str, rows: List[Dict[str, object]], horizon_label: str) -> None:
    print(f"\n=== {title} (N={rows[0]['samples'] if rows else 0} | dự báo {horizon_label}) ===")
    print(f"{'Model':<28} | {'RMSE':>7} | {'MAE':>7} | {'R2':>7} | {'P':>5} | {'R':>5} | {'F1':>5}")
    print("-" * 79)
    for r in rows:
        print(
            f"{r['model']:<28} | {r['rmse']:>7.3f} | {r['mae']:>7.3f} | {r['r2']:>7.4f} | "
            f"{r['surge_p']:>5.3f} | {r['surge_r']:>5.3f} | {r['surge_f1']:>5.3f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Finetune GRU on 7 Mininet scenario logs")
    parser.add_argument("--data-path", default="data/processed/mininet_finetune_segments.csv")
    parser.add_argument("--pretrained-path", default="data/checkpoints/gru_model.pt")
    parser.add_argument("--save-path", default="data/checkpoints/gru_model_finetuned.pt")
    parser.add_argument("--lookback", type=int, default=20)
    parser.add_argument("--horizon-steps", type=int, default=6)
    parser.add_argument("--horizon-seconds", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--surge-threshold",
        type=float,
        default=None,
        help="Ngưỡng cảnh báo nghẽn (Mbps); mặc định nạp động từ policy_engine.surge_threshold_mbps",
    )
    args = parser.parse_args()

    surge_threshold = (
        float(args.surge_threshold)
        if args.surge_threshold is not None
        else float(policy_engine.surge_threshold_mbps)
    )

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    data_path = ROOT / args.data_path
    pretrained_path = ROOT / args.pretrained_path
    save_path = ROOT / args.save_path

    ckpt = train_model(
        data_path=str(data_path),
        target_col="bandwidth_mbps",
        save_path=str(save_path),
        pretrained_path=str(pretrained_path),
        feature_mode="bw_delta",
        scale_mode="window_max",
        min_window_scale=0.05,
        loss_fn="smooth_l1",
        residual=True,
        scheduler="cosine",
        min_lr=1e-5,
        lookback=args.lookback,
        horizon_steps=args.horizon_steps,
        horizon_seconds=args.horizon_seconds,
        stride=1,
        hidden_size=64,
        num_layers=2,
        dropout=0.1,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        train_inst_ids=TRAIN_INST_IDS,
        val_inst_ids=VAL_INST_IDS,
        device="auto",
        seed=args.seed,
    )

    print(
        f"\n[Finetune Done] train_samples={ckpt['metrics']['train_samples']} | "
        f"val_samples={ckpt['metrics']['val_samples']} | "
        f"best_val_rmse={ckpt['metrics']['val_rmse']:.4f} Mbps | "
        f"saved={save_path}"
    )

    pretrained = TrafficPredictor(checkpoint_path=str(pretrained_path))
    finetuned = TrafficPredictor(checkpoint_path=str(save_path))

    # 1. Validation holdout (s2_seed202, s3_seed203)
    import pandas as pd

    seg_df = pd.read_csv(data_path)
    val_series = [
        seg_df[seg_df["inst_id"] == iid].sort_values("id_time")["bandwidth_mbps"].to_numpy(dtype=np.float32)
        for iid in VAL_INST_IDS
    ]
    horizon_label = f"t + {args.horizon_steps * 0.5:.1f}s (step={args.horizon_steps})"
    _print_eval_table(
        f"Validation Holdout (s2_seed202 + s3_seed203) | surge>={surge_threshold} Mbps",
        _evaluate_horizon_on_series(
            val_series,
            pretrained,
            finetuned,
            lookback=args.lookback,
            horizon_steps=args.horizon_steps,
            surge_threshold=surge_threshold,
        ),
        horizon_label=horizon_label,
    )

    # 2. Independent Test files (resampled 0.5s cleanly, never seen in finetune)
    for test_name, rel_csv in (
        ("Independent Test: mininet_case0.csv", "data/processed/mininet_case0.csv"),
        ("Independent Test: mininet_eval.csv", "data/processed/mininet_eval.csv"),
    ):
        res_df, _ = resample_mininet_csv(ROOT / rel_csv, inst_id=test_name)
        series_parts = [
            g.sort_values("id_time")["bandwidth_mbps"].to_numpy(dtype=np.float32)
            for _, g in res_df.groupby("segment_id")
        ]
        _print_eval_table(
            f"{test_name} | surge>={surge_threshold} Mbps",
            _evaluate_horizon_on_series(
                series_parts,
                pretrained,
                finetuned,
                lookback=args.lookback,
                horizon_steps=args.horizon_steps,
                surge_threshold=surge_threshold,
            ),
            horizon_label=horizon_label,
        )


if __name__ == "__main__":
    main()
