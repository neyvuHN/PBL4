'use client';

import React, { useState, useEffect } from 'react';
import { X, Settings, Bell, CheckCircle2, AlertTriangle } from 'lucide-react';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentThresholdRatio: number | null;
  activeCapacity: number | null;
  onSaveThreshold?: (ratio: number) => Promise<void> | void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  isOpen,
  onClose,
  currentThresholdRatio,
  activeCapacity,
  onSaveThreshold,
}) => {
  const [thresholdPercent, setThresholdPercent] = useState<number | null>(
    currentThresholdRatio !== null ? Math.round(currentThresholdRatio * 100) : null
  );
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (currentThresholdRatio !== null) {
      setThresholdPercent(Math.round(currentThresholdRatio * 100));
    } else {
      setThresholdPercent(null);
    }
  }, [currentThresholdRatio]);

  if (!isOpen) return null;

  const handleSave = async () => {
    if (thresholdPercent === null || !onSaveThreshold) return;
    await onSaveThreshold(thresholdPercent / 100);
    setSaved(true);
    setTimeout(() => {
      setSaved(false);
      onClose();
    }, 1000);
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
          <h2 className="text-base font-bold">Policy Threshold Settings</h2>
        </div>

        {saved && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-bold flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            Đã cập nhật ngưỡng lên Backend thành công!
          </div>
        )}

        <div className="space-y-4 text-xs">
          {thresholdPercent === null ? (
            <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-300 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>Chưa nhận được cấu hình ngưỡng từ Backend FastAPI.</span>
            </div>
          ) : (
            <div>
              <div className="flex justify-between mb-1">
                <label className="text-gray-400 font-medium flex items-center gap-1.5">
                  <Bell className="w-3.5 h-3.5 text-amber-400" /> Ngưỡng kích hoạt bẻ tuyến (Surge Threshold):
                </label>
                <span className="text-amber-400 font-bold font-mono">
                  {activeCapacity !== null
                    ? `${(activeCapacity * (thresholdPercent / 100)).toFixed(1)} Mbps (${thresholdPercent}%)`
                    : `${thresholdPercent}%`}
                </span>
              </div>
              <input
                type="range"
                min={10}
                max={100}
                step={1}
                value={thresholdPercent}
                onChange={e => setThresholdPercent(Number(e.target.value))}
                className="w-full cursor-pointer accent-amber-500"
              />
              <div className="flex justify-between text-[10px] text-gray-500 mt-0.5">
                <span>10%</span>
                <span>Hiện tại: {Math.round((currentThresholdRatio ?? 0) * 100)}%</span>
                <span>100%</span>
              </div>
            </div>
          )}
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
            disabled={thresholdPercent === null}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed text-white font-semibold text-xs shadow-lg glow-blue transition"
          >
            Save Settings
          </button>
        </div>
      </div>
    </div>
  );
};
