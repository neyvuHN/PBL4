'use client';

import React from 'react';
import { Activity, Brain, Clock, AlertTriangle } from 'lucide-react';
import { NetworkMetric } from '@/lib/simulator';

interface MetricsCardsProps {
  currentMetric: NetworkMetric;
  capacity: number;
}

export const MetricsCards: React.FC<MetricsCardsProps> = ({ currentMetric, capacity }) => {
  const isSurgePredicted = currentMetric.predictedBandwidth > 75;
  const utilization = Math.min(100, Math.round((currentMetric.actualBandwidth / capacity) * 100));

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
      {/* 1. Actual Bandwidth */}
      <div className="glass-card p-4 rounded-xl border border-gray-800 flex items-center justify-between">
        <div>
          <p className="text-xs text-gray-400 font-medium">Băng thông hiện tại</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-2xl font-extrabold text-blue-400">
              {currentMetric.actualBandwidth}
            </span>
            <span className="text-xs text-gray-400 font-semibold">Mbps</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">
            Tải liên kết: <span className="text-blue-300 font-semibold">{utilization}%</span> của {capacity}M
          </p>
        </div>
        <div className="p-3 rounded-xl bg-blue-500/10 border border-blue-500/20 text-blue-400">
          <Activity className="w-6 h-6" />
        </div>
      </div>

      {/* 2. AI Forecast */}
      <div className={`glass-card p-4 rounded-xl border flex items-center justify-between transition-all ${
        isSurgePredicted 
          ? 'border-purple-500/50 bg-purple-950/20 glow-purple' 
          : 'border-gray-800'
      }`}>
        <div>
          <p className="text-xs text-gray-400 font-medium flex items-center gap-1.5">
            AI Dự báo (T+5s)
            {isSurgePredicted && (
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-rose-500/20 text-rose-400 font-bold border border-rose-500/30">
                CẢNH BÁO
              </span>
            )}
          </p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className={`text-2xl font-extrabold ${isSurgePredicted ? 'text-rose-400' : 'text-purple-400'}`}>
              {currentMetric.predictedBandwidth}
            </span>
            <span className="text-xs text-gray-400 font-semibold">Mbps</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">
            Độ tin cậy AI: <span className="text-purple-300 font-semibold">94.8%</span>
          </p>
        </div>
        <div className={`p-3 rounded-xl border ${
          isSurgePredicted 
            ? 'bg-rose-500/20 border-rose-500/40 text-rose-400 animate-pulse' 
            : 'bg-purple-500/10 border-purple-500/20 text-purple-400'
        }`}>
          <Brain className="w-6 h-6" />
        </div>
      </div>

      {/* 3. Latency */}
      <div className="glass-card p-4 rounded-xl border border-gray-800 flex items-center justify-between">
        <div>
          <p className="text-xs text-gray-400 font-medium">Độ trễ trung bình</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className={`text-2xl font-extrabold ${currentMetric.latency > 35 ? 'text-amber-400' : 'text-emerald-400'}`}>
              {currentMetric.latency}
            </span>
            <span className="text-xs text-gray-400 font-semibold">ms</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">
            SLA Mạng: <span className="text-emerald-400 font-semibold">&lt; 50ms</span>
          </p>
        </div>
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
          <Clock className="w-6 h-6" />
        </div>
      </div>

      {/* 4. Packet Loss */}
      <div className="glass-card p-4 rounded-xl border border-gray-800 flex items-center justify-between">
        <div>
          <p className="text-xs text-gray-400 font-medium">Tỷ lệ mất gói (Packet Loss)</p>
          <div className="flex items-baseline gap-2 mt-1">
            <span className={`text-2xl font-extrabold ${currentMetric.packetLoss > 1.0 ? 'text-rose-400' : 'text-gray-200'}`}>
              {currentMetric.packetLoss}
            </span>
            <span className="text-xs text-gray-400 font-semibold">%</span>
          </div>
          <p className="text-[11px] text-gray-500 mt-1">
            Trạng thái nghẽn: <span className={currentMetric.packetLoss > 0.5 ? 'text-rose-400 font-bold' : 'text-emerald-400 font-semibold'}>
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
