# Phase 1 Data Model: SDN AI NOC Web Rebuild

**Feature**: `001-noc-frontend-rebuild` | **Date**: 2026-12-19  
**Backend SSOT Schemas**: `backend_ai/schemas.py`

## 1. Backend-Derived Domain Entities

### 1.1 `TopologyNode`
- **Source**: `GET /api/network/topology -> nodes[]`
- **Fields**:
  - `id: string` — Canonical node identifier
  - `dpid?: string | null` — 16-char hex Datapath ID (present on OpenFlow switches, `null` on endpoints)
  - `label: string` — Display name
  - `sublabel?: string | null` — Secondary descriptor
  - `type: string` — Authoritative device type (`switch`, `core`, `wan`, `firewall`, `lb`, `server`, `host`, `cloud`, etc.)
  - `zone: string` — Logical network zone ID
  - `tier?: number | null` — Tier rank for layout ordering
  - `status: 'online' | 'offline' | 'unconfigured' | string`
  - `ip?: string | null`
  - `mac?: string | null`
  - `load_percent?: number | null` — **Peak Port Load (%)**: highest incident-link utilization (`max(traffic_i / capacity_i) * 100`), reference-only
  - `is_unconfigured: boolean`
  - `warning_message?: string | null`
  - `is_critical?: boolean`
  - `color_hex?: string | null`
- **Visual State Mapping (Option C)**:
  - `status === 'offline'` $\rightarrow$ Offline (red border + red corner dot)
  - `is_unconfigured === true` or `status === 'unconfigured'` $\rightarrow$ Unconfigured (dashed amber border + amber dot)
  - Otherwise (`status === 'online'`) $\rightarrow$ Online (green border + green dot)
  - *Congestion never changes node card color; congestion is shown exclusively on incident `TopologyLink`s and listed inside the node inspection drawer.*

### 1.2 `TopologyLink`
- **Source**: `GET /api/network/topology -> links[]`
- **Fields**:
  - `id: string`
  - `source: string` / `target: string`
  - `src_port?: number | null` / `dst_port?: number | null`
  - `capacity: string` (e.g., `"50M"`, `"1G"`, `"0M"` if unconfigured)
  - `delay?: string | null`
  - `current_traffic_mbps: number`
  - `rtt_ms?: number | null`
  - `loss_pct?: number | null`
  - `is_congested: boolean` — **Authoritative link congestion flag** computed by backend
  - `is_bidirectional: boolean`
  - `discovery_status: 'DISCOVERED' | 'EXPECTED' | 'DOWN' | 'FALLBACK_DEFAULT' | string`
  - `is_unconfigured: boolean`
  - `warning_message?: string | null`
- **Visual State Rules**:
  - `discovery_status === 'DOWN'` $\rightarrow$ Dashed red edge, zero packet animation
  - `is_unconfigured || discovery_status === 'FALLBACK_DEFAULT'` $\rightarrow$ Dashed amber edge
  - `is_congested === true` $\rightarrow$ Glowing red edge (`#ef4444`)
  - Member of `active_flow_paths` $\rightarrow$ Uses `flow.highlight_color` (`DEFAULT_PATH` vs `STEERED_PATH`)
  - `current_traffic_mbps > 0` $\rightarrow$ Active blue highlight + animated particles

### 1.3 `ActiveFlowPath`
- **Source**: `GET /api/network/topology -> active_flow_paths[]`
- **Fields**: `flow_id`, `source`, `target`, `links: { from, to }[]`, `path_nodes?: string[] | null`, `routing_state?: 'DEFAULT' | 'STEERED' | 'IDLE' | null`, `active_path_id?: string | null`, `state?: 'DEFAULT_PATH' | 'STEERED_PATH' | 'IDLE' | null`, `highlight_color?: string | null`, `used_flow_rules?: boolean | null`.

### 1.4 `CandidateTransitPath` (`PathInfo`)
- **Source**: `NetworkStatusPayload.available_paths[]`
- **Fields**: `path_id`, `label`, `sublabel?`, `capacity_mbps`, `base_delay_ms`, `ospf_cost`.

