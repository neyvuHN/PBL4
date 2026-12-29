# Research: Dynamic Bandwidth Scaling (`002-dynamic-bandwidth-scaling`)

**Date**: 2026-12-19  
**Feature**: [spec.md](./spec.md)

## 1. Cross-Environment Data-Plane Rate Control (Mininet `tc` Execution)

- **Decision**: Expose a lightweight HTTP control server inside the privileged Mininet runner (`network/scaling_agent.py`, started automatically by `network/topo_v1.py` on `MININET_CONTROL_URL`, default `http://127.0.0.1:8090` from `network/config.py`) that accepts link-endpoint rate-update requests (`src`, `src_port`, `dst`, `dst_port`, `rate_mbps`) and resolves Linux interfaces dynamically through `net.get(node_name).intfs[port]`.
- **Rationale**:
  - `backend_ai` runs as an unprivileged FastAPI process (and may run on a separate container/host from the Linux Mininet VM per `docker-compose.yml`), whereas modifying Linux `tc` qdiscs on OVS veth pairs requires root privileges inside the Mininet network namespace/host.
  - Using Mininet's own `node.intfs[port]` object eliminates hardcoded interface names (such as `s12-eth3`) in compliance with Constitution Principle XI, working identically for arbitrary node names (`s12`, `leaf1`, `spine2`).
  - Executing `intf.config(bw=rate_mbps, delay=..., max_queue_size=...)` (or explicit `tc qdisc replace/change` preserving configured `delay` and `max_queue_size` from `intf.params`) returns a synchronous exit status over HTTP so `backend_ai` can verify enforcement before mutating runtime capacities (`FR-006`, `FR-010`).
- **Alternatives Considered**:
  - Direct `subprocess.run(["sudo", "tc", ...])` from `backend_ai`: Rejected because it fails when `backend_ai` runs in Docker/WSL/non-root or on a split host, and requires guessing interface names outside Mininet's object graph.
  - Modifying `topology_metadata.json` on disk and restarting Mininet: Rejected because restarting Mininet drops all active flows and fails `SC-001` (`<= 1.0s` reaction time).

## 2. Synchronizing Runtime Capacities Across `TopologyService` & `ControllerMonitor`

- **Decision**: Maintain runtime link capacity overrides in `TopologyService` (`_scaled_link_capacities: Dict[str, float]` keyed by canonical link `pair_key`), and expose a synchronized update method that updates both `TopologyService` and `network/dpid_utils._PORT_CAPACITY_MAP` for both endpoints of every scaled link.
- **Rationale**:
  - Codebase audit showed two places reading link capacity:
    1. `backend_ai/services/topology_service.py` (`links_by_pair`, `_build_switch_adjacency`, `discover_transit_paths`, `get_active_path_metrics`, `get_unified_topology`) computes path capacities and congestion thresholds from `self.metadata["links"]`.
    2. `backend_ai/adapters/sdn/controller_monitor.py` computes `port_utilization_map` using `_PORT_CAPACITY_MAP` imported from `network/dpid_utils.py`.
  - Updating both atomically upon confirmed data-plane scaling ensures `active_path_capacity_mbps`, `surge_threshold_mbps`, link `is_congested` flags, and `port_utilization_map` immediately reflect the scaled tier (`SC-002`) without mutating the static SSOT file `topology_metadata.json`.
- **Alternatives Considered**:
  - Rewriting `topology_metadata.json` at runtime: Rejected because it pollutes the git-tracked SSOT file across runs and leaves stale scaled capacities if a process crashes mid-run (violating Principle VII clean lifecycle).
  - Keeping capacity overrides only inside `PolicyEngine`: Rejected because `TelemetryService` and `TopologyService` would still report stale baseline capacities and trigger false congestion warnings (`SC-002`).

## 3. Aggregate Safe Capacity & Multi-Link Cost Calculation (Topology-Agnostic)

- **Decision**:
  - In `AUTO_AI` mode, when `is_scaled == false`, compute aggregate safe capacity across discovered candidate paths as the sum over **unique bottleneck/path capacities** (`sum(path.capacity_mbps * congestion_ratio)` when paths are bottleneck-distinct, or deduplicated by bottleneck link key so shared-edge simple paths do not double-count capacity).
  - When evaluating a target tier `selected_tier_mbps >= demand * (1.0 + safety_margin_ratio)` for a candidate path `P` with ordered `path_nodes` (or constituent link keys):
    - Inspect every constituent link `L` along `P`.
    - Links with `L.base_capacity_mbps >= selected_tier_mbps` remain untouched (and do not require `scaling_tiers_mbps` or `scaling_cost_per_mbps`).
    - All links along `P` with `L.base_capacity_mbps < selected_tier_mbps` MUST declare both `scaling_tiers_mbps` and `scaling_cost_per_mbps`; otherwise `P` is excluded as non-scalable.
    - Effective ceiling of `P` is `min(max(L.scaling_tiers_mbps))` over upgradable links; if `selected_tier_mbps` exceeds that ceiling, clamp to the highest common tier supported across those upgradable links (logging a warning).
    - Incremental path scaling cost is `sum((tier - L.base_capacity_mbps) * L.scaling_cost_per_mbps)` across all upgradable links on `P`. Tie-break by lowest `base_delay_ms`, then `default_path_id` preference, then deterministic `str(path_id)`.
- **Rationale**: Prevents throttling `1000M` Core/Access links down to `120M` (Principle VI), supports arbitrary multi-hop graphs without `wan` labels (Principle XI), and handles shared-link topologies safely.
- **Alternatives Considered**:
  - Scaling only the single minimum-capacity link on a path: Rejected because multi-hop paths with two `50M` links would leave the second hop bottlenecked (`FR-005`).

## 4. Multi-Link Rollback Safety on Partial Runner Failure

- **Decision**: Make `apply_links_rate` on the Mininet scaling agent atomic per request: snapshot previous rates of all requested `(src, src_port, dst, dst_port)` links before applying changes; if any link update fails, roll back already-updated links in that batch to their prior rates and return an explicit error response (`HTTP 500`) so `backend_ai` keeps runtime capacities unchanged (`FR-006`, `FR-010`).
- **Rationale**: Prevents split-brain states where hop 1 is upgraded to `120M` while hop 2 fails and remains at `50M`.
- **Alternatives Considered**: Best-effort partial updates: Rejected because it violates `FR-005` / `FR-006` consistency.

## 5. Monotonic Hysteresis Timer & `AUTO_AI` Mode Transitions

- **Decision**: Track `scale_down_since_monotonic: Optional[float]` using `time.monotonic()`.
  - In `AUTO_AI` mode while `is_scaled == true`: if `max(current_bw, predicted_bw) < baseline_capacity_mbps * scale_down_ratio`, set `scale_down_since_monotonic = now` if `None`, and trigger `SCALE_DOWN` once `(now - scale_down_since_monotonic) >= scale_down_hold_sec`. Any sample `>= threshold` resets `scale_down_since_monotonic = None`.
  - When `mode != "AUTO_AI"` (`MANUAL`, `BASELINE_0`, `BASELINE_1`): pause both `SCALE_UP` and `SCALE_DOWN`, preserve `effective_capacity_mbps` unchanged, and reset `scale_down_since_monotonic = None` so returning to `AUTO_AI` requires a fresh full `scale_down_hold_sec` safe observation window.
- **Rationale**: Immune to wall-clock NTP jumps and polling jitter (`dt` varying between `0.5s` and `2.9s`), and guarantees safe recovery upon re-enabling `AUTO_AI`.
