import { afterEach, describe, expect, it } from 'vitest';
import {
  buildTopologyLayoutExportBundle,
  clearLayoutPositions,
  clearZoneCustomizations,
  computeTopologyFingerprint,
  computeZoneDragPositionUpdates,
  computeZoneTierLayout,
  deleteSavedLayoutVersion,
  getIncidentLinks,
  getLayoutStorageKey,
  groupParallelLinks,
  importTopologyLayoutBundle,
  isNodeCenterInsideZone,
  loadLayoutPositions,
  loadSavedLayoutVersions,
  loadZoneCustomizations,
  saveLayoutPositions,
  saveNamedLayoutVersion,
  saveZoneCustomizations,
} from '@/components/topology/layoutEngine';
import { TopologyLink, TopologyNode, TopologyZone } from '@/types/network';

function makeNode(
  id: string,
  zone: string,
  type = 'switch',
  tier = 1,
  dpid: string | null = '0000000000000001'
): TopologyNode {
  return {
    id,
    dpid,
    label: id,
    type,
    zone,
    tier,
    status: 'online',
    is_unconfigured: false,
  };
}

function makeLink(id: string, source: string, target: string, isCongested = false): TopologyLink {
  return {
    id,
    source,
    target,
    capacity: '50M',
    current_traffic_mbps: isCongested ? 45 : 5,
    is_congested: isCongested,
    is_bidirectional: true,
    discovery_status: 'DISCOVERED',
    is_unconfigured: false,
  };
}

