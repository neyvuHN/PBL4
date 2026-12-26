'use client';

import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRightLeft,
  Check,
  Coins,
  Copy,
  FileText,
  Gauge,
  RotateCcw,
} from 'lucide-react';
import {
  ChartSeriesPoint,
  NetworkStatusPayload,
  OperationalConnectionState,
  ScaledPathDetail,
} from '@/types/network';

const MAX_CONTIGUOUS_STEP_SEC = 5.0;

export interface SessionKpiSummaryData {
  totalSamples: number;
  observedDurationSec: number;
  congestionThresholdRatio: number | null;
  congestionSamples: number;
  congestionDurationSec: number;
  congestionSharePct: number;
  rerouteCount: number;
  restoreCount: number;
  scaleUpCount: number;
  scaleDownCount: number;
  totalScaledMbpsProvisioned: number;
  scaledDurationSec: number;
  scaledMbpsSeconds: number;
  cumulativeScalingCostVnd: number | null;
  hasUnpricedScaling: boolean;
  avgLatencyMs: number | null;
  p95LatencyMs: number | null;
  avgPacketLossPct: number | null;
  activeMode: string | null;
}

function computeMedianPositiveStepSec(samples: ChartSeriesPoint[]): number {
  const deltas: number[] = [];
  for (let i = 1; i < samples.length; i += 1) {
    const prevMs = samples[i - 1].measuredAtMs;
    const currMs = samples[i].measuredAtMs;
    if (
      typeof prevMs === 'number' &&
      typeof currMs === 'number' &&
      Number.isFinite(prevMs) &&
      Number.isFinite(currMs)
    ) {
      const dt = (currMs - prevMs) / 1000;
      if (dt > 0 && dt <= MAX_CONTIGUOUS_STEP_SEC) {
        deltas.push(dt);
      }
    }
  }
  if (deltas.length === 0) {
    return 0;
  }
  deltas.sort((a, b) => a - b);
  const mid = Math.floor(deltas.length / 2);
  return deltas.length % 2 === 1 ? deltas[mid] : (deltas[mid - 1] + deltas[mid]) / 2;
}

function resolveSampleStepSec(
  samples: ChartSeriesPoint[],
  index: number,
  medianStepSec: number
): number {
  if (index === 0) {
    return medianStepSec;
  }
  const prevMs = samples[index - 1].measuredAtMs;
  const currMs = samples[index].measuredAtMs;
  if (
    typeof prevMs === 'number' &&
    typeof currMs === 'number' &&
    Number.isFinite(prevMs) &&
    Number.isFinite(currMs)
  ) {
    const dt = (currMs - prevMs) / 1000;
    if (dt > 0 && dt <= MAX_CONTIGUOUS_STEP_SEC) {
      return dt;
    }
  }
  return medianStepSec;
}

/**
 * Computes real session KPI metrics purely from observed telemetry samples (`chartHistory`)
 * and SSOT path pricing (`status.available_paths[*].scaling_cost_per_mbps`).
 * Zero mock data, zero hardcoded unit prices or fallback durations (Principles VIII, XI, XIII).
 */
