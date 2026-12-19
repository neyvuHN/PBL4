import {
  NodePositionMap,
  SavedLayoutVersion,
  TopologyLayoutExportBundle,
  TopologyLink,
  TopologyNode,
  TopologyZone,
  ZoneCustomization,
  ZoneCustomizationMap,
} from '@/types/network';

export const LAYOUT_STORAGE_PREFIX = 'pbl4_topo_layout_v2_';
export const ZONE_STORAGE_PREFIX = 'pbl4_topo_zones_v2_';
export const LAYOUT_VERSIONS_STORAGE_PREFIX = 'pbl4_topo_versions_v1_';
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

export interface ZoneRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface NodeRectItem {
  id: string;
  x: number;
  y: number;
  width?: number;
  height?: number;
  zone?: string;
}

export const DEFAULT_DEVICE_HITBOX_WIDTH = 84;
export const DEFAULT_DEVICE_HITBOX_HEIGHT = 96;

/**
 * Checks whether a device node's center lies geometrically inside `zoneRect`.
 * Supports geometric-containment Zone dragging: nodes inside the Zone box move
 * with it; nodes dragged outside stay independent until dragged back inside.
 */
export function isNodeCenterInsideZone(node: NodeRectItem, zoneRect: ZoneRect): boolean {
  const w = node.width ?? DEFAULT_DEVICE_HITBOX_WIDTH;
  const h = node.height ?? DEFAULT_DEVICE_HITBOX_HEIGHT;
  const cx = node.x + w / 2;
  const cy = node.y + h / 2;
  return (
    cx >= zoneRect.x &&
    cx <= zoneRect.x + zoneRect.width &&
    cy >= zoneRect.y &&
    cy <= zoneRect.y + zoneRect.height
  );
}

/**
 * Computes updated world positions for devices when a Zone box moves by `(dx, dy)`.
 * - Devices geometrically inside `startZoneRect` shift by `(+dx, +dy)` (even if previously persisted).
 * - Unpersisted devices of `zoneId` outside `startZoneRect` are frozen in place so
 *   auto-layout (`zb.x`, `zb.y`) does not pull them along unintentionally.
 */
export function computeZoneDragPositionUpdates(params: {
  devices: NodeRectItem[];
  startZoneRect: ZoneRect;
  zoneId: string;
  dx: number;
  dy: number;
  existingSavedPositions: NodePositionMap;
  skipNodeIds?: Set<string>;
}): NodePositionMap {
  const { devices, startZoneRect, zoneId, dx, dy, existingSavedPositions, skipNodeIds } = params;
  const updates: NodePositionMap = {};

  for (const dev of devices) {
    if (skipNodeIds?.has(dev.id)) {
      continue;
    }
    if (isNodeCenterInsideZone(dev, startZoneRect)) {
      updates[dev.id] = {
        x: Math.round(dev.x + dx),
        y: Math.round(dev.y + dy),
      };
    } else if (dev.zone === zoneId && !existingSavedPositions[dev.id]) {
      updates[dev.id] = {
        x: Math.round(dev.x),
        y: Math.round(dev.y),
      };
    }
  }

  return updates;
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

function sanitizeNodePositions(raw: unknown): NodePositionMap {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return {};
  }
  const valid: NodePositionMap = {};
  for (const [id, coord] of Object.entries(raw as Record<string, unknown>)) {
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
}

function sanitizeZoneCustomizations(raw: unknown): ZoneCustomizationMap {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return {};
  }
  const valid: ZoneCustomizationMap = {};
  for (const [zoneId, entry] of Object.entries(raw as Record<string, unknown>)) {
    if (!entry || typeof entry !== 'object') continue;
    const obj = entry as Record<string, unknown>;
    const clean: ZoneCustomization = {};
    if (typeof obj.x === 'number' && Number.isFinite(obj.x)) clean.x = obj.x;
    if (typeof obj.y === 'number' && Number.isFinite(obj.y)) clean.y = obj.y;
    if (typeof obj.width === 'number' && Number.isFinite(obj.width) && obj.width >= 180) {
      clean.width = obj.width;
    }
    if (typeof obj.height === 'number' && Number.isFinite(obj.height) && obj.height >= 140) {
      clean.height = obj.height;
    }
    if (typeof obj.colorHex === 'string' && isValidHexColor(obj.colorHex)) {
      clean.colorHex = obj.colorHex;
    }
    if (Object.keys(clean).length > 0) {
      valid[zoneId] = clean;
    }
  }
  return valid;
}