describe('topology layoutEngine (T010)', () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it('computes non-overlapping layout across distinct topologies (Ring / Mesh & Leaf-Spine)', () => {
    const zones: TopologyZone[] = [
      { id: 'alpha', name: 'Alpha', order: 1, color: 'blue', color_hex: '#3b82f6' },
      { id: 'beta', name: 'Beta', order: 2, color: 'emerald', color_hex: '#10b981' },
      { id: 'gamma', name: 'Gamma', order: 2, color: 'purple', color_hex: '#a855f7' },
    ];
    const ringNodes: TopologyNode[] = [
      makeNode('r1', 'alpha', 'router', 1),
      makeNode('r2', 'alpha', 'switch', 2),
      makeNode('srv-a', 'beta', 'server', 3, null),
      makeNode('srv-b', 'gamma', 'server', 3, null),
    ];

    const result = computeZoneTierLayout(ringNodes, zones);
    expect(Object.keys(result.positions)).toHaveLength(4);
    expect(result.zoneBounds).toHaveLength(3);
    expect(result.positions.r1.x).toBeLessThan(result.positions['srv-a'].x);
    expect(result.positions['srv-a'].x).toBe(result.positions['srv-b'].x);
    expect(result.positions['srv-a'].y).toBeLessThan(result.positions['srv-b'].y);
    expect(result.positions.r1.y).toBeLessThan(result.positions.r2.y);
  });

  it('places >= 35 nodes and >= 50 links cleanly without overlapping coordinates (SC-003/SC-004)', () => {
    const zones: TopologyZone[] = Array.from({ length: 4 }, (_, z) => ({
      id: `zone_${z}`,
      name: `Zone ${z}`,
      order: z + 1,
      color: 'blue',
      color_hex: '#3b82f6',
    }));

    const nodes: TopologyNode[] = Array.from({ length: 40 }, (_, i) =>
      makeNode(`dev_${String(i).padStart(2, '0')}`, `zone_${i % 4}`, i % 3 === 0 ? 'server' : 'switch', (i % 5) + 1)
    );

    const links: TopologyLink[] = Array.from({ length: 60 }, (_, i) =>
      makeLink(`lnk_${i}`, nodes[i % 40].id, nodes[(i + 1) % 40].id)
    );

    const layout = computeZoneTierLayout(nodes, zones);
    const coords = Object.values(layout.positions);
    expect(coords).toHaveLength(40);

    // Every pair of nodes must remain strictly separated (zero overlapping boxes)
    for (let i = 0; i < coords.length; i++) {
      for (let j = i + 1; j < coords.length; j++) {
        const dx = Math.abs(coords[i].x - coords[j].x);
        const dy = Math.abs(coords[i].y - coords[j].y);
        expect(dx >= 120 || dy >= 120).toBe(true);
      }
    }

    const grouped = groupParallelLinks(links);
    expect(grouped.size).toBe(60);
  });

  it('persists custom node positions per topology fingerprint and supports Reset Layout', () => {
    const nodesA = [makeNode('n1', 'z1'), makeNode('n2', 'z1')];
    const nodesB = [makeNode('n1', 'z1'), makeNode('n3', 'z1')];

    const fpA = computeTopologyFingerprint(nodesA);
    const fpB = computeTopologyFingerprint(nodesB);
    expect(fpA).not.toBe(fpB);

    saveLayoutPositions(fpA, { n1: { x: 410, y: 275 } });
    expect(window.localStorage.getItem(getLayoutStorageKey(fpA))).not.toBeNull();
    expect(loadLayoutPositions(fpA)).toEqual({ n1: { x: 410, y: 275 } });
    expect(loadLayoutPositions(fpB)).toEqual({});

    const applied = computeZoneTierLayout(
      nodesA,
      [{ id: 'z1', name: 'Z1', order: 1, color: 'blue', color_hex: '#3b82f6' }],
      loadLayoutPositions(fpA)
    );
    expect(applied.positions.n1).toEqual({ x: 410, y: 275 });

    clearLayoutPositions(fpA);
    expect(loadLayoutPositions(fpA)).toEqual({});
  });

  it('separates parallel undirected links symmetrically so they never overlap visually', () => {
    const links: TopologyLink[] = [
      makeLink('e1', 'sw-a', 'sw-b'),
      makeLink('e2', 'sw-b', 'sw-a'),
      makeLink('e3', 'sw-a', 'sw-c'),
    ];

    const meta = groupParallelLinks(links);
    const e1 = meta.get('e1')!;
    const e2 = meta.get('e2')!;
    const e3 = meta.get('e3')!;

    expect(e1.pairCount).toBe(2);
    expect(e2.pairCount).toBe(2);
    expect(e1.curveOffsetPx).not.toBe(0);
    expect(e2.curveOffsetPx).not.toBe(0);
    // Single link remains uncurved
    expect(e3.pairCount).toBe(1);
    expect(e3.curveOffsetPx).toBe(0);
  });

  it('filters all incident links accurately for a selected node (Peak Port Load breakdown)', () => {
    const links = [
      makeLink('l1', 'sw-core', 'sw-a', true),
      makeLink('l2', 'sw-b', 'sw-core', false),
      makeLink('l3', 'sw-a', 'sw-b', false),
    ];

    const incident = getIncidentLinks(links, 'sw-core');
    expect(incident.map((l) => l.id)).toEqual(['l1', 'l2']);
    expect(incident.some((l) => l.is_congested)).toBe(true);
  });

  it('persists zone customizations and preserves saved layout versions when Reset Layout clears working state', () => {
    const zones: TopologyZone[] = [
      { id: 'Z_A', name: 'Zone Alpha', order: 1, color: 'blue', color_hex: '#3b82f6' },
    ];
    const nodes: TopologyNode[] = [makeNode('n1', 'Z_A', 'switch', 1)];
    const fp = computeTopologyFingerprint(nodes);

    saveLayoutPositions(fp, { n1: { x: 120, y: 140 } });
    saveZoneCustomizations(fp, {
      Z_A: { x: 50, y: 60, width: 420, height: 340, colorHex: '#10b981' },
    });

    const loadedZones = loadZoneCustomizations(fp);
    expect(loadedZones.Z_A).toEqual({
      x: 50,
      y: 60,
      width: 420,
      height: 340,
      colorHex: '#10b981',
    });

    const res = computeZoneTierLayout(
      nodes,
      zones,
      loadLayoutPositions(fp),
      [],
      loadedZones
    );
    expect(res.zoneBounds[0]).toEqual({
      id: 'Z_A',
      name: 'Zone Alpha',
      x: 50,
      y: 60,
      width: 420,
      height: 340,
      colorHex: '#10b981',
      missingMetadata: false,
    });

    const versionsAfterSave = saveNamedLayoutVersion(
      fp,
      'Custom Layout v1',
      { n1: { x: 120, y: 140 } },
      loadedZones
    );
    expect(versionsAfterSave).toHaveLength(1);
    expect(versionsAfterSave[0].name).toBe('Custom Layout v1');

    // Simulate clicking Reset Layout: active working overrides are cleared
    clearLayoutPositions(fp);
    clearZoneCustomizations(fp);
    expect(loadLayoutPositions(fp)).toEqual({});
    expect(loadZoneCustomizations(fp)).toEqual({});

    // Saved layout versions MUST survive Reset Layout
    const survivingVersions = loadSavedLayoutVersions(fp);
    expect(survivingVersions).toHaveLength(1);
    expect(survivingVersions[0].nodePositions).toEqual({ n1: { x: 120, y: 140 } });
    expect(survivingVersions[0].zoneCustomizations.Z_A.colorHex).toBe('#10b981');

    const remainingAfterDelete = deleteSavedLayoutVersion(fp, survivingVersions[0].id);
    expect(remainingAfterDelete).toHaveLength(0);
  });

  it('moves geometrically contained nodes (even if previously persisted) with Zone drag, leaves outside nodes still, and re-attaches when dragged back in', () => {
    const startZoneRect = { x: 100, y: 100, width: 300, height: 300 };

    // n-inside-persisted: inside zone AND already manually arranged once
    // n-outside-persisted: previously dragged outside zone
    // n-outside-unpersisted: belongs to Z_A logically, but outside shrunk zone bounds
    const devices = [
      { id: 'n-inside-persisted', x: 150, y: 160, width: 80, height: 90, zone: 'Z_A' },
      { id: 'n-outside-persisted', x: 10, y: 20, width: 80, height: 90, zone: 'Z_A' },
      { id: 'n-outside-unpersisted', x: 460, y: 200, width: 80, height: 90, zone: 'Z_A' },
    ];

    expect(isNodeCenterInsideZone(devices[0], startZoneRect)).toBe(true);
    expect(isNodeCenterInsideZone(devices[1], startZoneRect)).toBe(false);
    expect(isNodeCenterInsideZone(devices[2], startZoneRect)).toBe(false);

    const firstMoveUpdates = computeZoneDragPositionUpdates({
      devices,
      startZoneRect,
      zoneId: 'Z_A',
      dx: 120,
      dy: 50,
      existingSavedPositions: {
        'n-inside-persisted': { x: 150, y: 160 },
        'n-outside-persisted': { x: 10, y: 20 },
      },
    });

    // Inside node shifts with Zone even though it was already persisted
    expect(firstMoveUpdates['n-inside-persisted']).toEqual({ x: 270, y: 210 });
    // Previously dragged-out node does NOT move
    expect(firstMoveUpdates['n-outside-persisted']).toBeUndefined();
    // Unpersisted node outside shrunk Zone is frozen in place so auto-layout does not pull it
    expect(firstMoveUpdates['n-outside-unpersisted']).toEqual({ x: 460, y: 200 });

    // Now simulate dragging n-outside-persisted back inside the moved Zone (now at x:220..520, y:150..450)
    const movedZoneRect = { x: 220, y: 150, width: 300, height: 300 };
    const returnedDevices = [
      { id: 'n-inside-persisted', x: 270, y: 210, width: 80, height: 90, zone: 'Z_A' },
      { id: 'n-outside-persisted', x: 260, y: 200, width: 80, height: 90, zone: 'Z_A' },
    ];
    expect(isNodeCenterInsideZone(returnedDevices[1], movedZoneRect)).toBe(true);

    const secondMoveUpdates = computeZoneDragPositionUpdates({
      devices: returnedDevices,
      startZoneRect: movedZoneRect,
      zoneId: 'Z_A',
      dx: -40,
      dy: 30,
      existingSavedPositions: {
        'n-inside-persisted': { x: 270, y: 210 },
        'n-outside-persisted': { x: 260, y: 200 },
      },
    });

    expect(secondMoveUpdates['n-inside-persisted']).toEqual({ x: 230, y: 240 });
    expect(secondMoveUpdates['n-outside-persisted']).toEqual({ x: 220, y: 230 });
  });

  it('exports portable JSON layout bundle, persists imported state in localStorage, and rejects mismatched topology fingerprints', () => {
    const fp = computeTopologyFingerprint([makeNode('n1', 'Z_A'), makeNode('n2', 'Z_B')]);
    const activePos = { n1: { x: 100, y: 120 }, n2: { x: 400, y: 120 } };
    const activeZones = { Z_A: { x: 40, y: 40, width: 320, height: 260, colorHex: '#06b6d4' } };

    saveNamedLayoutVersion(fp, 'Team Preset 1', activePos, activeZones);
    const bundle = buildTopologyLayoutExportBundle(fp, activePos, activeZones);
    expect(bundle.schemaVersion).toBe(1);
    expect(bundle.fingerprint).toBe(fp);
    expect(bundle.savedVersions).toHaveLength(1);

    // Clear storage to simulate opening on a friend's fresh browser
    window.localStorage.clear();
    expect(loadLayoutPositions(fp)).toEqual({});
    expect(loadZoneCustomizations(fp)).toEqual({});
    expect(loadSavedLayoutVersions(fp)).toEqual([]);

    // Import succeeds for matching topology and persists across reloads
    const okRes = importTopologyLayoutBundle({
      rawJson: JSON.stringify(bundle),
      activeFingerprint: fp,
      knownNodeIds: new Set(['n1', 'n2']),
      knownZoneIds: new Set(['Z_A', 'Z_B']),
    });
    expect(okRes.ok).toBe(true);
    expect(loadLayoutPositions(fp)).toEqual(activePos);
    expect(loadZoneCustomizations(fp)).toEqual(activeZones);
    expect(loadSavedLayoutVersions(fp)).toHaveLength(1);

    // Different backend topology metadata -> fingerprint differs -> strictly rejected
    const otherFp = computeTopologyFingerprint([makeNode('leaf1', 'CORE'), makeNode('leaf2', 'CORE')]);
    const mismatchRes = importTopologyLayoutBundle({
      rawJson: JSON.stringify(bundle),
      activeFingerprint: otherFp,
      knownNodeIds: new Set(['leaf1', 'leaf2']),
      knownZoneIds: new Set(['CORE']),
    });
    expect(mismatchRes.ok).toBe(false);
    if (!mismatchRes.ok) {
      expect(mismatchRes.error).toContain('Topology mismatch');
    }
    expect(loadLayoutPositions(otherFp)).toEqual({});

    // Malformed JSON -> strictly rejected
    const badJsonRes = importTopologyLayoutBundle({
      rawJson: '{bad-json',
      activeFingerprint: fp,
      knownNodeIds: new Set(['n1', 'n2']),
      knownZoneIds: new Set(['Z_A', 'Z_B']),
    });
    expect(badJsonRes.ok).toBe(false);
  });
});
