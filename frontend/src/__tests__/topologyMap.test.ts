import React from 'react';
import { render, screen } from '@testing-library/react';
import { beforeAll, describe, expect, it } from 'vitest';
import { TopologyMap, buildCanvasEdges } from '@/components/topology/TopologyMap';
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

    // Editor toolbar: Pan/Select cursor toggle, Reset Layout, Save version, Zone color pickers
    expect(screen.getByRole('group', { name: 'Pointer Mode' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pan' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Select' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reset Layout' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Export' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Import' })).toBeInTheDocument();
    expect(screen.getByLabelText('Import Layout JSON File')).toBeInTheDocument();
    expect(screen.getByLabelText('Layout Version Name')).toBeInTheDocument();
    expect(screen.getByLabelText('Zone DMZ color')).toBeInTheDocument();
    expect(screen.getByLabelText('Zone WAN color')).toBeInTheDocument();
  });

  it('does not animate or highlight stale 0-Mbps cached OpenFlow routes when another flow makes network LIVE_ACTIVE', () => {
    const topo: TopologyData = {
      timestamp: 2000,
      is_live_connected: true,
      zones: [{ id: 'WAN', name: 'WAN', order: 1, color: 'amber', color_hex: '#f59e0b' }],
      warnings: [],
      nodes: [
        {
          id: '11',
          dpid: '000000000000000b',
          label: 'SW A',
          type: 'switch',
          zone: 'WAN',
          tier: 1,
          status: 'online',
          is_unconfigured: false,
          load_percent: 0,
        },
        {
          id: '13',
          dpid: '000000000000000d',
          label: 'SW B',
          type: 'switch',
          zone: 'WAN',
          tier: 1,
          status: 'online',
          is_unconfigured: false,
          load_percent: 17,
        },
        {
          id: '16',
          dpid: '0000000000000010',
          label: 'WAN2',
          type: 'wan',
          zone: 'WAN',
          tier: 2,
          status: 'online',
          is_unconfigured: false,
          load_percent: 17,
        },
      ],
      links: [
        {
          id: '11-16',
          source: '11',
          target: '16',
          capacity: '50M',
          current_traffic_mbps: 0,
          is_congested: false,
          is_bidirectional: true,
          discovery_status: 'DISCOVERED',
          is_unconfigured: false,
        },
        {
          id: '13-16',
          source: '13',
          target: '16',
          capacity: '50M',
          current_traffic_mbps: 8.5,
          is_congested: false,
          is_bidirectional: true,
          discovery_status: 'DISCOVERED',
          is_unconfigured: false,
        },
        {
          id: '16-7',
          source: '16',
          target: '7',
          capacity: '50M',
          current_traffic_mbps: 8.5,
          is_congested: false,
          is_bidirectional: true,
          discovery_status: 'DISCOVERED',
          is_unconfigured: false,
        },
      ],
      active_flow_paths: [
        {
          flow_id: 'flow_stale_a_to_core',
          source: '11',
          target: '7',
          links: [
            { from: '11', to: '16' },
            { from: '16', to: '7' },
          ],
          routing_state: 'DEFAULT',
          active_path_id: '16',
          state: 'DEFAULT_PATH',
          highlight_color: '#10b981',
        },
        {
          flow_id: 'flow_active_b_to_core',
          source: '13',
          target: '7',
          links: [
            { from: '13', to: '16' },
            { from: '16', to: '7' },
          ],
          routing_state: 'STEERED',
          active_path_id: '16',
          state: 'STEERED_PATH',
          highlight_color: null,
        },
      ],
    };

    const edges = buildCanvasEdges({
      topology: topo,
      positions: {
        '11': { x: 0, y: 0 },
        '13': { x: 0, y: 100 },
        '16': { x: 200, y: 50 },
        '7': { x: 400, y: 50 },
      },
      selectedLinkId: null,
    });

    const staleEdge = edges.find((e) => e.id === '11-16')!;
    const activeEdge = edges.find((e) => e.id === '13-16')!;
    const sharedEdge = edges.find((e) => e.id === '16-7')!;

    // Stale 0-Mbps route stays completely idle
    expect(staleEdge.data?.isFlowActive).toBe(false);
    expect(staleEdge.data?.highlightColor).toBeNull();
    expect(staleEdge.data?.flowDirection).toBe('none');

    // Active 8.5M steered flow uses steered CSS token (not zone color), and shared edge inherits steered token
    expect(activeEdge.data?.isFlowActive).toBe(true);
    expect(activeEdge.data?.highlightColor).toBe('var(--noc-steered)');
    expect(activeEdge.data?.flowDirection).toBe('forward');
    expect(sharedEdge.data?.isFlowActive).toBe(true);
    expect(sharedEdge.data?.highlightColor).toBe('var(--noc-steered)');
  });

  it('colors DEFAULT flows with var(--noc-accent) even when backend sends a zone highlight_color', () => {
    const topo: TopologyData = {
      timestamp: 3000,
      is_live_connected: true,
      zones: [{ id: 'REMOTE_B', name: 'Site B', order: 1, color: 'purple', color_hex: '#a855f7' }],
      warnings: [],
      nodes: [
        { id: '14', label: 'Edge B', type: 'switch', zone: 'REMOTE_B', status: 'online', is_unconfigured: false },
        { id: '16', label: 'WAN2', type: 'wan', zone: 'WAN', status: 'online', is_unconfigured: false },
      ],
      links: [
        {
          id: '14-16',
          source: '14',
          target: '16',
          capacity: '50M',
          current_traffic_mbps: 9.1,
          is_congested: false,
          is_bidirectional: true,
          discovery_status: 'DISCOVERED',
          is_unconfigured: false,
        },
      ],
      active_flow_paths: [
        {
          flow_id: 'flow_h_b1_to_h_erp',
          source: '14',
          target: '16',
          links: [{ from: '14', to: '16' }],
          routing_state: 'DEFAULT',
          active_path_id: '16',
          state: 'DEFAULT_PATH',
          highlight_color: '#a855f7',
        },
      ],
    };

    const edges = buildCanvasEdges({
      topology: topo,
      positions: { '14': { x: 0, y: 0 }, '16': { x: 200, y: 0 } },
      selectedLinkId: null,
    });

    const edge = edges.find((e) => e.id === '14-16')!;
    expect(edge.data?.isFlowActive).toBe(true);
    expect(edge.data?.highlightColor).toBe('var(--noc-accent)');
  });
});