function sanitizeSavedLayoutVersions(raw: unknown): SavedLayoutVersion[] {
  if (!Array.isArray(raw)) {
    return [];
  }
  const result: SavedLayoutVersion[] = [];
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue;
    const rec = item as Record<string, unknown>;
    if (typeof rec.id !== 'string' || typeof rec.name !== 'string') continue;
    result.push({
      id: rec.id,
      name: rec.name,
      savedAt: typeof rec.savedAt === 'string' ? rec.savedAt : new Date().toISOString(),
      nodePositions: sanitizeNodePositions(rec.nodePositions),
      zoneCustomizations: sanitizeZoneCustomizations(rec.zoneCustomizations),
    });
  }
  return result;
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
    return sanitizeNodePositions(JSON.parse(raw) as unknown);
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

export function getZoneStorageKey(fingerprint: string): string {
  return `${ZONE_STORAGE_PREFIX}${fingerprint}`;
}

export function saveZoneCustomizations(
  fingerprint: string,
  customizations: ZoneCustomizationMap
): void {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    window.localStorage.setItem(getZoneStorageKey(fingerprint), JSON.stringify(customizations));
  } catch (err) {
    console.error('[layoutEngine] Failed to persist zone customizations to localStorage:', err);
  }
}

export function loadZoneCustomizations(fingerprint: string): ZoneCustomizationMap {
  if (typeof window === 'undefined' || !window.localStorage) {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(getZoneStorageKey(fingerprint));
    if (!raw) {
      return {};
    }
    return sanitizeZoneCustomizations(JSON.parse(raw) as unknown);
  } catch (err) {
    console.error('[layoutEngine] Failed to load zone customizations from localStorage:', err);
    return {};
  }
}

export function clearZoneCustomizations(fingerprint: string): void {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    window.localStorage.removeItem(getZoneStorageKey(fingerprint));
  } catch (err) {
    console.error('[layoutEngine] Failed to clear zone customizations from localStorage:', err);
  }
}

export function getLayoutVersionsStorageKey(fingerprint: string): string {
  return `${LAYOUT_VERSIONS_STORAGE_PREFIX}${fingerprint}`;
}

export function loadSavedLayoutVersions(fingerprint: string): SavedLayoutVersion[] {
  if (typeof window === 'undefined' || !window.localStorage || !fingerprint) {
    return [];
  }
  try {
    const raw = window.localStorage.getItem(getLayoutVersionsStorageKey(fingerprint));
    if (!raw) {
      return [];
    }
    return sanitizeSavedLayoutVersions(JSON.parse(raw) as unknown);
  } catch (err) {
    console.error('[layoutEngine] Failed to load saved layout versions:', err);
    return [];
  }
}

export function saveNamedLayoutVersion(
  fingerprint: string,
  name: string,
  nodePositions: NodePositionMap,
  zoneCustomizations: ZoneCustomizationMap
): SavedLayoutVersion[] {
  const existing = loadSavedLayoutVersions(fingerprint);
  const trimmedName = name.trim() || `Saved v${existing.length + 1}`;
  const nowIso = new Date().toISOString();

  const matchIdx = existing.findIndex(
    (v) => v.name.toLowerCase() === trimmedName.toLowerCase()
  );

  const nextVersion: SavedLayoutVersion = {
    id: matchIdx >= 0 ? existing[matchIdx].id : `ver_${Date.now()}`,
    name: trimmedName,
    savedAt: nowIso,
    nodePositions: JSON.parse(JSON.stringify(nodePositions)) as NodePositionMap,
    zoneCustomizations: JSON.parse(JSON.stringify(zoneCustomizations)) as ZoneCustomizationMap,
  };

  const updated =
    matchIdx >= 0
      ? existing.map((v, idx) => (idx === matchIdx ? nextVersion : v))
      : [nextVersion, ...existing];

  if (typeof window !== 'undefined' && window.localStorage && fingerprint) {
    try {
      window.localStorage.setItem(getLayoutVersionsStorageKey(fingerprint), JSON.stringify(updated));
    } catch (err) {
      console.error('[layoutEngine] Failed to save layout version:', err);
    }
  }
  return updated;
}

