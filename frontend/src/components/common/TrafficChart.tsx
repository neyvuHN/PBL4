'use client';

import React, { useMemo, useState } from 'react';
import {
  CategoryScale,
  ChartData,
  Chart as ChartJS,
  ChartOptions,
  Filler,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Title,
  Tooltip,
} from 'chart.js';
import { Line } from 'react-chartjs-2';
import { Download, Pause, PauseCircle, Play, Trash2, TrendingUp } from 'lucide-react';
import {
  ChartSeriesPoint,
  NetworkStatusPayload,
  OperationalConnectionState,
  ThemeMode,
} from '@/types/network';

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler
);

const RECENT_WINDOW_POINTS = 120;

function escapeCsvCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined) {
    return '';
  }
  const str = String(value);
  if (str.includes(',') || str.includes('"') || str.includes('\n')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function buildTelemetryCsv(points: ChartSeriesPoint[]): string {
  const header = [
    'timestamp',
    'telemetry_seq',
    'actual_mbps',
    'predicted_mbps',
    'is_ai_warmup',
    'threshold_mbps',
    'latency_ms',
    'packet_loss_pct',
    'active_path_capacity_mbps',
    'mode',
    'active_path_id',
    'routing_state',
    'is_scaled',
    'effective_capacity_mbps',
    'last_scaling_action',
    'disconnection_marker',
  ].join(',');

  const rows = points.map((pt) =>
    [
      escapeCsvCell(pt.timestamp),
      escapeCsvCell(pt.telemetrySeq ?? ''),
      escapeCsvCell(pt.actualBandwidth ?? ''),
      escapeCsvCell(pt.predictedBandwidth ?? ''),
      escapeCsvCell(
        pt.isAiWarmup === null || pt.isAiWarmup === undefined ? '' : pt.isAiWarmup ? 'true' : 'false'
      ),
      escapeCsvCell(pt.thresholdMbps ?? ''),
      escapeCsvCell(pt.latencyMs ?? ''),
      escapeCsvCell(pt.packetLossPct ?? ''),
      escapeCsvCell(pt.activePathCapacityMbps ?? ''),
      escapeCsvCell(pt.mode ?? ''),
      escapeCsvCell(pt.activePathId ?? ''),
      escapeCsvCell(pt.routingState ?? ''),
      escapeCsvCell(
        pt.isScaled === null || pt.isScaled === undefined ? '' : pt.isScaled ? 'true' : 'false'
      ),
      escapeCsvCell(pt.effectiveCapacityMbps ?? ''),
      escapeCsvCell(pt.lastScalingAction ?? ''),
      escapeCsvCell(pt.isDisconnectionMarker ? 'true' : 'false'),
    ].join(',')
  );

  return [header, ...rows].join('\n');
}

export function resolveSuggestedChartMax(
  status: NetworkStatusPayload | null | undefined,
  points: ChartSeriesPoint[]
): number | undefined {
  let maxVal = 0;
  if (
    typeof status?.active_path_capacity_mbps === 'number' &&
    Number.isFinite(status.active_path_capacity_mbps) &&
    status.active_path_capacity_mbps > maxVal
  ) {
    maxVal = status.active_path_capacity_mbps;
  }

  for (const p of status?.available_paths ?? []) {
    if (typeof p.capacity_mbps === 'number' && Number.isFinite(p.capacity_mbps) && p.capacity_mbps > maxVal) {
      maxVal = p.capacity_mbps;
    }
  }

  for (const pt of points) {
    for (const v of [pt.actualBandwidth, pt.predictedBandwidth, pt.thresholdMbps]) {
      if (typeof v === 'number' && Number.isFinite(v) && v > maxVal) {
        maxVal = v;
      }
    }
  }

  return maxVal > 0 ? maxVal : undefined;
}

interface TrafficChartProps {
  history: ChartSeriesPoint[];
  connectionState: OperationalConnectionState;
  theme: ThemeMode;
  heightClass?: string;
  forecastHorizonSeconds?: number | null;
  status?: NetworkStatusPayload | null;
  onClearHistory?: () => void;
}

export function TrafficChart({
  history,
  connectionState,
  theme,
  heightClass = 'h-[280px]',
  forecastHorizonSeconds = null,
  status = null,
  onClearHistory,
}: TrafficChartProps) {
  const [pausedSnapshot, setPausedSnapshot] = useState<ChartSeriesPoint[] | null>(null);
  const [showRecentOnly, setShowRecentOnly] = useState<boolean>(false);

  const isPaused = pausedSnapshot !== null;
  const activeHistory = isPaused ? pausedSnapshot : history;
  const displayedHistory = useMemo(
    () =>
      showRecentOnly && activeHistory.length > RECENT_WINDOW_POINTS
        ? activeHistory.slice(-RECENT_WINDOW_POINTS)
        : activeHistory,
    [activeHistory, showRecentOnly]
  );

  const forecastSeriesLabel =
    typeof forecastHorizonSeconds === 'number' && forecastHorizonSeconds > 0
      ? `AI Forecast T+${forecastHorizonSeconds}s (Mbps)`
      : 'AI Forecast (Mbps)';

  const isLight = theme === 'light';
  const hasDisconnectMarker = displayedHistory.some((pt) => pt.isDisconnectionMarker);
  const isFrozen =
    hasDisconnectMarker &&
    (connectionState === 'BACKEND_OFFLINE' || connectionState === 'BACKEND_CONFIG_ERROR');

  const labels = useMemo(
    () =>
      displayedHistory.map((pt) =>
        pt.isDisconnectionMarker ? `${pt.timestamp} (DISCONNECTED)` : pt.timestamp
      ),
    [displayedHistory]
  );

  const data: ChartData<'line'> = useMemo(
    () => ({
      labels,
      datasets: [
        {
          label: 'Actual Bandwidth (Mbps)',
          data: displayedHistory.map((pt) => pt.actualBandwidth),
          borderColor: isLight ? '#2563eb' : '#3b82f6',
          backgroundColor: isLight ? 'rgba(37, 99, 235, 0.10)' : 'rgba(59, 130, 246, 0.14)',
          borderWidth: 2,
          pointRadius: (ctx) => {
            const point = displayedHistory[ctx.dataIndex];
            return point?.isDisconnectionMarker ? 5 : 0;
          },
          pointBackgroundColor: '#ef4444',
          tension: 0.25,
          fill: true,
          spanGaps: false,
        },
        {
          label: forecastSeriesLabel,
          data: displayedHistory.map((pt) => pt.predictedBandwidth),
          borderColor: isLight ? '#7c3aed' : '#a855f7',
          borderWidth: 2,
          borderDash: [4, 4],
          pointRadius: 0,
          tension: 0.25,
          fill: false,
          spanGaps: false,
        },
        {
          label: 'Congestion Threshold (Mbps)',
          data: displayedHistory.map((pt) => pt.thresholdMbps),
          borderColor: isLight ? '#dc2626' : '#f43f5e',
          borderWidth: 1.5,
          borderDash: [6, 3],
          pointRadius: 0,
          tension: 0,
          fill: false,
          spanGaps: false,
        },
      ],
    }),
    [displayedHistory, forecastSeriesLabel, isLight, labels]
  );

  const suggestedMaxY = useMemo(
    () => resolveSuggestedChartMax(status, displayedHistory),
    [status, displayedHistory]
  );

  const options: ChartOptions<'line'> = useMemo(
    () => ({
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 0 },
      interaction: {
        mode: 'index',
        intersect: false,
      },
      plugins: {
        legend: {
          position: 'top',
          labels: {
            color: isLight ? '#334155' : '#cbd5e1',
            boxWidth: 12,
            font: { size: 11 },
          },
        },
        tooltip: {
          backgroundColor: isLight ? '#ffffff' : '#0f172a',
          titleColor: isLight ? '#0f172a' : '#f8fafc',
          bodyColor: isLight ? '#334155' : '#cbd5e1',
          borderColor: isLight ? '#cbd5e1' : '#334155',
          borderWidth: 1,
        },
      },
      scales: {
        x: {
          ticks: {
            color: isLight ? '#475569' : '#94a3b8',
            maxTicksLimit: 10,
            font: { size: 10 },
          },
          grid: {
            color: isLight ? 'rgba(15, 23, 42, 0.08)' : 'rgba(148, 163, 184, 0.1)',
          },
        },
        y: {
          beginAtZero: true,
          suggestedMax: suggestedMaxY,
          ticks: {
            color: isLight ? '#475569' : '#94a3b8',
            font: { size: 11 },
          },
          grid: {
            color: isLight ? 'rgba(15, 23, 42, 0.08)' : 'rgba(148, 163, 184, 0.1)',
          },
          title: {
            display: true,
            text: 'Mbps',
            color: isLight ? '#475569' : '#94a3b8',
            font: { size: 11 },
          },
        },
      },
    }),
    [isLight, suggestedMaxY]
  );

  const handleTogglePause = () => {
    if (isPaused) {
      setPausedSnapshot(null);
      return;
    }
    setPausedSnapshot([...history]);
  };

  const handleExportCsv = () => {
    if (activeHistory.length === 0) {
      return;
    }
    const csvContent = buildTelemetryCsv(activeHistory);
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `sdn-telemetry-history-${stamp}.csv`;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
  };

  const handleClear = () => {
    setPausedSnapshot(null);
    onClearHistory?.();
  };

  return (
    <section className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <TrendingUp className="w-4 h-4 text-noc-accent" />
          <h3 className="text-sm font-bold text-noc-text">
            Real-Time Throughput vs AI Forecast & Threshold
          </h3>
          <span className="text-[11px] font-mono text-noc-muted">
            ({displayedHistory.length}/{activeHistory.length} pts)
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {isFrozen && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-red-500/15 text-red-400 border border-red-500/40">
              <PauseCircle className="w-3.5 h-3.5" />
              Chart Frozen at Disconnect
            </span>
          )}
          {activeHistory.length > RECENT_WINDOW_POINTS && (
            <button
              type="button"
              onClick={() => setShowRecentOnly((prev) => !prev)}
              className="px-2.5 py-1 rounded-lg text-[11px] font-semibold noc-card border border-noc-border text-noc-secondary hover:text-noc-text"
            >
              {showRecentOnly ? `Show All (${activeHistory.length})` : `Last ${RECENT_WINDOW_POINTS}`}
            </button>
          )}
          <button
            type="button"
            disabled={!isPaused && history.length === 0}
            onClick={handleTogglePause}
            aria-label={isPaused ? 'Resume chart updates' : 'Pause chart updates'}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors disabled:opacity-40 ${
              isPaused
                ? 'bg-amber-500/20 border-amber-500/50 text-amber-300'
                : 'noc-card border-noc-border text-noc-secondary hover:text-noc-text'
            }`}
          >
            {isPaused ? <Play className="w-3 h-3" /> : <Pause className="w-3 h-3" />}
            {isPaused ? 'Resume' : 'Pause'}
          </button>
          <button
            type="button"
            disabled={activeHistory.length === 0}
            onClick={handleExportCsv}
            aria-label="Export telemetry CSV"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold noc-card border border-noc-border text-noc-secondary hover:text-noc-text disabled:opacity-40"
          >
            <Download className="w-3 h-3" />
            Export CSV
          </button>
          {onClearHistory && (
            <button
              type="button"
              disabled={activeHistory.length === 0}
              onClick={handleClear}
              aria-label="Clear chart history"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold noc-card border border-noc-border text-noc-secondary hover:text-red-400 disabled:opacity-40"
            >
              <Trash2 className="w-3 h-3" />
              Clear
            </button>
          )}
        </div>
      </div>

      {displayedHistory.length === 0 ? (
        <div className={`${heightClass} flex items-center justify-center noc-card rounded-xl text-xs text-noc-muted`}>
          No telemetry samples received yet. Zero fabricated baseline plotted.
        </div>
      ) : (
        <div className={heightClass}>
          <Line data={data} options={options} />
        </div>
      )}
    </section>
  );
}
