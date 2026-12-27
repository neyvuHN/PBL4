'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getPublicApiUrl, getPublicWsUrl } from '@/lib/config';
import {
  ControlPayload,
  TELEMETRY_RECONNECT_BACKOFF_MS,
  networkService,
} from '@/services/networkService';
import {
  ChartSeriesPoint,
  ControlResponse,
  Custom5TupleMatch,
  EventCategory,
  EventSource,
  NetworkStatusPayload,
  OperationalConnectionState,
  PolicyMode,
  PortStatusEvent,
  TopologyData,
  UnifiedEventLogEntry,
} from '@/types/network';

export const MAX_CHART_POINTS = 1000;
export const MAX_EVENT_LOGS = 100;
export const TOPOLOGY_POLL_INTERVAL_MS = 1000;

function formatClock(epochMs: number): string {
  const d = new Date(epochMs);
  return d.toLocaleTimeString('en-GB', { hour12: false });
}

export function deriveConnectionState(params: {
  configError: string | null;
  isBackendOnline: boolean;
  status: NetworkStatusPayload | null;
  topology: TopologyData | null;
}): OperationalConnectionState {
  if (params.configError) {
    return 'BACKEND_CONFIG_ERROR';
  }
  if (!params.isBackendOnline || !params.status) {
    return 'BACKEND_OFFLINE';
  }
  if (!params.status.is_controller_connected) {
    return 'CONTROLLER_OFFLINE';
  }

  const hasMeasuredLinkTraffic = Boolean(
    params.topology && params.topology.links.some((lnk) => lnk.current_traffic_mbps > 0)
  );
  const isIdle =
    params.status.routing_state === 'IDLE' &&
    params.status.current_bandwidth === 0 &&
    params.status.top_flows.length === 0 &&
    !hasMeasuredLinkTraffic;

  return isIdle ? 'LIVE_IDLE' : 'LIVE_ACTIVE';
}

function extractSnapshotChartFields(snapshot: NetworkStatusPayload) {
  const hasActiveThreshold =
    snapshot.routing_state !== 'IDLE' &&
    snapshot.active_path_id !== 'IDLE' &&
    snapshot.surge_threshold_mbps > 0;
  const isAiWarmup = Boolean(snapshot.is_ai_warmup) || snapshot.predicted_bandwidth === null;
  return {
    actualBandwidth: snapshot.current_bandwidth,
    predictedBandwidth: isAiWarmup ? null : snapshot.predicted_bandwidth,
    isAiWarmup,
    thresholdMbps: hasActiveThreshold ? snapshot.surge_threshold_mbps : null,
    latencyMs: snapshot.latency_ms ?? null,
    packetLossPct: snapshot.packet_loss ?? null,
    activePathCapacityMbps: snapshot.active_path_capacity_mbps ?? null,
    mode: snapshot.mode,
    activePathId: snapshot.active_path_id,
    routingState: snapshot.routing_state,
    isScaled: snapshot.scaling_state ? Boolean(snapshot.scaling_state.is_scaled) : null,
    effectiveCapacityMbps: snapshot.scaling_state?.effective_capacity_mbps ?? null,
    lastScalingAction: snapshot.scaling_state?.last_scaling_action ?? null,
    surgeThresholdRatio: snapshot.surge_threshold_ratio ?? null,
    scaledPaths: snapshot.scaling_state?.scaled_paths
      ? snapshot.scaling_state.scaled_paths.map((sp) => ({ ...sp }))
      : [],
  };
}

