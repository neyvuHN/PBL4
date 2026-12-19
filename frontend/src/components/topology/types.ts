import { TopologyData, TopologyNode } from '@/types/network';

export interface TopologyCanvasProps {
  activePathId?: string | null;
  routingState?: string | null;
  isSpikeActive?: boolean;
  topology: TopologyData | null;
  topologyError?: string | null;
  thresholdRatio?: number | null;
}

export interface PositionedNode extends TopologyNode {
  x: number; // 0..1 relative canvas width
  y: number; // 0..1 relative canvas height
}

export interface RenderedZone {
  id: string;
  name: string;
  rect: [number, number, number, number]; // [xMin, yMin, width, height] in 0..1
  color: string;
  stroke: string;
  titleColor: string;
}

export interface Particle {
  progress: number;
  speed: number;
  size: number;
  flowIndex: number;
}

export interface HoverInfo {
  node: PositionedNode;
  screenX: number;
  screenY: number;
}

export interface NodePosition {
  x: number;
  y: number;
}