export function computeSessionKpiSummary(
  history: ChartSeriesPoint[],
  status: NetworkStatusPayload | null
): SessionKpiSummaryData {
  const samples = history.filter(
    (pt) =>
      !pt.isDisconnectionMarker &&
      pt.actualBandwidth !== null &&
      Number.isFinite(pt.actualBandwidth)
  );

  const unitCostByPath = new Map<string, number>();
  for (const p of status?.available_paths ?? []) {
    if (
      typeof p.scaling_cost_per_mbps === 'number' &&
      Number.isFinite(p.scaling_cost_per_mbps) &&
      p.scaling_cost_per_mbps > 0
    ) {
      unitCostByPath.set(String(p.path_id), p.scaling_cost_per_mbps);
    }
  }

  let thresholdRatio: number | null =
    typeof status?.surge_threshold_ratio === 'number' &&
    Number.isFinite(status.surge_threshold_ratio)
      ? status.surge_threshold_ratio
      : null;

  if (samples.length === 0) {
    return {
      totalSamples: 0,
      observedDurationSec: 0,
      congestionThresholdRatio: thresholdRatio,
      congestionSamples: 0,
      congestionDurationSec: 0,
      congestionSharePct: 0,
      rerouteCount: 0,
      restoreCount: 0,
      scaleUpCount: 0,
      scaleDownCount: 0,
      totalScaledMbpsProvisioned: 0,
      scaledDurationSec: 0,
      scaledMbpsSeconds: 0,
      cumulativeScalingCostVnd: unitCostByPath.size > 0 ? 0 : null,
      hasUnpricedScaling: false,
      avgLatencyMs: null,
      p95LatencyMs: null,
      avgPacketLossPct: null,
      activeMode: status?.mode ?? null,
    };
  }

  const medianStepSec = computeMedianPositiveStepSec(samples);

  let observedDurationSec = 0;
  let congestionSamples = 0;
  let congestionDurationSec = 0;
  let rerouteCount = 0;
  let restoreCount = 0;
  let scaleUpCount = 0;
  let scaleDownCount = 0;
  let totalScaledMbpsProvisioned = 0;
  let scaledDurationSec = 0;
  let scaledMbpsSeconds = 0;
  let cumulativeCost = 0;
  let hasUnpricedScaling = false;

  const latencies: number[] = [];
  const losses: number[] = [];

  let prevRoutingState: string | null = null;
  let prevPathId: string | null = null;
  let prevScaledByPath = new Map<string, { baseline: number; effective: number }>();

  for (let i = 0; i < samples.length; i += 1) {
    const pt = samples[i];
    const dtSec = resolveSampleStepSec(samples, i, medianStepSec);
    observedDurationSec += dtSec;

    if (
      typeof pt.surgeThresholdRatio === 'number' &&
      Number.isFinite(pt.surgeThresholdRatio)
    ) {
      thresholdRatio = pt.surgeThresholdRatio;
    }

    const isCongested =
      pt.thresholdMbps !== null &&
      pt.thresholdMbps > 0 &&
      pt.actualBandwidth !== null &&
      pt.actualBandwidth >= pt.thresholdMbps;

    if (isCongested) {
      congestionSamples += 1;
      congestionDurationSec += dtSec;
    }

    const currRouting = String(pt.routingState ?? '').toUpperCase();
    const currPath = pt.activePathId ?? null;
    if (currRouting === 'STEERED') {
      if (
        prevRoutingState !== 'STEERED' ||
        (prevPathId && currPath && prevPathId !== currPath)
      ) {
        rerouteCount += 1;
      }
    } else if (prevRoutingState === 'STEERED' && currRouting === 'DEFAULT') {
      restoreCount += 1;
    }
    if (currRouting && currRouting !== 'IDLE') {
      prevRoutingState = currRouting;
      prevPathId = currPath;
    } else if (currRouting === 'IDLE') {
      prevRoutingState = 'IDLE';
      prevPathId = null;
    }

    const currentScaledList: ScaledPathDetail[] =
      Array.isArray(pt.scaledPaths) && pt.scaledPaths.length > 0
        ? pt.scaledPaths
        : pt.isScaled && typeof pt.effectiveCapacityMbps === 'number'
          ? [
              {
                path_id: currPath ?? 'scaled',
                baseline_capacity_mbps:
                  typeof pt.activePathCapacityMbps === 'number' &&
                  pt.activePathCapacityMbps < pt.effectiveCapacityMbps
                    ? pt.activePathCapacityMbps
                    : pt.effectiveCapacityMbps,
                effective_capacity_mbps: pt.effectiveCapacityMbps,
                scale_down_elapsed_sec: 0,
              },
            ]
          : [];

    const currentScaledMap = new Map<string, { baseline: number; effective: number }>();
    for (const sp of currentScaledList) {
      const pid = String(sp.path_id);
      currentScaledMap.set(pid, {
        baseline: Number(sp.baseline_capacity_mbps),
        effective: Number(sp.effective_capacity_mbps),
      });
    }

    currentScaledMap.forEach((currInfo, pid) => {
      const prevInfo = prevScaledByPath.get(pid);
      const prevEffective = prevInfo ? prevInfo.effective : currInfo.baseline;
      if (currInfo.effective > prevEffective + 1e-6) {
        scaleUpCount += 1;
        const deltaMbps = currInfo.effective - prevEffective;
        totalScaledMbpsProvisioned += deltaMbps;
        const unitCost = unitCostByPath.get(pid);
        if (unitCost !== undefined) {
          cumulativeCost += deltaMbps * unitCost;
        } else {
          hasUnpricedScaling = true;
        }
      }
    });

    prevScaledByPath.forEach((prevInfo, pid) => {
      const currInfo = currentScaledMap.get(pid);
      if (!currInfo || currInfo.effective < prevInfo.effective - 1e-6) {
        scaleDownCount += 1;
      }
    });

    if (currentScaledList.length > 0) {
      scaledDurationSec += dtSec;
      const tickAddedMbps = currentScaledList.reduce(
        (acc, sp) => acc + Math.max(0, sp.effective_capacity_mbps - sp.baseline_capacity_mbps),
        0
      );
      scaledMbpsSeconds += dtSec * tickAddedMbps;
    }

    prevScaledByPath = currentScaledMap;

    if (currRouting !== 'IDLE') {
      if (typeof pt.latencyMs === 'number' && Number.isFinite(pt.latencyMs)) {
        latencies.push(pt.latencyMs);
      }
      if (typeof pt.packetLossPct === 'number' && Number.isFinite(pt.packetLossPct)) {
        losses.push(pt.packetLossPct);
      }
    }
  }

  let avgLatencyMs: number | null = null;
  let p95LatencyMs: number | null = null;
  if (latencies.length > 0) {
    avgLatencyMs = latencies.reduce((a, b) => a + b, 0) / latencies.length;
    const sortedLat = [...latencies].sort((a, b) => a - b);
    const p95Idx = Math.min(sortedLat.length - 1, Math.max(0, Math.ceil(0.95 * sortedLat.length) - 1));
    p95LatencyMs = sortedLat[p95Idx];
  }

  const avgPacketLossPct =
    losses.length > 0 ? losses.reduce((a, b) => a + b, 0) / losses.length : null;

  const congestionSharePct =
    observedDurationSec > 0
      ? (congestionDurationSec / observedDurationSec) * 100
      : samples.length > 0
        ? (congestionSamples / samples.length) * 100
        : 0;

  const latestMode = samples[samples.length - 1]?.mode ?? status?.mode ?? null;

  return {
    totalSamples: samples.length,
    observedDurationSec,
    congestionThresholdRatio: thresholdRatio,
    congestionSamples,
    congestionDurationSec,
    congestionSharePct,
    rerouteCount,
    restoreCount,
    scaleUpCount,
    scaleDownCount,
    totalScaledMbpsProvisioned,
    scaledDurationSec,
    scaledMbpsSeconds,
    cumulativeScalingCostVnd:
      hasUnpricedScaling && cumulativeCost === 0
        ? null
        : unitCostByPath.size > 0 || cumulativeCost > 0
          ? cumulativeCost
          : null,
    hasUnpricedScaling,
    avgLatencyMs,
    p95LatencyMs,
    avgPacketLossPct,
    activeMode: latestMode,
  };
}

