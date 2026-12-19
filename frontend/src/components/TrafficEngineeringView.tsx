'use client';

import React, { useState, useEffect } from 'react';
import { Sliders, Bot, ArrowRightLeft, RefreshCw, AlertTriangle, Network, Zap } from 'lucide-react';
import { PolicyMode, PathInfo, TopFlowInfo } from '@/types/network';

interface TrafficEngineeringViewProps {
  mode: PolicyMode | string | null;
  routingState: string | null;
  activePathId: string | null;
  availablePaths: PathInfo[];
  topFlows: TopFlowInfo[];
  bandwidth: number | null;
  capacity: number | null;
  onSetMode: (mode: PolicyMode) => Promise<void>;
  onExecuteReroute: (targetPathId: string, matchFields?: Record<string, unknown>) => Promise<void>;
  onExecuteRestore: () => Promise<void>;
  controlError: string | null;
}

export const TrafficEngineeringView: React.FC<TrafficEngineeringViewProps> = ({
  mode,
  routingState,
  activePathId,
  availablePaths,
  topFlows,
  bandwidth,
  capacity,
  onSetMode,
  onExecuteReroute,
  onExecuteRestore,
  controlError,
}) => {
  const [selectedPathId, setSelectedPathId] = useState<string>(activePathId || '');
  const [selectedFlowId, setSelectedFlowId] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!selectedPathId && availablePaths.length > 0) {
      setSelectedPathId(availablePaths[0].path_id);
    }
  }, [availablePaths, selectedPathId]);

  useEffect(() => {
    if (!selectedFlowId && topFlows.length > 0) {
      setSelectedFlowId(topFlows[0].flow_id);
    }
  }, [topFlows, selectedFlowId]);

  const buildMatchFromFlow = (flow: TopFlowInfo | undefined): Record<string, unknown> | undefined => {
    if (!flow) return undefined;
    const match: Record<string, unknown> = {
      eth_type: 0x0800,
      ipv4_src: flow.src_ip,
      ipv4_dst: flow.dst_ip,
    };
    const proto = flow.protocol.toUpperCase();
    if (proto === 'TCP') {
      match.ip_proto = 6;
      if (flow.dst_port != null && Number(flow.dst_port) > 0) {
        match.tcp_dst = Number(flow.dst_port);
      }
    } else if (proto === 'UDP') {
      match.ip_proto = 17;
      if (flow.dst_port != null && Number(flow.dst_port) > 0) {
        match.udp_dst = Number(flow.dst_port);
      }
    }
    return match;
  };

  const handleReroute = async () => {
    if (!selectedPathId) return;
    setIsSubmitting(true);
    try {
      const flowObj = topFlows.find(f => f.flow_id === selectedFlowId);
      await onExecuteReroute(selectedPathId, buildMatchFromFlow(flowObj));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRestore = async () => {
    setIsSubmitting(true);
    try {
      await onExecuteRestore();
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Sliders className="w-5 h-5 text-amber-500" />
            Traffic Engineering &amp; Dynamic Path Steering
          </h2>
          <p className="text-xs text-slate-600 dark:text-gray-400 mt-1">
            Điều phối lưu lượng trực tiếp qua FastAPI &amp; OpenFlow 1.3 dựa trên các tuyến khám phá động từ Topology Metadata
          </p>
        </div>

        <div className="flex bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-800 rounded-xl p-1 text-xs">
          <button
            onClick={() => onSetMode('MANUAL')}
            className={`px-4 py-2 rounded-lg font-bold flex items-center gap-2 transition ${
              mode === 'MANUAL'
                ? 'bg-amber-600 text-white shadow-lg'
                : 'text-slate-600 dark:text-gray-400 hover:text-slate-900 dark:hover:text-gray-200'
            }`}
          >
            <Sliders className="w-4 h-4" />
            MANUAL
          </button>
          <button
            onClick={() => onSetMode('AUTO_AI')}
            className={`px-4 py-2 rounded-lg font-bold flex items-center gap-2 transition ${
              mode === 'AUTO_AI'
                ? 'bg-indigo-600 text-white shadow-lg'
                : 'text-slate-600 dark:text-gray-400 hover:text-slate-900 dark:hover:text-gray-200'
            }`}
          >
            <Bot className="w-4 h-4" />
            AUTO AI
          </button>
        </div>
      </div>

      {controlError && (
        <div className="p-3.5 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-300 dark:border-rose-700 text-rose-900 dark:text-rose-200 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0" />
          <span>{controlError}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 space-y-4">
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2 border-b border-slate-200 dark:border-gray-800 pb-3">
            <ArrowRightLeft className="w-4 h-4 text-blue-500" />
            Các Tuyến Đường Khả Dụng (Discovered Paths)
          </h3>

          {availablePaths.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500 dark:text-gray-400">
              Chưa nhận được danh sách tuyến khả dụng từ Backend (`available_paths` rỗng).
            </div>
          ) : (
            <div className="space-y-2.5">
              {availablePaths.map(p => {
                const isActive = String(activePathId) === String(p.path_id);
                const isSelected = String(selectedPathId) === String(p.path_id);
                return (
                  <button
                    key={p.path_id}
                    type="button"
                    onClick={() => setSelectedPathId(p.path_id)}
                    className={`w-full text-left p-3.5 rounded-xl border transition flex items-center justify-between ${
                      isSelected
                        ? 'bg-blue-50 dark:bg-blue-600/20 border-blue-500 text-slate-900 dark:text-white'
                        : 'bg-white dark:bg-slate-900/60 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-gray-300 hover:border-slate-400'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className="p-2 rounded-lg bg-slate-100 dark:bg-slate-800">
                        {isActive ? <Zap className="w-4 h-4 text-amber-500" /> : <Network className="w-4 h-4 text-blue-500" />}
                      </div>
                      <div>
                        <div className="text-xs font-bold">{p.label}</div>
                        <div className="text-[11px] text-slate-500 dark:text-gray-400">
                          ID: {p.path_id} • {p.capacity_mbps} Mbps • {p.base_delay_ms} ms • OSPF Cost {p.ospf_cost}
                        </div>
                      </div>
                    </div>
                    {isActive && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-500/30">
                        ACTIVE ({routingState || 'DEFAULT'})
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          )}

          <div className="flex flex-wrap gap-3 pt-2">
            <button
              onClick={handleReroute}
              disabled={isSubmitting || !selectedPathId}
              className="px-5 py-2.5 rounded-lg bg-amber-600 hover:bg-amber-500 disabled:opacity-40 disabled:cursor-not-allowed text-white font-bold text-xs flex items-center gap-2 transition"
            >
              <ArrowRightLeft className="w-4 h-4" />
              REROUTE FLOW
            </button>
            <button
              onClick={handleRestore}
              disabled={isSubmitting}
              className="px-5 py-2.5 rounded-lg bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 disabled:opacity-40 text-slate-900 dark:text-gray-200 font-bold text-xs flex items-center gap-2 transition"
            >
              <RefreshCw className="w-4 h-4 text-blue-500" />
              RESTORE DEFAULT ROUTE
            </button>
          </div>
        </div>

        <div className="lg:col-span-5 glass-panel p-6 rounded-xl border border-slate-200 dark:border-gray-800 space-y-4">
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 border-b border-slate-200 dark:border-gray-800 pb-3">
            Active Heavy Flows (5-Tuple Match Selection)
          </h3>

          <div className="text-xs text-slate-600 dark:text-gray-400">
            Băng thông hiện tại:{' '}
            <strong className="text-slate-900 dark:text-slate-200">
              {bandwidth !== null ? `${bandwidth.toFixed(1)} Mbps` : 'N/A'}
            </strong>
            {capacity !== null ? ` / ${capacity} Mbps` : ''}
          </div>

          {topFlows.length === 0 ? (
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs text-slate-500 dark:text-gray-400">
              Mạng đang IDLE (không có luồng hoạt động trong `top_flows`). Lệnh `REROUTE` không có `match_fields` sẽ bị Backend từ chối (HTTP 400).
            </div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {topFlows.map(flow => (
                <label
                  key={flow.flow_id}
                  className={`flex items-center justify-between p-3 rounded-lg border text-xs font-mono cursor-pointer ${
                    selectedFlowId === flow.flow_id
                      ? 'border-blue-500 bg-blue-50 dark:bg-blue-950/30'
                      : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/50'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <input
                      type="radio"
                      name="selectedFlow"
                      checked={selectedFlowId === flow.flow_id}
                      onChange={() => setSelectedFlowId(flow.flow_id)}
                    />
                    <div>
                      <div className="font-bold text-slate-900 dark:text-slate-200">
                        {flow.src_ip} &rarr; {flow.dst_ip}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        {flow.protocol}{flow.dst_port ? `/${flow.dst_port}` : ''} • {flow.switch_name}
                      </div>
                    </div>
                  </div>
                  <span className="font-bold text-amber-600 dark:text-amber-400">
                    {flow.bandwidth_mbps.toFixed(1)} Mbps
                  </span>
                </label>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
