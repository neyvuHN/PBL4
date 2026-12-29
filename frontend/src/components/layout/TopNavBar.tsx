'use client';

import React, { useState } from 'react';
import {
  Activity,
  Bot,
  LayoutDashboard,
  Moon,
  Network,
  Server,
  Settings,
  Sun,
} from 'lucide-react';
import {
  NetworkStatusPayload,
  NocViewTab,
  OperationalConnectionState,
  ThemeMode,
} from '@/types/network';

interface TopNavBarProps {
  activeTab: NocViewTab;
  onSelectTab: (tab: NocViewTab) => void;
  connectionState: OperationalConnectionState;
  status: NetworkStatusPayload | null;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onOpenSettings: () => void;
}

export const NAV_TABS: {
  id: NocViewTab;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'topology', label: 'Topology Map', icon: Network },
  { id: 'control', label: 'AI & Traffic Control', icon: Bot },
  { id: 'diagnostics', label: 'Devices & Diagnostics', icon: Server },
];

export function connectionBadge(state: OperationalConnectionState): { label: string; cls: string } {
  switch (state) {
    case 'LIVE_ACTIVE':
      return {
        label: 'LIVE ACTIVE',
        cls: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/40',
      };
    case 'LIVE_IDLE':
      return {
        label: 'LIVE IDLE',
        cls: 'bg-blue-500/15 text-blue-400 border-blue-500/40',
      };
    case 'CONTROLLER_OFFLINE':
      return {
        label: 'CONTROLLER OFFLINE',
        cls: 'bg-amber-500/15 text-amber-400 border-amber-500/40',
      };
    case 'BACKEND_CONFIG_ERROR':
      return {
        label: 'CONFIG ERROR',
        cls: 'bg-red-500/15 text-red-400 border-red-500/40',
      };
    case 'BACKEND_OFFLINE':
      return {
        label: 'BACKEND OFFLINE',
        cls: 'bg-red-500/15 text-red-400 border-red-500/40',
      };
  }
}

