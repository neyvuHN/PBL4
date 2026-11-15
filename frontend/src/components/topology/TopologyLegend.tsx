import React from 'react';

export const TopologyLegend: React.FC = () => {
  return (
    <div className="absolute bottom-2 left-2 bg-white/95 dark:bg-slate-900/90 backdrop-blur border border-slate-300 dark:border-slate-800 px-3 py-1.5 rounded-lg text-[10px] flex items-center gap-3 text-slate-700 dark:text-gray-300 font-medium shadow-sm select-none max-w-full overflow-x-auto">
      <div className="text-[9px] font-bold uppercase tracking-wider text-slate-400 dark:text-slate-500 mr-0.5">
        Link State:
      </div>
      <div className="flex items-center gap-1.5" title="UP • negligible measured traffic">
        <span className="w-4 h-0.5 bg-slate-400 dark:bg-slate-500 inline-block rounded" />
        <span>Idle</span>
      </div>
      <div className="flex items-center gap-1.5" title="Active SDN Route • Ready for transmission">
        <span className="w-4 h-0.5 bg-sky-400 dark:bg-sky-400 inline-block rounded shadow-[0_0_4px_#38bdf8]" />
        <span>Route Ready</span>
      </div>
      <div className="flex items-center gap-1.5" title="UP • utilization below warning (< 70%)">
        <span className="w-4 h-0.5 bg-blue-500 inline-block rounded shadow-[0_0_4px_#3b82f6]" />
        <span>Normal</span>
      </div>
      <div className="flex items-center gap-1.5" title="UP • warning threshold exceeded (70% - 85%)">
        <span className="w-4 h-0.5 bg-amber-500 inline-block rounded shadow-[0_0_4px_#f59e0b]" />
        <span>High Load</span>
      </div>
      <div className="flex items-center gap-1.5" title="UP • critical threshold exceeded (≥ 85%)">
        <span className="w-4 h-0.5 bg-rose-500 inline-block rounded shadow-[0_0_4px_#ef4444]" />
        <span>Critical</span>
      </div>
      <div className="flex items-center gap-1.5" title="Confirmed physical/logical link failure">
        <span className="w-4 h-0.5 border-b-2 border-dashed border-rose-500 inline-block" />
        <span>Down</span>
      </div>
      <div className="flex items-center gap-1.5" title="No valid fresh telemetry">
        <span className="w-4 h-0.5 border-b-2 border-dotted border-slate-400 inline-block" />
        <span>Stale</span>
      </div>
      <div className="flex items-center gap-1.5" title="Chưa cấu hình metadata (Áp dụng Profile Fallback mặc định)">
        <span className="w-4 h-0.5 border-b-2 border-dashed border-amber-500 inline-block" />
        <span>Fallback</span>
      </div>
      <div className="flex items-center gap-1.5" title="AI Predicted congestion risk">
        <span className="w-4 h-1 flex flex-col justify-between">
          <span className="w-full h-0.5 border-b border-dashed border-amber-400" />
          <span className="w-full h-0.5 bg-blue-500" />
        </span>
        <span>Predicted Risk</span>
      </div>
    </div>
  );
};