### 1.5 `TelemetrySnapshot` (`NetworkStatusPayload`)
- **Source**: `WS /ws/telemetry` & `GET /api/network/status`
- **Fields**: `status`, `is_controller_connected`, `active_switches`, `has_ai_checkpoint`, `current_bandwidth`, `predicted_bandwidth`, `latency_ms: number | null`, `packet_loss: number | null`, `active_path_id: string | null`, `routing_state: 'DEFAULT' | 'STEERED' | 'IDLE'`, `available_paths`, `active_path_capacity_mbps: number | null`, `mode: 'AUTO_AI' | 'MANUAL'`, `surge_active`, `surge_threshold_ratio`, `surge_threshold_mbps`, `top_flows: TopFlowInfo[]`, `port_events: PortStatusEvent[]`, `active_probe_links: Record<string, LinkProbeMetric>`.

---

## 2. Frontend Client State & View Models

### 2.1 Operational Connection State Machine
- `BACKEND_CONFIG_ERROR`: Required env var (`BACKEND_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL`) missing -> blocks requests, shows configuration alert.
- `BACKEND_OFFLINE`: REST/WS fails or returns `503` -> sets live `status = null`, `topology = null`, pauses all animations, **freezes existing `chartHistory` with a disconnection marker** (`disconnectedAt` timestamp), disables all controls.
- `CONTROLLER_OFFLINE`: `status !== null && !status.is_controller_connected` -> shows Controller Disconnected banner, `active_switches = 0`, displays honest `topology.warnings[]`.
- `LIVE_IDLE`: `status.is_controller_connected && status.routing_state === 'IDLE'` (`current_bandwidth === 0 && top_flows.length === 0`) -> renders live topology nodes/links with zero packet animations.
- `LIVE_ACTIVE`: `status.is_controller_connected && (status.routing_state !== 'IDLE' || active_flow_paths.length > 0)` -> streams telemetry, animates packets on active/traffic links.

### 2.2 `ChartSeriesPoint`
- `timestamp: string`
- `actualBandwidth: number | null`
- `predictedBandwidth: number | null`
- `thresholdMbps: number | null`
- `isDisconnectionMarker?: boolean` (inserts `null` data break + visual disconnection annotation on backend loss)
- Retained up to `120` recent points (`~60s` at `0.5s` WS cadence).

### 2.3 `UnifiedEventLogEntry` (`OrchestrationEvent`)
- Unified chronological timeline (capped at `100` entries, filterable by `ALL | CONTROL | PORT | WARNING | ERROR`, with explicit `Clear` action):
  - `id: string`
  - `timestamp: string`
  - `category: 'CONTROL' | 'PORT' | 'WARNING' | 'ERROR'`
  - `source: 'USER_ACTION' | 'RYU_PORT_STATUS' | 'TOPOLOGY_WARNING' | 'SYSTEM_ERROR'`
  - `title: string`
  - `details?: string`
- Deduplicates incoming `port_events` (by `dpid-port_no-timestamp-status`) and `topology.warnings` (by message string per session) so polling does not flood duplicate rows.

### 2.4 `Custom5TupleMatch` (Manual `IDLE` Pre-Install Form)
- `ipv4_src: string` (validated IPv4)
- `ipv4_dst: string` (validated IPv4)
- `ip_proto: 6 | 17 | null` (`TCP` = `6`, `UDP` = `17`, or IP-only)
- `dst_port?: number | null` (`1..65535`, mapped to `tcp_dst` or `udp_dst`)
- Serializes to `ControlRequest.match_fields = { eth_type: 0x0800, ipv4_src, ipv4_dst, ... }`.

### 2.5 `NodePositionPersistence`
- Stored in `localStorage` under `pbl4_topo_layout_v1_<topologyFingerprint>` where `<topologyFingerprint>` is sorted `node.id` list joined with `|`.
- Value: `Record<string, { x: number; y: number }>`.
- Cleared explicitly by the **"Reset Layout"** button.
