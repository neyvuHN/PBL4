'use client';

import React, { useEffect, useRef, useState, useMemo, useCallback } from 'react';
import { RoutingPath, ActivePolicy, PolicyMode } from '@/lib/simulator';
import {
  TopologyData,
  TopologyNode,
  TopologyLink,
  TopologyZone,
  ActiveFlowPath,
  getDefaultTopology,
} from '@/lib/defaultTopology';
import { Maximize2, Minimize2, Layers, Zap, AlertTriangle, ShieldCheck, RefreshCw } from 'lucide-react';

interface TopologyCanvasProps {
  activePath?: RoutingPath | string;
  activePathId?: string;
  routingState?: string;
  activePolicy: ActivePolicy;
  primaryLoad?: number;
  backupLoad?: number;
  bandwidth: number;
  predictedBandwidth?: number;
  isSpikeActive?: boolean;
  mode?: PolicyMode;
  topology?: TopologyData | null;
}

interface PositionedNode extends TopologyNode {
  x: number; // 0..1 relative canvas width
  y: number; // 0..1 relative canvas height
}

interface RenderedZone {
  id: string;
  name: string;
  rect: [number, number, number, number]; // [xMin, yMin, width, height] in 0..1
  color: string;
  stroke: string;
  titleColor: string;
}

interface Particle {
  progress: number;
  speed: number;
  size: number;
  flowIndex: number;
}

interface HoverInfo {
  node: PositionedNode;
  screenX: number;
  screenY: number;
}

interface LinkHoverInfo {
  link: TopologyLink;
  screenX: number;
  screenY: number;
}

/**
 * Thuật toán tính toán bố cục tự động theo phân vùng (Zone-Constrained Auto-Layout Engine)
 * Thay thế hoàn toàn các mảng tĩnh cố định, tự động định vị và phân bổ các node theo:
 * 1. Gom nhóm theo Zone.
 * 2. Xác định khung dải (Bounding Rect) cho từng Zone dựa trên thứ tự logic (order).
 * 3. Chia các sub-column cho Host (trái), Switch/Core (giữa), Server/DC (phải).
 * 4. Rải đều hàng dọc: Delta Y = ZoneHeight / (N + 1), node i có Y = Ymin + i * Delta Y.
 * 5. Xếp thiết bị UNASSIGNED (chưa cấu hình) vào vùng đệm riêng biệt với viền cảnh báo.
 */
