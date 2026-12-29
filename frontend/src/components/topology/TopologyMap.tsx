'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Background,
  BackgroundVariant,
  Edge,
  EdgeTypes,
  Node,
  NodeProps,
  NodeResizer,
  NodeTypes,
  OnNodeDrag,
  ReactFlow,
  ReactFlowProvider,
  SelectionDragHandler,
  SelectionMode,
  useNodesState,
  useReactFlow,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  AlertCircle,
  BoxSelect,
  Download,
  GripHorizontal,
  Hand,
  Maximize2,
  Palette,
  RotateCcw,
  Save,
  Trash2,
  Upload,
  WifiOff,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import {
  NodePositionMap,
  OperationalConnectionState,
  SavedLayoutVersion,
  TopologyData,
  TopologyLink,
  TopologyNode,
  ZoneCustomizationMap,
} from '@/types/network';
import { DeviceNode, DeviceNodeData } from './DeviceNode';
import { NodeInspectorDrawer } from './NodeInspectorDrawer';
import { FlowAnimationDirection, TrafficEdge, TrafficEdgeData } from './TrafficEdge';
import { resolveDeviceIcon } from './deviceIcons';
import {
  NodeRectItem,
  ZoneLayoutBox,
  ZoneRect,
  buildTopologyLayoutExportBundle,
  clearLayoutPositions,
  clearZoneCustomizations,
  computeTopologyFingerprint,
  computeZoneDragPositionUpdates,
  computeZoneTierLayout,
  deleteSavedLayoutVersion,
  groupParallelLinks,
  importTopologyLayoutBundle,
  isNodeCenterInsideZone,
  isValidHexColor,
  loadLayoutPositions,
  loadSavedLayoutVersions,
  loadZoneCustomizations,
  saveLayoutPositions,
  saveNamedLayoutVersion,
  saveZoneCustomizations,
} from './layoutEngine';

interface ZoneDragSession {
  zoneNodeId: string;
  zoneId: string;
  startZoneRect: ZoneRect;
  containedStartById: Map<string, { x: number; y: number }>;
  devicesSnapshot: NodeRectItem[];
  skipNodeIds: Set<string>;
}

interface ZoneGroupNodeData extends Record<string, unknown> {
  zone: ZoneLayoutBox;
  onResizeZone: (zoneId: string, rect: { x: number; y: number; width: number; height: number }) => void;
  onChangeZoneColor: (zoneId: string, colorHex: string) => void;
}

type ZoneFlowNode = Node<ZoneGroupNodeData, 'zoneGroup'>;
type CanvasNode = Node<DeviceNodeData, 'device'> | ZoneFlowNode;
type CanvasEdge = Edge<TrafficEdgeData, 'traffic'>;
type PointerInteractionMode = 'pan' | 'select';