export function appendChartSample(
  history: ChartSeriesPoint[],
  snapshot: NetworkStatusPayload,
  nowMs?: number
): ChartSeriesPoint[] {
  const fields = extractSnapshotChartFields(snapshot);
  const incomingSeq =
    typeof snapshot.telemetry_seq === 'number' && Number.isFinite(snapshot.telemetry_seq)
      ? snapshot.telemetry_seq
      : undefined;
  const resolvedTimeMs =
    nowMs !== undefined
      ? nowMs
      : typeof snapshot.measured_at === 'number' && Number.isFinite(snapshot.measured_at)
        ? snapshot.measured_at * 1000
        : Date.now();

  if (incomingSeq !== undefined && history.length > 0) {
    const last = history[history.length - 1];
    if (!last.isDisconnectionMarker && last.telemetrySeq === incomingSeq) {
      const prevPathsKey = (last.scaledPaths ?? [])
        .map((sp) => `${sp.path_id}:${sp.effective_capacity_mbps}`)
        .join(',');
      const nextPathsKey = fields.scaledPaths
        .map((sp) => `${sp.path_id}:${sp.effective_capacity_mbps}`)
        .join(',');
      if (
        last.thresholdMbps === fields.thresholdMbps &&
        last.predictedBandwidth === fields.predictedBandwidth &&
        last.isAiWarmup === fields.isAiWarmup &&
        last.actualBandwidth === fields.actualBandwidth &&
        last.latencyMs === fields.latencyMs &&
        last.packetLossPct === fields.packetLossPct &&
        last.activePathCapacityMbps === fields.activePathCapacityMbps &&
        last.isScaled === fields.isScaled &&
        last.effectiveCapacityMbps === fields.effectiveCapacityMbps &&
        last.lastScalingAction === fields.lastScalingAction &&
        last.surgeThresholdRatio === fields.surgeThresholdRatio &&
        prevPathsKey === nextPathsKey
      ) {
        return history;
      }
      const updatedLast: ChartSeriesPoint = {
        ...last,
        ...fields,
      };
      return [...history.slice(0, -1), updatedLast];
    }
  }

  const nextPoint: ChartSeriesPoint = {
    timestamp: formatClock(resolvedTimeMs),
    measuredAtMs: resolvedTimeMs,
    ...fields,
    ...(incomingSeq !== undefined ? { telemetrySeq: incomingSeq } : {}),
  };
  return [...history, nextPoint].slice(-MAX_CHART_POINTS);
}

export function freezeChartOnDisconnect(
  history: ChartSeriesPoint[],
  nowMs = Date.now()
): ChartSeriesPoint[] {
  if (history.length === 0) {
    return history;
  }
  const last = history[history.length - 1];
  if (last?.isDisconnectionMarker) {
    return history;
  }
  const marker: ChartSeriesPoint = {
    timestamp: formatClock(nowMs),
    measuredAtMs: nowMs,
    actualBandwidth: null,
    predictedBandwidth: null,
    isAiWarmup: null,
    thresholdMbps: null,
    latencyMs: null,
    packetLossPct: null,
    activePathCapacityMbps: null,
    isScaled: null,
    effectiveCapacityMbps: null,
    lastScalingAction: null,
    surgeThresholdRatio: null,
    scaledPaths: [],
    isDisconnectionMarker: true,
  };
  return [...history, marker].slice(-MAX_CHART_POINTS);
}

export function buildMatchFieldsFrom5Tuple(tuple: Custom5TupleMatch): Record<string, unknown> {
  const ipv4Regex =
    /^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/;

  const src = tuple.ipv4_src.trim();
  const dst = tuple.ipv4_dst.trim();

  if (!ipv4Regex.test(src)) {
    throw new Error(`Invalid source IPv4 address: "${tuple.ipv4_src}"`);
  }
  if (!ipv4Regex.test(dst)) {
    throw new Error(`Invalid destination IPv4 address: "${tuple.ipv4_dst}"`);
  }

  const match: Record<string, unknown> = {
    eth_type: 0x0800,
    ipv4_src: src,
    ipv4_dst: dst,
  };

  if (tuple.ip_proto === 6 || tuple.ip_proto === 17) {
    match.ip_proto = tuple.ip_proto;
    if (tuple.dst_port !== null && tuple.dst_port !== undefined) {
      if (!Number.isInteger(tuple.dst_port) || tuple.dst_port < 1 || tuple.dst_port > 65535) {
        throw new Error(`Destination port must be an integer between 1 and 65535`);
      }
      if (tuple.ip_proto === 6) {
        match.tcp_dst = tuple.dst_port;
      } else {
        match.udp_dst = tuple.dst_port;
      }
    }
  } else if (tuple.dst_port !== null && tuple.dst_port !== undefined) {
    throw new Error('Select TCP or UDP protocol before specifying a destination port');
  }

  return match;
}

