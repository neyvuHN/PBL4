'use client';

import React from 'react';
import { Terminal, CheckCircle2, AlertTriangle, Zap, Info, XCircle } from 'lucide-react';
import { LogEntry } from '@/types/network';

interface EventConsoleProps {
  logs: LogEntry[];
}

export const EventConsole: React.FC<EventConsoleProps> = ({ logs }) => {
  return (
    <div className="glass-panel p-4 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-col h-[320px] shadow-sm">
      <div className="flex items-center justify-between mb-3 border-b border-slate-200 dark:border-gray-800 pb-2">
        <h2 className="text-sm font-bold text-slate-900 dark:text-gray-200 flex items-center gap-2">
          <Terminal className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          SDN Controller & AI Orchestration Log Console
        </h2>
        <span className="text-[11px] text-slate-500 dark:text-gray-500 font-mono font-medium">
          {logs.length} events logged
        </span>
      </div>

      <div className="flex-1 overflow-y-auto space-y-2 pr-1 font-mono text-xs">
        {logs.length === 0 ? (
          <div className="h-full flex items-center justify-center text-slate-500 dark:text-gray-500 text-xs">
            Chưa có sự kiện nào được ghi nhận.
          </div>
        ) : (
          logs.map(log => {
            let badgeColor =
              'bg-blue-100 text-blue-900 border-blue-300 dark:bg-blue-500/10 dark:text-blue-400 dark:border-blue-500/30';
            let Icon = Info;

            if (log.type === 'ERROR') {
              badgeColor =
                'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-500/15 dark:text-rose-400 dark:border-rose-500/40';
              Icon = XCircle;
            } else if (log.type === 'WARNING') {
              badgeColor =
                'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-500/10 dark:text-amber-400 dark:border-amber-500/30';
              Icon = AlertTriangle;
            } else if (log.type === 'ORCHESTRATE') {
              badgeColor =
                'bg-purple-100 text-purple-900 border-purple-300 dark:bg-purple-500/10 dark:text-purple-400 dark:border-purple-500/30';
              Icon = Zap;
            } else if (log.type === 'SUCCESS') {
              badgeColor =
                'bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-500/10 dark:text-emerald-400 dark:border-emerald-500/30';
              Icon = CheckCircle2;
            }

            return (
              <div
                key={log.id}
                className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-950/70 border border-slate-200 dark:border-gray-800/80 flex items-start gap-2.5 transition-all hover:border-slate-300 dark:hover:border-gray-700"
              >
                <span className="text-[10px] text-slate-500 dark:text-gray-500 whitespace-nowrap pt-0.5 font-semibold">
                  [{log.timestamp}]
                </span>

                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold border flex items-center gap-1 whitespace-nowrap ${badgeColor}`}
                >
                  <Icon className="w-3 h-3" />
                  {log.type}
                </span>

                <div className="flex-1">
                  <p className="text-slate-900 dark:text-gray-200 font-bold text-[11px] leading-tight">
                    {log.message}
                  </p>
                  {log.details && (
                    <p className="text-slate-600 dark:text-gray-400 text-[10px] mt-1 leading-relaxed font-medium">
                      {log.details}
                    </p>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
