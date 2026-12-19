'use client';

import React, { useEffect, useState, useCallback } from 'react';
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
import {
  NetworkMetric,
  LogEntry,
  PolicyMode,
  NetworkDataSource,
  NetworkStatusPayload,
  TopologyData,
} from '@/types/network';
import { WifiOff, ServerOff } from 'lucide-react';

interface NetworkApiResponse {
  status: NetworkStatusPayload;
  topology: TopologyData | null;
  topologyError: string | null;
}

export default function Home() {
  const [status, setStatus] = useState<NetworkStatusPayload | null>(null);
  const [topology, setTopology] = useState<TopologyData | null>(null);
  const [history, setHistory] = useState<NetworkMetric[]>([]);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [topologyError, setTopologyError] = useState<string | null>(null);
  const [controlError, setControlError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState('Dashboard');
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');

  useEffect(() => {
    const savedTheme = localStorage.getItem('pbl4_theme') as 'dark' | 'light' | null;
    if (savedTheme === 'light' || savedTheme === 'dark') {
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

  const appendLog = useCallback((type: LogEntry['type'], message: string, details?: string) => {
    setLogs(prev => {
      const entry: LogEntry = {
        id: `${Date.now()}_${prev.length}`,
        timestamp: new Date().toLocaleTimeString(),
        type,
        message,
        details,
      };
      return [entry, ...prev].slice(0, 50);
    });
  }, []);

  const handleToggleTheme = () => {
    const nextTheme = theme === 'dark' ? 'light' : 'dark';
    setTheme(nextTheme);
    localStorage.setItem('pbl4_theme', nextTheme);
  };

  const fetchState = useCallback(async () => {
    try {
      const res = await fetch('/api/network', { cache: 'no-store' });
      const payload = await res.json();

      if (!res.ok) {
        const errMsg = payload?.error || `Backend HTTP ${res.status}`;
        setStatus(null);
        setTopology(null);
        setBackendError(errMsg);
        return;
      }

      const data = payload as NetworkApiResponse;
      setBackendError(null);
      setStatus(data.status);
      setTopology(data.topology);
      setTopologyError(data.topologyError);

      const s = data.status;
      const cap = s.active_path_capacity_mbps;
      const load =
        cap !== null && cap > 0
          ? Number(Math.min(100, (s.current_bandwidth / cap) * 100).toFixed(1))
          : null;

      const metric: NetworkMetric = {
        timestamp: new Date().toLocaleTimeString(),
        actualBandwidth: Number(s.current_bandwidth.toFixed(1)),
        predictedBandwidth: Number(s.predicted_bandwidth.toFixed(1)),
        latency: s.latency_ms,
        packetLoss: s.packet_loss,
        pathLoad: load,
      };

      setHistory(prev => {
        const last = prev[prev.length - 1];
        if (last && last.timestamp === metric.timestamp) {
          return [...prev.slice(0, -1), metric];
        }
        return [...prev, metric].slice(-30);
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to reach /api/network';
      console.error('Failed to fetch network state:', err);
      setStatus(null);
      setTopology(null);
      setBackendError(message);
    }
  }, []);

  useEffect(() => {
    fetchState();
    const interval = setInterval(fetchState, 1000);
    return () => clearInterval(interval);
  }, [fetchState]);

  const sendControlCommand = async (body: Record<string, unknown>, label: string) => {
    setControlError(null);
    try {
      const res = await fetch('/api/network', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        const detail = data?.detail || data?.error || `HTTP ${res.status}`;
        setControlError(detail);
        appendLog('ERROR', `${label} thất bại (${res.status})`, detail);
      } else {
        appendLog('ORCHESTRATE', `${label} thành công`, data?.message);
        await fetchState();
      }
    } catch (err) {
      const detail = err instanceof Error ? err.message : 'Network error';
      setControlError(detail);
      appendLog('ERROR', `${label} lỗi kết nối`, detail);
    }
  };

  const handleSetMode = async (mode: PolicyMode) => {
    await sendControlCommand({ mode }, `Chuyển chế độ ${mode}`);
  };

  const handleExecuteReroute = async (targetPathId: string, matchFields?: Record<string, unknown>) => {
    await sendControlCommand(
      { action: 'REROUTE', target_path_id: targetPathId, match_fields: matchFields },
      `REROUTE sang tuyến ${targetPathId}`
    );
  };

  const handleExecuteRestore = async () => {
    await sendControlCommand({ action: 'RESTORE' }, 'RESTORE tuyến mặc định');
  };

  const handleSetThreshold = async (ratio: number) => {
    await sendControlCommand(
      { action: 'SET_THRESHOLD', surge_threshold_ratio: ratio },
      `Cập nhật ngưỡng ${(ratio * 100).toFixed(0)}%`
    );
  };

  const dataSource: NetworkDataSource =
    status === null
      ? 'BACKEND_OFFLINE'
      : status.is_controller_connected
      ? 'LIVE_SDN'
      : 'BACKEND_NO_CONTROLLER';

  const latestMetric = history.length > 0 ? history[history.length - 1] : null;

  return (
    <main
      className={`min-h-screen p-4 md:p-6 transition-colors duration-300 font-sans ${
        theme === 'light' ? 'bg-slate-100 text-slate-900 light' : 'bg-[#080d1a] text-slate-100 dark'
      }`}
    >
      {dataSource === 'BACKEND_OFFLINE' && (
        <div className="mb-4 p-3.5 rounded-xl border border-rose-400 bg-rose-50 text-rose-950 dark:border-rose-500/40 dark:bg-rose-950/30 dark:text-rose-200 flex items-center justify-between text-xs shadow-md">
          <div className="flex items-center gap-2.5">
            <ServerOff className="w-4 h-4 text-rose-600 dark:text-rose-400 flex-shrink-0" />
            <div>
              <span className="font-bold uppercase tracking-wide">Backend Offline: </span>
              <span>{backendError || 'Không thể kết nối tới FastAPI Backend.'}</span>
            </div>
          </div>
        </div>
      )}

      {dataSource === 'BACKEND_NO_CONTROLLER' && (
        <div className="mb-4 p-3.5 rounded-xl border border-amber-400 bg-amber-50 text-amber-950 dark:border-amber-500/40 dark:bg-amber-950/30 dark:text-amber-200 flex items-center justify-between text-xs shadow-md">
          <div className="flex items-center gap-2.5">
            <WifiOff className="w-4 h-4 text-amber-600 dark:text-amber-400 flex-shrink-0" />
            <div>
              <span className="font-bold uppercase tracking-wide">SDN Controller Offline: </span>
              <span>Backend AI đang hoạt động nhưng chưa kết nối được Ryu SDN Controller.</span>
            </div>
          </div>
        </div>
      )}

      <Header
        mode={status?.mode ?? null}
        routingState={status?.routing_state ?? null}
        isSpikeActive={Boolean(status?.surge_active)}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        onOpenSettings={() => setIsSettingsOpen(true)}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        dataSource={dataSource}
        activeSwitches={status?.active_switches ?? null}
      />

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        currentThresholdRatio={status?.surge_threshold_ratio ?? null}
        activeCapacity={status?.active_path_capacity_mbps ?? null}
        onSaveThreshold={handleSetThreshold}
      />

      {activeTab === 'Dashboard' && (
        <div className="space-y-6">
          <MetricsCards
            currentMetric={latestMetric}
            capacity={status?.active_path_capacity_mbps ?? null}
            threshold={status?.surge_threshold_mbps ?? null}
            hasAiCheckpoint={Boolean(status?.has_ai_checkpoint)}
          />

          <div className="w-full h-[460px]">
            <TopologyCanvas
              activePathId={status?.active_path_id ?? null}
              routingState={status?.routing_state ?? null}
              isSpikeActive={Boolean(status?.surge_active)}
              topology={topology}
              topologyError={topologyError || backendError}
              thresholdRatio={status?.surge_threshold_ratio ?? null}
            />
          </div>

          <div className="w-full h-[360px]">
            <TrafficChart
              history={history}
              threshold={status?.surge_threshold_mbps ?? null}
            />
          </div>

          <EventConsole logs={logs} />
        </div>
      )}

      {activeTab === 'Topology' && (
        <div className="space-y-6">
          <div className="h-[520px]">
            <TopologyCanvas
              activePathId={status?.active_path_id ?? null}
              routingState={status?.routing_state ?? null}
              isSpikeActive={Boolean(status?.surge_active)}
              topology={topology}
              topologyError={topologyError || backendError}
              thresholdRatio={status?.surge_threshold_ratio ?? null}
            />
          </div>

          <DeviceHeatmap
            topology={topology}
            thresholdRatio={status?.surge_threshold_ratio ?? null}
          />
          <DeviceInventoryView
            topology={topology}
            thresholdRatio={status?.surge_threshold_ratio ?? null}
          />
        </div>
      )}

      {activeTab === 'AI_Prediction' && (
        <AiPredictionView
          currentMetric={latestMetric}
          history={history}
          threshold={status?.surge_threshold_mbps ?? null}
          thresholdRatio={status?.surge_threshold_ratio ?? null}
          hasAiCheckpoint={Boolean(status?.has_ai_checkpoint)}
          activePathId={status?.active_path_id ?? null}
          availablePaths={status?.available_paths ?? []}
        />
      )}

      {activeTab === 'Engineering' && (
        <TrafficEngineeringView
          mode={status?.mode ?? null}
          routingState={status?.routing_state ?? null}
          activePathId={status?.active_path_id ?? null}
          availablePaths={status?.available_paths ?? []}
          topFlows={status?.top_flows ?? []}
          bandwidth={latestMetric?.actualBandwidth ?? null}
          capacity={status?.active_path_capacity_mbps ?? null}
          onSetMode={handleSetMode}
          onExecuteReroute={handleExecuteReroute}
          onExecuteRestore={handleExecuteRestore}
          controlError={controlError}
        />
      )}

      <footer className="text-center py-4 mt-8 border-t border-gray-900 text-xs text-gray-500">
        PBL4 Network Monitor • Ryu OpenFlow 1.3 SDN Controller • AI Traffic Orchestrator
      </footer>
    </main>
  );
}
