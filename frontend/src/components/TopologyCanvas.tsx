'use client';

import React, { useEffect, useRef } from 'react';
import { RoutingPath, ActivePolicy, PolicyMode } from '@/lib/simulator';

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
  x: number;
  y: number;
  type: 'host' | 'switch' | 'server';
}

interface Particle {
  x: number;
  y: number;
  pathIndex: number;
  progress: number;
  speed: number;
  color: string;
}

export const TopologyCanvas: React.FC<TopologyCanvasProps> = ({
  activePath,
  activePolicy,
  primaryLoad,
  backupLoad,
  bandwidth,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const particlesRef = useRef<Particle[]>([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let animationFrameId: number;

    // Topology Node Coordinates
    const width = canvas.width;
    const height = canvas.height;

    const nodes: Node[] = [
      { id: 'H1', label: 'Host H1 (Normal)', x: width * 0.12, y: height * 0.3, type: 'host' },
      { id: 'H2', label: 'Host H2 (Spike Src)', x: width * 0.12, y: height * 0.7, type: 'host' },
      { id: 'S1', label: 'Ingress S1', x: width * 0.35, y: height * 0.5, type: 'switch' },
      { id: 'S2', label: 'Primary S2 (100M)', x: width * 0.62, y: height * 0.25, type: 'switch' },
      { id: 'S3', label: 'Backup S3 (100M)', x: width * 0.62, y: height * 0.75, type: 'switch' },
      { id: 'H3', label: 'App Server H3', x: width * 0.88, y: height * 0.5, type: 'server' },
    ];

    const getNode = (id: string) => nodes.find(n => n.id === id)!;

    // Links definition
    const links = [
      { from: 'H1', to: 'S1', isPrimary: true },
      { from: 'H2', to: 'S1', isPrimary: true },
      { from: 'S1', to: 'S2', isPrimary: true },
      { from: 'S2', to: 'H3', isPrimary: true },
      { from: 'S1', to: 'S3', isPrimary: false },
      { from: 'S3', to: 'H3', isPrimary: false },
    ];

    // Initialize particles
    if (particlesRef.current.length === 0) {
      for (let i = 0; i < 25; i++) {
        particlesRef.current.push({
          x: 0,
          y: 0,
          pathIndex: 0,
          progress: Math.random(),
          speed: 0.006 + Math.random() * 0.008,
          color: '#3b82f6',
        });
      }
    }

    const render = () => {
      ctx.clearRect(0, 0, width, height);

      // 1. Draw Links
      links.forEach(link => {
        const n1 = getNode(link.from);
        const n2 = getNode(link.to);

        const isActiveRoute = 
          (activePath === 'PRIMARY' && (link.from === 'S2' || link.to === 'S2' || link.from === 'H1' || link.from === 'H2' || link.to === 'S1')) ||
          (activePath === 'BACKUP' && (link.from === 'S3' || link.to === 'S3' || link.from === 'H1' || link.from === 'H2' || link.to === 'S1'));

        const isPrimaryPathLink = link.from === 'S2' || link.to === 'S2';
        const isBackupPathLink = link.from === 'S3' || link.to === 'S3';

        ctx.beginPath();
        ctx.moveTo(n1.x, n1.y);
        ctx.lineTo(n2.x, n2.y);

        if (isActiveRoute && (isPrimaryPathLink || isBackupPathLink)) {
          ctx.strokeStyle = activePath === 'PRIMARY' ? '#3b82f6' : '#f59e0b';
          ctx.lineWidth = 4;
          ctx.shadowBlur = 12;
          ctx.shadowColor = activePath === 'PRIMARY' ? 'rgba(59, 130, 246, 0.8)' : 'rgba(245, 158, 11, 0.8)';
        } else {
          ctx.strokeStyle = 'rgba(75, 85, 99, 0.4)';
          ctx.lineWidth = 2;
          ctx.shadowBlur = 0;
        }

        ctx.stroke();
        ctx.shadowBlur = 0; // reset
      });

      // 2. Draw Moving Flow Particles
      particlesRef.current.forEach(p => {
        p.progress += p.speed * (bandwidth > 60 ? 1.8 : 1.0);
        if (p.progress > 1) p.progress = 0;

        let startNode: Node, endNode: Node;

        if (activePath === 'PRIMARY') {
          p.color = '#3b82f6';
          if (p.progress < 0.5) {
            startNode = getNode('S1');
            endNode = getNode('S2');
            const localProgress = p.progress / 0.5;
            p.x = startNode.x + (endNode.x - startNode.x) * localProgress;
            p.y = startNode.y + (endNode.y - startNode.y) * localProgress;
          } else {
            startNode = getNode('S2');
            endNode = getNode('H3');
            const localProgress = (p.progress - 0.5) / 0.5;
            p.x = startNode.x + (endNode.x - startNode.x) * localProgress;
            p.y = startNode.y + (endNode.y - startNode.y) * localProgress;
          }
        } else {
          p.color = '#f59e0b';
          if (p.progress < 0.5) {
            startNode = getNode('S1');
            endNode = getNode('S3');
            const localProgress = p.progress / 0.5;
            p.x = startNode.x + (endNode.x - startNode.x) * localProgress;
            p.y = startNode.y + (endNode.y - startNode.y) * localProgress;
          } else {
            startNode = getNode('S3');
            endNode = getNode('H3');
            const localProgress = (p.progress - 0.5) / 0.5;
            p.x = startNode.x + (endNode.x - startNode.x) * localProgress;
            p.y = startNode.y + (endNode.y - startNode.y) * localProgress;
          }
        }

        ctx.beginPath();
        ctx.arc(p.x, p.y, 4, 0, Math.PI * 2);
        ctx.fillStyle = p.color;
        ctx.shadowBlur = 10;
        ctx.shadowColor = p.color;
        ctx.fill();
        ctx.shadowBlur = 0;
      });

      // 3. Draw Nodes
      nodes.forEach(node => {
        ctx.beginPath();
        if (node.type === 'host') {
          ctx.arc(node.x, node.y, 14, 0, Math.PI * 2);
          ctx.fillStyle = node.id === 'H2' && bandwidth > 60 ? '#f43f5e' : '#1e293b';
          ctx.strokeStyle = node.id === 'H2' && bandwidth > 60 ? '#f43f5e' : '#64748b';
        } else if (node.type === 'switch') {
          ctx.arc(node.x, node.y, 18, 0, Math.PI * 2);
          ctx.fillStyle = '#0f172a';
          if (node.id === 'S1') ctx.strokeStyle = '#3b82f6';
          else if (node.id === 'S2') ctx.strokeStyle = activePath === 'PRIMARY' ? '#3b82f6' : '#64748b';
          else ctx.strokeStyle = activePath === 'BACKUP' ? '#f59e0b' : '#64748b';
        } else {
          // Server
          ctx.rect(node.x - 16, node.y - 16, 32, 32);
          ctx.fillStyle = '#10b981';
          ctx.strokeStyle = '#34d399';
        }

        ctx.lineWidth = 3;
        ctx.fill();
        ctx.stroke();

        // Node Label
        ctx.font = '11px sans-serif';
        ctx.fillStyle = '#e2e8f0';
        ctx.textAlign = 'center';
        ctx.fillText(node.label, node.x, node.y + 32);
      });

      // 4. Path Load Status Overlays
      ctx.font = 'bold 11px sans-serif';
      ctx.fillStyle = activePath === 'PRIMARY' ? '#60a5fa' : '#94a3b8';
      ctx.fillText(`Load: ${primaryLoad}%`, width * 0.62, height * 0.25 - 26);

      ctx.fillStyle = activePath === 'BACKUP' ? '#fbbf24' : '#94a3b8';
      ctx.fillText(`Load: ${backupLoad}%`, width * 0.62, height * 0.75 + 38);

      animationFrameId = requestAnimationFrame(render);
    };

    render();

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, [activePath, activePolicy, primaryLoad, backupLoad, bandwidth]);

  return (
    <div className="glass-panel p-4 rounded-xl border border-gray-800 flex flex-col h-full">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-bold text-gray-200 flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-pulse" />
          SDN Network Topology & Live Flow Particle Stream
        </h2>
        <span className="text-xs text-gray-400">
          Tuyến hiện tại: <strong className={activePath === 'PRIMARY' ? 'text-blue-400' : 'text-amber-400'}>{activePath} PATH</strong>
        </span>
      </div>

      <div className="relative flex-1 min-h-[300px] w-full rounded-lg overflow-hidden bg-slate-950/60 border border-gray-800/80">
        <canvas
          ref={canvasRef}
          width={700}
          height={320}
          className="w-full h-full object-contain"
        />
      </div>
    </div>
  );
};
