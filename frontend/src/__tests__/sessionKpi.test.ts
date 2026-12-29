import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import {
  SessionKpiSummary,
  buildSessionReportMarkdown,
  computeSessionKpiSummary,
} from '@/components/common/SessionKpiSummary';
import { ChartSeriesPoint, NetworkStatusPayload } from '@/types/network';

function buildStatus(overrides: Partial<NetworkStatusPayload> = {}): NetworkStatusPayload {
  return {
    status: 'online',
    is_controller_connected: true,
    active_switches: 6,
    has_ai_checkpoint: true,
    forecast_horizon_seconds: 2,
    current_bandwidth: 20,
    predicted_bandwidth: 22,
    latency_ms: 10,
    packet_loss: 0,
    active_path_id: '101',
    routing_state: 'DEFAULT',
    available_paths: [
      {
        path_id: '101',
        label: 'Spine SW 1',
        capacity_mbps: 50,
        base_delay_ms: 20,
        ospf_cost: 40,
        scaling_cost_per_mbps: 10000,
        scaling_tiers_mbps: [100, 120, 150],
      },
      {
        path_id: '102',
        label: 'Spine SW 2',
        capacity_mbps: 20,
        base_delay_ms: 40,
        ospf_cost: 90,
        scaling_cost_per_mbps: 25000,
        scaling_tiers_mbps: [50, 100, 150],
      },
    ],
    active_path_capacity_mbps: 50,
    mode: 'AUTO_AI_SCALE',
    surge_active: false,
    surge_threshold_ratio: 0.85,
    surge_threshold_mbps: 42.5,
    top_flows: [],
    port_events: [],
    active_probe_links: {},
    ...overrides,
  };
}

