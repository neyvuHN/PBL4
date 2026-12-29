'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  ArrowRightLeft,
  Bot,
  GitBranch,
  Lock,
  RotateCcw,
  Sliders,
} from 'lucide-react';
import { buildMatchFieldsFrom5Tuple } from '@/hooks/useNocTelemetry';
import {
  ChartSeriesPoint,
  EventCategory,
  EventSource,
  NetworkStatusPayload,
  OperationalConnectionState,
  PolicyMode,
  ScenarioCatalogResponse,
  ThemeMode,
  TopFlowInfo,
  TopologyData,
  TopologyLink,
  TopologyNode,
} from '@/types/network';
import { TrafficChart } from '@/components/common/TrafficChart';
import { ScenarioFaultLabPanel } from '@/components/control/ScenarioFaultLabPanel';

export const AUTO_AI_LOCKOUT_PROMPT = 'Switch to MANUAL mode to perform manual steering.';

export function isCandidatePathDown(
  pathId: string,
  links: TopologyLink[] | undefined
): boolean {
  if (!links || links.length === 0) {
    return false;
  }
  const normTarget = pathId.trim().replace(/^s(?=\d+$)/i, '');
  if (!normTarget) {
    return false;
  }
  return links.some((lnk) => {
    if (String(lnk.discovery_status || '').toUpperCase() !== 'DOWN') {
      return false;
    }
    const srcNorm = lnk.source.trim().replace(/^s(?=\d+$)/i, '');
    const dstNorm = lnk.target.trim().replace(/^s(?=\d+$)/i, '');
    return srcNorm === normTarget || dstNorm === normTarget;
  });
}

const IPV4_REGEX =
  /^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/;

interface ResolvedFlowEndpoint {
  ipv4: string | null;
  mac: string | null;
  displayLabel: string;
}

function resolveFlowEndpoint(rawValue: string, nodes: TopologyNode[]): ResolvedFlowEndpoint {
  const trimmed = rawValue.trim();
  if (IPV4_REGEX.test(trimmed)) {
    const matchedNode = nodes.find(
      (n) => n.ip && n.ip.split('/')[0].trim() === trimmed
    );
    return {
      ipv4: trimmed,
      mac: matchedNode?.mac ?? null,
      displayLabel: matchedNode ? `${trimmed} (${matchedNode.label})` : trimmed,
    };
  }

  if (trimmed.includes(':') && !trimmed.includes('.')) {
    const matchedNode = nodes.find(
      (n) => n.mac && n.mac.toLowerCase() === trimmed.toLowerCase()
    );
    const cleanIp = matchedNode?.ip ? matchedNode.ip.split('/')[0].trim() : null;
    if (cleanIp && IPV4_REGEX.test(cleanIp)) {
      return {
        ipv4: cleanIp,
        mac: trimmed,
        displayLabel: `${cleanIp} (${matchedNode?.label ?? trimmed})`,
      };
    }
    return {
      ipv4: null,
      mac: trimmed,
      displayLabel: matchedNode ? `${trimmed} (${matchedNode.label})` : trimmed,
    };
  }

  return { ipv4: null, mac: null, displayLabel: trimmed };
}

