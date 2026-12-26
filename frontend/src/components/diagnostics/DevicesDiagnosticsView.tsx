'use client';

import React, { useMemo, useState } from 'react';
import { Activity, Info, Link2, Radio, Search, Server } from 'lucide-react';
import { resolveDeviceIcon } from '@/components/topology/deviceIcons';
import { parseCapacityMbps } from '@/components/topology/NodeInspectorDrawer';
import { NetworkStatusPayload, OperationalConnectionState, TopologyData } from '@/types/network';

interface DevicesDiagnosticsViewProps {
  topology: TopologyData | null;
  status: NetworkStatusPayload | null;
  connectionState: OperationalConnectionState;
}

export function DevicesDiagnosticsView({
  topology,
  status,
  connectionState,
}: DevicesDiagnosticsViewProps) {
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [zoneFilter, setZoneFilter] = useState<string>('ALL');

  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' || connectionState === 'BACKEND_OFFLINE';

  const zones = topology?.zones ?? [];
  const nodes = useMemo(() => topology?.nodes ?? [], [topology?.nodes]);
  const links = topology?.links ?? [];
  const portEvents = status?.port_events ?? [];
  const topFlows = status?.top_flows ?? [];

  const filteredNodes = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return nodes.filter((node) => {
      if (zoneFilter !== 'ALL' && node.zone !== zoneFilter) {
        return false;
      }
      if (!q) {
        return true;
      }
      return [node.id, node.label, node.type, node.zone, node.ip, node.mac, node.dpid]
        .filter(Boolean)
        .some((field) => String(field).toLowerCase().includes(q));
    });
  }, [nodes, searchQuery, zoneFilter]);

  if (isDisconnected) {
    return (
      <div className="noc-panel rounded-2xl p-8 text-center">
        <p className="text-sm font-bold text-noc-text">Devices & Diagnostics Unavailable</p>
        <p className="text-xs text-noc-muted mt-1">
          Backend orchestrator is disconnected. Zero synthetic device or probe records generated.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      {/* Search & Zone Filter Bar */}
      <div className="noc-panel rounded-2xl p-4 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-noc-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search devices by name, ID, IP, MAC, DPID, type, or zone..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-xl pl-9 pr-3 py-2 text-xs bg-noc-input text-noc-text border border-noc-borderStrong"
          />
        </div>

        <select
          aria-label="Filter by Zone"
          value={zoneFilter}
          onChange={(e) => setZoneFilter(e.target.value)}
          className="rounded-xl px-3 py-2 text-xs bg-noc-input text-noc-text border border-noc-borderStrong"
        >
          <option value="ALL">All Zones ({nodes.length})</option>
          {zones.map((z) => (
            <option key={z.id} value={z.id}>
              {z.name}
            </option>
          ))}
        </select>
      </div>

      {/* Discovered Devices Inventory */}
      <section className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
            <Server className="w-4 h-4 text-noc-accent" />
            Discovered Devices ({filteredNodes.length})
          </h3>
          <span className="text-[11px] text-noc-muted">
            Peak Port Load = busiest attached link (reference only)
          </span>
        </div>

        {filteredNodes.length === 0 ? (
          <p className="noc-card rounded-xl p-4 text-xs text-noc-muted">
            No discovered devices match the active search/zone filter.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-noc-border text-noc-muted">
                  <th className="py-2 pr-3 font-semibold">Device</th>
                  <th className="py-2 px-3 font-semibold">Role & Capability</th>
                  <th className="py-2 px-3 font-semibold">Zone / Tier</th>
                  <th className="py-2 px-3 font-semibold">IP / MAC / DPID</th>
                  <th className="py-2 px-3 font-semibold">Status</th>
                  <th className="py-2 pl-3 font-semibold text-right">Peak Port Load</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-noc-border">
                {filteredNodes.map((node) => {
                  const desc = resolveDeviceIcon(node.type);
                  const Icon = desc.icon;
                  const statusTone =
                    node.status === 'offline'
                      ? 'text-red-400 bg-red-500/15 border-red-500/40'
                      : node.is_unconfigured || node.status === 'unconfigured'
                        ? 'text-amber-400 bg-amber-500/15 border-amber-500/40'
                        : 'text-emerald-400 bg-emerald-500/15 border-emerald-500/40';

                  return (
                    <tr key={node.id} className="hover:bg-noc-surface/60">
                      <td className="py-2.5 pr-3">
                        <div className="flex items-center gap-2">
                          <Icon className="w-4 h-4 text-noc-accent shrink-0" />
                          <div>
                            <div className="font-semibold text-noc-text">{node.label}</div>
                            <div className="text-[11px] font-mono text-noc-muted">{node.id}</div>
                          </div>
                        </div>
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="text-noc-secondary">{desc.roleLabel}</div>
                        {desc.capabilityDisclosure && (
                          <div className="mt-0.5 flex items-center gap-1 text-[10px] text-blue-400">
                            <Info className="w-3 h-3 shrink-0" />
                            <span>OpenFlow Forwarding Switch</span>
                          </div>
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-noc-secondary">
                        {node.zone}
                        {node.tier !== null && node.tier !== undefined ? ` / T${node.tier}` : ''}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px] text-noc-muted">
                        <div>IP: {node.ip || 'N/A'}</div>
                        <div>MAC: {node.mac || 'N/A'}</div>
                        {node.dpid && <div>DPID: {node.dpid}</div>}
                      </td>
                      <td className="py-2.5 px-3">
                        <span className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${statusTone}`}>
                          {node.status.toUpperCase()}
                        </span>
                      </td>
                      <td className="py-2.5 pl-3 text-right font-mono font-semibold text-noc-text">
                        {node.load_percent !== null && node.load_percent !== undefined
                          ? `${node.load_percent.toFixed(1)}%`
                          : 'N/A'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Physical Links & Active Probe Metrics */}
      <section className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
        <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
          <Link2 className="w-4 h-4 text-noc-accent" />
          Physical Links & Active Probe Diagnostics ({links.length})
        </h3>

        {links.length === 0 ? (
          <p className="noc-card rounded-xl p-4 text-xs text-noc-muted">
            No physical links discovered.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-noc-border text-noc-muted">
                  <th className="py-2 pr-3 font-semibold">Link Endpoints</th>
                  <th className="py-2 px-3 font-semibold">Ports</th>
                  <th className="py-2 px-3 font-semibold">Throughput / Capacity</th>
                  <th className="py-2 px-3 font-semibold">Probe RTT / Loss</th>
                  <th className="py-2 pl-3 font-semibold text-right">Link State</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-noc-border">
                {links.map((lnk) => {
                  const capMbps = parseCapacityMbps(lnk.capacity);
                  const utilPct =
                    capMbps && capMbps > 0 ? (lnk.current_traffic_mbps / capMbps) * 100 : null;
                  const isDown = lnk.discovery_status === 'DOWN';

                  return (
                    <tr key={lnk.id} className="hover:bg-noc-surface/60">
                      <td className="py-2 pr-3 font-mono font-semibold text-noc-text">
                        {lnk.source} ↔ {lnk.target}
                      </td>
                      <td className="py-2 px-3 font-mono text-noc-muted">
                        p{lnk.src_port ?? '?'} ↔ p{lnk.dst_port ?? '?'}
                      </td>
                      <td className="py-2 px-3 font-mono text-noc-secondary">
                        {lnk.current_traffic_mbps.toFixed(2)} / {lnk.capacity}{' '}
                        {utilPct !== null ? `(${utilPct.toFixed(1)}%)` : ''}
                      </td>
                      <td className="py-2 px-3 font-mono text-noc-muted">
                        {lnk.rtt_ms !== null && lnk.rtt_ms !== undefined
                          ? `${lnk.rtt_ms.toFixed(2)} ms`
                          : 'N/A'}{' '}
                        /{' '}
                        {lnk.loss_pct !== null && lnk.loss_pct !== undefined
                          ? `${lnk.loss_pct.toFixed(2)}%`
                          : 'N/A'}
                      </td>
                      <td className="py-2 pl-3 text-right">
                        {isDown ? (
                          <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-red-500/20 text-red-400 border border-red-500/40">
                            DOWN
                          </span>
                        ) : lnk.is_congested ? (
                          <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-red-500/20 text-red-400 border border-red-500/40">
                            CONGESTED
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 text-[10px] font-medium rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                            {lnk.discovery_status}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Top Heavy Flows */}
        <section className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
          <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
            <Activity className="w-4 h-4 text-noc-accent" />
            Active Top Heavy Flows ({topFlows.length})
          </h3>
          {topFlows.length === 0 ? (
            <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
              Network idle — zero active elephant flows reported.
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              {topFlows.map((flow) => (
                <div
                  key={flow.flow_id}
                  className="noc-card rounded-xl p-3 text-xs flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="font-mono font-semibold text-noc-text truncate">
                      {flow.src_ip} → {flow.dst_ip} ({flow.protocol}
                      {flow.dst_port ? `:${flow.dst_port}` : ''})
                    </div>
                    <div className="text-[11px] text-noc-muted font-mono">
                      Switch: {flow.switch_name} · Prio {flow.priority} · {flow.packet_rate_pps.toFixed(0)} pps
                    </div>
                  </div>
                  <span className="font-mono font-bold text-noc-accent shrink-0">
                    {flow.bandwidth_mbps.toFixed(2)} Mbps
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* OFPT_PORT_STATUS Live Feed */}
        <section className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
          <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
            <Radio className="w-4 h-4 text-amber-400" />
            OFPT_PORT_STATUS Events ({portEvents.length})
          </h3>
          {portEvents.length === 0 ? (
            <p className="noc-card rounded-xl p-3 text-xs text-noc-muted">
              No OpenFlow port status events recorded in this session.
            </p>
          ) : (
            <div className="flex flex-col gap-2 max-h-[260px] overflow-y-auto">
              {portEvents.map((ev, idx) => (
                <div
                  key={`${String(ev.dpid)}-${ev.port_no}-${ev.timestamp}-${idx}`}
                  className="noc-card rounded-xl p-2.5 text-xs flex items-center justify-between gap-2"
                >
                  <div>
                    <div className="font-mono font-semibold text-noc-text">
                      DPID {String(ev.dpid)} · {ev.port_name || `port ${ev.port_no}`}
                    </div>
                    <div className="text-[11px] text-noc-muted">Reason: {ev.reason}</div>
                  </div>
                  <span
                    className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${
                      ev.link_down || ev.status === 'DOWN'
                        ? 'bg-red-500/20 text-red-400 border-red-500/40'
                        : 'bg-emerald-500/15 text-emerald-400 border-emerald-500/40'
                    }`}
                  >
                    {ev.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
