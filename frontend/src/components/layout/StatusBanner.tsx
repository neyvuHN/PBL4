'use client';

import React from 'react';
import { AlertTriangle, RefreshCw, ShieldAlert, Unplug, X } from 'lucide-react';
import { OperationalConnectionState, ScalingStateInfo } from '@/types/network';

interface StatusBannerProps {
  connectionState: OperationalConnectionState;
  configError: string | null;
  backendError: string | null;
  controlError: string | null;
  topologyWarnings: string[];
  scalingState?: ScalingStateInfo;
  onRetry?: () => void;
  onDismissControlError?: () => void;
}

export function StatusBanner({
  connectionState,
  configError,
  backendError,
  controlError,
  topologyWarnings,
  scalingState,
  onRetry,
  onDismissControlError,
}: StatusBannerProps) {
  const showStateBanner =
    connectionState === 'BACKEND_CONFIG_ERROR' ||
    connectionState === 'BACKEND_OFFLINE' ||
    connectionState === 'CONTROLLER_OFFLINE';

  const hasWarnings = topologyWarnings.length > 0;
  const scalingError = scalingState?.last_scaling_error || null;
  const isScaled = Boolean(scalingState?.is_scaled);
  if (!showStateBanner && !controlError && !hasWarnings && !scalingError && !isScaled) {
    return null;
  }

  return (
    <div className="flex flex-col gap-2.5" role="region" aria-label="System Status Alerts">
      {connectionState === 'BACKEND_CONFIG_ERROR' && (
        <div className="rounded-xl border border-red-500/50 bg-red-500/10 px-4 py-3 flex items-start gap-3">
          <ShieldAlert className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
          <div className="flex-1 text-sm">
            <p className="font-bold text-red-400">BACKEND CONFIG ERROR — Telemetry Disabled</p>
            <p className="text-noc-secondary mt-0.5 font-mono text-xs">{configError}</p>
          </div>
        </div>
      )}

      {connectionState === 'BACKEND_OFFLINE' && (
        <div className="rounded-xl border border-red-500/50 bg-red-500/10 px-4 py-3 flex items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <Unplug className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
            <div className="text-sm">
              <p className="font-bold text-red-400">
                BACKEND OFFLINE — Live Metrics & Controls Unavailable
              </p>
              <p className="text-noc-secondary mt-0.5 text-xs">
                {backendError || 'Cannot reach FastAPI backend. Telemetry charts frozen at last observed sample.'}
              </p>
            </div>
          </div>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="px-3 py-1.5 rounded-lg border border-red-500/40 bg-red-500/15 hover:bg-red-500/25 text-xs font-semibold text-red-300 flex items-center gap-1.5 shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Retry
            </button>
          )}
        </div>
      )}

      {connectionState === 'CONTROLLER_OFFLINE' && (
        <div className="rounded-xl border border-amber-500/50 bg-amber-500/10 px-4 py-3 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
          <div className="text-sm">
            <p className="font-bold text-amber-400">
              CONTROLLER OFFLINE — Ryu SDN Controller Disconnected
            </p>
            <p className="text-noc-secondary mt-0.5 text-xs">
              Backend API is running, but OpenFlow controller connection is inactive (0 active switches).
            </p>
          </div>
        </div>
      )}

      {controlError && (
        <div className="rounded-xl border border-red-500/50 bg-red-500/10 px-4 py-2.5 flex items-start justify-between gap-3">
          <div className="flex items-start gap-2.5 text-xs">
            <ShieldAlert className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
            <div>
              <span className="font-bold text-red-400">Control Action Rejected: </span>
              <span className="text-noc-text">{controlError}</span>
            </div>
          </div>
          {onDismissControlError && (
            <button
              type="button"
              onClick={onDismissControlError}
              className="text-noc-muted hover:text-noc-text p-1"
              aria-label="Dismiss control error"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      )}

      {isScaled && scalingState && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 flex items-start gap-2.5 text-xs">
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <div className="flex-1">
            <span className="font-bold text-amber-300">
              {scalingState.scaled_paths && scalingState.scaled_paths.length > 1
                ? `Multi-WAN Bandwidth Scaling Active (${scalingState.scaled_paths
                    .map(
                      (sp) =>
                        `Path #${sp.path_id}: ${sp.baseline_capacity_mbps} -> ${sp.effective_capacity_mbps} Mbps` +
                        (sp.scale_down_elapsed_sec > 0
                          ? ` [Hold ${sp.scale_down_elapsed_sec.toFixed(1)}/${scalingState.scale_down_hold_sec.toFixed(0)}s]`
                          : '')
                    )
                    .join(' · ')})`
                : `Dynamic Bandwidth Scaling Active (Path #${scalingState.scaled_path_id}: ${
                    scalingState.baseline_capacity_mbps ?? '?'
                  } -> ${scalingState.effective_capacity_mbps ?? '?'} Mbps)`}
            </span>
            {(!scalingState.scaled_paths || scalingState.scaled_paths.length <= 1) &&
              scalingState.scale_down_elapsed_sec > 0 && (
                <span className="ml-2 font-mono text-noc-secondary">
                  · Safe cooldown: {scalingState.scale_down_elapsed_sec.toFixed(1)}s / {scalingState.scale_down_hold_sec.toFixed(0)}s
                </span>
              )}
          </div>
        </div>
      )}

      {scalingError && (
        <div className="rounded-xl border border-red-500/50 bg-red-500/10 px-4 py-2.5 flex items-start gap-2.5 text-xs">
          <ShieldAlert className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-bold text-red-400">Bandwidth Scaling Enforcement Error: </span>
            <span className="text-noc-text">{scalingError}</span>
          </div>
        </div>
      )}

      {hasWarnings && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 flex items-start gap-2.5 text-xs">
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <div className="flex-1 space-y-0.5">
            <p className="font-semibold text-amber-400">
              Topology Warnings ({topologyWarnings.length})
            </p>
            {topologyWarnings.map((warning, idx) => (
              <p key={`${idx}-${warning}`} className="text-noc-secondary">
                {warning}
              </p>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