export function computeDynamicLayout(
  nodes: TopologyNode[],
  zones: TopologyZone[],
  displayWidth: number,
  displayHeight: number,
  isLightMode: boolean
): { positionedNodes: PositionedNode[]; renderedZones: RenderedZone[] } {
  const positionedNodes: PositionedNode[] = [];
  const renderedZones: RenderedZone[] = [];

  // Nhóm các node theo Zone
  const nodesByZone: Record<string, TopologyNode[]> = {};
  nodes.forEach(node => {
    const zoneKey = node.zone || 'UNASSIGNED';
    if (!nodesByZone[zoneKey]) {
      nodesByZone[zoneKey] = [];
    }
    nodesByZone[zoneKey].push(node);
  });

  const hasUnassigned = Boolean(nodesByZone['UNASSIGNED'] && nodesByZone['UNASSIGNED'].length > 0);

  // Nhận diện cấu trúc phân vùng chuẩn PBL4 Enterprise Network
  const isStandardEnterpriseTopo =
    Boolean(nodesByZone['DMZ'] || nodesByZone['REMOTE_A'] || nodesByZone['WAN'] || nodesByZone['DATA_CENTER']);

  if (isStandardEnterpriseTopo) {
    // -------------------------------------------------------------------------
    // BỐ CỤC CHUẨN PBL4 ENTERPRISE: DMZ, REMOTE_A, REMOTE_B, WAN, MAIN_OFFICE, DC
    // -------------------------------------------------------------------------

    // 1. DMZ / Internet Edge (order 1)
    if (nodesByZone['DMZ']) {
      const dmzNodes = nodesByZone['DMZ'];
      const rect: [number, number, number, number] = [0.015, 0.02, 0.49, 0.22];
      renderedZones.push({
        id: 'DMZ',
        name: 'DMZ / INTERNET EDGE',
        rect,
        color: isLightMode ? 'rgba(59, 130, 246, 0.04)' : 'rgba(59, 130, 246, 0.05)',
        stroke: isLightMode ? 'rgba(37, 99, 235, 0.45)' : 'rgba(59, 130, 246, 0.2)',
        titleColor: isLightMode ? '#1d4ed8' : '#60a5fa',
      });

      const hosts = dmzNodes.filter(n => n.type === 'host' || n.type === 'cloud');
      const switches = dmzNodes.filter(n => n.type !== 'host' && n.type !== 'cloud');

      // Sort hosts: ext_usr first, ext_traf second, h_cloud third
      const dmzHostOrder: Record<string, number> = { ext_usr: 1, ext_traf: 2, h_cloud: 3 };
      hosts.sort((a, b) => (dmzHostOrder[a.id] || 99) - (dmzHostOrder[b.id] || 99));
      hosts.forEach((h, i) => {
        const deltaY = rect[3] / (hosts.length + 1);
        positionedNodes.push({
          ...h,
          x: 0.07,
          y: rect[1] + (i + 1) * deltaY,
        });
      });

      // Pipeline thiết bị mạng DMZ: s1 (ISP) -> s2 (Router) -> s3 (Firewall) -> s4 (OVS Edge) -> s5 (Load Balancer)
      const dmzOrder: Record<string, number> = {
        s1: 1, '1': 1,
        s2: 2, '2': 2,
        s3: 3, '3': 3,
        s4: 4, '4': 4,
        s5: 5, '5': 5,
      };
      switches.sort((a, b) => {
        const orderA = dmzOrder[a.id.toLowerCase()] || (a as any).tier || 99;
        const orderB = dmzOrder[b.id.toLowerCase()] || (b as any).tier || 99;
        return orderA - orderB;
      });

      switches.forEach((sw, i) => {
        const step = switches.length > 1 ? (0.42 - 0.14) / (switches.length - 1) : 0;
        positionedNodes.push({
          ...sw,
          x: switches.length > 1 ? 0.14 + i * step : 0.28,
          y: 0.125,
        });
      });
    }

    // 2. REMOTE SITE A (order 2)
    if (nodesByZone['REMOTE_A']) {
      const siteANodes = nodesByZone['REMOTE_A'];
      const rect: [number, number, number, number] = [0.015, 0.26, 0.265, 0.31];
      renderedZones.push({
        id: 'REMOTE_A',
        name: 'REMOTE SITE A',
        rect,
        color: isLightMode ? 'rgba(16, 185, 129, 0.04)' : 'rgba(16, 185, 129, 0.04)',
        stroke: isLightMode ? 'rgba(5, 150, 105, 0.45)' : 'rgba(16, 185, 129, 0.2)',
        titleColor: isLightMode ? '#047857' : '#34d399',
      });

      const hosts = siteANodes.filter(n => n.type === 'host');
      const switches = siteANodes.filter(n => n.type !== 'host');

      // Sort hosts: h_a1, h_a2, h_traf_a
      const hostOrder: Record<string, number> = { h_a1: 1, h_a2: 2, h_traf_a: 3 };
      hosts.sort((a, b) => (hostOrder[a.id] || 99) - (hostOrder[b.id] || 99));
      hosts.forEach((h, i) => {
        const deltaY = rect[3] / (hosts.length + 1);
        positionedNodes.push({
          ...h,
          x: 0.07,
          y: rect[1] + (i + 1) * deltaY,
        });
      });

      // Switches: s11 (Access) -> s12 (Edge)
      switches.sort((a, b) => {
        const rank = (id: string) => (id.includes('11') || id.includes('acc') ? 1 : 2);
        return rank(a.id) - rank(b.id);
      });
      switches.forEach((sw, i) => {
        const xPos = switches.length > 1 ? (i === 0 ? 0.14 : 0.21) : 0.18;
        positionedNodes.push({
          ...sw,
          x: xPos,
          y: 0.41,
        });
      });
    }

    // 3. REMOTE SITE B (order 2)
    if (nodesByZone['REMOTE_B']) {
      const siteBNodes = nodesByZone['REMOTE_B'];
      const rect: [number, number, number, number] = [0.015, 0.59, 0.265, 0.32];
      renderedZones.push({
        id: 'REMOTE_B',
        name: 'REMOTE SITE B',
        rect,
        color: isLightMode ? 'rgba(168, 85, 247, 0.04)' : 'rgba(168, 85, 247, 0.04)',
        stroke: isLightMode ? 'rgba(124, 58, 237, 0.45)' : 'rgba(168, 85, 247, 0.2)',
        titleColor: isLightMode ? '#6d28d9' : '#c084fc',
      });

      const hosts = siteBNodes.filter(n => n.type === 'host');
      const switches = siteBNodes.filter(n => n.type !== 'host');

      // Sort hosts: h_b1, h_b2, h_traf_b
      const hostOrder: Record<string, number> = { h_b1: 1, h_b2: 2, h_traf_b: 3 };
      hosts.sort((a, b) => (hostOrder[a.id] || 99) - (hostOrder[b.id] || 99));
      hosts.forEach((h, i) => {
        const deltaY = rect[3] / (hosts.length + 1);
        positionedNodes.push({
          ...h,
          x: 0.07,
          y: rect[1] + (i + 1) * deltaY,
        });
      });

      // Switches: s13 (Access) -> s14 (Edge)
      switches.sort((a, b) => {
        const rank = (id: string) => (id.includes('13') || id.includes('acc') ? 1 : 2);
        return rank(a.id) - rank(b.id);
      });
      switches.forEach((sw, i) => {
        const xPos = switches.length > 1 ? (i === 0 ? 0.14 : 0.21) : 0.18;
        positionedNodes.push({
          ...sw,
          x: xPos,
          y: 0.73,
        });
      });
    }

    // 4. SDN MULTIPATH WAN (order 3)
    if (nodesByZone['WAN']) {
      const wanNodes = nodesByZone['WAN'];
      const rect: [number, number, number, number] = [0.30, 0.26, 0.21, 0.65];
      renderedZones.push({
        id: 'WAN',
        name: 'SDN MULTIPATH WAN',
        rect,
        color: isLightMode ? 'rgba(245, 158, 11, 0.05)' : 'rgba(245, 158, 11, 0.05)',
        stroke: isLightMode ? 'rgba(217, 119, 6, 0.45)' : 'rgba(245, 158, 11, 0.25)',
        titleColor: isLightMode ? '#b45309' : '#fbbf24',
      });

      // Sort: s15 (WAN1 Path A) -> s16 (WAN2 Path B) -> s17 (WAN3 Backup)
      wanNodes.sort((a, b) => {
        const rank = (id: string) => (id.includes('15') ? 1 : id.includes('16') ? 2 : 3);
        return rank(a.id) - rank(b.id);
      });

      wanNodes.forEach((wan, i) => {
        const deltaY = rect[3] / (wanNodes.length + 1);
        positionedNodes.push({
          ...wan,
          x: 0.405,
          y: rect[1] + (i + 1) * deltaY,
        });
      });
    }

    // 5. MAIN SITE CORE & OFFICE (order 4)
    if (nodesByZone['MAIN_OFFICE']) {
      const officeNodes = nodesByZone['MAIN_OFFICE'];
      const rect: [number, number, number, number] = [0.535, 0.02, 0.205, hasUnassigned ? 0.82 : 0.89];
      renderedZones.push({
        id: 'MAIN_OFFICE',
        name: 'MAIN OFFICE LAN',
        rect,
        color: isLightMode ? 'rgba(99, 102, 241, 0.04)' : 'rgba(99, 102, 241, 0.04)',
        stroke: isLightMode ? 'rgba(79, 70, 229, 0.45)' : 'rgba(99, 102, 241, 0.2)',
        titleColor: isLightMode ? '#4338ca' : '#818cf8',
      });

      const hosts = officeNodes.filter(n => n.type === 'host');
      const accessSwitches = officeNodes.filter(n => n.type === 'switch');
      const coreSwitches = officeNodes.filter(n => n.type === 'core');

      // LAN Hosts: h_hr, h_sales, h_it
      const hostOrder: Record<string, number> = { h_hr: 1, h_sales: 2, h_it: 3 };
      hosts.sort((a, b) => (hostOrder[a.id] || 99) - (hostOrder[b.id] || 99));
      hosts.forEach((h, i) => {
        positionedNodes.push({
          ...h,
          x: 0.585,
          y: 0.08 + i * 0.08,
        });
      });

      // Office Access Switch s6
      accessSwitches.forEach((sw, i) => {
        positionedNodes.push({
          ...sw,
          x: 0.67,
          y: 0.16 + i * 0.12,
        });
      });

      // Core SDN Switches: s7 at top (0.45), s8 at bottom (0.70)
      coreSwitches.sort((a, b) => {
        const rank = (id: string) => (id.includes('7') ? 1 : 2);
        return rank(a.id) - rank(b.id);
      });
      coreSwitches.forEach((core, i) => {
        positionedNodes.push({
          ...core,
          x: 0.63,
          y: i === 0 ? 0.45 : 0.70,
        });
      });
    }

    // 6. MAIN DATA CENTER (order 5)
    if (nodesByZone['DATA_CENTER']) {
      const dcNodes = nodesByZone['DATA_CENTER'];
      const rect: [number, number, number, number] = [0.755, 0.02, 0.23, hasUnassigned ? 0.82 : 0.89];
      renderedZones.push({
        id: 'DATA_CENTER',
        name: 'DATA CENTER',
        rect,
        color: isLightMode ? 'rgba(14, 165, 233, 0.05)' : 'rgba(14, 165, 233, 0.05)',
        stroke: isLightMode ? 'rgba(3, 105, 161, 0.45)' : 'rgba(14, 165, 233, 0.25)',
        titleColor: isLightMode ? '#0369a1' : '#38bdf8',
      });

      const dcSwitches = dcNodes.filter(n => n.type === 'core' || n.type === 'switch');
      const servers = dcNodes.filter(n => n.type === 'server' || n.type === 'host');

      // Sort switches: s9 (Public) at 0.35, s10 (Internal) at 0.65
      dcSwitches.sort((a, b) => {
        const rank = (id: string) => (id.includes('9') ? 1 : 2);
        return rank(a.id) - rank(b.id);
      });
      dcSwitches.forEach((sw, i) => {
        positionedNodes.push({
          ...sw,
          x: 0.805,
          y: i === 0 ? 0.35 : 0.65,
        });
      });

      // Servers: Public (web1, web2, app) clustered near s9, Internal (db, erp, fileser) near s10
      const publicServers = servers.filter(s => s.id.includes('web') || s.id.includes('app'));
      const internalServers = servers.filter(s => !s.id.includes('web') && !s.id.includes('app'));

      const pubOrder: Record<string, number> = { h_web1: 1, h_web2: 2, h_app: 3 };
      publicServers.sort((a, b) => (pubOrder[a.id] || 99) - (pubOrder[b.id] || 99));
      publicServers.forEach((srv, i) => {
        positionedNodes.push({
          ...srv,
          x: 0.88,
          y: 0.20 + i * 0.10,
        });
      });

      const intOrder: Record<string, number> = { h_db: 1, h_erp: 2, h_fileser: 3 };
      internalServers.sort((a, b) => (intOrder[a.id] || 99) - (intOrder[b.id] || 99));
      internalServers.forEach((srv, i) => {
        positionedNodes.push({
          ...srv,
          x: 0.88,
          y: 0.58 + i * 0.10,
        });
      });
    }

    // 7. UNASSIGNED / ZERO-CONFIG FALLBACK ZONE (order 6)
    if (hasUnassigned) {
      const unassignedNodes = nodesByZone['UNASSIGNED'];
      const rect: [number, number, number, number] = [0.30, 0.85, 0.44, 0.13];
      renderedZones.push({
        id: 'UNASSIGNED',
        name: '⚠️ DISCOVERED / UNASSIGNED DEVICES',
        rect,
        color: isLightMode ? 'rgba(245, 158, 11, 0.06)' : 'rgba(245, 158, 11, 0.08)',
        stroke: isLightMode ? 'rgba(217, 119, 6, 0.6)' : 'rgba(245, 158, 11, 0.4)',
        titleColor: isLightMode ? '#b45309' : '#f59e0b',
      });

      unassignedNodes.forEach((n, i) => {
        const deltaX = rect[2] / (unassignedNodes.length + 1);
        positionedNodes.push({
          ...n,
          x: rect[0] + (i + 1) * deltaX,
          y: rect[1] + rect[3] * 0.58,
        });
      });
    }
  } else {
    // -------------------------------------------------------------------------
    // BỐ CỤC ĐỘNG TỔNG QUÁT (GENERIC MULTI-COLUMN AUTO-LAYOUT ENGINE)
    // Áp dụng cho các topo tùy biến bất kỳ (vd: topo_simple 4 switches)
    // -------------------------------------------------------------------------
    const activeZoneKeys = Object.keys(nodesByZone);
    const sortedZones = activeZoneKeys
      .map(k => {
        const found = zones.find(z => z.id === k);
        return found || { id: k, name: k, order: 99, color: 'gray' };
      })
      .sort((a, b) => a.order - b.order);

    const totalCols = Math.max(1, sortedZones.length);
    const colWidth = 0.96 / totalCols;

    sortedZones.forEach((z, colIdx) => {
      const zNodes = nodesByZone[z.id] || [];
      const zx = 0.02 + colIdx * colWidth;
      const zw = colWidth * 0.94;
      const zy = 0.04;
      const zh = 0.90;

      renderedZones.push({
        id: z.id,
        name: z.name.toUpperCase(),
        rect: [zx, zy, zw, zh],
        color: isLightMode ? 'rgba(59, 130, 246, 0.04)' : 'rgba(59, 130, 246, 0.05)',
        stroke: isLightMode ? 'rgba(37, 99, 235, 0.45)' : 'rgba(59, 130, 246, 0.2)',
        titleColor: isLightMode ? '#1d4ed8' : '#60a5fa',
      });

      // Nếu trong zone có > 6 node, chia thành 2 sub-column theo Section 8 của Plan
      const subCols = zNodes.length > 6 ? 2 : 1;
      zNodes.forEach((n, idx) => {
        const subColIdx = idx % subCols;
        const rowIdx = Math.floor(idx / subCols);
        const rowsInSubCol = Math.ceil(zNodes.length / subCols);
        const deltaY = zh / (rowsInSubCol + 1);

        const subColWidth = zw / subCols;
        const nodeX = zx + subColIdx * subColWidth + subColWidth * 0.5;
        const nodeY = zy + (rowIdx + 1) * deltaY;

        positionedNodes.push({
          ...n,
          x: nodeX,
          y: nodeY,
        });
      });
    });
  }

  return { positionedNodes, renderedZones };
}

