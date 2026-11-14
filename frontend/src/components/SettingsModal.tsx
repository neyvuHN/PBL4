'use client';

import React, { useState } from 'react';
import { X, Settings, Cpu, Bell, Save, CheckCircle2 } from 'lucide-react';
import { NETWORK_DEFAULTS, THRESHOLD_SLIDER_CONFIG } from '@/lib/constants';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentThresholdRatio?: number;
  primaryCapacity?: number;
  onSaveThreshold?: (ratio: number) => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  isOpen,
  onClose,
  currentThresholdRatio = NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO,
  primaryCapacity = NETWORK_DEFAULTS.PRIMARY_CAPACITY_MBPS,
  onSaveThreshold
}) => {
  const [controllerIp, setControllerIp] = useState('127.0.0.1');
  const [controllerPort, setControllerPort] = useState('6653');
  const [thresholdPercent, setThresholdPercent] = useState(Math.round(currentThresholdRatio * 100));
  const [saved, setSaved] = useState(false);

  React.useEffect(() => {
    setThresholdPercent(Math.round(currentThresholdRatio * 100));
  }, [currentThresholdRatio]);

  if (!isOpen) return null;

  const handleSave = () => {
    if (onSaveThreshold) {
      onSaveThreshold(thresholdPercent / 100);
    }
    setSaved(true);
    setTimeout(() => {
      setSaved(false);
      onClose();
    }, 1200);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <div className="bg-slate-900 text-slate-100 rounded-2xl border border-slate-700 shadow-2xl w-full max-w-md p-6 space-y-5 relative">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-2.5 border-b border-slate-800 pb-3">
          <Settings className="w-5 h-5 text-indigo-400" />
          <h2 className="text-base font-bold">System Settings & Controller Options</h2>
        </div>

        {saved && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-bold flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            Saved settings successfully!
          </div>
        )}

        <div className="space-y-4 text-xs">
          <div>
            <label className="block text-gray-400 mb-1 font-medium flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-blue-400" /> Ryu Controller IP:
            </label>
            <input
              type="text"
              value={controllerIp}
              onChange={e => setControllerIp(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-200 font-mono focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label className="block text-gray-400 mb-1 font-medium flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-blue-400" /> Ryu OpenFlow Port:
            </label>
            <input
              type="text"
              value={controllerPort}
              onChange={e => setControllerPort(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-200 font-mono focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <div className="flex justify-between mb-1">
              <label className="text-gray-400 font-medium flex items-center gap-1.5">
                <Bell className="w-3.5 h-3.5 text-amber-400" /> Ngưỡng kích hoạt bẻ tuyến (Surge Threshold):
              </label>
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
        </div>

        <div className="flex justify-end gap-2 pt-2 border-t border-slate-800">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-gray-300 font-semibold text-xs transition"
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs shadow-lg glow-blue transition"
          >
            Save Settings
          </button>
        </div>
      </div>
    </div>
  );
};
