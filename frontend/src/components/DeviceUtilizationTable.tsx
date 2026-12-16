'use client';

import React from 'react';
import { Server, Cpu, HardDrive } from 'lucide-react';
import { RoutingPath } from '@/lib/simulator';

interface DeviceUtilizationTableProps {
  activePath?: RoutingPath | string;
  activePathId?: string;
  routingState?: string;
  isSpikeActive: boolean;
  bandwidth: number;
}

export const DeviceUtilizationTable: React.FC<DeviceUtilizationTableProps> = ({
  activePath = 'PRIMARY',
  activePathId,
  routingState = 'DEFAULT',
  isSpikeActive,
  bandwidth,
}) => {
  const devices = [
    { name: 'Switch S15 (WAN1 Path A)', role: 'SDN WAN Switch', ip: '10.0.0.15', dpid: '0000..0015', availability: 100, util: (activePathId === '15' || activePathId === 's15') ? Math.min(99, Math.round((bandwidth / 20) * 100)) : 8, status: (activePathId === '15' || activePathId === 's15') ? (bandwidth > 18 ? 'High Load' : 'Active Route') : 'Standby' },
    { name: 'Switch S16 (WAN2 Path B)', role: 'SDN WAN Switch', ip: '10.0.0.16', dpid: '0000..0016', availability: 100, util: (activePathId === '16' || activePathId === 's16' || (!activePathId && routingState !== 'STEERED')) ? Math.min(99, Math.round((bandwidth / 50) * 100)) : 5, status: (activePathId === '16' || activePathId === 's16' || (!activePathId && routingState !== 'STEERED')) ? (bandwidth > 40 ? 'High Load' : 'Active Route') : 'Standby' },
    { name: 'Switch S17 (WAN3 Backup)', role: 'SDN WAN Switch', ip: '10.0.0.17', dpid: '0000..0017', availability: 100, util: (activePathId === '17' || activePathId === 's17' || (!activePathId && routingState === 'STEERED')) ? Math.min(99, Math.round((bandwidth / 10) * 100)) : 2, status: (activePathId === '17' || activePathId === 's17' || (!activePathId && routingState === 'STEERED')) ? 'Active Route' : 'Idle' },
    { name: 'Edge Switch S12 (Site A)', role: 'SDN Edge Switch', ip: '10.0.0.12', dpid: '0000..0012', availability: 100, util: bandwidth > 0 ? Math.min(99, Math.round((bandwidth / 100) * 100)) : 15, status: 'Online' },
    { name: 'Core Switch S7 (Main Core)', role: 'Core SDN SW1', ip: '10.0.0.7', dpid: '0000..0007', availability: 100, util: 42, status: 'Online' },
    { name: 'DC Switch S9 (Public DC)', role: 'DC SDN SW1', ip: '10.0.0.9', dpid: '0000..0009', availability: 100, util: 58, status: 'Online' },
    { name: 'TrafGen Site A (h_traf_a)', role: 'Traffic Generator', ip: '10.0.5.30', dpid: 'Host', availability: 100, util: bandwidth > 15 || isSpikeActive ? 95 : 12, status: bandwidth > 15 || isSpikeActive ? 'Traffic Surge' : 'Normal' },
  ];

  return (
    <div className="glass-panel p-4 rounded-xl border border-gray-800 flex flex-col h-full">
      <div className="flex items-center justify-between mb-3 border-b border-gray-800 pb-2">
        <h2 className="text-sm font-bold text-gray-200 flex items-center gap-2">
          <Server className="w-4 h-4 text-blue-400" />
          Devices Availability & Interface Load Summary
        </h2>
        <span className="text-[11px] text-gray-400 font-mono">OpenFlow SLA 99.99%</span>
      </div>

      <div className="flex-1 overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-slate-800 text-[10px] text-gray-400 uppercase tracking-wider bg-slate-900/60">
              <th className="py-2 px-3">Device Name</th>
              <th className="py-2 px-3">IP / DPID</th>
              <th className="py-2 px-3">Availability</th>
              <th className="py-2 px-3">Interface Load %</th>
              <th className="py-2 px-3 text-right">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60 text-xs font-mono">
            {devices.map((dev, idx) => {
              let barColor = 'bg-blue-500';
              if (dev.util > 80) barColor = 'bg-rose-500';
              else if (dev.util > 50) barColor = 'bg-amber-500';

              return (
                <tr key={idx} className="hover:bg-slate-900/50 transition">
                  <td className="py-2 px-3 font-semibold text-gray-200 whitespace-nowrap">
                    {dev.name}
                  </td>
                  <td className="py-2 px-3 text-gray-400 whitespace-nowrap">
                    <span className="text-emerald-400">{dev.ip}</span>
                  </td>
                  <td className="py-2 px-3">
                    <div className="flex items-center gap-2">
                      <div className="w-16 h-1.5 rounded-full bg-slate-800 overflow-hidden">
                        <div className="h-full bg-emerald-500" style={{ width: `${dev.availability}%` }} />
                      </div>
                      <span className="text-[10px] text-emerald-400 font-bold">{dev.availability}%</span>
                    </div>
                  </td>
                  <td className="py-2 px-3">
                    <div className="flex items-center gap-2">
                      <div className="w-20 h-1.5 rounded-full bg-slate-800 overflow-hidden">
                        <div className={`h-full ${barColor} transition-all duration-500`} style={{ width: `${dev.util}%` }} />
                      </div>
                      <span className="text-[11px] font-bold text-gray-300">{dev.util}%</span>
                    </div>
                  </td>
                  <td className="py-2 px-3 text-right whitespace-nowrap">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                      dev.status === 'Traffic Surge' || dev.status === 'High Load'
                        ? 'bg-rose-500/10 text-rose-400 border-rose-500/30 animate-pulse'
                        : dev.status === 'Active Route'
                        ? 'bg-amber-500/10 text-amber-400 border-amber-500/30'
                        : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                    }`}>
                      {dev.status}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
