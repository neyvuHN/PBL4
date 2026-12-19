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
      <div className="flex items-center gap-1.5" title="Active traffic on default path">
        <span className="w-4 h-0.5 bg-blue-500 inline-block rounded shadow-[0_0_4px_#3b82f6]" />
        <span>Default Flow</span>
      </div>
      <div className="flex items-center gap-1.5" title="Active steered path">
        <span className="w-4 h-0.5 bg-orange-500 inline-block rounded shadow-[0_0_4px_#f97316]" />
        <span>Steered Flow</span>
      </div>
      <div className="flex items-center gap-1.5" title="Congested link">
        <span className="w-4 h-0.5 bg-rose-500 inline-block rounded shadow-[0_0_4px_#ef4444]" />
        <span>Congested</span>
      </div>
      <div className="flex items-center gap-1.5" title="Confirmed physical/logical link failure">
        <span className="w-4 h-0.5 border-b-2 border-dashed border-rose-500 inline-block" />
        <span>Down</span>
      </div>
      <div className="flex items-center gap-1.5" title="Stale telemetry">
        <span className="w-4 h-0.5 border-b-2 border-dotted border-slate-400 inline-block" />
        <span>Stale</span>
      </div>
      <div className="flex items-center gap-1.5" title="Unconfigured metadata">
        <span className="w-4 h-0.5 border-b-2 border-dashed border-amber-500 inline-block" />
        <span>Unconfigured</span>
      </div>
    </div>
  );
};
