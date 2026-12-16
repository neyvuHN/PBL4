'use client';

import React, { useState } from 'react';
import { Sliders, Bot, ArrowRightLeft, Shield, Zap, CheckCircle2, Flame, RefreshCw, Eye, Play, AlertTriangle, Cpu, Layers } from 'lucide-react';
import { PolicyMode, ActivePolicy, RoutingPath, PathInfo } from '@/lib/simulator';
import { NETWORK_DEFAULTS } from '@/lib/constants';

interface TrafficEngineeringViewProps {
  isSpikeActive: boolean;
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  activePath?: RoutingPath | string;
  activePathId?: string;
  routingState?: string;
  availablePaths?: PathInfo[];
  bandwidth: number;
  capacity?: number;
  primaryCapacity?: number;
  backupCapacity?: number;
  onToggleSpike: (val: boolean) => void;
  onSetMode: (mode: PolicyMode) => void;
  onExecutePolicy: (policy: ActivePolicy, pathId?: string) => void;
}

export const TrafficEngineeringView: React.FC<TrafficEngineeringViewProps> = ({
  isSpikeActive,
  mode,
  activePolicy,
  activePath = 'PRIMARY',
  activePathId,
  routingState = 'DEFAULT',
  availablePaths = [],
  bandwidth,
  capacity,
  primaryCapacity = NETWORK_DEFAULTS.PRIMARY_CAPACITY_MBPS,
  backupCapacity = NETWORK_DEFAULTS.BACKUP_CAPACITY_MBPS,
  onToggleSpike,
  onSetMode,
  onExecutePolicy,
}) => {
  const [subTab, setSubTab] = useState<'AI' | 'MANUAL'>('AI');
  const [lastActionMsg, setLastActionMsg] = useState<string | null>(null);

  // Manual Traffic Engineering Form State
  const [manualSource, setManualSource] = useState('s12');
  const [manualDest, setManualDest] = useState('s7');
  const [manualFlow, setManualFlow] = useState('web');
  const [manualPath, setManualPath] = useState<'PATH_1' | 'PATH_2'>('PATH_2');
  const [manualMaxLatency, setManualMaxLatency] = useState('30');
  const [manualExcludeCongested, setManualExcludeCongested] = useState(true);
  const [manualStatus, setManualStatus] = useState<'IDLE' | 'APPLYING' | 'SUCCESS'>('IDLE');

  const handleApproveAiRecommendation = () => {
    onExecutePolicy('REROUTE');
    setLastActionMsg(`[${new Date().toLocaleTimeString()}] Đã phê duyệt đề xuất AI: Chuyển luồng sang tuyến Backup WAN3 (S17).`);
  };

  const handleRollback = () => {
    onExecutePolicy('NORMAL');
    setLastActionMsg(`[${new Date().toLocaleTimeString()}] Đã thực thi Khôi phục (Rollback) về tuyến mặc định Primary WAN2 (S16).`);
  };

  const handleApplyManualPolicy = () => {
    setManualStatus('APPLYING');
    setTimeout(() => {
      const policy: ActivePolicy = manualPath === 'PATH_2' ? 'REROUTE' : 'NORMAL';
      onExecutePolicy(policy);
      setManualStatus('SUCCESS');
      const flowText = manualFlow === 'web' ? 'Web TCP/443' : manualFlow === 'api' ? 'API TCP/8080' : 'Generic Flow';
      const pathText = manualPath === 'PATH_2' ? 'Tuyến 2 (Backup WAN3 S17)' : 'Tuyến 1 (Primary WAN2 S16)';
      setLastActionMsg(`[${new Date().toLocaleTimeString()}] Đã áp dụng quy tắc OpenFlow FlowMod: ${manualSource} -> ${manualDest} (${flowText}) qua ${pathText}.`);
    }, 600);
  };

  const handleCancelManual = () => {
    setManualPath('PATH_1');
    onExecutePolicy('NORMAL');
    setManualStatus('IDLE');
    setLastActionMsg(`[${new Date().toLocaleTimeString()}] Đã hủy bỏ cấu hình thủ công. Khôi phục về tuyến mặc định.`);
  };

  return (
    <div className="space-y-6">
      {/* Top Banner & Sub-Tab Switcher */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Sliders className="w-5 h-5 text-amber-400" />
            Điều Phối Lưu Lượng Mạng (Traffic Engineering & Orchestration)
          </h2>
          <p className="text-xs text-gray-400 mt-1">
            Trung tâm chuyển hướng lưu lượng, xem trước tác động và thực thi điều phối theo đề xuất của AI hoặc can thiệp thủ công
          </p>
        </div>

        {/* Sub-Tab Selector: AI Đề Xuất vs Thủ Công */}
        <div className="flex bg-slate-900 border border-slate-800 rounded-xl p-1 text-xs">
          <button
            onClick={() => setSubTab('AI')}
            className={`px-4 py-2 rounded-lg font-bold flex items-center gap-2 transition ${
              subTab === 'AI'
                ? 'bg-indigo-600 text-white shadow-lg glow-indigo'
                : 'text-gray-400 hover:text-gray-200'
            }`}
          >
            <Bot className="w-4 h-4" />
            AI ĐỀ XUẤT (RECOMMENDATION)
          </button>
          <button
            onClick={() => setSubTab('MANUAL')}
            className={`px-4 py-2 rounded-lg font-bold flex items-center gap-2 transition ${
              subTab === 'MANUAL'
                ? 'bg-amber-600 text-white shadow-lg glow-amber'
                : 'text-gray-400 hover:text-gray-200'
            }`}
          >
            <Sliders className="w-4 h-4" />
            THỦ CÔNG (MANUAL OVERRIDE)
          </button>
        </div>
      </div>

      {/* TAB 1: AI ĐỀ XUẤT (AI RECOMMENDATION & APPROVAL) */}
      {subTab === 'AI' && (
        <div className="space-y-6">
          {/* Active AI Recommendation Card */}
          <div className="glass-panel p-6 rounded-xl border border-indigo-200 dark:border-indigo-500/30 bg-indigo-50/50 dark:bg-indigo-950/10 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-indigo-200 dark:border-indigo-500/20 pb-3">
              <div className="flex items-center gap-2">
                <Bot className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                  Đề Xuất Chuyển Hướng Lưu Lượng Từ AI Predictor
                </h3>
              </div>
              <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-900 border border-amber-300 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-500/30">
                CHỜ PHÊ DUYỆT (PENDING APPROVAL)
              </span>
            </div>

            <p className="text-xs text-slate-800 dark:text-slate-300 leading-relaxed font-medium">
              Mô hình AI phát hiện tuyến <code className="text-rose-700 dark:text-rose-400 font-bold">Primary WAN2 (S16)</code> dự kiến đạt 92% tải sau 10 phút. Đề xuất tự động chuyển một phần luồng lưu lượng sang tuyến <code className="text-amber-700 dark:text-amber-300 font-bold">Backup WAN3 (S17)</code> để giải tỏa nghẽn.
            </p>

            {/* Path Comparison Table */}
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-300 dark:border-slate-800 text-xs text-slate-900 dark:text-gray-400 uppercase tracking-wider bg-slate-100 dark:bg-slate-950/70">
                    <th className="py-2.5 px-4 font-bold">Thuộc tính</th>
                    <th className="py-2.5 px-4 font-bold">Tuyến Hiện Tại</th>
                    <th className="py-2.5 px-4 font-bold">Tuyến Đề Xuất (AI)</th>
                    <th className="py-2.5 px-4 text-right font-bold">Mức Độ Tác Động</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800/80 text-xs font-mono">
                  <tr className="hover:bg-slate-50 dark:hover:bg-slate-900/50">
                    <td className="py-2.5 px-4 font-bold text-slate-900 dark:text-gray-300 font-sans">Đường Đi (Path)</td>
                    <td className="py-2.5 px-4 text-blue-700 dark:text-blue-400 font-bold">WAN2 Path B (S12 &rarr; S16 &rarr; Core S7)</td>
                    <td className="py-2.5 px-4 text-amber-700 dark:text-amber-400 font-bold">Backup WAN3 (S12 &rarr; S17 &rarr; Core S7)</td>
                    <td className="py-2.5 px-4 text-right text-emerald-700 dark:text-emerald-400 font-sans font-bold">Giảm tải tuyến chính</td>
                  </tr>
                  <tr className="hover:bg-slate-50 dark:hover:bg-slate-900/50">
                    <td className="py-2.5 px-4 font-bold text-slate-900 dark:text-gray-300 font-sans">Link Cần Tránh</td>
                    <td className="py-2.5 px-4 text-rose-700 dark:text-rose-400 font-bold">Link S12 &rarr; S16 (92% Tải)</td>
                    <td className="py-2.5 px-4 text-emerald-700 dark:text-emerald-400 font-bold">Không có nghẽn</td>
                    <td className="py-2.5 px-4 text-right text-emerald-700 dark:text-emerald-400 font-sans font-bold">Tránh rơi gói</td>
                  </tr>
                  <tr className="hover:bg-slate-50 dark:hover:bg-slate-900/50">
                    <td className="py-2.5 px-4 font-bold text-slate-900 dark:text-gray-300 font-sans">Mức Tải Dự Kiến</td>
                    <td className="py-2.5 px-4 text-rose-700 dark:text-rose-400 font-bold">92% Capacity</td>
                    <td className="py-2.5 px-4 text-emerald-700 dark:text-emerald-400 font-bold">25% Capacity</td>
                    <td className="py-2.5 px-4 text-right text-emerald-700 dark:text-emerald-400 font-sans font-bold">Giảm 67% tải nghẽn</td>
                  </tr>
                  <tr className="hover:bg-slate-50 dark:hover:bg-slate-900/50">
                    <td className="py-2.5 px-4 font-bold text-slate-900 dark:text-gray-300 font-sans">Độ Trễ Dự Kiến</td>
                    <td className="py-2.5 px-4 text-slate-800 dark:text-slate-300 font-medium">10 ms</td>
                    <td className="py-2.5 px-4 text-slate-800 dark:text-slate-300 font-medium">30 ms (+20ms)</td>
                    <td className="py-2.5 px-4 text-right text-slate-600 dark:text-gray-400 font-sans">Tăng độ trễ nhẹ</td>
                  </tr>
                </tbody>
              </table>
            </div>

            {/* Action Buttons: Approve, Simulate, Rollback */}
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                onClick={handleApproveAiRecommendation}
                className="px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs flex items-center gap-2 shadow-lg glow-emerald transition"
              >
                <CheckCircle2 className="w-4 h-4" />
                PHÊ DUYỆT & THỰC THI (APPROVE & APPLY)
              </button>

              <button
                onClick={handleRollback}
                className="px-4 py-2.5 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-gray-200 font-bold text-xs border border-slate-300 dark:border-slate-700 flex items-center gap-2 transition"
              >
                <RefreshCw className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                KHÔI PHỤC (ROLLBACK TO PRIMARY)
              </button>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: THỦ CÔNG (MANUAL TRAFFIC ENGINEERING) */}
      {subTab === 'MANUAL' && (
        <div className="space-y-6">
          {/* Main Manual Configuration Panel */}
          <div className="glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 space-y-6 shadow-2xl">
            <div className="border-b border-slate-200 dark:border-gray-800 pb-3 flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <Sliders className="w-5 h-5 text-amber-500" />
                  Manual Traffic Engineering
                </h3>
                <p className="text-xs text-slate-600 dark:text-gray-400 mt-0.5 font-medium">
                  Bố cục cấu hình trang điều phối thủ công – Chọn luồng lưu lượng và tuyến đường mong muốn
                </p>
              </div>
              <span className="px-2.5 py-1 rounded-md text-[11px] font-mono font-bold bg-amber-100 text-amber-900 border border-amber-300 dark:bg-amber-500/10 dark:text-amber-300 dark:border-amber-500/30">
                SDN OpenFlow 1.3 Active
              </span>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Form Controls Column */}
              <div className="lg:col-span-7 space-y-5">
                {/* 1. Source Dropdown */}
                <div>
                  <label className="block text-xs font-bold text-slate-800 dark:text-gray-300 mb-1.5">
                    Source – Thiết bị nguồn
                  </label>
                  <select
                    value={manualSource}
                    onChange={(e) => setManualSource(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus:border-amber-500 transition font-mono font-semibold"
                  >
                    <option value="s12">R1 (s12 Edge SW A - Remote Site A)</option>
                    <option value="s14">R2 (s14 Edge SW B - Remote Site B)</option>
                    <option value="s1">ISP Edge (s1 Internet Gateway)</option>
                    <option value="s6">Office Access (s6 Main Office)</option>
                    <option value="h_a1">Emp A1 (10.0.5.10)</option>
                    <option value="ext_usr">Ext User (10.0.1.10)</option>
                  </select>
                </div>

                {/* 2. Destination Dropdown */}
                <div>
                  <label className="block text-xs font-bold text-slate-800 dark:text-gray-300 mb-1.5">
                    Destination – Thiết bị đích
                  </label>
                  <select
                    value={manualDest}
                    onChange={(e) => setManualDest(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus:border-amber-500 transition font-mono font-semibold"
                  >
                    <option value="s7">R5 (s7 Core SDN SW1 - Main Site)</option>
                    <option value="s8">s8 (Core SDN SW2 - Main Site)</option>
                    <option value="s9">s9 (DC SDN SW1 - Public Services)</option>
                    <option value="h_web1">Web Server 1 (10.0.4.11)</option>
                    <option value="h_app">App Server (10.0.4.13)</option>
                    <option value="h_db">DB Server (10.0.4.21)</option>
                  </select>
                </div>

                {/* 3. Traffic Flow Dropdown */}
                <div>
                  <label className="block text-xs font-bold text-slate-800 dark:text-gray-300 mb-1.5">
                    Traffic Flow – Luồng cần điều phối
                  </label>
                  <select
                    value={manualFlow}
                    onChange={(e) => setManualFlow(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus:border-amber-500 transition font-mono font-semibold"
                  >
                    <option value="web">Web traffic – TCP/443 (HTTPS)</option>
                    <option value="api">REST API traffic – TCP/8080</option>
                    <option value="db">Database traffic – TCP/5432</option>
                    <option value="iperf">iPerf Benchmark – TCP/5001</option>
                    <option value="icmp">ICMP Ping / Telemetry Flow</option>
                    <option value="all">All Unmatched Traffic (Wildcard IP)</option>
                  </select>
                </div>

                {/* 4. Path Selection Radio Options */}
                <div>
                  <label className="block text-xs font-bold text-slate-800 dark:text-gray-300 mb-2">
                    Đường đi muốn sử dụng
                  </label>
                  <div className="space-y-2.5">
                    <label
                      onClick={() => setManualPath('PATH_1')}
                      className={`flex items-center justify-between p-3.5 rounded-xl border cursor-pointer transition ${
                        manualPath === 'PATH_1'
                          ? 'bg-blue-50 border-blue-500 text-blue-900 dark:bg-blue-600/20 dark:border-blue-500 dark:text-blue-100 shadow-md'
                          : 'bg-white border-slate-300 text-slate-700 dark:bg-slate-900/80 dark:border-slate-800 dark:text-gray-400 hover:border-slate-400 dark:hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <input
                          type="radio"
                          name="pathOption"
                          checked={manualPath === 'PATH_1'}
                          onChange={() => setManualPath('PATH_1')}
                          className="w-4 h-4 text-blue-600 accent-blue-500"
                        />
                        <div>
                          <span className="text-xs font-bold font-mono text-slate-900 dark:text-slate-100">Tuyến 1 – R1 &rarr; R3 &rarr; R5</span>
                          <p className="text-[11px] text-slate-600 dark:text-gray-400 mt-0.5 font-medium">Primary WAN2 (s12 &rarr; s16 &rarr; s7)</p>
                        </div>
                      </div>
                      <span className="text-[10px] font-mono px-2 py-1 rounded font-bold bg-blue-100 text-blue-800 border border-blue-300 dark:bg-blue-500/20 dark:text-blue-300 dark:border-blue-500/30">
                        50 Mbps / 10ms
                      </span>
                    </label>

                    <label
                      onClick={() => setManualPath('PATH_2')}
                      className={`flex items-center justify-between p-3.5 rounded-xl border cursor-pointer transition ${
                        manualPath === 'PATH_2'
                          ? 'bg-amber-50 border-amber-500 text-amber-900 dark:bg-amber-600/20 dark:border-amber-500 dark:text-amber-100 shadow-md'
                          : 'bg-white border-slate-300 text-slate-700 dark:bg-slate-900/80 dark:border-slate-800 dark:text-gray-400 hover:border-slate-400 dark:hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <input
                          type="radio"
                          name="pathOption"
                          checked={manualPath === 'PATH_2'}
                          onChange={() => setManualPath('PATH_2')}
                          className="w-4 h-4 text-amber-600 accent-amber-500"
                        />
                        <div>
                          <span className="text-xs font-bold font-mono text-slate-900 dark:text-slate-100">Tuyến 2 – R1 &rarr; R2 &rarr; R4 &rarr; R5</span>
                          <p className="text-[11px] text-slate-600 dark:text-gray-400 mt-0.5 font-medium">Backup WAN3 (s12 &rarr; s17 &rarr; s7)</p>
                        </div>
                      </div>
                      <span className="text-[10px] font-mono px-2 py-1 rounded font-bold bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-500/30">
                        10 Mbps / 30ms
                      </span>
                    </label>
                  </div>
                </div>
              </div>

              {/* Impact Analysis & Constraints Column */}
              <div className="lg:col-span-5 space-y-5 flex flex-col justify-between">
                {/* Impact Analysis Preview Box */}
                <div className="p-4 rounded-xl bg-white dark:bg-slate-900/90 border border-slate-300 dark:border-gray-800 space-y-3 shadow-sm">
                  <h4 className="text-xs font-bold text-slate-900 dark:text-slate-200 flex items-center gap-2">
                    <Eye className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
                    Impact Analysis (Ước Lượng Tải Tác Động)
                  </h4>

                  <div className="space-y-2 text-xs font-mono">
                    <div className="flex justify-between items-center p-2 rounded bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800">
                      <span className="text-slate-700 dark:text-gray-400 font-medium font-sans">Primary WAN2 Load:</span>
                      <span className={manualPath === 'PATH_2' ? 'text-emerald-700 dark:text-emerald-400 font-extrabold' : 'text-rose-700 dark:text-rose-400 font-extrabold'}>
                        {manualPath === 'PATH_2'
                          ? `${Math.min(100, Math.round((bandwidth / primaryCapacity) * 100))}% → 0% (-${Math.min(100, Math.round((bandwidth / primaryCapacity) * 100))}%)`
                          : `${Math.min(100, Math.round((bandwidth / primaryCapacity) * 100))}% (Giữ nguyên)`}
                      </span>
                    </div>

                    <div className="flex justify-between items-center p-2 rounded bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800">
                      <span className="text-slate-700 dark:text-gray-400 font-medium font-sans">Backup WAN3 Load:</span>
                      <span className={manualPath === 'PATH_2' ? 'text-amber-700 dark:text-amber-400 font-extrabold' : 'text-slate-600 dark:text-gray-400 font-bold'}>
                        {manualPath === 'PATH_2'
                          ? `0% → ${Math.min(100, Math.round((bandwidth / backupCapacity) * 100))}% (+${Math.min(100, Math.round((bandwidth / backupCapacity) * 100))}%)`
                          : '0% (Dự phòng)'}
                      </span>
                    </div>

                    <div className="flex justify-between items-center p-2 rounded bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800">
                      <span className="text-slate-700 dark:text-gray-400 font-medium font-sans">Latency Expectation:</span>
                      <span className="text-slate-900 dark:text-slate-200 font-extrabold">
                        {manualPath === 'PATH_2' ? '30 ms (+20ms)' : '10 ms'}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Path Constraints Settings */}
                <div className="p-4 rounded-xl bg-white dark:bg-slate-900/90 border border-slate-300 dark:border-gray-800 space-y-3 shadow-sm">
                  <h4 className="text-xs font-bold text-slate-900 dark:text-slate-200 flex items-center gap-2">
                    <Shield className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
                    Path Constraints & QoS Rules
                  </h4>

                  <div className="space-y-2.5">
                    <div>
                      <label className="block text-[11px] text-slate-700 dark:text-gray-400 mb-1 font-medium">Max Latency Constraint</label>
                      <select
                        value={manualMaxLatency}
                        onChange={(e) => setManualMaxLatency(e.target.value)}
                        className="w-full px-3 py-1.5 rounded bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-800 text-xs text-slate-900 dark:text-gray-200 focus:outline-none font-medium"
                      >
                        <option value="15">Max Latency &le; 15 ms</option>
                        <option value="30">Max Latency &le; 30 ms</option>
                        <option value="unrestricted">Unrestricted (No Limit)</option>
                      </select>
                    </div>

                    <label className="flex items-center gap-2 text-xs text-slate-800 dark:text-gray-300 cursor-pointer pt-1 font-medium">
                      <input
                        type="checkbox"
                        checked={manualExcludeCongested}
                        onChange={(e) => setManualExcludeCongested(e.target.checked)}
                        className="rounded bg-white dark:bg-slate-950 border-slate-300 dark:border-slate-800 text-amber-600 accent-amber-500"
                      />
                      Loại trừ các link đang bị nghẽn (Exclude Congested Links)
                    </label>
                  </div>
                </div>

                {/* Info Verification Warning Box */}
                <div className="p-3.5 rounded-xl bg-blue-50 dark:bg-blue-950/20 border border-blue-200 dark:border-blue-500/30 text-xs text-blue-900 dark:text-blue-200 flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-bold">Kiểm tra trước khi áp dụng:</span>
                    <p className="text-[11px] text-blue-800 dark:text-blue-300/80 mt-0.5 leading-relaxed font-medium">
                      Cần xác minh tuyến tồn tại, các link còn đủ dung lượng, chính sách định tuyến và khả năng hỗ trợ của controller.
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Action Buttons: Apply & Cancel */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-slate-200 dark:border-gray-800">
              <span className="text-[11px] text-slate-700 dark:text-gray-400 font-mono font-medium">
                Status: {manualStatus === 'APPLYING' ? <span className="text-amber-600 dark:text-amber-400 animate-pulse font-bold">Verifying OpenFlow Route...</span> : manualStatus === 'SUCCESS' ? <span className="text-emerald-600 dark:text-emerald-400 font-bold">Policy Applied</span> : <span className="text-slate-600 dark:text-gray-400">Idle / Ready</span>}
              </span>

              <div className="flex items-center gap-3">
                <button
                  onClick={handleCancelManual}
                  className="px-4 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-900 hover:bg-slate-200 dark:hover:bg-slate-800 text-slate-800 dark:text-gray-300 font-bold text-xs border border-slate-300 dark:border-slate-700 transition"
                >
                  Hủy bỏ (Cancel)
                </button>

                <button
                  onClick={handleApplyManualPolicy}
                  disabled={manualStatus === 'APPLYING'}
                  className="px-6 py-2.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs flex items-center gap-2 shadow-lg glow-amber transition"
                >
                  <Play className="w-4 h-4" />
                  Áp dụng cấu hình OpenFlow (Apply Policy)
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Flow Execution Output Console */}
      <div className="glass-panel p-6 rounded-xl border border-gray-800">
        <h3 className="text-sm font-bold text-slate-200 mb-3 flex items-center gap-2">
          <Cpu className="w-4 h-4 text-emerald-400" />
          Trạng Thái Thực Thi & Bản Tin Ryu OpenFlow Output
        </h3>

        <div className="p-4 rounded-xl bg-slate-950 font-mono text-xs text-slate-300 border border-slate-800 space-y-1.5">
          <div className="text-emerald-400 font-bold">[SDN_ORCHESTRATOR] Active Path: {activePathId || activePath} ({routingState || (activePath === 'BACKUP' ? 'STEERED' : 'DEFAULT')}) | Policy: {activePolicy}</div>
          <div className="text-cyan-300">OpenFlow 1.3 Command: OFPT_FLOW_MOD (Multi-Flow Table 0/10, Dynamic Steered: {routingState === 'STEERED' || activePath === 'BACKUP' ? 'Yes' : 'No'})</div>
          {lastActionMsg && <div className="text-amber-300 pt-1 border-t border-slate-800 font-sans">{lastActionMsg}</div>}
        </div>
      </div>
    </div>
  );
};
