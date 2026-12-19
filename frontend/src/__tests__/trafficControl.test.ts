import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  AUTO_AI_LOCKOUT_PROMPT,
  AiTrafficControlView,
} from '@/components/control/AiTrafficControlView';
import { NetworkStatusPayload } from '@/types/network';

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
        status: buildStatus({ mode: 'AUTO_AI' }),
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
});