export function deleteSavedLayoutVersion(
  fingerprint: string,
  versionId: string
): SavedLayoutVersion[] {
  const existing = loadSavedLayoutVersions(fingerprint);
  const updated = existing.filter((v) => v.id !== versionId);
  if (typeof window !== 'undefined' && window.localStorage && fingerprint) {
    try {
      window.localStorage.setItem(getLayoutVersionsStorageKey(fingerprint), JSON.stringify(updated));
    } catch (err) {
      console.error('[layoutEngine] Failed to delete saved layout version:', err);
    }
  }
  return updated;
}

function filterRecordByKnownIds<T>(record: Record<string, T>, knownIds: Set<string>): Record<string, T> {
  const filtered: Record<string, T> = {};
  for (const [id, value] of Object.entries(record)) {
    if (knownIds.has(id)) {
      filtered[id] = value;
    }
  }
  return filtered;
}

export function buildTopologyLayoutExportBundle(
  fingerprint: string,
  nodePositions: NodePositionMap,
  zoneCustomizations: ZoneCustomizationMap
): TopologyLayoutExportBundle {
  return {
    schemaVersion: 1,
    exportedAt: new Date().toISOString(),
    fingerprint,
    activeLayout: {
      nodePositions: JSON.parse(JSON.stringify(nodePositions)) as NodePositionMap,
      zoneCustomizations: JSON.parse(JSON.stringify(zoneCustomizations)) as ZoneCustomizationMap,
    },
    savedVersions: loadSavedLayoutVersions(fingerprint),
  };
}

export type ImportTopologyLayoutResult =
  | {
      ok: true;
      nodePositions: NodePositionMap;
      zoneCustomizations: ZoneCustomizationMap;
      savedVersions: SavedLayoutVersion[];
    }
  | {
      ok: false;
      error: string;
    };

/**
 * Validates and imports a layout JSON bundle into browser `localStorage`.
 * Rejects malformed JSON, unsupported schemas, or mismatched topology fingerprints
 * cleanly without mutating active state or applying silent fallbacks (Principle VIII & XI).
 */
export function importTopologyLayoutBundle(params: {
  rawJson: string;
  activeFingerprint: string;
  knownNodeIds: Set<string>;
  knownZoneIds: Set<string>;
}): ImportTopologyLayoutResult {
  const { rawJson, activeFingerprint, knownNodeIds, knownZoneIds } = params;

  if (!activeFingerprint) {
    return {
      ok: false,
      error: 'Cannot import layout while no active topology is loaded.',
    };
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(rawJson);
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err);
    return { ok: false, error: `Invalid JSON layout file: ${reason}` };
  }

  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return { ok: false, error: 'Invalid layout file structure: expected JSON object.' };
  }

  const obj = parsed as Record<string, unknown>;
  if (obj.schemaVersion !== 1) {
    return {
      ok: false,
      error: `Unsupported layout schemaVersion (${String(obj.schemaVersion)}); expected 1.`,
    };
  }

  if (typeof obj.fingerprint !== 'string' || !obj.fingerprint.trim()) {
    return { ok: false, error: 'Invalid layout file: missing topology fingerprint.' };
  }

  if (obj.fingerprint !== activeFingerprint) {
    return {
      ok: false,
      error: `Topology mismatch: file fingerprint (${obj.fingerprint}) does not match active backend topology (${activeFingerprint}). Import rejected.`,
    };
  }

  if (!obj.activeLayout || typeof obj.activeLayout !== 'object' || Array.isArray(obj.activeLayout)) {
    return { ok: false, error: 'Invalid layout file: missing activeLayout object.' };
  }

  const activeObj = obj.activeLayout as Record<string, unknown>;
  const nodePositions = filterRecordByKnownIds(
    sanitizeNodePositions(activeObj.nodePositions),
    knownNodeIds
  );
  const zoneCustomizations = filterRecordByKnownIds(
    sanitizeZoneCustomizations(activeObj.zoneCustomizations),
    knownZoneIds
  );

  const importedVersions = sanitizeSavedLayoutVersions(obj.savedVersions).map((ver) => ({
    ...ver,
    nodePositions: filterRecordByKnownIds(ver.nodePositions, knownNodeIds),
    zoneCustomizations: filterRecordByKnownIds(ver.zoneCustomizations, knownZoneIds),
  }));

  const existingVersions = loadSavedLayoutVersions(activeFingerprint);
  const importedIds = new Set(importedVersions.map((v) => v.id));
  const mergedVersions = [
    ...importedVersions,
    ...existingVersions.filter((v) => !importedIds.has(v.id)),
  ];

  saveLayoutPositions(activeFingerprint, nodePositions);
  saveZoneCustomizations(activeFingerprint, zoneCustomizations);
  if (typeof window !== 'undefined' && window.localStorage) {
    try {
      window.localStorage.setItem(
        getLayoutVersionsStorageKey(activeFingerprint),
        JSON.stringify(mergedVersions)
      );
    } catch (err) {
      console.error('[layoutEngine] Failed to persist imported layout versions:', err);
    }
  }

  return {
    ok: true,
    nodePositions,
    zoneCustomizations,
    savedVersions: mergedVersions,
  };
}

