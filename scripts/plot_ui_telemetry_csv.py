"""
Vẽ biểu đồ & thống kê nhanh trực tiếp từ file CSV xuất ra bởi nút "Export CSV" trên Web NOC
(ví dụ: logs/experiments/sdn-telemetry-history-*.csv) để phục vụ demo nhanh mà không cần RECORD_RUN.

Tính năng:
1. Hỗ trợ 1 file CSV (biểu đồ 2 tầng: Throughput/AI Forecast/Threshold + Latency/Loss)
   hoặc nhiều file CSV (--compare) để đối chứng nhiều Case cạnh nhau.
2. Tôn trọng cờ `is_ai_warmup` (và `predicted_mbps` rỗng): tự động ngắt nét đường AI Forecast
   ở pha warm-up, không vẽ đường đóng băng giả.
3. Xuất mặc định ra SVG thuần (zero-dependency, mở ngay trên trình duyệt/Word/PowerPoint)
   và tự động xuất thêm PNG 200 DPI nếu môi trường có cài `matplotlib`.
4. In tóm tắt các chỉ số KPI định lượng ra terminal.

Cách dùng nhanh:
  python3 scripts/plot_ui_telemetry_csv.py logs/experiments/sdn-telemetry-history-AI_warmup.csv
  python3 scripts/plot_ui_telemetry_csv.py file1.csv file2.csv --labels "Case 1" "Case 3" -o compare.svg
"""

from __future__ import annotations

import argparse
import csv
import html
import math
from pathlib import Path
import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if s == "" or s.lower() in ("none", "nan", "null"):
        return None
    try:
        num = float(s)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def _to_bool(val: Any) -> Optional[bool]:
    if val is None:
        return None
    s = str(val).strip().lower()
    if s in ("true", "1", "yes"):
        return True
    if s in ("false", "0", "no"):
        return False
    return None


def _parse_hhmmss_seconds(ts_str: str) -> Optional[float]:
    parts = ts_str.strip().split(":")
    if len(parts) != 3:
        return None
    try:
        h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
        return h * 3600.0 + m * 60.0 + s
    except ValueError:
        return None


