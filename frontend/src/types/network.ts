/**
 * Authoritative TypeScript domain contracts matching backend_ai/schemas.py
 * plus pure presentation ViewModels for the NOC rebuild (Principles VIII, X, XIII).
 * Zero hardcoded topologies, zero mock data, zero silent fallback constants.
 */

export interface PathInfo {
  path_id: string;
  label: string;
  sublabel?: string;
  capacity_mbps: number;
  base_delay_ms: number;
  ospf_cost: number;
  scaling_cost_per_mbps?: number | null;
  scaling_tiers_mbps?: number[];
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

export interface PortStatusEvent {
  timestamp: number;
  dpid: number | string;
  port_no: number;
  port_name: string;
  reason: string;
  status: 'UP' | 'DOWN' | string;
  link_down: boolean;
}

export interface LinkProbeMetric {
  src_dpid: number | string;
  dst_dpid: number | string;
  sent: number;
  recv: number;
  last_rtt_ms: number;
  avg_rtt_ms: number;
  loss_pct: number;
  last_update: number;
}

export interface ActiveProbeReport {
  timestamp: number;
  total_probed_links: number;
  links: Record<string, LinkProbeMetric>;
}

export interface ScaledPathDetail {
  path_id: string;
  baseline_capacity_mbps: number;
  effective_capacity_mbps: number;
  scale_down_elapsed_sec: number;
}

export interface ScalingStateInfo {
  is_scaled: boolean;
  scaled_path_id: string | null;
  baseline_capacity_mbps: number | null;
  effective_capacity_mbps: number | null;
  scale_down_hold_sec: number;
  scale_down_elapsed_sec: number;
  scaled_paths?: ScaledPathDetail[];
  last_scaling_action: 'NONE' | 'SCALE_UP' | 'SCALE_DOWN' | 'ERROR' | string;
  last_scaling_path_id?: string | null;
  last_scaling_reason: string;
  last_scaling_error: string | null;
}

export interface NetworkStatusPayload {
  status: string;
  is_controller_connected: boolean;
  active_switches: number;
  has_ai_checkpoint: boolean;
  forecast_horizon_seconds?: number | null;
  current_bandwidth: number;
  predicted_bandwidth: number | null;
  is_ai_warmup?: boolean;
  ai_history_len?: number;
  ai_lookback?: number | null;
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
  port_events: PortStatusEvent[];
  active_probe_links: Record<string, LinkProbeMetric>;
  scaling_state?: ScalingStateInfo;
  telemetry_seq?: number;
  snapshot_version?: number;
  measured_at?: number | null;
}

export interface TopologyZone {
  id: string;
  name: string;
  order: number;
  color: string;
  color_hex?: string;
  description?: string | null;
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

export type PolicyMode =
  | 'MANUAL'
  | 'BASELINE_0'
  | 'BASELINE_LEAST_LOADED'
  | 'BASELINE_1'
  | 'AUTO_AI_STEER'
  | 'AUTO_AI_SCALE'
  | 'AUTO_AI';
export type RoutingAction = 'REROUTE' | 'RESTORE' | 'SET_THRESHOLD';

export type OperationalConnectionState =
  | 'BACKEND_CONFIG_ERROR'
  | 'BACKEND_OFFLINE'
  | 'CONTROLLER_OFFLINE'
  | 'LIVE_IDLE'
  | 'LIVE_ACTIVE';

export type NocViewTab = 'dashboard' | 'topology' | 'control' | 'diagnostics';
export type ThemeMode = 'dark' | 'light';

export interface ChartSeriesPoint {
  timestamp: string;
  actualBandwidth: number | null;
  predictedBandwidth: number | null;
  isAiWarmup?: boolean | null;
  thresholdMbps: number | null;
  latencyMs?: number | null;
  packetLossPct?: number | null;
  activePathCapacityMbps?: number | null;
  isDisconnectionMarker?: boolean;
  telemetrySeq?: number;
  mode?: string;
  activePathId?: string | null;
  routingState?: string;
  isScaled?: boolean | null;
  effectiveCapacityMbps?: number | null;
  lastScalingAction?: string | null;
  measuredAtMs?: number | null;
  surgeThresholdRatio?: number | null;
  scaledPaths?: ScaledPathDetail[];
}

export type EventCategory = 'CONTROL' | 'PORT' | 'WARNING' | 'ERROR';
export type EventSource =
  | 'USER_ACTION'
  | 'AUTONOMOUS_POLICY'
  | 'RYU_PORT_STATUS'
  | 'TOPOLOGY_WARNING'
  | 'SYSTEM_ERROR';

export interface UnifiedEventLogEntry {
  id: string;
  timestamp: string;
  category: EventCategory;
  source: EventSource;
  title: string;
  details?: string;
}

export interface Custom5TupleMatch {
  ipv4_src: string;
  ipv4_dst: string;
  ip_proto: 6 | 17 | null;
  dst_port: number | null;
}

export interface ControlMatchFields {
  eth_type: number;
  ipv4_src: string;
  ipv4_dst: string;
  ip_proto?: number;
  tcp_dst?: number;
  udp_dst?: number;
}

export interface ControlResponse {
  success: boolean;
  action: string | null;
  mode: string;
  active_path_id: string | null;
  routing_state: string;
  surge_active: boolean;
  surge_threshold_ratio: number;
  surge_threshold_mbps: number;
  message: string;
}

export type NodePositionMap = Record<string, { x: number; y: number }>;

export interface ZoneCustomization {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  colorHex?: string;
}

export type ZoneCustomizationMap = Record<string, ZoneCustomization>;

export interface SavedLayoutVersion {
  id: string;
  name: string;
  savedAt: string;
  nodePositions: NodePositionMap;
  zoneCustomizations: ZoneCustomizationMap;
}

export interface TopologyLayoutExportBundle {
  schemaVersion: 1;
  exportedAt: string;
  fingerprint: string;
  activeLayout: {
    nodePositions: NodePositionMap;
    zoneCustomizations: ZoneCustomizationMap;
  };
  savedVersions: SavedLayoutVersion[];
}

export interface ScenarioMetadata {
  scenario_file: string;
  scenario_name: string;
  description: string;
  seed: number | null;
  total_duration_sec: number;
  events_count: number;
}

export interface ScenarioRuntimeStatus {
  running: boolean;
  state: 'IDLE' | 'RUNNING' | 'COMPLETED' | 'STOPPED' | 'FAILED' | string;
  scenario_file: string | null;
  scenario_name: string | null;
  description: string | null;
  seed: number | null;
  elapsed_sec: number;
  total_duration_sec: number;
  last_error: string | null;
}

export interface ScenarioCatalogResponse {
  scenarios: ScenarioMetadata[];
  runtime_status: ScenarioRuntimeStatus | null;
  runner_connected: boolean;
  runner_error: string | null;
}

export interface ScenarioActionResponse {
  success: boolean;
  status: ScenarioRuntimeStatus;
}

export interface LinkStatusResponse {
  success: boolean;
  node1: string;
  node2: string;
  action: 'down' | 'up';
}
