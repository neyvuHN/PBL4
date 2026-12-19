'use client';

import React, { useEffect, useState } from 'react';
import { AlertCircle, Sliders, X } from 'lucide-react';
import { NetworkStatusPayload, OperationalConnectionState } from '@/types/network';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  status: NetworkStatusPayload | null;
  connectionState: OperationalConnectionState;
  isMutating: boolean;
  controlError: string | null;
  onSaveThresholdRatio: (ratio: number) => Promise<void>;
}

export function SettingsModal({
  isOpen,
  onClose,
  status,
  connectionState,
  isMutating,
  controlError,
  onSaveThresholdRatio,
}: SettingsModalProps) {
  const [ratioInput, setRatioInput] = useState<string>('');
  const [validationError, setValidationError] = useState<string | null>(null);

  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' ||
    connectionState === 'BACKEND_OFFLINE' ||
    !status;

  useEffect(() => {
    if (isOpen && status) {
      setRatioInput(String(status.surge_threshold_ratio));
      setValidationError(null);
    }
  }, [isOpen, status]);

  if (!isOpen) {
    return null;
  }

  const handleSubmit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setValidationError(null);

    const parsed = Number(ratioInput);
    if (!Number.isFinite(parsed) || parsed < 0.1 || parsed > 1.0) {
      setValidationError('Threshold ratio must be a number within [0.1, 1.0] (10% - 100%).');
      return;
    }

    await onSaveThresholdRatio(parsed);
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Orchestration Settings"
    >
      <div className="noc-panel rounded-2xl w-full max-w-md p-5 shadow-2xl border border-noc-borderStrong flex flex-col gap-4">
        <div className="flex items-center justify-between border-b border-noc-border pb-3">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-noc-accent" />
            <h2 className="text-sm font-bold text-noc-text">Threshold & Policy Settings</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-noc-elevated text-noc-muted hover:text-noc-text"
            aria-label="Close settings"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-4">
          <div className="noc-card rounded-xl p-3 text-xs space-y-1">
            <p className="text-noc-muted">
              Current Active Ratio:{' '}
              <span className="font-mono font-bold text-noc-text">
                {status ? `${Math.round(status.surge_threshold_ratio * 100)}%` : 'N/A'}
              </span>
            </p>
            <p className="text-noc-muted">
              Computed Threshold:{' '}
              <span className="font-mono font-bold text-noc-text">
                {status ? `${status.surge_threshold_mbps.toFixed(2)} Mbps` : 'N/A'}
              </span>
            </p>
          </div>

          <label className="flex flex-col gap-1.5 text-xs">
            <span className="font-semibold text-noc-secondary">
              Surge Threshold Ratio (0.10 – 1.00)
            </span>
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="1.0"
              disabled={isDisconnected || isMutating}
              value={ratioInput}
              onChange={(e) => setRatioInput(e.target.value)}
              className="rounded-xl px-3 py-2 bg-noc-input text-noc-text border border-noc-borderStrong font-mono disabled:opacity-50"
            />
            <span className="text-[11px] text-noc-muted">
              Validated by backend policy bounds (must remain strictly above the hysteresis restore ratio).
            </span>
          </label>

          {(validationError || controlError) && (
            <div
              role="alert"
              className="rounded-xl border border-red-500/45 bg-red-500/10 p-3 text-xs text-red-300 flex items-start gap-2"
            >
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
              <span>{validationError || controlError}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 rounded-xl text-xs font-medium noc-card border border-noc-border text-noc-secondary hover:text-noc-text"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={isDisconnected || isMutating}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-blue-600 hover:bg-blue-500 text-white disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {isMutating ? 'Saving...' : 'Save Threshold'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