def load_ui_csv(csv_path: Path, trim_idle: bool = True) -> List[Dict[str, Any]]:
    """Đọc CSV xuất từ TrafficChart Web NOC và dựng trục thời gian t_sec đơn điệu."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file CSV: {csv_path}")

    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"File CSV '{csv_path}' không có header.")
        required = {"timestamp", "actual_mbps"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise KeyError(
                f"File '{csv_path}' thiếu cột chuẩn của UI Export CSV: {sorted(missing)}. "
                f"(Các cột hiện có: {reader.fieldnames})"
            )
        raw_rows = list(reader)

    if not raw_rows:
        raise ValueError(f"File CSV '{csv_path}' không có dữ liệu.")

    # Lọc bỏ disconnection marker khỏi dải thời gian chính nhưng giữ lại vị trí nếu cần
    parsed: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows):
        is_disc = _to_bool(row.get("disconnection_marker")) or False
        if is_disc:
            continue
        actual = _to_float(row.get("actual_mbps"))
        pred = _to_float(row.get("predicted_mbps"))
        is_warmup = _to_bool(row.get("is_ai_warmup"))
        if is_warmup is True:
            pred = None
        thresh = _to_float(row.get("threshold_mbps"))
        lat = _to_float(row.get("latency_ms"))
        loss = _to_float(row.get("packet_loss_pct"))
        cap = _to_float(row.get("active_path_capacity_mbps"))
        eff_cap = _to_float(row.get("effective_capacity_mbps"))
        is_scaled = _to_bool(row.get("is_scaled")) or False
        parsed.append(
            {
                "idx": idx,
                "timestamp": str(row.get("timestamp", "")).strip(),
                "seq": _to_float(row.get("telemetry_seq")),
                "actual": actual,
                "predicted": pred,
                "is_warmup": bool(is_warmup) if is_warmup is not None else (pred is None),
                "threshold": thresh,
                "latency": lat,
                "loss": loss,
                "capacity": cap,
                "eff_capacity": eff_cap,
                "is_scaled": is_scaled,
                "mode": str(row.get("mode", "")).strip(),
                "path_id": str(row.get("active_path_id", "")).strip(),
                "routing_state": str(row.get("routing_state", "")).strip(),
                "scaling_action": str(row.get("last_scaling_action", "")).strip(),
            }
        )

    if not parsed:
        raise ValueError(f"File CSV '{csv_path}' chỉ có disconnection marker, không có mẫu đo hợp lệ.")

    # Cắt bỏ đoạn IDLE rỗng ở đầu & cuối để biểu đồ tập trung vào phiên chạy thật
    if trim_idle:
        active_indices = [
            i for i, r in enumerate(parsed)
            if (r["routing_state"] != "IDLE" and r["path_id"] != "IDLE")
            or ((r["actual"] or 0.0) > 0.0)
        ]
        if active_indices:
            lo = max(0, active_indices[0] - 2)
            hi = min(len(parsed), active_indices[-1] + 3)
            parsed = parsed[lo:hi]

    # Dựng trục thời gian t_sec: phân bổ đều các mẫu trùng HH:MM:SS trong cùng 1 giây
    raw_secs: List[Optional[float]] = [_parse_hhmmss_seconds(r["timestamp"]) for r in parsed]
    if all(s is not None for s in raw_secs):
        secs = [float(s) for s in raw_secs]  # type: ignore[arg-type]
        # Xử lý qua nửa đêm nếu có
        for i in range(1, len(secs)):
            while secs[i] < secs[i - 1] - 43200.0:
                secs[i] += 86400.0
        t0 = secs[0]
        rel = [s - t0 for s in secs]
        # Phân bổ sub-second cho các mẫu cùng nhãn HH:MM:SS
        i = 0
        while i < len(rel):
            j = i + 1
            while j < len(rel) and abs(rel[j] - rel[i]) < 1e-6:
                j += 1
            count = j - i
            if count > 1:
                next_t = rel[j] if j < len(rel) else (rel[i] + 1.0)
                span = min(1.0, max(0.5, next_t - rel[i]))
                for k in range(count):
                    rel[i + k] = rel[i] + (span * k / count)
            i = j
        t_vals = rel
    else:
        t_vals = [i * 0.5 for i in range(len(parsed))]

    for i, r in enumerate(parsed):
        r["t_sec"] = round(t_vals[i], 3)
        r["dt"] = round(max(0.0, min(5.0, t_vals[i] - t_vals[i - 1])), 3) if i > 0 else 0.5

    return parsed


def summarize_ui_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Tính các chỉ số tóm tắt nhanh từ chuỗi UI CSV."""
    duration_sec = float(rows[-1]["t_sec"] - rows[0]["t_sec"]) if len(rows) > 1 else 0.0
    actuals = [r["actual"] for r in rows if r["actual"] is not None]
    lats = [r["latency"] for r in rows if r["latency"] is not None]
    losses = [r["loss"] for r in rows if r["loss"] is not None]

    cong_sec = sum(
        r["dt"]
        for r in rows
        if r["actual"] is not None and r["threshold"] is not None and r["threshold"] > 0 and r["actual"] >= r["threshold"]
    )
    warmup_cnt = sum(1 for r in rows if r["is_warmup"])

    reroute_count = 0
    prev_active_path: Optional[str] = None
    for r in rows:
        pid = r["path_id"]
        if not pid or pid == "IDLE":
            continue
        if prev_active_path is not None and pid != prev_active_path:
            reroute_count += 1
        prev_active_path = pid

    scale_ups = 0
    scale_downs = 0
    prev_act = "NONE"
    for r in rows:
        act = r["scaling_action"] or "NONE"
        if act != prev_act:
            if act == "SCALE_UP":
                scale_ups += 1
            elif act == "SCALE_DOWN":
                scale_downs += 1
        prev_act = act

    lat_sorted = sorted(lats)
    p95_lat = lat_sorted[min(len(lat_sorted) - 1, int(0.95 * len(lat_sorted)))] if lat_sorted else None

    return {
        "samples": len(rows),
        "duration_sec": round(duration_sec, 1),
        "max_actual_mbps": round(max(actuals), 2) if actuals else 0.0,
        "mean_actual_mbps": round(statistics.mean(actuals), 2) if actuals else 0.0,
        "congestion_sec": round(cong_sec, 1),
        "warmup_samples": warmup_cnt,
        "reroutes": reroute_count,
        "scale_up_events": scale_ups,
        "scale_down_events": scale_downs,
        "mean_latency_ms": round(statistics.mean(lats), 1) if lats else None,
        "p95_latency_ms": round(p95_lat, 1) if p95_lat is not None else None,
        "mean_loss_pct": round(statistics.mean(losses), 2) if losses else None,
    }


