'use client';

import React, { useMemo, useState } from 'react';
import { Activity, ArrowRight, Flame, Network } from 'lucide-react';
import { parseCapacityMbps } from '@/components/topology/NodeInspectorDrawer';
import {
  NetworkStatusPayload,
  OperationalConnectionState,
  TopFlowInfo,
  TopologyData,
  TopologyLink,
} from '@/types/network';

export type TopNLimit = number | 'all';

const TOP_N_PRESETS: ReadonlyArray<TopNLimit> = [3, 5, 10, 20, 'all'];

export interface InfrastructureHealthSummary {
  totalNodes: number;
  onlineNodes: number;
  offlineNodes: number;
  unconfiguredNodes: number;
  totalLinks: number;
  discoveredLinks: number;
  expectedLinks: number;
  congestedLinks: number;
  downLinks: number;
}

export interface RankedHotLink {
  link: TopologyLink;
  capacityMbps: number | null;
  utilizationPct: number | null;
  isDown: boolean;
}

/**
 * Computes honest node and link health counts directly from discovered topology payload.
 * Never assumes fixed link/node totals (Principle XI).
 */
export function computeInfrastructureHealth(
  topology: TopologyData | null
): InfrastructureHealthSummary | null {
  if (!topology) {
    return null;
  }

  let onlineNodes = 0;
  let offlineNodes = 0;
  let unconfiguredNodes = 0;

  for (const node of topology.nodes) {
    if (node.status === 'offline') {
      offlineNodes += 1;
    } else if (node.is_unconfigured || node.status === 'unconfigured') {
      unconfiguredNodes += 1;
    } else {
      onlineNodes += 1;
    }
  }

  let discoveredLinks = 0;
  let expectedLinks = 0;
  let congestedLinks = 0;
  let downLinks = 0;

  for (const link of topology.links) {
    if (link.discovery_status === 'DOWN') {
      downLinks += 1;
    } else if (link.discovery_status === 'EXPECTED') {
      expectedLinks += 1;
    } else {
      discoveredLinks += 1;
    }

    if (link.is_congested) {
      congestedLinks += 1;
    }
  }

  return {
    totalNodes: topology.nodes.length,
    onlineNodes,
    offlineNodes,
    unconfiguredNodes,
    totalLinks: topology.links.length,
    discoveredLinks,
    expectedLinks,
    congestedLinks,
    downLinks,
  };
}

/**
 * Ranks physical links by network exception priority (`DOWN` -> `CONGESTED` -> % utilization desc)
 * so failed links (0 Mbps) still surface at the top alongside overloaded links.
 */
export function selectTopHotLinks(links: TopologyLink[], topN: TopNLimit): RankedHotLink[] {
  const ranked: RankedHotLink[] = links.map((link) => {
    const capacityMbps = parseCapacityMbps(link.capacity);
    const utilizationPct =
      capacityMbps !== null && capacityMbps > 0
        ? (link.current_traffic_mbps / capacityMbps) * 100
        : null;
    return {
      link,
      capacityMbps,
      utilizationPct,
      isDown: link.discovery_status === 'DOWN',
    };
  });

  ranked.sort((a, b) => {
    const tierA = a.isDown ? 0 : a.link.is_congested ? 1 : 2;
    const tierB = b.isDown ? 0 : b.link.is_congested ? 1 : 2;
    if (tierA !== tierB) return tierA - tierB;

    const utilA = a.utilizationPct ?? -1;
    const utilB = b.utilizationPct ?? -1;
    if (utilA !== utilB) return utilB - utilA;

    if (a.link.current_traffic_mbps !== b.link.current_traffic_mbps) {
      return b.link.current_traffic_mbps - a.link.current_traffic_mbps;
    }

    return a.link.id.localeCompare(b.link.id);
  });

  if (topN === 'all') {
    return ranked;
  }
  const safeLimit = Math.max(1, Math.floor(topN));
  return ranked.slice(0, safeLimit);
}

/**
 * Selects the top N active elephant flows from `status.top_flows`, sorted by bandwidth descending.
 */
export function selectTopHeavyFlows(flows: TopFlowInfo[], topN: TopNLimit): TopFlowInfo[] {
  const sorted = [...flows].sort((a, b) => {
    if (b.bandwidth_mbps !== a.bandwidth_mbps) {
      return b.bandwidth_mbps - a.bandwidth_mbps;
    }
    if (b.packet_rate_pps !== a.packet_rate_pps) {
      return b.packet_rate_pps - a.packet_rate_pps;
    }
    return a.flow_id.localeCompare(b.flow_id);
  });

  if (topN === 'all') {
    return sorted;
  }
  const safeLimit = Math.max(1, Math.floor(topN));
  return sorted.slice(0, safeLimit);
}

