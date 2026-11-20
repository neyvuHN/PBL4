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
import { NetworkMetric, LogEntry, RoutingPath, PolicyMode, ActivePolicy, NetworkDataSource, PathInfo } from '@/lib/simulator';
import { TopologyData } from '@/lib/defaultTopology';
import { NETWORK_DEFAULTS } from '@/lib/constants';
import { AlertTriangle, WifiOff, ServerOff } from 'lucide-react';

interface NetworkState {
  history: NetworkMetric[];
  logs: LogEntry[];
  isSpikeActive: boolean;
  activePath: RoutingPath;
  activePathId?: string;
  routingState?: string;
  availablePaths?: PathInfo[];
  capacity?: number;
  activePathCapacity?: number;
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  primaryCapacity: number;
  backupCapacity: number;
  surgeThresholdRatio?: number;
  congestionThresholdMbps?: number;
  backendConnected?: boolean;
  controllerConnected?: boolean;
  activeSwitches?: number;
  hasAiCheckpoint?: boolean;
  dataSource?: NetworkDataSource;
  statusMessage?: string;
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

  const handleExecutePolicy = async (policy: ActivePolicy, pathId?: string) => {
    await fetch('/api/network', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'execute_policy', policy, target_path_id: pathId }),
    });
    fetchState();
  };

  const handleSetThreshold = async (ratio: number) => {
    await fetch('/api/network', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'set_threshold', ratio }),
    });
    fetchState();
  };

  if (!state) {
    return (
      <div className={`flex flex-col items-center justify-center min-h-[60vh] ${theme === 'light' ? 'light' : ''}`}>
        <div className="w-12 h-12 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mb-4" />
        <p className="text-gray-400 text-sm">Đang kết nối tới Backend AI & Ryu Controller...</p>
      </div>
    );
  }

  const emptyMetric: NetworkMetric = {
    timestamp: new Date().toLocaleTimeString(),
    actualBandwidth: 0.0,
    predictedBandwidth: 0.0,
    latency: 0,
    packetLoss: 0.0,
    pathLoad: 0,
    primaryPathLoad: 0,
    backupPathLoad: 0,
    isReal: false,
  };

  const latestMetric = state.history.length > 0 ? state.history[state.history.length - 1] : emptyMetric;

  return (
    <main className={`min-h-screen p-4 md:p-6 transition-colors duration-300 font-sans ${
      theme === 'light' ? 'bg-slate-100 text-slate-900 light' : 'bg-[#080d1a] text-slate-100 dark'
    }`}>
      {/* CẢNH BÁO MINH BẠCH NGUỒN DỮ LIỆU THẬT / FALLBACK */}
      {state.dataSource === 'OFFLINE_FALLBACK' && (
        <div className="mb-4 p-3.5 rounded-xl border border-rose-400 bg-rose-50 text-rose-950 dark:border-rose-500/40 dark:bg-rose-950/30 dark:text-rose-200 flex items-center justify-between text-xs shadow-md">
          <div className="flex items-center gap-2.5">
            <ServerOff className="w-4 h-4 text-rose-600 dark:text-rose-400 flex-shrink-0 animate-pulse" />
            <div>
              <span className="font-bold uppercase tracking-wide">⚠️ Cảnh báo Backend Offline (Chế độ Ngoại tuyến): </span>
              <span>Chưa kết nối được Backend Python (:8000). Toàn bộ số liệu lưu lượng đo đạc hiện là 0.0 Mbps và đồ thị mạng hiển thị Topology tĩnh dự phòng (topo_v1). Vui lòng bật backend: <code className="px-1.5 py-0.5 rounded bg-rose-200 dark:bg-rose-900/60 font-mono">uvicorn backend_ai.main:app --port 8000</code>.</span>
            </div>
          </div>
        </div>
      )}

      {state.dataSource === 'BACKEND_NO_CONTROLLER' && (
        <div className="mb-4 p-3.5 rounded-xl border border-amber-400 bg-amber-50 text-amber-950 dark:border-amber-500/40 dark:bg-amber-950/30 dark:text-amber-200 flex items-center justify-between text-xs shadow-md">
          <div className="flex items-center gap-2.5">
            <WifiOff className="w-4 h-4 text-amber-600 dark:text-amber-400 flex-shrink-0 animate-pulse" />
            <div>
              <span className="font-bold uppercase tracking-wide">⚠️ Cảnh báo Ryu Offline: </span>
              <span>Backend AI đang hoạt động nhưng Ryu SDN Controller (:8080) chưa kết nối. Băng thông OpenFlow đo đạc hiện là 0 Mbps. Vui lòng bật <code className="px-1.5 py-0.5 rounded bg-amber-200 dark:bg-amber-900/60 font-mono">ryu-manager controller/ryu_app.py</code> và Mininet.</span>
            </div>
          </div>
        </div>
      )}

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
        dataSource={state.dataSource}
        activeSwitches={state.activeSwitches}
        hasAiCheckpoint={state.hasAiCheckpoint}
      />

      {/* SETTINGS POPUP MODAL */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        currentThresholdRatio={state.surgeThresholdRatio ?? NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO}
        primaryCapacity={state.primaryCapacity}
        onSaveThreshold={handleSetThreshold}
      />

      {/* 2. CORE WORKFLOW SUITE SWITCHER (4 PAGES) */}

      {/* PAGE 1: DASHBOARD – TỔNG QUAN */}
      {activeTab === 'Dashboard' && (
        <div className="space-y-6">
          <MetricsCards
            currentMetric={latestMetric}
            capacity={state.capacity ?? state.activePathCapacity ?? (state.activePath === 'PRIMARY' ? state.primaryCapacity : state.backupCapacity)}
            threshold={state.congestionThresholdMbps ?? ((state.capacity ?? state.primaryCapacity) * (state.surgeThresholdRatio ?? NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO))}
          />

          <div className="w-full h-[460px]">
            <TopologyCanvas
              activePath={state.activePath}
              activePathId={state.activePathId}
              routingState={state.routingState}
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
            <TrafficChart
              history={state.history}
              threshold={state.congestionThresholdMbps ?? ((state.capacity ?? state.primaryCapacity) * (state.surgeThresholdRatio ?? NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO))}
            />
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
              activePathId={state.activePathId}
              routingState={state.routingState}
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
            activePathId={state.activePathId}
            routingState={state.routingState}
            isSpikeActive={state.isSpikeActive}
            bandwidth={latestMetric.actualBandwidth}
          />

          <DeviceInventoryView
            activePath={state.activePath}
            activePathId={state.activePathId}
            routingState={state.routingState}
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
          threshold={state.congestionThresholdMbps ?? (state.primaryCapacity * (state.surgeThresholdRatio ?? NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO))}
          thresholdRatio={state.surgeThresholdRatio ?? NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO}
          hasAiCheckpoint={state.hasAiCheckpoint}
        />
      )}

      {/* PAGE 4: TRAFFIC ENGINEERING – ĐIỀU PHỐI (TÍCH HỢP AI ĐỀ XUẤT + THỦ CÔNG) */}
      {activeTab === 'Engineering' && (
        <TrafficEngineeringView
          isSpikeActive={state.isSpikeActive}
          mode={state.mode}
          activePolicy={state.activePolicy}
          activePath={state.activePath}
          activePathId={state.activePathId}
          routingState={state.routingState}
          availablePaths={state.availablePaths}
          bandwidth={latestMetric.actualBandwidth}
          capacity={state.capacity ?? state.activePathCapacity ?? state.primaryCapacity}
          primaryCapacity={state.primaryCapacity}
          backupCapacity={state.backupCapacity}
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
