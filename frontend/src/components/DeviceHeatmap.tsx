'use client';

import React from 'react';
import { Activity, ShieldAlert, CheckCircle2, AlertTriangle, ServerOff } from 'lucide-react';
import { TopologyData } from '@/types/network';

interface DeviceHeatmapProps {
  topology: TopologyData | null;
  thresholdRatio: number | null;
}

export const DeviceHeatmap: React.FC<DeviceHeatmapProps> = ({ topology, thresholdRatio }) => {
  const nodes = topology?.nodes ?? [];
  const activeFlowNodeIds = new Set<string>();
  topology?.active_flow_paths?.forEach(fp => {
    fp.path_nodes?.forEach(id => activeFlowNodeIds.add(id.toLowerCase()));
  });

  const thresholdPercent = thresholdRatio !== null ? thresholdRatio * 100 : null;

  const classified = nodes.map(n => {
    const load = n.load_percent;
    let health: 'offline' | 'warning' | 'active' | 'normal' = 'normal';
    if (n.status === 'offline') {
      health = 'offline';
    } else if (
      n.is_unconfigured ||
      (load != null && thresholdPercent !== null && load >= thresholdPercent)
    ) {
      health = 'warning';
    } else if (activeFlowNodeIds.has(n.id.toLowerCase())) {
      health = 'active';
    }
    return { ...n, health };
  });

  const countNormal = classified.filter(d => d.health === 'normal' || d.health === 'active').length;
  const countWarning = classified.filter(d => d.health === 'warning').length;
  const countOffline = classified.filter(d => d.health === 'offline').length;

  return (
    <div className="glass-panel p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col h-full">
      <div className="flex items-center justify-between mb-3 border-b border-slate-200 dark:border-gray-800 pb-2">
        <h2 className="text-sm font-bold text-slate-900 dark:text-gray-200 flex items-center gap-2">
          <Activity className="w-4 h-4 text-emerald-500" />
          Device Health Matrix &amp; HeatMap
        </h2>
        <span className="text-[11px] text-slate-500 dark:text-gray-400 font-medium">
          {nodes.length} Devices Discovered
        </span>
      </div>

      {nodes.length === 0 ? (
        <div className="py-10 flex flex-col items-center justify-center text-slate-500 dark:text-gray-400 text-xs">
          <ServerOff className="w-8 h-8 text-rose-500 mb-2" />
          Chưa có thiết bị thực tế từ Topology API.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-2 mb-3">
            <div className="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/20 text-center">
              <div className="text-xs text-slate-700 dark:text-gray-400 font-medium flex items-center justify-center gap-1">
                <CheckCircle2 className="w-3 h-3 text-emerald-600 dark:text-emerald-400" /> Online
              </div>
              <div className="text-lg font-bold text-emerald-700 dark:text-emerald-400">{countNormal}</div>
            </div>

            <div className="p-2 rounded-lg bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 text-center">
              <div className="text-xs text-slate-700 dark:text-gray-400 font-medium flex items-center justify-center gap-1">
                <AlertTriangle className="w-3 h-3 text-amber-600 dark:text-amber-400" /> Attention
              </div>
              <div className="text-lg font-bold text-amber-700 dark:text-amber-400">{countWarning}</div>
            </div>

            <div className="p-2 rounded-lg bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 text-center">
              <div className="text-xs text-slate-700 dark:text-gray-400 font-medium flex items-center justify-center gap-1">
                <ShieldAlert className="w-3 h-3 text-rose-600 dark:text-rose-400" /> Offline
              </div>
              <div className="text-lg font-bold text-rose-700 dark:text-rose-400">{countOffline}</div>
            </div>
          </div>

          <div className="flex-1">
            <p className="text-[11px] text-slate-700 dark:text-gray-400 mb-2 font-semibold">OpenFlow Node Status Grid:</p>
            <div className="grid grid-cols-4 sm:grid-cols-7 gap-1.5">
              {classified.map(dev => {
                let bg = 'bg-emerald-100 text-emerald-950 border-emerald-300 dark:bg-emerald-500/20 dark:border-emerald-500/40 dark:text-emerald-300';
                let dot = 'bg-emerald-600 dark:bg-emerald-400';

                if (dev.health === 'offline') {
                  bg = 'bg-rose-100 text-rose-950 border-rose-300 dark:bg-rose-500/30 dark:border-rose-500/60 dark:text-rose-200';
                  dot = 'bg-rose-600 dark:bg-rose-500';
                } else if (dev.health === 'warning') {
                  bg = 'bg-amber-100 text-amber-950 border-amber-300 dark:bg-amber-500/25 dark:border-amber-500/50 dark:text-amber-300';
                  dot = 'bg-amber-600 dark:bg-amber-400';
                } else if (dev.health === 'active') {
                  bg = 'bg-blue-100 text-blue-950 border-blue-300 dark:bg-blue-500/25 dark:border-blue-500/50 dark:text-blue-300';
                  dot = 'bg-blue-600 dark:bg-blue-400';
                }

                return (
                  <div
                    key={dev.id}
                    title={`${dev.label} (${dev.id}) - Status: ${dev.status}`}
                    className={`p-1.5 rounded border text-[10px] font-mono flex flex-col items-center justify-center font-bold ${bg}`}
                  >
                    <span className={`w-1.5 h-1.5 rounded-full mb-1 ${dot}`} />
                    <span className="truncate w-full text-center tracking-tight">{dev.id.toUpperCase()}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
