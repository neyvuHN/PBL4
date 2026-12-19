'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Background,
  BackgroundVariant,
  Edge,
  EdgeTypes,
  Node,
  NodeProps,
  NodeTypes,
  OnNodeDrag,
  ReactFlow,
  ReactFlowProvider,
  useNodesState,
  useReactFlow,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  AlertCircle,
  Maximize2,
  RotateCcw,
  WifiOff,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import {
  NodePositionMap,
  OperationalConnectionState,
  TopologyData,
  TopologyLink,
  TopologyNode,
} from '@/types/network';
import { DeviceNode, DeviceNodeData } from './DeviceNode';
import { NodeInspectorDrawer } from './NodeInspectorDrawer';
import { FlowAnimationDirection, TrafficEdge, TrafficEdgeData } from './TrafficEdge';
import { resolveDeviceIcon } from './deviceIcons';
import {
  ZoneLayoutBox,
  clearLayoutPositions,
  computeTopologyFingerprint,
  computeZoneTierLayout,
  groupParallelLinks,
  loadLayoutPositions,
  saveLayoutPositions,
} from './layoutEngine';

interface ZoneGroupNodeData extends Record<string, unknown> {
  zone: ZoneLayoutBox;
}

type ZoneFlowNode = Node<ZoneGroupNodeData, 'zoneGroup'>;
type CanvasNode = Node<DeviceNodeData, 'device'> | ZoneFlowNode;
type CanvasEdge = Edge<TrafficEdgeData, 'traffic'>;

function ZoneGroupNode({ data }: NodeProps<ZoneFlowNode>) {
  const { zone } = data;
  const stroke = zone.colorHex ?? '#64748b';
  return (
    <div
      style={{
        width: zone.width,
        height: zone.height,
        borderColor: stroke,
        backgroundColor: zone.colorHex ? `${zone.colorHex}0d` : 'rgba(100,116,139,0.05)',
      }}
      className="rounded-2xl border pointer-events-none select-none p-3"
    >
      <div className="flex items-center gap-2">
        <span
          className="w-2.5 h-2.5 rounded-full shrink-0"
          style={{ backgroundColor: stroke }}
        />
        <span
          className="text-xs font-bold uppercase tracking-wider"
          style={{ color: stroke }}
        >
          {zone.name}
        </span>
      </div>
    </div>
  );
}

const NODE_TYPES: NodeTypes = {
  device: DeviceNode,
  zoneGroup: ZoneGroupNode,
};

const EDGE_TYPES: EdgeTypes = {
  traffic: TrafficEdge,
};

interface TopologyMapProps {
  topology: TopologyData | null;
  connectionState: OperationalConnectionState;
  backendError: string | null;
  compact?: boolean;
  fullBleed?: boolean;
}

interface DirectedFlowInfo {
  forward: boolean;
  reverse: boolean;
  color: string;
}

function buildDirectedFlowLookup(topology: TopologyData | null): Map<string, DirectedFlowInfo> {
  const directedMap = new Map<string, DirectedFlowInfo>();
  if (!topology || !Array.isArray(topology.active_flow_paths)) {
    return directedMap;
  }

  for (const flow of topology.active_flow_paths) {
    if (flow.routing_state === 'IDLE' || flow.state === 'IDLE') {
      continue;
    }

    const isSteered = flow.state === 'STEERED_PATH' || flow.routing_state === 'STEERED';
    const color = flow.highlight_color || (isSteered ? '#a855f7' : '#3b82f6');
    const hops = Array.isArray(flow.links) ? flow.links : [];

    for (const hop of hops) {
      const from = hop.from;
      const to = hop.to;
      if (!from || !to) continue;

      const isCanonicalForward = from.localeCompare(to) <= 0;
      const pairKey = isCanonicalForward ? `${from}:::${to}` : `${to}:::${from}`;
      const existing = directedMap.get(pairKey) ?? {
        forward: false,
        reverse: false,
        color,
      };

      if (isCanonicalForward) {
        existing.forward = true;
      } else {
        existing.reverse = true;
      }
      if (isSteered) {
        existing.color = color;
      }
      directedMap.set(pairKey, existing);
    }
  }

  return directedMap;
}

