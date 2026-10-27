'use client';

import React, { useState } from 'react';
import { Activity, ArrowUpRight, ArrowDownRight, PieChart as PieChartIcon, Filter, Layers } from 'lucide-react';
import { NetworkMetric } from '@/lib/simulator';
import { TrafficChart } from '@/components/TrafficChart';

interface TrafficMonitoringViewProps {
  history: NetworkMetric[];
  bandwidth: number;
}

export const TrafficMonitoringView: React.FC<TrafficMonitoringViewProps> = ({ history, bandwidth }) => {
  const [timeRange, setTimeRange] = useState('15m');

  const topTalkers = [
    { rank: 1, src: '10.0.5.30 (TrafGen A)', dst: '10.0.4.13 (App Server)', proto: 'TCP / HTTP', bytes: '1.2 GB', load: bandwidth > 70 ? '88 Mbps' : '15 Mbps', pct: 68 },
    { rank: 2, src: '10.0.1.10 (Ext User)', dst: '10.0.4.11 (Web1 Server)', proto: 'TCP / HTTPS', bytes: '450 MB', load: '12 Mbps', pct: 18 },
    { rank: 3, src: '10.0.3.30 (IT Dept)', dst: '10.0.4.21 (DB Server)', proto: 'TCP / MySQL', bytes: '210 MB', load: '8 Mbps', pct: 9 },
    { rank: 4, src: '10.0.3.10 (HR Dept)', dst: '10.0.4.22 (ERP Server)', proto: 'UDP / Custom', bytes: '95 MB', load: '3 Mbps', pct: 5 },
  ];

  const appDistribution = [
    { app: 'HTTP/HTTPS Web Traffic', pct: 65, color: 'bg-blue-500' },
    { app: 'Database Sync (MySQL/PostgreSQL)', pct: 18, color: 'bg-purple-500' },
    { app: 'File Transfer (SMB/NFS)', pct: 10, color: 'bg-emerald-500' },
    { app: 'SSH / Admin Control', pct: 7, color: 'bg-amber-500' },
  ];

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Activity className="w-5 h-5 text-blue-400" />
            Giám Sát Lưu Lượng Mạng (Traffic Monitoring & NetFlow Analytics)
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Phân tích chi tiết băng thông Ingress/Egress, Top Talkers, phân phối ứng dụng và NetFlow Flow Conversations
          </p>
        </div>

        <div className="flex items-center gap-2 bg-slate-900 border border-slate-800 rounded-lg p-1 text-xs">
          <Filter className="w-3.5 h-3.5 text-gray-400 ml-2" />
          {['15m', '1h', '24h'].map(range => (
            <button
              key={range}
              onClick={() => setTimeRange(range)}
              className={`px-3 py-1 rounded-md font-bold transition ${
                timeRange === range ? 'bg-blue-600 text-white shadow' : 'text-gray-400 hover:text-white'
              }`}
            >
              {range}
            </button>
          ))}
        </div>
      </div>

      {/* Real-time Throughput Chart */}
      <div className="h-[340px]">
        <TrafficChart history={history} />
      </div>

      {/* Grid: Top Talkers & Application Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

        {/* Top Talkers Table (7 Cols) */}
        <div className="lg:col-span-7 glass-panel p-6 rounded-xl border border-gray-800">
          <h3 className="text-sm font-bold text-slate-200 mb-4 flex items-center gap-2">
            <ArrowUpRight className="w-4 h-4 text-emerald-400" />
            Top Talkers & Active Flow Conversations
          </h3>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-xs text-gray-400 uppercase tracking-wider bg-slate-950/70">
                  <th className="py-2.5 px-3">Rank</th>
                  <th className="py-2.5 px-3">Source IP</th>
                  <th className="py-2.5 px-3">Destination IP</th>
                  <th className="py-2.5 px-3">Protocol</th>
                  <th className="py-2.5 px-3">Load</th>
                  <th className="py-2.5 px-3 text-right">Share %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80 text-xs font-mono">
                {topTalkers.map(item => (
                  <tr key={item.rank} className="hover:bg-slate-900/60 transition">
                    <td className="py-2.5 px-3 font-bold text-blue-400">#{item.rank}</td>
                    <td className="py-2.5 px-3 text-slate-200">{item.src}</td>
                    <td className="py-2.5 px-3 text-emerald-300">{item.dst}</td>
                    <td className="py-2.5 px-3 text-gray-400">{item.proto}</td>
                    <td className="py-2.5 px-3 font-bold text-amber-300">{item.load}</td>
                    <td className="py-2.5 px-3 text-right">
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-500/10 text-blue-300 border border-blue-500/30">
                        {item.pct}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Application Breakdown (5 Cols) */}
        <div className="lg:col-span-5 glass-panel p-6 rounded-xl border border-gray-800">
          <h3 className="text-sm font-bold text-slate-200 mb-4 flex items-center gap-2">
            <PieChartIcon className="w-4 h-4 text-purple-400" />
            Application Traffic Distribution
          </h3>

          <div className="space-y-4">
            {appDistribution.map((item, idx) => (
              <div key={idx} className="space-y-1.5">
                <div className="flex items-center justify-between text-xs text-gray-300">
                  <span className="font-semibold">{item.app}</span>
                  <span className="font-bold text-purple-300">{item.pct}%</span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-900 overflow-hidden border border-slate-800">
                  <div className={`h-full ${item.color}`} style={{ width: `${item.pct}%` }} />
                </div>
              </div>
            ))}
          </div>

          <div className="mt-6 p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs text-gray-400">
            Dữ liệu thu thập từ: <span className="text-blue-400 font-semibold">NetFlow / IPFIX Telemetry & OpenFlow Port Statistics</span>
          </div>
        </div>

      </div>
    </div>
  );
};
