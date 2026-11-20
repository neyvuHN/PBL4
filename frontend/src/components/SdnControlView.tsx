'use client';

import React from 'react';
import { Cpu, ShieldCheck, Zap, ArrowRightLeft, Sliders, Flame, Bot, CheckCircle2 } from 'lucide-react';
import { PolicyMode, ActivePolicy, RoutingPath } from '@/lib/simulator';

interface SdnControlViewProps {
  isSpikeActive: boolean;
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  activePath?: RoutingPath | string;
  activePathId?: string;
  routingState?: string;
  onToggleSpike: (val: boolean) => void;
  onSetMode: (mode: PolicyMode) => void;
  onExecutePolicy: (policy: ActivePolicy) => void;
}

export const SdnControlView: React.FC<SdnControlViewProps> = ({
  isSpikeActive,
  mode,
  activePolicy,
  activePath = 'PRIMARY',
  activePathId,
  routingState = 'DEFAULT',
  onToggleSpike,
  onSetMode,
  onExecutePolicy,
}) => {
  const isSteered = routingState === 'STEERED' || activePath === 'BACKUP';
  const openflowRules = [
    { priority: 65535, match: 'eth_type=0x0806 (ARP)', action: 'FLOOD / NORMAL', table: 0, status: 'Active' },
    { priority: 100, match: `in_port=1, ip_dst=10.0.4.13`, action: isSteered ? `OUTPUT: Dynamic Path (${activePathId || 'Steered Alternative'})` : `OUTPUT: Default Path (${activePathId || 'Dijkstra'})`, table: 0, status: 'Active' },
    { priority: 90, match: 'ip_proto=6 (TCP), tp_dst=80', action: activePolicy === 'QOS_SCALE' ? 'SET_QUEUE: 1 (150Mbps Max)' : 'NORMAL', table: 0, status: 'Active' },
    { priority: 10, match: 'ethernet (Any)', action: 'CONTROLLER: PacketIn (Ryu)', table: 0, status: 'Active' },
  ];

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Cpu className="w-5 h-5 text-indigo-400" />
            SDN Control & OpenFlow Orchestration Console
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Giao diện trực tiếp điều khiển Ryu SDN Controller & Quản lý quy tắc OpenFlow 1.3 Flow Tables
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="px-3 py-1.5 rounded-lg bg-indigo-500/10 border border-indigo-500/30 text-indigo-300 text-xs font-mono">
            Controller Status: <strong className="text-emerald-400">Ryu 4.34 Active</strong>
          </div>
          <div className="px-3 py-1.5 rounded-lg bg-blue-500/10 border border-blue-500/30 text-blue-300 text-xs font-mono">
            Active Path: <strong className={isSteered ? 'text-amber-400' : 'text-blue-400'}>{activePathId || activePath} ({isSteered ? 'STEERED' : 'DEFAULT'})</strong>
          </div>
        </div>
      </div>



      {/* OpenFlow Flow Table Viewer */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800">
        <h3 className="text-sm font-bold text-slate-200 mb-4 flex items-center gap-2">
          <Sliders className="w-4 h-4 text-emerald-400" />
          Active OpenFlow 1.3 Flow Entry Rules (Ryu Flow Table 0)
        </h3>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 text-xs text-gray-400 uppercase tracking-wider bg-slate-950/70">
                <th className="py-2.5 px-4">Priority</th>
                <th className="py-2.5 px-4">Match Fields</th>
                <th className="py-2.5 px-4">Action / Flow Instruction</th>
                <th className="py-2.5 px-4">Table ID</th>
                <th className="py-2.5 px-4 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80 text-xs font-mono">
              {openflowRules.map((rule, idx) => (
                <tr key={idx} className="hover:bg-slate-900/60 transition">
                  <td className="py-2.5 px-4 text-amber-400 font-bold">{rule.priority}</td>
                  <td className="py-2.5 px-4 text-emerald-300">{rule.match}</td>
                  <td className="py-2.5 px-4 text-cyan-300 font-bold">{rule.action}</td>
                  <td className="py-2.5 px-4 text-gray-400">{rule.table}</td>
                  <td className="py-2.5 px-4 text-right">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 flex items-center gap-1 justify-end inline-flex">
                      <CheckCircle2 className="w-3 h-3" /> {rule.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
