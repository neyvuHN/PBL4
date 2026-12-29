'use client';

import React, { memo } from 'react';
import { Handle, Node, NodeProps, Position } from '@xyflow/react';
import { TopologyNode } from '@/types/network';
import { resolveDeviceIcon } from './deviceIcons';

export interface DeviceNodeData extends Record<string, unknown> {
  node: TopologyNode;
  onHoverNode?: (node: TopologyNode | null) => void;
}

export type DeviceFlowNode = Node<DeviceNodeData, 'device'>;

function resolveNodeCardTone(node: TopologyNode) {
  if (node.status === 'offline') {
    return {
      borderClass: 'border-red-500 shadow-node-offline',
      dotClass: 'bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.85)]',
      iconClass: 'text-red-400',
      badgeText: 'Offline',
    };
  }

  if (node.is_unconfigured || node.status === 'unconfigured') {
    return {
      borderClass: 'border-dashed border-amber-500 shadow-node-unconfigured',
      dotClass: 'bg-amber-400 shadow-[0_0_8px_rgba(245,158,11,0.85)]',
      iconClass: 'text-amber-400',
      badgeText: 'Unconfigured',
    };
  }

  return {
    borderClass: 'border-emerald-500 shadow-node-online',
    dotClass: 'bg-emerald-400 shadow-[0_0_8px_rgba(16,185,129,0.85)]',
    iconClass: 'text-emerald-400',
    badgeText: 'Online',
  };
}

function DeviceNodeComponent({ data, selected }: NodeProps<DeviceFlowNode>) {
  const { node, onHoverNode } = data;
  const descriptor = resolveDeviceIcon(node.type);
  const Icon = descriptor.icon;
  const tone = resolveNodeCardTone(node);

  return (
    <div
      className="flex flex-col items-center select-none group"
      onMouseEnter={() => onHoverNode?.(node)}
      onMouseLeave={() => onHoverNode?.(null)}
      data-testid={`device-node-${node.id}`}
    >
      <div
        className={[
          'relative w-[72px] h-[72px] rounded-2xl border-2 bg-noc-node flex items-center justify-center transition-all duration-150 cursor-grab active:cursor-grabbing',
          tone.borderClass,
          selected ? 'ring-2 ring-noc-accent ring-offset-2 ring-offset-noc-canvas scale-[1.03]' : 'group-hover:scale-[1.02]',
        ].join(' ')}
      >
        {/* Bidirectional left/right side handles so right-to-left & left-to-right edges attach cleanly */}
        <Handle
          id="in-left"
          type="target"
          position={Position.Left}
          style={{ top: 36 }}
          className="!w-2 !h-2 !opacity-0 !pointer-events-none"
        />
        <Handle
          id="in-right"
          type="target"
          position={Position.Right}
          style={{ top: 36 }}
          className="!w-2 !h-2 !opacity-0 !pointer-events-none"
        />
        <Handle
          id="out-left"
          type="source"
          position={Position.Left}
          style={{ top: 36 }}
          className="!w-2 !h-2 !opacity-0 !pointer-events-none"
        />
        <Handle
          id="out-right"
          type="source"
          position={Position.Right}
          style={{ top: 36 }}
          className="!w-2 !h-2 !opacity-0 !pointer-events-none"
        />

        {/* Upper-right operational status indicator dot */}
        <span
          aria-label={`Status: ${tone.badgeText}`}
          className={`absolute -top-1.5 -right-1.5 w-3.5 h-3.5 rounded-full border-2 border-noc-canvas ${tone.dotClass}`}
        />

        {/* Centered device-type icon (Option A / Principle II) */}
        <Icon className={`w-7 h-7 ${tone.iconClass}`} strokeWidth={1.9} />
      </div>

      {/* Device label strictly outside/below the rounded box */}
      <div className="mt-2 flex flex-col items-center text-center max-w-[140px]">
        <span className="text-xs font-semibold text-noc-text leading-tight truncate max-w-full">
          {node.label}
        </span>
        {node.load_percent !== null && node.load_percent !== undefined ? (
          <span className="mt-0.5 text-[10px] font-mono text-noc-muted leading-none">
            Peak: {node.load_percent.toFixed(0)}%
          </span>
        ) : node.sublabel ? (
          <span className="mt-0.5 text-[10px] text-noc-muted leading-none truncate max-w-full">
            {node.sublabel}
          </span>
        ) : null}
      </div>
    </div>
  );
}

export const DeviceNode = memo(DeviceNodeComponent);
