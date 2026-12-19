# Quickstart & Validation Guide: Dynamic Bandwidth Scaling (`002-dynamic-bandwidth-scaling`)

## 1. Prerequisites
- Metadata configured in `backend_ai/config/topology_metadata.json`:
  - `policy_thresholds` includes `safety_margin_ratio` (`0.20`), `scale_down_ratio` (`0.60`), `scale_down_hold_sec` (`30.0`).
  - Upgradable transit links declare `scaling_tiers_mbps` (e.g., `[100, 120, 150]`) and `scaling_cost_per_mbps` (e.g., `1.0` for lowest-cost path, higher for costlier paths).
- Unit & integration test dependencies installed (`pytest`, `vitest` for frontend).

## 2. Automated Verification (Windows / Linux CI)
1. **Metadata Validator & Unit/Integration Suite (`backend_ai` + `network`)**:
   - Run topology metadata validation and dynamic scaling unit/integration tests:
     ```bash
     python -m pytest tests/ -k "scaling or topology_validator or policy" -v
     ```
   - Expected outcomes:
     - Missing/invalid `safety_margin_ratio`, `scale_down_ratio`, `scale_down_hold_sec`, or non-ascending `scaling_tiers_mbps` fail fast with `KeyError` / `ValueError`.
     - Sub-aggregate overloads (below `sum(path_capacity * congestion_ratio)`) execute `REROUTE` without scaling.
     - Aggregate saturation triggers `SCALE_UP` on minimum-cost scalable path (`demand * 1.20` tier), updates `TopologyService` + `_PORT_CAPACITY_MAP` + `NetworkStatusResponse`, and steers/restores traffic onto the scaled path if needed.
     - Upward escalation triggers immediately (`<= 1.0s`) when demand exceeds the active scaled tier; scale-down waits strictly `>= 30.0s` below `baseline * 0.60` (resetting on any spike or non-`AUTO_AI` pause).
     - Executor HTTP error/unreachable returns failure, logs `ERROR`, and preserves baseline state.
     - Arbitrary topology test (e.g., Leaf-Spine / Ring with custom node names) scales accurately with zero code changes.

2. **Frontend Contract & Presentation Tests (`frontend/`)**:
   - Run frontend unit tests:
     ```bash
     npm --prefix frontend test -- --run
     ```
   - Expected: Read-only `scaling_state` renders cleanly without errors and without manual scaling controls.

## 3. Live Mininet End-to-End Verification (Linux / WSL2)
1. **Terminal 1 — Start Ryu Controller**: `make ryu`
2. **Terminal 2 — Start Mininet with Scaling Control Agent (`Scenario 3`)**: `make scenario-3` (auto-starts `network/scaling_agent.py` listening on `MININET_CONTROL_URL`)
3. **Terminal 3 — Start Backend AI (`AUTO_AI`)**: `make backend`
4. **Observe Lifecycle**:
   - Wave 1 (`45 Mbps` hog): System executes `REROUTE` without scaling.
   - Wave 2 (`115 Mbps` aggregate overload): System selects lowest-cost scalable path, scales constituent bottleneck links via `POST /api/links/scale`, updates `/api/network/status` (`is_scaled=true`, `effective_capacity_mbps >= 138` -> `150.0`), and prevents prolonged congestion.
   - Cooldown (`< 60%` of baseline for `30.0s`): System automatically reverts links back to baseline capacity and restores `is_scaled=false`.
