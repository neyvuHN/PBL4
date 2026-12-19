# Data Model: Dynamic Bandwidth Scaling (`002-dynamic-bandwidth-scaling`)

**Date**: 2026-12-19  
**Feature**: [spec.md](./spec.md)

## 1. Configuration Entities (Authoritative Metadata SSOT)

### 1.1 `ScalingPolicyConfig` (inside `topology_metadata.json -> policy_thresholds`)
| Field | Type | Validation / Constraints | Default / Example |
|---|---|---|---|
| `safety_margin_ratio` | `float` | Required in `policy_thresholds`; `0.0 <= val <= 1.0` (fail-fast `KeyError` / `ValueError`) | `0.20` |
| `scale_down_ratio` | `float` | Required in `policy_thresholds`; `0.05 <= val < congestion_ratio` | `0.60` |
| `scale_down_hold_sec` | `float` | Required in `policy_thresholds`; `val > 0.0` (recommended `30.0–60.0`) | `30.0` |

### 1.2 `ScalableLinkSpec` (optional fields per entry in `topology_metadata.json -> links[]`)
| Field | Type | Validation / Constraints | Example |
|---|---|---|---|
| `scaling_tiers_mbps` | `List[float]` | Optional on non-bottleneck links (`1000M` Core/Access); required on upgradable links. Must be non-empty, strictly ascending, all values `>= base_capacity_mbps` | `[100.0, 120.0, 150.0]` |
| `scaling_cost_per_mbps` | `float` | Required whenever `scaling_tiers_mbps` is present; must be `> 0.0` | `1.0` |

## 2. Runtime Orchestration Entities

### 2.1 `ScalingTargetLink` (per upgradable constituent link on selected path)
| Field | Type | Description |
|---|---|---|
| `pair_key` | `str` | Canonical link identifier used in `TopologyService.links_by_pair` |
| `src` | `str` | Normalized source switch/node ID |
| `src_port` | `int` | Source egress port number |
| `dst` | `str` | Normalized destination switch/node ID |
| `dst_port` | `int` | Destination ingress port number |
| `baseline_capacity_mbps` | `float` | Original SSOT capacity from `topology_metadata.json` |
| `target_capacity_mbps` | `float` | Target tier rate (`selected_tier_mbps`) or `baseline_capacity_mbps` on revert |
| `scaling_cost_per_mbps` | `float` | Link cost weight from `ScalableLinkSpec` |

### 2.2 `ScalingState` (managed by `PolicyEngine` & exposed read-only in `TelemetryService` / `NetworkStatusResponse`)
| Field | Type | Description |
|---|---|---|
| `is_scaled` | `bool` | Whether any path is currently scaled above its baseline capacity |
| `scaled_path_id` | `Optional[str]` | Path ID currently holding scaled bandwidth (`None` if `is_scaled == false`) |
| `baseline_capacity_mbps` | `Optional[float]` | Original bottleneck capacity of `scaled_path_id` before scaling |
| `effective_capacity_mbps` | `Optional[float]` | Current active capacity tier applied on `scaled_path_id` |
| `scaled_links` | `List[ScalingTargetLink]` | Exact list of constituent links modified during scale-up (used to revert cleanly on scale-down) |
| `scale_down_hold_sec` | `float` | Configured hold duration from `ScalingPolicyConfig` |
| `scale_down_since_monotonic` | `Optional[float]` | Internal monotonic timestamp when `max(current_bw, predicted_bw)` dropped `< baseline * scale_down_ratio` |
| `scale_down_elapsed_sec` | `float` | Derived read-only field: `max(0.0, now - scale_down_since_monotonic)` if timer active, else `0.0` |
| `last_scaling_action` | `str` | `"NONE"` \| `"SCALE_UP"` \| `"SCALE_DOWN"` \| `"ERROR"` |
| `last_scaling_reason` | `str` | Human-readable explanation of the latest scaling decision or pause state |
| `last_scaling_error` | `Optional[str]` | Explicit error message if data-plane enforcement failed (`None` when healthy) |

## 3. State Transition Rules

```text
[BASELINE (is_scaled = False)]
   │
   ├─(mode == "AUTO_AI" AND demand > sum(candidate_path_safe_capacity))
   │    ├─ Select min-cost scalable path P and tier T >= demand * (1 + safety_margin_ratio)
   │    ├─ Execute runner rate update on constituent links of P with base < T
   │    ├─ If runner succeeds:
   │    │    ├─ Update TopologyService runtime capacity + _PORT_CAPACITY_MAP
   │    │    ├─ If P != active_path_id: steer/restore traffic onto P
   │    │    └─ Transition -> [SCALED (is_scaled = True, effective = T)]
   │    └─ If runner fails:
   │         └─ Log ERROR, record last_scaling_error, remain in [BASELINE]
   │
[SCALED (is_scaled = True)]
   │
   ├─(mode != "AUTO_AI")
   │    └─ Reset scale_down_since_monotonic = None; preserve effective_capacity_mbps unchanged
   │
   ├─(mode == "AUTO_AI" AND demand > effective_capacity * congestion_ratio AND no alt path absorbs demand)
   │    └─ Escalate immediately (<= 1.0s) to next higher tier T' > effective_capacity on eligible path
   │
   ├─(mode == "AUTO_AI" AND demand < baseline_capacity * scale_down_ratio)
   │    ├─ Start/advance scale_down_since_monotonic
   │    └─ Once elapsed >= scale_down_hold_sec:
   │         ├─ Revert all scaled_links to baseline_capacity_mbps via runner
   │         ├─ If runner succeeds: restore TopologyService + _PORT_CAPACITY_MAP -> [BASELINE]
   │         └─ If runner fails: log ERROR, preserve [SCALED]
   │
   └─(mode == "AUTO_AI" AND demand >= baseline_capacity * scale_down_ratio)
        └─ Reset scale_down_since_monotonic = None; remain in [SCALED]
```
