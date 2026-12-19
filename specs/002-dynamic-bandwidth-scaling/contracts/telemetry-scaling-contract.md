# Contract: Read-Only Scaling State in Telemetry API (`FR-009`)

Exposes current bandwidth-scaling state read-only across `GET /api/network/status`, WebSocket telemetry frames, `backend_ai/schemas.py`, and `frontend/src/types/network.ts`. No manual scale-up or scale-down mutation actions are added to `ControlRequest` (`POST /api/network/control`).

## 1. Backend Schema (`backend_ai/schemas.py`)

### `ScalingStateInfo`
```json
{
  "is_scaled": true,
  "scaled_path_id": "16",
  "baseline_capacity_mbps": 50.0,
  "effective_capacity_mbps": 120.0,
  "scale_down_hold_sec": 30.0,
  "scale_down_elapsed_sec": 0.0,
  "last_scaling_action": "SCALE_UP",
  "last_scaling_reason": "Demand 96.0 Mbps exceeded aggregate safe capacity 68.0 Mbps; scaled path 16 to 120.0 Mbps (20% safety margin).",
  "last_scaling_error": null
}
```

### Additions to `NetworkStatusResponse`
- `scaling_state: ScalingStateInfo` (read-only object).
- Existing fields updated synchronously when `is_scaled == true`:
  - `active_path_capacity_mbps`: equals `effective_capacity_mbps` (e.g. `120.0` instead of `50.0`).
  - `surge_threshold_mbps`: equals `round(effective_capacity_mbps * surge_threshold_ratio, 2)` (e.g. `102.0` instead of `42.5`).
  - `available_paths[*].capacity_mbps`: reflects live effective bottleneck capacity of each path.

## 2. Frontend TypeScript Contract (`frontend/src/types/network.ts`)

```ts
export interface ScalingStateInfo {
  is_scaled: boolean;
  scaled_path_id: string | null;
  baseline_capacity_mbps: number | null;
  effective_capacity_mbps: number | null;
  scale_down_hold_sec: number;
  scale_down_elapsed_sec: number;
  last_scaling_action: 'NONE' | 'SCALE_UP' | 'SCALE_DOWN' | 'ERROR' | string;
  last_scaling_reason: string;
  last_scaling_error: string | null;
}
```
- `NetworkStatusPayload` adds `scaling_state?: ScalingStateInfo`.
- UI components (`MetricsCards`, `StatusBanner`, `TopologyMap`) render scaling indicators strictly read-only from `scaling_state` and updated `TopologyLink.capacity`.
