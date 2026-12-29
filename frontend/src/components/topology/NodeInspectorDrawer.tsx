'use client';

import React from 'react';
import { AlertTriangle, ArrowLeftRight, Cpu, Info, Link2, X } from 'lucide-react';
import { TopologyLink, TopologyNode } from '@/types/network';
import { resolveDeviceIcon } from './deviceIcons';
import { getIncidentLinks } from './layoutEngine';

export function parseCapacityMbps(rawCapacity: string): number | null {
  const clean = rawCapacity.trim().toUpperCase();
  const match = /^(\d+(?:\.\d+)?)\s*([KMG]?)$/.exec(clean);
  if (!match) {
    return null;
  }
  const value = parseFloat(match[1]);
  const unit = match[2];
  if (unit === 'G') return value * 1000;
  if (unit === 'K') return value / 1000;
  return value;
}

interface NodeInspectorDrawerProps {
  selectedNode: TopologyNode | null;
  selectedLink: TopologyLink | null;
  allLinks: TopologyLink[];
  onClose: () => void;
  onSelectLink?: (link: TopologyLink) => void;
}

export function NodeInspectorDrawer({
  selectedNode,
  selectedLink,
  allLinks,
  onClose,
  onSelectLink,
}: NodeInspectorDrawerProps) {
  if (!selectedNode && !selectedLink) {
    return null;
  }

  if (selectedNode) {
    const descriptor = resolveDeviceIcon(selectedNode.type);
    const Icon = descriptor.icon;
    const incidentLinks = getIncidentLinks(allLinks, selectedNode.id);

    const statusBadgeClass =
      selectedNode.status === 'offline'
        ? 'bg-red-500/15 text-red-400 border-red-500/40'
        : selectedNode.is_unconfigured || selectedNode.status === 'unconfigured'
          ? 'bg-amber-500/15 text-amber-400 border-amber-500/40'
          : 'bg-emerald-500/15 text-emerald-400 border-emerald-500/40';

    return (
      <aside
        className="w-full lg:w-[390px] noc-panel rounded-xl p-4 flex flex-col gap-4 max-h-[640px] overflow-y-auto shadow-xl"
        aria-label="Node Inspector"
      >
        <div className="flex items-start justify-between gap-3 border-b border-noc-border pb-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-noc-elevated border border-noc-borderStrong flex items-center justify-center shrink-0">
              <Icon className="w-5 h-5 text-noc-accent" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-noc-text truncate">{selectedNode.label}</h3>
              <p className="text-xs text-noc-muted truncate">
                {descriptor.roleLabel} · ID: <span className="font-mono">{selectedNode.id}</span>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-noc-elevated text-noc-muted hover:text-noc-text transition-colors"
            aria-label="Close inspector"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className={`px-2.5 py-0.5 text-xs font-semibold rounded-full border ${statusBadgeClass}`}>
            {selectedNode.status.toUpperCase()}
          </span>
          <span className="px-2.5 py-0.5 text-xs rounded-full bg-noc-elevated text-noc-secondary border border-noc-border">
            Zone: {selectedNode.zone}
          </span>
          {selectedNode.tier !== null && selectedNode.tier !== undefined && (
            <span className="px-2.5 py-0.5 text-xs rounded-full bg-noc-elevated text-noc-secondary border border-noc-border">
              Tier {selectedNode.tier}
            </span>
          )}
        </div>

        {descriptor.capabilityDisclosure && (
          <div className="rounded-lg border border-blue-500/35 bg-blue-500/10 p-3 text-xs text-noc-secondary flex gap-2">
            <Info className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
            <span>{descriptor.capabilityDisclosure}</span>
          </div>
        )}

        {selectedNode.warning_message && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-300 flex gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <span>{selectedNode.warning_message}</span>
          </div>
        )}

        {/* Addressing & Identity */}
        <dl className="grid grid-cols-2 gap-2.5 text-xs noc-card rounded-lg p-3">
          <div>
            <dt className="text-noc-muted">Datapath ID (DPID)</dt>
            <dd className="font-mono text-noc-text mt-0.5 break-all">
              {selectedNode.dpid || 'N/A (Endpoint)'}
            </dd>
          </div>
          <div>
            <dt className="text-noc-muted">IPv4 Address</dt>
            <dd className="font-mono text-noc-text mt-0.5">{selectedNode.ip || 'N/A'}</dd>
          </div>
          <div className="col-span-2">
            <dt className="text-noc-muted">MAC Address</dt>
            <dd className="font-mono text-noc-text mt-0.5">{selectedNode.mac || 'N/A'}</dd>
          </div>
        </dl>

        {/* Peak Port Load — strictly labeled as highest incident port load for reference */}
        <div className="noc-card rounded-lg p-3 border border-noc-border">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-noc-secondary flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-noc-accent" />
              Peak Port Load
            </span>
            <span className="text-sm font-mono font-bold text-noc-text">
              {selectedNode.load_percent !== null && selectedNode.load_percent !== undefined
                ? `${selectedNode.load_percent.toFixed(1)}%`
                : 'N/A'}
            </span>
          </div>
          <p className="mt-1.5 text-[11px] text-noc-muted leading-relaxed">
            Reference utilization of the busiest attached port. Inspect individual incident links below to pinpoint congestion.
          </p>
        </div>

        {/* Full Incident Links List (Principle II + Option C truthfulness) */}
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-noc-muted flex items-center gap-1.5">
              <Link2 className="w-3.5 h-3.5" />
              Incident Links ({incidentLinks.length})
            </h4>
          </div>

          {incidentLinks.length === 0 ? (
            <p className="text-xs text-noc-muted italic p-3 noc-card rounded-lg">
              No incident physical links reported for this node.
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              {incidentLinks.map((lnk) => {
                const capMbps = parseCapacityMbps(lnk.capacity);
                const utilPct =
                  capMbps && capMbps > 0 ? (lnk.current_traffic_mbps / capMbps) * 100 : null;
                const peer = lnk.source === selectedNode.id ? lnk.target : lnk.source;
                const isDown = lnk.discovery_status === 'DOWN';

                return (
                  <button
                    key={lnk.id}
                    type="button"
                    onClick={() => onSelectLink?.(lnk)}
                    className="text-left noc-card rounded-lg p-2.5 border border-noc-border hover:border-noc-borderStrong transition-colors"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-noc-text flex items-center gap-1.5 truncate">
                        <ArrowLeftRight className="w-3.5 h-3.5 text-noc-muted shrink-0" />
                        {selectedNode.id} ↔ {peer}
                      </span>
                      {isDown ? (
                        <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-red-500/20 text-red-400 border border-red-500/40">
                          DOWN
                        </span>
                      ) : lnk.is_congested ? (
                        <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-red-500/20 text-red-400 border border-red-500/40">
                          CONGESTED
                        </span>
                      ) : (
                        <span className="px-1.5 py-0.5 text-[10px] font-medium rounded bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                          {lnk.discovery_status}
                        </span>
                      )}
                    </div>
                    <div className="mt-1.5 grid grid-cols-3 gap-1 text-[11px] font-mono text-noc-muted">
                      <span>
                        {lnk.current_traffic_mbps.toFixed(2)} / {lnk.capacity}
                      </span>
                      <span>Load: {utilPct !== null ? `${utilPct.toFixed(1)}%` : 'N/A'}</span>
                      <span>
                        RTT: {lnk.rtt_ms !== null && lnk.rtt_ms !== undefined ? `${lnk.rtt_ms.toFixed(1)}ms` : 'N/A'}
                      </span>
                    </div>
                    {(lnk.loss_pct !== null && lnk.loss_pct !== undefined) ||
                    (lnk.src_port !== null && lnk.src_port !== undefined) ? (
                      <div className="mt-1 flex items-center justify-between text-[10px] text-noc-muted font-mono">
                        <span>
                          Ports: p{lnk.src_port ?? '?'} ↔ p{lnk.dst_port ?? '?'}
                        </span>
                        <span>
                          Loss: {lnk.loss_pct !== null && lnk.loss_pct !== undefined ? `${lnk.loss_pct.toFixed(2)}%` : 'N/A'}
                        </span>
                      </div>
                    ) : null}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </aside>
    );
  }

  // Link Inspector
  if (selectedLink) {
    const capMbps = parseCapacityMbps(selectedLink.capacity);
    const utilPct =
      capMbps && capMbps > 0 ? (selectedLink.current_traffic_mbps / capMbps) * 100 : null;

    return (
      <aside
        className="w-full lg:w-[360px] noc-panel rounded-xl p-4 flex flex-col gap-3 shadow-xl"
        aria-label="Link Inspector"
      >
        <div className="flex items-start justify-between gap-2 border-b border-noc-border pb-3">
          <div>
            <h3 className="text-sm font-bold text-noc-text">
              Link: {selectedLink.source} ↔ {selectedLink.target}
            </h3>
            <p className="text-xs font-mono text-noc-muted">{selectedLink.id}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-noc-elevated text-noc-muted hover:text-noc-text"
            aria-label="Close inspector"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <dl className="grid grid-cols-2 gap-2.5 text-xs noc-card rounded-lg p-3">
          <div>
            <dt className="text-noc-muted">Discovery Status</dt>
            <dd className="font-mono font-semibold text-noc-text mt-0.5">
              {selectedLink.discovery_status}
            </dd>
          </div>
          <div>
            <dt className="text-noc-muted">Congested Flag</dt>
            <dd
              className={`font-mono font-semibold mt-0.5 ${
                selectedLink.is_congested ? 'text-red-400' : 'text-emerald-400'
              }`}
            >
              {selectedLink.is_congested ? 'TRUE (CONGESTED)' : 'FALSE'}
            </dd>
          </div>
          <div>
            <dt className="text-noc-muted">Measured Traffic</dt>
            <dd className="font-mono text-noc-text mt-0.5">
              {selectedLink.current_traffic_mbps.toFixed(2)} Mbps
            </dd>
          </div>
          <div>
            <dt className="text-noc-muted">Capacity / Load</dt>
            <dd className="font-mono text-noc-text mt-0.5">
              {selectedLink.capacity} ({utilPct !== null ? `${utilPct.toFixed(1)}%` : 'N/A'})
            </dd>
          </div>
          <div>
            <dt className="text-noc-muted">Probe RTT</dt>
            <dd className="font-mono text-noc-text mt-0.5">
              {selectedLink.rtt_ms !== null && selectedLink.rtt_ms !== undefined
                ? `${selectedLink.rtt_ms.toFixed(2)} ms`
                : 'N/A'}
            </dd>
          </div>
          <div>
            <dt className="text-noc-muted">Packet Loss</dt>
            <dd className="font-mono text-noc-text mt-0.5">
              {selectedLink.loss_pct !== null && selectedLink.loss_pct !== undefined
                ? `${selectedLink.loss_pct.toFixed(2)}%`
                : 'N/A'}
            </dd>
          </div>
        </dl>

        {selectedLink.warning_message && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-300 flex gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <span>{selectedLink.warning_message}</span>
          </div>
        )}
      </aside>
    );
  }

  return null;
}