export function buildSessionReportMarkdown(
  kpi: SessionKpiSummaryData,
  status: NetworkStatusPayload | null
): string {
  const ratioLabel =
    kpi.congestionThresholdRatio !== null
      ? `${Math.round(kpi.congestionThresholdRatio * 100)}%`
      : 'Threshold';
  const vndFmt =
    kpi.cumulativeScalingCostVnd !== null
      ? `${new Intl.NumberFormat('vi-VN').format(Math.round(kpi.cumulativeScalingCostVnd))} VNĐ`
      : 'N/A';
  const pathsLabel =
    (status?.available_paths ?? [])
      .map((p) => `${p.label} (#${p.path_id}: ${p.capacity_mbps}M)`)
      .join(', ') || 'N/A';

  return [
    '# PBL4 SDN-AI Session KPI Report',
    `- Generated At: ${new Date().toISOString()}`,
    `- Orchestration Mode: ${kpi.activeMode ?? 'N/A'}`,
    `- Candidate Paths: ${pathsLabel}`,
    `- Observed Samples: ${kpi.totalSamples} (${kpi.observedDurationSec.toFixed(1)}s)`,
    `- Congestion Duration (>= ${ratioLabel}): ${kpi.congestionDurationSec.toFixed(1)}s (${kpi.congestionSamples} samples, ${kpi.congestionSharePct.toFixed(1)}%)`,
    `- Steering Actions: REROUTE = ${kpi.rerouteCount}, RESTORE = ${kpi.restoreCount}`,
    `- Bandwidth Scaling Actions: SCALE_UP = ${kpi.scaleUpCount}, SCALE_DOWN = ${kpi.scaleDownCount}`,
    `- Total Scaled Capacity Provisioned: +${kpi.totalScaledMbpsProvisioned.toFixed(1)} Mbps (Active ${kpi.scaledDurationSec.toFixed(1)}s, ${kpi.scaledMbpsSeconds.toFixed(1)} Mbps·s)`,
    `- Cumulative Estimated Scaling Cost: ${vndFmt}`,
    `- Latency (Avg / P95): ${kpi.avgLatencyMs !== null ? kpi.avgLatencyMs.toFixed(2) : 'N/A'} / ${kpi.p95LatencyMs !== null ? kpi.p95LatencyMs.toFixed(2) : 'N/A'} ms`,
    `- Avg Packet Loss: ${kpi.avgPacketLossPct !== null ? `${kpi.avgPacketLossPct.toFixed(2)}%` : 'N/A'}`,
  ].join('\n');
}

