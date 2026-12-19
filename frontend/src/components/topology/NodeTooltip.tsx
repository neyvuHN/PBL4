import React from 'react';
import { HoverInfo } from './types';

interface NodeTooltipProps {
  hoveredNode: HoverInfo;
  containerWidth: number;
}

export const NodeTooltip: React.FC<NodeTooltipProps> = ({ hoveredNode, containerWidth }) => {
  const { node, screenX, screenY } = hoveredNode;

  return (
    <div
      className="absolute z-20 pointer-events-none bg-white/95 dark:bg-slate-900/95 text-slate-900 dark:text-slate-100 p-3 rounded-lg border border-slate-300 dark:border-slate-700 shadow-2xl backdrop-blur-md text-xs min-w-[220px]"
      style={{
        left: Math.min(screenX + 15, containerWidth - 240),
        top: Math.max(screenY - 90, 10),
      }}
    >
      <div className="flex items-center justify-between font-bold border-b border-slate-200 dark:border-slate-700 pb-1 mb-1.5 text-blue-600 dark:text-blue-400">
        <span className="flex items-center gap-1.5">
          {node.is_unconfigured && <span>⚠️</span>}
          {node.label}
        </span>
        <span className="text-[10px] text-slate-500 dark:text-gray-400 uppercase">
          {node.type}
        </span>
      </div>
      <div className="space-y-1 text-[11px] text-slate-700 dark:text-gray-300">
        {node.sublabel && (
          <div>
            <span className="text-slate-500 dark:text-gray-400">Role:</span>{' '}
            <span className="font-medium text-slate-800 dark:text-slate-200">
              {node.sublabel}
            </span>
          </div>
        )}
        {node.ip && (
          <div>
            <span className="text-slate-500 dark:text-gray-400">IP Address:</span>{' '}
            <code className="text-emerald-700 dark:text-emerald-400 font-bold">
              {node.ip}
            </code>
          </div>
        )}
        {node.mac && (
          <div>
            <span className="text-slate-500 dark:text-gray-400">MAC:</span>{' '}
            <code className="text-slate-800 dark:text-slate-200">
              {node.mac}
            </code>
          </div>
        )}
        {node.dpid && (
          <div>
            <span className="text-slate-500 dark:text-gray-400">OpenFlow DPID:</span>{' '}
            <code className="text-cyan-700 dark:text-cyan-300 font-bold">
              {node.dpid}
            </code>
          </div>
        )}
        <div>
          <span className="text-slate-500 dark:text-gray-400">Subnet / Zone:</span>{' '}
          <span className="text-amber-700 dark:text-amber-300 font-bold">
            {node.zone}
          </span>
        </div>
        <div>
          <span className="text-slate-500 dark:text-gray-400">Load Utilization:</span>{' '}
          <span className="font-mono font-bold text-blue-600 dark:text-blue-400">
            {node.load_percent != null ? `${node.load_percent}%` : 'N/A'}
          </span>
        </div>
        {node.is_unconfigured && (
          <div className="pt-1 mt-1 border-t border-amber-200 dark:border-amber-800 text-[10px] text-amber-600 dark:text-amber-400 font-bold">
            ⚠️ {node.warning_message || 'Chưa khai báo trong topology_metadata.json'}
          </div>
        )}
      </div>
    </div>
  );
};