export function appendLogEntries(
  existing: UnifiedEventLogEntry[],
  incoming: UnifiedEventLogEntry[]
): UnifiedEventLogEntry[] {
  if (incoming.length === 0) {
    return existing;
  }
  const merged = [...incoming, ...existing];
  return merged.slice(0, MAX_EVENT_LOGS);
}

export function buildPortEventKey(ev: PortStatusEvent): string {
  return `${String(ev.dpid)}-${ev.port_no}-${ev.timestamp}-${ev.status}`;
}

export function normalizePortEventsToLogs(
  portEvents: PortStatusEvent[],
  seenKeys: Set<string>
): UnifiedEventLogEntry[] {
  const newLogs: UnifiedEventLogEntry[] = [];
  for (const ev of portEvents) {
    const key = buildPortEventKey(ev);
    if (seenKeys.has(key)) {
      continue;
    }
    seenKeys.add(key);
    const isDown = ev.link_down || ev.status === 'DOWN';
    newLogs.push({
      id: `port-${key}`,
      timestamp: formatClock(ev.timestamp > 1e12 ? ev.timestamp : ev.timestamp * 1000),
      category: 'PORT',
      source: 'RYU_PORT_STATUS',
      title: `Port ${ev.port_name || `#${ev.port_no}`} (DPID ${String(ev.dpid)}) ${ev.status}`,
      details: `Reason: ${ev.reason}${isDown ? ' — physical link down' : ''}`,
    });
  }
  return newLogs.reverse();
}

export function normalizeWarningsToLogs(
  warnings: string[],
  seenWarnings: Set<string>,
  nowMs = Date.now()
): UnifiedEventLogEntry[] {
  const newLogs: UnifiedEventLogEntry[] = [];
  for (const msg of warnings) {
    const trimmed = msg.trim();
    if (!trimmed || seenWarnings.has(trimmed)) {
      continue;
    }
    seenWarnings.add(trimmed);
    newLogs.push({
      id: `warn-${nowMs}-${seenWarnings.size}`,
      timestamp: formatClock(nowMs),
      category: 'WARNING',
      source: 'TOPOLOGY_WARNING',
      title: 'Topology Warning',
      details: trimmed,
    });
  }
  return newLogs;
}

