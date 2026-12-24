'use client';

import React, { useMemo } from 'react';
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
import { PauseCircle, TrendingUp } from 'lucide-react';
import { ChartSeriesPoint, OperationalConnectionState, ThemeMode } from '@/types/network';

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

interface TrafficChartProps {
  history: ChartSeriesPoint[];
  connectionState: OperationalConnectionState;
  theme: ThemeMode;
  heightClass?: string;
  forecastHorizonSeconds?: number | null;
}

export function TrafficChart({
  history,
  connectionState,
  theme,
  heightClass = 'h-[280px]',
  forecastHorizonSeconds = null,
}: TrafficChartProps) {
  const forecastSeriesLabel =
    typeof forecastHorizonSeconds === 'number' && forecastHorizonSeconds > 0
      ? `AI Forecast T+${forecastHorizonSeconds}s (Mbps)`
      : 'AI Forecast (Mbps)';
  const isLight = theme === 'light';
  const hasDisconnectMarker = history.some((pt) => pt.isDisconnectionMarker);
  const isFrozen =
    hasDisconnectMarker &&
    (connectionState === 'BACKEND_OFFLINE' || connectionState === 'BACKEND_CONFIG_ERROR');

  const labels = useMemo(
    () =>
      history.map((pt) => (pt.isDisconnectionMarker ? `${pt.timestamp} (DISCONNECTED)` : pt.timestamp)),
    [history]
  );

  const data: ChartData<'line'> = useMemo(
    () => ({
      labels,
      datasets: [
        {
          label: 'Actual Bandwidth (Mbps)',
          data: history.map((pt) => pt.actualBandwidth),
          borderColor: isLight ? '#2563eb' : '#3b82f6',
          backgroundColor: isLight ? 'rgba(37, 99, 235, 0.10)' : 'rgba(59, 130, 246, 0.14)',
          borderWidth: 2,
          pointRadius: (ctx) => {
            const point = history[ctx.dataIndex];
            return point?.isDisconnectionMarker ? 5 : 0;
          },
          pointBackgroundColor: '#ef4444',
          tension: 0.25,
          fill: true,
          spanGaps: false,
        },
        {
          label: forecastSeriesLabel,
          data: history.map((pt) => pt.predictedBandwidth),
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
          data: history.map((pt) => pt.thresholdMbps),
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
    [forecastSeriesLabel, history, isLight, labels]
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
            maxTicksLimit: 8,
            font: { size: 10 },
          },
          grid: {
            color: isLight ? 'rgba(15, 23, 42, 0.08)' : 'rgba(148, 163, 184, 0.1)',
          },
        },
        y: {
          beginAtZero: true,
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
    [isLight]
  );

  return (
    <section className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <TrendingUp className="w-4 h-4 text-noc-accent" />
          <h3 className="text-sm font-bold text-noc-text">
            Real-Time Throughput vs AI Forecast & Threshold
          </h3>
        </div>
        {isFrozen && (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-red-500/15 text-red-400 border border-red-500/40">
            <PauseCircle className="w-3.5 h-3.5" />
            Chart Frozen at Disconnect
          </span>
        )}
      </div>

      {history.length === 0 ? (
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
