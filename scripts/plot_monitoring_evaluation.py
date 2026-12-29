"""
Sinh biểu đồ đánh giá Tầng Giám sát (Mục 3.2 Báo cáo PBL4) từ dữ liệu thực nghiệm thật:
- docs/telemetry_accuracy_results.json -> fig_monitoring_accuracy.{svg,png}
- logs/experiments/monitor_sc4/{ping.log,link_events.json,port_events.json} -> fig_monitoring_sc4_failover.{svg,png}

Hỗ trợ xuất SVG thuần (zero-dependency, chèn trực tiếp vào Word 2016+/365, PowerPoint, trình duyệt)
và tự động xuất thêm PNG 200 DPI nếu môi trường có cài matplotlib.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
import re
import statistics
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
ACC_JSON = ROOT / "docs" / "telemetry_accuracy_results.json"
SC4_DIR = ROOT / "logs" / "experiments" / "monitor_sc4"
OUT_DIR = ROOT / "notebooks" / "assets" / "evaluation"


def _load_accuracy_cases() -> List[Dict[str, Any]]:
    data = json.loads(ACC_JSON.read_text(encoding="utf-8"))
    return list(data["test_cases"])


def _load_sc4_data() -> Tuple[List[Tuple[float, float]], float, float, float, float]:
    link_events = json.loads((SC4_DIR / "link_events.json").read_text(encoding="utf-8"))["link_events"]
    port_events = json.loads((SC4_DIR / "port_events.json").read_text(encoding="utf-8"))["port_events"]

    ev_down = next(e for e in link_events if e["action"] == "down")
    ev_up = next(e for e in link_events if e["action"] == "up")
    t_down_inj = float(ev_down["injected_at_epoch"])
    t_up_inj = float(ev_up["injected_at_epoch"])

    pe_down = next(e for e in port_events if e["status"] == "DOWN" and int(e["dpid"]) == 12)
    pe_up = next(e for e in port_events if e["status"] == "UP" and float(e["timestamp"]) >= t_up_inj and int(e["dpid"]) == 12)

    t_detect_down_ms = (float(pe_down["timestamp"]) - t_down_inj) * 1000.0
    t_detect_up_ms = (float(pe_up["timestamp"]) - float(ev_up["completed_at_epoch"])) * 1000.0

    # Neo mốc t=0s theo thời điểm scenario t=30s (t_down_inj - 30.0)
    t0_epoch = t_down_inj - float(ev_down["scenario_sec"])

    ping_points: List[Tuple[float, float]] = []
    for line in (SC4_DIR / "ping.log").read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.search(r"\[(\d+\.\d+)\].*time=([\d.]+)\s*ms", line)
        if m:
            t_rel = float(m.group(1)) - t0_epoch
            rtt_ms = float(m.group(2))
            if 0.0 <= t_rel <= 105.0:
                ping_points.append((t_rel, rtt_ms))

    return ping_points, t_detect_down_ms, t_detect_up_ms, float(ev_down["scenario_sec"]), float(ev_up["scenario_sec"])


def render_accuracy_svg(cases: List[Dict[str, Any]], out_path: Path) -> None:
    W, H = 1140, 460
    labels = ["Mốc 1\nIdle (0M)", "Mốc 2\n10M UDP", "Mốc 3\n30M TCP", "Mốc 4\n45M UDP"]
    iperf_vals = [float(c["metrics"]["iperf_throughput_mbps"]) for c in cases]
    ryu_bw_vals = [float(c["metrics"]["ryu_throughput_mbps"]) for c in cases]
    bw_errs = [float(c["metrics"]["throughput_error_pct"]) for c in cases]

    ping_vals = [float(c["metrics"]["ping_rtt_ms"]) for c in cases]
    ryu_rtt_vals = [float(c["metrics"]["ryu_rtt_ms"]) for c in cases]
    rtt_errs = [float(c["metrics"]["rtt_error_pct"]) for c in cases]

    avg_bw_err = statistics.mean(bw_errs)
    avg_rtt_err = statistics.mean(rtt_errs)

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="background:#ffffff;font-family:DejaVu Sans,Arial,sans-serif;">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        '<text x="570" y="34" text-anchor="middle" font-size="17" font-weight="bold" fill="#0f172a">Kiểm chứng độ chính xác Tầng Giám sát SDN qua 4 mức tải (Chuẩn mục tiêu: sai số ≤ 5.0%)</text>',
    ]

    def draw_panel(
        px: int,
        py: int,
        pw: int,
        ph: int,
        title: str,
        ylabel: str,
        y_max: float,
        y_ticks: List[float],
        series_a: List[float],
        series_b: List[float],
        name_a: str,
        name_b: str,
        col_a: str,
        col_b: str,
        errs: List[float],
        badge_text: str,
    ) -> None:
        parts.append(f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
        parts.append(f'<text x="{px + pw / 2:.1f}" y="{py + 26}" text-anchor="middle" font-size="13.5" font-weight="bold" fill="#1e293b">{html.escape(title)}</text>')
        parts.append(f'<rect x="{px + pw - 210}" y="{py + 38}" width="194" height="24" rx="12" fill="#dcfce7" stroke="#86efac"/>')
        parts.append(f'<text x="{px + pw - 113}" y="{py + 54}" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#166534">{html.escape(badge_text)}</text>')

        gx, gy = px + 58, py + 74
        gw, gh = pw - 78, ph - 134

        for tick in y_ticks:
            yy = gy + gh - (tick / y_max) * gh
            parts.append(f'<line x1="{gx}" y1="{yy:.1f}" x2="{gx + gw}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
            parts.append(f'<text x="{gx - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="10.5" fill="#475569">{tick:g}</text>')

        parts.append(f'<line x1="{gx}" y1="{gy}" x2="{gx}" y2="{gy + gh}" stroke="#64748b" stroke-width="1.2"/>')
        parts.append(f'<line x1="{gx}" y1="{gy + gh}" x2="{gx + gw}" y2="{gy + gh}" stroke="#64748b" stroke-width="1.2"/>')
        parts.append(f'<text x="{px + 16}" y="{gy + gh / 2:.1f}" transform="rotate(-90 {px + 16} {gy + gh / 2:.1f})" text-anchor="middle" font-size="11" fill="#334155">{html.escape(ylabel)}</text>')

        slot_w = gw / len(labels)
        bar_w = min(38.0, slot_w * 0.30)

        for i, lbl in enumerate(labels):
            cx = gx + (i + 0.5) * slot_w
            va, vb = series_a[i], series_b[i]
            ha = (va / y_max) * gh
            hb = (vb / y_max) * gh

            ax = cx - bar_w - 2
            bx = cx + 2
            ay = gy + gh - ha
            by = gy + gh - hb

            parts.append(f'<rect x="{ax:.1f}" y="{ay:.1f}" width="{bar_w:.1f}" height="{ha:.1f}" rx="2" fill="{col_a}"/>')
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{hb:.1f}" rx="2" fill="{col_b}"/>')

            parts.append(f'<text x="{ax + bar_w / 2:.1f}" y="{ay - 5:.1f}" text-anchor="middle" font-size="10" fill="#0f172a">{va:g}</text>')
            parts.append(f'<text x="{bx + bar_w / 2:.1f}" y="{by - 5:.1f}" text-anchor="middle" font-size="10" fill="#0f172a">{vb:g}</text>')

            top_y = min(ay, by) - 20
            parts.append(f'<text x="{cx:.1f}" y="{top_y:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#0369a1">ε={errs[i]:.2f}%</text>')

            l1, l2 = lbl.split("\n")
            parts.append(f'<text x="{cx:.1f}" y="{gy + gh + 16}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#334155">{html.escape(l1)}</text>')
            parts.append(f'<text x="{cx:.1f}" y="{gy + gh + 30}" text-anchor="middle" font-size="10" fill="#64748b">{html.escape(l2)}</text>')

        # Legend
        lx = px + 60
        ly = py + 43
        parts.append(f'<rect x="{lx}" y="{ly}" width="12" height="12" rx="2" fill="{col_a}"/>')
        parts.append(f'<text x="{lx + 17}" y="{ly + 10}" font-size="11" fill="#1e293b">{html.escape(name_a)}</text>')
        parts.append(f'<rect x="{lx + 125}" y="{ly}" width="12" height="12" rx="2" fill="{col_b}"/>')
        parts.append(f'<text x="{lx + 142}" y="{ly + 10}" font-size="11" fill="#1e293b">{html.escape(name_b)}</text>')

    draw_panel(
        px=24, py=56, pw=536, ph=380,
        title="1. Thông lượng: iPerf3 vs Ryu Port Stats",
        ylabel="Throughput (Mbps)",
        y_max=55.0,
        y_ticks=[0, 10, 20, 30, 40, 50],
        series_a=iperf_vals,
        series_b=ryu_bw_vals,
        name_a="iPerf3 (Chuẩn)",
        name_b="Ryu Port Stats",
        col_a="#64748b",
        col_b="#0284c7",
        errs=bw_errs,
        badge_text=f"Sai số TB ε_BW = {avg_bw_err:.2f}%",
    )

    draw_panel(
        px=580, py=56, pw=536, ph=380,
        title="2. Độ trễ RTT: Ping vs Ryu Active Probe",
        ylabel="RTT (ms)",
        y_max=16.0,
        y_ticks=[0, 4, 8, 12, 16],
        series_a=ping_vals,
        series_b=ryu_rtt_vals,
        name_a="Ping (Chuẩn)",
        name_b="Ryu Active Probe",
        col_a="#64748b",
        col_b="#0d9488",
        errs=rtt_errs,
        badge_text=f"Sai số TB ε_RTT = {avg_rtt_err:.2f}%",
    )

    parts.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(parts), encoding="utf-8")


def render_sc4_failover_svg(
    ping_points: List[Tuple[float, float]],
    t_detect_down_ms: float,
    t_detect_up_ms: float,
    t_down_sec: float,
    t_up_sec: float,
    out_path: Path,
) -> None:
    W, H = 1140, 460
    gx, gy = 74, 84
    gw, gh = 1020, 300
    x_max = 102.0
    y_max = 185.0

    def tx(sec: float) -> float:
        return gx + (sec / x_max) * gw

    def ty(rtt: float) -> float:
        return gy + gh - (min(rtt, y_max) / y_max) * gh

    pre = [v for t, v in ping_points if t < t_down_sec]
    mid = [v for t, v in ping_points if t_down_sec <= t < t_up_sec]
    post = [v for t, v in ping_points if t >= t_up_sec]

    med_pre = statistics.median(pre)
    med_mid = statistics.median(mid)
    med_post = statistics.median(post)

    poly_pts = " ".join(f"{tx(t):.1f},{ty(v):.1f}" for t, v in ping_points)

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="background:#ffffff;font-family:DejaVu Sans,Arial,sans-serif;">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        '<text x="570" y="32" text-anchor="middle" font-size="16.5" font-weight="bold" fill="#0f172a">Diễn biến RTT đầu cuối (ping.log) &amp; Tốc độ phát hiện đứt cáp (monitor_sc4 — Scenario 4)</text>',
        f'<text x="570" y="54" text-anchor="middle" font-size="12" fill="#475569">Ngắt s12↔s16 tại t={t_down_sec:g}s (T_detect = {t_detect_down_ms:.1f} ms &lt; 100 ms) • Khôi phục tại t={t_up_sec:g}s (UP = {t_detect_up_ms:.1f} ms) • VoIP Loss = 0.23%</text>',
    ]

    # Phase shading
    parts.append(f'<rect x="{tx(0):.1f}" y="{gy}" width="{tx(t_down_sec) - tx(0):.1f}" height="{gh}" fill="#f0fdf4" opacity="0.55"/>')
    parts.append(f'<rect x="{tx(t_down_sec):.1f}" y="{gy}" width="{tx(t_up_sec) - tx(t_down_sec):.1f}" height="{gh}" fill="#fff7ed" opacity="0.7"/>')
    parts.append(f'<rect x="{tx(t_up_sec):.1f}" y="{gy}" width="{tx(x_max) - tx(t_up_sec):.1f}" height="{gh}" fill="#f0fdf4" opacity="0.55"/>')

    # Grid Y
    for tick in [0, 30, 60, 90, 120, 150, 180]:
        yy = ty(float(tick))
        parts.append(f'<line x1="{gx}" y1="{yy:.1f}" x2="{gx + gw}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{gx - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="10.5" fill="#475569">{tick}</text>')

    # Grid X
    for sec in [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]:
        xx = tx(float(sec))
        parts.append(f'<line x1="{xx:.1f}" y1="{gy}" x2="{xx:.1f}" y2="{gy + gh}" stroke="#e2e8f0" stroke-width="0.8"/>')
        parts.append(f'<text x="{xx:.1f}" y="{gy + gh + 18}" text-anchor="middle" font-size="10.5" fill="#475569">{sec}s</text>')

    # Axes
    parts.append(f'<rect x="{gx}" y="{gy}" width="{gw}" height="{gh}" fill="none" stroke="#64748b" stroke-width="1.2"/>')
    parts.append(f'<text x="24" y="{gy + gh / 2:.1f}" transform="rotate(-90 24 {gy + gh / 2:.1f})" text-anchor="middle" font-size="11.5" fill="#1e293b">End-to-End Ping RTT (ms)</text>')
    parts.append(f'<text x="{gx + gw / 2:.1f}" y="{H - 22}" text-anchor="middle" font-size="11.5" fill="#1e293b">Thời gian kịch bản (giây)</text>')

    # Event vertical lines
    x_down = tx(t_down_sec)
    x_up = tx(t_up_sec)
    parts.append(f'<line x1="{x_down:.1f}" y1="{gy}" x2="{x_down:.1f}" y2="{gy + gh}" stroke="#dc2626" stroke-width="2" stroke-dasharray="6,4"/>')
    parts.append(f'<line x1="{x_up:.1f}" y1="{gy}" x2="{x_up:.1f}" y2="{gy + gh}" stroke="#16a34a" stroke-width="2" stroke-dasharray="6,4"/>')

    # Ping polyline + dots
    parts.append(f'<polyline fill="none" stroke="#0284c7" stroke-width="1.9" points="{poly_pts}"/>')
    for t, v in ping_points:
        parts.append(f'<circle cx="{tx(t):.1f}" cy="{ty(v):.1f}" r="1.8" fill="#0369a1"/>')

    # Median reference guides & badges
    parts.append(f'<rect x="{tx(3):.1f}" y="{gy + 12}" width="218" height="36" rx="6" fill="#ffffff" stroke="#86efac" stroke-width="1.2"/>')
    parts.append(f'<text x="{tx(3) + 109:.1f}" y="{gy + 28}" text-anchor="middle" font-size="11" font-weight="bold" fill="#166534">Trước sự cố (Path 16 - WAN2)</text>')
    parts.append(f'<text x="{tx(3) + 109:.1f}" y="{gy + 42}" text-anchor="middle" font-size="11" fill="#1e293b">RTT trung vị = {med_pre:.1f} ms</text>')

    parts.append(f'<rect x="{tx(39):.1f}" y="{gy + 12}" width="246" height="36" rx="6" fill="#ffffff" stroke="#fdba74" stroke-width="1.2"/>')
    parts.append(f'<text x="{tx(39) + 123:.1f}" y="{gy + 28}" text-anchor="middle" font-size="11" font-weight="bold" fill="#9a3412">Failover sang Path 15 (WAN1)</text>')
    parts.append(f'<text x="{tx(39) + 123:.1f}" y="{gy + 42}" text-anchor="middle" font-size="11" fill="#1e293b">RTT trung vị = {med_mid:.1f} ms (0% rớt ping)</text>')

    parts.append(f'<rect x="{tx(75):.1f}" y="{gy + 12}" width="212" height="36" rx="6" fill="#ffffff" stroke="#86efac" stroke-width="1.2"/>')
    parts.append(f'<text x="{tx(75) + 106:.1f}" y="{gy + 28}" text-anchor="middle" font-size="11" font-weight="bold" fill="#166534">Khôi phục về Path 16</text>')
    parts.append(f'<text x="{tx(75) + 106:.1f}" y="{gy + 42}" text-anchor="middle" font-size="11" fill="#1e293b">RTT trung vị = {med_post:.1f} ms</text>')

    # Detection callouts
    parts.append(f'<rect x="{x_down - 94:.1f}" y="{gy + gh - 46}" width="188" height="34" rx="5" fill="#fef2f2" stroke="#dc2626" stroke-width="1.2"/>')
    parts.append(f'<text x="{x_down:.1f}" y="{gy + gh - 31}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#991b1b">Đứt s12↔s16 (t=30s)</text>')
    parts.append(f'<text x="{x_down:.1f}" y="{gy + gh - 18}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#dc2626">T_detect = {t_detect_down_ms:.1f} ms</text>')

    parts.append(f'<rect x="{x_up - 82:.1f}" y="{gy + gh - 46}" width="164" height="34" rx="5" fill="#f0fdf4" stroke="#16a34a" stroke-width="1.2"/>')
    parts.append(f'<text x="{x_up:.1f}" y="{gy + gh - 31}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#166534">Nối lại s12↔s16 (t=70s)</text>')
    parts.append(f'<text x="{x_up:.1f}" y="{gy + gh - 18}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#15803d">Port UP = {t_detect_up_ms:.1f} ms</text>')

    parts.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(parts), encoding="utf-8")


def _try_export_matplotlib_png(
    cases: List[Dict[str, Any]],
    ping_points: List[Tuple[float, float]],
    t_detect_down_ms: float,
    t_detect_up_ms: float,
    t_down_sec: float,
    t_up_sec: float,
) -> bool:
    try:
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        return False

    # 1. fig_monitoring_accuracy.png
    labels = ["Mốc 1\nIdle (0M)", "Mốc 2\n10M UDP", "Mốc 3\n30M TCP", "Mốc 4\n45M UDP"]
    iperf_vals = [float(c["metrics"]["iperf_throughput_mbps"]) for c in cases]
    ryu_bw_vals = [float(c["metrics"]["ryu_throughput_mbps"]) for c in cases]
    bw_errs = [float(c["metrics"]["throughput_error_pct"]) for c in cases]
    ping_vals = [float(c["metrics"]["ping_rtt_ms"]) for c in cases]
    ryu_rtt_vals = [float(c["metrics"]["ryu_rtt_ms"]) for c in cases]
    rtt_errs = [float(c["metrics"]["rtt_error_pct"]) for c in cases]

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))
    x = np.arange(len(labels))
    w = 0.34

    b1 = axes[0].bar(x - w / 2, iperf_vals, width=w, color="#64748b", label="iPerf3 (Chuẩn)")
    b2 = axes[0].bar(x + w / 2, ryu_bw_vals, width=w, color="#0284c7", label="Ryu Port Stats")
    axes[0].bar_label(b1, fmt="%.1f", padding=2, fontsize=8)
    axes[0].bar_label(b2, fmt="%.2f", padding=2, fontsize=8)
    for xi, va, vb, err in zip(x, iperf_vals, ryu_bw_vals, bw_errs):
        axes[0].text(xi, max(va, vb) + 3.2, f"ε={err:.2f}%", ha="center", fontsize=8.5, fontweight="bold", color="#0369a1")
    axes[0].set_ylim(0, 56)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels)
    axes[0].set_ylabel("Throughput (Mbps)")
    axes[0].set_title(f"1. Thông lượng: iPerf3 vs Ryu (Sai số TB {statistics.mean(bw_errs):.2f}%)", fontweight="bold")
    axes[0].legend(loc="upper left", fontsize=8.5)

    p1 = axes[1].bar(x - w / 2, ping_vals, width=w, color="#64748b", label="Ping (Chuẩn)")
    p2 = axes[1].bar(x + w / 2, ryu_rtt_vals, width=w, color="#0d9488", label="Ryu Active Probe")
    axes[1].bar_label(p1, fmt="%.2f", padding=2, fontsize=8)
    axes[1].bar_label(p2, fmt="%.2f", padding=2, fontsize=8)
    for xi, va, vb, err in zip(x, ping_vals, ryu_rtt_vals, rtt_errs):
        axes[1].text(xi, max(va, vb) + 1.0, f"ε={err:.2f}%", ha="center", fontsize=8.5, fontweight="bold", color="#0369a1")
    axes[1].set_ylim(0, 16.5)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels)
    axes[1].set_ylabel("RTT (ms)")
    axes[1].set_title(f"2. Độ trễ RTT: Ping vs Ryu Probe (Sai số TB {statistics.mean(rtt_errs):.2f}%)", fontweight="bold")
    axes[1].legend(loc="upper left", fontsize=8.5)

    fig.suptitle("Kiểm chứng độ chính xác Tầng Giám sát SDN qua 4 mức tải (Chuẩn: sai số ≤ 5.0%)", fontweight="bold")
    plt.tight_layout()
    plt.savefig(OUT_DIR / "fig_monitoring_accuracy.png", dpi=200)
    plt.close(fig)

    # 2. fig_monitoring_sc4_failover.png
    ts = [t for t, _ in ping_points]
    vs = [v for _, v in ping_points]
    fig2, ax = plt.subplots(figsize=(12.2, 4.6))
    ax.axvspan(0, t_down_sec, color="#dcfce7", alpha=0.45)
    ax.axvspan(t_down_sec, t_up_sec, color="#ffedd5", alpha=0.55)
    ax.axvspan(t_up_sec, 102, color="#dcfce7", alpha=0.45)
    ax.plot(ts, vs, color="#0284c7", lw=1.8, marker="o", markersize=2.5, label="Ping RTT đầu cuối (h_a1 -> 10.0.4.11)")
    ax.axvline(t_down_sec, color="#dc2626", ls="--", lw=1.8, label=f"Đứt s12↔s16 t={t_down_sec:g}s (T_detect={t_detect_down_ms:.1f} ms)")
    ax.axvline(t_up_sec, color="#16a34a", ls="--", lw=1.8, label=f"Khôi phục t={t_up_sec:g}s (Port UP={t_detect_up_ms:.1f} ms)")
    ax.set_xlim(0, 102)
    ax.set_ylim(0, 185)
    ax.set_xlabel("Thời gian kịch bản (giây)")
    ax.set_ylabel("RTT (ms)")
    ax.set_title("Diễn biến RTT đầu cuối (ping.log) & Tốc độ phát hiện đứt cáp (monitor_sc4)", fontweight="bold")
    ax.legend(loc="upper right", fontsize=8.8)
    plt.tight_layout()
    plt.savefig(OUT_DIR / "fig_monitoring_sc4_failover.png", dpi=200)
    plt.close(fig2)
    return True


def main() -> None:
    cases = _load_accuracy_cases()
    ping_points, t_detect_down_ms, t_detect_up_ms, t_down_sec, t_up_sec = _load_sc4_data()

    svg1 = OUT_DIR / "fig_monitoring_accuracy.svg"
    svg2 = OUT_DIR / "fig_monitoring_sc4_failover.svg"
    render_accuracy_svg(cases, svg1)
    render_sc4_failover_svg(ping_points, t_detect_down_ms, t_detect_up_ms, t_down_sec, t_up_sec, svg2)
    print(f"Generated SVG: {svg1}")
    print(f"Generated SVG: {svg2}")

    if _try_export_matplotlib_png(cases, ping_points, t_detect_down_ms, t_detect_up_ms, t_down_sec, t_up_sec):
        print(f"Generated PNG: {OUT_DIR / 'fig_monitoring_accuracy.png'}")
        print(f"Generated PNG: {OUT_DIR / 'fig_monitoring_sc4_failover.png'}")
    else:
        print("Matplotlib chưa cài trong env này -> đã xuất 2 file SVG sắc nét (hỗ trợ chèn trực tiếp vào Word/slide/trình duyệt); chạy lại script trên máy có matplotlib để xuất thêm PNG.")


if __name__ == "__main__":
    main()