export function isValidHexColor(hex: string | undefined | null): hex is string {
  if (!hex) return false;
  const clean = hex.replace('#', '').trim();
  return /^([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(clean);
}

interface ZoneSlotPlan {
  zoneId: string;
  name: string;
  colorHex: string | null;
  missingMetadata: boolean;
  subCols: number;
  rows: number;
  width: number;
  height: number;
  columns: TopologyNode[][];
}

function buildAdjacencyMap(links: TopologyLink[]): Map<string, Set<string>> {
  const adj = new Map<string, Set<string>>();
  for (const lk of links) {
    if (!lk.source || !lk.target || lk.source === lk.target) continue;
    const sSet = adj.get(lk.source) ?? new Set<string>();
    sSet.add(lk.target);
    adj.set(lk.source, sSet);

    const tSet = adj.get(lk.target) ?? new Set<string>();
    tSet.add(lk.source);
    adj.set(lk.target, tSet);
  }
  return adj;
}

/**
 * Splits a zone's nodes into sub-columns so switches face cross-zone core links
 * and endpoints face outward, avoiding wires crossing over host/server cards.
 */
function partitionZoneNodesIntoSubColumns(
  zNodes: TopologyNode[],
  subCols: number,
  rows: number,
  switchesOnLeft: boolean
): TopologyNode[][] {
  if (subCols === 1) {
    const ordered = [...zNodes].sort((a, b) => {
      const tierDiff = (a.tier ?? Number.MAX_SAFE_INTEGER) - (b.tier ?? Number.MAX_SAFE_INTEGER);
      if (tierDiff !== 0) return tierDiff;
      return a.id.localeCompare(b.id);
    });
    return [ordered];
  }

  const switches = zNodes
    .filter((n) => Boolean(n.dpid))
    .sort((a, b) => {
      const tierDiff = (a.tier ?? Number.MAX_SAFE_INTEGER) - (b.tier ?? Number.MAX_SAFE_INTEGER);
      if (tierDiff !== 0) return tierDiff;
      return a.id.localeCompare(b.id);
    });

  const endpoints = zNodes
    .filter((n) => !n.dpid)
    .sort((a, b) => {
      const tierDiff = (a.tier ?? Number.MAX_SAFE_INTEGER) - (b.tier ?? Number.MAX_SAFE_INTEGER);
      if (tierDiff !== 0) return tierDiff;
      return a.id.localeCompare(b.id);
    });

  const columns: TopologyNode[][] = Array.from({ length: subCols }, () => []);

  // When both switches and endpoints exist in a 2-column zone and fit cleanly,
  // place switches in the core-facing column and endpoints in the outer column.
  if (subCols === 2 && endpoints.length > 0 && switches.length > 0) {
    const switchCol = switchesOnLeft ? 0 : 1;
    const endpointCol = switchesOnLeft ? 1 : 0;

    for (const sw of switches) {
      if (columns[switchCol].length < rows) {
        columns[switchCol].push(sw);
      } else {
        columns[endpointCol].push(sw);
      }
    }
    for (const ep of endpoints) {
      if (columns[endpointCol].length < rows) {
        columns[endpointCol].push(ep);
      } else {
        columns[switchCol].push(ep);
      }
    }
    return columns;
  }

  // General case (pure switch zones or multi-column scale >= 35 nodes): distribute by tier flow
  const merged = switchesOnLeft ? [...switches, ...endpoints] : [...endpoints, ...switches];
  merged.forEach((node, index) => {
    const col = Math.min(subCols - 1, Math.floor(index / rows));
    columns[col].push(node);
  });

  return columns;
}

/**
 * Computes topology-agnostic Graph-Aware Zone & Tier pixel coordinates (Method A):
 * 1. Stacks same-order zones vertically with generous routing corridors and vertically centers columns.
 * 2. Faces switches inward toward cross-zone traffic and endpoints outward (prevents edges crossing over servers).
 * 3. Runs multi-pass Sugiyama Barycenter sorting inside sub-columns to minimize edge crossings.
 * 4. Guarantees zero coordinate overlap on large graphs (>= 35 nodes / >= 50 links).
 */
export function computeZoneTierLayout(
  nodes: TopologyNode[],
  zones: TopologyZone[],
  savedPositions: NodePositionMap = {},
  links: TopologyLink[] = [],
  zoneCustomizations: ZoneCustomizationMap = {}
): ZoneTierLayoutResult {
  const positions: NodePositionMap = {};
  const zoneBounds: ZoneLayoutBox[] = [];

  if (!nodes || nodes.length === 0) {
    return { positions, zoneBounds };
  }

  const nodesByZone = new Map<string, TopologyNode[]>();
  const zoneOfNode = new Map<string, string>();
  for (const node of nodes) {
    if (!node.zone) {
      console.error(`[layoutEngine] Node '${node.id}' is missing required 'zone' attribute.`);
    }
    const zoneId = node.zone || 'UNASSIGNED';
    const group = nodesByZone.get(zoneId) ?? [];
    group.push(node);
    nodesByZone.set(zoneId, group);
    zoneOfNode.set(node.id, zoneId);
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

  const orderGroups = new Map<number, string[]>();
  for (const zoneId of orderedZoneIds) {
    const orderVal = zoneMetaById.get(zoneId)?.order ?? Number.MAX_SAFE_INTEGER;
    const list = orderGroups.get(orderVal) ?? [];
    list.push(zoneId);
    orderGroups.set(orderVal, list);
  }

  const sortedOrders = Array.from(orderGroups.keys()).sort((a, b) => a - b);
  const colIndexByZone = new Map<string, number>();
  sortedOrders.forEach((orderVal, colIdx) => {
    for (const zid of orderGroups.get(orderVal) ?? []) {
      colIndexByZone.set(zid, colIdx);
    }
  });

  const adjacency = buildAdjacencyMap(links);

  const zoneGapX = 112;
  const zoneGapY = 64;
  const zonePaddingX = 44;
  const zoneHeaderHeight = 52;
  const zonePaddingBottom = 36;
  const cellWidth = 204;
  const cellHeight = 148;
  const maxNodesPerSubColumn = 4;

  // Build column plans with graph-aware switch/endpoint facing direction
  interface ColumnPlan {
    zones: ZoneSlotPlan[];
    maxWidth: number;
    totalHeight: number;
  }

  const columnPlans: ColumnPlan[] = sortedOrders.map((orderVal, colIdx) => {
    const columnZoneIds = orderGroups.get(orderVal) ?? [];
    const zonePlans: ZoneSlotPlan[] = [];
    let maxWidth = 0;
    let totalHeight = 0;

    for (const zoneId of columnZoneIds) {
      const zNodes = nodesByZone.get(zoneId) ?? [];
      const subCols = Math.max(1, Math.ceil(zNodes.length / maxNodesPerSubColumn));
      const rows = Math.max(1, Math.ceil(zNodes.length / subCols));

      const zoneWidth = zonePaddingX * 2 + subCols * cellWidth;
      const zoneHeight = zoneHeaderHeight + rows * cellHeight + zonePaddingBottom;

      // Determine whether this zone connects predominantly leftward or rightward
      let leftCrossLinks = 0;
      let rightCrossLinks = 0;
      for (const n of zNodes) {
        const neighbors = adjacency.get(n.id);
        if (!neighbors) continue;
        Array.from(neighbors).forEach((nbrId) => {
          const nbrCol = colIndexByZone.get(zoneOfNode.get(nbrId) ?? '');
          if (nbrCol === undefined || nbrCol === colIdx) return;
          if (nbrCol < colIdx) leftCrossLinks += 1;
          else rightCrossLinks += 1;
        });
      }
      const switchesOnLeft = leftCrossLinks > rightCrossLinks;

      const meta = zoneMetaById.get(zoneId);
      const rawHex = meta?.color_hex ?? meta?.color;
      const validHex = isValidHexColor(rawHex) ? rawHex : null;

      zonePlans.push({
        zoneId,
        name: meta?.name ?? zoneId,
        colorHex: validHex,
        missingMetadata: !meta || !validHex,
        subCols,
        rows,
        width: zoneWidth,
        height: zoneHeight,
        columns: partitionZoneNodesIntoSubColumns(zNodes, subCols, rows, switchesOnLeft),
      });

      maxWidth = Math.max(maxWidth, zoneWidth);
      totalHeight += zoneHeight;
    }

    if (zonePlans.length > 1) {
      totalHeight += (zonePlans.length - 1) * zoneGapY;
    }

    return { zones: zonePlans, maxWidth, totalHeight };
  });

  const maxColumnHeight = Math.max(...columnPlans.map((c) => c.totalHeight), 0);

  // Assign initial (x, y) coordinates with vertical column centering for clean cross-zone corridors
  const autoCoords = new Map<string, { x: number; y: number }>();
  let cursorX = 32;

  for (const colPlan of columnPlans) {
    let cursorY = 24 + Math.round((maxColumnHeight - colPlan.totalHeight) / 2);

    for (const zp of colPlan.zones) {
      const custom = zoneCustomizations[zp.zoneId];
      const zbX = custom?.x ?? cursorX;
      const zbY = custom?.y ?? cursorY;
      zoneBounds.push({
        id: zp.zoneId,
        name: zp.name,
        colorHex: custom?.colorHex ?? zp.colorHex,
        x: zbX,
        y: zbY,
        width: custom?.width ?? zp.width,
        height: custom?.height ?? zp.height,
        missingMetadata: !custom?.colorHex && zp.missingMetadata,
      });

      zp.columns.forEach((colNodes, subColIdx) => {
        colNodes.forEach((node, rowIdx) => {
          autoCoords.set(node.id, {
            x: Math.round(zbX + zonePaddingX + subColIdx * cellWidth + 32),
            y: Math.round(zbY + zoneHeaderHeight + rowIdx * cellHeight + 14),
          });
        });
      });

      cursorY += zp.height + zoneGapY;
    }

    cursorX += colPlan.maxWidth + zoneGapX;
  }

  // Sugiyama Barycenter refinement (2 sweeps forward + backward) to minimize crossing cables
  if (links.length > 0) {
    const applyBarycenterPass = (reverseOrder: boolean) => {
      const plansOrder = reverseOrder ? [...columnPlans].reverse() : columnPlans;

      for (const colPlan of plansOrder) {
        for (const zp of colPlan.zones) {
          const zb = zoneBounds.find((b) => b.id === zp.zoneId);
          if (!zb) continue;

          const subColList = reverseOrder
            ? zp.columns.map((c, idx) => ({ c, idx })).reverse()
            : zp.columns.map((c, idx) => ({ c, idx }));

          for (const { c: colNodes, idx: subColIdx } of subColList) {
            if (colNodes.length <= 1) continue;

            const scored = colNodes.map((node, origIdx) => {
              const neighbors = adjacency.get(node.id);
              const nodeCoord = autoCoords.get(node.id);
              if (!neighbors || neighbors.size === 0 || !nodeCoord) {
                return { node, score: nodeCoord?.y ?? origIdx * cellHeight };
              }

              let weightedY = 0;
              let weightSum = 0;
              Array.from(neighbors).forEach((nbrId) => {
                const nbrCoord = autoCoords.get(nbrId);
                if (!nbrCoord) return;
                // Slightly prioritize cross-subcolumn / cross-zone neighbors over vertical siblings
                const isHorizontal = Math.abs(nbrCoord.x - nodeCoord.x) > 20;
                const w = isHorizontal ? 2 : 0.6;
                weightedY += nbrCoord.y * w;
                weightSum += w;
              });

              const barycenter = weightSum > 0 ? weightedY / weightSum : nodeCoord.y;
              return { node, score: barycenter };
            });

            scored.sort((a, b) => {
              const diff = a.score - b.score;
              if (Math.abs(diff) > 0.5) return diff;
              return a.node.id.localeCompare(b.node.id);
            });

            const reordered = scored.map((s) => s.node);
            zp.columns[subColIdx] = reordered;

            reordered.forEach((node, rowIdx) => {
              autoCoords.set(node.id, {
                x: Math.round(zb.x + zonePaddingX + subColIdx * cellWidth + 32),
                y: Math.round(zb.y + zoneHeaderHeight + rowIdx * cellHeight + 14),
              });
            });
          }
        }
      }
    };

    applyBarycenterPass(false);
    applyBarycenterPass(true);
    applyBarycenterPass(false);
  }

  for (const node of nodes) {
    const persisted = savedPositions[node.id];
    if (persisted) {
      positions[node.id] = { x: persisted.x, y: persisted.y };
    } else {
      positions[node.id] = autoCoords.get(node.id) ?? { x: 0, y: 0 };
    }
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
