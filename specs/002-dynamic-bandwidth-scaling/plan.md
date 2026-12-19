# Implementation Plan: Dynamic Bandwidth Scaling

**Branch**: `002-dynamic-bandwidth-scaling` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)  
**Input**: Feature specification from `/specs/002-dynamic-bandwidth-scaling/spec.md`

## Summary

Implement autonomous, topology-agnostic **Dynamic Bandwidth Scaling** (`SCALE_UP` / `SCALE_DOWN`) for the PBL4 SDN-AI Orchestrator. When `AUTO_AI` detects traffic demand (`max(current_bandwidth, predicted_bandwidth)`) exceeding the aggregate safe capacity (`sum(path_capacity * congestion_ratio)`) across all candidate paths, the orchestrator selects the lowest-cost scalable path and lowest configured tier `>= demand * (1.0 + safety_margin_ratio)` (`20%` margin) from authoritative metadata, upgrades only constituent bottleneck links (`< selected_tier_mbps`) atomically on the privileged Mininet runner via an endpoint-addressed HTTP control channel (`network/scaling_agent.py`), updates runtime capacities across `TopologyService` and `network/dpid_utils._PORT_CAPACITY_MAP`, steers traffic onto the scaled path if needed, escalates immediately (`<= 1.0s`) on further surges, and reverts back to baseline capacities after both current and predicted traffic stay `< 60%` of baseline continuously for `30.0s` (monotonic clock). Scaling pauses safely in non-`AUTO_AI` modes and exposes read-only `scaling_state` to REST/WebSocket/Frontend consumers.

## Technical Context

**Language/Version**: Python 3.10+ (`backend_ai`, `network`, `controller`), TypeScript / React (`frontend` Next.js)  
**Primary Dependencies**: FastAPI, Pydantic v2, PyTorch (GRUPredictor), Requests, Python stdlib `http.server` / `threading` / `time.monotonic`, Next.js / React / Vitest  
**Storage**: File-based SSOT metadata (`backend_ai/config/topology_metadata.json`) + thread-safe in-memory runtime capacity & scaling state (`TopologyService`, `AutonomousPolicyEngine`, `TelemetryService`)  
**Testing**: `pytest` (unit + integration tests under `tests/`), `vitest` (`frontend/src/__tests__/`)  
**Target Platform**: Linux / WSL2 with Mininet & Open vSwitch (`tc` HTB/TBF rate shaping) for live data-plane execution; cross-platform Python/Node for backend & unit/integration suites  
**Project Type**: Full-stack SDN orchestration web service + privileged network emulation runner + read-only NOC frontend  
**Performance Goals**: Scale-up / upward tier escalation decision and enforcement triggered within `<= 1.0s` (`1` telemetry polling cycle at `0.5s`); zero false congestion re-triggers after scaling (`SC-001`, `SC-002`)  
**Constraints**: Zero hardcoding of node names, ports, or Linux interface names (`s12-eth3`); fail-fast on missing/invalid metadata or runner HTTP failures; `AUTO_AI`-only scaling mutations (read-only UI/API exposure); physical link failure (`down_links`) failover during scaling is out of scope  
**Scale/Scope**: Arbitrary multi-path topologies ($N \ge 1$ paths, multi-hop constituent links) defined strictly in `topology_metadata.json`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Principle I (Scenario vs Routing Separation)**: PASS — Scenarios (`scenarios/*.yaml`) remain pure workload timelines; scaling decisions happen solely inside `backend_ai`.
- **Principle II (Topology Truthfulness)**: PASS — Baseline capacities, `scaling_tiers_mbps`, and `scaling_cost_per_mbps` are declared on links in `backend_ai/config/topology_metadata.json`.
- **Principle III (Orchestration-First Scope)**: PASS — Resource orchestration (capacity scaling + rerouting).
- **Principle IV (Controlled Randomness)**: PASS — Deterministic path tie-breaking (`total_cost`, `base_delay_ms`, `default_path_id`, `str(path_id)`).
- **Principle V & VI (Telemetry Alignment & Scoped Bottleneck)**: PASS — Monotonic `30.0s` hold window avoids jitter sensitivity; only constituent links `< selected_tier_mbps` are scaled so high-capacity Core/Access links (`1000M`) are never throttled down.
- **Principle VII (Clean Lifecycle)**: PASS — `network/topo_v1.py` cleanly starts and stops `network/scaling_agent.py`; runtime overrides live in memory without mutating `topology_metadata.json`.
- **Principle VIII (No Hardcoding, Silent Fallbacks, or Mock Data)**: PASS — All ratios/hold times/tiers/costs validated fail-fast from SSOT; data-plane runner HTTP errors are logged at `ERROR`, rolled back on partial link failure, and leave runtime state unchanged (`FR-006`, `FR-010`).
- **Principle IX (Holistic Cross-Component Impact)**: PASS — Updates propagate across `TopologyService`, `network/dpid_utils._PORT_CAPACITY_MAP`, `PolicyEngine`, `TelemetryService`, `schemas.py`, and `frontend/src/types/network.ts`.
- **Principle X (SSOT Discipline)**: PASS — `topology_metadata.json` holds all static link tiers/costs and thresholds; runtime scaling overrides live in a single authoritative registry (`TopologyService`).
- **Principle XI (Topology-Agnostic Zero-Code-Modification)**: PASS — Evaluates arbitrary graphs via discovered simple paths and resolves Mininet interfaces dynamically via `node.intfs[port]`, zero hardcoded switch IDs/ports/interface names.
- **Principle XII (Dead Code Elimination)**: PASS — No legacy binary `PRIMARY`/`BACKUP` tags or dead helpers introduced.
- **Principle XIII (Frontend Presentation Decoupling)**: PASS — Frontend consumes `scaling_state` strictly read-only from `NetworkStatusPayload`; no manual scaling logic or backend invariant overrides in UI.

