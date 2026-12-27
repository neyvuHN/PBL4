'use client';

import React from 'react';
import { Activity, BrainCircuit, Gauge, GitFork } from 'lucide-react';
import { NetworkStatusPayload, OperationalConnectionState } from '@/types/network';

interface MetricsCardsProps {
  status: NetworkStatusPayload | null;
  connectionState: OperationalConnectionState;
}

export function MetricsCards({ status, connectionState }: MetricsCardsProps) {
  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' ||
    connectionState === 'BACKEND_OFFLINE' ||
    !status;

  const availablePaths = status?.available_paths ?? [];
  const isIdle =
    !isDisconnected && (status.routing_state === 'IDLE' || status.active_path_id === 'IDLE');

  const activePathObj =
    !isDisconnected && !isIdle && status.active_path_id
      ? availablePaths.find((p) => p.path_id === status.active_path_id) ?? null
      : null;

  const trackedScopeLabel = isDisconnected
    ? 'N/A'
    : isIdle
      ? 'None (Network Idle)'
      : activePathObj
        ? `${activePathObj.label} (#${activePathObj.path_id})`
        : status.active_path_id
          ? `Path #${status.active_path_id}`
          : 'N/A';

  const isWarmingUp = !isDisconnected && Boolean(status.is_ai_warmup);
  const historyLen = status?.ai_history_len;
  const lookback = status?.ai_lookback;
  const warmupSuffix =
    typeof historyLen === 'number' && typeof lookback === 'number' && lookback > 0
      ? ` (${historyLen}/${lookback})`
      : '';
  const actualBw = isDisconnected ? 'N/A' : `${status.current_bandwidth.toFixed(2)} Mbps`;
  const predictedBw = isDisconnected
    ? 'N/A'
    : isWarmingUp
      ? `Warming up${warmupSuffix}`
      : status.predicted_bandwidth !== null && status.predicted_bandwidth !== undefined
        ? `${status.predicted_bandwidth.toFixed(2)} Mbps`
        : 'N/A';

  const thresholdLabel = isDisconnected
    ? 'Threshold: N/A'
    : isIdle || status.surge_threshold_mbps <= 0
      ? `Threshold: N/A (${Math.round(status.surge_threshold_ratio * 100)}% when active)`
      : `Threshold: ${status.surge_threshold_mbps.toFixed(1)} Mbps (${Math.round(status.surge_threshold_ratio * 100)}%)`;

  const latencyLabel =
    isDisconnected || isIdle || status.latency_ms === null || status.latency_ms === undefined
      ? 'N/A'
      : `${status.latency_ms.toFixed(2)} ms`;
  const lossLabel =
    isDisconnected || isIdle || status.packet_loss === null || status.packet_loss === undefined
      ? 'N/A'
      : `${status.packet_loss.toFixed(2)}%`;

  const activePathTitle = isDisconnected
    ? 'N/A'
    : isIdle
      ? 'IDLE'
      : activePathObj
        ? activePathObj.label
        : status.active_path_id
          ? `Path #${status.active_path_id}`
          : 'None';

  const scalingState = !isDisconnected ? status.scaling_state : undefined;
  const isScaled = Boolean(scalingState?.is_scaled);
  const scaledList = scalingState?.scaled_paths ?? [];
  const scalingStatusLabel = isScaled
    ? scaledList.length > 1
      ? `Scaled ${scaledList
          .map((sp) => `#${sp.path_id}: ${sp.baseline_capacity_mbps}->${sp.effective_capacity_mbps}M`)
          .join(', ')}`
      : `Scaled #${scalingState?.scaled_path_id}: ${scalingState?.baseline_capacity_mbps ?? '?'} -> ${scalingState?.effective_capacity_mbps ?? '?'} Mbps` +
        (scalingState && scalingState.scale_down_elapsed_sec > 0
          ? ` (Hold ${scalingState.scale_down_elapsed_sec.toFixed(1)}/${scalingState.scale_down_hold_sec.toFixed(0)}s)`
          : '')
    : null;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      <div className="noc-panel rounded-xl p-4 flex flex-col justify-between">
        <div className="flex items-center justify-between text-xs text-noc-muted">
          <span className="font-semibold uppercase tracking-wider">Actual Bandwidth</span>
          <Activity className="w-4 h-4 text-noc-accent" />
        </div>
        <div className="mt-2 flex items-baseline justify-between gap-2">
          <span className="text-2xl font-bold font-mono text-noc-text">{actualBw}</span>
          {!isDisconnected && status.surge_active && (
            <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-red-500/20 text-red-400 border border-red-500/40">
              SURGE
            </span>
          )}
        </div>
        <div className="mt-2 text-[11px] text-noc-muted space-y-0.5">
          <p className="truncate font-medium text-noc-secondary">Scope: {trackedScopeLabel}</p>
          <p className="font-mono">
            {isDisconnected ? 'Active Switches: N/A' : `Active Switches: ${status.active_switches}`}
          </p>
        </div>
      </div>

      <div className="noc-panel rounded-xl p-4 flex flex-col justify-between">
        <div className="flex items-center justify-between text-xs text-noc-muted">
          <span className="font-semibold uppercase tracking-wider">
            {!isDisconnected &&
            typeof status.forecast_horizon_seconds === 'number' &&
            status.forecast_horizon_seconds > 0
              ? `AI Forecast (T+${status.forecast_horizon_seconds}s)`
              : 'AI Forecast'}
          </span>
          <BrainCircuit className="w-4 h-4 text-noc-steered" />
        </div>
        <div className="mt-2">
          <span className="text-2xl font-bold font-mono text-noc-text">{predictedBw}</span>
        </div>
        <div className="mt-2 text-[11px] text-noc-muted space-y-0.5">
          <p className="truncate font-medium text-noc-secondary">Scope: {trackedScopeLabel}</p>
          <p>
            {isDisconnected
              ? 'Model: N/A'
              : status.has_ai_checkpoint
                ? 'PyTorch GRU Checkpoint Loaded'
                : 'Heuristic Predictor (No Checkpoint)'}
          </p>
        </div>
      </div>

      <div className="noc-panel rounded-xl p-4 flex flex-col justify-between">
        <div className="flex items-center justify-between text-xs text-noc-muted">
          <span className="font-semibold uppercase tracking-wider">Active Transit Path</span>
          <GitFork className="w-4 h-4 text-emerald-400" />
        </div>
        <div className="mt-2 flex items-baseline justify-between gap-2">
          <span className="text-lg font-bold font-mono text-noc-text truncate">
            {activePathTitle}
          </span>
          {!isDisconnected && (
            <div className="flex items-center gap-1.5 shrink-0">
              {isScaled && (
                <span className="px-2 py-0.5 text-[10px] font-bold rounded-full border bg-amber-500/20 text-amber-300 border-amber-500/40">
                  SCALED
                </span>
              )}
              <span
                className={`px-2 py-0.5 text-[10px] font-bold rounded-full border shrink-0 ${
                  status.routing_state === 'STEERED'
                    ? 'bg-purple-500/20 text-purple-400 border-purple-500/40'
                    : status.routing_state === 'IDLE'
                      ? 'bg-noc-elevated text-noc-muted border-noc-border'
                      : 'bg-emerald-500/15 text-emerald-400 border-emerald-500/40'
                }`}
              >
                {status.routing_state}
              </span>
            </div>
          )}
        </div>
        <div className="mt-2 text-[11px] text-noc-muted space-y-0.5">
          <p className="truncate font-medium text-noc-secondary">
            {isDisconnected
              ? 'Scope: N/A'
              : isIdle
                ? 'No active traffic path selected'
                : `Active ID: #${status.active_path_id ?? 'N/A'}`}
          </p>
          <p className="font-mono">{thresholdLabel}</p>
          {scalingStatusLabel && (
            <p className="font-mono text-amber-300 truncate">{scalingStatusLabel}</p>
          )}
        </div>
      </div>

      <div className="noc-panel rounded-xl p-4 flex flex-col justify-between">
        <div className="flex items-center justify-between text-xs text-noc-muted">
          <span className="font-semibold uppercase tracking-wider">Latency & Packet Loss</span>
          <Gauge className="w-4 h-4 text-amber-400" />
        </div>
        <div className="mt-2 flex items-baseline gap-3">
          <span className="text-2xl font-bold font-mono text-noc-text">{latencyLabel}</span>
          <span className="text-sm font-mono text-noc-secondary">/ {lossLabel}</span>
        </div>
        <div className="mt-2 text-[11px] text-noc-muted space-y-0.5">
          <p className="truncate font-medium text-noc-secondary">Scope: {trackedScopeLabel}</p>
          <p>
            {isDisconnected
              ? 'Active Probe Telemetry Offline'
              : isIdle
                ? 'Per-link RTT available in Diagnostics'
                : `Mode: ${status.mode} · Top Flows: ${status.top_flows.length}`}
          </p>
        </div>
      </div>
    </div>
  );
}
