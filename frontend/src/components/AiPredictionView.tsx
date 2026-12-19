'use client';

import React from 'react';
import { Brain, HelpCircle } from 'lucide-react';
import { NetworkMetric, PathInfo } from '@/types/network';
import { TrafficChart } from '@/components/TrafficChart';

interface AiPredictionViewProps {
  currentMetric: NetworkMetric | null;
  history: NetworkMetric[];
  threshold: number | null;
  thresholdRatio: number | null;
  hasAiCheckpoint: boolean;
  activePathId: string | null;
  availablePaths: PathInfo[];
}

export const AiPredictionView: React.FC<AiPredictionViewProps> = ({
  currentMetric,
  history,
  threshold,
  thresholdRatio,
  hasAiCheckpoint,
  activePathId,
  availablePaths,
}) => {
  const isSurgePredicted =
    currentMetric !== null && threshold !== null && currentMetric.predictedBandwidth >= threshold;

  const activePathInfo = availablePaths.find(p => String(p.path_id) === String(activePathId));

  return (
    <div className="space-y-6">
      <div className="glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Brain className="w-5 h-5 text-purple-600 dark:text-purple-400" />
              AI Congestion Prediction &amp; Time-Series Analytics
            </h2>
            {hasAiCheckpoint ? (
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-100 text-purple-900 border border-purple-300 dark:bg-purple-500/20 dark:text-purple-300 dark:border-purple-500/30">
                PyTorch GRU Checkpoint Loaded
              </span>
            ) : (
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-300 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-500/30">
                GRU Checkpoint Chưa Nạp
              </span>
            )}
          </div>
          <p className="text-xs text-slate-600 dark:text-gray-400 mt-1 font-medium">
            {hasAiCheckpoint
              ? 'Mô hình PyTorch GRU đang suy luận dự báo chuỗi thời gian từ dữ liệu telemetry thực tế.'
              : 'Checkpoint mô hình PyTorch GRU chưa sẵn sàng tại Backend; hiển thị giá trị trực tiếp từ Backend API.'}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 shadow-sm">
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">1. Tuyến Đang Giám Sát</p>
          <div className="text-xl font-extrabold text-amber-600 dark:text-amber-400 mt-1">
            {activePathInfo ? activePathInfo.label : activePathId || 'N/A'}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            {activePathInfo
              ? `Capacity: ${activePathInfo.capacity_mbps} Mbps • Base delay: ${activePathInfo.base_delay_ms} ms`
              : 'Chưa xác định tuyến từ Backend'}
          </p>
        </div>

        <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 shadow-sm">
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">2. Ngưỡng Kích Hoạt Chính Sách</p>
          <div className="text-xl font-extrabold text-purple-700 dark:text-purple-400 mt-1">
            {threshold !== null ? `${threshold.toFixed(1)} Mbps` : 'N/A'}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Tỷ lệ ngưỡng:{' '}
            <span className="text-rose-600 dark:text-rose-400 font-bold">
              {thresholdRatio !== null ? `${Math.round(thresholdRatio * 100)}% Capacity` : 'N/A'}
            </span>
          </p>
        </div>

        <div
          className={`glass-card p-4 rounded-xl border shadow-sm ${
            isSurgePredicted
              ? 'border-rose-300 bg-rose-50 dark:border-rose-500/40 dark:bg-rose-950/20'
              : 'border-slate-200 dark:border-gray-800'
          }`}
        >
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">3. Dự Báo T+5s vs Thực Tế</p>
          <div
            className={`text-xl font-extrabold ${
              isSurgePredicted ? 'text-rose-700 dark:text-rose-400' : 'text-purple-700 dark:text-purple-400'
            } mt-1`}
          >
            {currentMetric !== null ? `${currentMetric.predictedBandwidth.toFixed(1)} Mbps` : 'N/A'}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Thực tế:{' '}
            <span className="text-blue-700 dark:text-blue-400 font-extrabold">
              {currentMetric !== null ? `${currentMetric.actualBandwidth.toFixed(1)} Mbps` : 'N/A'}
            </span>
          </p>
        </div>

        <div className="glass-card p-4 rounded-xl border border-slate-200 dark:border-gray-800 shadow-sm">
          <p className="text-xs text-slate-600 dark:text-gray-400 font-bold">4. Trạng Thái Suy Luận</p>
          <div className="text-xl font-extrabold text-cyan-700 dark:text-cyan-400 mt-1">
            {hasAiCheckpoint ? 'PyTorch GRU' : 'Chưa có Checkpoint'}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-gray-500 mt-1 font-medium">
            Số tuyến khả dụng: <span className="font-bold">{availablePaths.length}</span>
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 h-[360px]">
          <TrafficChart history={history} threshold={threshold} />
        </div>

        <div className="lg:col-span-4 glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col justify-between shadow-xl">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-200 mb-3 flex items-center gap-2">
              <HelpCircle className="w-4 h-4 text-purple-600 dark:text-purple-400" />
              Thông Tin Suy Luận Thực Tế
            </h3>

            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs text-slate-800 dark:text-slate-300 space-y-2 leading-relaxed font-medium">
              <p>
                <strong>Tuyến đang dùng:</strong> {activePathInfo ? activePathInfo.label : activePathId || 'Chưa xác định'}
              </p>
              <p>
                <strong>Đánh giá nguy cơ:</strong>{' '}
                {currentMetric === null || threshold === null
                  ? 'Chưa có đủ dữ liệu từ Backend.'
                  : isSurgePredicted
                  ? `Lưu lượng dự báo (${currentMetric.predictedBandwidth.toFixed(1)} Mbps) vượt ngưỡng (${threshold.toFixed(1)} Mbps).`
                  : `Lưu lượng dự báo (${currentMetric.predictedBandwidth.toFixed(1)} Mbps) nằm dưới ngưỡng (${threshold.toFixed(1)} Mbps).`}
              </p>
            </div>
          </div>

          <div className="mt-4 p-3 rounded-xl bg-purple-50 dark:bg-purple-950/20 border border-purple-200 dark:border-purple-800/40 text-[11px] text-purple-900 dark:text-purple-300 flex items-center justify-between font-mono font-bold">
            <span>Samples: {history.length}</span>
            <span>{hasAiCheckpoint ? 'GRU Active' : 'No Checkpoint'}</span>
          </div>
        </div>
      </div>
    </div>
  );
};
