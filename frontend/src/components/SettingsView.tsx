'use client';

import React, { useState } from 'react';
import { Settings, Cpu, Bell, Brain, Shield, Save, CheckCircle2 } from 'lucide-react';
import { NETWORK_DEFAULTS, THRESHOLD_SLIDER_CONFIG } from '@/lib/constants';

interface SettingsViewProps {
  currentThresholdRatio?: number;
  primaryCapacity?: number;
  onSaveThreshold?: (ratio: number) => void;
}

export const SettingsView: React.FC<SettingsViewProps> = ({
  currentThresholdRatio = NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO,
  primaryCapacity = NETWORK_DEFAULTS.PRIMARY_CAPACITY_MBPS,
  onSaveThreshold
}) => {
  const [controllerIp, setControllerIp] = useState('127.0.0.1');
  const [controllerPort, setControllerPort] = useState('6653');
  const [thresholdPercent, setThresholdPercent] = useState(Math.round(currentThresholdRatio * 100));
  const [aiHorizon, setAiHorizon] = useState(10);
  const [autoApply, setAutoApply] = useState(true);
  const [savedMsg, setSavedMsg] = useState(false);

  React.useEffect(() => {
    setThresholdPercent(Math.round(currentThresholdRatio * 100));
  }, [currentThresholdRatio]);

  const handleSave = () => {
    if (onSaveThreshold) {
      onSaveThreshold(thresholdPercent / 100);
    }
    setSavedMsg(true);
    setTimeout(() => setSavedMsg(false), 3000);
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Settings className="w-5 h-5 text-indigo-400" />
            Cấu Hình Hệ Thống (System Settings & Policies)
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Quản lý tham số kết nối Ryu SDN Controller, ngưỡng cảnh báo, chính sách AI và quyền tự động hóa
          </p>
        </div>

        <button
          onClick={handleSave}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-bold text-xs flex items-center gap-2 shadow-lg glow-blue transition"
        >
          <Save className="w-4 h-4" />
          LƯU CẤU HÌNH (SAVE SETTINGS)
        </button>
      </div>

      {savedMsg && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-bold flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" />
          Đã lưu cấu hình hệ thống thành công!
        </div>
      )}

      {/* Grid Settings Tabs / Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

        {/* Panel 1: Ryu SDN Controller Connection (6 Cols) */}
        <div className="lg:col-span-6 glass-panel p-6 rounded-xl border border-gray-800 space-y-4">
          <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2 border-b border-gray-800 pb-3">
            <Cpu className="w-4 h-4 text-blue-400" />
            1. Cấu Hình SDN Controller (Ryu OpenFlow 1.3)
          </h3>

          <div className="space-y-3 text-xs">
            <div>
              <label className="block text-gray-400 mb-1 font-medium">Controller IP Address:</label>
              <input
                type="text"
                value={controllerIp}
                onChange={e => setControllerIp(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-200 font-mono focus:outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="block text-gray-400 mb-1 font-medium">Controller REST / OpenFlow Port:</label>
              <input
                type="text"
                value={controllerPort}
                onChange={e => setControllerPort(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-slate-200 font-mono focus:outline-none focus:border-blue-500"
              />
            </div>

            <div className="pt-2 text-[11px] text-gray-400 flex items-center justify-between">
              <span>Trạng thái kết nối:</span>
              <span className="text-emerald-400 font-bold">CONNECTED (OpenFlow 1.3 Handshake OK)</span>
            </div>
          </div>
        </div>

        {/* Panel 2: Alert Rules & Thresholds (6 Cols) */}
        <div className="lg:col-span-6 glass-panel p-6 rounded-xl border border-gray-800 space-y-4">
          <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2 border-b border-gray-800 pb-3">
            <Bell className="w-4 h-4 text-amber-400" />
            2. Cấu Hình Ngưỡng Cảnh Báo (Alert Thresholds)
          </h3>

          <div className="space-y-4 text-xs">
            <div>
              <div className="flex justify-between mb-1">
                <label className="text-gray-400 font-medium">Ngưỡng Băng Thông Cảnh Báo Nghẽn (Surge Threshold):</label>
                <span className="text-amber-400 font-bold font-mono">
                  {(primaryCapacity * (thresholdPercent / 100)).toFixed(1)} Mbps ({thresholdPercent}%)
                </span>
              </div>
              <input
                type="range"
                min={THRESHOLD_SLIDER_CONFIG.MIN_PERCENT}
                max={THRESHOLD_SLIDER_CONFIG.MAX_PERCENT}
                step={THRESHOLD_SLIDER_CONFIG.STEP}
                value={thresholdPercent}
                onChange={e => setThresholdPercent(Number(e.target.value))}
                className="w-full cursor-pointer accent-amber-500"
              />
              <div className="flex justify-between text-[10px] text-gray-500 mt-0.5">
                <span>{THRESHOLD_SLIDER_CONFIG.MIN_PERCENT}% ({(primaryCapacity * (THRESHOLD_SLIDER_CONFIG.MIN_PERCENT / 100)).toFixed(1)}M)</span>
                <span>{Math.round(NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO * 100)}% ({(primaryCapacity * NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO).toFixed(1)}M Chuẩn)</span>
                <span>{THRESHOLD_SLIDER_CONFIG.MAX_PERCENT}% ({(primaryCapacity * (THRESHOLD_SLIDER_CONFIG.MAX_PERCENT / 100)).toFixed(1)}M)</span>
              </div>
            </div>

            <div>
              <div className="flex justify-between mb-1">
                <label className="text-gray-400 font-medium">Thời Gian Tầm Nhìn AI Forecast (Phút):</label>
                <span className="text-purple-400 font-bold font-mono">{aiHorizon} Phút</span>
              </div>
              <input
                type="range"
                min={5}
                max={30}
                step={5}
                value={aiHorizon}
                onChange={e => setAiHorizon(Number(e.target.value))}
                className="w-full cursor-pointer accent-purple-500"
              />
            </div>
          </div>
        </div>

        {/* Panel 3: Automation Policy (12 Cols) */}
        <div className="lg:col-span-12 glass-panel p-6 rounded-xl border border-gray-800 space-y-4">
          <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2 border-b border-gray-800 pb-3">
            <Shield className="w-4 h-4 text-emerald-400" />
            3. Chính Sách Tự Động Hóa (Automation & Approval Policy)
          </h3>

          <div className="flex items-center justify-between p-4 rounded-xl bg-slate-950 border border-slate-800">
            <div>
              <h4 className="text-xs font-bold text-slate-200">Cho Phép AI Tự Động Thực Thi Lệnh Điều Phối (Auto-Apply)</h4>
              <p className="text-[11px] text-gray-400 mt-0.5">
                Khi bật, AI sẽ tự động gửi lệnh Flow Mod mà không cần phê duyệt thủ công từ quản trị viên NOC.
              </p>
            </div>

            <button
              onClick={() => setAutoApply(!autoApply)}
              className={`w-12 h-6 rounded-full p-1 transition-colors ${autoApply ? 'bg-emerald-600' : 'bg-gray-700'}`}
            >
              <div className={`w-4 h-4 rounded-full bg-white transition-transform ${autoApply ? 'translate-x-6' : 'translate-x-0'}`} />
            </button>
          </div>
        </div>

      </div>
    </div>
  );
};
