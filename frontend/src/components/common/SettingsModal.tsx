'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, DollarSign, Sliders, X } from 'lucide-react';
import { NetworkStatusPayload, OperationalConnectionState } from '@/types/network';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  status: NetworkStatusPayload | null;
  connectionState: OperationalConnectionState;
  isMutating: boolean;
  controlError: string | null;
  onSaveThresholdRatio: (ratio: number, scalingCosts?: Record<string, number>) => Promise<void>;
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
  const [costInputs, setCostInputs] = useState<Record<string, string>>({});
  const [validationError, setValidationError] = useState<string | null>(null);
  const wasOpenRef = useRef<boolean>(false);

  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' ||
    connectionState === 'BACKEND_OFFLINE' ||
    !status;

  const scalablePaths = useMemo(
    () =>
      (status?.available_paths ?? []).filter(
        (p) => typeof p.scaling_cost_per_mbps === 'number' && p.scaling_cost_per_mbps > 0
      ),
    [status?.available_paths]
  );

  useEffect(() => {
    if (!isOpen) {
      wasOpenRef.current = false;
      return;
    }
    if (!status) {
      return;
    }
    if (!wasOpenRef.current) {
      wasOpenRef.current = true;
      setRatioInput(String(status.surge_threshold_ratio));
      const nextCosts: Record<string, string> = {};
      for (const p of scalablePaths) {
        if (p.scaling_cost_per_mbps != null) {
          nextCosts[p.path_id] = String(p.scaling_cost_per_mbps);
        }
      }
      setCostInputs(nextCosts);
      setValidationError(null);
    }
  }, [isOpen, status, scalablePaths]);

  if (!isOpen) {
    return null;
  }

  const handleSubmit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setValidationError(null);

    const parsedRatio = Number(ratioInput);
    if (!Number.isFinite(parsedRatio) || parsedRatio < 0.1 || parsedRatio > 1.0) {
      setValidationError('Threshold ratio must be a number within [0.1, 1.0] (10% - 100%).');
      return;
    }

    const parsedCosts: Record<string, number> = {};
    for (const p of scalablePaths) {
      const raw = costInputs[p.path_id] ?? '';
      const val = Number(raw);
      if (!raw.trim() || !Number.isFinite(val) || val <= 0) {
        setValidationError(`Scaling cost for ${p.label} must be a positive number (> 0).`);
        return;
      }
      parsedCosts[p.path_id] = val;
    }

    await onSaveThresholdRatio(
      parsedRatio,
      Object.keys(parsedCosts).length > 0 ? parsedCosts : undefined
    );
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Orchestration Settings"
    >
      <div className="noc-panel rounded-2xl w-full max-w-lg p-5 shadow-2xl border border-noc-borderStrong flex flex-col gap-4 max-h-[90vh] overflow-y-auto">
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

          {scalablePaths.length > 0 && (
            <div className="flex flex-col gap-2.5 pt-2 border-t border-noc-border">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-noc-secondary">
                <DollarSign className="w-3.5 h-3.5 text-noc-accent" />
                <span>Dynamic Scaling Cost (VNĐ / Mbps)</span>
              </div>
              <p className="text-[11px] text-noc-muted">
                Đơn giá VNĐ cho mỗi Mbps mở rộng thêm khi SCALE_UP (ưu tiên tuyến có tổng chi phí thấp nhất).
              </p>
              <div className="flex flex-col gap-2">
                {scalablePaths.map((path) => {
                  const currentVal = Number(costInputs[path.path_id] ?? '');
                  const formattedVnd =
                    Number.isFinite(currentVal) && currentVal > 0
                      ? `${new Intl.NumberFormat('vi-VN').format(currentVal)} ₫/Mbps`
                      : null;

                  return (
                    <div
                      key={path.path_id}
                      className="noc-card rounded-xl p-3 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <p className="text-xs font-semibold text-noc-text truncate">
                          {path.label}{' '}
                          <span className="font-mono text-[11px] text-noc-muted">
                            ({path.capacity_mbps}M)
                          </span>
                        </p>
                        {path.scaling_tiers_mbps && path.scaling_tiers_mbps.length > 0 && (
                          <p className="text-[11px] text-noc-muted font-mono">
                            Tiers: {path.scaling_tiers_mbps.join(' / ')} Mbps
                          </p>
                        )}
                        {formattedVnd && (
                          <p className="text-[11px] text-noc-accent font-mono mt-0.5">
                            {formattedVnd}
                          </p>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <input
                          type="number"
                          step="1000"
                          min="1"
                          aria-label={`Scaling cost per Mbps (VND) for ${path.label}`}
                          disabled={isDisconnected || isMutating}
                          value={costInputs[path.path_id] ?? ''}
                          onChange={(e) =>
                            setCostInputs((prev) => ({
                              ...prev,
                              [path.path_id]: e.target.value,
                            }))
                          }
                          className="w-28 rounded-xl px-2.5 py-1.5 bg-noc-input text-noc-text border border-noc-borderStrong font-mono text-xs text-right disabled:opacity-50"
                        />
                        <span className="text-[11px] text-noc-muted font-mono">VNĐ/Mbps</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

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
              {isMutating ? 'Saving...' : 'Save Settings'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
