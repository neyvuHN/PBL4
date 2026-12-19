'use client';

import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowRightLeft,
  Bot,
  Lock,
  RotateCcw,
  Sliders,
} from 'lucide-react';
import { buildMatchFieldsFrom5Tuple } from '@/hooks/useNocTelemetry';
import {
  ChartSeriesPoint,
  NetworkStatusPayload,
  OperationalConnectionState,
  PolicyMode,
  ThemeMode,
  TopFlowInfo,
} from '@/types/network';
import { TrafficChart } from '@/components/common/TrafficChart';

export const AUTO_AI_LOCKOUT_PROMPT = 'Switch to MANUAL mode to perform manual steering.';

function flowToMatchFields(flow: TopFlowInfo): Record<string, unknown> {
  const match: Record<string, unknown> = {
    eth_type: 0x0800,
    ipv4_src: flow.src_ip,
    ipv4_dst: flow.dst_ip,
  };
  const proto = flow.protocol.toUpperCase();
  const parsedPort =
    flow.dst_port !== null && flow.dst_port !== undefined ? Number(flow.dst_port) : NaN;

  if (proto === 'TCP') {
    match.ip_proto = 6;
    if (Number.isInteger(parsedPort) && parsedPort > 0) {
      match.tcp_dst = parsedPort;
    }
  } else if (proto === 'UDP') {
    match.ip_proto = 17;
    if (Number.isInteger(parsedPort) && parsedPort > 0) {
      match.udp_dst = parsedPort;
    }
  }
  return match;
}

interface AiTrafficControlViewProps {
  status: NetworkStatusPayload | null;
  connectionState: OperationalConnectionState;
  chartHistory: ChartSeriesPoint[];
  theme: ThemeMode;
  isMutating: boolean;
  controlError: string | null;
  onSetMode: (mode: PolicyMode) => Promise<void>;
  onReroute: (targetPathId: string, matchFields?: Record<string, unknown>) => Promise<void>;
  onRestore: () => Promise<void>;
}

