import {
  NodePositionMap,
  TopologyLink,
  TopologyNode,
  TopologyZone,
} from '@/types/network';

export const LAYOUT_STORAGE_PREFIX = 'pbl4_topo_layout_v1_';
export const MIN_NODE_HORIZONTAL_GAP = 160;
export const MIN_NODE_VERTICAL_GAP = 140;

export interface ZoneLayoutBox {
  id: string;
  name: string;
  colorHex: string | null;
  x: number;
  y: number;
  width: number;
  height: number;
  missingMetadata: boolean;
}

export interface ZoneTierLayoutResult {
  positions: NodePositionMap;
  zoneBounds: ZoneLayoutBox[];
}

export interface ParallelLinkGeometry {
  linkId: string;
  pairIndex: number;
  pairCount: number;
  curveOffsetPx: number;
  isCanonicalForward: boolean;
}

/**
 * Deterministic topology fingerprint derived from sorted discovered node IDs.
 * Changes automatically when substituting a different topology (Principle XI).
 */
export function computeTopologyFingerprint(nodes: TopologyNode[]): string {
  const sortedIds = Array.from(new Set(nodes.map((n) => n.id))).sort((a, b) => a.localeCompare(b));
  const raw = sortedIds.join('|');
  let hash = 0x811c9dc5;
  for (let i = 0; i < raw.length; i++) {
    hash ^= raw.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return `n${sortedIds.length}_${(hash >>> 0).toString(16)}`;
}

export function getLayoutStorageKey(fingerprint: string): string {
  return `${LAYOUT_STORAGE_PREFIX}${fingerprint}`;
}

export function saveLayoutPositions(fingerprint: string, positions: NodePositionMap): void {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    window.localStorage.setItem(getLayoutStorageKey(fingerprint), JSON.stringify(positions));
  } catch (err) {
    console.error('[layoutEngine] Failed to persist node layout to localStorage:', err);
  }
}

export function loadLayoutPositions(fingerprint: string): NodePositionMap {
  if (typeof window === 'undefined' || !window.localStorage) {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(getLayoutStorageKey(fingerprint));
    if (!raw) {
      return {};
    }
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== 'object') {
      return {};
    }
    const valid: NodePositionMap = {};
    for (const [id, coord] of Object.entries(parsed as Record<string, unknown>)) {
      if (
        coord &&
        typeof coord === 'object' &&
        typeof (coord as { x?: unknown }).x === 'number' &&
        typeof (coord as { y?: unknown }).y === 'number' &&
        Number.isFinite((coord as { x: number }).x) &&
        Number.isFinite((coord as { y: number }).y)
      ) {
        valid[id] = { x: (coord as { x: number }).x, y: (coord as { y: number }).y };
      }
    }
    return valid;
  } catch (err) {
    console.error('[layoutEngine] Failed to load persisted layout from localStorage:', err);
    return {};
  }
}

export function clearLayoutPositions(fingerprint: string): void {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    window.localStorage.removeItem(getLayoutStorageKey(fingerprint));
  } catch (err) {
    console.error('[layoutEngine] Failed to clear persisted layout from localStorage:', err);
  }
}

