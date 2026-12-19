import {
  TopologyLink,
  ActiveFlowPath,
  TopologyData,
} from '@/types/network';
import { PositionedNode, RenderedZone, Particle, HoverInfo, NodePosition } from './types';

function parseCapacityMbps(capacity: string | null | undefined): number | null {
  if (!capacity) return null;
  const capStr = capacity.toUpperCase().trim();
  const num = parseFloat(capStr);
  if (Number.isNaN(num) || num <= 0) return null;
  if (capStr.includes('G')) return num * 1000.0;
  if (capStr.includes('M')) return num;
  return num;
}

function normalizeDpid(val: string | null | undefined): string | null {
  if (!val) return null;
  const clean = String(val).toLowerCase().trim().replace(/^0x/, '');
  if (!/^[0-9a-f]+$/.test(clean)) return null;
  return clean.replace(/^0+/, '') || '0';
}

function nodeMatchesIdentifier(node: PositionedNode, identifier: string): boolean {
  const cleanId = String(identifier).toLowerCase().trim();
  if (node.id.toLowerCase().trim() === cleanId) return true;
  if (node.dpid) {
    if (node.dpid.toLowerCase().trim() === cleanId) return true;
    const nodeDpidNorm = normalizeDpid(node.dpid);
    const idDpidNorm = normalizeDpid(cleanId);
    if (nodeDpidNorm !== null && idDpidNorm !== null && nodeDpidNorm === idDpidNorm) {
      return true;
    }
  }
  return false;
}

export function getNodePixelPosition(
  id: string,
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number
): NodePosition {
  const n = positionedNodes.find(item => nodeMatchesIdentifier(item, id));
  if (!n) return { x: 0, y: 0 };
  return { x: n.x * canvasWidth, y: n.y * canvasHeight };
}

export function isLinkInActiveFlow(
  link: TopologyLink,
  activeFlowPaths: ActiveFlowPath[]
): { inFlow: boolean; flowColor?: string; isSteered?: boolean } {
  if (!activeFlowPaths || activeFlowPaths.length === 0) {
    return { inFlow: false };
  }

  const srcNorm = link.source.toLowerCase().trim();
  const tgtNorm = link.target.toLowerCase().trim();

  for (const flow of activeFlowPaths) {
    const isSteered = flow.routing_state === 'STEERED' || flow.state === 'STEERED_PATH';
    const flowColor = flow.highlight_color || undefined;

    if (flow.links && Array.isArray(flow.links)) {
      for (const step of flow.links) {
        const fromNorm = step.from.toLowerCase().trim();
        const toNorm = step.to.toLowerCase().trim();

        const matchDirect = srcNorm === fromNorm && tgtNorm === toNorm;
        const matchReverse = srcNorm === toNorm && tgtNorm === fromNorm;

        if (matchDirect || matchReverse) {
          return { inFlow: true, flowColor, isSteered };
        }
      }
    }

    if (flow.path_nodes && Array.isArray(flow.path_nodes)) {
      for (let i = 0; i < flow.path_nodes.length - 1; i++) {
        const pA = flow.path_nodes[i].toLowerCase().trim();
        const pB = flow.path_nodes[i + 1].toLowerCase().trim();

        const matchDirect = srcNorm === pA && tgtNorm === pB;
        const matchReverse = srcNorm === pB && tgtNorm === pA;

        if (matchDirect || matchReverse) {
          return { inFlow: true, flowColor, isSteered };
        }
      }
    }
  }

  return { inFlow: false };
}

export function drawTextWithHalo(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  color: string,
  haloColor: string,
  align: CanvasTextAlign = 'left',
  font = 'bold 9.5px sans-serif'
) {
  ctx.font = font;
  ctx.textAlign = align;
  ctx.lineWidth = 3;
  ctx.strokeStyle = haloColor;
  ctx.lineJoin = 'round';
  ctx.strokeText(text, x, y);
  ctx.fillStyle = color;
  ctx.fillText(text, x, y);
}

export function drawZones(
  ctx: CanvasRenderingContext2D,
  renderedZones: RenderedZone[],
  canvasWidth: number,
  canvasHeight: number,
  textHaloColor: string,
  isLightMode: boolean
) {
  renderedZones.forEach(z => {
    const zx = z.rect[0] * canvasWidth;
    const zy = z.rect[1] * canvasHeight;
    const zw = z.rect[2] * canvasWidth;
    const zh = z.rect[3] * canvasHeight;

    ctx.fillStyle = z.color;
    ctx.strokeStyle = z.stroke;
    ctx.lineWidth = isLightMode ? 1.5 : 1;
    ctx.beginPath();
    ctx.roundRect(zx, zy, zw, zh, 8);
    ctx.fill();
    ctx.stroke();

    drawTextWithHalo(ctx, z.name, zx + 8, zy + 14, z.titleColor, textHaloColor, 'left', 'bold 10px sans-serif');
  });
}