**Post-Design Re-check**: Verified against `research.md`, `data-model.md`, and `contracts/`. All 13 principles pass with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/002-dynamic-bandwidth-scaling/
├── spec.md                                  # Clarified feature specification
├── checklists/
│   └── requirements.md                      # Quality validation checklist (16/16 passing)
├── plan.md                                  # This file (/speckit-plan output)
├── research.md                              # Phase 0 architecture & trade-off findings
├── data-model.md                            # Phase 1 entity & state transition model
├── quickstart.md                            # Phase 1 validation & E2E run guide
└── contracts/
    ├── scaling-control-api.md               # Runner HTTP endpoint POST /api/links/scale
    └── telemetry-scaling-contract.md        # Read-only ScalingStateInfo REST/WS/UI contract
```

### Source Code (repository root)

```text
network/
├── config.py                                # Add MININET_CONTROL_URL & timeout SSOT settings
├── dpid_utils.py                            # Add dynamic port-capacity runtime update helper
├── scaling_agent.py                         # NEW: Privileged HTTP link-rate agent for Mininet (node.intfs[port])
└── topo_v1.py                               # Start/stop scaling_agent cleanly alongside Mininet lifecycle

backend_ai/
├── config/
│   └── topology_metadata.json               # Add scaling policy thresholds + per-link tiers/costs
├── utils/
│   └── topology_validator.py                # Fail-fast validation for scaling thresholds, tiers, and costs
├── adapters/
│   └── sdn/
│       └── scaling_executor.py              # NEW: HttpMininetScalingExecutor client calling MININET_CONTROL_URL
├── services/
│   ├── topology_service.py                  # Runtime link-capacity overrides + scalable link metadata lookup
│   └── telemetry_service.py                 # Expose read-only ScalingState snapshot & effective path capacities
├── decision/
│   └── policy.py                            # Aggregate safe capacity check, min-cost tier selection, 30s monotonic scale-down
├── api/
│   └── routes.py                            # Orchestrate SCALE_UP/SCALE_DOWN + steering sync in on_telemetry_cycle
└── schemas.py                               # Add read-only ScalingStateInfo to NetworkStatusResponse

frontend/
└── src/
    ├── types/network.ts                     # Add read-only ScalingStateInfo to NetworkStatusPayload
    └── components/
        ├── common/MetricsCards.tsx          # Read-only display of active scaled capacity & baseline
        └── layout/StatusBanner.tsx          # Read-only scaling status badge & error surfacing

tests/
├── unit/
│   └── test_dynamic_bandwidth_scaling.py    # NEW: Policy, cost math, 30s hysteresis, arbitrary topology, fail-fast tests
└── integration/
    └── test_scaling_orchestration_e2e.py    # NEW: Backend + runner HTTP contract + telemetry/routing sync tests
```

**Structure Decision**: Extend the existing 5-module architecture (`network`, `backend_ai`, `frontend`, `tests`, `specs`) with one focused privileged runner agent (`network/scaling_agent.py`) and one backend adapter (`backend_ai/adapters/sdn/scaling_executor.py`), preserving strict separation between data-plane enforcement, control/decision logic, and read-only frontend presentation.

## Complexity Tracking

No Constitution violations requiring justification.