export function deriveSnapshotTransitionLogs(
  prev: NetworkStatusPayload | null,
  next: NetworkStatusPayload,
  nowMs = Date.now()
): UnifiedEventLogEntry[] {
  if (!prev) {
    return [];
  }

  const logs: UnifiedEventLogEntry[] = [];
  const clock = formatClock(nowMs);
  const modeUpper = String(next.mode || '').toUpperCase();

  if (prev.is_controller_connected && next.is_controller_connected && modeUpper !== 'MANUAL') {
    const prevRouting = String(prev.routing_state || '').toUpperCase();
    const nextRouting = String(next.routing_state || '').toUpperCase();
    const prevPath = prev.active_path_id ?? '';
    const nextPath = next.active_path_id ?? '';

    if (nextRouting === 'STEERED' && (prevRouting !== 'STEERED' || prevPath !== nextPath)) {
      logs.push({
        id: `auto-reroute-${nowMs}-${nextPath}`,
        timestamp: clock,
        category: 'CONTROL',
        source: 'AUTONOMOUS_POLICY',
        title: `Autonomous REROUTE → Path #${nextPath || '?'}`,
        details: `Routing transitioned ${prevRouting || 'IDLE'}(#${prevPath || '?'}) → STEERED(#${nextPath || '?'}) in ${modeUpper} mode.`,
      });
    } else if (prevRouting === 'STEERED' && nextRouting === 'DEFAULT') {
      logs.push({
        id: `auto-restore-${nowMs}-${nextPath}`,
        timestamp: clock,
        category: 'CONTROL',
        source: 'AUTONOMOUS_POLICY',
        title: `Autonomous RESTORE → Path #${nextPath || '?'}`,
        details: `Traffic restored from STEERED(#${prevPath || '?'}) to default path #${nextPath || '?'} in ${modeUpper} mode.`,
      });
    }
  }

  const prevScale = prev.scaling_state;
  const nextScale = next.scaling_state;
  if (nextScale) {
    const nextAct = String(nextScale.last_scaling_action || 'NONE').toUpperCase();
    const prevPathsKey = (prevScale?.scaled_paths ?? [])
      .map((sp) => `${sp.path_id}:${sp.effective_capacity_mbps}`)
      .join(',');
    const nextPathsKey = (nextScale.scaled_paths ?? [])
      .map((sp) => `${sp.path_id}:${sp.effective_capacity_mbps}`)
      .join(',');
    const scaleSigChanged =
      !prevScale ||
      prevScale.last_scaling_action !== nextScale.last_scaling_action ||
      prevScale.scaled_path_id !== nextScale.scaled_path_id ||
      prevScale.effective_capacity_mbps !== nextScale.effective_capacity_mbps ||
      prevPathsKey !== nextPathsKey ||
      prevScale.last_scaling_reason !== nextScale.last_scaling_reason ||
      prevScale.last_scaling_error !== nextScale.last_scaling_error;

    if (scaleSigChanged) {
      if (nextAct === 'SCALE_UP' || nextAct === 'SCALE_DOWN') {
        const eventPathId =
          nextScale.last_scaling_path_id ??
          (nextAct === 'SCALE_DOWN' ? prevScale?.scaled_path_id : nextScale.scaled_path_id) ??
          next.active_path_id ??
          '?';
        const matchedNext = (nextScale.scaled_paths ?? []).find((sp) => sp.path_id === eventPathId);
        const matchedPrev = (prevScale?.scaled_paths ?? []).find((sp) => sp.path_id === eventPathId);
        const capInfo =
          nextAct === 'SCALE_DOWN'
            ? matchedPrev?.baseline_capacity_mbps != null
              ? `${matchedPrev.baseline_capacity_mbps} Mbps`
              : nextScale.baseline_capacity_mbps != null && nextScale.scaled_path_id === eventPathId
                ? `${nextScale.baseline_capacity_mbps} Mbps`
                : 'baseline tier'
            : matchedNext?.effective_capacity_mbps != null
              ? `${matchedNext.effective_capacity_mbps} Mbps`
              : nextScale.effective_capacity_mbps != null
                ? `${nextScale.effective_capacity_mbps} Mbps`
                : nextScale.baseline_capacity_mbps != null
                  ? `${nextScale.baseline_capacity_mbps} Mbps`
                  : 'dynamic tier';
        logs.push({
          id: `auto-scale-${nowMs}-${nextAct}-${eventPathId}`,
          timestamp: clock,
          category: 'CONTROL',
          source: 'AUTONOMOUS_POLICY',
          title: `Autonomous ${nextAct} (Path #${eventPathId})`,
          details: `${capInfo}${nextScale.last_scaling_reason ? ` — ${nextScale.last_scaling_reason}` : ''}`,
        });
      } else if (
        nextAct === 'ERROR' ||
        (nextScale.last_scaling_error && nextScale.last_scaling_error !== prevScale?.last_scaling_error)
      ) {
        logs.push({
          id: `auto-scale-err-${nowMs}`,
          timestamp: clock,
          category: 'ERROR',
          source: 'SYSTEM_ERROR',
          title: 'Autonomous Scaling Failed',
          details: nextScale.last_scaling_error || nextScale.last_scaling_reason || 'Scaling executor error',
        });
      }
    }
  }

  return logs.reverse();
}

