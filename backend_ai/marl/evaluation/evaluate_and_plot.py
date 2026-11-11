"""
MARL Comprehensive Evaluation & Plotting Suite
Cháº¡y Ä‘Ã¡nh giÃ¡ hiá»‡u nÄƒng há»‡ thá»‘ng MARL trÃªn táº­p dá»¯ liá»‡u kiá»ƒm thá»­ (Synthetic + MAWI):
1. TÃ­nh toÃ¡n Accuracy, Precision, Recall, F1-Score cho Agent 1
2. TÃ­nh toÃ¡n vÃ  váº½ Ma tráº­n nháº§m láº«n (Confusion Matrix)
3. Thá»‘ng kÃª phÃ¢n phá»‘i hÃ nh Ä‘á»™ng (A1 - A6) theo 3 cáº¥p Ä‘á»™ ngháº½n (Table 1)
4. MÃ´ phá»ng ká»‹ch báº£n sá»‘c táº£i vÃ  váº½ biá»ƒu Ä‘á»“ so sÃ¡nh QoS (Baseline vs MARL System)
5. Xuáº¥t cÃ¡c biá»ƒu Ä‘á»“ Ä‘á»™ phÃ¢n giáº£i cao phá»¥c vá»¥ bÃ¡o cÃ¡o
"""

import os
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.metrics import classification_report, confusion_matrix

from backend_ai.marl.core.definitions import (
    CongestionClass,
    CongestionLevel,
    AgentAction,
    NetworkPaths
)
from backend_ai.marl.core.classifier_agent import CongestionClassifierAgent
from backend_ai.marl.core.decision_agent import DQNDecisionAgent
from backend_ai.marl.core.reward_engine import reward_engine
from backend_ai.marl.training.dataset_generator import MarlDatasetGenerator
from backend_ai.marl.core.environment import SdnNetworkEnvironment

# Äáº£m báº£o UTF-8 trÃªn Windows console
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Äáº£m báº£o Ä‘Æ°á»ng dáº«n root náº±m trong sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

