/**
 * Pure TypeScript interfaces matching Backend FastAPI Pydantic schemas (backend_ai/schemas.py).
 * Zero hardcoded defaults, zero mock data, zero fallback constants (Principle VIII & X).
 */

export interface PathInfo {
  path_id: string;
  label: string;
  sublabel?: string;
  capacity_mbps: number;
  base_delay_ms: number;
  ospf_cost: number;
}

export interface TopFlowInfo {
  flow_id: string;
  dpid: string;
  switch_name: string;
  src_ip: string;
  dst_ip: string;
  protocol: string;
  dst_port?: number | string | null;
  in_port?: number | string | null;
  bandwidth_mbps: number;
  packet_rate_pps: number;
  byte_count: number;
  packet_count: number;
  duration_sec: number;
  priority: number;
  actions: string[];
}

export interface NetworkStatusPayload {
  status: string;
  is_controller_connected: boolean;
  active_switches: number;
  has_ai_checkpoint: boolean;
  current_bandwidth: number;
  predicted_bandwidth: number;
  latency_ms: number | null;
  packet_loss: number | null;
  active_path_id: string | null;
  routing_state: 'DEFAULT' | 'STEERED' | 'IDLE' | string;
  available_paths: PathInfo[];
  active_path_capacity_mbps: number | null;
  mode: 'AUTO_AI' | 'MANUAL' | string;
  surge_active: boolean;
  surge_threshold_ratio: number;
  surge_threshold_mbps: number;
  top_flows: TopFlowInfo[];
  port_events: Record<string, unknown>[];
  active_probe_links: Record<string, unknown>;
}

export interface NetworkMetric {
  timestamp: string;
  actualBandwidth: number;
  predictedBandwidth: number;
  latency: number | null;
  packetLoss: number | null;
  pathLoad: number | null;
}

export interface LogEntry {
  id: string;
  timestamp: string;
  type: 'INFO' | 'WARNING' | 'ERROR' | 'ORCHESTRATE' | 'SUCCESS';
  message: string;
  details?: string;
}

export type PolicyMode = 'AUTO_AI' | 'MANUAL';
export type RoutingAction = 'REROUTE' | 'RESTORE';
export type NetworkDataSource = 'LIVE_SDN' | 'BACKEND_NO_CONTROLLER' | 'BACKEND_OFFLINE';

export interface TopologyZone {
  id: string;
  name: string;
  order: number;
  color: string;
  color_hex?: string;
  description?: string;
}

export interface TopologyNode {
  id: string;
  dpid?: string | null;
  label: string;
  sublabel?: string | null;
  type: string;
  zone: string;
  tier?: number | null;
  status: 'online' | 'offline' | 'unconfigured' | string;
  ip?: string | null;
  mac?: string | null;
  load_percent?: number | null;
  is_unconfigured: boolean;
  warning_message?: string | null;
  is_critical?: boolean;
  color_hex?: string | null;
}

export interface TopologyLink {
  id: string;
  source: string;
  target: string;
  src_port?: number | null;
  dst_port?: number | null;
  capacity: string;
  delay?: string | null;
  current_traffic_mbps: number;
  rtt_ms?: number | null;
  loss_pct?: number | null;
  is_congested: boolean;
  is_bidirectional: boolean;
  discovery_status: 'DISCOVERED' | 'EXPECTED' | 'DOWN' | 'FALLBACK_DEFAULT' | string;
  is_unconfigured: boolean;
  warning_message?: string | null;
}

export interface ActiveFlowLink {
  from: string;
  to: string;
}

export interface ActiveFlowPath {
  flow_id: string;
  source: string;
  target: string;
  links: ActiveFlowLink[];
  routing_state?: 'DEFAULT' | 'STEERED' | 'IDLE' | string | null;
  active_path_id?: string | null;
  path_nodes?: string[] | null;
  state?: 'DEFAULT_PATH' | 'STEERED_PATH' | 'IDLE' | string | null;
  highlight_color?: string | null;
  used_flow_rules?: boolean | null;
}

export interface TopologyData {
  timestamp: number;
  is_live_connected: boolean;
  is_stale?: boolean;
  zones: TopologyZone[];
  warnings: string[];
  nodes: TopologyNode[];
  links: TopologyLink[];
  active_flow_paths: ActiveFlowPath[];
}
