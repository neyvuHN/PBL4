import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  InfrastructureHealthBar,
  TopNNetworkPanels,
  computeInfrastructureHealth,
  selectTopHeavyFlows,
  selectTopHotLinks,
} from '@/components/common/NetworkOverviewPanels';
import { MetricsCards } from '@/components/common/MetricsCards';
import { NetworkStatusPayload, TopFlowInfo, TopologyData, TopologyLink } from '@/types/network';

function makeLink(overrides: Partial<TopologyLink> = {}): TopologyLink {
  return {
    id: 'l-1',
    source: 'sw-a',
    target: 'sw-b',
    src_port: 1,
    dst_port: 2,
    capacity: '100M',
    current_traffic_mbps: 10,
    is_congested: false,
    is_bidirectional: true,
    discovery_status: 'DISCOVERED',
    is_unconfigured: false,
    ...overrides,
  };
}

function makeFlow(overrides: Partial<TopFlowInfo> = {}): TopFlowInfo {
  return {
    flow_id: 'f-1',
    dpid: '1',
    switch_name: 's1',
    src_ip: '10.0.5.10',
    dst_ip: '10.0.4.11',
    protocol: 'TCP',
    dst_port: 5201,
    bandwidth_mbps: 10,
    packet_rate_pps: 800,
    byte_count: 100000,
    packet_count: 500,
    duration_sec: 10,
    priority: 100,
    actions: ['OUTPUT:2'],
    ...overrides,
  };
}

function buildSampleTopology(): TopologyData {
  return {
    timestamp: 2000,
    is_live_connected: true,
    zones: [{ id: 'Z1', name: 'Zone 1', order: 1, color: 'blue', color_hex: '#3b82f6' }],
    warnings: [],
    nodes: [
      {
        id: 'n-on',
        label: 'Node Online',
        type: 'switch',
        zone: 'Z1',
        status: 'online',
        is_unconfigured: false,
      },
      {
        id: 'n-off',
        label: 'Node Offline',
        type: 'switch',
        zone: 'Z1',
        status: 'offline',
        is_unconfigured: false,
      },
      {
        id: 'n-unc',
        label: 'Node Unconfigured',
        type: 'switch',
        zone: 'Z1',
        status: 'online',
        is_unconfigured: true,
      },
    ],
    links: [
      makeLink({ id: 'core-1g', capacity: '1G', current_traffic_mbps: 200 }), // 20%
      makeLink({ id: 'wan-50m', capacity: '50M', current_traffic_mbps: 45, is_congested: true }), // 90% CONGESTED
      makeLink({ id: 'down-link', capacity: '100M', current_traffic_mbps: 0, discovery_status: 'DOWN' }), // 0% DOWN
      makeLink({ id: 'access-100m', capacity: '100M', current_traffic_mbps: 60 }), // 60%
      makeLink({ id: 'idle-100m', capacity: '100M', current_traffic_mbps: 5, discovery_status: 'EXPECTED' }), // 5%
      makeLink({ id: 'tiny-20m', capacity: '20M', current_traffic_mbps: 15 }), // 75%
    ],
    active_flow_paths: [],
  };
}

