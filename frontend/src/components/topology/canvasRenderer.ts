import {
  TopologyLink,
  ActiveFlowPath,
  TopologyData,
} from '@/lib/defaultTopology';
import { PositionedNode, RenderedZone, Particle, HoverInfo, NodePosition } from './types';

/**
 * Tra cứu tọa độ pixel của một node trên Canvas (chuẩn hóa s14, 14, DPID hex)
 */
export function getNodePixelPosition(
  id: string,
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number
): NodePosition {
  const cleanId = String(id).toLowerCase().trim();
  const n = positionedNodes.find(item => {
    const itemId = item.id.toLowerCase().trim();
    if (itemId === cleanId) return true;
    if (cleanId.startsWith('s') && itemId === cleanId.substring(1)) return true;
    if (itemId.startsWith('s') && cleanId === itemId.substring(1)) return true;
    if (item.dpid) {
      const dClean = item.dpid.toLowerCase().trim();
      if (dClean === cleanId || dClean.endsWith(cleanId)) return true;
      const stripped = dClean.replace(/^0+/, '') || '0';
      if (stripped === cleanId || `s${stripped}` === cleanId) return true;
    }
    return false;
  });
  if (!n) return { x: 0, y: 0 };
  return { x: n.x * canvasWidth, y: n.y * canvasHeight };
}

/**
 * Kiểm tra xem một liên kết có thuộc tuyến đường đang kích hoạt (Active Flow Route) hay không
 */
export function isLinkInActiveFlow(
  link: TopologyLink,
  activeFlowPaths: ActiveFlowPath[]
): { inFlow: boolean; flowColor?: string; isBackup?: boolean } {
  if (!activeFlowPaths || activeFlowPaths.length === 0) {
    return { inFlow: false };
  }

  const srcNorm = link.source.toLowerCase().trim();
  const tgtNorm = link.target.toLowerCase().trim();

  const normalizeId = (id: string) => {
    const s = id.toLowerCase().trim();
    return s.startsWith('s') ? s.substring(1) : s;
  };

  const srcNum = normalizeId(srcNorm);
  const tgtNum = normalizeId(tgtNorm);

  for (const flow of activeFlowPaths) {
    const isBackup = flow.state === 'REROUTED_BACKUP' || flow.flow_id.includes('backup');
    const flowColor = flow.highlight_color || (isBackup ? '#f59e0b' : '#3b82f6');

    // 1. Kiểm tra qua mảng flow.links [{ from, to }]
    if (flow.links && Array.isArray(flow.links)) {
      for (const step of flow.links) {
        const fromNorm = step.from.toLowerCase().trim();
        const toNorm = step.to.toLowerCase().trim();
        const fromNum = normalizeId(fromNorm);
        const toNum = normalizeId(toNorm);

        const matchDirect =
          (srcNorm === fromNorm && tgtNorm === toNorm) ||
          (srcNum === fromNum && tgtNum === toNum);
        const matchReverse =
          (srcNorm === toNorm && tgtNorm === fromNorm) ||
          (srcNum === toNum && tgtNum === fromNum);

        if (matchDirect || matchReverse) {
          return { inFlow: true, flowColor, isBackup };
        }
      }
    }

    // 2. Kiểm tra qua mảng flow.path_nodes nếu có
    const pathNodes = (flow as any).path_nodes as string[] | undefined;
    if (pathNodes && Array.isArray(pathNodes)) {
      for (let i = 0; i < pathNodes.length - 1; i++) {
        const pA = pathNodes[i].toLowerCase().trim();
        const pB = pathNodes[i + 1].toLowerCase().trim();
        const pANum = normalizeId(pA);
        const pBNum = normalizeId(pB);

        const matchDirect =
          (srcNorm === pA && tgtNorm === pB) ||
          (srcNum === pANum && tgtNum === pBNum);
        const matchReverse =
          (srcNorm === pB && tgtNorm === pA) ||
          (srcNum === pBNum && tgtNum === pANum);

        if (matchDirect || matchReverse) {
          return { inFlow: true, flowColor, isBackup };
        }
      }
    }
  }

  return { inFlow: false };
}

/**
 * Vẽ chữ có viền sáng (Text with Halo) để tương phản cao trên Canvas
 */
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

/**
 * 1. VẼ CÁC VÙNG PHÂN KHU (ZONE BOUNDING BOXES)
 */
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

    // Tiêu đề vùng
    drawTextWithHalo(ctx, z.name, zx + 8, zy + 14, z.titleColor, textHaloColor, 'left', 'bold 10px sans-serif');
  });
}

