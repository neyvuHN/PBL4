'use client';

import React, { useState } from 'react';
import { FileText, Download, CheckCircle2, History, Shield, Calendar, Layers } from 'lucide-react';
import { LogEntry } from '@/lib/simulator';

interface ReportsHistoryViewProps {
  logs: LogEntry[];
}

export const ReportsHistoryView: React.FC<ReportsHistoryViewProps> = ({ logs }) => {
  const [reportRange, setReportRange] = useState('Today');

  const historyEvents = [
    { id: '1', time: '20:04:12', type: 'TRAFFIC_ENGINEERING', detail: 'Switched route from WAN2 (S16) to Backup WAN3 (S17)', actor: 'AI Auto-Orchestrator', impact: 'Reduced WAN2 load from 92% to 15%', result: 'Success' },
    { id: '2', time: '19:45:00', type: 'QOS_SCALING', detail: 'Expanded QoS Bandwidth limit from 100M to 150M on S7', actor: 'NOC Admin', impact: 'Handled 125Mbps burst without packet loss', result: 'Success' },
    { id: '3', time: '18:30:15', type: 'CONGESTION_EVENT', detail: 'Traffic Surge detected on Host TrafGen A (95Mbps)', actor: 'Traffic Generator', impact: 'Triggered AI Congestion Forecast alert', result: 'Handled' },
    { id: '4', time: '16:10:22', type: 'SYSTEM_AUDIT', detail: 'Ryu SDN Controller Flow Table sync completed', actor: 'Ryu Controller', impact: '17 OpenFlow Switches synchronized', result: 'Success' },
  ];

  const handleExportCSV = () => {
    const csvContent = "data:text/csv;charset=utf-8," 
      + "Time,Type,Details,Actor,Impact,Result\n"
      + historyEvents.map(e => `"${e.time}","${e.type}","${e.detail}","${e.actor}","${e.impact}","${e.result}"`).join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `pbl4_noc_audit_report_${Date.now()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <FileText className="w-5 h-5 text-emerald-400" />
            Báo Cáo & Lịch Sử Điều Phối (Reports & Audit Trail)
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Báo cáo hiệu năng vận hành mạng, lịch sử xử lý sự cố nghẽn và nhật ký kiểm toán hành động (Audit Log)
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1 text-xs">
            <Calendar className="w-3.5 h-3.5 text-gray-400 ml-2" />
            {['Today', '7 Days', '30 Days'].map(range => (
              <button
                key={range}
                onClick={() => setReportRange(range)}
                className={`px-3 py-1 rounded-md font-bold transition ${
                  reportRange === range ? 'bg-emerald-600 text-white shadow' : 'text-gray-400 hover:text-white'
                }`}
              >
                {range}
              </button>
            ))}
          </div>

          <button
            onClick={handleExportCSV}
            className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs flex items-center gap-1.5 shadow transition"
          >
            <Download className="w-4 h-4" />
            XUẤT BÁO CÁO CSV
          </button>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-card p-4 rounded-xl border border-gray-800">
          <p className="text-xs text-gray-400 font-medium">Tổng Sự Kiện Đã Xử Lý</p>
          <div className="text-2xl font-extrabold text-slate-100 mt-1">128 Events</div>
          <p className="text-[11px] text-emerald-400 mt-1">100% Success Rate</p>
        </div>

        <div className="glass-card p-4 rounded-xl border border-gray-800">
          <p className="text-xs text-gray-400 font-medium">Số Lần AI Tự Động Reroute</p>
          <div className="text-2xl font-extrabold text-amber-400 mt-1">14 Times</div>
          <p className="text-[11px] text-gray-400 mt-1">Average Response: &lt; 2.5s</p>
        </div>

        <div className="glass-card p-4 rounded-xl border border-gray-800">
          <p className="text-xs text-gray-400 font-medium">Độ Chính Xác Dự Báo AI</p>
          <div className="text-2xl font-extrabold text-purple-400 mt-1">94.8%</div>
          <p className="text-[11px] text-purple-300 mt-1">MAE: 1.82 Mbps</p>
        </div>

        <div className="glass-card p-4 rounded-xl border border-gray-800">
          <p className="text-xs text-gray-400 font-medium">SLA Băng Thông Đường Truyền</p>
          <div className="text-2xl font-extrabold text-emerald-400 mt-1">99.98%</div>
          <p className="text-[11px] text-gray-400 mt-1">Zero Packet Loss Duration: 99.2%</p>
        </div>
      </div>

      {/* History Audit Log Table */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800">
        <h3 className="text-sm font-bold text-slate-200 mb-4 flex items-center gap-2">
          <History className="w-4 h-4 text-emerald-400" />
          Traffic Engineering & Action Audit Trail Log
        </h3>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 text-xs text-gray-400 uppercase tracking-wider bg-slate-950/70">
                <th className="py-2.5 px-4">Time</th>
                <th className="py-2.5 px-4">Event Type</th>
                <th className="py-2.5 px-4">Action Details</th>
                <th className="py-2.5 px-4">Trigger Actor</th>
                <th className="py-2.5 px-4">Measured Impact</th>
                <th className="py-2.5 px-4 text-right">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80 text-xs font-mono">
              {historyEvents.map(event => (
                <tr key={event.id} className="hover:bg-slate-900/60 transition">
                  <td className="py-2.5 px-4 text-gray-400">[{event.time}]</td>
                  <td className="py-2.5 px-4 font-bold text-purple-300">{event.type}</td>
                  <td className="py-2.5 px-4 text-slate-200 font-sans">{event.detail}</td>
                  <td className="py-2.5 px-4 text-cyan-300">{event.actor}</td>
                  <td className="py-2.5 px-4 text-amber-300 font-sans">{event.impact}</td>
                  <td className="py-2.5 px-4 text-right">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                      {event.result}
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
