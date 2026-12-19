'use client';

import React, { useEffect, useRef, useState, useMemo } from 'react';
import { TopologyLink, ActiveFlowPath } from '@/types/network';
import { Maximize2, Minimize2, AlertTriangle, ServerOff } from 'lucide-react';
import { TopologyCanvasProps, HoverInfo, Particle } from './topology/types';
import { computeDynamicLayout } from './topology/layoutEngine';
import { drawZones, drawLinks, drawParticles, drawNodes } from './topology/canvasRenderer';
import { NodeTooltip } from './topology/NodeTooltip';
import { TopologyLegend } from './topology/TopologyLegend';

export { computeDynamicLayout };

export const TopologyCanvas: React.FC<TopologyCanvasProps> = ({
  activePathId,
  topology,
  topologyError,
  thresholdRatio,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const particlesRef = useRef<Particle[]>([]);

  const [isFullscreen, setIsFullscreen] = useState(false);
  const [hoveredNode, setHoveredNode] = useState<HoverInfo | null>(null);

  const toggleFullscreen = () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      containerRef.current.requestFullscreen()
        .then(() => setIsFullscreen(true))
        .catch((err: unknown) => {
          console.error('[TopologyCanvas] Failed to enter fullscreen:', err);
        });
    } else {
      document.exitFullscreen()
        .then(() => setIsFullscreen(false))
        .catch((err: unknown) => {
          console.error('[TopologyCanvas] Failed to exit fullscreen:', err);
        });
    }
  };

  const isLightMode =
    typeof document !== 'undefined' &&
    (document.querySelector('main')?.classList.contains('light') ||
      document.body.classList.contains('light'));

  const { positionedNodes, renderedZones } = useMemo(() => {
    if (!topology || !topology.nodes || topology.nodes.length === 0) {
      return { positionedNodes: [], renderedZones: [] };
    }
    return computeDynamicLayout(topology.nodes, topology.zones, 1000, 600, Boolean(isLightMode));
  }, [topology, isLightMode]);

  const currentLinks: TopologyLink[] = useMemo(() => {
    return topology ? topology.links : [];
  }, [topology]);

  const activeFlowPaths: ActiveFlowPath[] = useMemo(() => {
    return topology && Array.isArray(topology.active_flow_paths) ? topology.active_flow_paths : [];
  }, [topology]);

  useEffect(() => {
    particlesRef.current = [];
    if (activeFlowPaths.length === 0 && currentLinks.every(l => l.current_traffic_mbps <= 0)) {
      return;
    }
    const count = 48;
    for (let i = 0; i < count; i++) {
      particlesRef.current.push({
        progress: (i % 12) / 12,
        speed: 0.004,
        size: 3.5,
        flowIndex: i % Math.max(1, activeFlowPaths.length),
      });
    }
  }, [activeFlowPaths.length, currentLinks]);

  useEffect(() => {
    if (!topology || positionedNodes.length === 0) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let animationFrameId: number;

    const render = () => {
      const dpr = window.devicePixelRatio || 1;
      const displayWidth = canvas.clientWidth;
      const displayHeight = canvas.clientHeight;

      if (canvas.width !== displayWidth * dpr || canvas.height !== displayHeight * dpr) {
        canvas.width = displayWidth * dpr;
        canvas.height = displayHeight * dpr;
      }

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, displayWidth, displayHeight);

      const w = displayWidth;
      const h = displayHeight;
      const light = Boolean(isLightMode);
      const textHaloColor = light ? 'rgba(255, 255, 255, 0.95)' : 'rgba(2, 6, 23, 0.95)';

      drawZones(ctx, renderedZones, w, h, textHaloColor, light);
      drawLinks(ctx, currentLinks, activeFlowPaths, positionedNodes, w, h, topology, light, thresholdRatio);
      drawParticles(ctx, particlesRef.current, currentLinks, activeFlowPaths, positionedNodes, w, h, thresholdRatio);
      drawNodes(ctx, positionedNodes, w, h, activePathId, activeFlowPaths, hoveredNode, textHaloColor, light);

      ctx.restore();
      animationFrameId = requestAnimationFrame(render);
    };

    render();
    return () => cancelAnimationFrame(animationFrameId);
  }, [
    topology,
    positionedNodes,
    renderedZones,
    currentLinks,
    activeFlowPaths,
    activePathId,
    hoveredNode,
    isLightMode,
    thresholdRatio,
  ]);

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    const w = rect.width;
    const h = rect.height;

    const hit = positionedNodes.find(node => {
      const nx = node.x * w;
      const ny = node.y * h;
      return Math.hypot(mouseX - nx, mouseY - ny) <= 16;
    });

    if (hit) {
      setHoveredNode({ node: hit, screenX: mouseX, screenY: mouseY });
    } else {
      setHoveredNode(null);
    }
  };

  // Structural counts via DPID presence (Principle XI.6: no device type/name heuristics)
  const switchCount = positionedNodes.filter(n => Boolean(n.dpid)).length;
  const endpointCount = positionedNodes.filter(n => !n.dpid).length;
  const unconfiguredCount =
    positionedNodes.filter(n => n.is_unconfigured).length +
    currentLinks.filter(l => l.is_unconfigured).length;

  return (
    <div
      ref={containerRef}
      className={`glass-panel p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col h-full relative transition-all ${
        isFullscreen ? 'fixed inset-0 z-50 bg-slate-100 dark:bg-slate-950 p-6' : ''
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex items-center gap-2">
          <span
            className={`w-2.5 h-2.5 rounded-full ${
              topology?.is_live_connected ? 'bg-emerald-500 animate-pulse' : 'bg-rose-500'
            }`}
          />
          <h2 className="text-sm font-bold text-slate-900 dark:text-gray-200">
            SDN Orchestrator Topology Canvas
          </h2>
          {topology ? (
            topology.is_live_connected ? (
              <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-emerald-100 text-emerald-900 border border-emerald-300 dark:bg-emerald-950/80 dark:text-emerald-300 dark:border-emerald-700/50">
                {switchCount} Switches • {endpointCount} Endpoints • OpenFlow 1.3
              </span>
            ) : (
              <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-amber-100 text-amber-900 border border-amber-300 dark:bg-amber-950/80 dark:text-amber-300 dark:border-amber-700/50">
                CONTROLLER OFFLINE • {switchCount} Switches • {endpointCount} Endpoints
              </span>
            )
          ) : (
            <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-rose-100 text-rose-900 border border-rose-300 dark:bg-rose-950/80 dark:text-rose-300 dark:border-rose-700/50">
              NO TOPOLOGY DATA
            </span>
          )}

          {unconfiguredCount > 0 && (
            <span className="flex items-center gap-1 px-2 py-0.5 text-[10px] font-bold rounded-full bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-950/80 dark:text-amber-300 dark:border-amber-700/50">
              <AlertTriangle className="w-3 h-3" />
              {unconfiguredCount} Unconfigured
            </span>
          )}
        </div>

        <button
          onClick={toggleFullscreen}
          className="p-1.5 text-slate-600 dark:text-gray-400 hover:text-slate-900 dark:hover:text-white bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-800 rounded-lg transition"
          title={isFullscreen ? 'Thu nhỏ' : 'Toàn màn hình'}
        >
          {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
        </button>
      </div>

      {topology?.warnings && topology.warnings.length > 0 && (
        <div className="mb-2 px-3.5 py-2 bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-800/70 rounded-lg text-xs text-amber-900 dark:text-amber-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0" />
          <span>{topology.warnings[0]}</span>
        </div>
      )}

      <div className="relative flex-1 min-h-[380px] w-full rounded-xl overflow-hidden bg-white dark:bg-slate-950/80 border border-slate-300 dark:border-slate-800/80">
        {!topology || positionedNodes.length === 0 ? (
          <div className="w-full h-full flex flex-col items-center justify-center p-6 text-center text-slate-500 dark:text-gray-400">
            <ServerOff className="w-10 h-10 text-rose-500 mb-3" />
            <p className="text-sm font-bold text-slate-800 dark:text-slate-200">
              {topologyError ? 'Không tải được dữ liệu Topology từ Backend' : 'Chưa có thiết bị nào được phát hiện'}
            </p>
            <p className="text-xs mt-1 max-w-md">
              {topologyError || 'SDN Controller chưa ghi nhận switch/host OpenFlow nào.'}
            </p>
          </div>
        ) : (
          <>
            <canvas
              ref={canvasRef}
              onMouseMove={handleMouseMove}
              onMouseLeave={() => setHoveredNode(null)}
              className="w-full h-full object-contain cursor-crosshair"
            />
            {hoveredNode && (
              <NodeTooltip
                hoveredNode={hoveredNode}
                containerWidth={containerRef.current?.clientWidth ?? 600}
              />
            )}
            <TopologyLegend />
          </>
        )}
      </div>
    </div>
  );
};
