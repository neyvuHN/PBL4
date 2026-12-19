import React from 'react';
import { render, screen } from '@testing-library/react';
import { beforeAll, describe, expect, it } from 'vitest';
import { TopologyMap } from '@/components/topology/TopologyMap';
import { TopologyData } from '@/types/network';

beforeAll(() => {
  if (typeof globalThis.ResizeObserver === 'undefined') {
    globalThis.ResizeObserver = class ResizeObserver {
      observe() {}
      unobserve() {}
      disconnect() {}
    };
  }
});

describe('TopologyMap render check', () => {
  it('renders discovered zones and device nodes when LIVE_IDLE', () => {
    const topo: TopologyData = {
      timestamp: 1000,
      is_live_connected: true,
      zones: [
        { id: 'DMZ', name: 'DMZ', order: 1, color: 'blue', color_hex: '#06b6d4' },
        { id: 'WAN', name: 'WAN', order: 3, color: 'amber', color_hex: '#f59e0b' },
      ],
      warnings: [],
      nodes: [
        {
          id: '1',
          dpid: '0000000000000001',
          label: 'ISP GW',
          type: 'switch',
          zone: 'DMZ',
          tier: 1,
          status: 'online',
          is_unconfigured: false,
          load_percent: 0,
        },
        {
          id: '16',
          dpid: '0000000000000010',
          label: 'WAN2 (Path B)',
          type: 'wan',
          zone: 'WAN',
          tier: 2,
          status: 'online',
          is_unconfigured: false,
          load_percent: 0,
        },
      ],
      links: [
        {
          id: '1-16',
          source: '1',
          target: '16',
          capacity: '50M',
          current_traffic_mbps: 0,
          is_congested: false,
          is_bidirectional: true,
          discovery_status: 'DISCOVERED',
          is_unconfigured: false,
        },
      ],
      active_flow_paths: [],
    };

    const { container } = render(
      React.createElement(TopologyMap, {
        topology: topo,
        connectionState: 'LIVE_IDLE',
        backendError: null,
      })
    );

    expect(screen.getByTestId('device-node-1')).toBeInTheDocument();
    expect(screen.getByTestId('device-node-16')).toBeInTheDocument();
    expect(container.querySelectorAll('.react-flow__node').length).toBe(4);
  });
});