def _nice_max(val: float, default: float = 50.0) -> float:
    if val <= 0:
        return default
    raw = val * 1.1
    step = 10.0 if raw <= 100 else (25.0 if raw <= 250 else 50.0)
    return math.ceil(raw / step) * step


def _build_segmented_polyline(
    xs: Sequence[float],
    ys: Sequence[Optional[float]],
    x_map: Any,
    y_map: Any,
) -> List[str]:
    """Chuyển chuỗi có thể chứa None thành danh sách đoạn SVG polyline (tự ngắt tại None)."""
    segments: List[List[str]] = []
    curr: List[str] = []
    for x, y in zip(xs, ys):
        if y is None or not math.isfinite(y):
            if len(curr) >= 2:
                segments.append(curr)
            curr = []
        else:
            curr.append(f"{x_map(x):.2f},{y_map(y):.2f}")
    if len(curr) >= 2:
        segments.append(curr)
    return [" ".join(seg) for seg in segments]


def render_single_svg(
    rows: Sequence[Dict[str, Any]],
    summary: Dict[str, Any],
    title: str,
    y_max_override: Optional[float] = None,
) -> str:
    """Sinh biểu đồ SVG 2 tầng chất lượng cao cho 1 file UI Export CSV (không phụ thuộc matplotlib)."""
    W, H = 1120, 620
    pad_l, pad_r = 72, 68
    p1_top, p1_bot = 82, 375
    p2_top, p2_bot = 425, 565
    plot_w = W - pad_l - pad_r

    t_vals = [float(r["t_sec"]) for r in rows]
    t_min, t_max = t_vals[0], max(t_vals[-1], t_vals[0] + 1.0)

    actuals = [r["actual"] for r in rows]
    preds = [r["predicted"] for r in rows]
    threshs = [r["threshold"] for r in rows]

    y_candidates = [v for v in (actuals + preds + threshs) if v is not None]
    y1_max = y_max_override if (y_max_override and y_max_override > 0) else _nice_max(max(y_candidates, default=50.0))

    def x_px(t: float) -> float:
        return pad_l + ((t - t_min) / (t_max - t_min)) * plot_w

    def y1_px(v: float) -> float:
        v_clamped = max(0.0, min(v, y1_max))
        return p1_bot - (v_clamped / y1_max) * (p1_bot - p1_top)

    out: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>',
        '  .title { font: 700 16px "Segoe UI", Arial, sans-serif; fill: #0f172a; }',
        '  .subtitle { font: 500 11.5px "Segoe UI", Arial, sans-serif; fill: #475569; }',
        '  .axis-lbl { font: 600 11px "Segoe UI", Arial, sans-serif; fill: #334155; }',
        '  .tick { font: 400 10px "Segoe UI", Arial, sans-serif; fill: #475569; }',
        '  .legend { font: 500 11px "Segoe UI", Arial, sans-serif; fill: #1e293b; }',
        '  .ann { font: 700 9.5px "Segoe UI", Arial, sans-serif; fill: #0f172a; }',
        '  .ann-scale { font: 700 9.5px "Segoe UI", Arial, sans-serif; fill: #047857; }',
        '</style>',
        f'<text x="{pad_l}" y="28" class="title">{html.escape(title)}</text>',
        (
            f'<text x="{pad_l}" y="46" class="subtitle">'
            f'Duration: {summary["duration_sec"]}s | Max BW: {summary["max_actual_mbps"]} Mbps | '
            f'Congestion: {summary["congestion_sec"]}s | Reroutes: {summary["reroutes"]} | '
            f'Scale Up/Down: {summary["scale_up_events"]}/{summary["scale_down_events"]} | '
            f'Lat Mean/P95: {summary["mean_latency_ms"] or "N/A"}/{summary["p95_latency_ms"] or "N/A"} ms | '
            f'Warmup pts: {summary["warmup_samples"]}</text>'
        ),
    ]

    # Legend hàng ngang
    lg_y = 66
    out.extend(
        [
            f'<line x1="{pad_l}" y1="{lg_y - 4}" x2="{pad_l + 22}" y2="{lg_y - 4}" stroke="#2563eb" stroke-width="2.4"/>',
            f'<text x="{pad_l + 28}" y="{lg_y}" class="legend">Actual BW (Mbps)</text>',
            f'<line x1="{pad_l + 150}" y1="{lg_y - 4}" x2="{pad_l + 172}" y2="{lg_y - 4}" stroke="#7c3aed" stroke-width="2.0" stroke-dasharray="5,4"/>',
            f'<text x="{pad_l + 178}" y="{lg_y}" class="legend">AI Forecast T+2s (ngắt khi warm-up)</text>',
            f'<line x1="{pad_l + 405}" y1="{lg_y - 4}" x2="{pad_l + 427}" y2="{lg_y - 4}" stroke="#dc2626" stroke-width="1.8" stroke-dasharray="6,3"/>',
            f'<text x="{pad_l + 433}" y="{lg_y}" class="legend">Threshold (85%)</text>',
            f'<rect x="{pad_l + 545}" y="{lg_y - 10}" width="14" height="10" fill="#ef4444" fill-opacity="0.25" stroke="#ef4444" stroke-width="0.6"/>',
            f'<text x="{pad_l + 565}" y="{lg_y}" class="legend">Congestion</text>',
            f'<line x1="{pad_l + 650}" y1="{lg_y - 4}" x2="{pad_l + 672}" y2="{lg_y - 4}" stroke="#334155" stroke-width="1.2" stroke-dasharray="2,3"/>',
            f'<text x="{pad_l + 678}" y="{lg_y}" class="legend">Path Switch</text>',
            f'<line x1="{pad_l + 770}" y1="{lg_y - 4}" x2="{pad_l + 792}" y2="{lg_y - 4}" stroke="#059669" stroke-width="1.4" stroke-dasharray="6,2,2,2"/>',
            f'<text x="{pad_l + 798}" y="{lg_y}" class="legend">Scale Up/Down</text>',
        ]
    )

    # Khung Panel 1 + lưới
    out.append(f'<rect x="{pad_l}" y="{p1_top}" width="{plot_w}" height="{p1_bot - p1_top}" fill="#f8fafc" stroke="#cbd5e1"/>')
    for k in range(6):
        val = (y1_max / 5.0) * k
        yy = y1_px(val)
        out.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{pad_l + plot_w}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{pad_l - 8}" y="{yy + 3.5:.1f}" text-anchor="end" class="tick">{val:.0f}</text>')
    out.append(f'<text x="18" y="{(p1_top + p1_bot) / 2:.1f}" transform="rotate(-90 18 {(p1_top + p1_bot) / 2:.1f})" text-anchor="middle" class="axis-lbl">Bandwidth (Mbps)</text>')

    # Lưới thời gian chung cho cả 2 panel
    n_xticks = 8
    for k in range(n_xticks + 1):
        tv = t_min + (t_max - t_min) * k / n_xticks
        xx = x_px(tv)
        out.append(f'<line x1="{xx:.1f}" y1="{p1_top}" x2="{xx:.1f}" y2="{p1_bot}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<line x1="{xx:.1f}" y1="{p2_top}" x2="{xx:.1f}" y2="{p2_bot}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{xx:.1f}" y="{p2_bot + 16}" text-anchor="middle" class="tick">{tv:.0f}s</text>')

    # Vùng tô đỏ nghẽn (actual >= threshold)
    cong_poly: List[str] = []
    i = 0
    while i < len(rows):
        r = rows[i]
        is_c = r["actual"] is not None and r["threshold"] is not None and r["threshold"] > 0 and r["actual"] >= r["threshold"]
        if not is_c:
            i += 1
            continue
        j = i
        top_pts: List[str] = []
        bot_pts: List[str] = []
        while j < len(rows):
            rj = rows[j]
            cj = rj["actual"] is not None and rj["threshold"] is not None and rj["threshold"] > 0 and rj["actual"] >= rj["threshold"]
            if not cj:
                break
            xx = x_px(rj["t_sec"])
            top_pts.append(f"{xx:.2f},{y1_px(rj['actual']):.2f}")
            bot_pts.append(f"{xx:.2f},{y1_px(rj['threshold']):.2f}")
            j += 1
        if len(top_pts) >= 2:
            cong_poly.append(" ".join(top_pts + list(reversed(bot_pts))))
        i = j
    for poly in cong_poly:
        out.append(f'<polygon points="{poly}" fill="#ef4444" fill-opacity="0.22"/>')

    # Đường Actual BW (area + line)
    for seg in _build_segmented_polyline(t_vals, actuals, x_px, y1_px):
        pts_list = seg.split(" ")
        first_x = pts_list[0].split(",")[0]
        last_x = pts_list[-1].split(",")[0]
        area_pts = f"{first_x},{p1_bot:.2f} {seg} {last_x},{p1_bot:.2f}"
        out.append(f'<polygon points="{area_pts}" fill="#2563eb" fill-opacity="0.09"/>')
        out.append(f'<polyline points="{seg}" fill="none" stroke="#2563eb" stroke-width="2.1"/>')

    # Đường Threshold (85%)
    for seg in _build_segmented_polyline(t_vals, threshs, x_px, y1_px):
        out.append(f'<polyline points="{seg}" fill="none" stroke="#dc2626" stroke-width="1.6" stroke-dasharray="6,3"/>')

    # Đường AI Forecast (tự ngắt tại None / warm-up)
    for seg in _build_segmented_polyline(t_vals, preds, x_px, y1_px):
        out.append(f'<polyline points="{seg}" fill="none" stroke="#7c3aed" stroke-width="1.9" stroke-dasharray="5,4"/>')

    # Đánh dấu chuyển tuyến & scaling
    prev_pid: Optional[str] = None
    last_label_x = -999.0
    for r in rows:
        pid = r["path_id"]
        if not pid or pid == "IDLE":
            continue
        if prev_pid is not None and pid != prev_pid:
            xx = x_px(r["t_sec"])
            out.append(f'<line x1="{xx:.1f}" y1="{p1_top}" x2="{xx:.1f}" y2="{p1_bot}" stroke="#334155" stroke-width="1.1" stroke-dasharray="2,3"/>')
            yy_lbl = p1_top + 14 if (xx - last_label_x) > 48 else p1_top + 28
            out.append(f'<text x="{xx + 3:.1f}" y="{yy_lbl}" class="ann">→P{html.escape(pid)}</text>')
            last_label_x = xx
        prev_pid = pid

    prev_act = "NONE"
    for r in rows:
        act = r["scaling_action"] or "NONE"
        if act != prev_act and act in ("SCALE_UP", "SCALE_DOWN"):
            xx = x_px(r["t_sec"])
            out.append(f'<line x1="{xx:.1f}" y1="{p1_top}" x2="{xx:.1f}" y2="{p1_bot}" stroke="#059669" stroke-width="1.3" stroke-dasharray="6,2,2,2"/>')
            out.append(f'<text x="{xx + 3:.1f}" y="{p1_top + 42}" class="ann-scale">{html.escape(act)}</text>')
        prev_act = act

    # Panel 2: Latency (ms) & Packet Loss (%)
    out.append(f'<rect x="{pad_l}" y="{p2_top}" width="{plot_w}" height="{p2_bot - p2_top}" fill="#f8fafc" stroke="#cbd5e1"/>')
    lats = [r["latency"] for r in rows]
    losses = [r["loss"] for r in rows]
    valid_lats = [v for v in lats if v is not None]
    y2_max = _nice_max(max(valid_lats, default=100.0), default=100.0)
    loss_max = 100.0

    def y2_px(v: float) -> float:
        return p2_bot - (max(0.0, min(v, y2_max)) / y2_max) * (p2_bot - p2_top)

    def y_loss_px(v: float) -> float:
        return p2_bot - (max(0.0, min(v, loss_max)) / loss_max) * (p2_bot - p2_top)

    for k in range(5):
        lv = (y2_max / 4.0) * k
        yy = y2_px(lv)
        out.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{pad_l + plot_w}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{pad_l - 8}" y="{yy + 3.5:.1f}" text-anchor="end" class="tick">{lv:.0f}</text>')
        pv = (loss_max / 4.0) * k
        out.append(f'<text x="{pad_l + plot_w + 8}" y="{yy + 3.5:.1f}" text-anchor="start" class="tick">{pv:.0f}%</text>')

    out.append(f'<text x="18" y="{(p2_top + p2_bot) / 2:.1f}" transform="rotate(-90 18 {(p2_top + p2_bot) / 2:.1f})" text-anchor="middle" class="axis-lbl">Latency (ms)</text>')
    out.append(f'<text x="{W - 14}" y="{(p2_top + p2_bot) / 2:.1f}" transform="rotate(90 {W - 14} {(p2_top + p2_bot) / 2:.1f})" text-anchor="middle" class="axis-lbl">Loss (%)</text>')

    for seg in _build_segmented_polyline(t_vals, lats, x_px, y2_px):
        out.append(f'<polyline points="{seg}" fill="none" stroke="#d97706" stroke-width="1.8"/>')
    for seg in _build_segmented_polyline(t_vals, losses, x_px, y_loss_px):
        out.append(f'<polyline points="{seg}" fill="none" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="3,3"/>')

    out.append(f'<text x="{pad_l}" y="{p2_top - 6}" class="legend">Latency (vàng cam, trục trái) &amp; Packet Loss % (đỏ nét đứt, trục phải)</text>')
    out.append(f'<text x="{pad_l + plot_w / 2:.1f}" y="{H - 12}" text-anchor="middle" class="axis-lbl">Thời gian phiên chạy (giây)</text>')
    out.append('</svg>')
    return "\n".join(out)


