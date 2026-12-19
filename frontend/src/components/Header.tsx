'use client';

import React from 'react';
import { Activity, ShieldCheck, Zap, Cpu, Layers, Settings, Brain, Sliders, Sun, Moon } from 'lucide-react';
import { PolicyMode, NetworkDataSource } from '@/types/network';

interface HeaderProps {
  mode: PolicyMode | string | null;
  routingState: string | null;
  isSpikeActive: boolean;
  activeTab: string;
  onTabChange: (tab: string) => void;
  onOpenSettings?: () => void;
  theme?: 'dark' | 'light';
  onToggleTheme?: () => void;
  dataSource: NetworkDataSource;
  activeSwitches: number | null;
}

export const Header: React.FC<HeaderProps> = ({
  mode,
  routingState,
  isSpikeActive,
  activeTab,
  onTabChange,
  onOpenSettings,
  theme = 'dark',
  onToggleTheme,
  dataSource,
  activeSwitches,
}) => {
  const primaryTabs = [
    { id: 'Dashboard', label: '1. Dashboard', icon: Activity },
    { id: 'Topology', label: '2. Network Monitoring', icon: Layers },
    { id: 'AI_Prediction', label: '3. AI Prediction', icon: Brain },
    { id: 'Engineering', label: '4. Traffic Engineering', icon: Sliders },
  ];

  const isSteered = routingState === 'STEERED';

  return (
    <header className="w-full mb-6 rounded-xl overflow-hidden glass-panel border border-slate-200 dark:border-gray-800 shadow-2xl">
      <div className="px-5 py-3 bg-white/95 dark:bg-slate-950/90 border-b border-slate-200 dark:border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-blue-100 dark:bg-blue-600/20 border border-blue-300 dark:border-blue-500/30 text-blue-600 dark:text-blue-400">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-bold text-slate-900 dark:text-slate-100 tracking-wide">
                AI NETWORK MONITOR &amp; ORCHESTRATOR
              </h1>
              <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-800 border border-blue-300 dark:bg-blue-500/20 dark:text-blue-300 dark:border-blue-500/30">
                PBL4
              </span>
            </div>
            <p className="text-[11px] text-slate-600 dark:text-gray-400 font-medium">
              Giám sát lưu lượng &amp; Tự động điều phối tài nguyên mạng bằng AI
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          {dataSource === 'LIVE_SDN' && (
            <div className="px-3 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 border bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-500/10 dark:border-emerald-500/30 dark:text-emerald-400">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              OPENFLOW 1.3 ({activeSwitches ?? 0} SW)
            </div>
          )}
          {dataSource === 'BACKEND_NO_CONTROLLER' && (
            <div className="px-3 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 border bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-500/10 dark:border-amber-500/30 dark:text-amber-400">
              <span className="w-2 h-2 rounded-full bg-amber-500" />
              CONTROLLER OFFLINE
            </div>
          )}
          {dataSource === 'BACKEND_OFFLINE' && (
            <div className="px-3 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 border bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-500/10 dark:border-rose-500/30 dark:text-rose-400">
              <span className="w-2 h-2 rounded-full bg-rose-500" />
              BACKEND OFFLINE
            </div>
          )}

          <div
            className={`px-3 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 border ${
              isSpikeActive
                ? 'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-500/10 dark:border-rose-500/30 dark:text-rose-400 animate-pulse'
                : 'bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-800 dark:border-slate-700 dark:text-slate-300'
            }`}
          >
            <span className={`w-2 h-2 rounded-full ${isSpikeActive ? 'bg-rose-500' : 'bg-slate-400'}`} />
            {isSpikeActive ? 'TRAFFIC SURGE' : 'NORMAL LOAD'}
          </div>

          <div className="px-2.5 py-1 rounded-full text-xs font-semibold bg-indigo-100 text-indigo-900 border border-indigo-300 dark:bg-indigo-500/10 dark:border-indigo-500/30 dark:text-indigo-300 flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5" />
            {mode ?? 'N/A'}
          </div>

          <div
            className={`px-2.5 py-1 rounded-full text-xs font-semibold border flex items-center gap-1.5 ${
              isSteered
                ? 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-500/10 dark:border-amber-500/30 dark:text-amber-400'
                : 'bg-slate-100 text-slate-800 border-slate-300 dark:bg-gray-800 dark:border-gray-700 dark:text-gray-300'
            }`}
          >
            {isSteered ? (
              <Zap className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
            ) : (
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
            )}
            {routingState ?? 'N/A'}
          </div>

          <div className="flex items-center gap-1.5 pl-2 border-l border-slate-300 dark:border-slate-800 text-slate-600 dark:text-gray-400">
            <button
              onClick={onToggleTheme}
              className="p-1.5 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-slate-100 dark:hover:bg-slate-800/80 rounded-lg transition"
              title={theme === 'light' ? 'Chuyển sang Giao diện Tối' : 'Chuyển sang Giao diện Sáng'}
            >
              {theme === 'light' ? (
                <Moon className="w-4 h-4 text-indigo-600" />
              ) : (
                <Sun className="w-4 h-4 text-amber-400" />
              )}
            </button>

            <button
              onClick={onOpenSettings}
              className="p-1.5 hover:text-blue-600 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition"
              title="Cấu hình ngưỡng cảnh báo"
            >
              <Settings className="w-4 h-4 text-blue-600 dark:text-blue-400" />
            </button>
          </div>
        </div>
      </div>

      <div className="px-4 py-2 bg-slate-100/90 dark:bg-slate-900/90 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between overflow-x-auto">
        <nav className="flex items-center gap-1">
          {primaryTabs.map(tab => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => onTabChange(tab.id)}
                className={`px-4 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-2 transition whitespace-nowrap ${
                  isActive
                    ? 'bg-blue-600 text-white shadow-lg glow-blue'
                    : 'text-slate-600 dark:text-gray-400 hover:text-slate-900 dark:hover:text-slate-200 hover:bg-slate-200/70 dark:hover:bg-slate-800/60'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            );
          })}
        </nav>

        <span className="text-[11px] text-slate-600 dark:text-gray-400 hidden lg:inline-block font-mono whitespace-nowrap pr-2 font-medium">
          SDN Controller:{' '}
          {dataSource === 'LIVE_SDN' ? (
            <span className="text-emerald-700 dark:text-emerald-400 font-extrabold">
              Connected ({activeSwitches ?? 0} Switches)
            </span>
          ) : dataSource === 'BACKEND_NO_CONTROLLER' ? (
            <span className="text-amber-600 dark:text-amber-400 font-bold">
              Disconnected ({activeSwitches ?? 0} Switches)
            </span>
          ) : (
            <span className="text-rose-600 dark:text-rose-400 font-bold">
              Backend Offline
            </span>
          )}
        </span>
      </div>
    </header>
  );
};