function resolveFlowDirection(
  link: TopologyLink,
  info: DirectedFlowInfo | undefined
): FlowAnimationDirection {
  if (!info) return 'none';
  const linkIsCanonical = link.source.localeCompare(link.target) <= 0;
  const fwd = linkIsCanonical ? info.forward : info.reverse;
  const rev = linkIsCanonical ? info.reverse : info.forward;
  if (fwd && rev) return 'both';
  if (fwd) return 'forward';
  if (rev) return 'reverse';
  return 'none';
}

function buildCanvasNodes(
  topology: TopologyData | null,
  layout: { positions: NodePositionMap; zoneBounds: ZoneLayoutBox[] },
  selectedNodeId: string | null,
  onHoverNode: (node: TopologyNode | null) => void
): CanvasNode[] {
  if (!topology || topology.nodes.length === 0) {
    return [];
  }

  const zoneNodes: ZoneFlowNode[] = layout.zoneBounds.map((zb) => ({
    id: `__zone_${zb.id}`,
    type: 'zoneGroup',
    position: { x: zb.x, y: zb.y },
    data: { zone: zb },
    draggable: false,
    selectable: false,
    focusable: false,
    zIndex: -10,
  }));

  const deviceNodes: Node<DeviceNodeData, 'device'>[] = topology.nodes.map((node) => ({
    id: node.id,
    type: 'device',
    position: layout.positions[node.id] ?? { x: 0, y: 0 },
    selected: selectedNodeId === node.id,
    data: {
      node,
      onHoverNode,
    },
    zIndex: 10,
  }));

  return [...zoneNodes, ...deviceNodes];
}