interface SessionKpiSummaryProps {
  history: ChartSeriesPoint[];
  status: NetworkStatusPayload | null;
  connectionState: OperationalConnectionState;
  onClearHistory?: () => void;
}

export function SessionKpiSummary({
  history,
  status,
  connectionState,
  onClearHistory,
}: SessionKpiSummaryProps) {
  const [copied, setCopied] = useState<boolean>(false);
  const kpi = useMemo(() => computeSessionKpiSummary(history, status), [history, status]);

  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' || connectionState === 'BACKEND_OFFLINE';

  const thresholdPctText =
    kpi.congestionThresholdRatio !== null
      ? `>= ${Math.round(kpi.congestionThresholdRatio * 100)}%`
      : '>= Threshold';

  const formattedCost =
    kpi.cumulativeScalingCostVnd !== null
      ? `${new Intl.NumberFormat('vi-VN').format(Math.round(kpi.cumulativeScalingCostVnd))} ₫`
      : kpi.scaleUpCount > 0
        ? 'Unpriced'
        : '0 ₫';

  const handleCopyReport = async () => {
    if (kpi.totalSamples === 0) return;
    const report = buildSessionReportMarkdown(kpi, status);
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(report);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }
    } catch (err) {
      console.warn('[SessionKpiSummary] Failed to copy report to clipboard:', err);
    }
  };

  const handleDownloadReport = () => {
    if (kpi.totalSamples === 0) return;
    const report = buildSessionReportMarkdown(kpi, status);
    const blob = new Blob([report], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `sdn-session-kpi-report-${stamp}.md`;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
  };

  return (
    <section
      className="noc-panel rounded-2xl p-4 flex flex-col gap-3"
      aria-label="Session KPI Summary"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FileText className="w-4 h-4 text-noc-accent" />
          <h3 className="text-sm font-bold text-noc-text">
            Session Economic & Technical KPI Summary
          </h3>
          <span className="text-[11px] font-mono text-noc-muted">
            {kpi.totalSamples > 0
              ? `(${kpi.observedDurationSec.toFixed(1)}s · ${kpi.totalSamples} samples${
                  kpi.activeMode ? ` · ${kpi.activeMode}` : ''
                })`
              : '(No session samples yet)'}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={kpi.totalSamples === 0}
            onClick={() => void handleCopyReport()}
            aria-label="Copy session KPI report"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold noc-card border border-noc-border text-noc-secondary hover:text-noc-text disabled:opacity-40"
          >
            {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
            {copied ? 'Copied' : 'Copy Report'}
          </button>
          <button
            type="button"
            disabled={kpi.totalSamples === 0}
            onClick={handleDownloadReport}
            aria-label="Export session KPI report"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold noc-card border border-noc-border text-noc-secondary hover:text-noc-text disabled:opacity-40"
          >
            <FileText className="w-3 h-3" />
            Export Report
          </button>
          {onClearHistory && (
            <button
              type="button"
              disabled={kpi.totalSamples === 0}
              onClick={onClearHistory}
              aria-label="Reset session KPI counters"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold noc-card border border-noc-border text-noc-secondary hover:text-noc-text disabled:opacity-40"
            >
              <RotateCcw className="w-3 h-3" />
              Reset Session
            </button>
          )}
        </div>
      </div>

      {isDisconnected && kpi.totalSamples === 0 ? (
        <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
          Backend disconnected — session KPIs will accumulate once live telemetry begins.
        </p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
          {/* KPI 1: Congestion Duration (>= threshold) */}
          <div className="noc-card rounded-xl p-3 flex flex-col justify-between gap-1.5">
            <div className="flex items-center justify-between text-[11px] text-noc-muted">
              <span className="font-semibold uppercase tracking-wider">
                Congestion ({thresholdPctText})
              </span>
              <AlertTriangle
                className={`w-3.5 h-3.5 ${
                  kpi.congestionSamples > 0 ? 'text-rose-400' : 'text-emerald-400'
                }`}
              />
            </div>
            <div className="text-xl font-bold font-mono text-noc-text">
              {kpi.totalSamples === 0 ? 'N/A' : `${kpi.congestionDurationSec.toFixed(1)}s`}
            </div>
            <div className="text-[11px] font-mono text-noc-muted">
              {kpi.totalSamples === 0
                ? '0 / 0 samples'
                : `${kpi.congestionSamples} / ${kpi.totalSamples} samples (${kpi.congestionSharePct.toFixed(1)}%)`}
            </div>
          </div>

          {/* KPI 2: REROUTE & SCALE_UP Counts */}
          <div className="noc-card rounded-xl p-3 flex flex-col justify-between gap-1.5">
            <div className="flex items-center justify-between text-[11px] text-noc-muted">
              <span className="font-semibold uppercase tracking-wider">
                REROUTE / SCALE_UP
              </span>
              <ArrowRightLeft className="w-3.5 h-3.5 text-purple-400" />
            </div>
            <div className="text-xl font-bold font-mono text-noc-text">
              {kpi.rerouteCount} <span className="text-noc-muted text-sm">/</span>{' '}
              {kpi.scaleUpCount}
            </div>
            <div className="text-[11px] font-mono text-noc-muted">
              RESTORE: {kpi.restoreCount} · SCALE_DOWN: {kpi.scaleDownCount}
            </div>
          </div>

          {/* KPI 3: Cumulative Estimated Scaling Cost */}
          <div className="noc-card rounded-xl p-3 flex flex-col justify-between gap-1.5">
            <div className="flex items-center justify-between text-[11px] text-noc-muted">
              <span className="font-semibold uppercase tracking-wider">
                Scaling Cost (VNĐ)
              </span>
              <Coins className="w-3.5 h-3.5 text-amber-400" />
            </div>
            <div className="text-xl font-bold font-mono text-noc-text truncate">
              {formattedCost}
            </div>
            <div className="text-[11px] font-mono text-noc-muted truncate">
              {kpi.totalScaledMbpsProvisioned > 0
                ? `+${kpi.totalScaledMbpsProvisioned.toFixed(0)} Mbps · ${kpi.scaledDurationSec.toFixed(1)}s active`
                : 'No SCALE_UP triggered'}
              {kpi.hasUnpricedScaling ? ' · missing unit price' : ''}
            </div>
          </div>

          {/* KPI 4: Avg / P95 Latency & Packet Loss */}
          <div className="noc-card rounded-xl p-3 flex flex-col justify-between gap-1.5">
            <div className="flex items-center justify-between text-[11px] text-noc-muted">
              <span className="font-semibold uppercase tracking-wider">
                RTT (Avg / P95) & Loss
              </span>
              <Gauge className="w-3.5 h-3.5 text-cyan-400" />
            </div>
            <div className="text-xl font-bold font-mono text-noc-text">
              {kpi.avgLatencyMs !== null ? `${kpi.avgLatencyMs.toFixed(1)}` : 'N/A'}{' '}
              <span className="text-noc-muted text-sm">/</span>{' '}
              {kpi.p95LatencyMs !== null ? `${kpi.p95LatencyMs.toFixed(1)} ms` : 'N/A'}
            </div>
            <div className="text-[11px] font-mono text-noc-muted">
              Avg Loss:{' '}
              {kpi.avgPacketLossPct !== null ? `${kpi.avgPacketLossPct.toFixed(2)}%` : 'N/A'}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
