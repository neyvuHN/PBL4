'use client';

import React from 'react';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js';
import { Line } from 'react-chartjs-2';
import { NetworkMetric } from '@/lib/simulator';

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

import { NETWORK_DEFAULTS } from '@/lib/constants';

interface TrafficChartProps {
  history: NetworkMetric[];
  threshold?: number;
}

export const TrafficChart: React.FC<TrafficChartProps> = ({
  history,
  threshold = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS
}) => {
  const isLightMode = typeof document !== 'undefined' && (document.querySelector('main')?.classList.contains('light') || document.body.classList.contains('light'));

  const labels = history.map(h => h.timestamp);
  const actualData = history.map(h => h.actualBandwidth);
  const predictedData = history.map(h => h.predictedBandwidth);
  const thresholdData = history.map(() => threshold);

  const data = {
    labels,
    datasets: [
      {
        label: 'Băng thông thực tế (Mbps)',
        data: actualData,
        borderColor: isLightMode ? '#2563eb' : '#3b82f6',
        backgroundColor: isLightMode ? 'rgba(37, 99, 235, 0.15)' : 'rgba(59, 130, 246, 0.12)',
        fill: true,
        tension: 0.35,
        borderWidth: 2.5,
        pointRadius: 2,
      },
      {
        label: 'AI Dự báo T+5s (Mbps)',
        data: predictedData,
        borderColor: isLightMode ? '#9333ea' : '#a855f7',
        borderDash: [5, 5],
        backgroundColor: 'transparent',
        tension: 0.35,
        borderWidth: 2,
        pointRadius: 0,
      },
      {
        label: `Ngưỡng nghẽn tải (${threshold.toFixed(1)} Mbps)`,
        data: thresholdData,
        borderColor: isLightMode ? '#e11d48' : '#f43f5e',
        borderDash: [3, 3],
        backgroundColor: 'transparent',
        borderWidth: 1.5,
        pointRadius: 0,
      },
    ],
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'top' as const,
        labels: {
          color: isLightMode ? '#334155' : '#94a3b8',
          font: { size: 11, weight: 'bold' as const },
          usePointStyle: true,
        },
      },
      tooltip: {
        mode: 'index' as const,
        intersect: false,
        backgroundColor: isLightMode ? '#ffffff' : '#0f172a',
        titleColor: isLightMode ? '#0f172a' : '#e2e8f0',
        bodyColor: isLightMode ? '#334155' : '#cbd5e1',
        borderColor: isLightMode ? '#cbd5e1' : '#334155',
        borderWidth: 1,
        boxPadding: 4,
      },
    },
    scales: {
      x: {
        grid: { color: isLightMode ? 'rgba(0, 0, 0, 0.06)' : 'rgba(255, 255, 255, 0.04)' },
        ticks: { color: isLightMode ? '#475569' : '#64748b', font: { size: 10 } },
      },
      y: {
        min: 0,
        suggestedMax: 180,
        grace: '10%',
        grid: { color: isLightMode ? 'rgba(0, 0, 0, 0.06)' : 'rgba(255, 255, 255, 0.05)' },
        ticks: { color: isLightMode ? '#475569' : '#64748b', font: { size: 10 } },
        title: {
          display: true,
          text: 'Lưu lượng (Mbps)',
          color: isLightMode ? '#334155' : '#64748b',
          font: { size: 10, weight: 'bold' as const },
        },
      },
    },
  };

  return (
    <div className="glass-panel p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col h-full shadow-sm">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-sm font-bold text-slate-900 dark:text-gray-200 flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-purple-500 animate-pulse" />
          Real-Time Traffic vs AI Forecasting (T+5s)
        </h2>
        <span className="text-xs text-purple-700 dark:text-purple-400 font-bold">LSTM / Time-Series Predictor</span>
      </div>

      <div className="flex-1 min-h-[280px] w-full">
        <Line data={data} options={options} />
      </div>
    </div>
  );
};
