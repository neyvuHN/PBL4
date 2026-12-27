import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  MAX_CHART_POINTS,
  MAX_EVENT_LOGS,
  appendChartSample,
  appendLogEntries,
  buildMatchFieldsFrom5Tuple,
  deriveConnectionState,
  deriveSnapshotTransitionLogs,
  freezeChartOnDisconnect,
  normalizePortEventsToLogs,
  normalizeWarningsToLogs,
} from '@/hooks/useNocTelemetry';
import {
  TrafficChart,
  buildTelemetryCsv,
  resolveSuggestedChartMax,
} from '@/components/common/TrafficChart';
import { ChartSeriesPoint, NetworkStatusPayload, TopologyData, UnifiedEventLogEntry } from '@/types/network';

vi.mock('react-chartjs-2', () => ({
  Line: ({ data }: { data: { labels: string[] } }) =>
    React.createElement('div', { 'data-testid': 'mock-chartjs-line', 'data-count': String(data.labels.length) }),
}));

function createStatus(overrides: Partial<NetworkStatusPayload> = {}): NetworkStatusPayload {
  return {
    status: 'online',
    is_controller_connected: true,
    active_switches: 4,
    has_ai_checkpoint: true,
    current_bandwidth: 12.5,
    predicted_bandwidth: 15.0,
    latency_ms: 4.2,
    packet_loss: 0.0,
    active_path_id: 'path-a',
    routing_state: 'DEFAULT',
    available_paths: [],
    active_path_capacity_mbps: 50,
    mode: 'AUTO_AI',
    surge_active: false,
    surge_threshold_ratio: 0.7,
    surge_threshold_mbps: 35,
    top_flows: [],
    port_events: [],
    active_probe_links: {},
    ...overrides,
  };
}

function createEmptyTopology(overrides: Partial<TopologyData> = {}): TopologyData {
  return {
    timestamp: 1000,
    is_live_connected: true,
    zones: [],
    warnings: [],
    nodes: [],
    links: [],
    active_flow_paths: [],
    ...overrides,
  };
}

