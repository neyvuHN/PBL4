'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { ArrowRight, Network } from 'lucide-react';
import { EventConsole } from '@/components/common/EventConsole';
import { MetricsCards } from '@/components/common/MetricsCards';
import { SettingsModal } from '@/components/common/SettingsModal';
import { TrafficChart } from '@/components/common/TrafficChart';
import { AiTrafficControlView } from '@/components/control/AiTrafficControlView';
import { DevicesDiagnosticsView } from '@/components/diagnostics/DevicesDiagnosticsView';
import { StatusBanner } from '@/components/layout/StatusBanner';
import { TopHeaderStrip, TopNavBar } from '@/components/layout/TopNavBar';
import { TopologyMap } from '@/components/topology/TopologyMap';
import { useNocTelemetry } from '@/hooks/useNocTelemetry';
import { NocViewTab, ThemeMode } from '@/types/network';

const THEME_STORAGE_KEY = 'pbl4_theme';

export default function NocDashboardPage() {
  const {
    connectionState,
    configError,
    backendError,
    controlError,
    status,
    topology,
    chartHistory,
    eventLogs,
    isMutating,
    clearControlError,
    clearEventLogs,
    refreshNow,
    setMode,
    rerouteFlow,
    restoreDefault,
    setThresholdRatio,
  } = useNocTelemetry();

  const [activeTab, setActiveTab] = useState<NocViewTab>('dashboard');
  const [theme, setTheme] = useState<ThemeMode>('dark');
  const [isSettingsOpen, setIsSettingsOpen] = useState<boolean>(false);

  const applyThemeClass = useCallback((nextTheme: ThemeMode) => {
    const root = document.documentElement;
    root.classList.remove('dark', 'light');
    root.classList.add(nextTheme);
  }, []);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === 'light' || saved === 'dark') {
        setTheme(saved);
        applyThemeClass(saved);
      } else {
        applyThemeClass('dark');
      }
    } catch (err) {
      console.error('[NocDashboardPage] Failed reading persisted theme preference:', err);
      applyThemeClass('dark');
    }
  }, [applyThemeClass]);

  const handleToggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next: ThemeMode = prev === 'dark' ? 'light' : 'dark';
      applyThemeClass(next);
      try {
        window.localStorage.setItem(THEME_STORAGE_KEY, next);
      } catch (err) {
        console.error('[NocDashboardPage] Failed saving theme preference:', err);
      }
      return next;
    });
  }, [applyThemeClass]);

  const discoveredNodesCount = topology?.nodes.length ?? 0;
  const discoveredLinksCount = topology?.links.length ?? 0;
  const congestedLinksCount = topology?.links.filter((l) => l.is_congested).length ?? 0;

  const isFullBleedTopology = activeTab === 'topology';

  return (
    <div className="min-h-screen w-full pl-14 flex flex-col">
      <TopNavBar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        connectionState={connectionState}
        status={status}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        onOpenSettings={() => setIsSettingsOpen(true)}
      />

      <div className="min-w-0 flex-1 flex flex-col">
        <TopHeaderStrip
          activeTab={activeTab}
          connectionState={connectionState}
          status={status}
          theme={theme}
          onToggleTheme={handleToggleTheme}
          onOpenSettings={() => setIsSettingsOpen(true)}
        />

        <main
          className={
            isFullBleedTopology
              ? 'flex-1 flex flex-col min-h-0'
              : 'flex-1 p-4 lg:p-6 flex flex-col gap-5'
          }
        >
          <div className={isFullBleedTopology ? 'px-4 pt-2 empty:hidden' : 'empty:hidden'}>
            <StatusBanner
              connectionState={connectionState}
              configError={configError}
              backendError={backendError}
              controlError={controlError}
              topologyWarnings={topology?.warnings ?? []}
              scalingState={status?.scaling_state}
              onRetry={() => void refreshNow()}
              onDismissControlError={clearControlError}
            />
          </div>

          {activeTab === 'dashboard' && (
            <div className="flex flex-col gap-5">
              <MetricsCards status={status} connectionState={connectionState} />

              <div className="noc-panel rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 text-xs">
                  <div className="w-8 h-8 rounded-lg bg-blue-500/15 border border-blue-500/30 flex items-center justify-center">
                    <Network className="w-4 h-4 text-noc-accent" />
                  </div>
                  <div>
                    <span className="font-bold text-noc-text">Live Topology Summary: </span>
                    <span className="text-noc-secondary font-mono">
                      {topology
                        ? `${discoveredNodesCount} devices · ${discoveredLinksCount} physical links · ${congestedLinksCount} congested`
                        : 'Unavailable (Backend disconnected)'}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveTab('topology')}
                  className="px-3.5 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors"
                >
                  <span>Open Topology Map</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                <TrafficChart
                  history={chartHistory}
                  connectionState={connectionState}
                  theme={theme}
                  heightClass="h-[320px]"
                />
                <EventConsole logs={eventLogs} onClear={clearEventLogs} />
              </div>
            </div>
          )}

          {activeTab === 'topology' && (
            <TopologyMap
              topology={topology}
              connectionState={connectionState}
              backendError={backendError}
              fullBleed
            />
          )}

          {activeTab === 'control' && (
            <div className="flex flex-col gap-5">
              <AiTrafficControlView
                status={status}
                connectionState={connectionState}
                chartHistory={chartHistory}
                theme={theme}
                isMutating={isMutating}
                controlError={controlError}
                onSetMode={setMode}
                onReroute={rerouteFlow}
                onRestore={restoreDefault}
              />
              <EventConsole logs={eventLogs} onClear={clearEventLogs} />
            </div>
          )}

          {activeTab === 'diagnostics' && (
            <div className="flex flex-col gap-5">
              <DevicesDiagnosticsView
                topology={topology}
                status={status}
                connectionState={connectionState}
              />
              <EventConsole logs={eventLogs} onClear={clearEventLogs} />
            </div>
          )}

          <SettingsModal
            isOpen={isSettingsOpen}
            onClose={() => setIsSettingsOpen(false)}
            status={status}
            connectionState={connectionState}
            isMutating={isMutating}
            controlError={controlError}
            onSaveThresholdRatio={setThresholdRatio}
          />
        </main>
      </div>
    </div>
  );
}