def render_compare_svg(
    datasets: Sequence[Tuple[str, Sequence[Dict[str, Any]], Dict[str, Any]]],
    title: str,
    y_max_override: Optional[float] = None,
) -> str:
    """Sinh biểu đồ SVG xếp tầng so sánh nhiều file UI Export CSV cạnh nhau."""
    W = 1120
    pad_l, pad_r, top_hdr, panel_h, gap, bot_pad = 72, 36, 78, 175, 42, 42
    n = len(datasets)
    H = top_hdr + n * panel_h + max(0, n - 1) * gap + bot_pad
    plot_w = W - pad_l - pad_r

    t_max = max(max((float(r["t_sec"]) for r in rows), default=1.0) for _, rows, _ in datasets)
    all_vals = [
        v
        for _, rows, _ in datasets
        for r in rows
        for v in (r["actual"], r["predicted"], r["threshold"])
        if v is not None
    ]
    y_max = y_max_override if (y_max_override and y_max_override > 0) else _nice_max(max(all_vals, default=50.0))
    colors = ["#64748b", "#d97706", "#0284c7", "#7c3aed", "#059669"]

    out: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>',
        '  .title { font: 700 16px "Segoe UI", Arial, sans-serif; fill: #0f172a; }',
        '  .panel-title { font: 700 12px "Segoe UI", Arial, sans-serif; fill: #0f172a; }',
        '  .subtitle { font: 500 10.5px "Segoe UI", Arial, sans-serif; fill: #475569; }',
        '  .tick { font: 400 10px "Segoe UI", Arial, sans-serif; fill: #475569; }',
        '  .axis-lbl { font: 600 11px "Segoe UI", Arial, sans-serif; fill: #334155; }',
        '</style>',
        f'<text x="{pad_l}" y="30" class="title">{html.escape(title)}</text>',
        f'<text x="{pad_l}" y="50" class="subtitle">So sánh {n} file UI Export CSV (tự ngắt đường AI Forecast ở pha is_ai_warmup)</text>',
    ]

    for idx, (label, rows, summ) in enumerate(datasets):
        p_top = top_hdr + idx * (panel_h + gap)
        p_bot = p_top + panel_h
        col = colors[idx % len(colors)]

        def x_px(t: float) -> float:
            return pad_l + (t / max(t_max, 1.0)) * plot_w

        def y_px(v: float) -> float:
            return p_bot - (max(0.0, min(v, y_max)) / y_max) * panel_h

        out.append(
            f'<text x="{pad_l}" y="{p_top - 8}" class="panel-title">{html.escape(label)} '
            f'<tspan class="subtitle">— Max {summ["max_actual_mbps"]} Mbps | Nghẽn {summ["congestion_sec"]}s | '
            f'Reroute {summ["reroutes"]} | Lat P95 {summ["p95_latency_ms"] or "N/A"} ms</tspan></text>'
        )
        out.append(f'<rect x="{pad_l}" y="{p_top}" width="{plot_w}" height="{panel_h}" fill="#f8fafc" stroke="#cbd5e1"/>')
        for k in range(5):
            yv = (y_max / 4.0) * k
            yy = y_px(yv)
            out.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{pad_l + plot_w}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
            out.append(f'<text x="{pad_l - 8}" y="{yy + 3.5:.1f}" text-anchor="end" class="tick">{yv:.0f}</text>')

        t_vals = [float(r["t_sec"]) for r in rows]
        for seg in _build_segmented_polyline(t_vals, [r["actual"] for r in rows], x_px, y_px):
            out.append(f'<polyline points="{seg}" fill="none" stroke="{col}" stroke-width="2.0"/>')
        for seg in _build_segmented_polyline(t_vals, [r["threshold"] for r in rows], x_px, y_px):
            out.append(f'<polyline points="{seg}" fill="none" stroke="#dc2626" stroke-width="1.3" stroke-dasharray="5,3"/>')
        for seg in _build_segmented_polyline(t_vals, [r["predicted"] for r in rows], x_px, y_px):
            out.append(f'<polyline points="{seg}" fill="none" stroke="#0f172a" stroke-width="1.3" stroke-dasharray="3,3" stroke-opacity="0.75"/>')

        if idx == n - 1:
            for k in range(9):
                tv = t_max * k / 8.0
                xx = x_px(tv)
                out.append(f'<text x="{xx:.1f}" y="{p_bot + 16}" text-anchor="middle" class="tick">{tv:.0f}s</text>')

    out.append(f'<text x="{pad_l + plot_w / 2:.1f}" y="{H - 10}" text-anchor="middle" class="axis-lbl">Thời gian (giây)</text>')
    out.append('</svg>')
    return "\n".join(out)


