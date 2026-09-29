'use client';

import React, { useEffect, useRef, useState } from 'react';
import { RoutingPath, ActivePolicy, PolicyMode } from '@/lib/simulator';
import { Maximize2, Minimize2, Layers, Info, Zap } from 'lucide-react';

interface TopologyCanvasProps {
  activePath: RoutingPath;
  activePolicy: ActivePolicy;
  primaryLoad: number;
  backupLoad: number;
  bandwidth: number;
  predictedBandwidth?: number;
  isSpikeActive?: boolean;
  mode?: PolicyMode;
}

interface Node {
  id: string;
  label: string;
  sublabel?: string;
  ip?: string;
  mac?: string;
  dpid?: string;
  x: number; // 0..1 relative canvas width
  y: number; // 0..1 relative canvas height
  type: 'host' | 'switch' | 'core' | 'firewall' | 'lb' | 'server' | 'wan';
  zone: 'DMZ' | 'MAIN_OFFICE' | 'DATA_CENTER' | 'REMOTE_A' | 'REMOTE_B' | 'WAN';
}

interface Link {
  from: string;
  to: string;
  label?: string;
  wanPath?: 'PATH_A' | 'PATH_B' | 'BACKUP_PATH';
  bw?: string;
  delay?: string;
}

interface Particle {
  x: number;
  y: number;
  fromId: string;
  toId: string;
  progress: number;
  speed: number;
  color: string;
  size: number;
}

interface HoverInfo {
  node: Node;
  screenX: number;
  screenY: number;
}

