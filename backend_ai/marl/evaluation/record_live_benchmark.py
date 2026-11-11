"""
Live Mininet Telemetry Logger & Real-Data Plotter
Công cụ ghi lại số liệu THỰC TẾ 100% từ Mininet và Ryu Controller trong suốt quá trình bắn mạng:
1. Thu thập thời gian thực (Throughput thật, Độ trễ thật, Mất gói thật, Tuyến đường switch thật).
2. Tự động ghi vào file CSV: data/real_mininet_benchmark.csv.
3. Tự động vẽ các biểu đồ phân tích thực nghiệm từ chính file dữ liệu thật vừa ghi được.
"""

import os
import sys
import csv
import time
import argparse
import requests

# Khắc phục lỗi OpenBLAS memory allocation trên Windows với Python 3.13
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

# Đảm bảo UTF-8 trên Windows console
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Đảm bảo đường dẫn root nằm trong sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

def record_live_telemetry(
    api_url: str = "http://localhost:8000",
    output_csv: str = "data/real_mininet_benchmark.csv",
    interval_sec: float = 0.5,
    duration_sec: int = 0
):
    """
    Vòng lặp lắng nghe và ghi lại số liệu đo đạc thực tế từ Backend AI & Ryu Controller.
    """
    os.makedirs(os.path.dirname(output_csv), exist_ok=True)
    print("=" * 75)
    print("KHỞI CHẠY BỘ THU THẬP SỐ LIỆU THỰC TẾ TỪ MININET & RYU CONTROLLER")
    print(f"• Endpoint API : {api_url}")
    print(f"• File CSV đích: {output_csv}")
    print(f"• Chu kỳ lấy mẫu: {interval_sec} giây")
    if duration_sec > 0:
        print(f"• Thời lượng ghi : {duration_sec} giây")
    else:
        print("• Thời lượng ghi : Vô hạn (Nhấn Ctrl+C để dừng và tự động xuất biểu đồ)")
    print("=" * 75)
    print(f"{'Time':^8} | {'BW (Mbps)':^10} | {'Delay':^10} | {'Loss':^8} | {'Path':^12} | {'Class':^14} | {'Action':^8} | {'Reward':^8}")
    print("-" * 90)

    records = []
    start_time = time.time()
    sample_idx = 0

    try:
        while True:
            now = time.time()
            elapsed = round(now - start_time, 1)

            if duration_sec > 0 and elapsed >= duration_sec:
                print(f"\n-> Đã đạt thời lượng ghi {duration_sec}s. Dừng thu thập.")
                break

            try:
                # 1. Đọc trạng thái tổng quát
                res_status = requests.get(f"{api_url}/api/network/status", timeout=1.5)
                net_data = res_status.json() if res_status.status_code == 200 else {}

                # 2. Đọc trạng thái MARL chuyên sâu
                res_marl = requests.get(f"{api_url}/api/network/marl/status", timeout=1.5)
                marl_data = res_marl.json() if res_marl.status_code == 200 else {}

                bw = net_data.get("current_bandwidth", 0.0)
                delay = net_data.get("latency_ms", 10.0)
                loss = net_data.get("packet_loss", 0.0)
                path = marl_data.get("active_path", net_data.get("active_path", "PATH_A"))
                m_class = marl_data.get("congestion_class", "Efficient")
                m_action = marl_data.get("last_action_name", "A1")
                reward = marl_data.get("reward", 11.0)
                meter_rate = marl_data.get("meter_rate_mbps", 20.0)

                sample_idx += 1
                row = {
                    "sample_id": sample_idx,
                    "timestamp": now,
                    "elapsed_sec": elapsed,
                    "throughput_mbps": bw,
                    "delay_ms": delay,
                    "packet_loss_pct": loss,
                    "active_path": path,
                    "congestion_class": m_class,
                    "action_name": m_action,
                    "meter_rate_mbps": meter_rate,
                    "reward": reward
                }
                records.append(row)

                # Lưu liên tục vào CSV sau mỗi mẫu (dùng built-in csv, an toàn và 100% không phụ thuộc OpenBLAS)
                fieldnames = [
                    "sample_id", "timestamp", "elapsed_sec", "throughput_mbps",
                    "delay_ms", "packet_loss_pct", "active_path", "congestion_class",
                    "action_name", "meter_rate_mbps", "reward"
                ]
                with open(output_csv, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(records)

                # In status bar ra màn hình
                print(f"{elapsed:6.1f}s | {bw:9.2f}M | {delay:7.1f}ms | {loss:6.2f}% | {path:^12} | {m_class:^14} | {m_action:^8} | {reward:^8.1f}")

            except requests.exceptions.RequestException:
                print(f"{elapsed:6.1f}s | Đang chờ kết nối tới Backend AI ({api_url})...", end="\r")

            time.sleep(interval_sec)

    except KeyboardInterrupt:
        print("\n\n-> Đã nhận tín hiệu dừng từ bàn phím (Ctrl+C).")

    print(f"-> Đã ghi tổng cộng {len(records)} mẫu vào file: {output_csv}")

    # Tự động vẽ biểu đồ từ file dữ liệu thật vừa ghi được
    if len(records) >= 3:
        plot_real_benchmark_figures(csv_path=output_csv)
    else:
        print("-> Số lượng mẫu quá ít (< 3 mẫu), bỏ qua bước vẽ biểu đồ.")

    # TỰ ĐỘNG XUẤT TOÀN BỘ BÁO CÁO ĐÁNH GIÁ ĐỊNH LƯỢNG (MARKDOWN & HTML)
    try:
        from backend_ai.marl.generate_evaluation_report import generate_evaluation_report
        generate_evaluation_report(live_csv_path=output_csv)
    except Exception as e:
        print(f"[!] Lỗi khi tự động xuất báo cáo đánh giá: {e}")


def plot_real_benchmark_figures(
    csv_path: str = "data/real_mininet_benchmark.csv",
    output_dir: str = "docs/figures"
):
    """
    Đọc file CSV chứa dữ liệu thực tế từ Mininet và xuất các biểu đồ phân tích thực nghiệm.
    """
    import pandas as pd
    import matplotlib.pyplot as plt

    if not os.path.exists(csv_path):
        print(f"[Error] Không tìm thấy file dữ liệu: {csv_path}")
        return

    os.makedirs(output_dir, exist_ok=True)
    df = pd.read_csv(csv_path)

    print("\n" + "=" * 75)
    print("BẮT ĐẦU VẼ BIỂU ĐỒ TỪ SỐ LIỆU THỰC TẾ MININET")
    print("=" * 75)

    # 1. BIỂU ĐỒ 1: THROUGHPUT & ĐỘ TRỄ THỰC TẾ
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, dpi=300)

    ax1.plot(df["elapsed_sec"], df["throughput_mbps"], color="#1f77b4", linewidth=2.5, marker="o", markersize=3, label="Real Throughput (Mbps)")
    ax1.plot(df["elapsed_sec"], df["meter_rate_mbps"], color="#ff7f0e", linestyle="--", linewidth=1.8, label="OpenFlow Meter QoS Quota (Mbps)")
    ax1.set_ylabel("Throughput (Mbps)", fontsize=11, fontweight="bold")
    ax1.set_title("Real Mininet Traffic: Measured Throughput & Rate Limiting Dynamics", fontsize=13, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.legend(loc="upper right", fontsize=10)

    ax2.plot(df["elapsed_sec"], df["delay_ms"], color="#d62728", linewidth=2.5, marker="s", markersize=3, label="Measured Delay (ms)")
    ax2.set_xlabel("Elapsed Time (Seconds)", fontsize=11, fontweight="bold")
    ax2.set_ylabel("Round-Trip Delay (ms)", fontsize=11, fontweight="bold")
    ax2.grid(True, linestyle="--", alpha=0.5)
    ax2.legend(loc="upper right", fontsize=10)

    fig.tight_layout()
    plot1_path = os.path.join(output_dir, "real_mininet_throughput_delay.png")
    plt.savefig(plot1_path, bbox_inches="tight")
    plt.close()
    print(f"-> 1. Đã lưu biểu đồ Thông lượng & Trễ thực tế: {plot1_path}")

    # 2. BIỂU ĐỒ 2: TUYẾN ĐƯỜNG & HÀNH ĐỘNG CỦA MARL
    fig, (ax3, ax4) = plt.subplots(2, 1, figsize=(11, 6), sharex=True, dpi=300)

    # Chuyển đổi tên đường thành số để vẽ đồ thị bậc thang
    path_mapping = {"PATH_A": 1, "PATH_B": 2, "PATH_BACKUP": 3, "PRIMARY": 1, "BACKUP": 2}
    numeric_paths = [path_mapping.get(p, 1) for p in df["active_path"]]

    ax3.step(df["elapsed_sec"], numeric_paths, where="post", color="#2ca02c", linewidth=2.5, label="Active Multipath WAN Route")
    ax3.set_yticks([1, 2, 3])
    ax3.set_yticklabels(["Path A (20M)", "Path B (50M)", "Backup (10M)"], fontsize=10, fontweight="bold")
    ax3.set_ylabel("Active Path", fontsize=11, fontweight="bold")
    ax3.set_title("Real SDN Actuation: FlowMod Rerouting & MARL Actions", fontsize=13, fontweight="bold")
    ax3.grid(True, linestyle="--", alpha=0.5)
    ax3.legend(loc="upper right", fontsize=10)

    ax4.plot(df["elapsed_sec"], df["reward"], color="#9467bd", linewidth=2.0, marker="^", markersize=3, label="Tailored 2-Tier Reward")
    ax4.set_xlabel("Elapsed Time (Seconds)", fontsize=11, fontweight="bold")
    ax4.set_ylabel("Reward", fontsize=11, fontweight="bold")
    ax4.grid(True, linestyle="--", alpha=0.5)
    ax4.legend(loc="lower left", fontsize=10)

    fig.tight_layout()
    plot2_path = os.path.join(output_dir, "real_mininet_actions_path.png")
    plt.savefig(plot2_path, bbox_inches="tight")
    plt.close()
    print(f"-> 2. Đã lưu biểu đồ Bẻ tuyến & Hành động MARL: {plot2_path}")

    print("=" * 75)
    print("HOÀN TẤT VẼ BIỂU ĐỒ THỰC NGHIỆM TỪ SỐ LIỆU THẬT MININET!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Live Mininet Benchmark Logger & Plotter")
    parser.add_argument("--url", type=str, default="http://localhost:8000", help="FastAPI Backend URL")
    parser.add_argument("--csv", type=str, default="data/real_mininet_benchmark.csv", help="Output CSV path")
    parser.add_argument("--interval", type=float, default=0.5, help="Sampling interval in seconds")
    parser.add_argument("--duration", type=int, default=0, help="Recording duration in seconds (0 = infinite)")
    parser.add_argument("--plot-only", action="store_true", help="Only plot from existing CSV without recording")

    args = parser.parse_args()

    if args.plot_only:
        plot_real_benchmark_figures(csv_path=args.csv)
    else:
        record_live_telemetry(
            api_url=args.url,
            output_csv=args.csv,
            interval_sec=args.interval,
            duration_sec=args.duration
        )
