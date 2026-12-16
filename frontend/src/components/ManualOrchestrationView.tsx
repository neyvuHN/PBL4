'use client';

import React, { useState } from 'react';
import { Sliders, Flame, Bot, Shield, ArrowRightLeft, Cpu, Activity, Zap, CheckCircle2, AlertTriangle, RefreshCw, Gauge, Network } from 'lucide-react';
import { PolicyMode, ActivePolicy, RoutingPath, PathInfo } from '@/lib/simulator';
import { NETWORK_DEFAULTS } from '@/lib/constants';

interface ManualOrchestrationViewProps {
  isSpikeActive: boolean;
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  activePath?: RoutingPath | string;
  activePathId?: string;
  routingState?: string;
  availablePaths?: PathInfo[];
  bandwidth: number;
  capacity?: number;
  threshold?: number;
  restoreThreshold?: number;
  onToggleSpike: (val: boolean) => void;
  onSetMode: (mode: PolicyMode) => void;
  onExecutePolicy: (policy: ActivePolicy, pathId?: string) => void;
}

export const ManualOrchestrationView: React.FC<ManualOrchestrationViewProps> = ({
  isSpikeActive,
  mode,
  activePolicy,
  activePath = 'PRIMARY',
  activePathId,
  routingState = 'DEFAULT',
  availablePaths = [],
  bandwidth,
  capacity,
  threshold,
  restoreThreshold,
  onToggleSpike,
  onSetMode,
  onExecutePolicy,
}) => {
  const currentCapacity = capacity ?? (routingState === 'STEERED' ? NETWORK_DEFAULTS.BACKUP_CAPACITY_MBPS : NETWORK_DEFAULTS.DEFAULT_CAPACITY_MBPS);
  const currentThreshold = threshold ?? (currentCapacity * NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO);
  const currentRestore = restoreThreshold ?? (currentCapacity * NETWORK_DEFAULTS.RESTORE_RATIO);
  const loadPercentage = currentCapacity > 0 ? Math.min(100, (bandwidth / currentCapacity) * 100) : 0;
  const [selectedBwLimit, setSelectedBwLimit] = useState<number>(100);
  const [customPath, setCustomPath] = useState<string>(activePathId || activePath);
  const [lastActionTime, setLastActionTime] = useState<string | null>(null);

  const handleRouteExecute = (policy: ActivePolicy, pathName: string) => {
    onExecutePolicy(policy, pathName);
    setCustomPath(pathName);
    setLastActionTime(new Date().toLocaleTimeString());
  };

  const handleModeChange = (newMode: PolicyMode) => {
    onSetMode(newMode);
    setLastActionTime(new Date().toLocaleTimeString());
  };

  return (
    <div className="space-y-6">
      {/* Top Banner & Control Mode Switcher */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
              <Sliders className="w-5 h-5 text-amber-400" />
              Bảng Điều Phối Mạng Thủ Công (Manual Network Orchestrator)
            </h2>
            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/30">
              NOC Admin Mode
            </span>
          </div>
          <p className="text-xs text-gray-400 mt-1">
            Giao diện cho phép quản trị viên mạng trực tiếp chuyển tuyến OpenFlow, thay đổi băng thông QoS và can thiệp kịch bản sinh tải
          </p>
        </div>

        {/* Operating Mode Status & Toggle */}
        <div className="flex items-center gap-3">
          <div className="flex bg-slate-900 border border-slate-800 rounded-xl p-1 text-xs">
            <button
              onClick={() => handleModeChange('MANUAL')}
              className={`px-4 py-2 rounded-lg font-bold flex items-center gap-2 transition ${
                mode === 'MANUAL'
                  ? 'bg-amber-600 text-white shadow-lg glow-amber'
                  : 'text-gray-400 hover:text-gray-200'
              }`}
            >
              <Sliders className="w-4 h-4" />
              CHẾ ĐỘ THỦ CÔNG (MANUAL)
            </button>
            <button
              onClick={() => handleModeChange('AUTO_AI')}
              className={`px-4 py-2 rounded-lg font-bold flex items-center gap-2 transition ${
                mode === 'AUTO_AI'
                  ? 'bg-indigo-600 text-white shadow-lg glow-indigo'
                  : 'text-gray-400 hover:text-gray-200'
              }`}
            >
              <Bot className="w-4 h-4" />
              TỰ ĐỘNG AI (AUTO-AI)
            </button>
          </div>
        </div>
      </div>

      {/* Main Grid: 3 Sections */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

        {/* SECTION 1: ROUTING CONTROL & PATH OVERRIDE (5 Cols) */}
        <div className="lg:col-span-5 glass-panel p-6 rounded-xl border border-gray-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between border-b border-gray-800 pb-3 mb-4">
              <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <ArrowRightLeft className="w-4 h-4 text-blue-400" />
                1. Đổi Tuyến Đường Tuyến Mạng (Path Reroute Override)
              </h3>
              <span className="text-[10px] font-mono text-gray-400">OpenFlow 1.3</span>
            </div>

            <p className="text-xs text-gray-400 mb-4 leading-relaxed">
              Chọn tuyến WAN để ép chuyển luồng dữ liệu ngay lập tức. SDN Controller sẽ gửi bản tin <code className="text-cyan-300">OFPT_FLOW_MOD</code> để thay đổi Out-Port trên Switch.
            </p>

            {/* Path Selection Cards */}
            <div className="space-y-3 mb-4">
              {availablePaths && availablePaths.length > 0 ? (
                availablePaths.map((p, idx) => {
                  const isCurrent = activePathId ? String(activePathId) === String(p.path_id) : (idx === 0 ? activePath === 'PRIMARY' : activePath === 'BACKUP');
                  const isSteered = idx > 0;
                  return (
                    <div
                      key={p.path_id}
                      onClick={() => handleRouteExecute(isSteered ? 'REROUTE' : 'NORMAL', p.path_id)}
                      className={`p-3.5 rounded-xl border cursor-pointer transition-all flex items-center justify-between ${
                        isCurrent
                          ? (isSteered
                              ? 'bg-amber-600/20 border-amber-500 text-white shadow-lg glow-amber'
                              : 'bg-blue-600/20 border-blue-500 text-white shadow-lg glow-blue')
                          : 'bg-slate-900/60 border-slate-800 text-gray-400 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <div className={`p-2 rounded-lg ${isCurrent ? (isSteered ? 'bg-amber-500/20 text-amber-400' : 'bg-blue-500/20 text-blue-400') : 'bg-slate-800 text-gray-500'}`}>
                          {isSteered ? <Zap className="w-4 h-4" /> : <Network className="w-4 h-4" />}
                        </div>
                        <div>
                          <h4 className="text-xs font-bold text-slate-200">{p.label}</h4>
                          <p className="text-[11px] text-gray-400">
                            Băng thông {p.capacity_mbps} Mbps • Latency {p.base_delay_ms}ms {p.sublabel ? `(${p.sublabel})` : ''}
                          </p>
                        </div>
                      </div>
                      <span className={`px-2 py-1 rounded text-[10px] font-bold border ${
                        isCurrent
                          ? (isSteered ? 'bg-amber-500/20 text-amber-300 border-amber-500/40' : 'bg-blue-500/20 text-blue-300 border-blue-500/40')
                          : 'bg-slate-800 text-gray-500 border-slate-700'
                      }`}>
                        {isCurrent ? (isSteered ? 'ĐANG CHẠY (BẺ TUYẾN)' : 'ĐANG CHẠY (MẶC ĐỊNH)') : 'CHỌN TUYẾN'}
                      </span>
                    </div>
                  );
                })
              ) : (
                <>
                  <div
                    onClick={() => handleRouteExecute('NORMAL', 'PRIMARY')}
                    className={`p-3.5 rounded-xl border cursor-pointer transition-all flex items-center justify-between ${
                      routingState !== 'STEERED'
                        ? 'bg-blue-600/20 border-blue-500 text-white shadow-lg glow-blue'
                        : 'bg-slate-900/60 border-slate-800 text-gray-400 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`p-2 rounded-lg ${routingState !== 'STEERED' ? 'bg-blue-500/20 text-blue-400' : 'bg-slate-800 text-gray-500'}`}>
                        <Network className="w-4 h-4" />
                      </div>
                      <div>
                        <h4 className="text-xs font-bold text-slate-200">Tuyến Mặc Định (Dijkstra Default Path)</h4>
                        <p className="text-[11px] text-gray-400">Đường truyền ưu tiên chi phí thấp nhất</p>
                      </div>
                    </div>
                    <span className={`px-2 py-1 rounded text-[10px] font-bold border ${
                      routingState !== 'STEERED' ? 'bg-blue-500/20 text-blue-300 border-blue-500/40' : 'bg-slate-800 text-gray-500 border-slate-700'
                    }`}>
                      {routingState !== 'STEERED' ? 'ĐANG CHẠY' : 'CHỌN TUYẾN'}
                    </span>
                  </div>
                  <div
                    onClick={() => handleRouteExecute('REROUTE', 'BACKUP')}
                    className={`p-3.5 rounded-xl border cursor-pointer transition-all flex items-center justify-between ${
                      routingState === 'STEERED'
                        ? 'bg-amber-600/20 border-amber-500 text-white shadow-lg glow-amber'
                        : 'bg-slate-900/60 border-slate-800 text-gray-400 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`p-2 rounded-lg ${routingState === 'STEERED' ? 'bg-amber-500/20 text-amber-400' : 'bg-slate-800 text-gray-500'}`}>
                        <Zap className="w-4 h-4" />
                      </div>
                      <div>
                        <h4 className="text-xs font-bold text-slate-200">Tuyến Thay Thế (Candidate Steered Path)</h4>
                        <p className="text-[11px] text-gray-400">Đường truyền dự phòng tải cao</p>
                      </div>
                    </div>
                    <span className={`px-2 py-1 rounded text-[10px] font-bold border ${
                      routingState === 'STEERED' ? 'bg-amber-500/20 text-amber-300 border-amber-500/40' : 'bg-slate-800 text-gray-500 border-slate-700'
                    }`}>
                      {routingState === 'STEERED' ? 'ĐANG CHẠY (REROUTE)' : 'CHUYỂN TUYẾN'}
                    </span>
                  </div>
                </>
              )}
            </div>
          </div>

          {/* Reset button */}
          <button
            onClick={() => handleRouteExecute('NORMAL', availablePaths[0]?.path_id || 'DEFAULT')}
            className="w-full py-2.5 px-4 rounded-lg bg-slate-900 hover:bg-slate-800 text-gray-300 font-semibold text-xs border border-slate-700 transition flex items-center justify-center gap-2"
          >
            <RefreshCw className="w-3.5 h-3.5 text-blue-400" />
            KHÔI PHỤC TUYẾN MẶC ĐỊNH (RESTORE NORMAL ROUTE)
          </button>
        </div>

        {/* SECTION 2: QOS BANDWIDTH SCALING & CAPACITY MANAGEMENT (4 Cols) */}
        <div className="lg:col-span-4 glass-panel p-6 rounded-xl border border-gray-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between border-b border-gray-800 pb-3 mb-4">
              <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <Gauge className="w-4 h-4 text-purple-400" />
                2. Quản Lý Băng Thông & Hạn Ngạch QoS
              </h3>
              <span className="text-[10px] font-mono text-purple-400 font-bold">OpenFlow Queue</span>
            </div>

            <p className="text-xs text-gray-400 mb-4 leading-relaxed">
              Điều chỉnh tốc độ hạn ngạch băng thông (QoS Rate-Limit / Scaling) áp dụng trên các cổng Core Switch.
            </p>

            {/* Presets */}
            <div className="space-y-3 mb-4">
              <div className="flex items-center justify-between text-xs text-gray-300 font-medium">
                <span>Hạn ngạch băng thông hiện tại:</span>
                <span className="text-purple-400 font-bold text-sm">
                  {activePolicy === 'QOS_SCALE' ? '150 Mbps (Expanded)' : '100 Mbps (Standard)'}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  onClick={() => handleRouteExecute('QOS_SCALE', activePath)}
                  className={`py-3 px-3 rounded-xl border text-xs font-bold flex flex-col items-center gap-1 transition ${
                    activePolicy === 'QOS_SCALE'
                      ? 'bg-purple-600/30 border-purple-500 text-purple-200 shadow-lg glow-purple'
                      : 'bg-slate-900 border-slate-800 text-gray-400 hover:border-slate-700'
                  }`}
                >
                  <Sliders className="w-4 h-4 text-purple-400" />
                  MỞ RỘNG QOS 150M
                </button>

                <button
                  onClick={() => handleRouteExecute('NORMAL', activePath)}
                  className={`py-3 px-3 rounded-xl border text-xs font-bold flex flex-col items-center gap-1 transition ${
                    activePolicy === 'NORMAL'
                      ? 'bg-blue-600/30 border-blue-500 text-blue-200'
                      : 'bg-slate-900 border-slate-800 text-gray-400 hover:border-slate-700'
                  }`}
                >
                  <Shield className="w-4 h-4 text-blue-400" />
                  CHUẨN QOS 100M
                </button>
              </div>
            </div>
          </div>

          {/* Current Traffic Load Status */}
          <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs">
            <div className="flex justify-between text-gray-400 mb-1">
              <span>Mức tải thực tế:</span>
              <span className="text-slate-200 font-mono font-bold">
                {bandwidth.toFixed(1)} / {currentCapacity.toFixed(1)} Mbps ({loadPercentage.toFixed(1)}%)
              </span>
            </div>
            <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${
                  bandwidth >= currentThreshold
                    ? 'bg-rose-500'
                    : bandwidth >= currentRestore
                    ? 'bg-amber-500'
                    : 'bg-emerald-500'
                }`}
                style={{ width: `${loadPercentage}%` }}
              />
            </div>
          </div>
        </div>

        {/* SECTION 3: TRAFFIC GENERATOR & STRESS TEST CONSOLE (3 Cols) */}
        <div className="lg:col-span-3 glass-panel p-6 rounded-xl border border-gray-800 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between border-b border-gray-800 pb-3 mb-4">
              <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <Flame className="w-4 h-4 text-rose-400" />
                3. Giả Lập Sinh Tải (Traffic Surge)
              </h3>
            </div>

            <p className="text-xs text-gray-400 mb-4 leading-relaxed">
              Tạo dòng lưu lượng tăng đột biến (~100 Mbps) từ Host <code className="text-rose-400">h_traf_a</code> để thử nghiệm cơ chế chịu tải.
            </p>

            <button
              onClick={() => {
                onToggleSpike(!isSpikeActive);
                setLastActionTime(new Date().toLocaleTimeString());
              }}
              className={`w-full py-4 px-4 rounded-xl font-bold text-xs transition-all flex flex-col items-center justify-center gap-2 shadow-xl ${
                isSpikeActive
                  ? 'bg-rose-600 text-white glow-rose animate-pulse'
                  : 'bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30'
              }`}
            >
              <Flame className="w-6 h-6" />
              {isSpikeActive ? 'TẮT TẢI ĐỘT BIẾN' : 'BẬT TẢI ĐỘT BIẾN (TRAFFIC SURGE)'}
            </button>
          </div>

          <div className="mt-4 pt-3 border-t border-slate-800 text-[11px] text-gray-400 text-center font-mono">
            {lastActionTime ? `Lần can thiệp gần nhất: [${lastActionTime}]` : 'Chưa có thao tác can thiệp'}
          </div>
        </div>

      </div>

      {/* Live Flow Modification Log Preview */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800">
        <h3 className="text-sm font-bold text-slate-200 mb-3 flex items-center gap-2">
          <Activity className="w-4 h-4 text-emerald-400" />
          Nhật Ký Bản Tin Điều Phối Thủ Công (OpenFlow 1.3 Flow Mod Output)
        </h3>

        <div className="p-4 rounded-xl bg-slate-950 font-mono text-xs text-slate-300 border border-slate-800 space-y-1.5">
          <div className="text-emerald-400 font-bold">[SDN_ORCHESTRATOR] Mode: {mode} | Active Policy: {activePolicy}</div>
          <div className="text-gray-400">Current Active Route: {activePathId || activePath} ({routingState === 'STEERED' ? 'Tuyến Bẻ' : 'Tuyến Mặc Định'})</div>
          <div className="text-cyan-300">OpenFlow Command: OFPT_FLOW_MOD (xid=0x4a2) priority=100 match=[in_port=1, eth_type=0x0800] actions=[Dynamic Steer: {routingState === 'STEERED' ? 'Yes' : 'No'}]</div>
          <div className="text-amber-400 text-[11px] font-sans pt-1">
            Status: Controller Ryu đã xác nhận áp dụng luồng thành công. Tải đường truyền phản hồi ngay lập tức.
          </div>
        </div>
      </div>
    </div>
  );
};