function TopologyMapInner({
  topology,
  connectionState,
  backendError,
  compact = false,
  fullBleed = false,
}: TopologyMapProps) {
  const { zoomIn, zoomOut, fitView } = useReactFlow();

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedLinkId, setSelectedLinkId] = useState<string | null>(null);
  const [hoveredNode, setHoveredNode] = useState<TopologyNode | null>(null);
  const [hoveredLink, setHoveredLink] = useState<TopologyLink | null>(null);
  const [fittedFingerprint, setFittedFingerprint] = useState<string>('');

  const fingerprint = useMemo(
    () => (topology?.nodes ? computeTopologyFingerprint(topology.nodes) : ''),
    [topology?.nodes]
  );

  const [savedPositions, setSavedPositions] = useState<NodePositionMap>(() =>
    fingerprint ? loadLayoutPositions(fingerprint) : {}
  );

  useEffect(() => {
    if (!fingerprint) {
      setSavedPositions({});
      return;
    }
    setSavedPositions(loadLayoutPositions(fingerprint));
  }, [fingerprint]);

  const layout = useMemo(() => {
    if (!topology || topology.nodes.length === 0) {
      return { positions: {}, zoneBounds: [] };
    }
    return computeZoneTierLayout(topology.nodes, topology.zones, savedPositions);
  }, [topology, savedPositions]);

  const [flowNodes, setFlowNodes, onNodesChange] = useNodesState<CanvasNode>(
    buildCanvasNodes(topology, layout, selectedNodeId, setHoveredNode)
  );

  useEffect(() => {
    setFlowNodes(buildCanvasNodes(topology, layout, selectedNodeId, setHoveredNode));
  }, [topology, layout, selectedNodeId, setFlowNodes]);

  useEffect(() => {
    if (!fingerprint || flowNodes.length === 0 || fittedFingerprint === fingerprint) {
      return;
    }
    const timer = setTimeout(() => {
      void fitView({ padding: fullBleed ? 0.03 : 0.06, duration: 200 });
      setFittedFingerprint(fingerprint);
    }, 80);
    return () => clearTimeout(timer);
  }, [fingerprint, flowNodes.length, fittedFingerprint, fitView, fullBleed]);

  const handleNodeDragStop: OnNodeDrag<CanvasNode> = useCallback(
    (_event, draggedNode) => {
      if (draggedNode.type !== 'device' || !fingerprint) {
        return;
      }
      setSavedPositions((prev) => {
        const next: NodePositionMap = {
          ...prev,
          [draggedNode.id]: {
            x: Math.round(draggedNode.position.x),
            y: Math.round(draggedNode.position.y),
          },
        };
        saveLayoutPositions(fingerprint, next);
        return next;
      });
    },
    [fingerprint]
  );

  const handleResetLayout = useCallback(() => {
    if (!fingerprint) {
      return;
    }
    clearLayoutPositions(fingerprint);
    setSavedPositions({});
    setTimeout(() => {
      void fitView({ padding: fullBleed ? 0.03 : 0.06, duration: 250 });
    }, 50);
  }, [fingerprint, fitView, fullBleed]);

  const flowEdges: CanvasEdge[] = useMemo(() => {
    if (!topology || topology.links.length === 0) {
      return [];
    }
    const parallelMap = groupParallelLinks(topology.links);
    const directedFlows = buildDirectedFlowLookup(topology);
    const isNetworkActive = connectionState === 'LIVE_ACTIVE';

    return topology.links.map((link) => {
      const pairKey =
        link.source.localeCompare(link.target) <= 0
          ? `${link.source}:::${link.target}`
          : `${link.target}:::${link.source}`;
      const geom = parallelMap.get(link.id);
      const flowInfo = directedFlows.get(pairKey);
      const hasMeasuredTraffic = link.current_traffic_mbps > 0;

      // Only animate or highlight active paths when real traffic is actually active (never on stale IDLE rules)
      const isFlowActive =
        hasMeasuredTraffic || (isNetworkActive && Boolean(flowInfo));
      const flowDirection = isFlowActive
        ? resolveFlowDirection(link, flowInfo)
        : 'none';

      return {
        id: link.id,
        source: link.source,
        target: link.target,
        type: 'traffic',
        selected: selectedLinkId === link.id,
        data: {
          link,
          curveOffsetPx: geom?.curveOffsetPx ?? 0,
          pairCount: geom?.pairCount ?? 1,
          highlightColor: isFlowActive ? (flowInfo?.color ?? null) : null,
          isFlowActive,
          flowDirection,
          onSelectLink: (lnk) => {
            setSelectedNodeId(null);
            setSelectedLinkId(lnk.id);
          },
          onHoverLink: setHoveredLink,
        },
      };
    });
  }, [topology, connectionState, selectedLinkId]);

  const selectedNode = useMemo(
    () => topology?.nodes.find((n) => n.id === selectedNodeId) ?? null,
    [topology, selectedNodeId]
  );
  const selectedLink = useMemo(
    () => topology?.links.find((l) => l.id === selectedLinkId) ?? null,
    [topology, selectedLinkId]
  );

  // Explicit empty / disconnected states (Principle VIII — zero fake nodes/links)
  if (connectionState === 'BACKEND_CONFIG_ERROR' || connectionState === 'BACKEND_OFFLINE') {
    return (
      <div className="noc-panel rounded-2xl p-8 flex flex-col items-center justify-center text-center min-h-[420px]">
        <div className="w-12 h-12 rounded-2xl bg-red-500/15 border border-red-500/40 flex items-center justify-center mb-3">
          <WifiOff className="w-6 h-6 text-red-400" />
        </div>
        <h3 className="text-base font-bold text-noc-text">
          {connectionState === 'BACKEND_CONFIG_ERROR'
            ? 'Frontend Environment Configuration Error'
            : 'Backend Orchestrator Unreachable'}
        </h3>
        <p className="mt-1.5 text-sm text-noc-muted max-w-lg">
          {backendError ||
            'No topology data available while backend service is offline. Zero synthetic fallback nodes generated.'}
        </p>
      </div>
    );
  }

  if (!topology || topology.nodes.length === 0) {
    return (
      <div className="noc-panel rounded-2xl p-8 flex flex-col items-center justify-center text-center min-h-[420px]">
        <div className="w-12 h-12 rounded-2xl bg-amber-500/15 border border-amber-500/40 flex items-center justify-center mb-3">
          <AlertCircle className="w-6 h-6 text-amber-400" />
        </div>
        <h3 className="text-base font-bold text-noc-text">
          {connectionState === 'CONTROLLER_OFFLINE'
            ? 'SDN Controller Disconnected'
            : 'No Topology Devices Discovered'}
        </h3>
        <p className="mt-1.5 text-sm text-noc-muted max-w-lg">
          {topology?.warnings?.[0] ||
            'Waiting for OpenFlow switches and hosts from Ryu Controller telemetry.'}
        </p>
      </div>
    );
  }

  const heightClass = fullBleed
    ? 'flex-1 min-h-0'
    : compact
      ? 'h-[480px]'
      : 'h-[calc(100vh-210px)] min-h-[560px]';

  return (
    <div
      className={
        fullBleed
          ? 'flex flex-col lg:flex-row items-stretch flex-1 h-[calc(100vh-3.5rem)] min-h-[580px]'
          : 'flex flex-col lg:flex-row gap-4 items-stretch'
      }
    >
      <div
        className={
          fullBleed
            ? 'flex-1 bg-noc-panel overflow-hidden flex flex-col min-h-0'
            : 'flex-1 noc-panel rounded-2xl overflow-hidden flex flex-col'
        }
      >
        {/* Dedicated Map Controls & Legend Header (never overlaps Zone headings) */}
        <div className="px-3.5 py-2.5 border-b border-noc-border bg-noc-surface/70 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => void zoomIn({ duration: 200 })}
              className="p-1.5 rounded-lg hover:bg-noc-elevated text-noc-secondary hover:text-noc-text transition-colors"
              title="Zoom In"
              aria-label="Zoom In"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => void zoomOut({ duration: 200 })}
              className="p-1.5 rounded-lg hover:bg-noc-elevated text-noc-secondary hover:text-noc-text transition-colors"
              title="Zoom Out"
              aria-label="Zoom Out"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => void fitView({ padding: fullBleed ? 0.03 : 0.06, duration: 250 })}
              className="p-1.5 rounded-lg hover:bg-noc-elevated text-noc-secondary hover:text-noc-text transition-colors"
              title="Fit View"
              aria-label="Fit View"
            >
              <Maximize2 className="w-4 h-4" />
            </button>
            <div className="w-px h-4 bg-noc-border mx-1" />
            <button
              type="button"
              onClick={handleResetLayout}
              className="px-2.5 py-1 rounded-lg hover:bg-noc-elevated text-xs font-medium text-noc-secondary hover:text-noc-text flex items-center gap-1.5 transition-colors border border-noc-border"
              title="Reset saved node positions to automatic Zone & Tier layout"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Layout</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[11px] text-noc-secondary">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" />
              Online
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-red-500" />
              Offline
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full border border-dashed border-amber-400 bg-amber-400/20" />
              Unconfigured
            </span>
            <span className="w-px h-3.5 bg-noc-border hidden sm:inline-block" />
            <span className="flex items-center gap-1.5">
              <span className="w-3.5 h-0.5 bg-blue-500 inline-block" />
              Default Flow
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3.5 h-0.5 bg-purple-500 inline-block" />
              Steered Flow
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3.5 h-0.5 bg-red-500 inline-block" />
              Congested Link
            </span>
          </div>
        </div>

        <div className={`relative w-full ${heightClass}`}>
          <ReactFlow
            nodes={flowNodes}
            edges={flowEdges}
            nodeTypes={NODE_TYPES}
            edgeTypes={EDGE_TYPES}
            onNodesChange={onNodesChange}
            onNodeDragStop={handleNodeDragStop}
            onNodeClick={(_ev, clicked) => {
              if (clicked.type !== 'device') return;
              setSelectedLinkId(null);
              setSelectedNodeId(clicked.id);
            }}
            onPaneClick={() => {
              setSelectedNodeId(null);
              setSelectedLinkId(null);
            }}
            fitView
            fitViewOptions={{ padding: fullBleed ? 0.03 : 0.06 }}
            minZoom={0.2}
            maxZoom={2.2}
            proOptions={{ hideAttribution: true }}
          >
            <Background
              variant={BackgroundVariant.Dots}
              gap={22}
              size={1.4}
              color="var(--noc-grid-dot)"
            />
          </ReactFlow>

          {/* Hover Tooltip (Bottom-left) */}
          {(hoveredNode || hoveredLink) && (
            <div className="absolute bottom-3 left-3 z-20 noc-panel px-3.5 py-2.5 rounded-xl shadow-xl max-w-sm text-xs pointer-events-none">
              {hoveredNode && (
                <div>
                  <div className="flex items-center justify-between gap-3">
                    <span className="font-bold text-noc-text">{hoveredNode.label}</span>
                    <span className="font-mono text-noc-muted">
                      {resolveDeviceIcon(hoveredNode.type).roleLabel}
                    </span>
                  </div>
                  <div className="mt-1 text-noc-muted flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[11px]">
                    <span>Zone: {hoveredNode.zone}</span>
                    <span>
                      Peak Port Load:{' '}
                      {hoveredNode.load_percent !== null && hoveredNode.load_percent !== undefined
                        ? `${hoveredNode.load_percent.toFixed(1)}%`
                        : 'N/A'}
                    </span>
                    {hoveredNode.ip && <span>IP: {hoveredNode.ip}</span>}
                  </div>
                  {resolveDeviceIcon(hoveredNode.type).capabilityDisclosure && (
                    <p className="mt-1 text-[11px] text-blue-400">
                      {resolveDeviceIcon(hoveredNode.type).capabilityDisclosure}
                    </p>
                  )}
                </div>
              )}

              {!hoveredNode && hoveredLink && (
                <div>
                  <div className="font-bold text-noc-text">
                    {hoveredLink.source} ↔ {hoveredLink.target}
                  </div>
                  <div className="mt-1 text-noc-muted flex flex-wrap gap-x-3 font-mono text-[11px]">
                    <span>
                      {hoveredLink.current_traffic_mbps.toFixed(2)} / {hoveredLink.capacity}
                    </span>
                    <span>{hoveredLink.discovery_status}</span>
                    {hoveredLink.is_congested && (
                      <span className="text-red-400 font-bold">CONGESTED</span>
                    )}
                    {hoveredLink.rtt_ms !== null && hoveredLink.rtt_ms !== undefined && (
                      <span>RTT: {hoveredLink.rtt_ms.toFixed(1)}ms</span>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {(selectedNode || selectedLink) && (
        <NodeInspectorDrawer
          selectedNode={selectedNode}
          selectedLink={selectedLink}
          allLinks={topology.links}
          onClose={() => {
            setSelectedNodeId(null);
            setSelectedLinkId(null);
          }}
          onSelectLink={(lnk) => {
            setSelectedNodeId(null);
            setSelectedLinkId(lnk.id);
          }}
        />
      )}
    </div>
  );
}

export function TopologyMap(props: TopologyMapProps) {
  return (
    <ReactFlowProvider>
      <TopologyMapInner {...props} />
    </ReactFlowProvider>
  );
}
