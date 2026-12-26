'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { EventConsole } from '@/components/common/EventConsole';
import { MetricsCards } from '@/components/common/MetricsCards';
import {
  InfrastructureHealthBar,
  TopNNetworkPanels,
} from '@/components/common/NetworkOverviewPanels';
import { SettingsModal } from '@/components/common/SettingsModal';
import { SessionKpiSummary } from '@/components/common/SessionKpiSummary';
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
    clearChartHistory,
    refreshNow,
    setMode,
    rerouteFlow,
    restoreDefault,
    setThresholdRatio,
    appendEventLog,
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

              <InfrastructureHealthBar
                topology={topology}
                connectionState={connectionState}
                onOpenTopology={() => setActiveTab('topology')}
              />

              <TopNNetworkPanels
                topology={topology}
                status={status}
                connectionState={connectionState}
              />

              <SessionKpiSummary
                history={chartHistory}
                status={status}
                connectionState={connectionState}
                onClearHistory={clearChartHistory}
              />

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                <TrafficChart
                  history={chartHistory}
                  connectionState={connectionState}
                  theme={theme}
                  heightClass="h-[320px]"
                  forecastHorizonSeconds={status?.forecast_horizon_seconds ?? null}
                  status={status}
                  onClearHistory={clearChartHistory}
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
                topology={topology}
                connectionState={connectionState}
                chartHistory={chartHistory}
                theme={theme}
                isMutating={isMutating}
                controlError={controlError}
                onSetMode={setMode}
                onReroute={rerouteFlow}
                onRestore={restoreDefault}
                onRefreshTelemetry={refreshNow}
                onClearChartHistory={clearChartHistory}
                onAppendLog={appendEventLog}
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
