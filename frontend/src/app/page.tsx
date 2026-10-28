'use client';

import React, { useEffect, useState } from 'react';
import { Header } from '@/components/Header';
import { MetricsCards } from '@/components/MetricsCards';
import { TopologyCanvas } from '@/components/TopologyCanvas';
import { TrafficChart } from '@/components/TrafficChart';
import { EventConsole } from '@/components/EventConsole';
import { DeviceHeatmap } from '@/components/DeviceHeatmap';
import { DeviceInventoryView } from '@/components/DeviceInventoryView';
import { AiPredictionView } from '@/components/AiPredictionView';
import { TrafficEngineeringView } from '@/components/TrafficEngineeringView';
import { SettingsModal } from '@/components/SettingsModal';
import { NetworkMetric, LogEntry, RoutingPath, PolicyMode, ActivePolicy } from '@/lib/simulator';
import { TopologyData } from '@/lib/defaultTopology';

interface NetworkState {
  history: NetworkMetric[];
  logs: LogEntry[];
  isSpikeActive: boolean;
  activePath: RoutingPath;
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  primaryCapacity: number;
  backupCapacity: number;
  topology?: TopologyData;
}

export default function Home() {
  const [state, setState] = useState<NetworkState | null>(null);
  const [activeTab, setActiveTab] = useState('Dashboard');
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');

  useEffect(() => {
    const savedTheme = localStorage.getItem('pbl4_theme') as 'dark' | 'light';
    if (savedTheme) {
      setTheme(savedTheme);
    }
  }, []);

  useEffect(() => {
    if (theme === 'light') {
      document.documentElement.classList.add('light');
      document.documentElement.classList.remove('dark');
      document.body.classList.add('light');
      document.body.classList.remove('dark');
    } else {
      document.documentElement.classList.add('dark');
      document.documentElement.classList.remove('light');
      document.body.classList.add('dark');
      document.body.classList.remove('light');
    }
  }, [theme]);

  const handleToggleTheme = () => {
    const nextTheme = theme === 'dark' ? 'light' : 'dark';
    setTheme(nextTheme);
    localStorage.setItem('pbl4_theme', nextTheme);
  };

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
    const interval = setInterval(fetchState, 500);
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
      <div className={`flex flex-col items-center justify-center min-h-[60vh] ${theme === 'light' ? 'light' : ''}`}>
        <div className="w-12 h-12 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mb-4" />
        <p className="text-gray-400 text-sm">Đang khởi động NOC Console & Hệ thống mô phỏng SDN AI...</p>
      </div>
    );
  }

  const latestMetric = state.history[state.history.length - 1];

  return (
    <main className={`min-h-screen p-4 md:p-6 transition-colors duration-300 font-sans ${
      theme === 'light' ? 'bg-slate-100 text-slate-900 light' : 'bg-[#080d1a] text-slate-100 dark'
    }`}>
      {/* 1. ENTERPRISE HEADER & NAV BAR (4 CORE PAGES) */}
      <Header
        mode={state.mode}
        activePolicy={state.activePolicy}
        isSpikeActive={state.isSpikeActive}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        onOpenSettings={() => setIsSettingsOpen(true)}
        theme={theme}
        onToggleTheme={handleToggleTheme}
      />

      {/* SETTINGS POPUP MODAL */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
      />

      {/* 2. CORE WORKFLOW SUITE SWITCHER (4 PAGES) */}

      {/* PAGE 1: DASHBOARD – TỔNG QUAN */}
      {activeTab === 'Dashboard' && (
        <div className="space-y-6">
          <MetricsCards
            currentMetric={latestMetric}
            capacity={state.activePath === 'PRIMARY' ? state.primaryCapacity : state.backupCapacity}
          />

          <div className="w-full h-[460px]">
            <TopologyCanvas
              activePath={state.activePath}
              activePolicy={state.activePolicy}
              primaryLoad={latestMetric.primaryPathLoad}
              backupLoad={latestMetric.backupPathLoad}
              bandwidth={latestMetric.actualBandwidth}
              predictedBandwidth={latestMetric.predictedBandwidth}
              isSpikeActive={state.isSpikeActive}
              mode={state.mode}
              topology={state.topology}
            />
          </div>

          <div className="w-full h-[360px]">
            <TrafficChart history={state.history} />
          </div>

          <EventConsole logs={state.logs} />
        </div>
      )}

      {/* PAGE 2: NETWORK MONITORING – GIÁM SÁT MẠNG */}
      {activeTab === 'Topology' && (
        <div className="space-y-6">
          <div className="h-[520px]">
            <TopologyCanvas
              activePath={state.activePath}
              activePolicy={state.activePolicy}
              primaryLoad={latestMetric.primaryPathLoad}
              backupLoad={latestMetric.backupPathLoad}
              bandwidth={latestMetric.actualBandwidth}
              predictedBandwidth={latestMetric.predictedBandwidth}
              isSpikeActive={state.isSpikeActive}
              mode={state.mode}
              topology={state.topology}
            />
          </div>

          <DeviceHeatmap
            activePath={state.activePath}
            isSpikeActive={state.isSpikeActive}
            bandwidth={latestMetric.actualBandwidth}
          />

          <DeviceInventoryView
            activePath={state.activePath}
            isSpikeActive={state.isSpikeActive}
            bandwidth={latestMetric.actualBandwidth}
          />
        </div>
      )}

      {/* PAGE 3: AI PREDICTION – DỰ ĐOÁN NGHẼN */}
      {activeTab === 'AI_Prediction' && (
        <AiPredictionView
          currentMetric={latestMetric}
          history={state.history}
        />
      )}

      {/* PAGE 4: TRAFFIC ENGINEERING – ĐIỀU PHỐI (TÍCH HỢP AI ĐỀ XUẤT + THỦ CÔNG) */}
      {activeTab === 'Engineering' && (
        <TrafficEngineeringView
          isSpikeActive={state.isSpikeActive}
          mode={state.mode}
          activePolicy={state.activePolicy}
          activePath={state.activePath}
          bandwidth={latestMetric.actualBandwidth}
          onToggleSpike={handleToggleSpike}
          onSetMode={handleSetMode}
          onExecutePolicy={handleExecutePolicy}
        />
      )}

      {/* FOOTER */}
      <footer className="text-center py-4 mt-8 border-t border-gray-900 text-xs text-gray-500">
        PBL4 Streamlined Network Monitor • Ryu OpenFlow 1.3 SDN Controller • AI Traffic Orchestrator
      </footer>
    </main>
  );
}