export function AiTrafficControlView({
  status,
  connectionState,
  chartHistory,
  theme,
  isMutating,
  controlError,
  onSetMode,
  onReroute,
  onRestore,
}: AiTrafficControlViewProps) {
  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' ||
    connectionState === 'BACKEND_OFFLINE' ||
    !status;

  const isAutoAi = status?.mode === 'AUTO_AI';
  const availablePaths = status?.available_paths ?? [];
  const topFlows = status?.top_flows ?? [];

  const [selectedPathId, setSelectedPathId] = useState<string>('');
  const [matchMode, setMatchMode] = useState<'top_flow' | 'custom_tuple'>('top_flow');
  const [selectedFlowId, setSelectedFlowId] = useState<string>('');
  const [ipv4Src, setIpv4Src] = useState<string>('');
  const [ipv4Dst, setIpv4Dst] = useState<string>('');
  const [ipProto, setIpProto] = useState<'6' | '17' | ''>('6');
  const [dstPort, setDstPort] = useState<string>('');
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (availablePaths.length === 0) {
      setSelectedPathId('');
      return;
    }
    const stillValid = availablePaths.some((p) => p.path_id === selectedPathId);
    if (!stillValid) {
      const alternate = availablePaths.find((p) => p.path_id !== status?.active_path_id);
      setSelectedPathId((alternate ?? availablePaths[0]).path_id);
    }
  }, [availablePaths, selectedPathId, status?.active_path_id]);

  useEffect(() => {
    if (topFlows.length > 0 && !topFlows.some((f) => f.flow_id === selectedFlowId)) {
      setSelectedFlowId(topFlows[0].flow_id);
    }
  }, [selectedFlowId, topFlows]);

  const handleRerouteSubmit = async () => {
    setLocalError(null);
    if (!selectedPathId) {
      setLocalError('Select a target candidate path before triggering REROUTE.');
      return;
    }

    if (matchMode === 'custom_tuple') {
      try {
        const parsedPort = dstPort.trim() ? Number(dstPort.trim()) : null;
        const parsedProto = ipProto === '6' ? 6 : ipProto === '17' ? 17 : null;
        const matchFields = buildMatchFieldsFrom5Tuple({
          ipv4_src: ipv4Src,
          ipv4_dst: ipv4Dst,
          ip_proto: parsedProto,
          dst_port: parsedPort,
        });
        await onReroute(selectedPathId, matchFields);
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Invalid 5-tuple match fields';
        console.warn('[AiTrafficControlView] Custom 5-tuple validation error:', err);
        setLocalError(msg);
      }
      return;
    }

    const picked = topFlows.find((f) => f.flow_id === selectedFlowId);
    await onReroute(selectedPathId, picked ? flowToMatchFields(picked) : undefined);
  };

  const manualDisabled = isDisconnected || isAutoAi || isMutating;

  return (
    <div className="flex flex-col gap-5">
      {/* AI Readiness & Mode Bar */}
      <div className="noc-panel rounded-2xl p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-xl bg-purple-500/15 border border-purple-500/40 flex items-center justify-center shrink-0">
            <Bot className="w-5 h-5 text-purple-400" />
          </div>
          <div>
            <h2 className="text-base font-bold text-noc-text">
              AI Prediction & Traffic Orchestration Control
            </h2>
            <p className="text-xs text-noc-muted mt-0.5">
              {isDisconnected
                ? 'Backend offline — orchestration readiness unavailable.'
                : status.has_ai_checkpoint
                  ? `PyTorch GRU Active · Forecast ${status.predicted_bandwidth.toFixed(2)} Mbps vs Threshold ${status.surge_threshold_mbps.toFixed(1)} Mbps`
                  : `Heuristic Predictor Active (No AI checkpoint) · Threshold ${status.surge_threshold_mbps.toFixed(1)} Mbps`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={isDisconnected || isMutating}
            onClick={() => void onSetMode('AUTO_AI')}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
              status?.mode === 'AUTO_AI'
                ? 'bg-purple-600 text-white border-purple-500'
                : 'noc-card text-noc-secondary hover:text-noc-text border-noc-border disabled:opacity-50'
            }`}
          >
            AUTO_AI
          </button>
          <button
            type="button"
            disabled={isDisconnected || isMutating}
            onClick={() => void onSetMode('MANUAL')}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
              status?.mode === 'MANUAL'
                ? 'bg-blue-600 text-white border-blue-500'
                : 'noc-card text-noc-secondary hover:text-noc-text border-noc-border disabled:opacity-50'
            }`}
          >
            MANUAL
          </button>
        </div>
      </div>

      {/* AUTO_AI Lockout Prompt (FR-010 / Option C) */}
      {isAutoAi && (
        <div
          role="status"
          className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 flex items-center gap-2.5 text-xs font-medium text-amber-300"
        >
          <Lock className="w-4 h-4 text-amber-400 shrink-0" />
          <span>{AUTO_AI_LOCKOUT_PROMPT}</span>
        </div>
      )}

      {/* Forecast Comparison Chart */}
      <TrafficChart
        history={chartHistory}
        connectionState={connectionState}
        theme={theme}
        heightClass="h-[240px]"
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Dynamic Discovered Candidate Paths (Topology-agnostic) */}
        <section className="noc-panel rounded-2xl p-5 flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
              <ArrowRightLeft className="w-4 h-4 text-noc-accent" />
              Discovered Candidate Paths ({availablePaths.length})
            </h3>
            <span className="text-xs font-mono text-noc-muted">
              Active: {status?.active_path_id ? `Path ${status.active_path_id}` : 'N/A'}
            </span>
          </div>

          {availablePaths.length === 0 ? (
            <div className="noc-card rounded-xl p-4 text-xs text-noc-muted">
              {isDisconnected
                ? 'Unavailable while backend is disconnected.'
                : 'No candidate transit paths discovered from current topology graph.'}
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {availablePaths.map((p) => {
                const isActive = status?.active_path_id === p.path_id;
                const isChosen = selectedPathId === p.path_id;

                return (
                  <button
                    key={p.path_id}
                    type="button"
                    onClick={() => setSelectedPathId(p.path_id)}
                    className={`text-left rounded-xl p-3 border transition-colors ${
                      isChosen
                        ? 'border-noc-accent bg-blue-500/10'
                        : 'noc-card border-noc-border hover:border-noc-borderStrong'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-noc-text">
                        {p.label} <span className="font-mono text-noc-muted">(#{p.path_id})</span>
                      </span>
                      {isActive && (
                        <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/40">
                          ACTIVE
                        </span>
                      )}
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] font-mono text-noc-muted">
                      <span>Capacity: {p.capacity_mbps} Mbps</span>
                      <span>Base Delay: {p.base_delay_ms} ms</span>
                      <span>OSPF Cost: {p.ospf_cost}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        {/* Flow Selection & Manual Execution */}
        <section className="noc-panel rounded-2xl p-5 flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
              <Sliders className="w-4 h-4 text-noc-accent" />
              Flow Match Criteria & Steering Execution
            </h3>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setLocalError(null);
                setMatchMode('top_flow');
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                matchMode === 'top_flow'
                  ? 'border-noc-accent bg-blue-500/15 text-noc-accent'
                  : 'noc-card border-noc-border text-noc-secondary'
              }`}
            >
              Active Heavy Flow ({topFlows.length})
            </button>
            <button
              type="button"
              onClick={() => {
                setLocalError(null);
                setMatchMode('custom_tuple');
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                matchMode === 'custom_tuple'
                  ? 'border-noc-accent bg-blue-500/15 text-noc-accent'
                  : 'noc-card border-noc-border text-noc-secondary'
              }`}
            >
              Custom 5-Tuple (IDLE Pre-Install)
            </button>
          </div>

          {matchMode === 'top_flow' ? (
            <div className="flex flex-col gap-2">
              {topFlows.length === 0 ? (
                <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
                  No active heavy flows in telemetry (`top_flows` empty). Switch to Custom 5-Tuple to pre-install a steering rule while IDLE, or trigger REROUTE to inspect strict backend validation.
                </p>
              ) : (
                <select
                  aria-label="Select Active Flow"
                  value={selectedFlowId}
                  onChange={(ev) => setSelectedFlowId(ev.target.value)}
                  className="w-full rounded-xl px-3 py-2 text-xs bg-noc-input text-noc-text border border-noc-borderStrong"
                >
                  {topFlows.map((f) => (
                    <option key={f.flow_id} value={f.flow_id}>
                      {f.src_ip} → {f.dst_ip} ({f.protocol}
                      {f.dst_port ? `:${f.dst_port}` : ''}) · {f.bandwidth_mbps.toFixed(2)} Mbps ·{' '}
                      {f.switch_name}
                    </option>
                  ))}
                </select>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <label className="flex flex-col gap-1">
                <span className="text-noc-muted">Source IPv4</span>
                <input
                  type="text"
                  placeholder="e.g. 10.0.1.10"
                  value={ipv4Src}
                  onChange={(e) => setIpv4Src(e.target.value)}
                  className="rounded-lg px-3 py-2 bg-noc-input text-noc-text border border-noc-borderStrong font-mono"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-noc-muted">Destination IPv4</span>
                <input
                  type="text"
                  placeholder="e.g. 10.0.2.20"
                  value={ipv4Dst}
                  onChange={(e) => setIpv4Dst(e.target.value)}
                  className="rounded-lg px-3 py-2 bg-noc-input text-noc-text border border-noc-borderStrong font-mono"
                />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-noc-muted">IP Protocol</span>
                <select
                  value={ipProto}
                  onChange={(e) => setIpProto(e.target.value as '6' | '17' | '')}
                  className="rounded-lg px-3 py-2 bg-noc-input text-noc-text border border-noc-borderStrong"
                >
                  <option value="6">TCP (6)</option>
                  <option value="17">UDP (17)</option>
                  <option value="">IPv4 Only (Any L4)</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-noc-muted">Destination Port (Optional)</span>
                <input
                  type="number"
                  min={1}
                  max={65535}
                  placeholder="e.g. 5201"
                  value={dstPort}
                  onChange={(e) => setDstPort(e.target.value)}
                  className="rounded-lg px-3 py-2 bg-noc-input text-noc-text border border-noc-borderStrong font-mono"
                />
              </label>
            </div>
          )}

          {(localError || controlError) && (
            <div
              role="alert"
              className="rounded-xl border border-red-500/45 bg-red-500/10 p-3 text-xs text-red-300 flex items-start gap-2"
            >
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
              <span>{localError || controlError}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              disabled={manualDisabled || !selectedPathId}
              onClick={() => void handleRerouteSubmit()}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-purple-600 hover:bg-purple-500 text-white disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
            >
              <ArrowRightLeft className="w-3.5 h-3.5" />
              REROUTE{selectedPathId ? ` → Path ${selectedPathId}` : ''}
            </button>

            <button
              type="button"
              disabled={manualDisabled}
              onClick={() => {
                setLocalError(null);
                void onRestore();
              }}
              className="px-4 py-2 rounded-xl text-xs font-bold noc-card border border-noc-borderStrong hover:bg-noc-elevated text-noc-text disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              RESTORE Default
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