describe('useNocTelemetry state helpers (T009)', () => {
  afterEach(() => {
    cleanup();
  });

  it('derives all 5 operational connection states accurately', () => {
    expect(
      deriveConnectionState({
        configError: 'Missing NEXT_PUBLIC_API_URL',
        isBackendOnline: true,
        status: createStatus(),
        topology: createEmptyTopology(),
      })
    ).toBe('BACKEND_CONFIG_ERROR');

    expect(
      deriveConnectionState({
        configError: null,
        isBackendOnline: false,
        status: null,
        topology: null,
      })
    ).toBe('BACKEND_OFFLINE');

    expect(
      deriveConnectionState({
        configError: null,
        isBackendOnline: true,
        status: createStatus({ is_controller_connected: false, active_switches: 0 }),
        topology: createEmptyTopology({ is_live_connected: false }),
      })
    ).toBe('CONTROLLER_OFFLINE');

    expect(
      deriveConnectionState({
        configError: null,
        isBackendOnline: true,
        status: createStatus({
          routing_state: 'IDLE',
          current_bandwidth: 0,
          top_flows: [],
          latency_ms: null,
          packet_loss: null,
        }),
        topology: createEmptyTopology({
          active_flow_paths: [
            {
              flow_id: 'stale_rule',
              source: 'ep-a',
              target: 'ep-b',
              links: [{ from: 'ep-a', to: 'sw-1' }],
            },
          ],
          links: [],
        }),
      })
    ).toBe('LIVE_IDLE');

    expect(
      deriveConnectionState({
        configError: null,
        isBackendOnline: true,
        status: createStatus({ routing_state: 'DEFAULT', current_bandwidth: 22.4 }),
        topology: createEmptyTopology(),
      })
    ).toBe('LIVE_ACTIVE');
  });

  it('freezes existing chart history with a single disconnection marker on backend loss', () => {
    let history: ChartSeriesPoint[] = [];
    for (let i = 0; i < MAX_CHART_POINTS + 10; i++) {
      history = appendChartSample(
        history,
        createStatus({ current_bandwidth: i, predicted_bandwidth: i + 2 }),
        1700000000000 + i * 500
      );
    }
    expect(history).toHaveLength(MAX_CHART_POINTS);

    const frozen = freezeChartOnDisconnect(history, 1700000100000);
    expect(frozen).toHaveLength(MAX_CHART_POINTS);
    const last = frozen[frozen.length - 1];
    expect(last.isDisconnectionMarker).toBe(true);
    expect(last.actualBandwidth).toBeNull();
    expect(last.predictedBandwidth).toBeNull();
    expect(last.thresholdMbps).toBeNull();

    // Repeated disconnect transitions do not append duplicate markers
    const frozenAgain = freezeChartOnDisconnect(frozen, 1700000105000);
    expect(frozenAgain).toEqual(frozen);

    // Empty history stays empty without fabricating dummy zero waves
    expect(freezeChartOnDisconnect([], 1700000105000)).toEqual([]);

    // IDLE snapshot omits fake 0.0 threshold line by storing null thresholdMbps
    const idleChart = appendChartSample(
      [],
      createStatus({ routing_state: 'IDLE', active_path_id: 'IDLE', surge_threshold_mbps: 0 }),
      1700000200000
    );
    expect(idleChart[0].thresholdMbps).toBeNull();
  });

  it('deduplicates port_events and topology warnings and caps event log at 100 entries', () => {
    const seenPorts = new Set<string>();
    const portEvents = [
      {
        timestamp: 1700000001,
        dpid: 12,
        port_no: 3,
        port_name: 'sw-a-eth3',
        reason: 'MODIFY',
        status: 'DOWN',
        link_down: true,
      },
    ];
    const firstPass = normalizePortEventsToLogs(portEvents, seenPorts);
    const secondPass = normalizePortEventsToLogs(portEvents, seenPorts);
    expect(firstPass).toHaveLength(1);
    expect(firstPass[0].category).toBe('PORT');
    expect(secondPass).toHaveLength(0);

    const seenWarnings = new Set<string>();
    const warnFirst = normalizeWarningsToLogs(['Switch 0x10 unconfigured', 'Switch 0x10 unconfigured'], seenWarnings);
    expect(warnFirst).toHaveLength(1);
    expect(warnFirst[0].category).toBe('WARNING');

    const bulk: UnifiedEventLogEntry[] = Array.from({ length: MAX_EVENT_LOGS + 25 }, (_, i) => ({
      id: `id-${i}`,
      timestamp: '00:00:00',
      category: 'CONTROL',
      source: 'USER_ACTION',
      title: `Action ${i}`,
    }));
    const capped = appendLogEntries([], bulk);
    expect(capped).toHaveLength(MAX_EVENT_LOGS);
  });

  it('validates custom 5-tuple input cleanly for IDLE manual pre-install', () => {
    expect(
      buildMatchFieldsFrom5Tuple({
        ipv4_src: '10.0.1.10',
        ipv4_dst: '10.0.2.20',
        ip_proto: 6,
        dst_port: 5201,
      })
    ).toEqual({
      eth_type: 0x0800,
      ipv4_src: '10.0.1.10',
      ipv4_dst: '10.0.2.20',
      ip_proto: 6,
      tcp_dst: 5201,
    });

    expect(() =>
      buildMatchFieldsFrom5Tuple({
        ipv4_src: '999.0.0.1',
        ipv4_dst: '10.0.2.20',
        ip_proto: 17,
        dst_port: 5001,
      })
    ).toThrow(/Invalid source IPv4/);
  });

  it('supports read-only scaling_state payload without breaking status shape', () => {
    const scaledStatus = createStatus({
      active_path_capacity_mbps: 120,
      surge_threshold_mbps: 102,
      scaling_state: {
        is_scaled: true,
        scaled_path_id: '16',
        baseline_capacity_mbps: 50,
        effective_capacity_mbps: 120,
        scale_down_hold_sec: 30,
        scale_down_elapsed_sec: 12.5,
        scaled_paths: [
          { path_id: '16', baseline_capacity_mbps: 50, effective_capacity_mbps: 150, scale_down_elapsed_sec: 0 },
          { path_id: '15', baseline_capacity_mbps: 20, effective_capacity_mbps: 100, scale_down_elapsed_sec: 12.5 },
        ],
        last_scaling_action: 'SCALE_UP',
        last_scaling_reason: 'Scaled path 16 to 120 Mbps',
        last_scaling_error: null,
      },
    });
    expect(scaledStatus.scaling_state?.is_scaled).toBe(true);
    expect(scaledStatus.scaling_state?.effective_capacity_mbps).toBe(120);
    expect(scaledStatus.scaling_state?.scale_down_elapsed_sec).toBe(12.5);
    expect(scaledStatus.scaling_state?.scaled_paths).toHaveLength(2);
  });

  it('deduplicates repeated chart snapshots with identical telemetry_seq and updates threshold in place', () => {
    let history = appendChartSample(
      [],
      createStatus({
        telemetry_seq: 10,
        current_bandwidth: 50,
        predicted_bandwidth: 52,
        surge_threshold_mbps: 42.5,
      }),
      1700000000000
    );
    expect(history).toHaveLength(1);

    // Exact duplicate telemetry_seq (e.g. from refreshNow or unchanged poll): must NOT append a second flat point
    const sameAgain = appendChartSample(
      history,
      createStatus({
        telemetry_seq: 10,
        current_bandwidth: 50,
        predicted_bandwidth: 52,
        surge_threshold_mbps: 42.5,
      }),
      1700000000500
    );
    expect(sameAgain).toBe(history);

    // Same telemetry_seq after hot-reloading threshold in Settings: updates threshold in place without appending
    history = appendChartSample(
      history,
      createStatus({
        telemetry_seq: 10,
        current_bandwidth: 50,
        predicted_bandwidth: 52,
        surge_threshold_mbps: 32.5,
      }),
      1700000000700
    );
    expect(history).toHaveLength(1);
    expect(history[0].thresholdMbps).toBe(32.5);

    // New telemetry_seq increments chart history normally
    history = appendChartSample(
      history,
      createStatus({
        telemetry_seq: 11,
        current_bandwidth: 190,
        predicted_bandwidth: 196.8,
        surge_threshold_mbps: 32.5,
      }),
      1700000001000
    );
    expect(history).toHaveLength(2);
    expect(history[1].telemetrySeq).toBe(11);
    expect(history[1].actualBandwidth).toBe(190);
    expect(history[1].mode).toBe('AUTO_AI');
    expect(history[1].activePathId).toBe('path-a');
  });

  it('exports telemetry CSV, resolves topology-agnostic suggestedMax, and supports Pause/Resume on TrafficChart', () => {
    const sampled = appendChartSample(
      [],
      createStatus({
        telemetry_seq: 1,
        current_bandwidth: 20,
        predicted_bandwidth: 23.5,
        surge_threshold_mbps: 42.5,
        latency_ms: 21.4,
        packet_loss: 0.25,
        active_path_capacity_mbps: 50,
        mode: 'AUTO_AI_STEER',
        active_path_id: '16',
        routing_state: 'DEFAULT',
        scaling_state: {
          is_scaled: true,
          scaled_path_id: '16',
          baseline_capacity_mbps: 50,
          effective_capacity_mbps: 100,
          scale_down_hold_sec: 30,
          scale_down_elapsed_sec: 0,
          last_scaling_action: 'SCALE_UP',
          last_scaling_reason: 'Aggregate saturation',
          last_scaling_error: null,
        },
      }),
      1700000000000
    );
    expect(sampled[0].latencyMs).toBe(21.4);
    expect(sampled[0].packetLossPct).toBe(0.25);
    expect(sampled[0].isScaled).toBe(true);
    expect(sampled[0].effectiveCapacityMbps).toBe(100);
    expect(sampled[0].lastScalingAction).toBe('SCALE_UP');

    const p1: ChartSeriesPoint = {
      timestamp: '09:00:00',
      telemetrySeq: 1,
      actualBandwidth: 20,
      predictedBandwidth: 23.5,
      thresholdMbps: 42.5,
      latencyMs: 21.4,
      packetLossPct: 0.25,
      activePathCapacityMbps: 50,
      mode: 'AUTO_AI_STEER',
      activePathId: '16',
      routingState: 'DEFAULT',
      isScaled: false,
      effectiveCapacityMbps: null,
      lastScalingAction: 'NONE',
    };
    const p2: ChartSeriesPoint = {
      timestamp: '09:00:01',
      telemetrySeq: 2,
      actualBandwidth: 0,
      predictedBandwidth: null,
      isAiWarmup: true,
      thresholdMbps: null,
      latencyMs: null,
      packetLossPct: null,
      activePathCapacityMbps: 0,
      mode: 'AUTO_AI_STEER',
      activePathId: 'IDLE',
      routingState: 'IDLE',
      isScaled: null,
      effectiveCapacityMbps: null,
      lastScalingAction: null,
    };

    const csv = buildTelemetryCsv([p1, p2]);
    expect(csv).toContain(
      'timestamp,telemetry_seq,actual_mbps,predicted_mbps,is_ai_warmup,threshold_mbps,latency_ms,packet_loss_pct,active_path_capacity_mbps,mode,active_path_id,routing_state,is_scaled,effective_capacity_mbps,last_scaling_action,disconnection_marker'
    );
    expect(csv).toContain('09:00:00,1,20,23.5,,42.5,21.4,0.25,50,AUTO_AI_STEER,16,DEFAULT,false,,NONE,false');
    expect(csv).toContain('09:00:01,2,0,,true,,,,0,AUTO_AI_STEER,IDLE,IDLE,,,,false');

    const idleArbitraryStatus = createStatus({
      active_path_id: 'IDLE',
      routing_state: 'IDLE',
      active_path_capacity_mbps: 0,
      available_paths: [
        { path_id: 'p1', label: 'P1', capacity_mbps: 1000, base_delay_ms: 2, ospf_cost: 10 },
      ],
    });
    expect(resolveSuggestedChartMax(idleArbitraryStatus, [p2])).toBe(1000);
    expect(MAX_CHART_POINTS).toBe(1000);

    const onClearHistory = vi.fn();
    const { rerender } = render(
      React.createElement(TrafficChart, {
        history: [p1],
        connectionState: 'LIVE_ACTIVE',
        theme: 'dark',
        forecastHorizonSeconds: 2,
        status: idleArbitraryStatus,
        onClearHistory,
      })
    );

    expect(screen.getByTestId('mock-chartjs-line')).toHaveAttribute('data-count', '1');
    fireEvent.click(screen.getByRole('button', { name: 'Pause chart updates' }));

    // New live sample arrives while paused: displayed chart remains frozen at 1 point
    rerender(
      React.createElement(TrafficChart, {
        history: [p1, p2],
        connectionState: 'LIVE_IDLE',
        theme: 'dark',
        forecastHorizonSeconds: 2,
        status: idleArbitraryStatus,
        onClearHistory,
      })
    );
    expect(screen.getByTestId('mock-chartjs-line')).toHaveAttribute('data-count', '1');

    // Resume catches up immediately to all 2 live points
    fireEvent.click(screen.getByRole('button', { name: 'Resume chart updates' }));
    expect(screen.getByTestId('mock-chartjs-line')).toHaveAttribute('data-count', '2');

    fireEvent.click(screen.getByRole('button', { name: 'Clear chart history' }));
    expect(onClearHistory).toHaveBeenCalledTimes(1);
  });

  it('logs autonomous REROUTE, RESTORE, SCALE_UP, SCALE_DOWN, and scaling errors from status snapshots', () => {
    const base = createStatus({
      mode: 'AUTO_AI',
      routing_state: 'DEFAULT',
      active_path_id: '16',
    });

    const steered = createStatus({
      mode: 'AUTO_AI',
      routing_state: 'STEERED',
      active_path_id: '17',
    });
    const rerouteLogs = deriveSnapshotTransitionLogs(base, steered, 1700000001000);
    expect(rerouteLogs).toHaveLength(1);
    expect(rerouteLogs[0].category).toBe('CONTROL');
    expect(rerouteLogs[0].title).toContain('REROUTE');

    const scaledUp = createStatus({
      mode: 'AUTO_AI',
      routing_state: 'DEFAULT',
      active_path_id: '16',
      scaling_state: {
        is_scaled: true,
        scaled_path_id: '16',
        baseline_capacity_mbps: 50,
        effective_capacity_mbps: 75,
        scale_down_hold_sec: 30,
        scale_down_elapsed_sec: 0,
        last_scaling_action: 'SCALE_UP',
        last_scaling_reason: 'Predicted saturation on primary path',
        last_scaling_error: null,
      },
    });
    const scaleAndRestoreLogs = deriveSnapshotTransitionLogs(steered, scaledUp, 1700000002000);
    expect(scaleAndRestoreLogs).toHaveLength(2);
    expect(scaleAndRestoreLogs.some((e) => e.title.includes('SCALE_UP'))).toBe(true);
    expect(scaleAndRestoreLogs.some((e) => e.title.includes('RESTORE'))).toBe(true);

    const scaleErr = createStatus({
      mode: 'AUTO_AI',
      scaling_state: {
        is_scaled: false,
        scaled_path_id: null,
        baseline_capacity_mbps: null,
        effective_capacity_mbps: null,
        scale_down_hold_sec: 30,
        scale_down_elapsed_sec: 0,
        last_scaling_action: 'ERROR',
        last_scaling_reason: 'tc class change failed',
        last_scaling_error: 'Timeout contacting Mininet scaling agent',
      },
    });
    const errLogs = deriveSnapshotTransitionLogs(scaledUp, scaleErr, 1700000003000);
    expect(errLogs).toHaveLength(1);
    expect(errLogs[0].category).toBe('ERROR');
    expect(errLogs[0].details).toContain('Mininet scaling agent');
  });
});
