'use client';

import React from 'react';
import { Activity, Brain, Clock, AlertTriangle } from 'lucide-react';
import { NetworkMetric } from '@/lib/simulator';
import { NETWORK_DEFAULTS } from '@/lib/constants';

interface MetricsCardsProps {
  currentMetric: NetworkMetric;
  capacity: number;
  threshold?: number;
}

export const MetricsCards: React.FC<MetricsCardsProps> = ({
  currentMetric,
  capacity,
  threshold = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS
}) => {
  const isSurgePredicted = currentMetric.predictedBandwidth >= threshold;
  const utilization = Math.min(100, Math.round((currentMetric.actualBandwidth / capacity) * 100));

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
      {/* 1. Actual Bandwidth */}
      <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex items-center justify-between shadow-sm">
        <div>
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">Băng thông hiện tại</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-2xl font-extrabold text-blue-700 dark:text-blue-400">
              {currentMetric.actualBandwidth}
            </span>
            <span className="text-xs text-slate-500 dark:text-gray-400 font-bold">Mbps</span>
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Tải liên kết: <span className="text-blue-700 dark:text-blue-300 font-extrabold">{utilization}%</span> của {capacity}M
          </p>
        </div>
        <div className="p-3 rounded-xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 text-blue-600 dark:text-blue-400">
          <Activity className="w-6 h-6" />
        </div>
      </div>

      {/* 2. AI Forecast */}
      <div className={`glass-card p-4 rounded-xl border flex items-center justify-between transition-all shadow-sm ${
        isSurgePredicted 
          ? 'border-purple-300 bg-purple-50 dark:border-purple-500/50 dark:bg-purple-950/20 glow-purple' 
          : 'border-slate-200 dark:border-gray-800'
      }`}>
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
            <span className={`text-2xl font-extrabold ${isSurgePredicted ? 'text-rose-700 dark:text-rose-400' : 'text-purple-700 dark:text-purple-400'}`}>
              {currentMetric.predictedBandwidth}
            </span>
            <span className="text-xs text-slate-500 dark:text-gray-400 font-bold">Mbps</span>
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Độ tin cậy AI: <span className="text-purple-700 dark:text-purple-300 font-extrabold">94.8%</span>
          </p>
        </div>
        <div className={`p-3 rounded-xl border ${
          isSurgePredicted 
            ? 'bg-rose-100 border-rose-300 text-rose-700 dark:bg-rose-500/20 dark:border-rose-500/40 dark:text-rose-400 animate-pulse' 
            : 'bg-purple-50 dark:bg-purple-500/10 border-purple-200 dark:border-purple-500/20 text-purple-600 dark:text-purple-400'
        }`}>
          <Brain className="w-6 h-6" />
        </div>
      </div>

      {/* 3. Latency */}
      <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex items-center justify-between shadow-sm">
        <div>
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">Độ trễ trung bình</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className={`text-2xl font-extrabold ${currentMetric.latency > 35 ? 'text-amber-700 dark:text-amber-400' : 'text-emerald-700 dark:text-emerald-400'}`}>
              {currentMetric.latency}
            </span>
            <span className="text-xs text-slate-500 dark:text-gray-400 font-bold">ms</span>
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            SLA Mạng: <span className="text-emerald-700 dark:text-emerald-400 font-extrabold">&lt; 50ms</span>
          </p>
        </div>
        <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/20 text-emerald-600 dark:text-emerald-400">
          <Clock className="w-6 h-6" />
        </div>
      </div>

      {/* 4. Packet Loss */}
      <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex items-center justify-between shadow-sm">
        <div>
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">Tỷ lệ mất gói (Packet Loss)</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className={`text-2xl font-extrabold ${currentMetric.packetLoss > 1.0 ? 'text-rose-700 dark:text-rose-400' : 'text-slate-900 dark:text-gray-200'}`}>
              {currentMetric.packetLoss}
            </span>
            <span className="text-xs text-slate-500 dark:text-gray-400 font-bold">%</span>
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Trạng thái nghẽn: <span className={currentMetric.packetLoss > 0.5 ? 'text-rose-700 dark:text-rose-400 font-extrabold' : 'text-emerald-700 dark:text-emerald-400 font-bold'}>
              {currentMetric.packetLoss > 0.5 ? 'Có hiện tượng rơi gói' : 'Tối ưu'}
            </span>
          </p>
        </div>
        <div className={`p-3 rounded-xl border ${
          currentMetric.packetLoss > 0.5 
            ? 'bg-rose-500/20 border-rose-500/30 text-rose-400' 
            : 'bg-gray-800 border-gray-700 text-gray-400'
        }`}>
          <AlertTriangle className="w-6 h-6" />
        </div>
      </div>
    </div>
  );
};