export const TopologyCanvas: React.FC<TopologyCanvasProps> = ({
  activePath,
  activePolicy,
  primaryLoad,
  backupLoad,
  bandwidth,
  isSpikeActive = false,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const particlesRef = useRef<Particle[]>([]);
  const [viewMode, setViewMode] = useState<'TOPO_V1' | 'SIMPLIFIED'>('TOPO_V1');
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [hoveredNode, setHoveredNode] = useState<HoverInfo | null>(null);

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

  // ---------------------------------------------------------------------------
  // NODES & LINKS DEFINITION FOR TOPO_V1 (17 Switches, 17 Hosts, 6 Zones)
  // ---------------------------------------------------------------------------
  const nodesV1: Node[] = [
    // 1. EXTERNAL NETWORK & DMZ
    { id: 'ext_usr', label: 'Ext User', sublabel: 'External', ip: '10.0.1.10', mac: '00:00:00:00:01:10', x: 0.05, y: 0.08, type: 'host', zone: 'DMZ' },
    { id: 'ext_traf', label: 'Ext Traffic', sublabel: 'Surge Src', ip: '10.0.1.20', mac: '00:00:00:00:01:20', x: 0.05, y: 0.17, type: 'host', zone: 'DMZ' },
    { id: 's1', label: 'ISP / Internet', sublabel: 'Switch S1', dpid: '0000000000000001', x: 0.14, y: 0.125, type: 'switch', zone: 'DMZ' },
    { id: 's2', label: 'Edge Router', sublabel: 'Switch S2', dpid: '0000000000000002', x: 0.22, y: 0.125, type: 'switch', zone: 'DMZ' },
    { id: 's3', label: 'Firewall', sublabel: 'Switch S3', dpid: '0000000000000003', x: 0.29, y: 0.125, type: 'firewall', zone: 'DMZ' },
    { id: 's4', label: 'OVS Edge', sublabel: 'Switch S4', dpid: '0000000000000004', x: 0.36, y: 0.125, type: 'switch', zone: 'DMZ' },
    { id: 's5', label: 'Load Balancer', sublabel: 'Switch S5', dpid: '0000000000000005', x: 0.44, y: 0.125, type: 'lb', zone: 'DMZ' },

    // 2. REMOTE SITE A
    { id: 'h_a1', label: 'Emp A1', sublabel: 'Site A', ip: '10.0.5.10', mac: '00:00:00:00:05:10', x: 0.05, y: 0.34, type: 'host', zone: 'REMOTE_A' },
    { id: 'h_a2', label: 'Emp A2', sublabel: 'Site A', ip: '10.0.5.20', mac: '00:00:00:00:05:20', x: 0.05, y: 0.42, type: 'host', zone: 'REMOTE_A' },
    { id: 'h_traf_a', label: 'TrafGen A', sublabel: 'Spike Src', ip: '10.0.5.30', mac: '00:00:00:00:05:30', x: 0.05, y: 0.50, type: 'host', zone: 'REMOTE_A' },
    { id: 's11', label: 'Access SW A', sublabel: 'Switch S11', dpid: '0000000000000011', x: 0.14, y: 0.42, type: 'switch', zone: 'REMOTE_A' },
    { id: 's12', label: 'Edge SW A', sublabel: 'Switch S12', dpid: '0000000000000012', x: 0.23, y: 0.42, type: 'switch', zone: 'REMOTE_A' },

    // 3. REMOTE SITE B
    { id: 'h_b1', label: 'Emp B1', sublabel: 'Site B', ip: '10.0.6.10', mac: '00:00:00:00:06:10', x: 0.05, y: 0.68, type: 'host', zone: 'REMOTE_B' },
    { id: 'h_b2', label: 'Emp B2', sublabel: 'Site B', ip: '10.0.6.20', mac: '00:00:00:00:06:20', x: 0.05, y: 0.76, type: 'host', zone: 'REMOTE_B' },
    { id: 'h_traf_b', label: 'TrafGen B', sublabel: 'Site B', ip: '10.0.6.30', mac: '00:00:00:00:06:30', x: 0.05, y: 0.84, type: 'host', zone: 'REMOTE_B' },
    { id: 's13', label: 'Access SW B', sublabel: 'Switch S13', dpid: '0000000000000013', x: 0.14, y: 0.76, type: 'switch', zone: 'REMOTE_B' },
    { id: 's14', label: 'Edge SW B', sublabel: 'Switch S14', dpid: '0000000000000014', x: 0.23, y: 0.76, type: 'switch', zone: 'REMOTE_B' },

    // 4. SDN MULTIPATH WAN
    { id: 's15', label: 'WAN1 (Path A)', sublabel: '20M / 20ms', dpid: '0000000000000015', x: 0.41, y: 0.32, type: 'wan', zone: 'WAN' },
    { id: 's16', label: 'WAN2 (Path B)', sublabel: '50M / 10ms', dpid: '0000000000000016', x: 0.41, y: 0.54, type: 'wan', zone: 'WAN' },
    { id: 's17', label: 'WAN3 (Backup)', sublabel: '10M / 30ms', dpid: '0000000000000017', x: 0.41, y: 0.76, type: 'wan', zone: 'WAN' },

    // 5. MAIN SITE CORE & OFFICE
    { id: 'h_hr', label: 'HR Dept', sublabel: 'LAN', ip: '10.0.3.10', mac: '00:00:00:00:03:10', x: 0.58, y: 0.08, type: 'host', zone: 'MAIN_OFFICE' },
    { id: 'h_sales', label: 'Sales Dept', sublabel: 'LAN', ip: '10.0.3.20', mac: '00:00:00:00:03:20', x: 0.58, y: 0.16, type: 'host', zone: 'MAIN_OFFICE' },
    { id: 'h_it', label: 'IT Dept', sublabel: 'LAN', ip: '10.0.3.30', mac: '00:00:00:00:03:30', x: 0.58, y: 0.24, type: 'host', zone: 'MAIN_OFFICE' },
    { id: 's6', label: 'Office Access', sublabel: 'Switch S6', dpid: '0000000000000006', x: 0.67, y: 0.16, type: 'switch', zone: 'MAIN_OFFICE' },
    { id: 's7', label: 'Core SDN SW1', sublabel: 'Switch S7', dpid: '0000000000000007', x: 0.62, y: 0.46, type: 'core', zone: 'MAIN_OFFICE' },
    { id: 's8', label: 'Core SDN SW2', sublabel: 'Switch S8', dpid: '0000000000000008', x: 0.62, y: 0.70, type: 'core', zone: 'MAIN_OFFICE' },

    // 6. MAIN DATA CENTER
    { id: 's9', label: 'DC SDN SW1', sublabel: 'Public Services', dpid: '0000000000000009', x: 0.81, y: 0.35, type: 'core', zone: 'DATA_CENTER' },
    { id: 's10', label: 'DC SDN SW2', sublabel: 'Internal Services', dpid: '0000000000000010', x: 0.81, y: 0.65, type: 'core', zone: 'DATA_CENTER' },
    { id: 'h_web1', label: 'Web Server 1', sublabel: 'Public', ip: '10.0.4.11', mac: '00:00:00:00:04:11', x: 0.94, y: 0.22, type: 'server', zone: 'DATA_CENTER' },
    { id: 'h_web2', label: 'Web Server 2', sublabel: 'Public', ip: '10.0.4.12', mac: '00:00:00:00:04:12', x: 0.94, y: 0.32, type: 'server', zone: 'DATA_CENTER' },
    { id: 'h_app', label: 'App Server', sublabel: 'Public', ip: '10.0.4.13', mac: '00:00:00:00:04:13', x: 0.94, y: 0.42, type: 'server', zone: 'DATA_CENTER' },
    { id: 'h_db', label: 'DB Server', sublabel: 'Internal', ip: '10.0.4.21', mac: '00:00:00:00:04:21', x: 0.94, y: 0.58, type: 'server', zone: 'DATA_CENTER' },
    { id: 'h_erp', label: 'ERP Server', sublabel: 'Internal', ip: '10.0.4.22', mac: '00:00:00:00:04:22', x: 0.94, y: 0.68, type: 'server', zone: 'DATA_CENTER' },
    { id: 'h_fileser', label: 'File Server', sublabel: 'Internal', ip: '10.0.4.23', mac: '00:00:00:00:04:23', x: 0.94, y: 0.78, type: 'server', zone: 'DATA_CENTER' },
  ];

  const linksV1: Link[] = [
    // DMZ & External
    { from: 'ext_usr', to: 's1' },
    { from: 'ext_traf', to: 's1' },
    { from: 's1', to: 's2' },
    { from: 's2', to: 's3' },
    { from: 's3', to: 's4' },
    { from: 's4', to: 's5' },

    // Office LAN
    { from: 'h_hr', to: 's6' },
    { from: 'h_sales', to: 's6' },
    { from: 'h_it', to: 's6' },
    { from: 's6', to: 's7' },
    { from: 's6', to: 's8' },

    // Remote Site A
    { from: 'h_a1', to: 's11' },
    { from: 'h_a2', to: 's11' },
    { from: 'h_traf_a', to: 's11' },
    { from: 's11', to: 's12' },

    // Remote Site B
    { from: 'h_b1', to: 's13' },
    { from: 'h_b2', to: 's13' },
    { from: 'h_traf_b', to: 's13' },
    { from: 's13', to: 's14' },

    // Multipath WAN Links from Remote Edge SW A (s12)
    { from: 's12', to: 's15', wanPath: 'PATH_A', bw: '20M', delay: '20ms' },
    { from: 's12', to: 's16', wanPath: 'PATH_B', bw: '50M', delay: '10ms' },
    { from: 's12', to: 's17', wanPath: 'BACKUP_PATH', bw: '10M', delay: '30ms' },

    // Multipath WAN Links from Remote Edge SW B (s14)
    { from: 's14', to: 's15', wanPath: 'PATH_A', bw: '20M', delay: '20ms' },
    { from: 's14', to: 's16', wanPath: 'PATH_B', bw: '50M', delay: '10ms' },
    { from: 's14', to: 's17', wanPath: 'BACKUP_PATH', bw: '10M', delay: '30ms' },

    // WAN to Main Site Core
    { from: 's15', to: 's7', wanPath: 'PATH_A' },
    { from: 's15', to: 's8', wanPath: 'PATH_A' },
    { from: 's16', to: 's7', wanPath: 'PATH_B' },
    { from: 's16', to: 's8', wanPath: 'PATH_B' },
    { from: 's17', to: 's7', wanPath: 'BACKUP_PATH' },
    { from: 's17', to: 's8', wanPath: 'BACKUP_PATH' },

    // DC Links
    { from: 's5', to: 's9' },
    { from: 's5', to: 's10' },
    { from: 's7', to: 's9' },
    { from: 's7', to: 's10' },
    { from: 's8', to: 's9' },
    { from: 's8', to: 's10' },
    { from: 's9', to: 's10' },

    // DC Public Hosts
    { from: 's9', to: 'h_web1' },
    { from: 's9', to: 'h_web2' },
    { from: 's9', to: 'h_app' },

    // DC Internal Hosts
    { from: 's10', to: 'h_db' },
    { from: 's10', to: 'h_erp' },
    { from: 's10', to: 'h_fileser' },
  ];

  // SIMPLIFIED DEMO TOPO (For fallback view mode if requested)
  const nodesSimplified: Node[] = [
    { id: 'H1', label: 'Host H1', sublabel: 'User', ip: '10.0.0.1', x: 0.12, y: 0.3, type: 'host', zone: 'MAIN_OFFICE' },
    { id: 'H2', label: 'Host H2', sublabel: 'Spike Src', ip: '10.0.0.2', x: 0.12, y: 0.7, type: 'host', zone: 'MAIN_OFFICE' },
    { id: 'S1', label: 'Ingress S1', sublabel: 'Core Edge', dpid: '0000000000000001', x: 0.35, y: 0.5, type: 'switch', zone: 'MAIN_OFFICE' },
    { id: 'S2', label: 'Primary S2', sublabel: 'Path A 10M', dpid: '0000000000000002', x: 0.62, y: 0.25, type: 'wan', zone: 'WAN' },
    { id: 'S3', label: 'Backup S3', sublabel: 'Path B 5M', dpid: '0000000000000003', x: 0.62, y: 0.75, type: 'wan', zone: 'WAN' },
    { id: 'H3', label: 'App Server H3', sublabel: 'Target Server', ip: '10.0.0.3', x: 0.88, y: 0.5, type: 'server', zone: 'DATA_CENTER' },
  ];

  const linksSimplified: Link[] = [
    { from: 'H1', to: 'S1' },
    { from: 'H2', to: 'S1' },
    { from: 'S1', to: 'S2', wanPath: 'PATH_B' },
    { from: 'S2', to: 'H3', wanPath: 'PATH_B' },
    { from: 'S1', to: 'S3', wanPath: 'BACKUP_PATH' },
    { from: 'S3', to: 'H3', wanPath: 'BACKUP_PATH' },
  ];

  const currentNodes = viewMode === 'TOPO_V1' ? nodesV1 : nodesSimplified;
  const currentLinks = viewMode === 'TOPO_V1' ? linksV1 : linksSimplified;

  // Initialize flow particles
  useEffect(() => {
    particlesRef.current = [];
    const count = viewMode === 'TOPO_V1' ? 45 : 20;

    for (let i = 0; i < count; i++) {
      particlesRef.current.push({
        x: 0,
        y: 0,
        fromId: 's12',
        toId: 's16',
        progress: Math.random(),
        speed: 0.004 + Math.random() * 0.006,
        color: '#3b82f6',
        size: 3 + Math.random() * 2,
      });
    }
  }, [viewMode]);

  // Main Render Loop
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

      // Helper to calculate pixel position of a node
      const getNodePos = (id: string) => {
        const n = currentNodes.find(item => item.id === id);
        if (!n) return { x: 0, y: 0 };
        return { x: n.x * w, y: n.y * h };
      };

      // -----------------------------------------------------------------------
      // 1. DRAW ZONE BOUNDING BOXES & LABELS (FOR TOPO_V1)
      // -----------------------------------------------------------------------
      if (viewMode === 'TOPO_V1') {
        const zones = [
          { name: 'DMZ / INTERNET EDGE', rect: [0.02, 0.02, 0.44, 0.22], color: 'rgba(59, 130, 246, 0.05)', stroke: 'rgba(59, 130, 246, 0.2)' },
          { name: 'REMOTE SITE A', rect: [0.02, 0.27, 0.24, 0.28], color: 'rgba(16, 185, 129, 0.04)', stroke: 'rgba(16, 185, 129, 0.2)' },
          { name: 'REMOTE SITE B', rect: [0.02, 0.61, 0.24, 0.28], color: 'rgba(168, 85, 247, 0.04)', stroke: 'rgba(168, 85, 247, 0.2)' },
          { name: 'SDN MULTIPATH WAN', rect: [0.37, 0.27, 0.15, 0.62], color: 'rgba(245, 158, 11, 0.05)', stroke: 'rgba(245, 158, 11, 0.25)' },
          { name: 'MAIN OFFICE LAN', rect: [0.55, 0.02, 0.19, 0.77], color: 'rgba(99, 102, 241, 0.04)', stroke: 'rgba(99, 102, 241, 0.2)' },
          { name: 'DATA CENTER', rect: [0.77, 0.02, 0.21, 0.88], color: 'rgba(14, 165, 233, 0.05)', stroke: 'rgba(14, 165, 233, 0.25)' },
        ];

        zones.forEach(z => {
          const zx = z.rect[0] * w;
          const zy = z.rect[1] * h;
          const zw = z.rect[2] * w;
          const zh = z.rect[3] * h;

          ctx.fillStyle = z.color;
          ctx.strokeStyle = z.stroke;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.roundRect(zx, zy, zw, zh, 8);
          ctx.fill();
          ctx.stroke();

          // Zone Title
          ctx.font = 'bold 9px sans-serif';
          ctx.fillStyle = z.stroke.replace('0.2', '0.8').replace('0.25', '0.85');
          ctx.fillText(z.name, zx + 8, zy + 14);
        });
      }

      // -----------------------------------------------------------------------
      // 2. DRAW LINKS / EDGES
      // -----------------------------------------------------------------------
      currentLinks.forEach(link => {
        const p1 = getNodePos(link.from);
        const p2 = getNodePos(link.to);

        const isBackupActive = activePath === 'BACKUP';
        let strokeColor = 'rgba(75, 85, 99, 0.35)';
        let lineWidth = 1.5;
        let isGlow = false;

        if (link.wanPath === 'BACKUP_PATH') {
          if (isBackupActive) {
            strokeColor = '#f59e0b'; // Amber Backup WAN
            lineWidth = 3;
            isGlow = true;
          } else {
            strokeColor = 'rgba(245, 158, 11, 0.3)';
            lineWidth = 1.5;
          }
        } else if (link.wanPath === 'PATH_B' || link.wanPath === 'PATH_A') {
          if (!isBackupActive) {
            strokeColor = '#3b82f6'; // Cyan Primary WAN
            lineWidth = 3;
            isGlow = true;
          } else {
            strokeColor = 'rgba(59, 130, 246, 0.3)';
            lineWidth = 1.5;
          }
        }

        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.strokeStyle = strokeColor;
        ctx.lineWidth = lineWidth;

        if (isGlow) {
          ctx.shadowBlur = 8;
          ctx.shadowColor = strokeColor;
        }

        ctx.stroke();
        ctx.shadowBlur = 0;

        // Draw WAN link capacity badge if present (with Pill Background)
        if (link.bw && viewMode === 'TOPO_V1') {
          const midX = (p1.x + p2.x) / 2;
          const midY = (p1.y + p2.y) / 2;
          const text = `${link.bw}`;

          ctx.font = 'bold 9px sans-serif';
          const textWidth = ctx.measureText(text).width;
          const badgeWidth = textWidth + 8;
          const badgeHeight = 13;
          const badgeX = midX - badgeWidth / 2;
          const badgeY = midY - badgeHeight / 2;

          // Background Pill
          ctx.fillStyle = '#020617';
          ctx.strokeStyle = link.wanPath === 'BACKUP_PATH' ? 'rgba(245, 158, 11, 0.6)' : 'rgba(59, 130, 246, 0.6)';
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.roundRect(badgeX, badgeY, badgeWidth, badgeHeight, 3);
          ctx.fill();
          ctx.stroke();

          // Text inside badge
          ctx.fillStyle = link.wanPath === 'BACKUP_PATH' ? '#fbbf24' : '#60a5fa';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(text, midX, midY + 0.5);
          ctx.textBaseline = 'alphabetic'; // Reset
        }
      });

      // -----------------------------------------------------------------------
      // 3. DRAW LIVE FLOW PARTICLES
      // -----------------------------------------------------------------------
      particlesRef.current.forEach(p => {
        p.progress += p.speed * (bandwidth > 60 ? 1.8 : 1.0);
        if (p.progress > 1) p.progress = 0;

        let fromNode = 's12';
        let toNode = activePath === 'BACKUP' ? 's17' : 's16';

        if (viewMode === 'SIMPLIFIED') {
          fromNode = 'S1';
          toNode = activePath === 'BACKUP' ? 'S3' : 'S2';
        }

        const p1 = getNodePos(fromNode);
        const p2 = getNodePos(toNode);

        const currentX = p1.x + (p2.x - p1.x) * p.progress;
        const currentY = p1.y + (p2.y - p1.y) * p.progress;

        const particleColor = activePath === 'BACKUP' ? '#f59e0b' : (isSpikeActive ? '#f43f5e' : '#3b82f6');

        ctx.beginPath();
        ctx.arc(currentX, currentY, p.size, 0, Math.PI * 2);
        ctx.fillStyle = particleColor;
        ctx.shadowBlur = 8;
        ctx.shadowColor = particleColor;
        ctx.fill();
        ctx.shadowBlur = 0;
      });

      // -----------------------------------------------------------------------
      // 4. DRAW NODES & DIRECTIONAL LABELS
      // -----------------------------------------------------------------------
      currentNodes.forEach(node => {
        const nx = node.x * w;
        const ny = node.y * h;
        const isHovered = hoveredNode?.node.id === node.id;
        const isSpikeNode = isSpikeActive && (node.id === 'h_traf_a' || node.id === 'ext_traf' || node.id === 'H2');

        ctx.beginPath();

        // Node Styling based on Type
        let radius = 10;
        let fillColor = '#0f172a';
        let strokeColor = '#64748b';

        if (node.type === 'host') {
          radius = 7;
          fillColor = isSpikeNode ? '#ef4444' : '#1e293b';
          strokeColor = isSpikeNode ? '#f87171' : '#94a3b8';
        } else if (node.type === 'switch') {
          radius = 10;
          fillColor = '#0f172a';
          strokeColor = '#3b82f6';
        } else if (node.type === 'core') {
          radius = 12;
          fillColor = '#1e1b4b';
          strokeColor = '#6366f1';
        } else if (node.type === 'firewall') {
          radius = 11;
          fillColor = '#451a03';
          strokeColor = '#f97316';
        } else if (node.type === 'lb') {
          radius = 11;
          fillColor = '#064e3b';
          strokeColor = '#10b981';
        } else if (node.type === 'wan') {
          radius = 13;
          const isSelected = (activePath === 'BACKUP' && node.id.includes('17')) || (activePath === 'PRIMARY' && (node.id.includes('16') || node.id.includes('15') || node.id === 'S2'));
          fillColor = isSelected ? (activePath === 'BACKUP' ? '#78350f' : '#1e3a8a') : '#1e293b';
          strokeColor = isSelected ? (activePath === 'BACKUP' ? '#f59e0b' : '#3b82f6') : '#475569';
        } else if (node.type === 'server') {
          radius = 11;
          fillColor = '#022c22';
          strokeColor = '#34d399';
        }

        if (isHovered) {
          strokeColor = '#ffffff';
          ctx.shadowBlur = 12;
          ctx.shadowColor = '#ffffff';
        } else if (isSpikeNode) {
          ctx.shadowBlur = 15;
          ctx.shadowColor = '#ef4444';
        }

        ctx.arc(nx, ny, radius, 0, Math.PI * 2);
        ctx.fillStyle = fillColor;
        ctx.strokeStyle = strokeColor;
        ctx.lineWidth = isHovered ? 3 : 2;
        ctx.fill();
        ctx.stroke();
        ctx.shadowBlur = 0;

        // Draw Node Label with Smart Directional Placement
        ctx.font = '10px sans-serif';
        ctx.fillStyle = isHovered ? '#ffffff' : '#cbd5e1';

        if (
          node.zone === 'REMOTE_A' ||
          node.zone === 'REMOTE_B' ||
          (node.zone === 'DMZ' && node.type === 'host')
        ) {
          // Left-side hosts: label on the left
          ctx.textAlign = 'right';
          ctx.fillText(node.label, nx - radius - 6, ny + 3);
        } else if (node.zone === 'DATA_CENTER' && node.type === 'server') {
          // Right-side servers: label on the right
          ctx.textAlign = 'left';
          ctx.fillText(node.label, nx + radius + 6, ny + 3);
        } else if (node.zone === 'WAN') {
          // WAN Nodes: label on the right
          ctx.textAlign = 'left';
          ctx.fillText(node.label, nx + radius + 8, ny + 3);
        } else if (node.zone === 'MAIN_OFFICE' && node.type === 'host') {
          // Main Office LAN hosts: label on the left
          ctx.textAlign = 'right';
          ctx.fillText(node.label, nx - radius - 6, ny + 3);
        } else {
          // Central Switches & Edge Routers: label below
          ctx.textAlign = 'center';
          ctx.fillText(node.label, nx, ny + radius + 11);
        }
      });

      animationFrameId = requestAnimationFrame(render);
    };

    render();

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, [currentNodes, currentLinks, activePath, activePolicy, primaryLoad, backupLoad, bandwidth, isSpikeActive, viewMode, hoveredNode]);

  // Handle Mouse Move for Interactive Hover Tooltips
  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    const w = rect.width;
    const h = rect.height;

    const hit = currentNodes.find(node => {
      const nx = node.x * w;
      const ny = node.y * h;
      const dist = Math.sqrt((mouseX - nx) ** 2 + (mouseY - ny) ** 2);
      return dist <= 18;
    });

    if (hit) {
      setHoveredNode({ node: hit, screenX: e.clientX - rect.left, screenY: e.clientY - rect.top });
    } else {
      setHoveredNode(null);
    }
  };

  return (
    <div
      ref={containerRef}
      className={`glass-panel p-4 rounded-xl border border-gray-800 flex flex-col h-full relative transition-all ${
        isFullscreen ? 'fixed inset-0 z-50 bg-slate-950 p-6' : ''
      }`}
    >
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-pulse" />
          <h2 className="text-sm font-bold text-gray-200">
            {viewMode === 'TOPO_V1' ? 'PBL4 Enterprise Network Topology (topo_v1)' : 'SDN Simplified Path Topology'}
          </h2>
          <span className="px-2 py-0.5 text-[10px] rounded-full bg-blue-900/60 text-blue-300 border border-blue-700/50">
            {viewMode === 'TOPO_V1' ? '17 Switches • 17 Hosts • OpenFlow 1.3' : '3 Switches • 3 Hosts'}
          </span>
        </div>

        {/* View Mode & Fullscreen Controls */}
        <div className="flex items-center gap-2">
          <div className="flex bg-slate-900 border border-slate-800 rounded-lg p-0.5 text-xs">
            <button
              onClick={() => setViewMode('TOPO_V1')}
              className={`px-2.5 py-1 rounded-md flex items-center gap-1.5 transition ${
                viewMode === 'TOPO_V1' ? 'bg-blue-600 text-white font-medium shadow' : 'text-gray-400 hover:text-gray-200'
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              Enterprise topo_v1
            </button>
            <button
              onClick={() => setViewMode('SIMPLIFIED')}
              className={`px-2.5 py-1 rounded-md flex items-center gap-1.5 transition ${
                viewMode === 'SIMPLIFIED' ? 'bg-blue-600 text-white font-medium shadow' : 'text-gray-400 hover:text-gray-200'
              }`}
            >
              <Zap className="w-3.5 h-3.5" />
              Demo View
            </button>
          </div>

          <button
            onClick={toggleFullscreen}
            className="p-1.5 text-gray-400 hover:text-white bg-slate-900 border border-slate-800 rounded-lg transition"
            title={isFullscreen ? 'Thu nhỏ' : 'Toàn màn hình'}
          >
            {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Canvas Container */}
      <div className="relative flex-1 min-h-[360px] w-full rounded-xl overflow-hidden bg-slate-950/80 border border-gray-800/80">
        <canvas
          ref={canvasRef}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => setHoveredNode(null)}
          className="w-full h-full object-contain cursor-crosshair"
        />

        {/* Live Hover Tooltip Card */}
        {hoveredNode && (
          <div
            className="absolute z-20 pointer-events-none bg-slate-900/95 text-slate-100 p-3 rounded-lg border border-slate-700 shadow-2xl backdrop-blur-md text-xs min-w-[200px]"
            style={{
              left: Math.min(hoveredNode.screenX + 15, (containerRef.current?.clientWidth || 600) - 220),
              top: Math.max(hoveredNode.screenY - 80, 10),
            }}
          >
            <div className="flex items-center justify-between font-bold border-b border-slate-700 pb-1 mb-1.5 text-blue-400">
              <span>{hoveredNode.node.label}</span>
              <span className="text-[10px] text-gray-400 uppercase">{hoveredNode.node.type}</span>
            </div>
            <div className="space-y-1 text-[11px] text-gray-300">
              {hoveredNode.node.ip && <div><span className="text-gray-400">IP Address:</span> <code className="text-emerald-400">{hoveredNode.node.ip}</code></div>}
              {hoveredNode.node.mac && <div><span className="text-gray-400">MAC:</span> <code>{hoveredNode.node.mac}</code></div>}
              {hoveredNode.node.dpid && <div><span className="text-gray-400">OpenFlow DPID:</span> <code className="text-cyan-300">{hoveredNode.node.dpid}</code></div>}
              <div><span className="text-gray-400">Subnet / Zone:</span> <span className="text-amber-300">{hoveredNode.node.zone}</span></div>
            </div>
          </div>
        )}

        {/* WAN Multipath Real-time Load HUD Overlay */}
        {viewMode === 'TOPO_V1' && (
          <div className="absolute top-3 right-3 bg-slate-900/90 backdrop-blur-md border border-slate-800 px-3 py-2 rounded-xl shadow-2xl flex items-center gap-3.5 text-xs z-10 pointer-events-none">
            <div className="flex items-center gap-2">
              <span className={`w-2.5 h-2.5 rounded-full ${activePath === 'PRIMARY' ? 'bg-blue-400 animate-pulse' : 'bg-slate-600'}`} />
              <div className="flex flex-col">
                <span className="text-[9px] text-gray-400 font-mono font-bold tracking-wider">WAN2 PRIMARY</span>
                <span className={`font-extrabold font-mono text-xs ${activePath === 'PRIMARY' ? 'text-blue-400' : 'text-slate-400'}`}>
                  {primaryLoad}% <span className="text-[9px] font-normal text-gray-500">(50M)</span>
                </span>
              </div>
            </div>
            <div className="h-6 w-px bg-slate-800" />
            <div className="flex items-center gap-2">
              <span className={`w-2.5 h-2.5 rounded-full ${activePath === 'BACKUP' ? 'bg-amber-400 animate-pulse' : 'bg-slate-600'}`} />
              <div className="flex flex-col">
                <span className="text-[9px] text-gray-400 font-mono font-bold tracking-wider">WAN3 BACKUP</span>
                <span className={`font-extrabold font-mono text-xs ${activePath === 'BACKUP' ? 'text-amber-400' : 'text-slate-400'}`}>
                  {backupLoad}% <span className="text-[9px] font-normal text-gray-500">(10M)</span>
                </span>
              </div>
            </div>
          </div>
        )}

        {/* Legend Overlay at bottom left */}
        <div className="absolute bottom-2 left-2 bg-slate-900/80 backdrop-blur border border-slate-800 px-3 py-1.5 rounded-lg text-[10px] flex items-center gap-3 text-gray-300">
          <div className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-blue-500 inline-block" /> Primary Path (WAN2)</div>
          <div className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-500 inline-block" /> Backup Path (WAN3)</div>
          <div className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500 inline-block" /> Servers / App</div>
          <div className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-rose-500 inline-block" /> Traffic Surge</div>
        </div>
      </div>
    </div>
  );
};