describe('SessionKpiSummary', () => {
  it('computes congestion time, REROUTE/SCALE_UP transitions, cumulative VND cost, and P95 latency accurately', () => {
    const baseMs = 1700000000000;
    const history: ChartSeriesPoint[] = [
      // t=0.0s: normal (20 < 42.5)
      {
        timestamp: '10:00:00',
        measuredAtMs: baseMs,
        actualBandwidth: 20,
        predictedBandwidth: 25,
        thresholdMbps: 42.5,
        surgeThresholdRatio: 0.85,
        latencyMs: 10,
        packetLossPct: 0,
        activePathId: '101',
        routingState: 'DEFAULT',
        mode: 'AUTO_AI_SCALE',
        scaledPaths: [],
      },
      // t=0.5s: congested (45 >= 42.5) -> +0.5s
      {
        timestamp: '10:00:00',
        measuredAtMs: baseMs + 500,
        actualBandwidth: 45,
        predictedBandwidth: 52,
        thresholdMbps: 42.5,
        surgeThresholdRatio: 0.85,
        latencyMs: 15,
        packetLossPct: 0.2,
        activePathId: '101',
        routingState: 'DEFAULT',
        mode: 'AUTO_AI_SCALE',
        scaledPaths: [],
      },
      // t=1.0s: REROUTE to 102 (still congested 44 >= 17) -> +0.5s, reroute=1
      {
        timestamp: '10:00:01',
        measuredAtMs: baseMs + 1000,
        actualBandwidth: 44,
        predictedBandwidth: 48,
        thresholdMbps: 17,
        surgeThresholdRatio: 0.85,
        latencyMs: 25,
        packetLossPct: 0.4,
        activePathId: '102',
        routingState: 'STEERED',
        mode: 'AUTO_AI_SCALE',
        scaledPaths: [],
      },
      // t=1.5s: RESTORE + SCALE_UP 101 (50 -> 150, +100 Mbps * 10,000 = 1,000,000 VND)
      {
        timestamp: '10:00:01',
        measuredAtMs: baseMs + 1500,
        actualBandwidth: 60,
        predictedBandwidth: 62,
        thresholdMbps: 127.5,
        surgeThresholdRatio: 0.85,
        latencyMs: 12,
        packetLossPct: 0,
        activePathId: '101',
        routingState: 'DEFAULT',
        mode: 'AUTO_AI_SCALE',
        scaledPaths: [
          {
            path_id: '101',
            baseline_capacity_mbps: 50,
            effective_capacity_mbps: 150,
            scale_down_elapsed_sec: 0,
          },
        ],
      },
      // t=2.0s: 2nd SCALE_UP on 102 (20 -> 100, +80 Mbps * 25,000 = 2,000,000 VND) -> total 3,000,000 VND
      {
        timestamp: '10:00:02',
        measuredAtMs: baseMs + 2000,
        actualBandwidth: 70,
        predictedBandwidth: 72,
        thresholdMbps: 127.5,
        surgeThresholdRatio: 0.85,
        latencyMs: 14,
        packetLossPct: 0.1,
        activePathId: '101',
        routingState: 'DEFAULT',
        mode: 'AUTO_AI_SCALE',
        scaledPaths: [
          {
            path_id: '101',
            baseline_capacity_mbps: 50,
            effective_capacity_mbps: 150,
            scale_down_elapsed_sec: 0,
          },
          {
            path_id: '102',
            baseline_capacity_mbps: 20,
            effective_capacity_mbps: 100,
            scale_down_elapsed_sec: 0,
          },
        ],
      },
      // t=2.5s: SCALE_DOWN 102
      {
        timestamp: '10:00:02',
        measuredAtMs: baseMs + 2500,
        actualBandwidth: 30,
        predictedBandwidth: 28,
        thresholdMbps: 127.5,
        surgeThresholdRatio: 0.85,
        latencyMs: 10,
        packetLossPct: 0,
        activePathId: '101',
        routingState: 'DEFAULT',
        mode: 'AUTO_AI_SCALE',
        scaledPaths: [
          {
            path_id: '101',
            baseline_capacity_mbps: 50,
            effective_capacity_mbps: 150,
            scale_down_elapsed_sec: 0,
          },
        ],
      },
    ];

    const status = buildStatus();
    const kpi = computeSessionKpiSummary(history, status);

    expect(kpi.totalSamples).toBe(6);
    expect(kpi.observedDurationSec).toBeCloseTo(3.0, 2);
    expect(kpi.congestionSamples).toBe(2);
    expect(kpi.congestionDurationSec).toBeCloseTo(1.0, 2);
    expect(kpi.rerouteCount).toBe(1);
    expect(kpi.restoreCount).toBe(1);
    expect(kpi.scaleUpCount).toBe(2);
    expect(kpi.scaleDownCount).toBe(1);
    expect(kpi.totalScaledMbpsProvisioned).toBe(180);
    expect(kpi.cumulativeScalingCostVnd).toBe(3000000);
    expect(kpi.p95LatencyMs).toBe(25);

    const md = buildSessionReportMarkdown(kpi, status);
    expect(md).toContain('1.0s');
    expect(md).toContain('REROUTE = 1');
    expect(md).toContain('SCALE_UP = 2');
    expect(md).toContain('3.000.000 VNĐ');

    render(
      React.createElement(SessionKpiSummary, {
        history,
        status,
        connectionState: 'LIVE_ACTIVE',
      })
    );
    expect(screen.getByText('1.0s')).toBeInTheDocument();
    expect(screen.getByText(/3\.000\.000 ₫/)).toBeInTheDocument();
  });

  it('reports honest N/A and 0 VND when session has no samples', () => {
    const status = buildStatus({ surge_threshold_ratio: 0.75 });
    render(
      React.createElement(SessionKpiSummary, {
        history: [],
        status,
        connectionState: 'LIVE_IDLE',
      })
    );
    expect(screen.getByText(/Congestion \(>= 75%\)/i)).toBeInTheDocument();
    expect(screen.getByText('0 ₫')).toBeInTheDocument();
  });
});