def _try_export_png_with_matplotlib(
    datasets: Sequence[Tuple[str, Sequence[Dict[str, Any]], Dict[str, Any]]],
    png_path: Path,
    title: str,
    y_max_override: Optional[float] = None,
) -> bool:
    """Xuất thêm PNG 200 DPI nếu môi trường có cài matplotlib."""
    try:
        import matplotlib.pyplot as plt  # type: ignore[import-not-found]
    except ImportError:
        return False

    if len(datasets) == 1:
        _, rows, summ = datasets[0]
        t = [r["t_sec"] for r in rows]
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12.5, 6.8), sharex=True, gridspec_kw={"height_ratios": [2.2, 1.0]})
        ax1.plot(t, [r["actual"] for r in rows], color="#2563eb", lw=1.8, label="Actual BW (Mbps)")
        ax1.plot(
            t,
            [float("nan") if r["predicted"] is None else r["predicted"] for r in rows],
            color="#7c3aed",
            ls="--",
            lw=1.5,
            label="AI Forecast T+2s",
        )
        ax1.plot(
            t,
            [float("nan") if r["threshold"] is None else r["threshold"] for r in rows],
            color="#dc2626",
            ls=":",
            lw=1.4,
            label="Threshold (85%)",
        )
        if y_max_override and y_max_override > 0:
            ax1.set_ylim(0, y_max_override)
        ax1.set_ylabel("Mbps")
        ax1.set_title(
            f"{title}\n(Max {summ['max_actual_mbps']} Mbps | Congestion {summ['congestion_sec']}s | "
            f"Reroutes {summ['reroutes']} | Scale Up/Down {summ['scale_up_events']}/{summ['scale_down_events']})",
            fontsize=11,
            fontweight="bold",
        )
        ax1.grid(alpha=0.25)
        ax1.legend(loc="upper left", ncol=3, fontsize=9)

        ax2.plot(t, [float("nan") if r["latency"] is None else r["latency"] for r in rows], color="#d97706", lw=1.4, label="Latency (ms)")
        ax2.set_ylabel("Latency (ms)")
        ax2.set_xlabel("Thời gian (giây)")
        ax2.grid(alpha=0.25)
        plt.tight_layout()
        fig.savefig(png_path, dpi=200)
        plt.close(fig)
        return True

    colors = ["#64748b", "#d97706", "#0284c7", "#7c3aed", "#059669"]
    fig, axes = plt.subplots(len(datasets), 1, figsize=(12.5, 3.0 * len(datasets)), sharex=True, sharey=True)
    if len(datasets) == 1:
        axes = [axes]
    for idx, (ax, (label, rows, summ)) in enumerate(zip(axes, datasets)):
        t = [r["t_sec"] for r in rows]
        ax.plot(t, [r["actual"] for r in rows], color=colors[idx % len(colors)], lw=1.6, label="Actual BW")
        ax.plot(
            t,
            [float("nan") if r["predicted"] is None else r["predicted"] for r in rows],
            color="#0f172a",
            ls="-.",
            lw=1.1,
            alpha=0.75,
            label="AI Forecast",
        )
        ax.plot(
            t,
            [float("nan") if r["threshold"] is None else r["threshold"] for r in rows],
            color="#dc2626",
            ls="--",
            lw=1.2,
            label="Threshold (85%)",
        )
        if y_max_override and y_max_override > 0:
            ax.set_ylim(0, y_max_override)
        ax.set_title(f"{label} — Nghẽn {summ['congestion_sec']}s | Reroute {summ['reroutes']}", loc="left", fontsize=10, fontweight="bold")
        ax.set_ylabel("Mbps")
        ax.grid(alpha=0.25)
    axes[-1].set_xlabel("Thời gian (giây)")
    fig.suptitle(title, fontsize=12.5, fontweight="bold")
    plt.tight_layout()
    fig.savefig(png_path, dpi=200)
    plt.close(fig)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Vẽ biểu đồ nhanh từ file CSV xuất ra bởi Web NOC (Export CSV)")
    parser.add_argument("csv_files", nargs="+", help="1 hoặc nhiều đường dẫn file CSV xuất từ giao diện Web NOC")
    parser.add_argument("--labels", nargs="*", default=None, help="Nhãn tương ứng khi so sánh nhiều file CSV")
    parser.add_argument("-o", "--output", default=None, help="Đường dẫn file ảnh SVG đầu ra (mặc định lưu cùng tên cạnh CSV)")
    parser.add_argument("--title", default=None, help="Tiêu đề biểu đồ")
    parser.add_argument("--y-max", type=float, default=None, help="Cố định trần trục Y Mbps (vd: 170 để cắt gai spike)")
    parser.add_argument("--no-trim-idle", action="store_true", help="Giữ nguyên toàn bộ phần IDLE đầu/cuối")
    args = parser.parse_args()

    csv_paths = [Path(p).resolve() for p in args.csv_files]
    labels = list(args.labels) if args.labels else [p.stem for p in csv_paths]
    if len(labels) < len(csv_paths):
        labels.extend(p.stem for p in csv_paths[len(labels) :])

    datasets: List[Tuple[str, List[Dict[str, Any]], Dict[str, Any]]] = []
    for label, path in zip(labels, csv_paths):
        rows = load_ui_csv(path, trim_idle=not args.no_trim_idle)
        summ = summarize_ui_rows(rows)
        datasets.append((label, rows, summ))

    if args.output:
        svg_path = Path(args.output).resolve()
        if svg_path.suffix.lower() != ".svg":
            svg_path = svg_path.with_suffix(".svg")
    else:
        svg_path = csv_paths[0].with_suffix(".svg") if len(csv_paths) == 1 else csv_paths[0].with_name("ui_csv_comparison.svg")
    svg_path.parent.mkdir(parents=True, exist_ok=True)

    title = args.title or (
        f"Web NOC Telemetry: {csv_paths[0].name}" if len(csv_paths) == 1 else f"Web NOC Comparison ({len(csv_paths)} runs)"
    )

    svg_text = (
        render_single_svg(datasets[0][1], datasets[0][2], title=title, y_max_override=args.y_max)
        if len(datasets) == 1
        else render_compare_svg(datasets, title=title, y_max_override=args.y_max)
    )
    svg_path.write_text(svg_text, encoding="utf-8")

    png_path = svg_path.with_suffix(".png")
    png_ok = _try_export_png_with_matplotlib(datasets, png_path, title=title, y_max_override=args.y_max)

    print(f"\n[Plot UI CSV] Đã xuất SVG: {svg_path}")
    if png_ok:
        print(f"[Plot UI CSV] Đã xuất PNG: {png_path}")
    print("-" * 100)
    print(f"{'Dataset':<36} | {'Samples':>7} | {'Dur(s)':>6} | {'Max(M)':>7} | {'Cong(s)':>7} | {'Reroute':>7} | {'Scale U/D':>9} | {'Lat P95':>8}")
    print("-" * 100)
    for label, _, summ in datasets:
        p95 = f"{summ['p95_latency_ms']:.1f}" if summ["p95_latency_ms"] is not None else "N/A"
        print(
            f"{label[:36]:<36} | {summ['samples']:>7} | {summ['duration_sec']:>6.1f} | "
            f"{summ['max_actual_mbps']:>7.2f} | {summ['congestion_sec']:>7.1f} | "
            f"{summ['reroutes']:>7} | {summ['scale_up_events']:>4}/{summ['scale_down_events']:<4} | {p95:>8}"
        )


if __name__ == "__main__":
    main()
