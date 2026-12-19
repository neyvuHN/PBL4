'use client';

import React, { useState } from 'react';
import { Server, Search, Filter, ServerOff } from 'lucide-react';
import { TopologyData } from '@/types/network';

interface DeviceInventoryViewProps {
  topology: TopologyData | null;
  thresholdRatio: number | null;
}

export const DeviceInventoryView: React.FC<DeviceInventoryViewProps> = ({ topology, thresholdRatio }) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [filterZone, setFilterZone] = useState('ALL');

  const nodes = topology?.nodes ?? [];
  const zones = topology?.zones ?? [];
  const thresholdPercent = thresholdRatio !== null ? thresholdRatio * 100 : null;

  const filteredDevices = nodes.filter(d => {
    const q = searchTerm.toLowerCase();
    const matchSearch =
      d.label.toLowerCase().includes(q) ||
      d.id.toLowerCase().includes(q) ||
      (d.ip ?? '').toLowerCase().includes(q) ||
      (d.dpid ?? '').toLowerCase().includes(q);
    const matchZone = filterZone === 'ALL' || d.zone === filterZone;
    return matchSearch && matchZone;
  });

  return (
    <div className="glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 shadow-2xl">
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6 border-b border-slate-200 dark:border-gray-800 pb-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Server className="w-5 h-5 text-blue-600 dark:text-blue-400" />
            Devices &amp; Links Inventory (Discovered Topology)
          </h2>
          <p className="text-xs text-slate-600 dark:text-gray-400 mt-1 font-medium">
            Danh sách thiết bị thực tế được phát hiện qua SDN Controller &amp; Metadata ({nodes.length} nodes)
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-500 dark:text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              placeholder="Search Name, IP, DPID..."
              className="pl-8 pr-4 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs text-slate-900 dark:text-slate-200 placeholder-slate-400 dark:placeholder-gray-500 focus:outline-none focus:border-blue-500 w-56 font-medium"
            />
          </div>

          <div className="flex items-center gap-1 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg p-1 text-xs">
            <Filter className="w-3.5 h-3.5 text-slate-500 dark:text-gray-400 ml-1.5" />
            <select
              value={filterZone}
              onChange={e => setFilterZone(e.target.value)}
              className="bg-transparent text-slate-900 dark:text-gray-200 text-xs focus:outline-none pr-2 cursor-pointer font-medium"
            >
              <option value="ALL">All Zones</option>
              {zones.map(z => (
                <option key={z.id} value={z.id}>
                  {z.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {nodes.length === 0 ? (
        <div className="py-12 flex flex-col items-center justify-center text-slate-500 dark:text-gray-400 text-xs">
          <ServerOff className="w-9 h-9 text-rose-500 mb-2" />
          Chưa có thiết bị nào được phát hiện từ Backend Topology API.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-300 dark:border-slate-800 text-xs text-slate-900 dark:text-gray-400 uppercase tracking-wider bg-slate-100 dark:bg-slate-950/70">
                <th className="py-3 px-4 font-bold">Device</th>
                <th className="py-3 px-4 font-bold">Type</th>
                <th className="py-3 px-4 font-bold">IP Address</th>
                <th className="py-3 px-4 font-bold">OpenFlow DPID</th>
                <th className="py-3 px-4 font-bold">Zone</th>
                <th className="py-3 px-4 font-bold">Load %</th>
                <th className="py-3 px-4 text-right font-bold">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800/80 text-xs font-mono">
              {filteredDevices.map(dev => {
                const load = dev.load_percent;
                const isOverThreshold =
                  load != null && thresholdPercent !== null && load >= thresholdPercent;
                const statusBadge =
                  dev.status === 'offline'
                    ? 'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-500/10 dark:text-rose-400 dark:border-rose-500/30'
                    : dev.is_unconfigured
                    ? 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-500/10 dark:text-amber-400 dark:border-amber-500/30'
                    : 'bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-500/10 dark:text-emerald-400 dark:border-emerald-500/30';

                return (
                  <tr key={dev.id} className="hover:bg-slate-50 dark:hover:bg-slate-900/60 transition">
                    <td className="py-2.5 px-4 font-bold text-slate-900 dark:text-slate-200">
                      {dev.label}
                      {dev.sublabel ? <span className="block text-[10px] font-normal text-slate-500">{dev.sublabel}</span> : null}
                    </td>
                    <td className="py-2.5 px-4 text-slate-600 dark:text-gray-400 font-sans font-medium uppercase">{dev.type}</td>
                    <td className="py-2.5 px-4 text-emerald-700 dark:text-emerald-400 font-bold">{dev.ip || '-'}</td>
                    <td className="py-2.5 px-4 text-cyan-700 dark:text-cyan-300 font-bold">{dev.dpid || '-'}</td>
                    <td className="py-2.5 px-4 text-amber-700 dark:text-amber-300 font-sans text-[11px] font-bold">{dev.zone}</td>
                    <td className="py-2.5 px-4">
                      {load != null ? (
                        <div className="flex items-center gap-2">
                          <div className="w-20 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                            <div
                              className={`h-full ${isOverThreshold ? 'bg-rose-500' : 'bg-blue-500'}`}
                              style={{ width: `${Math.min(100, load)}%` }}
                            />
                          </div>
                          <span className="font-bold text-slate-800 dark:text-slate-200">{load}%</span>
                        </div>
                      ) : (
                        <span className="text-slate-500 dark:text-gray-400">N/A</span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 text-right font-sans">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${statusBadge}`}>
                        {dev.is_unconfigured ? 'unconfigured' : dev.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
