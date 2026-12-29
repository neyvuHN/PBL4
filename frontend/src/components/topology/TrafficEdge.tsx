'use client';

import React, { memo } from 'react';
import { BaseEdge, Edge, EdgeLabelRenderer, EdgeProps, Position, getBezierPath } from '@xyflow/react';
import { TopologyLink } from '@/types/network';

export type FlowAnimationDirection = 'forward' | 'reverse' | 'both' | 'none';

export interface TrafficEdgeData extends Record<string, unknown> {
  link: TopologyLink;
  curveOffsetPx: number;
  pairCount: number;
  highlightColor: string | null;
  isFlowActive: boolean;
  flowDirection: FlowAnimationDirection;
  onSelectLink?: (link: TopologyLink) => void;
  onHoverLink?: (link: TopologyLink | null) => void;
}

export type TrafficFlowEdge = Edge<TrafficEdgeData, 'traffic'>;

function resolveEdgeGeometry(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
  sourcePosition: Position,
  targetPosition: Position,
  offsetPx: number
): { path: string; labelX: number; labelY: number } {
  if (offsetPx === 0) {
    const [bezierPath, labelX, labelY] = getBezierPath({
      sourceX: sx,
      sourceY: sy,
      sourcePosition,
      targetX: tx,
      targetY: ty,
      targetPosition,
      curvature: 0.25,
    });
    return { path: bezierPath, labelX, labelY };
  }

  const mx = (sx + tx) / 2;
  const my = (sy + ty) / 2;
  const dx = tx - sx;
  const dy = ty - sy;
  const len = Math.hypot(dx, dy) || 1;
  const nx = -dy / len;
  const ny = dx / len;
  const cx = mx + nx * offsetPx;
  const cy = my + ny * offsetPx;

  const labelX = 0.25 * sx + 0.5 * cx + 0.25 * tx;
  const labelY = 0.25 * sy + 0.5 * cy + 0.25 * ty;

  return {
    path: `M ${sx},${sy} Q ${cx},${cy} ${tx},${ty}`,
    labelX,
    labelY,
  };
}

function TrafficEdgeComponent({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
  selected,
}: EdgeProps<TrafficFlowEdge>) {
  if (!data) {
    return null;
  }

  const {
    link,
    curveOffsetPx,
    highlightColor,
    isFlowActive,
    flowDirection,
    onSelectLink,
    onHoverLink,
  } = data;

  const { path, labelX, labelY } = resolveEdgeGeometry(
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    curveOffsetPx
  );

  const isDown = link.discovery_status === 'DOWN';
  const isUnconfigured = link.is_unconfigured || link.discovery_status === 'FALLBACK_DEFAULT';
  const isCongested = Boolean(link.is_congested);
  const hasTraffic = link.current_traffic_mbps > 0;
  const shouldAnimate = !isDown && (hasTraffic || isFlowActive);

  let strokeColor = 'var(--noc-edge-idle)';
  let strokeWidth = 1.6;
  let strokeDasharray: string | undefined;

  if (isDown) {
    strokeColor = 'var(--noc-offline)';
    strokeWidth = 2.5;
    strokeDasharray = '6 5';
  } else if (isUnconfigured) {
    strokeColor = 'var(--noc-warn)';
    strokeWidth = 2.2;
    strokeDasharray = '5 4';
  } else if (isCongested) {
    strokeColor = 'var(--noc-offline)';
    strokeWidth = 3.5;
  } else if (shouldAnimate && highlightColor) {
    strokeColor = highlightColor;
    strokeWidth = 2.8;
  } else if (hasTraffic) {
    strokeColor = 'var(--noc-accent)';
    strokeWidth = 2.5;
  }

  if (selected) {
    strokeWidth += 1;
  }

  const animDuration = isCongested ? '1.1s' : hasTraffic ? '1.6s' : '2.1s';
  const particleColor = isCongested ? 'var(--noc-offline)' : highlightColor ?? 'var(--noc-accent)';
  const showLabel = isDown || isCongested || hasTraffic || selected;

  return (
    <>
      <path
        d={path}
        fill="none"
        stroke="transparent"
        strokeWidth={16}
        className="cursor-pointer"
        onClick={(ev) => {
          ev.stopPropagation();
          onSelectLink?.(link);
        }}
        onMouseEnter={() => onHoverLink?.(link)}
        onMouseLeave={() => onHoverLink?.(null)}
      />

      <BaseEdge
        id={id}
        path={path}
        style={{
          stroke: strokeColor,
          strokeWidth,
          strokeDasharray,
          opacity:
            shouldAnimate || isDown || isCongested || isUnconfigured || selected
              ? 1
              : 'var(--noc-edge-idle-opacity)',
          filter: isCongested ? 'drop-shadow(0 0 6px rgba(239, 68, 68, 0.65))' : undefined,
          transition: 'stroke 0.2s ease, stroke-width 0.2s ease, opacity 0.2s ease',
        }}
      />

      {/* Directional packet flow particles active strictly while real traffic is flowing */}
      {shouldAnimate && (
        <g pointerEvents="none">
          {(flowDirection === 'forward' || flowDirection === 'both') && (
            <circle r={3.6} fill={particleColor}>
              <animateMotion dur={animDuration} repeatCount="indefinite" path={path} />
            </circle>
          )}
          {flowDirection === 'forward' && (
            <circle r={3.1} fill={particleColor} opacity={0.8}>
              <animateMotion
                dur={animDuration}
                begin={`${parseFloat(animDuration) / 2}s`}
                repeatCount="indefinite"
                path={path}
              />
            </circle>
          )}
          {(flowDirection === 'reverse' || flowDirection === 'both') && (
            <circle r={3.6} fill={particleColor}>
              <animateMotion
                dur={animDuration}
                repeatCount="indefinite"
                path={path}
                keyPoints="1;0"
                keyTimes="0;1"
                calcMode="linear"
              />
            </circle>
          )}
          {flowDirection === 'reverse' && (
            <circle r={3.1} fill={particleColor} opacity={0.8}>
              <animateMotion
                dur={animDuration}
                begin={`${parseFloat(animDuration) / 2}s`}
                repeatCount="indefinite"
                path={path}
                keyPoints="1;0"
                keyTimes="0;1"
                calcMode="linear"
              />
            </circle>
          )}
        </g>
      )}

      {showLabel && (
        <EdgeLabelRenderer>
          <div
            style={{
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
            }}
            className="nodrag nopan pointer-events-auto absolute"
            onClick={(ev) => {
              ev.stopPropagation();
              onSelectLink?.(link);
            }}
            onMouseEnter={() => onHoverLink?.(link)}
            onMouseLeave={() => onHoverLink?.(null)}
          >
            <div
              className={[
                'px-1.5 py-0.5 rounded text-[10px] font-mono border backdrop-blur-sm cursor-pointer whitespace-nowrap shadow-sm',
                isDown
                  ? 'bg-red-950/90 border-red-500/70 text-red-200'
                  : isCongested
                    ? 'bg-red-950/90 border-red-500 text-red-100 font-semibold'
                    : 'bg-noc-panel/90 border-noc-borderStrong text-noc-secondary',
              ].join(' ')}
            >
              {isDown
                ? `DOWN · ${link.capacity}`
                : `${link.current_traffic_mbps.toFixed(1)}M / ${link.capacity}`}
            </div>
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}

export const TrafficEdge = memo(TrafficEdgeComponent);