/**
 * 2. VẼ CÁC LIÊN KẾT ĐỒ THỊ (TOPOLOGY LINKS)
 * ĐÃ KHẮC PHỤC TRIỆT ĐỂ BUG 5:
 * - Tách bạch Tuyến định tuyến (Active Route) và Tải lưu lượng (Telemetry Load).
 * - Mọi link trong activeFlowPaths luôn được làm nổi bật (kể cả khi traffic = 0), không bị biến mất hay rơi vào IDLE mờ tịt.
 * - Hiển thị dung lượng và lưu lượng linh hoạt không còn phụ thuộc cứng vào ngưỡng > 0.1 Mbps.
 */
export function drawLinks(
  ctx: CanvasRenderingContext2D,
  currentLinks: TopologyLink[],
  activeFlowPaths: ActiveFlowPath[],
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number,
  internalTopology: TopologyData,
  isLightMode: boolean
) {
  currentLinks.forEach(link => {
    const p1 = getNodePixelPosition(link.source, positionedNodes, canvasWidth, canvasHeight);
    const p2 = getNodePixelPosition(link.target, positionedNodes, canvasWidth, canvasHeight);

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

    // Kiểm tra liên kết có nằm trên tuyến Controller đã thiết lập không (Giải quyết BUG 5)
    const { inFlow, flowColor, isBackup } = isLinkInActiveFlow(link, activeFlowPaths);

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
    } else if (inFlow) {
      // [BUG 5 FIX]: Link thuộc Active Route do Ryu Controller thiết lập
      if (traffic > 0.05 || utilization > 0.005) {
        // Có lưu lượng đang truyền (kể cả ping/dns)
        strokeColor = flowColor || (isBackup ? '#f59e0b' : '#3b82f6');
        lineWidth = 2.8;
        isGlow = true;
        glowColor = strokeColor;
      } else {
        // Tuyến đã cài đặt nhưng đang ở trạng thái sẵn sàng (Ready/Idle Route)
        strokeColor = isLightMode ? '#0284c7' : '#38bdf8';
        lineWidth = 2.0;
        isGlow = true;
        glowColor = isLightMode ? 'rgba(2, 132, 199, 0.4)' : 'rgba(56, 189, 248, 0.4)';
      }
    } else if (traffic > 0.05 || utilization > 0.005) {
      // Link có lưu lượng nền nhưng không nằm trong primary active route
      strokeColor = '#3b82f6';
      lineWidth = 2.2;
      isGlow = true;
      glowColor = '#3b82f6';
    } else {
      // IDLE: UP • negligible measured traffic
      strokeColor = isLightMode ? 'rgba(148, 163, 184, 0.75)' : 'rgba(100, 116, 139, 0.40)';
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

    // 3. Huy hiệu dung lượng danh định & lưu lượng thực tế (Link Capacity Badge)
    if (link.capacity && (link.capacity.includes('M') || link.capacity.includes('G'))) {
      const midX = (p1.x + p2.x) / 2;
      const midY = (p1.y + p2.y) / 2;
      const capLabel = isUnconfigured ? `⚠️ ${link.capacity}` : link.capacity;

      // [BUG 5 FIX]: Hiển thị băng thông rõ ràng nếu có tải hoặc đang nằm trên tuyến tích cực
      let text = capLabel;
      if (traffic > 0.05) {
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

/**
 * 3. VẼ HẠT LƯU LƯỢNG ĐỘNG (FLOW PARTICLES)
 * Ưu tiên chạy dọc theo các liên kết thuộc Active Flow Route hoặc có lưu lượng thực tế
 */
export function drawParticles(
  ctx: CanvasRenderingContext2D,
  particles: Particle[],
  currentLinks: TopologyLink[],
  activeFlowPaths: ActiveFlowPath[],
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number
) {
  // Ưu tiên 1: Link nằm trên Active Route
  const flowActiveLinks = currentLinks.filter(l => {
    const { inFlow } = isLinkInActiveFlow(l, activeFlowPaths);
    return inFlow;
  });

  // Ưu tiên 2: Link có lưu lượng thực tế đo đạc được
  const trafficLinks = currentLinks.filter(l => (l.current_traffic_mbps || 0) > 0.05);

  // Tập hợp link để hạt di chuyển
  const candidateLinks = flowActiveLinks.length > 0 ? flowActiveLinks : trafficLinks;
  if (candidateLinks.length === 0) return;

  particles.forEach((p, idx) => {
    const lk = candidateLinks[idx % candidateLinks.length];
    const p1 = getNodePixelPosition(lk.source, positionedNodes, canvasWidth, canvasHeight);
    const p2 = getNodePixelPosition(lk.target, positionedNodes, canvasWidth, canvasHeight);
    if (p1.x === 0 && p1.y === 0 && p2.x === 0 && p2.y === 0) return;

    p.progress += p.speed * ((lk.current_traffic_mbps || 10) > 60 ? 1.8 : 1.0);
    if (p.progress >= 1.0) {
      p.progress = 0;
    }

    const currentX = p1.x + (p2.x - p1.x) * p.progress;
    const currentY = p1.y + (p2.y - p1.y) * p.progress;

    let cap = 100.0;
    if (lk.capacity?.includes('G')) {
      cap = (parseFloat(lk.capacity) || 1.0) * 1000.0;
    } else if (lk.capacity?.includes('M')) {
      cap = parseFloat(lk.capacity) || 100.0;
    }
    const util = (lk.current_traffic_mbps || 0) / cap;
    const particleColor = util >= 0.85 ? '#ef4444' : util >= 0.70 ? '#f59e0b' : '#3b82f6';

    ctx.beginPath();
    ctx.arc(currentX, currentY, p.size, 0, Math.PI * 2);
    ctx.fillStyle = particleColor;
    ctx.shadowBlur = 6;
    ctx.shadowColor = particleColor;
    ctx.fill();
    ctx.shadowBlur = 0;
  });
}

/**
 * 4. VẼ CÁC THIẾT BỊ MẠNG (NODES & ZERO-CONFIG FALLBACK INDICATION)
 */
export function drawNodes(
  ctx: CanvasRenderingContext2D,
  positionedNodes: PositionedNode[],
  canvasWidth: number,
  canvasHeight: number,
  activePath: string,
  hoveredNode: HoverInfo | null,
  isSpikeActive: boolean,
  textHaloColor: string,
  isLightMode: boolean
) {
  positionedNodes.forEach(node => {
    const nx = node.x * canvasWidth;
    const ny = node.y * canvasHeight;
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
      const isSelected =
        (activePath === 'BACKUP' && node.id.includes('17')) ||
        (activePath === 'PRIMARY' && (node.id.includes('16') || node.id.includes('15')));
      fillColor = isSelected
        ? activePath === 'BACKUP'
          ? (isLightMode ? '#d97706' : '#78350f')
          : (isLightMode ? '#2563eb' : '#1e3a8a')
        : (isLightMode ? '#64748b' : '#1e293b');
      strokeColor = isSelected
        ? activePath === 'BACKUP'
          ? (isLightMode ? '#b45309' : '#f59e0b')
          : (isLightMode ? '#1d4ed8' : '#3b82f6')
        : (isLightMode ? '#475569' : '#475569');
    } else if (node.type === 'server') {
      radius = 9;
      fillColor = isLightMode ? '#059669' : '#022c22';
      strokeColor = isLightMode ? '#047857' : '#34d399';
    }

    // Tùy biến màu sắc động nếu thiết bị được khai báo color_hex trong topology_metadata.json
    if (node.color_hex && !isSpikeNode) {
      strokeColor = node.color_hex;
      fillColor = isLightMode ? node.color_hex : '#0f172a';
    }

    // Thiết bị chưa cấu hình hiển thị vòng tròn viền đứt nét màu hổ phách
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

    if (node.zone === 'REMOTE_A' || node.zone === 'REMOTE_B' || (node.zone === 'DMZ' && node.type === 'host')) {
      drawTextWithHalo(ctx, labelText, nx - radius - 5, ny + 3, labelColor, textHaloColor, 'right');
    } else if (node.zone === 'DATA_CENTER' && (node.type === 'server' || node.type === 'host')) {
      drawTextWithHalo(ctx, labelText, nx + radius + 5, ny + 3, labelColor, textHaloColor, 'left');
    } else if (node.zone === 'WAN') {
      drawTextWithHalo(ctx, labelText, nx, ny + radius + 11, labelColor, textHaloColor, 'center');
    } else if (node.zone === 'MAIN_OFFICE' && node.type === 'host') {
      drawTextWithHalo(ctx, labelText, nx - radius - 5, ny + 3, labelColor, textHaloColor, 'right');
    } else if (node.id === 's5') {
      drawTextWithHalo(ctx, labelText, nx, ny - radius - 5, labelColor, textHaloColor, 'center');
    } else {
      drawTextWithHalo(ctx, labelText, nx, ny + radius + 10, labelColor, textHaloColor, 'center');
    }
  });
}
