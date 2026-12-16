'use client';

import React, { useEffect, useRef, useState, useMemo } from 'react';
import {
  TopologyData,
  TopologyLink,
  ActiveFlowPath,
  getDefaultTopology,
} from '@/lib/defaultTopology';
import { Maximize2, Minimize2, AlertTriangle } from 'lucide-react';

import {
  TopologyCanvasProps,
  HoverInfo,
  Particle,
} from './topology/types';
import { computeDynamicLayout } from './topology/layoutEngine';
import {
  drawZones,
  drawLinks,
  drawParticles,
  drawNodes,
} from './topology/canvasRenderer';
import { NodeTooltip } from './topology/NodeTooltip';
import { TopologyLegend } from './topology/TopologyLegend';

// Export lại computeDynamicLayout để đảm bảo tính tương thích ngược hoàn toàn
export { computeDynamicLayout };

export const TopologyCanvas: React.FC<TopologyCanvasProps> = ({
  activePath,
  primaryLoad,
  backupLoad,
  bandwidth,
  isSpikeActive = false,
  topology: propTopology,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const particlesRef = useRef<Particle[]>([]);

  // Local state lưu trữ dữ liệu đồ thị động
  const [internalTopology, setInternalTopology] = useState<TopologyData>(() =>
    getDefaultTopology(activePathId || activePath)
  );
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [hoveredNode, setHoveredNode] = useState<HoverInfo | null>(null);

  // Cập nhật topology từ props nếu component cha cung cấp
  useEffect(() => {
    if (propTopology && propTopology.nodes && propTopology.nodes.length > 0) {
      setInternalTopology(propTopology);
    }
  }, [propTopology]);

  // Polling dự phòng /api/network/topology mỗi 2000ms nếu props không được truyền
  useEffect(() => {
    if (propTopology) return;

    let isMounted = true;
    const fetchTopology = async () => {
      try {
        const res = await fetch('/api/network/topology', { cache: 'no-store' });
        if (res.ok && isMounted) {
          const data: TopologyData = await res.json();
          if (data && data.nodes && data.nodes.length > 0) {
            setInternalTopology(data);
          }
        }
      } catch (err) {
        // Giữ topology hiện tại trong state
      }
    };

    fetchTopology();
    const interval = setInterval(fetchTopology, 2000);
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, [propTopology]);

  // Toggle Fullscreen
  const toggleFullscreen = () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      containerRef.current.requestFullscreen().catch(() => { });
      setIsFullscreen(true);
    } else {
      document.exitFullscreen().catch(() => { });
      setIsFullscreen(false);
    }
  };

  // Phát hiện chế độ sáng/tối
  const isLightMode =
    typeof document !== 'undefined' &&
    (document.querySelector('main')?.classList.contains('light') ||
      document.body.classList.contains('light'));

  // ---------------------------------------------------------------------------
  // 1. TÍNH TOÁN BỐ CỤC ĐỘNG BẰNG AUTO-LAYOUT ENGINE
  // ---------------------------------------------------------------------------
  const { positionedNodes, renderedZones } = useMemo(() => {
    const rawNodes = internalTopology.nodes && internalTopology.nodes.length > 0
      ? internalTopology.nodes
      : getDefaultTopology(activePathId || activePath).nodes;

    const rawZones = internalTopology.zones && internalTopology.zones.length > 0
      ? internalTopology.zones
      : getDefaultTopology(activePathId || activePath).zones;

    return computeDynamicLayout(rawNodes, rawZones, 1000, 600, Boolean(isLightMode));
  }, [internalTopology, activePath, isLightMode]);

  const currentLinks: TopologyLink[] = useMemo(() => {
    return internalTopology.links && internalTopology.links.length > 0
      ? internalTopology.links
      : getDefaultTopology(activePathId || activePath).links;
  }, [internalTopology, activePathId, activePath]);

  const activeFlowPaths: ActiveFlowPath[] = useMemo(() => {
    if (Array.isArray(internalTopology.active_flow_paths)) {
      return internalTopology.active_flow_paths;
    }
    return [];
  }, [internalTopology.active_flow_paths]);

  // ---------------------------------------------------------------------------
  // 2. KHỞI TẠO CÁC HẠT LƯU LƯỢNG (FLOW PARTICLES)
  // ---------------------------------------------------------------------------
  useEffect(() => {
    particlesRef.current = [];
    if (activeFlowPaths.length === 0) return;
    const count = 48;

    for (let i = 0; i < count; i++) {
      particlesRef.current.push({
        progress: Math.random(),
        speed: 0.003 + Math.random() * 0.004,
        size: 3 + Math.random() * 2,
        flowIndex: i % Math.max(1, activeFlowPaths.length),
      });
    }
  }, [activeFlowPaths.length]);

  // ---------------------------------------------------------------------------
  // 3. CANVAS RENDER ANIMATION LOOP
  // ---------------------------------------------------------------------------
  useEffect(() => {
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

      // 1. Phân vùng mạng (Zones)
      drawZones(ctx, renderedZones, w, h, textHaloColor, light);

      // 2. Liên kết mạng & Băng thông (Links & Telemetry) - [Fix Bug 5]
      drawLinks(ctx, currentLinks, activeFlowPaths, positionedNodes, w, h, internalTopology, light);

      // 3. Hạt chuyển động dữ liệu (Particles)
      drawParticles(ctx, particlesRef.current, currentLinks, activeFlowPaths, positionedNodes, w, h);

      // 4. Thiết bị mạng & Nhãn (Nodes & Labels)
      drawNodes(ctx, positionedNodes, w, h, activePath, hoveredNode, isSpikeActive, textHaloColor, light);

      ctx.restore();
      animationFrameId = requestAnimationFrame(render);
    };

    render();

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, [
    positionedNodes,
    renderedZones,
    currentLinks,
    activeFlowPaths,
    activePath,
    activePathId,
    routingState,
    bandwidth,
    primaryLoad,
    backupLoad,
    isSpikeActive,
    hoveredNode,
    isLightMode,
    internalTopology,
  ]);

  // ---------------------------------------------------------------------------
  // 4. HIT TESTING KHI DI CHUỘT
  // ---------------------------------------------------------------------------
  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    const w = rect.width;
    const h = rect.height;

    // 1. Kiểm tra va chạm Node (Ưu tiên)
    const hit = positionedNodes.find(node => {
      const nx = node.x * w;
      const ny = node.y * h;
      const dist = Math.sqrt((mouseX - nx) ** 2 + (mouseY - ny) ** 2);
      return dist <= 16;
    });

    if (hit) {
      setHoveredNode({
        node: hit,
        screenX: mouseX,
        screenY: mouseY,
        screenX: mouseX,
        screenY: mouseY,
      });
      setHoveredLink(null);
      return;
    }

    setHoveredNode(null);

    // 2. Kiểm tra va chạm Link (Khoảng cách từ trỏ chuột tới đường thẳng nối 2 node)
    let closestLink: TopologyLink | null = null;
    let minDist = 12; // Ngưỡng nhạy 12px

    currentLinks.forEach(link => {
      const srcNode = positionedNodes.find(n => n.id === link.source);
      const dstNode = positionedNodes.find(n => n.id === link.target);
      if (!srcNode || !dstNode) return;

      const x1 = srcNode.x * w;
      const y1 = srcNode.y * h;
      const x2 = dstNode.x * w;
      const y2 = dstNode.y * h;

      const l2 = (x2 - x1) ** 2 + (y2 - y1) ** 2;
      let d = 999;
      if (l2 === 0) {
        d = Math.hypot(mouseX - x1, mouseY - y1);
      } else {
        let t = ((mouseX - x1) * (x2 - x1) + (mouseY - y1) * (y2 - y1)) / l2;
        t = Math.max(0, Math.min(1, t));
        d = Math.hypot(mouseX - (x1 + t * (x2 - x1)), mouseY - (y1 + t * (y2 - y1)));
      }

      if (d < minDist) {
        minDist = d;
        closestLink = link;
      }
    });

    if (closestLink) {
      setHoveredLink({
        link: closestLink,
        screenX: mouseX,
        screenY: mouseY,
      });
    } else {
      setHoveredLink(null);
    }
  };

  const switchCount = positionedNodes.filter(n => n.type !== 'host' && n.type !== 'server' && n.type !== 'cloud').length;
  const hostCount = positionedNodes.filter(n => n.type === 'host' || n.type === 'server' || n.type === 'cloud').length;
  const unconfiguredNodeCount = positionedNodes.filter(n => n.is_unconfigured).length;
  const unconfiguredLinkCount = currentLinks.filter(l => (l as any).is_unconfigured).length;
  const unconfiguredCount = unconfiguredNodeCount + unconfiguredLinkCount;

  return (
    <div
      ref={containerRef}
      className={`glass-panel p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col h-full relative transition-all ${isFullscreen ? 'fixed inset-0 z-50 bg-slate-100 dark:bg-slate-950 p-6' : ''
        }`}
    >
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex items-center gap-2">
          <span
            className={`w-2.5 h-2.5 rounded-full ${internalTopology.is_live_connected
                ? 'bg-emerald-500 animate-pulse'
                : 'bg-blue-600 dark:bg-blue-500 animate-pulse'
              }`}
          />
          <h2 className="text-sm font-bold text-slate-900 dark:text-gray-200">
            PBL4 SDN Orchestrator Topology Canvas
          </h2>
          {internalTopology.is_live_connected && !internalTopology.is_fallback ? (
            <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-emerald-100 text-emerald-900 border border-emerald-300 dark:bg-emerald-950/80 dark:text-emerald-300 dark:border-emerald-700/50">
              {switchCount} Switches • {hostCount} Endpoints • OpenFlow 1.3
            </span>
          ) : (
            <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-rose-100 text-rose-900 border border-rose-300 dark:bg-rose-950/80 dark:text-rose-300 dark:border-rose-700/50 animate-pulse">
              {switchCount} Switches • {hostCount} Endpoints • CHẾ ĐỘ NGOẠI TUYẾN DỰ PHÒNG (RYU OFFLINE)
            </span>
          )}

          {unconfiguredCount > 0 && (
            <span className="flex items-center gap-1 px-2 py-0.5 text-[10px] font-bold rounded-full bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-950/80 dark:text-amber-300 dark:border-amber-700/50 animate-bounce">
              <AlertTriangle className="w-3 h-3 text-amber-600 dark:text-amber-400" />
              {unconfiguredNodeCount > 0 ? `${unconfiguredNodeCount} Node` : ''}
              {unconfiguredNodeCount > 0 && unconfiguredLinkCount > 0 ? ' • ' : ''}
              {unconfiguredLinkCount > 0 ? `${unconfiguredLinkCount} Link Fallback` : (unconfiguredNodeCount > 0 ? ' Chưa cấu hình' : '')}
            </span>
          )}
        </div>

        {/* Fullscreen Controls */}
        <div className="flex items-center gap-2">
          <button
            onClick={toggleFullscreen}
            className="p-1.5 text-slate-600 dark:text-gray-400 hover:text-slate-900 dark:hover:text-white bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-800 rounded-lg transition"
            title={isFullscreen ? 'Thu nhỏ' : 'Toàn màn hình'}
          >
            {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Warnings & Offline Fallback Banner */}
      {(!internalTopology.is_live_connected || internalTopology.is_fallback || (internalTopology.warnings && internalTopology.warnings.length > 0)) && (
        <div className="mb-2 px-3.5 py-2 bg-rose-50 dark:bg-rose-950/50 border border-rose-300 dark:border-rose-800/70 rounded-lg text-xs text-rose-900 dark:text-rose-200 flex items-center justify-between shadow-sm">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0 animate-pulse" />
            <span className="font-medium">
              {internalTopology.warnings && internalTopology.warnings.length > 0
                ? internalTopology.warnings[0]
                : 'CẢNH BÁO NGOẠI TUYẾN: Đang hiển thị Topology tĩnh dự phòng (topo_v1). Chưa kết nối Ryu Controller / Mininet để quét LLDP/ARP.'}
            </span>
          </div>
          <span className="text-[10px] uppercase font-extrabold text-rose-800 dark:text-rose-200 px-2 py-0.5 rounded bg-rose-200 dark:bg-rose-900/60 border border-rose-300 dark:border-rose-700 shrink-0">
            OFFLINE FALLBACK
          </span>
        </div>
      )}

      {/* Canvas Container */}
      <div className="relative flex-1 min-h-[380px] w-full rounded-xl overflow-hidden bg-white dark:bg-slate-950/80 border border-slate-300 dark:border-slate-800/80 transition-colors shadow-inner">
        {/* Visual Watermark Overlay when in Offline Fallback */}
        {(!internalTopology.is_live_connected || internalTopology.is_fallback) && (
          <div className="absolute top-3 right-3 z-10 pointer-events-none px-2.5 py-1 rounded-md bg-rose-950/85 border border-rose-500/70 text-rose-200 text-[10px] font-bold flex items-center gap-1.5 shadow-md backdrop-blur-sm">
            <AlertTriangle className="w-3.5 h-3.5 text-rose-400 animate-pulse" />
            <span>TOPOLOGY TĨNH NGOẠI TUYẾN • CHƯA XÁC THỰC QUA OPENFLOW</span>
          </div>
        )}
        <canvas
          ref={canvasRef}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => {
            setHoveredNode(null);
            setHoveredLink(null);
          }}
          className="w-full h-full object-contain cursor-crosshair"
        />

        {/* Live Node Hover Tooltip Card */}
        {hoveredNode && (
          <NodeTooltip
            hoveredNode={hoveredNode}
            containerWidth={containerRef.current?.clientWidth || 600}
          />
        )}

        {/* Topology Link Encoding Legend */}
        <TopologyLegend />
      </div>
    </div>
  );
};
