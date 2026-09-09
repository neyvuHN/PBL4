'use client';

import React from 'react';
import { Activity, ShieldCheck, Zap, Cpu } from 'lucide-react';
import { PolicyMode, ActivePolicy } from '@/lib/simulator';

interface HeaderProps {
  mode: PolicyMode;
  activePolicy: ActivePolicy;
  isSpikeActive: boolean;
}

export const Header: React.FC<HeaderProps> = ({ mode, activePolicy, isSpikeActive }) => {
  return (
    <header className="w-full glass-panel border-b border-gray-800 px-6 py-4 mb-6 flex flex-col md:flex-row items-center justify-between gap-4 rounded-xl">
      <div className="flex items-center gap-3">
        <div className="p-2.5 rounded-lg bg-blue-600/20 border border-blue-500/30 text-blue-400">
          <Activity className="w-6 h-6 animate-pulse" />
        </div>
        <div>
          <h1 className="text-xl font-bold bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent">
            PBL4: AI-Driven Network Monitoring & Auto-Orchestrator
          </h1>
          <p className="text-xs text-gray-400">
            Hệ thống giám sát lưu lượng và tự động điều phối tài nguyên mạng dựa trên dự đoán bằng AI
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {/* Traffic Status Indicator */}
        <div className={`px-3 py-1.5 rounded-full text-xs font-semibold flex items-center gap-2 border ${
          isSpikeActive 
            ? 'bg-rose-500/10 border-rose-500/30 text-rose-400 animate-pulse' 
            : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
        }`}>
          <span className={`w-2 h-2 rounded-full ${isSpikeActive ? 'bg-rose-500' : 'bg-emerald-500'}`} />
          {isSpikeActive ? 'TRAFFIC SURGE DETECTED' : 'SYSTEM HEALTHY'}
        </div>

        {/* Operating Mode */}
        <div className="px-3 py-1.5 rounded-full text-xs font-semibold bg-indigo-500/10 border border-indigo-500/30 text-indigo-300 flex items-center gap-2">
          <Cpu className="w-3.5 h-3.5" />
          {mode === 'AUTO_AI' ? 'MODE: AUTO AI' : 'MODE: MANUAL'}
        </div>

        {/* Active Policy */}
        <div className={`px-3 py-1.5 rounded-full text-xs font-semibold border flex items-center gap-2 ${
          activePolicy === 'REROUTE' 
            ? 'bg-amber-500/10 border-amber-500/30 text-amber-400' 
            : activePolicy === 'QOS_SCALE'
            ? 'bg-purple-500/10 border-purple-500/30 text-purple-400'
            : 'bg-gray-800 border-gray-700 text-gray-300'
        }`}>
          {activePolicy === 'REROUTE' && <Zap className="w-3.5 h-3.5" />}
          {activePolicy === 'NORMAL' && <ShieldCheck className="w-3.5 h-3.5" />}
          POLICY: {activePolicy}
        </div>
      </div>
    </header>
  );
};
