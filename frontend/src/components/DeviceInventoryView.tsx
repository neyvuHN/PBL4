'use client';

import React, { useState } from 'react';
import { Server, Search, CheckCircle2, AlertTriangle, ShieldAlert, Cpu, Filter } from 'lucide-react';
import { RoutingPath } from '@/lib/simulator';

interface DeviceInventoryViewProps {
  activePath?: RoutingPath | string;
  activePathId?: string;
  routingState?: string;
  isSpikeActive: boolean;
  bandwidth: number;
}

export const DeviceInventoryView: React.FC<DeviceInventoryViewProps> = ({
  activePath = 'PRIMARY',
  activePathId,
  routingState = 'DEFAULT',
  isSpikeActive,
  bandwidth,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [filterZone, setFilterZone] = useState('ALL');

  const allDevices = [
    // External & DMZ
    { id: 'ext_usr', name: 'External User 1', role: 'External Host', ip: '10.0.1.10', mac: '00:00:00:00:01:10', dpid: '-', zone: 'DMZ', status: 'Online', util: 12, availability: 100 },
    { id: 'ext_traf', name: 'External Traffic Gen', role: 'Traffic Source', ip: '10.0.1.20', mac: '00:00:00:00:01:20', dpid: '-', zone: 'DMZ', status: isSpikeActive ? 'Surge Src' : 'Online', util: isSpikeActive ? 95 : 5, availability: 100 },
    { id: 's1', name: 'ISP / Internet Switch S1', role: 'Edge Switch', ip: '10.0.1.1', mac: '-', dpid: '0000000000000001', zone: 'DMZ', status: 'Online', util: 25, availability: 100 },
    { id: 's2', name: 'Edge Router S2', role: 'Edge Router', ip: '10.0.1.2', mac: '-', dpid: '0000000000000002', zone: 'DMZ', status: 'Online', util: 30, availability: 100 },
    { id: 's3', name: 'Firewall S3', role: 'Firewall Appliance', ip: '10.0.1.3', mac: '-', dpid: '0000000000000003', zone: 'DMZ', status: 'Online', util: 45, availability: 100 },
    { id: 's4', name: 'OVS Edge Switch S4', role: 'OpenFlow Edge', ip: '10.0.1.4', mac: '-', dpid: '0000000000000004', zone: 'DMZ', status: 'Online', util: 38, availability: 100 },
    { id: 's5', name: 'Load Balancer S5', role: 'Reverse Proxy LB', ip: '10.0.1.5', mac: '-', dpid: '0000000000000005', zone: 'DMZ', status: 'Online', util: 52, availability: 100 },

    // Office LAN
    { id: 'h_hr', name: 'HR Dept Station', role: 'Office Host', ip: '10.0.3.10', mac: '00:00:00:00:03:10', dpid: '-', zone: 'MAIN_OFFICE', status: 'Online', util: 18, availability: 100 },
    { id: 'h_sales', name: 'Sales Dept Station', role: 'Office Host', ip: '10.0.3.20', mac: '00:00:00:00:03:20', dpid: '-', zone: 'MAIN_OFFICE', status: 'Online', util: 22, availability: 100 },
    { id: 'h_it', name: 'IT Admin Workstation', role: 'Office Host', ip: '10.0.3.30', mac: '00:00:00:00:03:30', dpid: '-', zone: 'MAIN_OFFICE', status: 'Online', util: 35, availability: 100 },
    { id: 's6', name: 'Main Office Access SW S6', role: 'Access Switch', ip: '10.0.3.1', mac: '-', dpid: '0000000000000006', zone: 'MAIN_OFFICE', status: 'Online', util: 40, availability: 100 },
    { id: 's7', name: 'Core SDN Switch 1 (S7)', role: 'Core SDN Switch', ip: '10.0.0.7', mac: '-', dpid: '0000000000000007', zone: 'MAIN_OFFICE', status: 'Online', util: 48, availability: 100 },
    { id: 's8', name: 'Core SDN Switch 2 (S8)', role: 'Core SDN Switch', ip: '10.0.0.8', mac: '-', dpid: '0000000000000008', zone: 'MAIN_OFFICE', status: 'Online', util: 42, availability: 100 },

    // WAN
    { id: 's15', name: 'SDN WAN1 (Path A 20M)', role: 'WAN Switch', ip: '10.0.0.15', mac: '-', dpid: '000000000000000f', zone: 'WAN', status: (activePathId === '15' || activePathId === 's15') ? 'Active Route' : 'Idle', util: (activePathId === '15' || activePathId === 's15') ? 35 : 10, availability: 100 },
    { id: 's16', name: 'SDN WAN2 (Path B 50M)', role: 'WAN Switch', ip: '10.0.0.16', mac: '-', dpid: '0000000000000010', zone: 'WAN', status: (activePathId === '16' || activePathId === 's16' || (!activePathId && routingState !== 'STEERED')) ? (bandwidth > 40 ? 'High Load' : 'Active Route') : 'Idle', util: (activePathId === '16' || activePathId === 's16' || (!activePathId && routingState !== 'STEERED')) ? Math.min(98, Math.round((bandwidth / 50) * 100)) : 5, availability: 100 },
    { id: 's17', name: 'SDN WAN3 (Backup 10M)', role: 'WAN Switch', ip: '10.0.0.17', mac: '-', dpid: '0000000000000011', zone: 'WAN', status: (activePathId === '17' || activePathId === 's17' || (!activePathId && routingState === 'STEERED')) ? 'Active Backup' : 'Standby', util: (activePathId === '17' || activePathId === 's17' || (!activePathId && routingState === 'STEERED')) ? Math.min(98, Math.round((bandwidth / 10) * 100)) : 2, availability: 100 },

    // Data Center
    { id: 's9', name: 'DC SDN SW1 (Public)', role: 'DC Switch', ip: '10.0.4.1', mac: '-', dpid: '0000000000000009', zone: 'DATA_CENTER', status: 'Online', util: 62, availability: 100 },
    { id: 's10', name: 'DC SDN SW2 (Internal)', role: 'DC Switch', ip: '10.0.4.2', mac: '-', dpid: '000000000000000a', zone: 'DATA_CENTER', status: 'Online', util: 55, availability: 100 },
    { id: 'h_web1', name: 'Public Web Server 1', role: 'Server', ip: '10.0.4.11', mac: '00:00:00:00:04:11', dpid: '-', zone: 'DATA_CENTER', status: 'Online', util: 68, availability: 100 },
    { id: 'h_web2', name: 'Public Web Server 2', role: 'Server', ip: '10.0.4.12', mac: '00:00:00:00:04:12', dpid: '-', zone: 'DATA_CENTER', status: 'Online', util: 64, availability: 100 },
    { id: 'h_app', name: 'Application Server', role: 'Server', ip: '10.0.4.13', mac: '00:00:00:00:04:13', dpid: '-', zone: 'DATA_CENTER', status: 'Online', util: 75, availability: 100 },
    { id: 'h_db', name: 'Internal Database Server', role: 'Server', ip: '10.0.4.21', mac: '00:00:00:00:04:21', dpid: '-', zone: 'DATA_CENTER', status: 'Online', util: 82, availability: 100 },
    { id: 'h_erp', name: 'Enterprise ERP Server', role: 'Server', ip: '10.0.4.22', mac: '00:00:00:00:04:22', dpid: '-', zone: 'DATA_CENTER', status: 'Online', util: 58, availability: 100 },
    { id: 'h_fileser', name: 'DC File Storage Server', role: 'Server', ip: '10.0.4.23', mac: '00:00:00:00:04:23', dpid: '-', zone: 'DATA_CENTER', status: 'Online', util: 45, availability: 100 },

    // Remote Sites
    { id: 'h_a1', name: 'Remote Site A - Emp 1', role: 'Remote Host', ip: '10.0.5.10', mac: '00:00:00:00:05:10', dpid: '-', zone: 'REMOTE_A', status: 'Online', util: 20, availability: 100 },
    { id: 'h_traf_a', name: 'Remote Site A - TrafGen', role: 'Traffic Generator', ip: '10.0.5.30', mac: '00:00:00:00:05:30', dpid: '-', zone: 'REMOTE_A', status: isSpikeActive ? 'Surge Src' : 'Online', util: isSpikeActive ? 95 : 8, availability: 100 },
    { id: 's11', name: 'Access SW Site A (S11)', role: 'Access Switch', ip: '10.0.5.1', mac: '-', dpid: '000000000000000b', zone: 'REMOTE_A', status: 'Online', util: 32, availability: 100 },
    { id: 's12', name: 'SDN Edge SW A (S12)', role: 'SDN Edge Switch', ip: '10.0.5.2', mac: '-', dpid: '000000000000000c', zone: 'REMOTE_A', status: isSpikeActive ? 'Traffic Surge' : 'Online', util: isSpikeActive ? 92 : 36, availability: 100 },
  ];

  const filteredDevices = allDevices.filter(d => {
    const matchSearch = d.name.toLowerCase().includes(searchTerm.toLowerCase()) || d.ip.includes(searchTerm) || d.dpid.includes(searchTerm);
    const matchZone = filterZone === 'ALL' || d.zone === filterZone;
    return matchSearch && matchZone;
  });

  return (
    <div className="glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 shadow-2xl">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6 border-b border-slate-200 dark:border-gray-800 pb-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Server className="w-5 h-5 text-blue-600 dark:text-blue-400" />
            Devices & Links Inventory (Full OpenFlow DPID Registry)
          </h2>
          <p className="text-xs text-slate-600 dark:text-gray-400 mt-1 font-medium">
            Danh sách quản lý toàn bộ {allDevices.length} Switches, Routers, Firewalls và Server Hosts thuộc topo_v1
          </p>
        </div>

        {/* Search & Zone Filter */}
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
              <option value="DMZ">DMZ / Edge</option>
              <option value="MAIN_OFFICE">Main Office</option>
              <option value="WAN">Multipath WAN</option>
              <option value="DATA_CENTER">Data Center</option>
              <option value="REMOTE_A">Remote Site A</option>
            </select>
          </div>
        </div>
      </div>

      {/* Device Table */}
      <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-slate-300 dark:border-slate-800 text-xs text-slate-900 dark:text-gray-400 uppercase tracking-wider bg-slate-100 dark:bg-slate-950/70">
              <th className="py-3 px-4 font-bold">Device Name</th>
              <th className="py-3 px-4 font-bold">Role</th>
              <th className="py-3 px-4 font-bold">IP Address</th>
              <th className="py-3 px-4 font-bold">OpenFlow DPID</th>
              <th className="py-3 px-4 font-bold">Zone</th>
              <th className="py-3 px-4 font-bold">Availability SLA</th>
              <th className="py-3 px-4 font-bold">Interface Load %</th>
              <th className="py-3 px-4 text-right font-bold">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800/80 text-xs font-mono">
            {filteredDevices.map(dev => {
              let statusBadge = 'bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-500/10 dark:text-emerald-400 dark:border-emerald-500/30';
              if (dev.status === 'Surge Src' || dev.status === 'Traffic Surge' || dev.status === 'High Load') {
                statusBadge = 'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-500/10 dark:text-rose-400 dark:border-rose-500/30 animate-pulse';
              } else if (dev.status === 'Active Route' || dev.status === 'Active Backup') {
                statusBadge = 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-500/10 dark:text-amber-400 dark:border-amber-500/30';
              }

              return (
                <tr key={dev.id} className="hover:bg-slate-50 dark:hover:bg-slate-900/60 transition">
                  <td className="py-2.5 px-4 font-bold text-slate-900 dark:text-slate-200">{dev.name}</td>
                  <td className="py-2.5 px-4 text-slate-600 dark:text-gray-400 font-sans font-medium">{dev.role}</td>
                  <td className="py-2.5 px-4 text-emerald-700 dark:text-emerald-400 font-bold">{dev.ip}</td>
                  <td className="py-2.5 px-4 text-cyan-700 dark:text-cyan-300 font-bold">{dev.dpid}</td>
                  <td className="py-2.5 px-4 text-amber-700 dark:text-amber-300 font-sans text-[11px] font-bold">{dev.zone}</td>
                  <td className="py-2.5 px-4">
                    <div className="flex items-center gap-2">
                      <div className="w-16 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                        <div className="h-full bg-emerald-500" style={{ width: `${dev.availability}%` }} />
                      </div>
                      <span className="text-emerald-700 dark:text-emerald-400 font-bold text-[10px]">{dev.availability}%</span>
                    </div>
                  </td>
                  <td className="py-2.5 px-4">
                    <div className="flex items-center gap-2">
                      <div className="w-20 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                        <div
                          className={`h-full ${dev.util > 80 ? 'bg-rose-500' : dev.util > 50 ? 'bg-amber-500' : 'bg-blue-500'}`}
                          style={{ width: `${dev.util}%` }}
                        />
                      </div>
                      <span className="font-bold text-slate-800 dark:text-slate-200">{dev.util}%</span>
                    </div>
                  </td>
                  <td className="py-2.5 px-4 text-right font-sans">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${statusBadge}`}>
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