export function TopNavBar({
  activeTab,
  onSelectTab,
  connectionState,
  status,
  theme,
  onToggleTheme,
  onOpenSettings,
}: TopNavBarProps) {
  const [isHovered, setIsHovered] = useState<boolean>(false);

  const badge = connectionBadge(connectionState);
  const isOnline = connectionState === 'LIVE_IDLE' || connectionState === 'LIVE_ACTIVE';

  return (
    <aside
      aria-label="Primary NOC Sidebar"
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      className={[
        'fixed left-0 top-0 h-screen z-40 bg-noc-panel border-r border-noc-border rounded-none flex flex-col justify-between select-none transition-all duration-150 overflow-hidden',
        isHovered ? 'w-64 shadow-2xl' : 'w-14',
      ].join(' ')}
    >
      <div className="flex flex-col">
        {/* Square Brand Header */}
        <div className="h-14 px-3 border-b border-noc-border flex items-center gap-3 shrink-0">
          <div className="w-8 h-8 bg-blue-600/20 border border-blue-500/40 flex items-center justify-center shrink-0">
            <Activity className="w-4 h-4 text-blue-400" />
          </div>
          {isHovered && (
            <div className="min-w-0">
              <h1 className="text-sm font-bold tracking-tight text-noc-text truncate">
                SDN AI NOC
              </h1>
              <p className="text-[10px] text-noc-muted truncate">OpenFlow Orchestrator</p>
            </div>
          )}
        </div>

        {/* Flush Square Navigation List */}
        <nav aria-label="Primary Workspace Views" className="flex flex-col py-2">
          {NAV_TABS.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                title={tab.label}
                onClick={() => onSelectTab(tab.id)}
                className={`w-full h-11 px-4 text-xs font-semibold flex items-center gap-3 border-l-2 transition-colors text-left ${
                  isActive
                    ? 'bg-blue-600/15 text-blue-400 border-blue-500'
                    : 'border-transparent text-noc-secondary hover:text-noc-text hover:bg-noc-surface'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                {isHovered && <span className="truncate">{tab.label}</span>}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Status & Actions */}
      <div className="border-t border-noc-border p-2.5 flex flex-col gap-2">
        {isHovered ? (
          <>
            <span className={`px-2.5 py-1 text-[11px] font-bold border text-center ${badge.cls}`}>
              {badge.label}
            </span>

            {isOnline && status && (
              <div className="grid grid-cols-2 gap-1.5 text-[11px] font-mono">
                <span className="px-2 py-1 bg-noc-surface border border-noc-border text-noc-secondary text-center">
                  {status.mode}
                </span>
                <span
                  className={`px-2 py-1 border text-center ${
                    status.routing_state === 'STEERED'
                      ? 'bg-purple-500/15 text-purple-400 border-purple-500/40 font-semibold'
                      : 'bg-noc-surface border-noc-border text-noc-secondary'
                  }`}
                >
                  {status.routing_state}
                </span>
              </div>
            )}

            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                onClick={onToggleTheme}
                className="px-2.5 py-2 bg-noc-surface border border-noc-border text-xs font-semibold text-noc-secondary hover:text-noc-text flex items-center justify-center gap-1.5 transition-colors"
                aria-label={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              >
                {theme === 'dark' ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
                <span>{theme === 'dark' ? 'Light' : 'Dark'}</span>
              </button>

              <button
                type="button"
                onClick={onOpenSettings}
                className="px-2.5 py-2 bg-noc-surface border border-noc-border text-xs font-semibold text-noc-secondary hover:text-noc-text flex items-center justify-center gap-1.5 transition-colors"
              >
                <Settings className="w-3.5 h-3.5" />
                <span>Settings</span>
              </button>
            </div>
          </>
        ) : (
          <div className="flex flex-col items-center gap-2">
            <button
              type="button"
              onClick={onToggleTheme}
              title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              aria-label={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              className="w-9 h-9 bg-noc-surface border border-noc-border text-noc-secondary hover:text-noc-text flex items-center justify-center transition-colors"
            >
              {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
            <button
              type="button"
              onClick={onOpenSettings}
              title="Settings"
              aria-label="Settings"
              className="w-9 h-9 bg-noc-surface border border-noc-border text-noc-secondary hover:text-noc-text flex items-center justify-center transition-colors"
            >
              <Settings className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>
    </aside>
  );
}

export function TopHeaderStrip({
  activeTab,
  connectionState,
  status,
  theme,
  onToggleTheme,
  onOpenSettings,
}: {
  activeTab: NocViewTab;
  connectionState: OperationalConnectionState;
  status: NetworkStatusPayload | null;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onOpenSettings: () => void;
}) {
  const currentTab = NAV_TABS.find((t) => t.id === activeTab);
  const badge = connectionBadge(connectionState);

  return (
    <header className="sticky top-0 z-30 h-14 px-4 lg:px-6 bg-noc-panel border-b border-noc-border flex items-center justify-between gap-3 shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        <h2 className="text-sm font-bold text-noc-text truncate">
          {currentTab?.label ?? 'Dashboard'}
        </h2>
      </div>

      <div className="flex items-center gap-2 text-xs">
        <span className={`px-2 py-0.5 text-[11px] font-bold border ${badge.cls}`}>
          {badge.label}
        </span>
        {status && (
          <span className="hidden sm:inline-block px-2 py-0.5 font-mono text-[11px] bg-noc-surface border border-noc-border text-noc-secondary">
            {status.mode} · {status.routing_state}
          </span>
        )}
        <button
          type="button"
          onClick={onToggleTheme}
          className="p-1.5 border border-noc-border bg-noc-surface text-noc-secondary hover:text-noc-text"
          aria-label="Toggle Theme"
        >
          {theme === 'dark' ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
        </button>
        <button
          type="button"
          onClick={onOpenSettings}
          className="p-1.5 border border-noc-border bg-noc-surface text-noc-secondary hover:text-noc-text"
          aria-label="Open Settings"
        >
          <Settings className="w-3.5 h-3.5" />
        </button>
      </div>
    </header>
  );
}