export function drawLinks(
  ctx: CanvasRenderingContext2D,
  currentLinks: TopologyLink[],
  activeFlowPaths: ActiveFlowPath[],
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number,
  internalTopology: TopologyData,
  isLightMode: boolean,
  thresholdRatio?: number | null
) {
  currentLinks.forEach(link => {
    const p1 = getNodePixelPosition(link.source, positionedNodes, canvasWidth, canvasHeight);
    const p2 = getNodePixelPosition(link.target, positionedNodes, canvasWidth, canvasHeight);

    if (p1.x === 0 && p1.y === 0 && p2.x === 0 && p2.y === 0) return;

    const capMbps = parseCapacityMbps(link.capacity);
    const traffic = typeof link.current_traffic_mbps === 'number' ? link.current_traffic_mbps : 0;
    const utilization = capMbps !== null && capMbps > 0 ? traffic / capMbps : 0;
    const isDown = link.discovery_status === 'DOWN';
    const isStale = Boolean(internalTopology.is_stale && traffic === 0);
    const isCongested = Boolean(
      link.is_congested || (thresholdRatio != null && capMbps !== null && utilization >= thresholdRatio)
    );

    const { inFlow, flowColor, isSteered } = isLinkInActiveFlow(link, activeFlowPaths);

    let strokeColor = isLightMode ? '#94a3b8' : '#64748b';
    let lineWidth = 1.5;
    let lineDash: number[] = [];
    let isGlow = false;
    let glowColor = '';
    const isUnconfigured = link.is_unconfigured === true || link.discovery_status === 'FALLBACK_DEFAULT';

    if (isDown) {
      strokeColor = '#ef4444';
      lineWidth = 2.5;
      lineDash = [6, 4];
    } else if (isUnconfigured) {
      strokeColor = '#f59e0b';
      lineWidth = 2.0;
      lineDash = [5, 4];
      isGlow = true;
      glowColor = '#f59e0b';
    } else if (isStale) {
      strokeColor = isLightMode ? '#94a3b8' : '#475569';
      lineWidth = 1.5;
      lineDash = [2, 3];
    } else if (isCongested) {
      strokeColor = '#ef4444';
      lineWidth = 3.5;
      isGlow = true;
      glowColor = '#ef4444';
    } else if (inFlow) {
      if (traffic > 0) {
        strokeColor = flowColor ?? (isSteered ? '#f97316' : '#3b82f6');
        lineWidth = 2.8;
        isGlow = true;
        glowColor = strokeColor;
      } else {
        strokeColor = isLightMode ? '#0284c7' : '#38bdf8';
        lineWidth = 2.0;
        isGlow = true;
        glowColor = isLightMode ? 'rgba(2, 132, 199, 0.4)' : 'rgba(56, 189, 248, 0.4)';
      }
    } else if (traffic > 0) {
      strokeColor = '#3b82f6';
      lineWidth = 2.2;
      isGlow = true;
      glowColor = '#3b82f6';
    } else {
      strokeColor = isLightMode ? 'rgba(148, 163, 184, 0.75)' : 'rgba(100, 116, 139, 0.40)';
      lineWidth = 1.5;
      lineDash = [];
    }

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
    ctx.setLineDash([]);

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

    if (link.capacity) {
      const midX = (p1.x + p2.x) / 2;
      const midY = (p1.y + p2.y) / 2;
      const capLabel = isUnconfigured ? `⚠️ ${link.capacity}` : link.capacity;

      let text = capLabel;
      if (traffic > 0) {
        text = `${traffic}M / ${capLabel}`;
      } else if (inFlow) {
        text = `0.0M / ${capLabel}`;
      }

      ctx.font = 'bold 9px sans-serif';
      const textWidth = ctx.measureText(text).width;
      const badgeWidth = textWidth + 8;
      const badgeHeight = 13;
      const badgeX = midX - badgeWidth / 2;
      const badgeY = midY - badgeHeight / 2;

      ctx.fillStyle = isLightMode ? '#ffffff' : '#020617';
      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = inFlow ? 1.5 : 1;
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
}

export function drawParticles(
  ctx: CanvasRenderingContext2D,
  particles: Particle[],
  currentLinks: TopologyLink[],
  activeFlowPaths: ActiveFlowPath[],
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number,
  thresholdRatio?: number | null
) {
  const flowActiveLinks = currentLinks.filter(l => {
    const { inFlow } = isLinkInActiveFlow(l, activeFlowPaths);
    return inFlow && l.discovery_status !== 'DOWN' && l.current_traffic_mbps > 0;
  });

  const trafficLinks = currentLinks.filter(
    l => l.discovery_status !== 'DOWN' && l.current_traffic_mbps > 0
  );

  const candidateLinks = flowActiveLinks.length > 0 ? flowActiveLinks : trafficLinks;
  if (candidateLinks.length === 0) return;

  particles.forEach((p, idx) => {
    const lk = candidateLinks[idx % candidateLinks.length];
    const p1 = getNodePixelPosition(lk.source, positionedNodes, canvasWidth, canvasHeight);
    const p2 = getNodePixelPosition(lk.target, positionedNodes, canvasWidth, canvasHeight);
    if (p1.x === 0 && p1.y === 0 && p2.x === 0 && p2.y === 0) return;

    const traffic = lk.current_traffic_mbps;
    const cap = parseCapacityMbps(lk.capacity);
    const util = cap !== null && cap > 0 ? traffic / cap : 0;

    p.progress += p.speed * (1 + Math.min(2, util * 1.5));
    if (p.progress >= 1.0) {
      p.progress = 0;
    }

    const currentX = p1.x + (p2.x - p1.x) * p.progress;
    const currentY = p1.y + (p2.y - p1.y) * p.progress;

    const isWarning = thresholdRatio != null && cap !== null && util >= thresholdRatio;
    const particleColor = lk.is_congested ? '#ef4444' : isWarning ? '#f59e0b' : '#3b82f6';

    ctx.beginPath();
    ctx.arc(currentX, currentY, p.size, 0, Math.PI * 2);
    ctx.fillStyle = particleColor;
    ctx.shadowBlur = 6;
    ctx.shadowColor = particleColor;
    ctx.fill();
    ctx.shadowBlur = 0;
  });
}

export function drawNodes(
  ctx: CanvasRenderingContext2D,
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number,
  activePathId: string | null | undefined,
  activeFlowPaths: ActiveFlowPath[],
  hoveredNode: HoverInfo | null,
  textHaloColor: string,
  isLightMode: boolean
) {
  const activeFlowNodeIds = new Set<string>();
  activeFlowPaths.forEach(fp => {
    fp.path_nodes?.forEach(id => activeFlowNodeIds.add(id.toLowerCase()));
    fp.links?.forEach(l => {
      activeFlowNodeIds.add(l.from.toLowerCase());
      activeFlowNodeIds.add(l.to.toLowerCase());
    });
  });

  positionedNodes.forEach(node => {
    const nx = node.x * canvasWidth;
    const ny = node.y * canvasHeight;
    const isHovered = hoveredNode?.node.id === node.id;
    const isNodeActive =
      activeFlowNodeIds.has(node.id.toLowerCase()) ||
      (activePathId != null && nodeMatchesIdentifier(node, activePathId));

    // Structural sizing without device-name or Multi-WAN framing (Principle XI.5 & XI.6)
    const isSwitch = Boolean(node.dpid);
    const radius = node.is_critical ? 10 : isSwitch ? 8 : 6;
    let fillColor = isLightMode ? '#2563eb' : '#0f172a';
    let strokeColor = isLightMode ? '#1d4ed8' : '#64748b';

    if (node.status === 'offline') {
      fillColor = isLightMode ? '#fee2e2' : '#450a0a';
      strokeColor = '#ef4444';
    } else if (node.color_hex) {
      strokeColor = node.color_hex;
      fillColor = isLightMode ? node.color_hex : '#0f172a';
    } else if (isNodeActive) {
      strokeColor = '#3b82f6';
    }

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
    }

    ctx.beginPath();
    ctx.arc(nx, ny, radius, 0, Math.PI * 2);
    ctx.fillStyle = fillColor;
    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = isHovered ? 2.5 : isLightMode ? 2 : 1.5;
    ctx.fill();
    ctx.stroke();
    ctx.shadowBlur = 0;

    const labelColor = isHovered
      ? isLightMode ? '#0284c7' : '#ffffff'
      : isLightMode ? '#0f172a' : '#cbd5e1';

    const labelText = node.is_unconfigured ? `⚠️ ${node.label}` : node.label;
    drawTextWithHalo(ctx, labelText, nx, ny + radius + 11, labelColor, textHaloColor, 'center');
  });
}
