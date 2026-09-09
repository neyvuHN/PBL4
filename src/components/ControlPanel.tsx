'use client';

import React from 'react';
import { Flame, Bot, Shield, ArrowRightLeft, Sliders } from 'lucide-react';
import { PolicyMode, ActivePolicy } from '@/lib/simulator';

interface ControlPanelProps {
  isSpikeActive: boolean;
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  onToggleSpike: (val: boolean) => void;
  onSetMode: (mode: PolicyMode) => void;
  onExecutePolicy: (policy: ActivePolicy) => void;
}

export const ControlPanel: React.FC<ControlPanelProps> = ({
  isSpikeActive,
  mode,
  activePolicy,
  onToggleSpike,
  onSetMode,
  onExecutePolicy,
}) => {
  return (
    <div className="glass-panel p-5 rounded-xl border border-gray-800 mb-6">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-sm font-bold text-gray-200 flex items-center gap-2">
          <Sliders className="w-4 h-4 text-blue-400" />
          Bảng Điều Khiển & Giả Lập Kịch Bản Demo (NOC Control Console)
        </h2>
        <span className="text-xs text-gray-400">
          Chỉ dành cho Báo cáo Demo PBL4
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Step 1: Traffic Generator */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-gray-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="w-5 h-5 rounded-full bg-rose-500/20 text-rose-400 text-xs font-bold flex items-center justify-center border border-rose-500/40">
                1
              </span>
              <h3 className="text-xs font-bold text-gray-200 uppercase tracking-wider">
                Giả Lập Sinh Tải (Traffic Generator)
              </h3>
            </div>
            <p className="text-[11px] text-gray-400 mb-3">
              Tạo dòng lưu lượng đột biến (~100 Mbps) để thử nghiệm AI phát hiện & tự động điều phối.
            </p>
          </div>
          <button
            onClick={() => onToggleSpike(!isSpikeActive)}
            className={`w-full py-2.5 px-4 rounded-lg font-semibold text-xs transition-all flex items-center justify-center gap-2 shadow-lg ${
              isSpikeActive
                ? 'bg-rose-600 hover:bg-rose-500 text-white glow-rose animate-pulse'
                : 'bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30'
            }`}
          >
            <Flame className="w-4 h-4" />
            {isSpikeActive ? 'TẮT GIẢ LẬP TẢI ĐỘT BIẾN' : 'BẬT TẢI ĐỘT BIẾN (TRAFFIC SURGE)'}
          </button>
        </div>

        {/* Step 2: AI Mode Toggle */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-gray-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="w-5 h-5 rounded-full bg-indigo-500/20 text-indigo-400 text-xs font-bold flex items-center justify-center border border-indigo-500/40">
                2
              </span>
              <h3 className="text-xs font-bold text-gray-200 uppercase tracking-wider">
                Chế Độ AI Tự Động (AI Orchestration)
              </h3>
            </div>
            <p className="text-[11px] text-gray-400 mb-3">
              Bật chế độ AI tự kích hoạt chính sách khi phát hiện nguy cơ nghẽn tải.
            </p>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              onClick={() => onSetMode('AUTO_AI')}
              className={`py-2 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all ${
                mode === 'AUTO_AI'
                  ? 'bg-indigo-600 text-white glow-indigo'
                  : 'bg-gray-800 hover:bg-gray-700 text-gray-400 border border-gray-700'
              }`}
            >
              <Bot className="w-3.5 h-3.5" />
              AUTO AI
            </button>
            <button
              onClick={() => onSetMode('MANUAL')}
              className={`py-2 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all ${
                mode === 'MANUAL'
                  ? 'bg-gray-700 text-white border border-gray-600'
                  : 'bg-gray-800 hover:bg-gray-700 text-gray-400 border border-gray-700'
              }`}
            >
              MANUAL
            </button>
          </div>
        </div>

        {/* Step 3: Manual Policy Override */}
        <div className="p-4 rounded-xl bg-slate-900/60 border border-gray-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="w-5 h-5 rounded-full bg-amber-500/20 text-amber-400 text-xs font-bold flex items-center justify-center border border-amber-500/40">
                3
              </span>
              <h3 className="text-xs font-bold text-gray-200 uppercase tracking-wider">
                Điều Phối Thủ Công (Policy Action)
              </h3>
            </div>
            <p className="text-[11px] text-gray-400 mb-3">
              Can thiệp trực tiếp vào luồng OpenFlow của SDN Controller.
            </p>
          </div>
          <div className="flex flex-col gap-1.5">
            <div className="grid grid-cols-2 gap-1.5">
              <button
                onClick={() => onExecutePolicy('REROUTE')}
                disabled={activePolicy === 'REROUTE'}
                className={`py-1.5 px-2 rounded text-[11px] font-medium flex items-center justify-center gap-1 transition-all ${
                  activePolicy === 'REROUTE'
                    ? 'bg-amber-500/20 text-amber-300 border border-amber-500/50'
                    : 'bg-gray-800 hover:bg-gray-700 text-amber-400 border border-gray-700'
                }`}
              >
                <ArrowRightLeft className="w-3 h-3" />
                REROUTE S1-&gt;S3
              </button>

              <button
                onClick={() => onExecutePolicy('QOS_SCALE')}
                disabled={activePolicy === 'QOS_SCALE'}
                className={`py-1.5 px-2 rounded text-[11px] font-medium flex items-center justify-center gap-1 transition-all ${
                  activePolicy === 'QOS_SCALE'
                    ? 'bg-purple-500/20 text-purple-300 border border-purple-500/50'
                    : 'bg-gray-800 hover:bg-gray-700 text-purple-400 border border-gray-700'
                }`}
              >
                <Sliders className="w-3 h-3" />
                QoS SCALE 150M
              </button>
            </div>

            <button
              onClick={() => onExecutePolicy('NORMAL')}
              disabled={activePolicy === 'NORMAL'}
              className="w-full py-1.5 px-2 rounded text-[11px] font-medium bg-gray-800 hover:bg-gray-700 text-gray-300 border border-gray-700 flex items-center justify-center gap-1"
            >
              <Shield className="w-3 h-3" />
              RESTORE NORMAL ROUTE (S1-&gt;S2)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
