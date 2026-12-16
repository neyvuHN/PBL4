import { RoutingPath, ActivePolicy, PolicyMode } from '@/lib/simulator';
import {
  TopologyData,
  TopologyNode,
  TopologyLink,
  TopologyZone,
  ActiveFlowPath,
} from '@/lib/defaultTopology';

export interface TopologyCanvasProps {
  activePath: RoutingPath;
  activePolicy: ActivePolicy;
  primaryLoad: number;
  backupLoad: number;
  bandwidth: number;
  predictedBandwidth?: number;
  isSpikeActive?: boolean;
  mode?: PolicyMode;
  topology?: TopologyData | null;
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