interface InfrastructureHealthBarProps {
  topology: TopologyData | null;
  connectionState: OperationalConnectionState;
  onOpenTopology: () => void;
}

export function InfrastructureHealthBar({
  topology,
  connectionState,
  onOpenTopology,
}: InfrastructureHealthBarProps) {
  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' || connectionState === 'BACKEND_OFFLINE';
  const health = useMemo(() => computeInfrastructureHealth(topology), [topology]);

  return (
    <div className="noc-panel rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3 text-xs min-w-0">
        <div className="w-8 h-8 rounded-lg bg-blue-500/15 border border-blue-500/30 flex items-center justify-center shrink-0">
          <Network className="w-4 h-4 text-noc-accent" />
        </div>
        <div className="min-w-0 flex flex-col gap-0.5">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-bold text-noc-text">Infrastructure Health:</span>
            {isDisconnected || !health ? (
              <span className="text-noc-secondary font-mono">
                Unavailable (Backend disconnected)
              </span>
            ) : (
              <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
                <span className="px-2 py-0.5 rounded-full bg-noc-card border border-noc-border text-noc-text">
                  {health.totalNodes} devices ({health.onlineNodes} online
                  {health.offlineNodes > 0 ? ` · ${health.offlineNodes} offline` : ''}
                  {health.unconfiguredNodes > 0 ? ` · ${health.unconfiguredNodes} uncfg` : ''})
                </span>
                <span className="px-2 py-0.5 rounded-full bg-noc-card border border-noc-border text-noc-text">
                  {health.totalLinks} links ({health.discoveredLinks} discovered
                  {health.expectedLinks > 0 ? ` · ${health.expectedLinks} expected` : ''})
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full border ${
                    health.congestedLinks > 0
                      ? 'bg-red-500/15 border-red-500/40 text-red-400 font-bold'
                      : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                  }`}
                >
                  {health.congestedLinks} congested
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full border ${
                    health.downLinks > 0
                      ? 'bg-red-500/15 border-red-500/40 text-red-400 font-bold'
                      : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                  }`}
                >
                  {health.downLinks} DOWN
                </span>
              </div>
            )}
          </div>
        </div>
      </div>

      <button
        type="button"
        onClick={onOpenTopology}
        className="px-3.5 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors shrink-0"
      >
        <span>Open Topology Map</span>
        <ArrowRight className="w-3.5 h-3.5" />
      </button>
    </div>
  );
}

interface TopNNetworkPanelsProps {
  topology: TopologyData | null;
  status: NetworkStatusPayload | null;
  connectionState: OperationalConnectionState;
}