export const TopologyCanvas: React.FC<TopologyCanvasProps> = ({
  activePath = 'PRIMARY',
  activePathId,
  routingState,
  activePolicy,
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
  const [hoveredLink, setHoveredLink] = useState<LinkHoverInfo | null>(null);
  const [viewMode, setViewMode] = useState<'DYNAMIC' | 'SIMPLIFIED'>('DYNAMIC');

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
        // Sử dụng default topology đã có trong state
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
      containerRef.current.requestFullscreen().catch(() => {});
      setIsFullscreen(true);
    } else {
      document.exitFullscreen().catch(() => {});
      setIsFullscreen(false);
    }
  };

  // Phát hiện chế độ sáng/tối
  const isLightMode =
    typeof document !== 'undefined' &&
    (document.querySelector('main')?.classList.contains('light') ||
      document.body.classList.contains('light'));

  // ---------------------------------------------------------------------------
  // TÍNH TOÁN BỐ CỤC ĐỘNG BẰNG AUTO-LAYOUT ENGINE
  // ---------------------------------------------------------------------------
  const { positionedNodes, renderedZones } = useMemo(() => {
    const rawNodes = internalTopology.nodes && internalTopology.nodes.length > 0
      ? internalTopology.nodes
      : getDefaultTopology(activePathId || activePath).nodes;

    const rawZones = internalTopology.zones && internalTopology.zones.length > 0
      ? internalTopology.zones
      : getDefaultTopology(activePathId || activePath).zones;

    return computeDynamicLayout(rawNodes, rawZones, 1000, 600, isLightMode);
  }, [internalTopology, activePathId, activePath, isLightMode]);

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
  // KHỞI TẠO CÁC HẠT LƯU LƯỢNG (FLOW PARTICLES)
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
  // CANVAS RENDER ANIMATION LOOP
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

      // Tra cứu tọa độ pixel của một node (hỗ trợ cả s14, 14, DPID hex)
      const getNodePos = (id: string) => {
        const cleanId = String(id).toLowerCase().trim();
        const n = positionedNodes.find(item => {
          const itemId = item.id.toLowerCase().trim();
          if (itemId === cleanId) return true;
          if (cleanId.startsWith('s') && itemId === cleanId.substring(1)) return true;
          if (itemId.startsWith('s') && cleanId === itemId.substring(1)) return true;
          if (item.dpid) {
            const dClean = item.dpid.toLowerCase().trim();
            if (dClean === cleanId) return true;
            // Parse DPID dạng Hex sang số nguyên thập phân (tránh nhầm lẫn 0x10=16 với s10)
            const dpidInt = parseInt(dClean, 16);
            if (!isNaN(dpidInt)) {
              if (cleanId === String(dpidInt) || cleanId === `s${dpidInt}`) return true;
            }
          }
          return false;
        });
        if (!n) return { x: 0, y: 0 };
        return { x: n.x * w, y: n.y * h };
      };

      const textHaloColor = isLightMode ? 'rgba(255, 255, 255, 0.95)' : 'rgba(2, 6, 23, 0.95)';

      const drawTextWithHalo = (
        text: string,
        x: number,
        y: number,
        color: string,
        align: CanvasTextAlign = 'left',
        font = 'bold 9.5px sans-serif'
      ) => {
        ctx.font = font;
        ctx.textAlign = align;
        ctx.lineWidth = 3;
        ctx.strokeStyle = textHaloColor;
        ctx.lineJoin = 'round';
        ctx.strokeText(text, x, y);
        ctx.fillStyle = color;
        ctx.fillText(text, x, y);
      };

      // -----------------------------------------------------------------------
      // 1. VẼ CÁC VÙNG PHÂN KHU (ZONE BOUNDING BOXES)
      // -----------------------------------------------------------------------
      renderedZones.forEach(z => {
        const zx = z.rect[0] * w;
        const zy = z.rect[1] * h;
        const zw = z.rect[2] * w;
        const zh = z.rect[3] * h;

        ctx.fillStyle = z.color;
        ctx.strokeStyle = z.stroke;
        ctx.lineWidth = isLightMode ? 1.5 : 1;
        ctx.beginPath();
        ctx.roundRect(zx, zy, zw, zh, 8);
        ctx.fill();
        ctx.stroke();

        // Tiêu đề vùng
        drawTextWithHalo(z.name, zx + 8, zy + 14, z.titleColor, 'left', 'bold 10px sans-serif');
      });

      // -----------------------------------------------------------------------
      // -----------------------------------------------------------------------
      // 2. VẼ CÁC LIÊN KẾT ĐỒ THỊ THEO CHUẨN TOPOLOGY LINK ENCODING
      // Base appearance = observed link state; overlays = prediction & flow
      // -----------------------------------------------------------------------
      currentLinks.forEach(link => {
        const p1 = getNodePos(link.source);
        const p2 = getNodePos(link.target);

        // Bỏ qua nếu node không tồn tại trong tập vị trí
        if (p1.x === 0 && p1.y === 0 && p2.x === 0 && p2.y === 0) return;

        // Bóc tách dung lượng danh định (Capacity) sang số Mbps
        let capMbps = 100.0;
        if (link.capacity) {
          const capStr = link.capacity.toUpperCase();
          if (capStr.includes('G')) {
            capMbps = (parseFloat(capStr) || 1.0) * 1000.0;
          } else if (capStr.includes('M')) {
            capMbps = parseFloat(capStr) || 100.0;
          }
        }

        const traffic = typeof link.current_traffic_mbps === 'number' ? link.current_traffic_mbps : 0;
        const utilization = capMbps > 0 ? traffic / capMbps : 0;
        const isDown = link.status === 'down' || (link as any).is_down === true;
        const isStale = (link as any).is_stale === true || (internalTopology.is_stale && traffic === 0);
        const isCongested = link.is_congested || utilization >= 0.85;

        // Xác định kiểu hiển thị Base Link Encoding theo 6 trạng thái quan sát
        let strokeColor = isLightMode ? '#94a3b8' : '#64748b'; // Mặc định IDLE: Xám
        let lineWidth = 1.5;
        let lineDash: number[] = [];
        let isGlow = false;
        let glowColor = '';
        const hasPredictedRisk = Boolean((link as any).predicted_risk);
        const isUnconfigured = (link as any).is_unconfigured === true || link.discovery_status === 'FALLBACK_DEFAULT';

        if (isDown) {
          // DOWN: Confirmed physical/logical link failure
          strokeColor = '#ef4444';
          lineWidth = 2.5;
          lineDash = [6, 4];
        } else if (isUnconfigured) {
          // UNCONFIGURED / FALLBACK LINK: Viền cam nét đứt cảnh báo
          strokeColor = '#f59e0b';
          lineWidth = 2.0;
          lineDash = [5, 4];
          isGlow = true;
          glowColor = '#f59e0b';
        } else if (isStale) {
          // UNKNOWN / STALE: No valid fresh telemetry
          strokeColor = isLightMode ? '#94a3b8' : '#475569';
          lineWidth = 1.5;
          lineDash = [2, 3];
        } else if (isCongested) {
          // CRITICAL LOAD: UP • critical threshold exceeded (>= 85%)
          strokeColor = '#ef4444';
          lineWidth = 3.5;
          isGlow = true;
          glowColor = '#ef4444';
        } else if (utilization >= 0.70) {
          // HIGH LOAD: UP • warning threshold exceeded (70% - 85%)
          strokeColor = '#f59e0b';
          lineWidth = 3.0;
          isGlow = true;
          glowColor = '#f59e0b';
        } else if (traffic > 0.1 || utilization > 0.01) {
          // NORMAL: UP • utilization below warning (< 70%)
          strokeColor = '#3b82f6';
          lineWidth = 2.5;
          isGlow = true;
          glowColor = '#3b82f6';
        } else {
          // IDLE: UP • negligible measured traffic (lưu lượng gần 0)
          strokeColor = isLightMode ? 'rgba(148, 163, 184, 0.75)' : 'rgba(100, 116, 139, 0.45)';
          lineWidth = 1.5;
          lineDash = [];
        }

        // 1. Vẽ đường liên kết chính (Base Appearance)
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.strokeStyle = strokeColor;
        ctx.lineWidth = lineWidth;
        ctx.setLineDash(lineDash);

        if (isGlow) {
          ctx.shadowBlur = isLightMode ? 5 : 8;
          ctx.shadowColor = glowColor;
        }

        ctx.stroke();
        ctx.shadowBlur = 0;
        ctx.setLineDash([]); // Reset line dash

        // 2. Overlay: PREDICTED RISK (Giữ màu hiện tại, thêm nét đứt nguy cơ AI màu vàng hổ phách)
        if (hasPredictedRisk && !isDown) {
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(p1.x, p1.y);
          ctx.lineTo(p2.x, p2.y);
          ctx.strokeStyle = '#f59e0b';
          ctx.lineWidth = lineWidth + 2;
          ctx.setLineDash([4, 4]);
          ctx.shadowBlur = 4;
          ctx.shadowColor = '#f59e0b';
          ctx.stroke();
          ctx.restore();
        }

        // Cảnh báo đứt 1 chiều (Unidirectional link) nếu không phải là Down hoàn toàn
        if (link.is_bidirectional === false && !isDown) {
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(p1.x, p1.y);
          ctx.lineTo(p2.x, p2.y);
          ctx.strokeStyle = '#f59e0b';
          ctx.lineWidth = 1;
          ctx.setLineDash([3, 3]);
          ctx.stroke();
          ctx.restore();
        }

        // 3. Huy hiệu dung lượng danh định, RTT thực đo & lưu lượng thực tế (Link Capacity & RTT Badge)
        if (link.capacity && (link.capacity.includes('M') || link.capacity.includes('G'))) {
          const midX = (p1.x + p2.x) / 2;
          const midY = (p1.y + p2.y) / 2;
          const capLabel = isUnconfigured ? `⚠️ ${link.capacity}` : link.capacity;
          const rttLabel = link.rtt_ms ? `${link.rtt_ms}ms` : (link.delay || '');
          const text = traffic > 0.1 
            ? `${traffic}M/${capLabel}${rttLabel ? ` • ${rttLabel}` : ''}` 
            : `${capLabel}${rttLabel ? ` • ${rttLabel}` : ''}`;

          ctx.font = 'bold 9px sans-serif';
          const textWidth = ctx.measureText(text).width;
          const badgeWidth = textWidth + 8;
          const badgeHeight = 13;
          const badgeX = midX - badgeWidth / 2;
          const badgeY = midY - badgeHeight / 2;

          ctx.fillStyle = isLightMode ? '#ffffff' : '#020617';
          ctx.strokeStyle = strokeColor;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.roundRect(badgeX, badgeY, badgeWidth, badgeHeight, 3);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = strokeColor;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(text, midX, midY + 0.5);
          ctx.textBaseline = 'alphabetic';
        }
      });

      // -----------------------------------------------------------------------
      // 3. VẼ MŨI TÊN ĐỊNH HƯỚNG VÀ HẠT LƯU LƯỢNG ĐỘNG THEO ĐÚNG CHIỀU TỪ NGUỒN TỚI ĐÍCH
      // Mỗi hạt lưu lượng di chuyển liên tục từ Source -> Intermediate Switches -> Target
      // -----------------------------------------------------------------------
      // 3.1 Vẽ mũi tên chỉ hướng trên từng chặng của các luồng đang hoạt động
      const drawnHopArrows = new Set<string>();
      activeFlowPaths.forEach(flow => {
        const steps = flow.links || [];
        steps.forEach(step => {
          const hopKey = `${step.from}->${step.to}`;
          if (drawnHopArrows.has(hopKey)) return;
          drawnHopArrows.add(hopKey);

          const pFrom = getNodePos(step.from);
          const pTo = getNodePos(step.to);
          if (pFrom.x === 0 && pFrom.y === 0 && pTo.x === 0 && pTo.y === 0) return;

          const dx = pTo.x - pFrom.x;
          const dy = pTo.y - pFrom.y;
          const len = Math.hypot(dx, dy);
          if (len < 20) return;

          // Đặt mũi tên tại vị trí 62% của chặng theo đúng hướng dòng dữ liệu
          const arrowPos = 0.62;
          const ax = pFrom.x + dx * arrowPos;
          const ay = pFrom.y + dy * arrowPos;
          const angle = Math.atan2(dy, dx);

          ctx.save();
          ctx.translate(ax, ay);
          ctx.rotate(angle);
          ctx.beginPath();
          ctx.moveTo(-5, -3.5);
          ctx.lineTo(4, 0);
          ctx.lineTo(-5, 3.5);
          ctx.strokeStyle = flow.highlight_color || '#3b82f6';
          ctx.lineWidth = 1.8;
          ctx.lineCap = 'round';
          ctx.lineJoin = 'round';
          ctx.stroke();
          ctx.restore();
        });
      });

      // 3.2 Vẽ các hạt lưu lượng di chuyển liên tục từ Source -> Target theo từng chặng
      if (activeFlowPaths.length > 0) {
        particlesRef.current.forEach((p, idx) => {
          const flow = activeFlowPaths[p.flowIndex % activeFlowPaths.length];
          const steps = flow.links || [];
          if (steps.length === 0) return;

          const numSteps = steps.length;
          p.progress += p.speed * (flow.state === 'CONGESTED' ? 1.8 : 1.1);
          if (p.progress >= 1.0) {
            p.progress = 0;
          }

          const currentStepFloat = p.progress * numSteps;
          const stepIndex = Math.min(numSteps - 1, Math.floor(currentStepFloat));
          const stepFraction = currentStepFloat - stepIndex;

          const step = steps[stepIndex];
          const pFrom = getNodePos(step.from);
          const pTo = getNodePos(step.to);
          if (pFrom.x === 0 && pFrom.y === 0 && pTo.x === 0 && pTo.y === 0) return;

          const currentX = pFrom.x + (pTo.x - pFrom.x) * stepFraction;
          const currentY = pFrom.y + (pTo.y - pFrom.y) * stepFraction;

          const isFlowSteered = flow.state === 'STEERED_PATH' || flow.routing_state === 'STEERED' || flow.state === 'REROUTED_BACKUP';
          const particleColor = isFlowSteered
            ? '#f59e0b'
            : flow.state === 'CONGESTED'
            ? '#ef4444'
            : (flow.highlight_color || '#3b82f6');

          // Vẽ đuôi vệt sáng chỉ rõ hướng chuyển động
          const dx = pTo.x - pFrom.x;
          const dy = pTo.y - pFrom.y;
          const len = Math.hypot(dx, dy);
          if (len > 0) {
            const tailLen = Math.min(len * 0.15, 8);
            const tailX = currentX - (dx / len) * tailLen;
            const tailY = currentY - (dy / len) * tailLen;

            ctx.beginPath();
            ctx.moveTo(tailX, tailY);
            ctx.lineTo(currentX, currentY);
            ctx.strokeStyle = particleColor;
            ctx.lineWidth = p.size * 0.7;
            ctx.stroke();
          }

          // Vẽ đầu hạt phát sáng
          ctx.beginPath();
          ctx.arc(currentX, currentY, p.size, 0, Math.PI * 2);
          ctx.fillStyle = particleColor;
          ctx.shadowBlur = 6;
          ctx.shadowColor = particleColor;
          ctx.fill();
          ctx.shadowBlur = 0;
        });
      }

      // -----------------------------------------------------------------------
      // 4. VẼ CÁC THIẾT BỊ MẠNG (NODES & ZERO-CONFIG FALLBACK INDICATION)
      // -----------------------------------------------------------------------
      positionedNodes.forEach(node => {
        const nx = node.x * w;
        const ny = node.y * h;
        const isHovered = hoveredNode?.node.id === node.id;
        const isSpikeNode = isSpikeActive && (node.id === 'h_traf_a' || node.id === 'ext_traf');

        // Bán kính & màu sắc theo loại thiết bị
        let radius = 8;
        let fillColor = isLightMode ? '#2563eb' : '#0f172a';
        let strokeColor = isLightMode ? '#1d4ed8' : '#64748b';

        if (node.type === 'host') {
          radius = 5.5;
          fillColor = isSpikeNode ? '#ef4444' : isLightMode ? '#ffffff' : '#1e293b';
          strokeColor = isSpikeNode ? '#dc2626' : isLightMode ? '#334155' : '#94a3b8';
        } else if (node.type === 'switch') {
          radius = 8;
          fillColor = isLightMode ? '#2563eb' : '#0f172a';
          strokeColor = isLightMode ? '#1d4ed8' : '#3b82f6';
        } else if (node.type === 'core') {
          radius = 10;
          fillColor = isLightMode ? '#4f46e5' : '#1e1b4b';
          strokeColor = isLightMode ? '#3730a3' : '#6366f1';
        } else if (node.type === 'firewall') {
          radius = 9;
          fillColor = isLightMode ? '#7c3aed' : '#2e1065';
          strokeColor = isLightMode ? '#6d28d9' : '#a855f7';
        } else if (node.type === 'lb') {
          radius = 9;
          fillColor = isLightMode ? '#059669' : '#064e3b';
          strokeColor = isLightMode ? '#047857' : '#10b981';
        } else if (node.type === 'wan') {
          radius = 10;
          const isTraversed = activeFlowPaths.some(f => (f.path_nodes || []).includes(node.id));
          const isSteered = activeFlowPaths.some(f => f.state === 'STEERED_PATH' || f.routing_state === 'STEERED') || routingState === 'STEERED' || activePath === 'BACKUP';
          const isSelected = isTraversed || (activePathId ? (node.id === activePathId || node.id === `s${activePathId}`) : (
            (activePath === 'BACKUP' && node.id.includes('17')) ||
            (activePath === 'PRIMARY' && (node.id.includes('16') || node.id.includes('15')))
          ));
          fillColor = isSelected
            ? isSteered
              ? (isLightMode ? '#d97706' : '#78350f')
              : (isLightMode ? '#2563eb' : '#1e3a8a')
            : (isLightMode ? '#64748b' : '#1e293b');
          strokeColor = isSelected
            ? isSteered
              ? (isLightMode ? '#b45309' : '#f59e0b')
              : (isLightMode ? '#1d4ed8' : '#3b82f6')
            : (isLightMode ? '#475569' : '#475569');
        } else if (node.type === 'server') {
          radius = 9;
          fillColor = isLightMode ? '#059669' : '#022c22';
          strokeColor = isLightMode ? '#047857' : '#34d399';
        } else if (node.type === 'cloud') {
          radius = 9;
          fillColor = isLightMode ? '#0284c7' : '#082f49';
          strokeColor = isLightMode ? '#0369a1' : '#38bdf8';
        }

        // Quyết định 3 trong Plan: Thiết bị chưa cấu hình hiển thị vòng tròn viền đứt nét màu hổ phách
        if (node.is_unconfigured) {
          ctx.save();
          ctx.beginPath();
          ctx.arc(nx, ny, radius + 4, 0, Math.PI * 2);
          ctx.setLineDash([3, 3]);
          ctx.strokeStyle = '#f59e0b';
          ctx.lineWidth = 2;
          ctx.stroke();
          ctx.restore();
        }

        if (isHovered) {
          strokeColor = isLightMode ? '#0284c7' : '#ffffff';
          ctx.shadowBlur = 10;
          ctx.shadowColor = strokeColor;
        } else if (isSpikeNode) {
          ctx.shadowBlur = 12;
          ctx.shadowColor = '#ef4444';
        }

        // Vẽ vòng tròn node
        ctx.beginPath();
        ctx.arc(nx, ny, radius, 0, Math.PI * 2);
        ctx.fillStyle = fillColor;
        ctx.strokeStyle = strokeColor;
        ctx.lineWidth = isHovered ? 2.5 : isLightMode ? 2 : 1.5;
        ctx.fill();
        ctx.stroke();
        ctx.shadowBlur = 0;

        // Nhãn định hướng thông minh
        const labelColor = isHovered
          ? isLightMode ? '#0284c7' : '#ffffff'
          : isLightMode ? '#0f172a' : '#cbd5e1';

        const labelText = node.is_unconfigured ? `⚠️ ${node.label}` : node.label;

        if (node.zone === 'REMOTE_A' || node.zone === 'REMOTE_B' || (node.zone === 'DMZ' && (node.type === 'host' || node.type === 'cloud'))) {
          drawTextWithHalo(labelText, nx - radius - 5, ny + 3, labelColor, 'right');
        } else if (node.zone === 'DATA_CENTER' && (node.type === 'server' || node.type === 'host')) {
          drawTextWithHalo(labelText, nx + radius + 5, ny + 3, labelColor, 'left');
        } else if (node.zone === 'WAN') {
          drawTextWithHalo(labelText, nx, ny + radius + 11, labelColor, 'center');
        } else if (node.zone === 'MAIN_OFFICE' && node.type === 'host') {
          drawTextWithHalo(labelText, nx - radius - 5, ny + 3, labelColor, 'right');
        } else if (node.id === 's5') {
          drawTextWithHalo(labelText, nx, ny - radius - 5, labelColor, 'center');
        } else {
          drawTextWithHalo(labelText, nx, ny + radius + 10, labelColor, 'center');
        }
      });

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
    isSpikeActive,
    hoveredNode,
    isLightMode,
  ]);

  // Xử lý di chuột tương tác hiển thị tooltip cho cả Node và Link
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
      className={`glass-panel p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col h-full relative transition-all ${
        isFullscreen ? 'fixed inset-0 z-50 bg-slate-100 dark:bg-slate-950 p-6' : ''
      }`}
    >
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex items-center gap-2">
          <span
            className={`w-2.5 h-2.5 rounded-full ${
              internalTopology.is_live_connected && !internalTopology.is_fallback
                ? 'bg-emerald-500 animate-pulse'
                : 'bg-rose-500 animate-pulse'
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
          <div
            className="absolute z-20 pointer-events-none bg-white/95 dark:bg-slate-900/95 text-slate-900 dark:text-slate-100 p-3 rounded-lg border border-slate-300 dark:border-slate-700 shadow-2xl backdrop-blur-md text-xs min-w-[220px]"
            style={{
              left: Math.min(hoveredNode.screenX + 15, (containerRef.current?.clientWidth || 600) - 240),
              top: Math.max(hoveredNode.screenY - 90, 10),
            }}
          >
            <div className="flex items-center justify-between font-bold border-b border-slate-200 dark:border-slate-700 pb-1 mb-1.5 text-blue-600 dark:text-blue-400">
              <span className="flex items-center gap-1.5">
                {hoveredNode.node.is_unconfigured && <span>⚠️</span>}
                {hoveredNode.node.label}
              </span>
              <span className="text-[10px] text-slate-500 dark:text-gray-400 uppercase">
                {hoveredNode.node.type}
              </span>
            </div>
            <div className="space-y-1 text-[11px] text-slate-700 dark:text-gray-300">
              {hoveredNode.node.sublabel && (
                <div>
                  <span className="text-slate-500 dark:text-gray-400">Role:</span>{' '}
                  <span className="font-medium text-slate-800 dark:text-slate-200">
                    {hoveredNode.node.sublabel}
                  </span>
                </div>
              )}
              {hoveredNode.node.ip && (
                <div>
                  <span className="text-slate-500 dark:text-gray-400">IP Address:</span>{' '}
                  <code className="text-emerald-700 dark:text-emerald-400 font-bold">
                    {hoveredNode.node.ip}
                  </code>
                </div>
              )}
              {hoveredNode.node.mac && (
                <div>
                  <span className="text-slate-500 dark:text-gray-400">MAC:</span>{' '}
                  <code className="text-slate-800 dark:text-slate-200">
                    {hoveredNode.node.mac}
                  </code>
                </div>
              )}
              {hoveredNode.node.dpid && (
                <div>
                  <span className="text-slate-500 dark:text-gray-400">OpenFlow DPID:</span>{' '}
                  <code className="text-cyan-700 dark:text-cyan-300 font-bold">
                    {hoveredNode.node.dpid}
                  </code>
                </div>
              )}
              <div>
                <span className="text-slate-500 dark:text-gray-400">Subnet / Zone:</span>{' '}
                <span className="text-amber-700 dark:text-amber-300 font-bold">
                  {hoveredNode.node.zone}
                </span>
              </div>
              <div>
                <span className="text-slate-500 dark:text-gray-400">Load Utilization:</span>{' '}
                <span className="font-mono font-bold text-blue-600 dark:text-blue-400">
                  {hoveredNode.node.load_percent || 0}%
                </span>
              </div>
              {hoveredNode.node.is_unconfigured && (
                <div className="pt-1 mt-1 border-t border-amber-200 dark:border-amber-800 text-[10px] text-amber-600 dark:text-amber-400 font-bold">
                  ⚠️ {hoveredNode.node.warning_message || 'Chưa khai báo trong topology_metadata.json (Zero-Config)'}
                </div>
              )}
              {(!internalTopology.is_live_connected || internalTopology.is_fallback) && (
                <div className="pt-1.5 mt-1.5 border-t border-rose-200 dark:border-rose-900/60 text-[10px] text-rose-600 dark:text-rose-400 font-semibold">
                  ⚠️ Dữ liệu ngoại tuyến (Chưa kiểm chứng qua Ryu LLDP/ARP)
                </div>
              )}
            </div>
          </div>
        )}

        {/* Live Link Hover Tooltip Card */}
        {hoveredLink && !hoveredNode && (
          <div
            className="absolute z-20 pointer-events-none bg-white/95 dark:bg-slate-900/95 text-slate-900 dark:text-slate-100 p-3 rounded-lg border border-slate-300 dark:border-slate-700 shadow-2xl backdrop-blur-md text-xs min-w-[240px]"
            style={{
              left: Math.min(hoveredLink.screenX + 15, (containerRef.current?.clientWidth || 600) - 260),
              top: Math.max(hoveredLink.screenY - 90, 10),
            }}
          >
            <div className="flex items-center justify-between font-bold border-b border-slate-200 dark:border-slate-700 pb-1 mb-1.5 text-blue-600 dark:text-blue-400">
              <span className="flex items-center gap-1.5">
                🔗 {hoveredLink.link.source} ↔ {hoveredLink.link.target}
              </span>
              <span className={`text-[10px] px-1.5 py-0.5 rounded font-bold uppercase ${
                hoveredLink.link.is_down ? 'bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300' : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
              }`}>
                {hoveredLink.link.is_down ? 'DOWN' : (hoveredLink.link.role || 'LINK')}
              </span>
            </div>
            <div className="space-y-1 text-[11px] text-slate-700 dark:text-gray-300">
              <div>
                <span className="text-slate-500 dark:text-gray-400">Dung lượng danh định:</span>{' '}
                <span className="font-bold text-slate-800 dark:text-slate-200">
                  {hoveredLink.link.capacity || 'N/A'}
                </span>
              </div>
              <div>
                <span className="text-slate-500 dark:text-gray-400">Độ trễ RTT thực đo:</span>{' '}
                <code className="text-emerald-700 dark:text-emerald-400 font-bold text-xs">
                  {hoveredLink.link.rtt_ms ? `${hoveredLink.link.rtt_ms} ms (Probe RTT)` : (hoveredLink.link.delay ? `${hoveredLink.link.delay} (Danh định)` : 'Chưa đo')}
                </code>
              </div>
              {hoveredLink.link.loss_pct !== undefined && hoveredLink.link.loss_pct !== null && (
                <div>
                  <span className="text-slate-500 dark:text-gray-400">Tỷ lệ rớt gói (Loss):</span>{' '}
                  <span className={`font-mono font-bold ${hoveredLink.link.loss_pct > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-slate-700 dark:text-slate-300'}`}>
                    {hoveredLink.link.loss_pct}%
                  </span>
                </div>
              )}
              <div>
                <span className="text-slate-500 dark:text-gray-400">Lưu lượng đo được:</span>{' '}
                <span className="font-mono font-bold text-blue-600 dark:text-blue-400">
                  {hoveredLink.link.current_traffic_mbps || 0} Mbps
                </span>
              </div>
              {hoveredLink.link.is_congested && (
                <div className="pt-1 mt-1 border-t border-rose-200 dark:border-rose-800 text-[10px] text-rose-600 dark:text-rose-400 font-bold">
                  ⚠️ Cảnh báo: Liên kết đang đạt ngưỡng nghẽn tải!
                </div>
              )}
            </div>
          </div>
        )}

        {/* Topology Link Encoding Legend (Standard NOC Encoding per reference) */}
        <div className="absolute bottom-2 left-2 bg-white/95 dark:bg-slate-900/90 backdrop-blur border border-slate-300 dark:border-slate-800 px-3 py-1.5 rounded-lg text-[10px] flex items-center gap-3.5 text-slate-700 dark:text-gray-300 font-medium shadow-sm select-none">
          <div className="text-[9px] font-bold uppercase tracking-wider text-slate-400 dark:text-slate-500 mr-0.5">
            Link State:
          </div>
          <div className="flex items-center gap-1.5" title="UP • negligible measured traffic">
            <span className="w-4 h-0.5 bg-slate-400 dark:bg-slate-500 inline-block rounded" />
            <span>Idle</span>
          </div>
          <div className="flex items-center gap-1.5" title="UP • utilization below warning (< 70%)">
            <span className="w-4 h-0.5 bg-blue-500 inline-block rounded shadow-[0_0_4px_#3b82f6]" />
            <span>Normal</span>
          </div>
          <div className="flex items-center gap-1.5" title="UP • warning threshold exceeded (70% - 85%)">
            <span className="w-4 h-0.5 bg-amber-500 inline-block rounded shadow-[0_0_4px_#f59e0b]" />
            <span>High Load</span>
          </div>
          <div className="flex items-center gap-1.5" title="UP • critical threshold exceeded (≥ 85%)">
            <span className="w-4 h-0.5 bg-rose-500 inline-block rounded shadow-[0_0_4px_#ef4444]" />
            <span>Critical</span>
          </div>
          <div className="flex items-center gap-1.5" title="Confirmed physical/logical link failure">
            <span className="w-4 h-0.5 border-b-2 border-dashed border-rose-500 inline-block" />
            <span>Down</span>
          </div>
          <div className="flex items-center gap-1.5" title="No valid fresh telemetry">
            <span className="w-4 h-0.5 border-b-2 border-dotted border-slate-400 inline-block" />
            <span>Stale</span>
          </div>
          <div className="flex items-center gap-1.5" title="Chưa cấu hình metadata (Áp dụng Profile Fallback mặc định)">
            <span className="w-4 h-0.5 border-b-2 border-dashed border-amber-500 inline-block" />
            <span>Fallback</span>
          </div>
          <div className="flex items-center gap-1.5" title="AI Predicted congestion risk">
            <span className="w-4 h-1 flex flex-col justify-between">
              <span className="w-full h-0.5 border-b border-dashed border-amber-400" />
              <span className="w-full h-0.5 bg-blue-500" />
            </span>
            <span>Predicted Risk</span>
          </div>
        </div>
      </div>
    </div>
  );
};