export function isValidHexColor(hex: string | undefined | null): hex is string {
  if (!hex) return false;
  const clean = hex.replace('#', '').trim();
  return /^([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(clean);
}

/**
 * Computes topology-agnostic Zone & Tier pixel coordinates for any arbitrary graph.
 * Guarantees zero coordinate overlap even on large graphs (>= 35 nodes / >= 50 links),
 * while preserving user-dragged coordinates when provided in `savedPositions`.
 */
export function computeZoneTierLayout(
  nodes: TopologyNode[],
  zones: TopologyZone[],
  savedPositions: NodePositionMap = {}
): ZoneTierLayoutResult {
  const positions: NodePositionMap = {};
  const zoneBounds: ZoneLayoutBox[] = [];

  if (!nodes || nodes.length === 0) {
    return { positions, zoneBounds };
  }

  const nodesByZone = new Map<string, TopologyNode[]>();
  for (const node of nodes) {
    if (!node.zone) {
      console.error(`[layoutEngine] Node '${node.id}' is missing required 'zone' attribute.`);
    }
    const zoneId = node.zone || 'UNASSIGNED';
    const group = nodesByZone.get(zoneId) ?? [];
    group.push(node);
    nodesByZone.set(zoneId, group);
  }

  const zoneMetaById = new Map<string, TopologyZone>();
  for (const z of zones) {
    zoneMetaById.set(z.id, z);
  }

  const orderedZoneIds = Array.from(nodesByZone.keys()).sort((a, b) => {
    const za = zoneMetaById.get(a);
    const zb = zoneMetaById.get(b);
    const orderDiff = (za?.order ?? Number.MAX_SAFE_INTEGER) - (zb?.order ?? Number.MAX_SAFE_INTEGER);
    if (orderDiff !== 0) return orderDiff;
    return a.localeCompare(b);
  });

  // Group zones sharing the same `order` vertically into one column so parallel zones
  // (e.g. multiple branch sites with order=2) stack cleanly instead of sprawling horizontally.
  const orderGroups = new Map<number, string[]>();
  for (const zoneId of orderedZoneIds) {
    const orderVal = zoneMetaById.get(zoneId)?.order ?? Number.MAX_SAFE_INTEGER;
    const list = orderGroups.get(orderVal) ?? [];
    list.push(zoneId);
    orderGroups.set(orderVal, list);
  }

  const zoneGapX = 96;
  const zoneGapY = 36;
  const zonePaddingX = 44;
  const zoneHeaderHeight = 52;
  const zonePaddingBottom = 36;
  const cellWidth = 210;
  const cellHeight = 148;
  const maxNodesPerSubColumn = 4;

  let cursorX = 32;

  const sortedOrders = Array.from(orderGroups.keys()).sort((a, b) => a - b);
  for (const orderVal of sortedOrders) {
    const columnZoneIds = orderGroups.get(orderVal) ?? [];
    let cursorY = 24;
    let columnMaxWidth = 0;

    for (const zoneId of columnZoneIds) {
      const zNodes = [...(nodesByZone.get(zoneId) ?? [])].sort((a, b) => {
        const tierDiff = (a.tier ?? Number.MAX_SAFE_INTEGER) - (b.tier ?? Number.MAX_SAFE_INTEGER);
        if (tierDiff !== 0) return tierDiff;
        return a.id.localeCompare(b.id);
      });

      const subCols = Math.max(1, Math.ceil(zNodes.length / maxNodesPerSubColumn));
      const rows = Math.max(1, Math.ceil(zNodes.length / subCols));

      const zoneWidth = zonePaddingX * 2 + subCols * cellWidth;
      const zoneHeight = zoneHeaderHeight + rows * cellHeight + zonePaddingBottom;
      columnMaxWidth = Math.max(columnMaxWidth, zoneWidth);

      const meta = zoneMetaById.get(zoneId);
      const rawHex = meta?.color_hex ?? meta?.color;
      const validHex = isValidHexColor(rawHex) ? rawHex : null;

      zoneBounds.push({
        id: zoneId,
        name: meta?.name ?? zoneId,
        colorHex: validHex,
        x: cursorX,
        y: cursorY,
        width: zoneWidth,
        height: zoneHeight,
        missingMetadata: !meta || !validHex,
      });

      zNodes.forEach((node, index) => {
        const persisted = savedPositions[node.id];
        if (persisted) {
          positions[node.id] = { x: persisted.x, y: persisted.y };
          return;
        }

        const col = Math.floor(index / rows);
        const row = index % rows;

        positions[node.id] = {
          x: Math.round(cursorX + zonePaddingX + col * cellWidth + 32),
          y: Math.round(cursorY + zoneHeaderHeight + row * cellHeight + 14),
        };
      });

      cursorY += zoneHeight + zoneGapY;
    }

    cursorX += columnMaxWidth + zoneGapX;
  }

  return { positions, zoneBounds };
}

/**
 * Groups physical links by undirected endpoint pair `(min(u,v), max(u,v))`
 * so parallel links between the same two devices separate cleanly via symmetric Bezier curves.
 */
export function groupParallelLinks(links: TopologyLink[]): Map<string, ParallelLinkGeometry> {
  const result = new Map<string, ParallelLinkGeometry>();
  const byPair = new Map<string, TopologyLink[]>();

  for (const link of links) {
    const isForward = link.source.localeCompare(link.target) <= 0;
    const pairKey = isForward ? `${link.source}:::${link.target}` : `${link.target}:::${link.source}`;
    const bucket = byPair.get(pairKey) ?? [];
    bucket.push(link);
    byPair.set(pairKey, bucket);
  }

  const STEP_PX = 46;

  Array.from(byPair.entries()).forEach(([, bucket]) => {
    const ordered = [...bucket].sort((a, b) => a.id.localeCompare(b.id));
    const count = ordered.length;

    ordered.forEach((link, idx) => {
      const isCanonicalForward = link.source.localeCompare(link.target) <= 0;
      const centeredOffset = count <= 1 ? 0 : (idx - (count - 1) / 2) * STEP_PX;
      const signedOffset = centeredOffset * (isCanonicalForward ? 1 : -1);

      result.set(link.id, {
        linkId: link.id,
        pairIndex: idx,
        pairCount: count,
        curveOffsetPx: signedOffset,
        isCanonicalForward,
      });
    });
  });

  return result;
}

/**
 * Returns every link adjacent to a given node (`source === nodeId || target === nodeId`)
 * so node inspection truthfully exposes which physical port/link caused high Peak Port Load.
 */
export function getIncidentLinks(links: TopologyLink[], nodeId: string): TopologyLink[] {
  return links.filter((link) => link.source === nodeId || link.target === nodeId);
}
