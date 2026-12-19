# Phase 1 Interface Contracts: Backend FastAPI & Next.js Proxy

**Feature**: `001-noc-frontend-rebuild` | **Date**: 2026-12-19  
**Authoritative Backend Definitions**: `backend_ai/schemas.py`, `backend_ai/api/routes.py`, `backend_ai/api/websocket.py`

## 1. Environment Configuration Contract (`frontend/src/lib/config.ts`)

| Variable | Scope | Purpose | Failure Behavior |
| --- | --- | --- | --- |
| `BACKEND_URL` | Server (Next.js Route Handlers) | FastAPI base URL | Throws explicit `Error`; proxy returns HTTP `500` |
| `NEXT_PUBLIC_API_URL` | Browser Client | FastAPI REST base URL | Throws explicit `Error`; UI shows Config Error |
| `NEXT_PUBLIC_WS_URL` | Browser Client | FastAPI WebSocket base URL | Throws explicit `Error`; WS disabled + Config Error |

---

## 2. Real-Time Telemetry WebSocket (`WS {NEXT_PUBLIC_WS_URL}/ws/telemetry`)

- **Server Source**: `backend_ai/api/websocket.py`
- **Cadence**: Pushes JSON `NetworkStatusResponse` atomic snapshot every `TELEMETRY_POLL_INTERVAL_SEC` (0.5s).
- **Heartbeat**: Client sends `"ping"` (rate-limited `>= 0.1s`, max 5 violations); server replies `"pong"`.
- **Disconnect & Reconnect**: On `onclose` / `onerror`, client sets connection state to `BACKEND_OFFLINE`, freezes chart series with a disconnection marker, logs `SYSTEM_ERROR`, and retries with bounded backoff (`1s -> 2s -> 5s`).

---

## 3. REST API Contracts (Consumed via Stateless Proxy `/api/network/*` or Direct FastAPI)

### 3.1 `GET /api/network/status` (or Proxy `GET /api/network`)
- **200 OK**: Returns `NetworkStatusResponse` (`status`, `is_controller_connected`, `active_switches`, `has_ai_checkpoint`, `current_bandwidth`, `predicted_bandwidth`, `latency_ms`, `packet_loss`, `active_path_id`, `routing_state`, `available_paths`, `active_path_capacity_mbps`, `mode`, `surge_active`, `surge_threshold_ratio`, `surge_threshold_mbps`, `top_flows`, `port_events`, `active_probe_links`).
- **503 Service Unavailable**: Backend unreachable (proxy returns `{ error }`, zero fallback payload).
- **500 Internal Server Error**: Missing `BACKEND_URL` config.

### 3.2 `GET /api/network/topology`
- **200 OK**: Returns `TopologyResponse` (`timestamp`, `is_live_connected`, `is_stale`, `zones`, `warnings`, `nodes`, `links`, `active_flow_paths`).
- **503 Service Unavailable**: Backend unreachable.

### 3.3 `POST /api/network/control` (via Proxy `POST /api/network`)
- **Request Body (`ControlRequest`)**:
  - Switch Mode: `{ "mode": "AUTO_AI" | "MANUAL" }`
  - Update Threshold: `{ "action": "SET_THRESHOLD", "surge_threshold_ratio": number }` (`0.1 <= ratio <= 1.0`, must exceed `restore_ratio`)
  - Manual Reroute: `{ "action": "REROUTE", "target_path_id": string, "match_fields"?: { eth_type: 2048, ipv4_src, ipv4_dst, ip_proto?, tcp_dst?, udp_dst? } }`
  - Manual Restore: `{ "action": "RESTORE" }`
- **Client Precondition (Q2=C / FR-010)**: When `mode === 'AUTO_AI'`, manual `REROUTE` and `RESTORE` buttons are disabled in UI with explicit prompt `"Chuyển sang chế độ MANUAL để điều phối thủ công"`.
- **Responses**:
  - **200 OK**: `{ success: boolean, action, mode, active_path_id, routing_state, surge_threshold_ratio, surge_threshold_mbps, message }` (Note: if `success === false`, FlowMod failed at Ryu -> surface error alert & `ERROR` log!)
  - **400 Bad Request**: Invalid `surge_threshold_ratio`, or `REROUTE` without `match_fields` when `top_flows` is empty -> UI surfaces `detail` verbatim in inline alert and Event Console.
  - **503 Service Unavailable**: Backend unreachable.

### 3.4 `GET /api/network/port-events` & `GET /api/network/probe/metrics`
- Available for dedicated diagnostics refresh in `Devices & Diagnostics` view (`PortStatusEvent[]` and `ActiveProbeReport`).
