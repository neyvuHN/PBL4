import { TopologyNode, TopologyZone } from '@/types/network';
import { PositionedNode, RenderedZone } from './types';

/**
 * Strictly parse 3- or 6-digit Hex (#rrggbb) into rgba(r, g, b, alpha).
 * Fails fast on malformed hex instead of silently substituting a fake color (Principle VIII.2).
 */
export function hexToRgba(hex: string, alpha: number): string {
  const cleanHex = hex.replace('#', '').trim();
  if (!/^([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(cleanHex)) {
    throw new Error(`[TopologyLayout ERROR] Invalid hex color '${hex}'`);
  }

  let r: number;
  let g: number;
  let b: number;

  if (cleanHex.length === 3) {
    r = parseInt(cleanHex[0] + cleanHex[0], 16);
    g = parseInt(cleanHex[1] + cleanHex[1], 16);
    b = parseInt(cleanHex[2] + cleanHex[2], 16);
  } else {
    r = parseInt(cleanHex.substring(0, 2), 16);
    g = parseInt(cleanHex.substring(2, 4), 16);
    b = parseInt(cleanHex.substring(4, 6), 16);
  }

  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function resolveZoneStyle(
  zoneId: string,
  zones: TopologyZone[],
  isLightMode: boolean
): { color: string | null; stroke: string | null; titleColor: string | null; name: string; missingMetadata: boolean } {
  const found = zones.find(z => z.id === zoneId);
  const hex = found?.color_hex;
  if (!found || !hex) {
    console.error(
      `[TopologyLayout ERROR] Zone '${zoneId}' is missing authoritative 'color_hex' metadata in zones[].`
    );
    return {
      name: `${zoneId.toUpperCase()} (MISSING METADATA)`,
      color: null,
      stroke: null,
      titleColor: null,
      missingMetadata: true,
    };
  }

  try {
    return {
      name: found.name.toUpperCase(),
      color: hexToRgba(hex, isLightMode ? 0.04 : 0.05),
      stroke: hexToRgba(hex, isLightMode ? 0.45 : 0.25),
      titleColor: hex,
      missingMetadata: false,
    };
  } catch (err) {
    console.error(`[TopologyLayout ERROR] Invalid color_hex for zone '${zoneId}':`, err);
    return {
      name: `${found.name.toUpperCase()} (INVALID COLOR)`,
      color: null,
      stroke: null,
      titleColor: null,
      missingMetadata: true,
    };
  }
}

/**
 * 100% Topology-Agnostic Zone & Tier Multi-Column Auto-Layout Engine (Principle XI).
 * Zero hardcoded switch IDs, host names, or silent metadata fallbacks.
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

  if (!nodes || nodes.length === 0) {
    return { positionedNodes, renderedZones };
  }

  const nodesByZone: Record<string, TopologyNode[]> = {};
  nodes.forEach(node => {
    if (!node.zone) {
      console.error(`[TopologyLayout ERROR] Node '${node.id}' is missing required 'zone' attribute.`);
    }
    const zoneKey = node.zone || 'MISSING_ZONE';
    if (!nodesByZone[zoneKey]) {
      nodesByZone[zoneKey] = [];
    }
    nodesByZone[zoneKey].push(node);
  });

  const activeZoneKeys = Object.keys(nodesByZone);
  const sortedZones = activeZoneKeys
    .map(k => {
      const found = zones.find(z => z.id === k);
      return found ?? { id: k, name: k, order: Number.MAX_SAFE_INTEGER, color: '' };
    })
    .sort((a, b) => a.order - b.order);

  const totalCols = Math.max(1, sortedZones.length);
  const colWidth = 0.96 / totalCols;

  sortedZones.forEach((z, colIdx) => {
    const zNodes = [...(nodesByZone[z.id] || [])].sort((a, b) => {
      const tierDiff = (a.tier ?? Number.MAX_SAFE_INTEGER) - (b.tier ?? Number.MAX_SAFE_INTEGER);
      if (tierDiff !== 0) return tierDiff;
      return a.id.localeCompare(b.id);
    });

    const zx = 0.02 + colIdx * colWidth;
    const zw = colWidth * 0.94;
    const zy = 0.04;
    const zh = 0.90;

    const style = resolveZoneStyle(z.id, zones, isLightMode);

    renderedZones.push({
      id: z.id,
      name: style.name,
      rect: [zx, zy, zw, zh],
      color: style.color ?? 'transparent',
      stroke: style.stroke ?? (isLightMode ? '#94a3b8' : '#475569'),
      titleColor: style.titleColor ?? (isLightMode ? '#475569' : '#94a3b8'),
    });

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

  return { positionedNodes, renderedZones };
}
