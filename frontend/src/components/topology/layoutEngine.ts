import { TopologyNode, TopologyZone } from '@/lib/defaultTopology';
import { PositionedNode, RenderedZone } from './types';

/**
 * Chuyển đổi mã màu Hex (#rrggbb) sang định dạng rgba(r, g, b, alpha)
 */
export function hexToRgba(hex: string, alpha: number): string {
  const cleanHex = hex.replace('#', '').trim();
  let r = 59, g = 130, b = 246; // Fallback màu xanh mặc định nếu mã hex không hợp lệ
  if (cleanHex.length === 3) {
    r = parseInt(cleanHex[0] + cleanHex[0], 16);
    g = parseInt(cleanHex[1] + cleanHex[1], 16);
    b = parseInt(cleanHex[2] + cleanHex[2], 16);
  } else if (cleanHex.length === 6) {
    r = parseInt(cleanHex.substring(0, 2), 16);
    g = parseInt(cleanHex.substring(2, 4), 16);
    b = parseInt(cleanHex.substring(4, 6), 16);
  }
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/**
 * Trích xuất màu sắc và tiêu đề động cho Phân vùng (Zone) từ dữ liệu TopologyZone
 * Đảm bảo 100% Single Source of Truth từ topology_metadata.json
 */
export function resolveZoneStyle(
  zoneId: string,
  zones: TopologyZone[],
  defaultFallbackHex: string,
  defaultName: string,
  isLightMode: boolean
): { color: string; stroke: string; titleColor: string; name: string } {
  const found = zones.find(z => z.id === zoneId);
  const hex = found?.color_hex || defaultFallbackHex;
  const name = found?.name ? found.name.toUpperCase() : defaultName;

  return {
    name,
    color: hexToRgba(hex, isLightMode ? 0.04 : 0.05),
    stroke: hexToRgba(hex, isLightMode ? 0.45 : 0.25),
    titleColor: hex,
  };
}

/**
 * Thuật toán tính toán bố cục tự động theo phân vùng (Zone-Constrained Auto-Layout Engine)
 * Tự động định vị và phân bổ các node theo:
 * 1. Gom nhóm theo Zone.
 * 2. Xác định khung dải (Bounding Rect) cho từng Zone dựa trên thứ tự logic (order).
 * 3. Chia các sub-column cho Host (trái), Switch/Core (giữa), Server/DC (phải).
 * 4. Rải đều hàng dọc: Delta Y = ZoneHeight / (N + 1), node i có Y = Ymin + i * Delta Y.
 * 5. Xếp thiết bị UNASSIGNED (chưa cấu hình) vào vùng đệm riêng biệt với viền cảnh báo.
 */
export function computeDynamicLayout(
  nodes: TopologyNode[],
  zones: TopologyZone[],
  _displayWidth: number,
  _displayHeight: number,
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
    // Toàn bộ màu sắc và nhãn được resolve động từ zones (nguồn: topology_metadata.json)
    // -------------------------------------------------------------------------

    // 1. DMZ / Internet Edge (order 1)
    if (nodesByZone['DMZ']) {
      const dmzNodes = nodesByZone['DMZ'];
      const rect: [number, number, number, number] = [0.015, 0.02, 0.49, 0.22];
      const style = resolveZoneStyle('DMZ', zones, '#06b6d4', 'DMZ / INTERNET EDGE', isLightMode);

      renderedZones.push({
        id: 'DMZ',
        name: style.name,
        rect,
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
      });

      const hosts = dmzNodes.filter(n => n.type === 'host');
      const switches = dmzNodes.filter(n => n.type !== 'host');

      // Sort hosts: ext_usr first, ext_traf second
      hosts.sort((a, b) => a.id.localeCompare(b.id));
      hosts.forEach((h, i) => {
        positionedNodes.push({
          ...h,
          x: 0.07,
          y: i === 0 ? 0.08 : 0.17,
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
      const style = resolveZoneStyle('REMOTE_A', zones, '#10b981', 'REMOTE SITE A', isLightMode);

      renderedZones.push({
        id: 'REMOTE_A',
        name: style.name,
        rect,
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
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
      const style = resolveZoneStyle('REMOTE_B', zones, '#a855f7', 'REMOTE SITE B', isLightMode);

      renderedZones.push({
        id: 'REMOTE_B',
        name: style.name,
        rect,
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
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
      const style = resolveZoneStyle('WAN', zones, '#f59e0b', 'SDN MULTIPATH WAN', isLightMode);

      renderedZones.push({
        id: 'WAN',
        name: style.name,
        rect,
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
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
      const style = resolveZoneStyle('MAIN_OFFICE', zones, '#6366f1', 'MAIN OFFICE LAN', isLightMode);

      renderedZones.push({
        id: 'MAIN_OFFICE',
        name: style.name,
        rect,
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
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
      const style = resolveZoneStyle('DATA_CENTER', zones, '#3b82f6', 'DATA CENTER', isLightMode);

      renderedZones.push({
        id: 'DATA_CENTER',
        name: style.name,
        rect,
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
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
      const style = resolveZoneStyle('UNASSIGNED', zones, '#64748b', '⚠️ DISCOVERED / UNASSIGNED DEVICES', isLightMode);

      renderedZones.push({
        id: 'UNASSIGNED',
        name: style.name,
        rect,
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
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
        return found || { id: k, name: k, order: 99, color: 'gray', color_hex: '#64748b' };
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

      const style = resolveZoneStyle(z.id, zones, z.color_hex || '#3b82f6', z.name.toUpperCase(), isLightMode);

      renderedZones.push({
        id: z.id,
        name: style.name,
        rect: [zx, zy, zw, zh],
        color: style.color,
        stroke: style.stroke,
        titleColor: style.titleColor,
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
