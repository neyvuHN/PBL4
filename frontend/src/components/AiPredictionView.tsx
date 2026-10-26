'use client';

import React, { useState } from 'react';
import { Brain, AlertTriangle, CheckCircle2, TrendingUp, Cpu, HelpCircle, BarChart3 } from 'lucide-react';
import { NetworkMetric } from '@/lib/simulator';
import { TrafficChart } from '@/components/TrafficChart';

interface AiPredictionViewProps {
  currentMetric: NetworkMetric;
  history: NetworkMetric[];
}

export const AiPredictionView: React.FC<AiPredictionViewProps> = ({ currentMetric, history }) => {
  const [horizon, setHorizon] = useState('10m');
  const isSurgePredicted = currentMetric.predictedBandwidth > 75;

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Brain className="w-5 h-5 text-purple-600 dark:text-purple-400" />
              AI Congestion Prediction & Time-Series Analytics
            </h2>
            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-100 text-purple-900 border border-purple-300 dark:bg-purple-500/20 dark:text-purple-300 dark:border-purple-500/30">
              LSTM Neural Model v2.4
            </span>
          </div>
          <p className="text-xs text-slate-600 dark:text-gray-400 mt-1 font-medium">
            Hệ thống AI phân tích chuỗi thời gian time-series để phát hiện trước nguy cơ nghẽn tải đường truyền mạng
          </p>
        </div>

        {/* Forecast Horizon Selector */}
        <div className="flex items-center gap-2 bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-800 rounded-lg p-1 text-xs">
          <span className="text-slate-600 dark:text-gray-400 px-2 text-[11px] font-bold uppercase">Tầm nhìn dự báo:</span>
          {['5m', '10m', '15m', '30m'].map(h => (
            <button
              key={h}
              onClick={() => setHorizon(h)}
              className={`px-3 py-1 rounded-md font-bold transition ${
                horizon === h ? 'bg-purple-600 text-white shadow glow-purple' : 'text-slate-600 dark:text-gray-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {h}
            </button>
          ))}
        </div>
      </div>

      {/* SECTION A: THE 4 KEY AI QUESTIONS (Cards Grid) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* 1. Risk Link */}
        <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 shadow-sm">
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">1. Link Được Dự Báo Nghẽn</p>
          <div className="text-xl font-extrabold text-amber-600 dark:text-amber-400 mt-1">
            WAN2 Path B (S16)
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Liên kết: <span className="text-slate-900 dark:text-slate-300 font-bold">Remote Edge S12 &rarr; Core S7</span>
          </p>
        </div>

        {/* 2. Forecast Horizon */}
        <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 shadow-sm">
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">2. Thời Điểm Nguy Cơ</p>
          <div className="text-xl font-extrabold text-purple-700 dark:text-purple-400 mt-1">
            Sau {horizon === '5m' ? '5 phút' : horizon === '10m' ? '10 phút' : '15 phút'}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Ngưỡng kích hoạt: <span className="text-rose-600 dark:text-rose-400 font-bold">75 Mbps (85% Capacity)</span>
          </p>
        </div>

        {/* 3. Predicted & Actual Load */}
        <div className={`glass-card p-4 rounded-xl border shadow-sm ${isSurgePredicted ? 'border-rose-300 bg-rose-50 dark:border-rose-500/40 dark:bg-rose-950/20' : 'border-slate-200 dark:border-gray-800'}`}>
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">3. Mức Tải Dự Kiến (T+5s)</p>
          <div className={`text-xl font-extrabold ${isSurgePredicted ? 'text-rose-700 dark:text-rose-400' : 'text-purple-700 dark:text-purple-400'} mt-1`}>
            {Math.max(currentMetric.actualBandwidth, currentMetric.predictedBandwidth).toFixed(1)} Mbps
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Băng thông thực tế: <span className="text-blue-700 dark:text-blue-400 font-extrabold">{currentMetric.actualBandwidth} Mbps</span>
          </p>
        </div>

        {/* 4. Model Accuracy Metrics */}
        <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 shadow-sm">
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">4. Độ Tin Cậy Mô Hình</p>
          <div className="text-xl font-extrabold text-cyan-700 dark:text-cyan-400 mt-1">
            94.8% Confidence
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Sai số dự báo: <span className="text-cyan-700 dark:text-cyan-300 font-bold">MAE = 1.82 Mbps</span>
          </p>
        </div>
      </div>

      {/* SECTION B: TRAFFIC FORECAST CHART & AI EXPLANATION */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

        {/* Forecast Line Chart (8 Cols) */}
        <div className="lg:col-span-8 h-[360px]">
          <TrafficChart history={history} />
        </div>

        {/* AI Explanation Card (4 Cols) */}
        <div className="lg:col-span-4 glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col justify-between shadow-xl">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-200 mb-3 flex items-center gap-2">
              <HelpCircle className="w-4 h-4 text-purple-600 dark:text-purple-400" />
              Giải Thích Suy Luận Của AI (AI Explanation)
            </h3>

            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs text-slate-800 dark:text-slate-300 space-y-2 leading-relaxed font-medium">
              <p>
                <strong className="text-purple-700 dark:text-purple-300">Xu hướng dòng tải:</strong> Băng thông trên tuyến <code className="text-cyan-700 dark:text-cyan-300 font-bold">S12 &rarr; S16</code> tăng liên tục trong 5 cửa sổ đo gần nhất (+4.2 Mbps/s).
              </p>
              <p>
                <strong className="text-amber-700 dark:text-amber-300">Phân tích chuỗi thời gian:</strong> Mô hình LSTM nhận diện mẫu lưu lượng có biên độ tương tự sự kiện Traffic Surge lịch sử.
              </p>
              <p>
                <strong className="text-rose-700 dark:text-rose-400">Khuyến nghị hành động:</strong> Kích hoạt tự động chính sách <code className="text-amber-700 dark:text-amber-300 font-bold">AUTO-REROUTE</code> chuyển hướng luồng sang đường dự phòng WAN3 (S17) để ngăn chặn rơi gói packet loss.
              </p>
            </div>
          </div>

          <div className="mt-4 p-3 rounded-xl bg-purple-50 dark:bg-purple-950/20 border border-purple-200 dark:border-purple-800/40 text-[11px] text-purple-900 dark:text-purple-300 flex items-center justify-between font-mono font-bold">
            <span>Model Evaluated: MAE 1.82 | RMSE 2.41</span>
            <span className="text-emerald-700 dark:text-emerald-400 font-extrabold">Optimal</span>
          </div>
        </div>

      </div>
    </div>
  );
};