def run_evaluation_and_generate_plots(output_dir: str = "docs/figures"):
    """Thá»±c thi toÃ n bá»™ quy trÃ¬nh Ä‘Ã¡nh giÃ¡ Ä‘á»‹nh lÆ°á»£ng vÃ  váº½ biá»ƒu Ä‘á»“."""
    os.makedirs(output_dir, exist_ok=True)
    print("=" * 70)
    print("Báº®T Äáº¦U ÄÃNH GIÃ Äá»ŠNH LÆ¯á»¢NG Há»† THá»NG MARL (SDN CONGESTION CONTROL)")
    print("=" * 70)

    # 1. Náº P Táº¬P Dá»® LIá»†U KIá»‚M THá»¬ THá»°C Táº¾ (REAL MAWI + SYNTHETIC IPERF3)
    mawi_real_path = "data/processed/mawi_real_extracted.csv"
    synthetic_path = "data/processed/synthetic_iperf3_traffic.csv"

    if os.path.exists(mawi_real_path):
        df_mawi = pd.read_csv(mawi_real_path)
        print(f"[+] ÄÃ£ náº¡p thÃ nh cÃ´ng táº­p dá»¯ liá»‡u MAWI THá»°C Táº¾: {len(df_mawi)} máº«u tá»« {mawi_real_path}")
    else:
        from backend_ai.marl.fetch_real_mawi_dataset import fetch_and_parse_real_mawi
        df_mawi = fetch_and_parse_real_mawi()

    generator = MarlDatasetGenerator(output_dir="data/processed")
    df_synthetic = generator.generate_synthetic_dataset(num_samples=5000)

    test_df = pd.concat([df_synthetic, df_mawi], ignore_index=True)
    print(f"-> Tá»•ng há»£p táº­p dá»¯ liá»‡u kiá»ƒm thá»­ thá»±c nghiá»‡m: {len(test_df)} máº«u (gá»“m {len(df_mawi)} máº«u MAWI tháº­t + {len(df_synthetic)} máº«u iPerf3).")

    # 2. ÄÃNH GIÃ AGENT 1: Bá»˜ PHÃ‚N LOáº I Táº®C NGHáº¼N (CONGESTION CLASSIFIER)
    classifier = CongestionClassifierAgent()
    class_names = [
        CongestionClass.EFFICIENT.value,
        CongestionClass.LOSS_DEGRADED.value,
        CongestionClass.DELAY_DEGRADED.value,
        CongestionClass.CONGESTED.value
    ]

    y_true = []
    y_pred = []
    levels_pred = []

    for _, row in test_df.iterrows():
        true_cls = str(row["label"])
        y_true.append(true_cls)

        pred_info = classifier.classify(
            delay_ms=float(row["delay_ms"]),
            loss_pct=float(row["packet_loss_pct"]),
            jitter_ms=float(row["jitter_ms"]),
            explore=False
        )
        pred_cls = pred_info["congestion_class"]
        y_pred.append(pred_cls)
        levels_pred.append(pred_info["congestion_level"])

    # A. BÃ¡o cÃ¡o phÃ¢n loáº¡i (Classification Report)
    report_dict = classification_report(y_true, y_pred, labels=class_names, target_names=class_names, output_dict=True, zero_division=0)
    report_text = classification_report(y_true, y_pred, labels=class_names, target_names=class_names, digits=4, zero_division=0)
    print("\n[AGENT 1 CLASSIFICATION METRICS REPORT]")
    print(report_text)

    # B. Ma tráº­n nháº§m láº«n (Confusion Matrix)
    pd.set_option('display.max_columns', 10)
    pd.set_option('display.width', 1000)
    cm = confusion_matrix(y_true, y_pred, labels=class_names)
    print("\n[MA TRáº¬N NHáº¦M LáºªN CHI TIáº¾T (CONFUSION MATRIX)]")
    cm_df = pd.DataFrame(cm, index=[f"Thá»±c: {c}" for c in class_names], columns=[f"Dá»± Ä‘oÃ¡n: {c}" for c in class_names])
    print(cm_df)

    # C. Váº½ biá»ƒu Ä‘á»“ Ma tráº­n nháº§m láº«n
    fig, ax = plt.subplots(figsize=(8, 6), dpi=300)
    im = ax.imshow(cm, interpolation='nearest', cmap=plt.cm.Blues)
    ax.figure.colorbar(im, ax=ax)
    ax.set(
        xticks=np.arange(cm.shape[1]),
        yticks=np.arange(cm.shape[0]),
        xticklabels=class_names,
        yticklabels=class_names,
        title="Agent 1: Confusion Matrix for Congestion Classification",
        ylabel="True Congestion Class",
        xlabel="Predicted Congestion Class"
    )
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right", rotation_mode="anchor")

    # Äiá»n giÃ¡ trá»‹ sá»‘ vÃ o tá»«ng Ã´
    thresh = cm.max() / 2.0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(
                j, i, format(cm[i, j], 'd'),
                ha="center", va="center",
                color="white" if cm[i, j] > thresh else "black",
                fontweight='bold', fontsize=11
            )
    fig.tight_layout()
    cm_plot_path = os.path.join(output_dir, "marl_confusion_matrix.png")
    plt.savefig(cm_plot_path, bbox_inches='tight')
    plt.close()
    print(f"-> ÄÃ£ lÆ°u biá»ƒu Ä‘á»“ Ma tráº­n nháº§m láº«n: {cm_plot_path}")

    # 3. ÄÃNH GIÃ AGENT 2: PHÃ‚N PHá»I HÃ€NH Äá»˜NG THEO TABLE 1
    decision_agent = DQNDecisionAgent()
    action_counts = {
        CongestionLevel.LOW.value: {a: 0 for a in range(6)},
        CongestionLevel.MODERATE.value: {a: 0 for a in range(6)},
        CongestionLevel.HIGH.value: {a: 0 for a in range(6)}
    }

    for i, row in test_df.iterrows():
        lvl = levels_pred[i]
        cls_name = y_pred[i]
        dec = decision_agent.select_action(
            congestion_level=lvl,
            congestion_class=cls_name,
            delay_ms=float(row["delay_ms"]),
            loss_pct=float(row["packet_loss_pct"]),
            jitter_ms=float(row["jitter_ms"]),
            throughput_mbps=float(row["throughput_mbps"]),
            utilization_pct=float(row["utilization_pct"]),
            current_path="PATH_A",
            mode="PAPER_GUIDED"
        )
        action_counts[lvl][dec["action_id"]] += 1

    # Váº½ biá»ƒu Ä‘á»“ phÃ¢n phá»‘i hÃ nh Ä‘á»™ng (Bar chart)
    fig, ax = plt.subplots(figsize=(10, 6), dpi=300)
    action_labels = ["A1: Maintain", "A2: Incr BW", "A3: Decr BW", "A4: Decr+Reroute", "A5: Incr+Reroute", "A6: Imm Reroute"]
    x = np.arange(len(action_labels))
    width = 0.25

    low_vals = [action_counts[CongestionLevel.LOW.value][a] for a in range(6)]
    mod_vals = [action_counts[CongestionLevel.MODERATE.value][a] for a in range(6)]
    high_vals = [action_counts[CongestionLevel.HIGH.value][a] for a in range(6)]

    ax.bar(x - width, low_vals, width, label='LOW Congestion (Normal)', color='#2ca02c')
    ax.bar(x, mod_vals, width, label='MODERATE Congestion (Degraded)', color='#ff7f0e')
    ax.bar(x + width, high_vals, width, label='HIGH Congestion (Severe)', color='#d62728')

    ax.set_ylabel('Number of Selected Decisions', fontsize=12)
    ax.set_title('Agent 2: Action Distribution across Congestion Levels (Table 1)', fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(action_labels, rotation=20, ha='right', fontsize=10)
    ax.legend(fontsize=11)
    ax.grid(axis='y', linestyle='--', alpha=0.6)

    fig.tight_layout()
    act_plot_path = os.path.join(output_dir, "marl_action_distribution.png")
    plt.savefig(act_plot_path, bbox_inches='tight')
    plt.close()
    print(f"-> ÄÃ£ lÆ°u biá»ƒu Ä‘á»“ PhÃ¢n phá»‘i hÃ nh Ä‘á»™ng: {act_plot_path}")

    # 4. MÃ” PHá»ŽNG Ká»ŠCH Báº¢N Sá»C Táº¢I: SO SÃNH BASELINE VS MARL SYSTEM
    print("\n[MÃ” PHá»ŽNG Ká»ŠCH Báº¢N Táº®C NGHáº¼N MININET - SO SÃNH QOS]")
    timesteps = 100
    # Chuá»—i táº£i: BÆ°á»›c 0-30 bÃ¬nh thÆ°á»ng (18M) -> BÆ°á»›c 31-70 Sá»‘c táº£i 100M -> BÆ°á»›c 71-100 BÃ¬nh thÆ°á»ng (20M)
    traffic_profile = [18.0] * 30 + [100.0] * 40 + [20.0] * 30

    # A. Ká»‹ch báº£n Baseline (KhÃ´ng cÃ³ AI Ä‘iá»u phá»‘i, cá»‘ Ä‘á»‹nh trÃªn Path A 20 Mbps)
    baseline_delay = []
    baseline_loss = []
    baseline_throughput = []

    for t, load in enumerate(traffic_profile):
        cap = 20.0  # Cá»‘ Ä‘á»‹nh Path A
        if load > cap:
            overload = (load - cap) / cap
            delay = 20.0 + overload * 150.0 + np.random.uniform(-3, 3)
            loss = min(overload * 12.0, 20.0) + np.random.uniform(-0.5, 0.5)
            tp = cap
        else:
            delay = 20.0 + (load / cap) * 15.0 + np.random.uniform(-1, 1)
            loss = 0.0
            tp = load
        baseline_delay.append(max(delay, 10.0))
        baseline_loss.append(max(loss, 0.0))
        baseline_throughput.append(tp)

    # B. Ká»‹ch báº£n MARL System (PhÃ¢n loáº¡i tá»± Ä‘á»™ng vÃ  kÃ­ch hoáº¡t Action báº» sang Path B 50 Mbps)
    marl_delay = []
    marl_loss = []
    marl_throughput = []
    marl_rewards = []
    marl_actions = []

    env_marl = SdnNetworkEnvironment()
    curr_path = NetworkPaths.PATH_A

    for t, load in enumerate(traffic_profile):
        env_marl.set_traffic_load(load)
        curr_state = env_marl.get_state()

        # Agent 1
        cls_res = classifier.classify(
            curr_state["delay_ms"], curr_state["packet_loss_pct"], curr_state["jitter_ms"]
        )
        # Agent 2
        dec_res = decision_agent.select_action(
            congestion_level=cls_res["congestion_level"],
            congestion_class=cls_res["congestion_class"],
            delay_ms=curr_state["delay_ms"],
            loss_pct=curr_state["packet_loss_pct"],
            jitter_ms=curr_state["jitter_ms"],
            throughput_mbps=curr_state["throughput_mbps"],
            utilization_pct=curr_state["utilization_pct"],
            current_path=curr_path,
            mode="PAPER_GUIDED"
        )
        action_enum = AgentAction(dec_res["action_id"])
        next_state, reward, done, meta = env_marl.step(action_enum)
        curr_path = next_state["current_path"]

        marl_delay.append(next_state["delay_ms"])
        marl_loss.append(next_state["packet_loss_pct"])
        marl_throughput.append(next_state["throughput_mbps"])
        marl_rewards.append(reward)
        marl_actions.append(dec_res["action_id"])

    # Váº½ biá»ƒu Ä‘á»“ so sÃ¡nh QoS: Äá»™ trá»… (Latency) & Máº¥t gÃ³i (Packet Loss)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=True, dpi=300)

    # Äá»“ thá»‹ 1: Äá»™ trá»… End-to-End
    ax1.plot(traffic_profile, 'k--', alpha=0.35, label='Injected Traffic Load (Mbps)')
    ax1.plot(baseline_delay, color='#d62728', linewidth=2.0, label='Baseline (Static Routing - No AI)')
    ax1.plot(marl_delay, color='#1f77b4', linewidth=2.5, label='MARL System (Intelligent Reroute to Path B)')
    ax1.axvspan(30, 70, color='red', alpha=0.1, label='Surge Congestion Period (100 Mbps)')
    ax1.set_ylabel('Latency (ms)', fontsize=12, fontweight='bold')
    ax1.set_title('QoS Comparison: Latency & Packet Loss Mitigation under 100 Mbps Traffic Surge', fontsize=13, fontweight='bold')
    ax1.grid(True, linestyle='--', alpha=0.5)
    ax1.legend(loc='upper right', fontsize=10)

    # Äá»“ thá»‹ 2: Tá»· lá»‡ máº¥t gÃ³i
    ax2.plot(baseline_loss, color='#d62728', linewidth=2.0, label='Baseline Packet Loss (%)')
    ax2.plot(marl_loss, color='#2ca02c', linewidth=2.5, label='MARL System Packet Loss (%)')
    ax2.axvspan(30, 70, color='red', alpha=0.1)
    ax2.set_xlabel('Time Step (Seconds)', fontsize=12, fontweight='bold')
    ax2.set_ylabel('Packet Loss Rate (%)', fontsize=12, fontweight='bold')
    ax2.grid(True, linestyle='--', alpha=0.5)
    ax2.legend(loc='upper right', fontsize=10)

    fig.tight_layout()
    qos_plot_path = os.path.join(output_dir, "marl_congestion_mitigation.png")
    plt.savefig(qos_plot_path, bbox_inches='tight')
    plt.close()
    print(f"-> ÄÃ£ lÆ°u biá»ƒu Ä‘á»“ So sÃ¡nh QoS: {qos_plot_path}")

    # 5. Váº¼ BIá»‚U Äá»’ BIáº¾N THIÃŠN PHáº¦N THÆ¯á»žNG 2 Cáº¤P (TAILORED REWARD TRAJECTORY)
    fig, ax = plt.subplots(figsize=(10, 4.5), dpi=300)
    ax.plot(marl_rewards, color='#9467bd', linewidth=2.2, label='Tailored 2-Tier Reward')
    ax.axvspan(30, 70, color='red', alpha=0.1, label='Surge Period')
    ax.axhline(y=11.0, color='green', linestyle=':', label='Max High QoS Reward (+11)')
    ax.set_xlabel('Time Step', fontsize=11)
    ax.set_ylabel('Reward Value', fontsize=11, fontweight='bold')
    ax.set_title('MARL Tailored 2-Tier Reward Dynamics over Time', fontsize=13, fontweight='bold')
    ax.grid(True, linestyle='--', alpha=0.5)
    ax.legend(loc='lower left', fontsize=10)

    fig.tight_layout()
    reward_plot_path = os.path.join(output_dir, "marl_reward_trajectory.png")
    plt.savefig(reward_plot_path, bbox_inches='tight')
    plt.close()
    print(f"-> ÄÃ£ lÆ°u biá»ƒu Ä‘á»“ Äá»™ng thÃ¡i Pháº§n thÆ°á»Ÿng: {reward_plot_path}")

    # TÃNH TOÃN CÃC CON Sá» TRUNG BÃŒNH Cá»¤ THá»‚
    avg_delay_base = np.mean(baseline_delay[30:70])
    avg_delay_marl = np.mean(marl_delay[30:70])
    avg_loss_base = np.mean(baseline_loss[30:70])
    avg_loss_marl = np.mean(marl_loss[30:70])

    print("\n" + "=" * 70)
    print("Káº¾T QUáº¢ ÄÃNH GIÃ Äá»ŠNH LÆ¯á»¢NG KHI NGHáº¼N Máº NG (SURGE 100 MBPS):")
    print(f"1. Äá»™ trá»… trung bÃ¬nh:")
    print(f"   â€¢ Baseline (KhÃ´ng AI): {avg_delay_base:.2f} ms")
    print(f"   â€¢ MARL System:         {avg_delay_marl:.2f} ms (Giáº£m {((avg_delay_base - avg_delay_marl)/avg_delay_base)*100:.1f}%)")
    print(f"2. Tá»· lá»‡ máº¥t gÃ³i trung bÃ¬nh:")
    print(f"   â€¢ Baseline (KhÃ´ng AI): {avg_loss_base:.2f} %")
    print(f"   â€¢ MARL System:         {avg_loss_marl:.2f} % (Giáº£m {((avg_loss_base - avg_loss_marl)/avg_loss_base)*100:.1f}%)")
    print("=" * 70)

    return {
        "accuracy": report_dict["accuracy"],
        "macro_avg_f1": report_dict["macro avg"]["f1-score"],
        "avg_delay_base": round(avg_delay_base, 2),
        "avg_delay_marl": round(avg_delay_marl, 2),
        "avg_loss_base": round(avg_loss_base, 2),
        "avg_loss_marl": round(avg_loss_marl, 2),
        "confusion_matrix": cm.tolist(),
        "plots": [cm_plot_path, act_plot_path, qos_plot_path, reward_plot_path]
    }


if __name__ == "__main__":
    run_evaluation_and_generate_plots()