export function TopNNetworkPanels({
  topology,
  status,
  connectionState,
}: TopNNetworkPanelsProps) {
  const [topN, setTopN] = useState<TopNLimit>(5);

  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' || connectionState === 'BACKEND_OFFLINE';

  const allLinks = useMemo(() => topology?.links ?? [], [topology?.links]);
  const allFlows = useMemo(() => status?.top_flows ?? [], [status?.top_flows]);

  const hotLinks = useMemo(() => selectTopHotLinks(allLinks, topN), [allLinks, topN]);
  const heavyFlows = useMemo(() => selectTopHeavyFlows(allFlows, topN), [allFlows, topN]);

  const topNTitle = topN === 'all' ? 'All' : `Top ${topN}`;

  return (
    <section className="flex flex-col gap-3" aria-label="Network Top-N & Exception Overview">
      {/* Shared Top-N Selector Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <div className="flex items-center gap-2 text-xs">
          <span className="font-bold text-noc-text uppercase tracking-wider">
            Network-Wide Hotspots & Exceptions
          </span>
          <span className="text-noc-muted font-mono">({topNTitle})</span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-noc-muted font-medium">Show N:</span>
          <div
            className="flex items-center rounded-lg border border-noc-border bg-noc-panel overflow-hidden"
            role="group"
            aria-label="Top N Presets"
          >
            {TOP_N_PRESETS.map((preset) => {
              const active = topN === preset;
              return (
                <button
                  key={String(preset)}
                  type="button"
                  onClick={() => setTopN(preset)}
                  className={`px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                    active
                      ? 'bg-blue-600 text-white'
                      : 'text-noc-secondary hover:text-noc-text hover:bg-noc-elevated'
                  }`}
                >
                  {preset === 'all' ? 'All' : preset}
                </button>
              );
            })}
          </div>
          <input
            type="number"
            min={1}
            max={500}
            aria-label="Custom Top N"
            value={topN === 'all' ? '' : topN}
            placeholder="N"
            onChange={(ev) => {
              const raw = ev.target.value.trim();
              if (!raw) return;
              const parsed = Number(raw);
              if (Number.isFinite(parsed) && parsed >= 1) {
                setTopN(Math.min(500, Math.floor(parsed)));
              }
            }}
            className="w-16 rounded-lg px-2 py-1 text-xs font-mono bg-noc-input text-noc-text border border-noc-borderStrong"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        {/* Top-N Hot Links */}
        <div className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
              <Flame className="w-4 h-4 text-amber-400" />
              Hot Links ({hotLinks.length} / {allLinks.length})
            </h3>
            <span className="text-[11px] text-noc-muted font-mono">
              DOWN / CONGESTED → % Util
            </span>
          </div>

          {isDisconnected ? (
            <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
              Unavailable while backend is disconnected.
            </p>
          ) : hotLinks.length === 0 ? (
            <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
              No physical links discovered yet.
            </p>
          ) : (
            <div className="flex flex-col gap-2 max-h-[300px] overflow-y-auto pr-1">
              {hotLinks.map(({ link, utilizationPct, isDown }) => {
                const barWidth =
                  utilizationPct !== null ? Math.min(100, Math.max(0, utilizationPct)) : 0;
                const barTone = isDown || link.is_congested
                  ? 'bg-red-500'
                  : utilizationPct !== null && utilizationPct >= 75
                    ? 'bg-amber-400'
                    : 'bg-blue-500';

                return (
                  <div
                    key={link.id}
                    className="noc-card rounded-xl px-3 py-2.5 text-xs flex flex-col gap-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono font-semibold text-noc-text truncate">
                          {link.source} ↔ {link.target}
                        </span>
                        <span className="text-[11px] font-mono text-noc-muted shrink-0">
                          p{link.src_port ?? '?'} ↔ p{link.dst_port ?? '?'}
                        </span>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        <span className="font-mono text-noc-secondary">
                          {link.current_traffic_mbps.toFixed(2)} / {link.capacity}
                          {utilizationPct !== null ? ` (${utilizationPct.toFixed(1)}%)` : ''}
                        </span>
                        {isDown ? (
                          <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-red-500/20 text-red-400 border border-red-500/40">
                            DOWN
                          </span>
                        ) : link.is_congested ? (
                          <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-red-500/20 text-red-400 border border-red-500/40">
                            CONGESTED
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 text-[10px] font-medium rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                            {link.discovery_status}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-3">
                      <div className="flex-1 h-1.5 rounded-full bg-noc-elevated overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${barTone}`}
                          style={{ width: `${barWidth}%` }}
                        />
                      </div>
                      <span className="text-[10px] font-mono text-noc-muted shrink-0">
                        RTT:{' '}
                        {link.rtt_ms !== null && link.rtt_ms !== undefined
                          ? `${link.rtt_ms.toFixed(1)} ms`
                          : 'N/A'}{' '}
                        · Loss:{' '}
                        {link.loss_pct !== null && link.loss_pct !== undefined
                          ? `${link.loss_pct.toFixed(2)}%`
                          : 'N/A'}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Top-N Heavy Flows */}
        <div className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
              <Activity className="w-4 h-4 text-noc-accent" />
              Heavy Flows ({heavyFlows.length} / {allFlows.length})
            </h3>
            <span className="text-[11px] text-noc-muted font-mono">
              Per-switch OpenFlow 5-tuple
            </span>
          </div>

          {isDisconnected ? (
            <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
              Unavailable while backend is disconnected.
            </p>
          ) : heavyFlows.length === 0 ? (
            <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
              Network idle — zero active elephant flows reported.
            </p>
          ) : (
            <div className="flex flex-col gap-2 max-h-[300px] overflow-y-auto pr-1">
              {heavyFlows.map((flow) => (
                <div
                  key={flow.flow_id}
                  className="noc-card rounded-xl px-3 py-2.5 text-xs flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="font-mono font-semibold text-noc-text truncate">
                      {flow.src_ip} → {flow.dst_ip} ({flow.protocol}
                      {flow.dst_port ? `:${flow.dst_port}` : ''})
                    </div>
                    <div className="text-[11px] text-noc-muted font-mono truncate">
                      Switch: {flow.switch_name} · Prio {flow.priority} ·{' '}
                      {flow.packet_rate_pps.toFixed(0)} pps
                    </div>
                  </div>
                  <span className="font-mono font-bold text-noc-accent shrink-0">
                    {flow.bandwidth_mbps.toFixed(2)} Mbps
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
