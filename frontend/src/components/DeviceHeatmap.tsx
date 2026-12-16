'use client';

import React from 'react';
import { Activity, ShieldAlert, CheckCircle2, AlertTriangle } from 'lucide-react';
import { RoutingPath } from '@/lib/simulator';

interface DeviceHeatmapProps {
  activePath?: RoutingPath | string;
  activePathId?: string;
  routingState?: string;
  isSpikeActive: boolean;
  bandwidth: number;
}

export const DeviceHeatmap: React.FC<DeviceHeatmapProps> = ({
  activePath = 'PRIMARY',
  activePathId,
  routingState = 'DEFAULT',
  isSpikeActive,
  bandwidth,
}) => {
  // 17 Switches & Hosts Health Matrix
  const devices = [
    { id: 's1', name: 'S1 (ISP)', type: 'switch', status: isSpikeActive ? 'attention' : 'clear' },
    { id: 's2', name: 'S2 (Router)', type: 'switch', status: 'clear' },
    { id: 's3', name: 'S3 (Firewall)', type: 'firewall', status: 'clear' },
    { id: 's4', name: 'S4 (OVS Edge)', type: 'switch', status: 'clear' },
    { id: 's5', name: 'S5 (Load Balancer)', type: 'lb', status: 'clear' },
    { id: 's6', name: 'S6 (Office Acc)', type: 'switch', status: 'clear' },
    { id: 's7', name: 'S7 (Core 1)', type: 'core', status: isSpikeActive ? 'attention' : 'clear' },
    { id: 's8', name: 'S8 (Core 2)', type: 'core', status: 'clear' },
    { id: 's9', name: 'S9 (DC Public)', type: 'core', status: 'clear' },
    { id: 's10', name: 'S10 (DC Int)', type: 'core', status: 'clear' },
    { id: 's11', name: 'S11 (Acc A)', type: 'switch', status: isSpikeActive ? 'attention' : 'clear' },
    { id: 's12', name: 'S12 (Edge A)', type: 'switch', status: isSpikeActive ? 'surge' : 'clear' },
    { id: 's13', name: 'S13 (Acc B)', type: 'switch', status: 'clear' },
    { id: 's14', name: 'S14 (Edge B)', type: 'switch', status: 'clear' },
    { id: 's15', name: 'S15 (WAN1 Path A)', type: 'wan', status: (activePathId === '15' || activePathId === 's15') ? 'active' : 'clear' },
    { id: 's16', name: 'S16 (WAN2 Path B)', type: 'wan', status: isSpikeActive ? 'surge' : ((activePathId === '16' || activePathId === 's16' || (!activePathId && routingState !== 'STEERED')) ? (bandwidth > 70 ? 'attention' : 'active') : 'clear') },
    { id: 's17', name: 'S17 (WAN3 Backup)', type: 'wan', status: (activePathId === '17' || activePathId === 's17' || (!activePathId && routingState === 'STEERED')) ? 'attention' : 'clear' },
    { id: 'h_a1', name: 'Host Emp A1', type: 'host', status: 'clear' },
    { id: 'h_traf_a', name: 'TrafGen Site A', type: 'host', status: isSpikeActive ? 'surge' : 'clear' },
    { id: 'h_web1', name: 'Web Server 1', type: 'server', status: isSpikeActive ? 'attention' : 'clear' },
    { id: 'h_db', name: 'Database Server', type: 'server', status: 'clear' },
  ];

  const countClear = devices.filter(d => d.status === 'clear' || d.status === 'active').length;
  const countAttention = devices.filter(d => d.status === 'attention').length;
  const countSurge = devices.filter(d => d.status === 'surge').length;
  const total = devices.length;

  return (
    <div className="glass-panel p-4 rounded-xl border border-gray-800 flex flex-col h-full">
      {/* Title Header */}
      <div className="flex items-center justify-between mb-3 border-b border-gray-800 pb-2">
        <h2 className="text-sm font-bold text-gray-200 flex items-center gap-2">
          <Activity className="w-4 h-4 text-emerald-400" />
          Device Health Matrix & HeatMap
        </h2>
        <span className="text-[11px] text-gray-400 font-medium">
          {total} Devices Monitored
        </span>
      </div>

      {/* Summary Metrics Row */}
      <div className="grid grid-cols-3 gap-2 mb-3">
        <div className="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/20 text-center">
          <div className="text-xs text-slate-700 dark:text-gray-400 font-medium flex items-center justify-center gap-1">
            <CheckCircle2 className="w-3 h-3 text-emerald-600 dark:text-emerald-400" /> Normal
          </div>
          <div className="text-lg font-bold text-emerald-700 dark:text-emerald-400">{countClear}</div>
        </div>

        <div className="p-2 rounded-lg bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 text-center">
          <div className="text-xs text-slate-700 dark:text-gray-400 font-medium flex items-center justify-center gap-1">
            <AlertTriangle className="w-3 h-3 text-amber-600 dark:text-amber-400" /> Attention
          </div>
          <div className="text-lg font-bold text-amber-700 dark:text-amber-400">{countAttention}</div>
        </div>

        <div className="p-2 rounded-lg bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 text-center">
          <div className="text-xs text-slate-700 dark:text-gray-400 font-medium flex items-center justify-center gap-1">
            <ShieldAlert className="w-3 h-3 text-rose-600 dark:text-rose-400" /> Critical/Surge
          </div>
          <div className="text-lg font-bold text-rose-700 dark:text-rose-400">{countSurge}</div>
        </div>
      </div>

      {/* Grid Tile Matrix */}
      <div className="flex-1">
        <p className="text-[11px] text-slate-700 dark:text-gray-400 mb-2 font-semibold">OpenFlow Node Status Grid:</p>
        <div className="grid grid-cols-7 gap-1.5">
          {devices.map(dev => {
            let bg = 'bg-emerald-100 text-emerald-950 border-emerald-300 dark:bg-emerald-500/20 dark:border-emerald-500/40 dark:text-emerald-300';
            let dot = 'bg-emerald-600 dark:bg-emerald-400';

            if (dev.status === 'surge') {
              bg = 'bg-rose-100 text-rose-950 border-rose-300 dark:bg-rose-500/30 dark:border-rose-500/60 dark:text-rose-200 animate-pulse glow-rose';
              dot = 'bg-rose-600 dark:bg-rose-500';
            } else if (dev.status === 'attention') {
              bg = 'bg-amber-100 text-amber-950 border-amber-300 dark:bg-amber-500/25 dark:border-amber-500/50 dark:text-amber-300';
              dot = 'bg-amber-600 dark:bg-amber-400';
            } else if (dev.status === 'active') {
              bg = 'bg-blue-100 text-blue-950 border-blue-300 dark:bg-blue-500/25 dark:border-blue-500/50 dark:text-blue-300';
              dot = 'bg-blue-600 dark:bg-blue-400';
            }

            return (
              <div
                key={dev.id}
                title={`${dev.name} - Status: ${dev.status.toUpperCase()}`}
                className={`p-1.5 rounded border text-[10px] font-mono flex flex-col items-center justify-center transition-all hover:scale-105 cursor-pointer font-bold ${bg}`}
              >
                <span className={`w-1.5 h-1.5 rounded-full mb-1 ${dot}`} />
                <span className="truncate w-full text-center tracking-tight">{dev.id.toUpperCase()}</span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
