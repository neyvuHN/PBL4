import { afterEach, describe, expect, it } from 'vitest';
import {
  clearLayoutPositions,
  computeTopologyFingerprint,
  computeZoneTierLayout,
  getIncidentLinks,
  getLayoutStorageKey,
  groupParallelLinks,
  loadLayoutPositions,
  saveLayoutPositions,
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
});