export function flowToMatchFields(
  flow: TopFlowInfo,
  nodes: TopologyNode[] = []
): Record<string, unknown> {
  const src = resolveFlowEndpoint(flow.src_ip, nodes);
  const dst = resolveFlowEndpoint(flow.dst_ip, nodes);

  if (src.ipv4 && dst.ipv4) {
    const match: Record<string, unknown> = {
      eth_type: 0x0800,
      ipv4_src: src.ipv4,
      ipv4_dst: dst.ipv4,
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

  if (src.mac && dst.mac) {
    return {
      eth_src: src.mac,
      eth_dst: dst.mac,
    };
  }

  throw new Error(
    `Cannot serialize match_fields for flow "${flow.src_ip} -> ${flow.dst_ip}": endpoint is neither IPv4 nor resolvable MAC.`
  );
}

interface AiTrafficControlViewProps {
  status: NetworkStatusPayload | null;
  topology?: TopologyData | null;
  connectionState: OperationalConnectionState;
  chartHistory: ChartSeriesPoint[];
  theme: ThemeMode;
  isMutating: boolean;
  controlError: string | null;
  onSetMode: (mode: PolicyMode) => Promise<void>;
  onReroute: (targetPathId: string, matchFields?: Record<string, unknown>) => Promise<void>;
  onRestore: () => Promise<void>;
  onRefreshTelemetry?: () => Promise<void>;
  onClearChartHistory?: () => void;
  onAppendLog?: (
    category: EventCategory,
    source: EventSource,
    title: string,
    details: string
  ) => void;
  initialScenarioCatalog?: ScenarioCatalogResponse | null;
}

const ORCHESTRATION_MODE_OPTIONS: ReadonlyArray<{
  value: PolicyMode;
  label: string;
  detail: string;
  activeClass: string;
}> = [
  {
    value: 'BASELINE_0',
    label: 'Case 0 · OSPF',
    detail: 'Static Dijkstra only (No reroute, no scaling)',
    activeClass: 'bg-slate-600 text-white border-slate-500',
  },
  {
    value: 'BASELINE_LEAST_LOADED',
    label: 'Least-Loaded',
    detail: 'Reactive Least-Loaded U_p only (α=1, β=0, γ=0; no GRU, no scaling)',
    activeClass: 'bg-amber-600 text-white border-amber-500',
  },
  {
    value: 'BASELINE_1',
    label: 'Case 1 · Reactive',
    detail: 'Reactive Cost(p) reroute on current_bw (No GRU, no scaling)',
    activeClass: 'bg-cyan-600 text-white border-cyan-500',
  },
  {
    value: 'AUTO_AI_STEER',
    label: 'Case 2 · AI Steer',
    detail: 'Proactive GRU + Cost(p) reroute (Dynamic Scaling OFF)',
    activeClass: 'bg-purple-600 text-white border-purple-500',
  },
  {
    value: 'AUTO_AI_SCALE',
    label: 'Case 3 · AI + Scale',
    detail: 'Proactive GRU + Cost(p) reroute + Dynamic Bandwidth Scaling ON',
    activeClass: 'bg-emerald-600 text-white border-emerald-500',
  },
  {
    value: 'MANUAL',
    label: 'MANUAL',
    detail: 'Operator manual REROUTE / RESTORE by 5-tuple flow',
    activeClass: 'bg-blue-600 text-white border-blue-500',
  },
];

export function AiTrafficControlView({
  status,
  topology = null,
  connectionState,
  chartHistory,
  theme,
  isMutating,
  controlError,
  onSetMode,
  onReroute,
  onRestore,
  onRefreshTelemetry,
  onClearChartHistory,
  onAppendLog,
  initialScenarioCatalog = null,
}: AiTrafficControlViewProps) {
  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' ||
    connectionState === 'BACKEND_OFFLINE' ||
    !status;

  const isManualLockout = !isDisconnected && status.mode !== 'MANUAL';
  const activeModeOption =
    ORCHESTRATION_MODE_OPTIONS.find(
      (opt) =>
        opt.value === status?.mode ||
        (opt.value === 'AUTO_AI_SCALE' && status?.mode === 'AUTO_AI')
    ) ?? null;
  const availablePaths = useMemo(
    () => status?.available_paths ?? [],
    [status?.available_paths]
  );
  const topFlows = useMemo(() => status?.top_flows ?? [], [status?.top_flows]);
  const activeFlowPaths = topology?.active_flow_paths ?? [];
  const steeredRoutesCount = activeFlowPaths.filter(
    (fp) => fp.routing_state === 'STEERED' || fp.state === 'STEERED_PATH'
  ).length;
  const defaultRoutesCount = activeFlowPaths.length - steeredRoutesCount;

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
    try {
      const matchFields = picked ? flowToMatchFields(picked, topology?.nodes ?? []) : undefined;
      await onReroute(selectedPathId, matchFields);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Invalid flow match criteria';
      console.warn('[AiTrafficControlView] Flow serialization error:', err);
      setLocalError(msg);
    }
  };

  const manualDisabled = isDisconnected || isManualLockout || isMutating;

  return (
    <div className="flex flex-col gap-5">
      {/* AI Readiness & Strategy Mode Bar (Case 0 / Case 1 / Case 2 / Case 3 / MANUAL) */}
      <div className="noc-panel rounded-2xl p-5 flex flex-col xl:flex-row xl:items-center justify-between gap-4">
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
                  ? `PyTorch GRU Active${
                      typeof status.forecast_horizon_seconds === 'number' && status.forecast_horizon_seconds > 0
                        ? ` (T+${status.forecast_horizon_seconds}s)`
                        : ''
                    } · ${
                      status.is_ai_warmup
                        ? `Warming up (${status.ai_history_len ?? 0}/${status.ai_lookback ?? '?'})`
                        : status.predicted_bandwidth !== null && status.predicted_bandwidth !== undefined
                          ? `Forecast ${status.predicted_bandwidth.toFixed(2)} Mbps`
                          : 'Forecast N/A'
                    } vs Threshold ${status.surge_threshold_mbps.toFixed(1)} Mbps`
                  : `Heuristic Predictor Active (No AI checkpoint) · Threshold ${status.surge_threshold_mbps.toFixed(1)} Mbps`}
            </p>
            {activeModeOption && (
              <p className="text-[11px] font-medium text-noc-secondary mt-1">
                Active Strategy: <span className="font-mono font-bold">{activeModeOption.label}</span> —{' '}
                {activeModeOption.detail}
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Orchestration Strategy Mode">
          {ORCHESTRATION_MODE_OPTIONS.map((opt) => {
            const isSelected =
              status?.mode === opt.value ||
              (opt.value === 'AUTO_AI_SCALE' && status?.mode === 'AUTO_AI');
            return (
              <button
                key={opt.value}
                type="button"
                aria-pressed={isSelected}
                disabled={isDisconnected || isMutating}
                onClick={() => void onSetMode(opt.value)}
                title={opt.detail}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition-colors ${
                  isSelected
                    ? opt.activeClass
                    : 'noc-card text-noc-secondary hover:text-noc-text border-noc-border disabled:opacity-50'
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Autonomous Lockout Prompt (FR-010 / Option C) */}
      {isManualLockout && (
        <div
          role="status"
          className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 flex items-center gap-2.5 text-xs font-medium text-amber-300"
        >
          <Lock className="w-4 h-4 text-amber-400 shrink-0" />
          <span>{AUTO_AI_LOCKOUT_PROMPT}</span>
        </div>
      )}

      {/* Live Scenario Runner & Physical Link Fault Injector (Mininet Control) */}
      <ScenarioFaultLabPanel
        connectionState={connectionState}
        topology={topology}
        onRefreshTelemetry={onRefreshTelemetry}
        onAppendLog={onAppendLog}
        initialCatalog={initialScenarioCatalog}
      />

      {/* Forecast Comparison Chart */}
      <TrafficChart
        history={chartHistory}
        connectionState={connectionState}
        theme={theme}
        heightClass="h-[240px]"
        forecastHorizonSeconds={status?.forecast_horizon_seconds ?? null}
        status={status}
        onClearHistory={onClearChartHistory}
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
                const isDown = isCandidatePathDown(p.path_id, topology?.links);

                return (
                  <button
                    key={p.path_id}
                    type="button"
                    onClick={() => setSelectedPathId(p.path_id)}
                    className={`text-left rounded-xl p-3 border transition-colors ${
                      isChosen
                        ? 'border-noc-accent bg-blue-500/10'
                        : isDown
                          ? 'noc-card border-rose-500/40 opacity-85 hover:border-rose-500/60'
                          : 'noc-card border-noc-border hover:border-noc-borderStrong'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-noc-text">
                        {p.label} <span className="font-mono text-noc-muted">(#{p.path_id})</span>
                      </span>
                      <div className="flex items-center gap-1.5">
                        {isDown && (
                          <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-rose-500/15 text-rose-400 border border-rose-500/40">
                            DOWN
                          </span>
                        )}
                        {isActive && (
                          <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/40">
                            ACTIVE
                          </span>
                        )}
                      </div>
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
                  {topFlows.map((f) => {
                    const srcDisplay = resolveFlowEndpoint(f.src_ip, topology?.nodes ?? []).displayLabel;
                    const dstDisplay = resolveFlowEndpoint(f.dst_ip, topology?.nodes ?? []).displayLabel;
                    return (
                      <option key={f.flow_id} value={f.flow_id}>
                        {srcDisplay} → {dstDisplay} ({f.protocol}
                        {f.dst_port ? `:${f.dst_port}` : ''}) · {f.bandwidth_mbps.toFixed(2)} Mbps ·{' '}
                        {f.switch_name}
                      </option>
                    );
                  })}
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

      {/* Per-Flow Installed Paths (from Ryu Controller /v1.0/topology/active_routes) */}
      <section className="noc-panel rounded-2xl p-5 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
              <GitBranch className="w-4 h-4 text-noc-steered" />
              Active Installed Routes — Host-to-Host MAC Paths ({activeFlowPaths.length})
            </h3>
            <p className="text-[11px] text-noc-muted mt-0.5">
              Live forwarding rules installed per host MAC pair (showing DEFAULT vs STEERED transit paths separately from 5-tuple Heavy Flows).
            </p>
          </div>
          {!isDisconnected && (
            <div className="flex items-center gap-2 text-[11px] font-mono">
              <span className="px-2 py-0.5 rounded-full bg-purple-500/15 border border-purple-500/40 text-purple-300">
                STEERED: {steeredRoutesCount}
              </span>
              <span className="px-2 py-0.5 rounded-full bg-blue-500/15 border border-blue-500/40 text-blue-300">
                DEFAULT: {defaultRoutesCount}
              </span>
            </div>
          )}
        </div>

        {isDisconnected ? (
          <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
            Unavailable while backend is disconnected.
          </p>
        ) : activeFlowPaths.length === 0 ? (
          <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
            Network idle — zero active OpenFlow forwarding routes reported in `topology.active_flow_paths`.
          </p>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-2.5 max-h-[300px] overflow-y-auto pr-1">
            {activeFlowPaths.map((fp, idx) => {
              const isSteered =
                fp.routing_state === 'STEERED' || fp.state === 'STEERED_PATH';
              const hopChain =
                fp.path_nodes && fp.path_nodes.length > 0
                  ? fp.path_nodes.join(' → ')
                  : fp.links.map((lk) => lk.from).concat(fp.links[fp.links.length - 1]?.to ?? '').filter(Boolean).join(' → ');

              return (
                <div
                  key={`${fp.flow_id}-${idx}`}
                  className="noc-card rounded-xl p-3 text-xs flex flex-col gap-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-noc-text truncate">
                      {fp.source} → {fp.target}
                    </span>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {fp.active_path_id && (
                        <span className="px-2 py-0.5 text-[10px] font-mono rounded-full bg-noc-elevated border border-noc-border text-noc-secondary">
                          Path #{fp.active_path_id}
                        </span>
                      )}
                      <span
                        className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${
                          isSteered
                            ? 'bg-purple-500/20 border-purple-500/40 text-purple-300'
                            : 'bg-blue-500/15 border-blue-500/40 text-blue-300'
                        }`}
                      >
                        {isSteered ? 'STEERED' : 'DEFAULT'}
                      </span>
                    </div>
                  </div>
                  <div className="font-mono text-[11px] text-noc-muted break-all">
                    {hopChain || 'No switch hops recorded'}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
