'use client';

import React, { useEffect, useState } from 'react';
import { Header } from '@/components/Header';
import { MetricsCards } from '@/components/MetricsCards';
import { ControlPanel } from '@/components/ControlPanel';
import { TopologyCanvas } from '@/components/TopologyCanvas';
import { TrafficChart } from '@/components/TrafficChart';
import { EventConsole } from '@/components/EventConsole';
import { NetworkMetric, LogEntry, RoutingPath, PolicyMode, ActivePolicy } from '@/lib/simulator';

interface NetworkState {
  history: NetworkMetric[];
  logs: LogEntry[];
  isSpikeActive: boolean;
  activePath: RoutingPath;
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  primaryCapacity: number;
  backupCapacity: number;
}

export default function Home() {
  const [state, setState] = useState<NetworkState | null>(null);

  const fetchState = async () => {
    try {
      const res = await fetch('/api/network');
      const data: NetworkState = await res.json();
      setState(data);
    } catch (err) {
      console.error('Failed to fetch network state:', err);
    }
  };

  useEffect(() => {
    fetchState();
    const interval = setInterval(fetchState, 1000);
    return () => clearInterval(interval);
  }, []);

  const handleToggleSpike = async (val: boolean) => {
    await fetch('/api/network', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'toggle_spike', value: val }),
    });
    fetchState();
  };

  const handleSetMode = async (mode: PolicyMode) => {
    await fetch('/api/network', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'set_mode', mode }),
    });
    fetchState();
  };

  const handleExecutePolicy = async (policy: ActivePolicy) => {
    await fetch('/api/network', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'execute_policy', policy }),
    });
    fetchState();
  };

  if (!state || state.history.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh]">
        <div className="w-12 h-12 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mb-4" />
        <p className="text-gray-400 text-sm">Đang khởi động hệ thống giám sát & mô phỏng SDN AI...</p>
      </div>
    );
  }

  const latestMetric = state.history[state.history.length - 1];

  return (
    <main>
      <Header
        mode={state.mode}
        activePolicy={state.activePolicy}
        isSpikeActive={state.isSpikeActive}
      />

      <MetricsCards
        currentMetric={latestMetric}
        capacity={state.activePath === 'PRIMARY' ? state.primaryCapacity : state.backupCapacity}
      />

      <ControlPanel
        isSpikeActive={state.isSpikeActive}
        mode={state.mode}
        activePolicy={state.activePolicy}
        onToggleSpike={handleToggleSpike}
        onSetMode={handleSetMode}
        onExecutePolicy={handleExecutePolicy}
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <TopologyCanvas
          activePath={state.activePath}
          activePolicy={state.activePolicy}
          primaryLoad={latestMetric.primaryPathLoad}
          backupLoad={latestMetric.backupPathLoad}
          bandwidth={latestMetric.actualBandwidth}
          predictedBandwidth={latestMetric.predictedBandwidth}
          isSpikeActive={state.isSpikeActive}
          mode={state.mode}
        />

        <TrafficChart history={state.history} />
      </div>

      <EventConsole logs={state.logs} />
    </main>
  );
}
