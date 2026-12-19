'use client';

import React from 'react';
import { Activity, Brain, AlertTriangle } from 'lucide-react';
import { NetworkMetric } from '@/types/network';

interface MetricsCardsProps {
  currentMetric: NetworkMetric | null;
  capacity: number | null;
  threshold: number | null;
  hasAiCheckpoint: boolean;
}

export const MetricsCards: React.FC<MetricsCardsProps> = ({
  currentMetric,
  capacity,
  threshold,
  hasAiCheckpoint,
}) => {
  const hasMetric = currentMetric !== null;
  const isSurgePredicted =
    hasMetric && threshold !== null && currentMetric.predictedBandwidth >= threshold;

  const utilization =
    hasMetric && capacity !== null && capacity > 0
      ? Math.min(100, Math.round((currentMetric.actualBandwidth / capacity) * 100))
      : null;

  const packetLoss = currentMetric?.packetLoss ?? null;
  const hasPacketLoss = packetLoss !== null && packetLoss > 0;

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
      <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex items-center justify-between shadow-sm">
        <div>
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">Băng thông hiện tại</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-2xl font-extrabold text-blue-700 dark:text-blue-400">
              {hasMetric ? currentMetric.actualBandwidth.toFixed(1) : 'N/A'}
            </span>
            {hasMetric && <span className="text-xs text-slate-500 dark:text-gray-400 font-bold">Mbps</span>}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Tải liên kết:{' '}
            <span className="text-blue-700 dark:text-blue-300 font-extrabold">
              {utilization !== null ? `${utilization}%` : 'N/A'}
            </span>
            {capacity !== null ? ` của ${capacity}M` : ''}
          </p>
        </div>
        <div className="p-3 rounded-xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 text-blue-600 dark:text-blue-400">
          <Activity className="w-6 h-6" />
        </div>
      </div>

      <div
        className={`glass-card p-4 rounded-xl border flex items-center justify-between transition-all shadow-sm ${
          isSurgePredicted
            ? 'border-purple-300 bg-purple-50 dark:border-purple-500/50 dark:bg-purple-950/20 glow-purple'
            : 'border-slate-200 dark:border-gray-800'
        }`}
      >
        <div>
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold flex items-center gap-1.5">
            AI Dự báo (T+5s)
            {isSurgePredicted && (
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-rose-100 text-rose-900 font-bold border border-rose-300 dark:bg-rose-500/20 dark:text-rose-400 dark:border-rose-500/30">
                CẢNH BÁO
              </span>
            )}
          </p>
          <div className="flex items-baseline gap-2 mt-1">
            <span
              className={`text-2xl font-extrabold ${
                isSurgePredicted
                  ? 'text-rose-700 dark:text-rose-400'
                  : 'text-purple-700 dark:text-purple-400'
              }`}
            >
              {hasMetric ? currentMetric.predictedBandwidth.toFixed(1) : 'N/A'}
            </span>
            {hasMetric && <span className="text-xs text-slate-500 dark:text-gray-400 font-bold">Mbps</span>}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Mô hình:{' '}
            <span className="text-purple-700 dark:text-purple-300 font-extrabold">
              {hasAiCheckpoint ? 'PyTorch GRU Checkpoint' : 'Chưa nạp checkpoint GRU'}
            </span>
          </p>
        </div>
        <div
          className={`p-3 rounded-xl border ${
            isSurgePredicted
              ? 'bg-rose-100 border-rose-300 text-rose-700 dark:bg-rose-500/20 dark:border-rose-500/40 dark:text-rose-400 animate-pulse'
              : 'bg-purple-50 dark:bg-purple-500/10 border-purple-200 dark:border-purple-500/20 text-purple-600 dark:text-purple-400'
          }`}
        >
          <Brain className="w-6 h-6" />
        </div>
      </div>

      <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex items-center justify-between shadow-sm">
        <div>
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">Tỷ lệ mất gói (Packet Loss)</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span
              className={`text-2xl font-extrabold ${
                hasPacketLoss
                  ? 'text-rose-700 dark:text-rose-400'
                  : 'text-slate-900 dark:text-gray-200'
              }`}
            >
              {packetLoss !== null ? packetLoss.toFixed(1) : 'N/A'}
            </span>
            {packetLoss !== null && <span className="text-xs text-slate-500 dark:text-gray-400 font-bold">%</span>}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Trạng thái:{' '}
            {packetLoss === null ? (
              <span className="text-slate-500 dark:text-gray-400 font-bold">Chưa có dữ liệu đo</span>
            ) : hasPacketLoss ? (
              <span className="text-rose-700 dark:text-rose-400 font-extrabold">Phát hiện rơi gói</span>
            ) : (
              <span className="text-emerald-700 dark:text-emerald-400 font-bold">Không rơi gói</span>
            )}
          </p>
        </div>
        <div
          className={`p-3 rounded-xl border ${
            hasPacketLoss
              ? 'bg-rose-500/20 border-rose-500/30 text-rose-400'
              : 'bg-gray-800 border-gray-700 text-gray-400'
          }`}
        >
          <AlertTriangle className="w-6 h-6" />
        </div>
      </div>
    </div>
  );
};
