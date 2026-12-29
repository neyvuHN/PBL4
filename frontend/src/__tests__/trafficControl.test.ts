import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  AUTO_AI_LOCKOUT_PROMPT,
  AiTrafficControlView,
  flowToMatchFields,
  isCandidatePathDown,
} from '@/components/control/AiTrafficControlView';
import { ScenarioFaultLabPanel } from '@/components/control/ScenarioFaultLabPanel';
import { networkService } from '@/services/networkService';
import { NetworkStatusPayload, ScenarioCatalogResponse, TopologyData } from '@/types/network';

vi.mock('react-chartjs-2', () => ({
  Line: () => React.createElement('div', { 'data-testid': 'mock-chartjs-line' }),
}));

function buildStatus(overrides: Partial<NetworkStatusPayload> = {}): NetworkStatusPayload {
  return {
    status: 'online',
    is_controller_connected: true,
    active_switches: 3,
    has_ai_checkpoint: true,
    current_bandwidth: 14.0,
    predicted_bandwidth: 18.0,
    latency_ms: 5.0,
    packet_loss: 0.0,
    active_path_id: 'path-10',
    routing_state: 'IDLE',
    available_paths: [
      {
        path_id: 'path-10',
        label: 'Route Alpha',
        capacity_mbps: 50,
        base_delay_ms: 2,
        ospf_cost: 10,
      },
      {
        path_id: 'path-20',
        label: 'Route Beta',
        capacity_mbps: 30,
        base_delay_ms: 5,
        ospf_cost: 20,
      },
    ],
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

describe('AiTrafficControlView (T021)', () => {
  afterEach(() => {
    cleanup();
  });

  it('disables manual REROUTE and RESTORE with explicit prompt when mode is AUTO_AI', () => {
    render(
      React.createElement(AiTrafficControlView, {
        status: buildStatus({ mode: 'AUTO_AI', forecast_horizon_seconds: 2 }),
        connectionState: 'LIVE_IDLE',
        chartHistory: [],
        theme: 'dark',
        isMutating: false,
        controlError: null,
        onSetMode: vi.fn(),
        onReroute: vi.fn(),
        onRestore: vi.fn(),
      })
    );

    expect(screen.getByText(/PyTorch GRU Active \(T\+2s\)/i)).toBeInTheDocument();
    expect(screen.getByText(AUTO_AI_LOCKOUT_PROMPT)).toBeInTheDocument();
    const rerouteBtn = screen.getByRole('button', { name: /REROUTE/i });
    const restoreBtn = screen.getByRole('button', { name: /RESTORE/i });
    expect(rerouteBtn).toBeDisabled();
    expect(restoreBtn).toBeDisabled();
  });

  it('allows custom 5-tuple serialization when IDLE in MANUAL mode and surfaces HTTP 400 errors', async () => {
    const onReroute = vi.fn().mockResolvedValue(undefined);

    render(
      React.createElement(AiTrafficControlView, {
        status: buildStatus({ mode: 'MANUAL', routing_state: 'IDLE', top_flows: [] }),
        connectionState: 'LIVE_IDLE',
        chartHistory: [],
        theme: 'dark',
        isMutating: false,
        controlError: 'Control request failed (400): match_fields required',
        onSetMode: vi.fn(),
        onReroute: onReroute,
        onRestore: vi.fn(),
      })
    );

    // Backend HTTP 400 error is visibly surfaced
    expect(screen.getByRole('alert')).toHaveTextContent(/400.*match_fields required/i);

    fireEvent.click(screen.getByRole('button', { name: /Custom 5-Tuple/i }));
    fireEvent.change(screen.getByPlaceholderText('e.g. 10.0.1.10'), {
      target: { value: '10.0.0.1' },
    });
    fireEvent.change(screen.getByPlaceholderText('e.g. 10.0.2.20'), {
      target: { value: '10.0.0.2' },
    });
    fireEvent.change(screen.getByPlaceholderText('e.g. 5201'), {
      target: { value: '5201' },
    });

    const rerouteBtn = screen.getByRole('button', { name: /REROUTE/i });
    expect(rerouteBtn).not.toBeDisabled();
    fireEvent.click(rerouteBtn);

    expect(onReroute).toHaveBeenCalledWith('path-20', {
      eth_type: 0x0800,
      ipv4_src: '10.0.0.1',
      ipv4_dst: '10.0.0.2',
      ip_proto: 6,
      tcp_dst: 5201,
    });
  });

  it('never renders hardcoded PRIMARY or BACKUP path role strings', () => {
    const { container } = render(
      React.createElement(AiTrafficControlView, {
        status: buildStatus({ mode: 'MANUAL' }),
        connectionState: 'LIVE_ACTIVE',
        chartHistory: [],
        theme: 'dark',
        isMutating: false,
        controlError: null,
        onSetMode: vi.fn(),
        onReroute: vi.fn(),
        onRestore: vi.fn(),
      })
    );

    expect(container.textContent).not.toMatch(/\bPRIMARY\b|\bBACKUP\b/);
  });

  it('displays active_flow_paths (Host-to-Host MAC routes) with DEFAULT vs STEERED badges when topology is provided', () => {
    const topo: TopologyData = {
      timestamp: 1234,
      is_live_connected: true,
      zones: [],
      warnings: [],
      nodes: [],
      links: [],
      active_flow_paths: [
        {
          flow_id: 'flow_h_a1_to_h_web1',
          source: 'h_a1',
          target: 'h_web1',
          links: [{ from: 'h_a1', to: 's11' }],
          routing_state: 'STEERED',
          active_path_id: '15',
          path_nodes: ['h_a1', 's11', 's12', 's15', 's7', 's9', 'h_web1'],
          state: 'STEERED_PATH',
          used_flow_rules: true,
        },
        {
          flow_id: 'flow_h_hr_to_h_db',
          source: 'h_hr',
          target: 'h_db',
          links: [{ from: 'h_hr', to: 's6' }],
          routing_state: 'DEFAULT',
          active_path_id: '16',
          path_nodes: ['h_hr', 's6', 's7', 's10', 'h_db'],
          state: 'DEFAULT_PATH',
          used_flow_rules: true,
        },
      ],
    };

    render(
      React.createElement(AiTrafficControlView, {
        status: buildStatus({ mode: 'MANUAL' }),
        topology: topo,
        connectionState: 'LIVE_ACTIVE',
        chartHistory: [],
        theme: 'dark',
        isMutating: false,
        controlError: null,
        onSetMode: vi.fn(),
        onReroute: vi.fn(),
        onRestore: vi.fn(),
      })
    );

    expect(screen.getByText(/Active Installed Routes — Host-to-Host MAC Paths \(2\)/)).toBeInTheDocument();
    expect(screen.getByText('STEERED: 1')).toBeInTheDocument();
    expect(screen.getByText('DEFAULT: 1')).toBeInTheDocument();
    expect(screen.getByText('h_a1 → s11 → s12 → s15 → s7 → s9 → h_web1')).toBeInTheDocument();
    expect(screen.getByText('h_hr → s6 → s7 → s10 → h_db')).toBeInTheDocument();
  });

  it('resolves MAC addresses in top_flows to node IPv4s (or eth_src/eth_dst fallback) instead of sending MAC strings in ipv4_src', () => {
    const macFlow = {
      flow_id: 'f-mac-1',
      dpid: '7',
      switch_name: 's7',
      src_ip: '00:00:00:00:05:10',
      dst_ip: '00:00:00:00:04:11',
      protocol: 'IP',
      dst_port: 0,
      bandwidth_mbps: 35.03,
      packet_rate_pps: 3000,
      byte_count: 500000,
      packet_count: 400,
      duration_sec: 5,
      priority: 100,
      actions: ['OUTPUT:1'],
    };

    const nodes = [
      {
        id: 'h_a1',
        label: 'Employee A1',
        type: 'host',
        zone: 'REMOTE_A',
        status: 'online',
        ip: '10.0.5.10/24',
        mac: '00:00:00:00:05:10',
        is_unconfigured: false,
      },
      {
        id: 'h_web1',
        label: 'Web Server 1',
        type: 'server',
        zone: 'DATA_CENTER',
        status: 'online',
        ip: '10.0.4.11/24',
        mac: '00:00:00:00:04:11',
        is_unconfigured: false,
      },
    ];

    expect(flowToMatchFields(macFlow, nodes)).toEqual({
      eth_type: 0x0800,
      ipv4_src: '10.0.5.10',
      ipv4_dst: '10.0.4.11',
    });

    // When no node IPv4 is available for MAC endpoints, emits eth_src/eth_dst instead of invalid ipv4_src
    expect(flowToMatchFields(macFlow, [])).toEqual({
      eth_src: '00:00:00:00:05:10',
      eth_dst: '00:00:00:00:04:11',
    });
  });

  it('renders separated Case 0/1/2/3/MANUAL buttons, emits exact modes, and locks out manual steer in AUTO_AI_STEER & AUTO_AI_SCALE', () => {
    const onSetMode = vi.fn().mockResolvedValue(undefined);
    const baseProps = {
      connectionState: 'LIVE_IDLE' as const,
      chartHistory: [],
      theme: 'dark' as const,
      isMutating: false,
      controlError: null,
      onSetMode,
      onReroute: vi.fn(),
      onRestore: vi.fn(),
    };

    const { rerender } = render(
      React.createElement(AiTrafficControlView, {
        ...baseProps,
        status: buildStatus({ mode: 'AUTO_AI_STEER' }),
      })
    );

    expect(screen.getByText(AUTO_AI_LOCKOUT_PROMPT)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /REROUTE/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /RESTORE/i })).toBeDisabled();

    fireEvent.click(screen.getByRole('button', { name: 'Case 0 · OSPF' }));
    fireEvent.click(screen.getByRole('button', { name: 'Least-Loaded' }));
    fireEvent.click(screen.getByRole('button', { name: 'Case 1 · Reactive' }));
    fireEvent.click(screen.getByRole('button', { name: 'Case 2 · AI Steer' }));
    fireEvent.click(screen.getByRole('button', { name: 'Case 3 · AI + Scale' }));
    fireEvent.click(screen.getByRole('button', { name: 'MANUAL' }));

    expect(onSetMode.mock.calls.map((c) => c[0])).toEqual([
      'BASELINE_0',
      'BASELINE_LEAST_LOADED',
      'BASELINE_1',
      'AUTO_AI_STEER',
      'AUTO_AI_SCALE',
      'MANUAL',
    ]);

    rerender(
      React.createElement(AiTrafficControlView, {
        ...baseProps,
        status: buildStatus({ mode: 'AUTO_AI_SCALE' }),
      })
    );
    expect(screen.getByText(AUTO_AI_LOCKOUT_PROMPT)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /REROUTE/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Case 3 · AI + Scale' })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
  });
});

describe('ScenarioFaultLabPanel', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  const sampleCatalog: ScenarioCatalogResponse = {
    scenarios: [
      {
        scenario_file: 'scenario_1_normal_traffic.yaml',
        scenario_name: 'scenario_1_normal_traffic',
        description: 'Normal enterprise workload',
        seed: 42,
        total_duration_sec: 120,
        events_count: 2,
      },
      {
        scenario_file: 'scenario_4_link_failure.yaml',
        scenario_name: 'scenario_4_link_failure',
        description: 'Physical fiber cut & recovery',
        seed: 100,
        total_duration_sec: 120,
        events_count: 2,
      },
    ],
    runtime_status: {
      running: false,
      state: 'IDLE',
      scenario_file: null,
      scenario_name: null,
      description: null,
      seed: null,
      elapsed_sec: 0,
      total_duration_sec: 0,
      last_error: null,
    },
    runner_connected: true,
    runner_error: null,
  };

  const sampleTopology: TopologyData = {
    timestamp: 1000,
    is_live_connected: true,
    is_stale: false,
    zones: [],
    warnings: [],
    nodes: [],
    links: [
      {
        id: 'leafA-spineB',
        source: 'leafA',
        target: 'spineB',
        capacity: '100M',
        delay: '5ms',
        current_traffic_mbps: 10,
        is_congested: false,
        is_bidirectional: true,
        discovery_status: 'DISCOVERED',
        is_unconfigured: false,
      },
    ],
    active_flow_paths: [],
  };

  it('runs selected scenario with optional seed and injects link DOWN/UP on discovered links', async () => {
    vi.spyOn(networkService, 'getScenarios').mockResolvedValue(sampleCatalog);
    const runSpy = vi.spyOn(networkService, 'runScenario').mockResolvedValue({
      success: true,
      status: {
        running: true,
        state: 'RUNNING',
        scenario_file: 'scenario_4_link_failure.yaml',
        scenario_name: 'scenario_4_link_failure',
        description: 'Physical fiber cut & recovery',
        seed: 777,
        elapsed_sec: 12,
        total_duration_sec: 120,
        last_error: null,
      },
    });
    const linkSpy = vi.spyOn(networkService, 'setLinkStatus').mockResolvedValue({
      success: true,
      node1: 'leafA',
      node2: 'spineB',
      action: 'down',
    });

    render(
      React.createElement(ScenarioFaultLabPanel, {
        connectionState: 'LIVE_ACTIVE',
        topology: sampleTopology,
        initialCatalog: sampleCatalog,
      })
    );

    const scenarioSelect = screen.getByLabelText('Select Scenario') as HTMLSelectElement;
    fireEvent.change(scenarioSelect, { target: { value: 'scenario_4_link_failure.yaml' } });
    fireEvent.change(screen.getByLabelText('Scenario Seed Override'), {
      target: { value: '777' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Run Scenario/i }));

    await waitFor(() => {
      expect(runSpy).toHaveBeenCalledWith('scenario_4_link_failure.yaml', 777);
    });

    expect(screen.getByLabelText('Select Physical Link')).toHaveTextContent(/leafA ↔ spineB/);
    fireEvent.click(screen.getByRole('button', { name: 'Set DOWN' }));

    await waitFor(() => {
      expect(linkSpy).toHaveBeenCalledWith('leafA', 'spineB', 'down');
    });
  });

  it('shows Mininet Runner Offline status and disables execution buttons when make topo is not running', async () => {
    const offlineCatalog: ScenarioCatalogResponse = {
      ...sampleCatalog,
      runtime_status: null,
      runner_connected: false,
      runner_error: 'Connection refused http://127.0.0.1:8090',
    };
    vi.spyOn(networkService, 'getScenarios').mockResolvedValue(offlineCatalog);

    render(
      React.createElement(ScenarioFaultLabPanel, {
        connectionState: 'LIVE_IDLE',
        topology: sampleTopology,
        initialCatalog: offlineCatalog,
      })
    );

    expect(screen.getByText('Mininet Runner Offline')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run Scenario/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Stop & Clean/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Set DOWN' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Set UP' })).toBeDisabled();
  });

  it('marks candidate paths whose constituent links are DOWN in topology.links', () => {
    const topoWithDown: TopologyData = {
      ...sampleTopology,
      links: [
        {
          id: 'l-down',
          source: 'leafA',
          target: 'spineB',
          capacity: '50M',
          delay: '2ms',
          current_traffic_mbps: 0,
          is_congested: false,
          is_bidirectional: true,
          discovery_status: 'DOWN',
          is_unconfigured: false,
        },
      ],
    };

    expect(isCandidatePathDown('spineB', topoWithDown.links)).toBe(true);
    expect(isCandidatePathDown('path-20', topoWithDown.links)).toBe(false);

    render(
      React.createElement(AiTrafficControlView, {
        status: buildStatus({
          active_path_id: 'path-20',
          available_paths: [
            { path_id: 'spineB', label: 'Spine B', capacity_mbps: 50, base_delay_ms: 2, ospf_cost: 10 },
            { path_id: 'path-20', label: 'Route Beta', capacity_mbps: 30, base_delay_ms: 5, ospf_cost: 20 },
          ],
        }),
        topology: topoWithDown,
        connectionState: 'LIVE_ACTIVE',
        chartHistory: [],
        theme: 'dark',
        isMutating: false,
        controlError: null,
        onSetMode: vi.fn(),
        onReroute: vi.fn(),
        onRestore: vi.fn(),
      })
    );

    const spineBtn = screen.getByRole('button', { name: /Spine B/i });
    const betaBtn = screen.getByRole('button', { name: /Route Beta/i });
    expect(spineBtn).toHaveTextContent('DOWN');
    expect(betaBtn).toHaveTextContent('ACTIVE');
  });
});