describe('NetworkOverviewPanels (Dashboard Top-N & Health)', () => {
  afterEach(() => {
    cleanup();
  });

  it('computes honest node & link health summary counts from topology payload', () => {
    const topo = buildSampleTopology();
    const health = computeInfrastructureHealth(topo);
    expect(health).toEqual({
      totalNodes: 3,
      onlineNodes: 1,
      offlineNodes: 1,
      unconfiguredNodes: 1,
      totalLinks: 6,
      discoveredLinks: 4,
      expectedLinks: 1,
      congestedLinks: 1,
      downLinks: 1,
    });
  });

  it('ranks DOWN and CONGESTED links first, then sorts by % utilization across capacities and respects configurable N', () => {
    const topo = buildSampleTopology();
    const top3 = selectTopHotLinks(topo.links, 3);
    expect(top3.map((item) => item.link.id)).toEqual([
      'down-link', // DOWN even with 0 Mbps
      'wan-50m', // CONGESTED 90%
      'tiny-20m', // 75% (ranks above 200 Mbps on 1G which is only 20%)
    ]);

    const all = selectTopHotLinks(topo.links, 'all');
    expect(all.map((item) => item.link.id)).toEqual([
      'down-link',
      'wan-50m',
      'tiny-20m',
      'access-100m',
      'core-1g',
      'idle-100m',
    ]);
  });

  it('sorts heavy flows by bandwidth descending and respects configurable N / All', () => {
    const flows = [
      makeFlow({ flow_id: 'f-low', bandwidth_mbps: 4.5 }),
      makeFlow({ flow_id: 'f-high', bandwidth_mbps: 48.2 }),
      makeFlow({ flow_id: 'f-mid', bandwidth_mbps: 19.0 }),
    ];

    expect(selectTopHeavyFlows(flows, 2).map((f) => f.flow_id)).toEqual(['f-high', 'f-mid']);
    expect(selectTopHeavyFlows(flows, 'all')).toHaveLength(3);
  });

  it('lets the operator change N interactively (preset buttons and custom numeric input)', () => {
    const topo = buildSampleTopology();
    const flows = Array.from({ length: 7 }, (_, i) =>
      makeFlow({
        flow_id: `f-${i + 1}`,
        bandwidth_mbps: (7 - i) * 5,
        dst_port: 5201 + i,
      })
    );

    const status: NetworkStatusPayload = {
      status: 'online',
      is_controller_connected: true,
      active_switches: 2,
      has_ai_checkpoint: true,
      current_bandwidth: 35,
      predicted_bandwidth: 40,
      latency_ms: 12,
      packet_loss: 0,
      active_path_id: '16',
      routing_state: 'DEFAULT',
      available_paths: [],
      active_path_capacity_mbps: 50,
      mode: 'AUTO_AI',
      surge_active: false,
      surge_threshold_ratio: 0.85,
      surge_threshold_mbps: 42.5,
      top_flows: flows,
      port_events: [],
      active_probe_links: {},
    };

    render(
      React.createElement('div', null, [
        React.createElement(InfrastructureHealthBar, {
          key: 'bar',
          topology: topo,
          connectionState: 'LIVE_ACTIVE',
          onOpenTopology: vi.fn(),
        }),
        React.createElement(TopNNetworkPanels, {
          key: 'panels',
          topology: topo,
          status,
          connectionState: 'LIVE_ACTIVE',
        }),
      ])
    );

    // Default N = 5
    expect(screen.getByText('Hot Links (5 / 6)')).toBeInTheDocument();
    expect(screen.getByText('Heavy Flows (5 / 7)')).toBeInTheDocument();
    expect(screen.getByText(/1 congested/i)).toBeInTheDocument();
    expect(screen.getByText(/1 DOWN/i)).toBeInTheDocument();

    // Custom N = 2 via numeric input
    fireEvent.change(screen.getByLabelText('Custom Top N'), { target: { value: '2' } });
    expect(screen.getByText('Hot Links (2 / 6)')).toBeInTheDocument();
    expect(screen.getByText('Heavy Flows (2 / 7)')).toBeInTheDocument();

    // Switch to All preset
    fireEvent.click(screen.getByRole('button', { name: 'All' }));
    expect(screen.getByText('Hot Links (6 / 6)')).toBeInTheDocument();
    expect(screen.getByText('Heavy Flows (7 / 7)')).toBeInTheDocument();
  });

  it('renders dynamic forecast horizon label from status.forecast_horizon_seconds without hardcoded T+5s', () => {
    const baseStatus: NetworkStatusPayload = {
      status: 'online',
      is_controller_connected: true,
      active_switches: 2,
      has_ai_checkpoint: true,
      forecast_horizon_seconds: 2,
      current_bandwidth: 35,
      predicted_bandwidth: 40,
      latency_ms: 12,
      packet_loss: 0,
      active_path_id: '16',
      routing_state: 'DEFAULT',
      available_paths: [],
      active_path_capacity_mbps: 50,
      mode: 'AUTO_AI',
      surge_active: false,
      surge_threshold_ratio: 0.85,
      surge_threshold_mbps: 42.5,
      top_flows: [],
      port_events: [],
      active_probe_links: {},
    };

    const { rerender } = render(
      React.createElement(MetricsCards, { status: baseStatus, connectionState: 'LIVE_ACTIVE' })
    );
    expect(screen.getByText('AI Forecast (T+2s)')).toBeInTheDocument();

    rerender(
      React.createElement(MetricsCards, {
        status: { ...baseStatus, forecast_horizon_seconds: null },
        connectionState: 'LIVE_ACTIVE',
      })
    );
    expect(screen.getByText('AI Forecast')).toBeInTheDocument();
    expect(screen.queryByText(/T\+5s/)).not.toBeInTheDocument();

    rerender(
      React.createElement(MetricsCards, {
        status: {
          ...baseStatus,
          predicted_bandwidth: null,
          is_ai_warmup: true,
          ai_history_len: 4,
          ai_lookback: 20,
        },
        connectionState: 'LIVE_ACTIVE',
      })
    );
    expect(screen.getByText('Warming up (4/20)')).toBeInTheDocument();
  });
});