function ZoneGroupNode({ data, selected }: NodeProps<ZoneFlowNode>) {
  const { zone, onResizeZone, onChangeZoneColor } = data;
  const stroke = zone.colorHex ?? '#64748b';
  const pickerColor = isValidHexColor(zone.colorHex) ? zone.colorHex : '#64748b';

  return (
    <>
      <NodeResizer
        isVisible={Boolean(selected)}
        minWidth={200}
        minHeight={160}
        color={stroke}
        handleStyle={{
          width: 12,
          height: 12,
          borderRadius: 3,
          pointerEvents: 'all',
          zIndex: 30,
        }}
        lineStyle={{
          pointerEvents: 'all',
          borderWidth: 4,
          zIndex: 25,
        }}
        onResizeEnd={(_ev, params) => {
          onResizeZone(zone.id, {
            x: Math.round(params.x),
            y: Math.round(params.y),
            width: Math.round(params.width),
            height: Math.round(params.height),
          });
        }}
      />

      <div
        style={{
          borderColor: stroke,
          backgroundColor: zone.colorHex ? `${zone.colorHex}12` : 'rgba(100,116,139,0.06)',
        }}
        className={[
          'w-full h-full rounded-2xl border select-none flex flex-col pointer-events-none transition-shadow',
          selected ? 'ring-2 ring-noc-accent shadow-lg' : '',
        ].join(' ')}
      >
        {/* Interactive Zone Header: drag handle + inline color picker */}
        <div
          className="zone-drag-handle pointer-events-auto cursor-grab active:cursor-grabbing px-3 py-2 flex items-center justify-between gap-2 rounded-t-2xl border-b border-transparent hover:border-noc-border/60"
          title="Drag header to move zone · Click to resize"
        >
          <div className="flex items-center gap-2 min-w-0">
            <GripHorizontal className="w-3.5 h-3.5 text-noc-muted shrink-0" />
            <span
              className="w-2.5 h-2.5 rounded-full shrink-0"
              style={{ backgroundColor: stroke }}
            />
            <span
              className="text-xs font-bold uppercase tracking-wider truncate"
              style={{ color: stroke }}
            >
              {zone.name}
            </span>
          </div>

          <label
            className="nodrag nopan flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-noc-elevated/60 cursor-pointer shrink-0"
            title="Change zone color"
            onClick={(ev) => ev.stopPropagation()}
          >
            <Palette className="w-3.5 h-3.5" style={{ color: stroke }} />
            <input
              type="color"
              aria-label={`Zone ${zone.name} color`}
              value={pickerColor}
              onChange={(ev) => onChangeZoneColor(zone.id, ev.target.value)}
              className="w-4 h-4 rounded border-0 bg-transparent p-0 cursor-pointer"
            />
          </label>
        </div>
      </div>
    </>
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
  isSteered: boolean;
  color: string;
}

  export function buildDirectedFlowLookup(topology: TopologyData | null): Map<string, DirectedFlowInfo> {
    const directedMap = new Map<string, DirectedFlowInfo>();
    if (!topology || !Array.isArray(topology.active_flow_paths)) {
      return directedMap;
    }

    const measuredRateByPair = new Map<string, number>();
    for (const lk of topology.links ?? []) {
      const pk =
        lk.source.localeCompare(lk.target) <= 0
          ? `${lk.source}:::${lk.target}`
          : `${lk.target}:::${lk.source}`;
      measuredRateByPair.set(pk, Math.max(measuredRateByPair.get(pk) ?? 0, lk.current_traffic_mbps));
    }

  const orderedFlows: Array<{
    flow: TopologyData['active_flow_paths'][number];
    isFullyActive: boolean;
  }> = [];

  for (const flow of topology.active_flow_paths) {
    if (flow.routing_state === 'IDLE' || flow.state === 'IDLE') {
      continue;
    }
    const hops = Array.isArray(flow.links) ? flow.links : [];
    if (hops.length === 0) continue;

    let knownHops = 0;
    let activeHops = 0;
    for (const hop of hops) {
      if (!hop.from || !hop.to) continue;
      const pk =
        hop.from.localeCompare(hop.to) <= 0
          ? `${hop.from}:::${hop.to}`
          : `${hop.to}:::${hop.from}`;
      const rate = measuredRateByPair.get(pk);
      if (rate !== undefined) {
        knownHops += 1;
        if (rate > 0) activeHops += 1;
      }
    }

    if (knownHops > 0 && activeHops === 0) {
      continue;
    }
    const isFullyActive = knownHops > 0 && activeHops === knownHops;
    orderedFlows.push({ flow, isFullyActive });
  }

  // Paint partial routes first so fully active routes overwrite shared links with authoritative color
  orderedFlows.sort((a, b) => Number(a.isFullyActive) - Number(b.isFullyActive));

  for (const { flow } of orderedFlows) {
    const isSteered = flow.state === 'STEERED_PATH' || flow.routing_state === 'STEERED';
    const routeColor = isSteered ? 'var(--noc-steered)' : 'var(--noc-accent)';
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
        isSteered: false,
        color: routeColor,
      };

      if (isCanonicalForward) {
        existing.forward = true;
      } else {
        existing.reverse = true;
      }
      if (isSteered) {
        existing.isSteered = true;
        existing.color = 'var(--noc-steered)';
      } else if (!existing.isSteered) {
        existing.color = 'var(--noc-accent)';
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

  export function buildCanvasEdges(params: {
    topology: TopologyData | null;
    positions: NodePositionMap;
    selectedLinkId: string | null;
    onSelectLink?: (link: TopologyLink) => void;
    onHoverLink?: (link: TopologyLink | null) => void;
  }): CanvasEdge[] {
    const { topology, positions, selectedLinkId, onSelectLink, onHoverLink } = params;
    if (!topology || topology.links.length === 0) {
      return [];
    }

    const parallelMap = groupParallelLinks(topology.links);
    const directedFlows = buildDirectedFlowLookup(topology);

    return topology.links.map((link) => {
      const pairKey =
        link.source.localeCompare(link.target) <= 0
          ? `${link.source}:::${link.target}`
          : `${link.target}:::${link.source}`;
      const geom = parallelMap.get(link.id);
      const flowInfo = directedFlows.get(pairKey);
      const hasMeasuredTraffic = link.current_traffic_mbps > 0;

      // Only animate/highlight links with actual measured traffic > 0 Mbps so cached idle
      // OpenFlow routes (idle_timeout=300s) never resurrect after their iperf3 stream finishes.
      const isFlowActive = hasMeasuredTraffic;
      const flowDirection = isFlowActive ? resolveFlowDirection(link, flowInfo) : 'none';

      const srcPos = positions[link.source];
      const tgtPos = positions[link.target];
      const isRightToLeft = Boolean(srcPos && tgtPos && srcPos.x > tgtPos.x + 20);

      return {
        id: link.id,
        source: link.source,
        target: link.target,
        sourceHandle: isRightToLeft ? 'out-left' : 'out-right',
        targetHandle: isRightToLeft ? 'in-right' : 'in-left',
        type: 'traffic',
        selected: selectedLinkId === link.id,
        data: {
          link,
          curveOffsetPx: geom?.curveOffsetPx ?? 0,
          pairCount: geom?.pairCount ?? 1,
          highlightColor: isFlowActive ? (flowInfo?.color ?? null) : null,
          isFlowActive,
          flowDirection,
          onSelectLink,
          onHoverLink,
        },
      };
    });
  }

  function buildCanvasNodes(
    topology: TopologyData | null,
    layout: { positions: NodePositionMap; zoneBounds: ZoneLayoutBox[] },
    selectedNodeId: string | null,
    selectedZoneId: string | null,
    onHoverNode: (node: TopologyNode | null) => void,
    onResizeZone: (zoneId: string, rect: { x: number; y: number; width: number; height: number }) => void,
    onChangeZoneColor: (zoneId: string, colorHex: string) => void
  ): CanvasNode[] {
    if (!topology || topology.nodes.length === 0) {
      return [];
    }

    const zoneNodes: ZoneFlowNode[] = layout.zoneBounds.map((zb) => ({
      id: `__zone_${zb.id}`,
      type: 'zoneGroup',
      position: { x: zb.x, y: zb.y },
      width: zb.width,
      height: zb.height,
      style: { pointerEvents: 'none' },
      dragHandle: '.zone-drag-handle',
      draggable: true,
      selectable: true,
      selected: selectedZoneId === zb.id,
      data: {
        zone: zb,
        onResizeZone,
        onChangeZoneColor,
      },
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

    const [pointerMode, setPointerMode] = useState<PointerInteractionMode>('pan');
    const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
    const [selectedZoneId, setSelectedZoneId] = useState<string | null>(null);
    const [selectedLinkId, setSelectedLinkId] = useState<string | null>(null);
    const [hoveredNode, setHoveredNode] = useState<TopologyNode | null>(null);
    const [hoveredLink, setHoveredLink] = useState<TopologyLink | null>(null);
    const [fittedFingerprint, setFittedFingerprint] = useState<string>('');
    const [versionNameInput, setVersionNameInput] = useState<string>('');
    const [activeVersionId, setActiveVersionId] = useState<string>('');
    const [layoutTransferBanner, setLayoutTransferBanner] = useState<{
      tone: 'success' | 'error';
      message: string;
    } | null>(null);
    const importFileInputRef = useRef<HTMLInputElement | null>(null);

    const fingerprint = useMemo(
      () => (topology?.nodes ? computeTopologyFingerprint(topology.nodes) : ''),
      [topology?.nodes]
    );

    const [savedPositions, setSavedPositions] = useState<NodePositionMap>(() =>
      fingerprint ? loadLayoutPositions(fingerprint) : {}
    );
    const [zoneCustomizations, setZoneCustomizations] = useState<ZoneCustomizationMap>(() =>
      fingerprint ? loadZoneCustomizations(fingerprint) : {}
    );
    const [savedVersions, setSavedVersions] = useState<SavedLayoutVersion[]>(() =>
      fingerprint ? loadSavedLayoutVersions(fingerprint) : []
    );

    const savedPositionsRef = useRef<NodePositionMap>(savedPositions);
    savedPositionsRef.current = savedPositions;

    useEffect(() => {
      if (!fingerprint) {
        setSavedPositions({});
        setZoneCustomizations({});
        setSavedVersions([]);
        setActiveVersionId('');
        return;
      }
      setSavedPositions(loadLayoutPositions(fingerprint));
      setZoneCustomizations(loadZoneCustomizations(fingerprint));
      setSavedVersions(loadSavedLayoutVersions(fingerprint));
    }, [fingerprint]);

    const layoutPositionsRef = useRef<NodePositionMap>({});

    const handleResizeZone = useCallback(
      (zoneId: string, rect: { x: number; y: number; width: number; height: number }) => {
        if (!fingerprint) return;

        // Freeze unpersisted devices of this zone before updating zone bounds so top/left resize
        // or box shrinking never shifts or pulls devices that now sit outside the Zone rectangle.
        const freezeUpdates: NodePositionMap = {};
        if (topology) {
          for (const n of topology.nodes) {
            if (n.zone === zoneId && !savedPositionsRef.current[n.id]) {
              const pos = layoutPositionsRef.current[n.id];
              if (pos) {
                freezeUpdates[n.id] = { x: Math.round(pos.x), y: Math.round(pos.y) };
              }
            }
          }
        }
        if (Object.keys(freezeUpdates).length > 0) {
          setSavedPositions((prev) => {
            const next = { ...prev, ...freezeUpdates };
            saveLayoutPositions(fingerprint, next);
            return next;
          });
        }

        setZoneCustomizations((prev) => {
          const next: ZoneCustomizationMap = {
            ...prev,
            [zoneId]: {
              ...prev[zoneId],
              x: rect.x,
              y: rect.y,
              width: rect.width,
              height: rect.height,
            },
          };
          saveZoneCustomizations(fingerprint, next);
          return next;
        });
      },
      [fingerprint, topology]
    );

    const handleChangeZoneColor = useCallback(
      (zoneId: string, colorHex: string) => {
        if (!fingerprint || !isValidHexColor(colorHex)) return;
        setZoneCustomizations((prev) => {
          const next: ZoneCustomizationMap = {
            ...prev,
            [zoneId]: {
              ...prev[zoneId],
              colorHex,
            },
          };
          saveZoneCustomizations(fingerprint, next);
          return next;
        });
      },
      [fingerprint]
    );

    const layout = useMemo(() => {
      if (!topology || topology.nodes.length === 0) {
        return { positions: {}, zoneBounds: [] };
      }
      return computeZoneTierLayout(
        topology.nodes,
        topology.zones,
        savedPositions,
        topology.links,
        zoneCustomizations
      );
    }, [topology, savedPositions, zoneCustomizations]);

    layoutPositionsRef.current = layout.positions;

    const [flowNodes, setFlowNodes, onNodesChange] = useNodesState<CanvasNode>(
      buildCanvasNodes(
        topology,
        layout,
        selectedNodeId,
        selectedZoneId,
        setHoveredNode,
        handleResizeZone,
        handleChangeZoneColor
      )
    );

    const flowNodesRef = useRef<CanvasNode[]>(flowNodes);
    flowNodesRef.current = flowNodes;

    const activeZoneDragsRef = useRef<Map<string, ZoneDragSession> | null>(null);

    useEffect(() => {
      setFlowNodes((prevNodes) => {
        if (activeZoneDragsRef.current && activeZoneDragsRef.current.size > 0) {
          return prevNodes;
        }
        const prevById = new Map(prevNodes.map((n) => [n.id, n]));
        const nextNodes = buildCanvasNodes(
          topology,
          layout,
          selectedNodeId,
          selectedZoneId,
          setHoveredNode,
          handleResizeZone,
          handleChangeZoneColor
        );
        return nextNodes.map((next) => {
          const prev = prevById.get(next.id);
          if (!prev) return next;
          // Preserve active drag/resize dimensions and React Flow multi-selection across 2s polling updates
          if (prev.dragging || prev.resizing) {
            return {
              ...next,
              position: prev.position,
              width: prev.width,
              height: prev.height,
              measured: prev.measured,
              dragging: prev.dragging,
              resizing: prev.resizing,
              selected: prev.selected,
            } as CanvasNode;
          }
          return {
            ...next,
            selected: prev.selected,
          } as CanvasNode;
        });
      });
    }, [
      topology,
      layout,
      selectedNodeId,
      selectedZoneId,
      handleResizeZone,
      handleChangeZoneColor,
      setFlowNodes,
    ]);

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

    const beginZoneDragSessions = useCallback((draggedList: CanvasNode[]) => {
      const zoneNodes = draggedList.filter((n): n is ZoneFlowNode => n.type === 'zoneGroup');
      if (zoneNodes.length === 0) {
        activeZoneDragsRef.current = null;
        return;
      }

      const skipSelectedIds = new Set(
        draggedList.filter((n) => n.type === 'device').map((n) => n.id)
      );
      const allDevicesSnapshot: NodeRectItem[] = [];
      for (const n of flowNodesRef.current) {
        if (n.type === 'device') {
          allDevicesSnapshot.push({
            id: n.id,
            x: n.position.x,
            y: n.position.y,
            width: n.measured?.width ?? n.width,
            height: n.measured?.height ?? n.height,
            zone: n.data.node.zone,
          });
        }
      }

      const sessions = new Map<string, ZoneDragSession>();
      const claimedDeviceIds = new Set<string>(skipSelectedIds);

      for (const zn of zoneNodes) {
        const startZoneRect: ZoneRect = {
          x: zn.position.x,
          y: zn.position.y,
          width: zn.measured?.width ?? zn.width ?? zn.data.zone.width,
          height: zn.measured?.height ?? zn.height ?? zn.data.zone.height,
        };

        const containedStartById = new Map<string, { x: number; y: number }>();
        for (const dev of allDevicesSnapshot) {
          if (!claimedDeviceIds.has(dev.id) && isNodeCenterInsideZone(dev, startZoneRect)) {
            containedStartById.set(dev.id, { x: dev.x, y: dev.y });
            claimedDeviceIds.add(dev.id);
          }
        }

        sessions.set(zn.id, {
          zoneNodeId: zn.id,
          zoneId: zn.data.zone.id,
          startZoneRect,
          containedStartById,
          devicesSnapshot: allDevicesSnapshot,
          skipNodeIds: skipSelectedIds,
        });
      }

      activeZoneDragsRef.current = sessions;
    }, []);

    const applyLiveZoneDragDelta = useCallback(
      (movedList: CanvasNode[]) => {
        const sessions = activeZoneDragsRef.current;
        if (!sessions || sessions.size === 0) return;

        const deltaByDeviceId = new Map<string, { x: number; y: number }>();
        for (const n of movedList) {
          if (n.type !== 'zoneGroup') continue;
          const session = sessions.get(n.id);
          if (!session) continue;
          const dx = n.position.x - session.startZoneRect.x;
          const dy = n.position.y - session.startZoneRect.y;
          session.containedStartById.forEach((startPos, devId) => {
            deltaByDeviceId.set(devId, { x: startPos.x + dx, y: startPos.y + dy });
          });
        }

        if (deltaByDeviceId.size === 0) return;

        setFlowNodes((prev) =>
          prev.map((node) => {
            if (node.type !== 'device') return node;
            const nextPos = deltaByDeviceId.get(node.id);
            if (!nextPos) return node;
            return {
              ...node,
              position: nextPos,
            };
          })
        );
      },
      [setFlowNodes]
    );

    const persistMovedNodes = useCallback(
      (movedNodes: CanvasNode[]) => {
        if (!fingerprint || movedNodes.length === 0) {
          activeZoneDragsRef.current = null;
          return;
        }

        const sessions = activeZoneDragsRef.current;
        const deviceUpdates: NodePositionMap = {};
        const zoneUpdates: ZoneCustomizationMap = {};

        for (const n of movedNodes) {
          if (n.type === 'device') {
            deviceUpdates[n.id] = {
              x: Math.round(n.position.x),
              y: Math.round(n.position.y),
            };
          } else if (n.type === 'zoneGroup') {
            const zId = n.data.zone.id;
            zoneUpdates[zId] = {
              x: Math.round(n.position.x),
              y: Math.round(n.position.y),
            };

            const session = sessions?.get(n.id);
            if (sessions && session) {
              const dx = n.position.x - session.startZoneRect.x;
              const dy = n.position.y - session.startZoneRect.y;
              const otherZoneClaimedIds = new Set<string>(session.skipNodeIds);
              sessions.forEach((other, otherKey) => {
                if (otherKey !== n.id) {
                  other.containedStartById.forEach((_p, devId) => otherZoneClaimedIds.add(devId));
                }
              });
              const zoneDeviceUpdates = computeZoneDragPositionUpdates({
                devices: session.devicesSnapshot,
                startZoneRect: session.startZoneRect,
                zoneId: zId,
                dx,
                dy,
                existingSavedPositions: savedPositionsRef.current,
                skipNodeIds: otherZoneClaimedIds,
              });
              Object.assign(deviceUpdates, zoneDeviceUpdates);
            }
          }
        }

        activeZoneDragsRef.current = null;

        if (Object.keys(deviceUpdates).length > 0) {
          setSavedPositions((prev) => {
            const next = { ...prev, ...deviceUpdates };
            saveLayoutPositions(fingerprint, next);
            return next;
          });
        }

        if (Object.keys(zoneUpdates).length > 0) {
          setZoneCustomizations((prev) => {
            const next: ZoneCustomizationMap = { ...prev };
            for (const [zId, coords] of Object.entries(zoneUpdates)) {
              next[zId] = { ...prev[zId], ...coords };
            }
            saveZoneCustomizations(fingerprint, next);
            return next;
          });
        }
      },
      [fingerprint]
    );

    const handleNodeDragStart: OnNodeDrag<CanvasNode> = useCallback(
      (_event, draggedNode, movedNodes) => {
        const list = movedNodes && movedNodes.length > 0 ? movedNodes : [draggedNode];
        beginZoneDragSessions(list);
      },
      [beginZoneDragSessions]
    );

    const handleNodeDrag: OnNodeDrag<CanvasNode> = useCallback(
      (_event, draggedNode, movedNodes) => {
        const list = movedNodes && movedNodes.length > 0 ? movedNodes : [draggedNode];
        applyLiveZoneDragDelta(list);
      },
      [applyLiveZoneDragDelta]
    );

    const handleNodeDragStop: OnNodeDrag<CanvasNode> = useCallback(
      (_event, draggedNode, movedNodes) => {
        const list = movedNodes && movedNodes.length > 0 ? movedNodes : [draggedNode];
        persistMovedNodes(list);
      },
      [persistMovedNodes]
    );

    const handleSelectionDragStart: SelectionDragHandler<CanvasNode> = useCallback(
      (_event, selectedNodes) => {
        beginZoneDragSessions(selectedNodes);
      },
      [beginZoneDragSessions]
    );

    const handleSelectionDrag: SelectionDragHandler<CanvasNode> = useCallback(
      (_event, selectedNodes) => {
        applyLiveZoneDragDelta(selectedNodes);
      },
      [applyLiveZoneDragDelta]
    );

    const handleSelectionDragStop: SelectionDragHandler<CanvasNode> = useCallback(
      (_event, selectedNodes) => {
        persistMovedNodes(selectedNodes);
      },
      [persistMovedNodes]
    );

    /**
     * Resets active map coordinates & zone bounds back to automatic Method A layout.
     * Deliberately preserves all saved user layout versions (`pbl4_topo_versions_v1_*`).
     */
    const handleResetLayout = useCallback(() => {
      if (!fingerprint) {
        return;
      }
      clearLayoutPositions(fingerprint);
      clearZoneCustomizations(fingerprint);
      setSavedPositions({});
      setZoneCustomizations({});
      setActiveVersionId('');
      setTimeout(() => {
        void fitView({ padding: fullBleed ? 0.03 : 0.06, duration: 250 });
      }, 50);
    }, [fingerprint, fitView, fullBleed]);

    const handleSaveVersion = useCallback(() => {
      if (!fingerprint || !topology) return;

      const fullZonesSnapshot: ZoneCustomizationMap = {};
      for (const zb of layout.zoneBounds) {
        fullZonesSnapshot[zb.id] = {
          x: zb.x,
          y: zb.y,
          width: zb.width,
          height: zb.height,
          ...(zb.colorHex ? { colorHex: zb.colorHex } : {}),
        };
      }

      const updated = saveNamedLayoutVersion(
        fingerprint,
        versionNameInput,
        layout.positions,
        fullZonesSnapshot
      );
      setSavedVersions(updated);
      setVersionNameInput('');
      const matched = updated.find(
        (v) => v.name.toLowerCase() === (versionNameInput.trim() || updated[0]?.name || '').toLowerCase()
      );
      if (matched) {
        setActiveVersionId(matched.id);
      }
    }, [fingerprint, layout.positions, layout.zoneBounds, topology, versionNameInput]);

    const handleLoadVersion = useCallback(
      (versionId: string) => {
        setActiveVersionId(versionId);
        if (!fingerprint || !versionId) return;
        const found = savedVersions.find((v) => v.id === versionId);
        if (!found) return;

        saveLayoutPositions(fingerprint, found.nodePositions);
        saveZoneCustomizations(fingerprint, found.zoneCustomizations);
        setSavedPositions(found.nodePositions);
        setZoneCustomizations(found.zoneCustomizations);

        setTimeout(() => {
          void fitView({ padding: fullBleed ? 0.03 : 0.06, duration: 250 });
        }, 60);
      },
      [fingerprint, fitView, fullBleed, savedVersions]
    );

    const handleDeleteVersion = useCallback(() => {
      if (!fingerprint || !activeVersionId) return;
      const updated = deleteSavedLayoutVersion(fingerprint, activeVersionId);
      setSavedVersions(updated);
      setActiveVersionId('');
    }, [activeVersionId, fingerprint]);

    const handleExportLayout = useCallback(() => {
      if (!fingerprint || !topology) return;

      const fullZonesSnapshot: ZoneCustomizationMap = {};
      for (const zb of layout.zoneBounds) {
        fullZonesSnapshot[zb.id] = {
          x: zb.x,
          y: zb.y,
          width: zb.width,
          height: zb.height,
          ...(zb.colorHex ? { colorHex: zb.colorHex } : {}),
        };
      }

      const bundle = buildTopologyLayoutExportBundle(
        fingerprint,
        layout.positions,
        fullZonesSnapshot
      );
      const json = JSON.stringify(bundle, null, 2);
      const blob = new Blob([json], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `topology-layout-${fingerprint}.json`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);

      setLayoutTransferBanner({
        tone: 'success',
        message: `Exported layout bundle (${bundle.savedVersions.length} saved version(s)) for topology ${fingerprint}.`,
      });
    }, [fingerprint, layout.positions, layout.zoneBounds, topology]);

    const handleImportLayoutFile = useCallback(
      async (ev: React.ChangeEvent<HTMLInputElement>) => {
        const file = ev.target.files?.[0];
        ev.target.value = '';
        if (!file || !topology || !fingerprint) {
          return;
        }

        try {
          const rawJson = await file.text();
          const knownNodeIds = new Set(topology.nodes.map((n) => n.id));
          const knownZoneIds = new Set(topology.zones.map((z) => z.id));

          const result = importTopologyLayoutBundle({
            rawJson,
            activeFingerprint: fingerprint,
            knownNodeIds,
            knownZoneIds,
          });

          if (!result.ok) {
            console.error('[TopologyMap] Layout import rejected:', result.error);
            setLayoutTransferBanner({ tone: 'error', message: result.error });
            return;
          }

          setSavedPositions(result.nodePositions);
          setZoneCustomizations(result.zoneCustomizations);
          setSavedVersions(result.savedVersions);
          setActiveVersionId(result.savedVersions[0]?.id ?? '');
          setLayoutTransferBanner({
            tone: 'success',
            message: `Imported layout into browser localStorage (${Object.keys(result.nodePositions).length} node(s), ${result.savedVersions.length} saved version(s)). Persisted across reloads.`,
          });

          setTimeout(() => {
            void fitView({ padding: fullBleed ? 0.03 : 0.06, duration: 250 });
          }, 60);
        } catch (err) {
          const msg = err instanceof Error ? err.message : String(err);
          console.error('[TopologyMap] Failed to read imported layout file:', err);
          setLayoutTransferBanner({
            tone: 'error',
            message: `Failed to read layout file: ${msg}`,
          });
        }
      },
      [fingerprint, fitView, fullBleed, topology]
    );

            const flowEdges: CanvasEdge[] = useMemo(
              () =>
                buildCanvasEdges({
                  topology,
                  positions: layout.positions,
                  selectedLinkId,
                  onSelectLink: (lnk) => {
                    setSelectedNodeId(null);
                    setSelectedZoneId(null);
                    setSelectedLinkId(lnk.id);
                  },
    onHoverLink: setHoveredLink,
      }),
  [topology, layout.positions, selectedLinkId]
  );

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
        {/* Dedicated Map Controls, Pointer Mode, Versions & Legend Header */}
        <div className="px-3.5 py-2 border-b border-noc-border bg-noc-surface/70 flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {/* Pointer Mode Toggle: Pan vs Box-Select Multi-Drag */}
            <div
              className="flex items-center border border-noc-border rounded-lg overflow-hidden bg-noc-panel"
              role="group"
              aria-label="Pointer Mode"
            >
              <button
                type="button"
                onClick={() => setPointerMode('pan')}
                className={`px-2.5 py-1 text-xs font-semibold flex items-center gap-1 transition-colors ${pointerMode === 'pan'
                  ? 'bg-blue-600 text-white'
                  : 'text-noc-secondary hover:text-noc-text hover:bg-noc-elevated'
                  }`}
                title="Pan Canvas Mode (drag to move viewport)"
              >
                <Hand className="w-3.5 h-3.5" />
                <span>Pan</span>
              </button>
              <button
                type="button"
                onClick={() => setPointerMode('select')}
                className={`px-2.5 py-1 text-xs font-semibold flex items-center gap-1 transition-colors ${pointerMode === 'select'
                  ? 'bg-blue-600 text-white'
                  : 'text-noc-secondary hover:text-noc-text hover:bg-noc-elevated'
                  }`}
                title="Select Mode (drag box to select & move multiple nodes together)"
              >
                <BoxSelect className="w-3.5 h-3.5" />
                <span>Select</span>
              </button>
            </div>

            <div className="w-px h-4 bg-noc-border mx-0.5" />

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
            <button
              type="button"
              onClick={handleResetLayout}
              className="px-2.5 py-1 rounded-lg hover:bg-noc-elevated text-xs font-medium text-noc-secondary hover:text-noc-text flex items-center gap-1 transition-colors border border-noc-border"
              title="Reset active map to auto-layout (keeps saved user versions)"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Layout</span>
            </button>

            <div className="w-px h-4 bg-noc-border mx-0.5" />

            {/* User Layout Versions: Save & Restore independently of Reset Layout */}
            <div className="flex items-center gap-1.5">
              <input
                type="text"
                value={versionNameInput}
                onChange={(ev) => setVersionNameInput(ev.target.value)}
                placeholder="Version name..."
                aria-label="Layout Version Name"
                className="w-28 rounded-lg px-2 py-1 text-xs bg-noc-input text-noc-text border border-noc-borderStrong"
              />
              <button
                type="button"
                onClick={handleSaveVersion}
                className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-1 transition-colors"
                title="Save current node positions and zone layout as a user version"
              >
                <Save className="w-3.5 h-3.5" />
                <span>Save</span>
              </button>

              {savedVersions.length > 0 && (
                <>
                  <select
                    aria-label="Saved Layout Versions"
                    value={activeVersionId}
                    onChange={(ev) => handleLoadVersion(ev.target.value)}
                    className="rounded-lg px-2 py-1 text-xs bg-noc-input text-noc-text border border-noc-borderStrong max-w-[160px]"
                  >
                    <option value="">Saved ({savedVersions.length})...</option>
                    {savedVersions.map((ver) => (
                      <option key={ver.id} value={ver.id}>
                        {ver.name}
                      </option>
                    ))}
                  </select>
                  {activeVersionId && (
                    <button
                      type="button"
                      onClick={handleDeleteVersion}
                      className="p-1.5 rounded-lg border border-noc-border text-noc-muted hover:text-red-400 hover:bg-noc-elevated transition-colors"
                      title="Delete selected layout version"
                      aria-label="Delete selected layout version"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </>
              )}
            </div>

            <div className="w-px h-4 bg-noc-border mx-0.5" />

            {/* Shareable JSON Export / Import (stored in browser localStorage, matched strictly by topology fingerprint) */}
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleExportLayout}
                className="px-2.5 py-1 rounded-lg border border-noc-border hover:bg-noc-elevated text-xs font-medium text-noc-secondary hover:text-noc-text flex items-center gap-1 transition-colors"
                title="Export current layout and saved versions to a JSON file for sharing"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Export</span>
              </button>
              <button
                type="button"
                onClick={() => importFileInputRef.current?.click()}
                className="px-2.5 py-1 rounded-lg border border-noc-border hover:bg-noc-elevated text-xs font-medium text-noc-secondary hover:text-noc-text flex items-center gap-1 transition-colors"
                title="Import layout JSON file exported from the same backend topology"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>Import</span>
              </button>
              <input
                ref={importFileInputRef}
                type="file"
                accept=".json,application/json"
                aria-label="Import Layout JSON File"
                onChange={(ev) => void handleImportLayoutFile(ev)}
                className="hidden"
              />
            </div>
          </div>

          <div className="hidden xl:flex flex-wrap items-center gap-3 text-[11px] text-noc-secondary">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-noc-online" />
              Online
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-noc-offline" />
              Offline
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full border border-dashed border-noc-warn bg-noc-warn/20" />
              Unconfigured
            </span>
            <span className="w-px h-3.5 bg-noc-border" />
            <span className="flex items-center gap-1.5">
              <span className="w-3.5 h-0.5 bg-noc-accent inline-block" />
              Default Flow
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3.5 h-0.5 bg-noc-steered inline-block" />
              Steered Flow
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3.5 h-0.5 bg-noc-offline inline-block" />
              Congested Link
            </span>
          </div>
        </div>

        {layoutTransferBanner && (
          <div
            role={layoutTransferBanner.tone === 'error' ? 'alert' : 'status'}
            className={`px-3.5 py-2 border-b text-xs flex items-center justify-between gap-3 ${layoutTransferBanner.tone === 'error'
                ? 'bg-red-500/10 border-red-500/40 text-red-400'
                : 'bg-emerald-500/10 border-emerald-500/40 text-emerald-400'
              }`}
          >
            <span className="font-medium">{layoutTransferBanner.message}</span>
            <button
              type="button"
              onClick={() => setLayoutTransferBanner(null)}
              aria-label="Dismiss layout notification"
              className="p-0.5 rounded hover:bg-noc-elevated/60"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        <div className={`relative w-full ${heightClass}`}>
          <ReactFlow
            nodes={flowNodes}
            edges={flowEdges}
            nodeTypes={NODE_TYPES}
            edgeTypes={EDGE_TYPES}
            onNodesChange={onNodesChange}
            onNodeDragStart={handleNodeDragStart}
            onNodeDrag={handleNodeDrag}
            onNodeDragStop={handleNodeDragStop}
            onSelectionDragStart={handleSelectionDragStart}
            onSelectionDrag={handleSelectionDrag}
            onSelectionDragStop={handleSelectionDragStop}
            panOnDrag={pointerMode === 'pan' ? true : [1, 2]}
            selectionOnDrag={pointerMode === 'select'}
            selectionMode={SelectionMode.Partial}
            multiSelectionKeyCode={['Shift', 'Control', 'Meta']}
            onNodeClick={(_ev, clicked) => {
              if (clicked.type === 'zoneGroup') {
                setSelectedNodeId(null);
                setSelectedLinkId(null);
                setSelectedZoneId(clicked.data.zone.id);
                return;
              }
              if (clicked.type !== 'device') return;
              setSelectedZoneId(null);
              setSelectedLinkId(null);
              setSelectedNodeId(clicked.id);
            }}
            onPaneClick={() => {
              setSelectedZoneId(null);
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