export interface UseNocTelemetryResult {
  connectionState: OperationalConnectionState;
  configError: string | null;
  backendError: string | null;
  controlError: string | null;
  status: NetworkStatusPayload | null;
  topology: TopologyData | null;
  chartHistory: ChartSeriesPoint[];
  eventLogs: UnifiedEventLogEntry[];
  isMutating: boolean;
  clearControlError: () => void;
  clearEventLogs: () => void;
  clearChartHistory: () => void;
  refreshNow: () => Promise<void>;
  setMode: (mode: PolicyMode) => Promise<void>;
  rerouteFlow: (targetPathId: string, matchFields?: Record<string, unknown>) => Promise<void>;
  restoreDefault: () => Promise<void>;
  setThresholdRatio: (ratio: number, scalingCosts?: Record<string, number>) => Promise<void>;
  setScalingCosts: (scalingCosts: Record<string, number>) => Promise<void>;
  appendEventLog: (
    category: EventCategory,
    source: EventSource,
    title: string,
    details?: string
  ) => void;
}

export function useNocTelemetry(): UseNocTelemetryResult {
  const [configError, setConfigError] = useState<string | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [controlError, setControlError] = useState<string | null>(null);
  const [isBackendOnline, setIsBackendOnline] = useState<boolean>(false);
  const [status, setStatus] = useState<NetworkStatusPayload | null>(null);
  const [topology, setTopology] = useState<TopologyData | null>(null);
  const [chartHistory, setChartHistory] = useState<ChartSeriesPoint[]>([]);
  const [eventLogs, setEventLogs] = useState<UnifiedEventLogEntry[]>([]);
  const [isMutating, setIsMutating] = useState<boolean>(false);

  const seenPortKeysRef = useRef<Set<string>>(new Set());
  const seenWarningsRef = useRef<Set<string>>(new Set());
  const prevStatusRef = useRef<NetworkStatusPayload | null>(null);
  const wasBackendOnlineRef = useRef<boolean | null>(null);
  const logSeqRef = useRef<number>(0);

  const appendEventLog = useCallback(
    (category: EventCategory, source: EventSource, title: string, details?: string) => {
      logSeqRef.current += 1;
      const entry: UnifiedEventLogEntry = {
        id: `evt-${Date.now()}-${logSeqRef.current}`,
        timestamp: formatClock(Date.now()),
        category,
        source,
        title,
        details,
      };
      setEventLogs((prev) => appendLogEntries(prev, [entry]));
    },
    []
  );

  const handleBackendFailure = useCallback(
    (reason: string) => {
      setIsBackendOnline(false);
      setBackendError(reason);
      setStatus(null);
      setTopology(null);
      prevStatusRef.current = null;
      setChartHistory((prev) => freezeChartOnDisconnect(prev));

      if (wasBackendOnlineRef.current !== false) {
        wasBackendOnlineRef.current = false;
        appendEventLog('ERROR', 'SYSTEM_ERROR', 'Backend Disconnected', reason);
      }
    },
    [appendEventLog]
  );

  const ingestStatusSnapshot = useCallback((snapshot: NetworkStatusPayload) => {
    setIsBackendOnline(true);
    setBackendError(null);
    wasBackendOnlineRef.current = true;
    const prevSnapshot = prevStatusRef.current;
    prevStatusRef.current = snapshot;
    setStatus(snapshot);
    setChartHistory((prev) => appendChartSample(prev, snapshot));

    const transitionLogs = deriveSnapshotTransitionLogs(prevSnapshot, snapshot);
    if (transitionLogs.length > 0) {
      setEventLogs((prev) => appendLogEntries(prev, transitionLogs));
    }

    if (Array.isArray(snapshot.port_events) && snapshot.port_events.length > 0) {
      const portLogs = normalizePortEventsToLogs(snapshot.port_events, seenPortKeysRef.current);
      if (portLogs.length > 0) {
        setEventLogs((prev) => appendLogEntries(prev, portLogs));
      }
    }
  }, []);

  const ingestTopology = useCallback((topo: TopologyData) => {
    setTopology(topo);
    if (Array.isArray(topo.warnings) && topo.warnings.length > 0) {
      const warningLogs = normalizeWarningsToLogs(topo.warnings, seenWarningsRef.current);
      if (warningLogs.length > 0) {
        setEventLogs((prev) => appendLogEntries(prev, warningLogs));
      }
    }
  }, []);

  const refreshNow = useCallback(async () => {
    try {
      getPublicApiUrl();
    } catch (cfgErr) {
      const msg = cfgErr instanceof Error ? cfgErr.message : 'Invalid frontend environment config';
      console.error('[useNocTelemetry] Configuration error:', cfgErr);
      setConfigError(msg);
      return;
    }

    try {
      const [nextStatus, nextTopology] = await Promise.all([
        networkService.getStatus(),
        networkService.getTopology(),
      ]);
      ingestStatusSnapshot(nextStatus);
      ingestTopology(nextTopology);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to refresh NOC telemetry';
      console.error('[useNocTelemetry] Refresh failed:', err);
      handleBackendFailure(msg);
    }
  }, [handleBackendFailure, ingestStatusSnapshot, ingestTopology]);

  useEffect(() => {
    try {
      getPublicApiUrl();
      getPublicWsUrl();
      setConfigError(null);
    } catch (cfgErr) {
      const msg = cfgErr instanceof Error ? cfgErr.message : 'Missing environment configuration';
      console.error('[useNocTelemetry] Startup config check failed:', cfgErr);
      setConfigError(msg);
      setEventLogs((prev) =>
        appendLogEntries(prev, [
          {
            id: `cfg-${Date.now()}`,
            timestamp: formatClock(Date.now()),
            category: 'ERROR',
            source: 'SYSTEM_ERROR',
            title: 'Frontend Configuration Error',
            details: msg,
          },
        ])
      );
      return;
    }

    let isDisposed = false;
    let activeSocket: { close: () => void } | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let reconnectAttempt = 0;

    const scheduleReconnect = () => {
      if (isDisposed || reconnectTimer !== null) {
        return;
      }
      const delayMs =
        TELEMETRY_RECONNECT_BACKOFF_MS[
          Math.min(reconnectAttempt, TELEMETRY_RECONNECT_BACKOFF_MS.length - 1)
        ];
      reconnectAttempt += 1;
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        if (!isDisposed) {
          openWebSocket();
        }
      }, delayMs);
    };

    const openWebSocket = () => {
      if (isDisposed) {
        return;
      }
      try {
        activeSocket = networkService.connectTelemetrySocket({
          onOpen: () => {
            reconnectAttempt = 0;
          },
          onMessage: (snapshot) => {
            if (!isDisposed) {
              reconnectAttempt = 0;
              ingestStatusSnapshot(snapshot);
            }
          },
          onError: (reason) => {
            if (!isDisposed) {
              console.warn('[useNocTelemetry] WebSocket error:', reason);
            }
          },
          onClose: () => {
            if (!isDisposed) {
              handleBackendFailure('WebSocket /ws/telemetry connection closed');
              scheduleReconnect();
            }
          },
        });
      } catch (wsErr) {
        const msg = wsErr instanceof Error ? wsErr.message : 'Unable to open telemetry WebSocket';
        console.error('[useNocTelemetry] WebSocket init error:', wsErr);
        handleBackendFailure(msg);
        scheduleReconnect();
      }
    };

    void refreshNow();
    openWebSocket();

    const topoPollTimer = setInterval(() => {
      if (isDisposed) {
        return;
      }
      networkService
        .getTopology()
        .then((nextTopology) => {
          if (!isDisposed) {
            ingestTopology(nextTopology);
          }
        })
        .catch((topoErr) => {
          if (!isDisposed) {
            const msg =
              topoErr instanceof Error ? topoErr.message : 'Topology endpoint unreachable';
            console.error('[useNocTelemetry] Topology poll error:', topoErr);
            handleBackendFailure(msg);
          }
        });
    }, TOPOLOGY_POLL_INTERVAL_MS);

    return () => {
      isDisposed = true;
      clearInterval(topoPollTimer);
      if (reconnectTimer !== null) {
        clearTimeout(reconnectTimer);
      }
      activeSocket?.close();
    };
  }, [handleBackendFailure, ingestStatusSnapshot, ingestTopology, refreshNow]);

  const executeControl = useCallback(
    async (payload: ControlPayload, actionLabel: string) => {
      setControlError(null);
      setIsMutating(true);
      try {
        const res: ControlResponse = await networkService.sendControl(payload);
        if (!res.success) {
          setControlError(res.message);
          appendEventLog('ERROR', 'USER_ACTION', `${actionLabel} Failed`, res.message);
        } else {
          appendEventLog('CONTROL', 'USER_ACTION', actionLabel, res.message);
        }
        await refreshNow();
      } catch (err) {
        const msg = err instanceof Error ? err.message : `${actionLabel} request failed`;
        console.error(`[useNocTelemetry] ${actionLabel} error:`, err);
        setControlError(msg);
        appendEventLog('ERROR', 'USER_ACTION', `${actionLabel} Rejected`, msg);
      } finally {
        setIsMutating(false);
      }
    },
    [appendEventLog, refreshNow]
  );

  const setMode = useCallback(
    async (mode: PolicyMode) => {
      await executeControl({ mode }, `Switch Mode → ${mode}`);
    },
    [executeControl]
  );

  const rerouteFlow = useCallback(
    async (targetPathId: string, matchFields?: Record<string, unknown>) => {
      await executeControl(
        {
          action: 'REROUTE',
          target_path_id: targetPathId,
          ...(matchFields ? { match_fields: matchFields } : {}),
        },
        `REROUTE → Path ${targetPathId}`
      );
    },
    [executeControl]
  );

  const restoreDefault = useCallback(async () => {
    await executeControl({ action: 'RESTORE' }, 'RESTORE → Default Path');
  }, [executeControl]);

  const setThresholdRatio = useCallback(
    async (ratio: number, scalingCosts?: Record<string, number>) => {
      const hasScalingCosts = Boolean(scalingCosts && Object.keys(scalingCosts).length > 0);
      await executeControl(
        {
          action: 'SET_THRESHOLD',
          surge_threshold_ratio: ratio,
          ...(hasScalingCosts ? { scaling_costs: scalingCosts } : {}),
        },
        hasScalingCosts
          ? `SET_POLICY → ${Math.round(ratio * 100)}% & Scaling Costs`
          : `SET_THRESHOLD → ${Math.round(ratio * 100)}%`
      );
    },
    [executeControl]
  );

  const setScalingCosts = useCallback(
    async (scalingCosts: Record<string, number>) => {
      await executeControl(
        {
          action: 'SET_SCALING_COSTS',
          scaling_costs: scalingCosts,
        },
        'SET_SCALING_COSTS'
      );
    },
    [executeControl]
  );

  const clearControlError = useCallback(() => setControlError(null), []);
  const clearEventLogs = useCallback(() => setEventLogs([]), []);
  const clearChartHistory = useCallback(() => setChartHistory([]), []);

  const connectionState = useMemo(
    () =>
      deriveConnectionState({
        configError,
        isBackendOnline,
        status,
        topology,
      }),
    [configError, isBackendOnline, status, topology]
  );

  return {
    connectionState,
    configError,
    backendError,
    controlError,
    status,
    topology,
    chartHistory,
    eventLogs,
    isMutating,
    clearControlError,
    clearEventLogs,
    clearChartHistory,
    refreshNow,
    setMode,
    rerouteFlow,
    restoreDefault,
    setThresholdRatio,
    setScalingCosts,
    appendEventLog,
  };
}
