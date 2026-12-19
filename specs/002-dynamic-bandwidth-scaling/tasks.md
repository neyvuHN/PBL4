---

description: "Actionable, dependency-ordered task list for Dynamic Bandwidth Scaling (002-dynamic-bandwidth-scaling)"
---

# Tasks: Dynamic Bandwidth Scaling

**Input**: Design documents from `/specs/002-dynamic-bandwidth-scaling/`  
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Automated unit, contract, integration, and frontend tests are REQUIRED by `SC-005` in `spec.md` and are ordered before implementation within each user story phase.

**Organization**: Tasks are grouped by user story (`US1`, `US2`, `US3`) to enable independent implementation and testing of each increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps task to a specific user story (`[US1]`, `[US2]`, `[US3]`)
- All file paths are relative to repository root.

---

## Phase 1: Setup (Shared Configuration & Authoritative Metadata)

**Purpose**: Declare authoritative scaling configuration knobs and runner endpoint settings in SSOT files (`Principles VIII & X`).

- [X] T001 Add `MININET_CONTROL_URL` (default `http://127.0.0.1:8090` from env) and `MININET_CONTROL_TIMEOUT_SEC` (`2.0`) configuration constants in `network/config.py`
- [X] T002 [P] Add `safety_margin_ratio` (`0.20`), `scale_down_ratio` (`0.60`), and `scale_down_hold_sec` (`30.0`) under `policy_thresholds`, plus `scaling_tiers_mbps` (strictly ascending `>= base_capacity_mbps`) and `scaling_cost_per_mbps` (`> 0.0`) on upgradable transit links in `backend_ai/config/topology_metadata.json`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core validation, data-plane runner channel, runtime capacity synchronization, and shared scaling entities required before any user story can execute.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Implement fail-fast validation in `backend_ai/utils/topology_validator.py` for `ScalingPolicyConfig` (`safety_margin_ratio` required in `[0.0, 1.0]`, `scale_down_ratio` required in `[0.05, congestion_ratio)`, `scale_down_hold_sec > 0.0`) and `ScalableLinkSpec` (`scaling_tiers_mbps` non-empty strictly ascending with all values `>= base_capacity_mbps`, and `scaling_cost_per_mbps > 0.0` required whenever `scaling_tiers_mbps` is declared)
- [X] T004 [P] Add thread-safe runtime port capacity update and reset helpers (`update_link_port_capacity`, `reset_link_port_capacities`) for `_PORT_CAPACITY_MAP` in `network/dpid_utils.py`
- [X] T005 [P] Create privileged Mininet HTTP scaling agent in `network/scaling_agent.py` implementing `GET /health` and `POST /api/links/scale` per `specs/002-dynamic-bandwidth-scaling/contracts/scaling-control-api.md` (dynamic interface lookup via `node.intfs[port]`, non-empty `links` list, finite `rate_mbps > 0.0`, atomic per-batch rollback on failure)
- [X] T006 Wire `network/scaling_agent.py` startup and clean lifecycle teardown into `create_topology` and cleanup hooks in `network/topo_v1.py` (depends on T001, T005)
- [X] T007 [P] Create `BandwidthScalingExecutor` and `HttpMininetScalingExecutor` client calling `MININET_CONTROL_URL/api/links/scale` in `backend_ai/adapters/sdn/scaling_executor.py` (explicit `ERROR` logging and fail-fast/False return on connection failure or non-200 status without silent fallbacks)
- [X] T008 Add runtime link capacity overrides (`_scaled_link_capacities`, `apply_scaled_link_capacities`, `clear_scaled_link_capacities`, `get_scalable_link_specs`) across `links_by_pair`, `_build_switch_adjacency`, `discover_transit_paths`, `get_active_path_metrics`, and `get_unified_topology`, synchronized with `update_link_port_capacity`, in `backend_ai/services/topology_service.py` (depends on T003, T004)
- [X] T009 [P] Define `ScalingStateInfo` Pydantic schema (`is_scaled`, `scaled_path_id`, `baseline_capacity_mbps`, `effective_capacity_mbps`, `scale_down_hold_sec`, `scale_down_elapsed_sec`, `last_scaling_action`, `last_scaling_reason`, `last_scaling_error`) in `backend_ai/schemas.py` and shared `ScalingPolicyConfig`, `ScalingTargetLink`, `ScalingState` structures in `backend_ai/decision/policy.py`

**Checkpoint**: Foundation ready — user story phases can now proceed in priority order.

---

## Phase 3: User Story 1 - Proactive Cost-Optimal Bandwidth Scale-Up Under Multi-Path Saturation (Priority: P1) 🎯 MVP

**Goal**: Automatically scale up the lowest-cost eligible path (with a 20% safety margin across all constituent bottleneck links `< selected_tier_mbps`) whenever demand exceeds aggregate safe capacity across all candidate paths, escalate immediately (`<= 1.0s`) on further surges, and steer traffic onto the scaled path if needed.

**Independent Test**: Feed a traffic surge exceeding aggregate candidate safe capacity into `on_telemetry_cycle` / `PolicyEngine`, and verify minimum-cost path selection, `demand * 1.20` tier selection, atomic HTTP runner call across constituent `< tier` links only, immediate escalation on higher surges, steering sync onto `scaled_path_id`, and preserved baseline state on executor errors.

### Tests for User Story 1 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T010 [P] [US1] Write contract and runner integration tests for `POST /api/links/scale` (dynamic `node.intfs[port]` resolution, atomic batch rollback on partial link failure, explicit error on invalid `rate_mbps <= 0` or missing endpoint) in `tests/integration/test_scaling_orchestration_e2e.py`
- [X] T011 [P] [US1] Write unit tests for deduplicated aggregate safe capacity check (`sum(distinct_bottleneck_capacity * congestion_ratio)`, preventing double-counting on shared links), sub-aggregate `REROUTE`-first priority, minimum-cost scalable path selection (`sum((tier - link_base) * link_cost)` over `< tier` links while leaving `>= tier` core links untouched), tier capping at max tier, immediate upward escalation (`<= 1.0s`, zero upward cooldown), graceful non-crash when `candidate_paths` is empty or excluded by `down_links`, and fail-fast preservation on executor error in `tests/unit/test_dynamic_bandwidth_scaling.py`

### Implementation for User Story 1

- [X] T012 [US1] Implement `ScalingPolicyConfig` loading (fail-fast `KeyError`/`ValueError`) and `AutonomousPolicyEngine.evaluate_scaling(...)` scale-up and immediate upward escalation logic (`is_scaled == false` deduplicated aggregate safe capacity check across distinct bottleneck links vs `is_scaled == true` active tier breach check, `demand * (1.0 + safety_margin_ratio)` tier selection, deterministic tie-breaking by `base_delay_ms` then `default_path_id` then `str(path_id)`) in `backend_ai/decision/policy.py`
- [X] T013 [US1] Implement `_apply_auto_scaling_action` for `SCALE_UP` inside `on_telemetry_cycle` in `backend_ai/api/routes.py` to invoke `HttpMininetScalingExecutor`, verify `success == True` before updating `TopologyService.apply_scaled_link_capacities` and `ScalingState` (`FR-006`, `FR-010`), and steer/restore traffic onto `scaled_path_id` if `scaled_path_id != active_path_id` (`FR-007`)

**Checkpoint**: User Story 1 (Proactive Cost-Optimal Scale-Up & Escalation) is fully functional and independently testable.

---

## Phase 4: User Story 2 - Safe Hysteresis-Protected Scale-Down & Cost Recovery (Priority: P1)

**Goal**: Automatically revert all scaled constituent links back to their baseline capacities only after both `current_bandwidth` and `predicted_bandwidth` remain strictly below `60%` of baseline capacity continuously for `30.0` monotonic seconds, resetting immediately on any sample `>= 60%`.

**Independent Test**: Starting from a scaled-up state, feed samples `< baseline * 0.60` for `< 30.0s` (verify no revert), spike one sample `>= 60%` (verify monotonic timer resets to `0.0s`), then hold `< 60%` for `>= 30.0s` (verify all `scaled_links` revert cleanly to baseline capacity via runner and `TopologyService` restores baseline metrics).

### Tests for User Story 2 ⚠️

- [X] T014 [P] [US2] Add unit tests in `tests/unit/test_dynamic_bandwidth_scaling.py` covering `time.monotonic()` `30.0s` scale-down hysteresis (including `current_bw == 0.0` with `active_path_id == "IDLE"`), mid-window spike reset (`current_bw` or `predicted_bw >= baseline * scale_down_ratio`), and error preservation when revert fails
- [X] T015 [P] [US2] Add end-to-end scale-up -> 30s safe hold -> scale-down integration test (verifying `POST /api/links/scale` restores `baseline_capacity_mbps` across all `scaled_links`) in `tests/integration/test_scaling_orchestration_e2e.py`

### Implementation for User Story 2

- [X] T016 [US2] Implement `time.monotonic()` cooldown timer (`scale_down_since_monotonic`) and `SCALE_DOWN` decision evaluation (`max(current_bw, predicted_bw) < baseline_capacity_mbps * scale_down_ratio` held `>= scale_down_hold_sec`, resolving target path/links strictly from `ScalingState.scaled_path_id` and `ScalingState.scaled_links` even when `active_path_id == "IDLE"`) in `backend_ai/decision/policy.py`
- [X] T017 [US2] Extend `_apply_auto_scaling_action` in `backend_ai/api/routes.py` to execute `SCALE_DOWN` via `HttpMininetScalingExecutor` across `ScalingState.scaled_links`, clear `TopologyService` runtime overrides & `_PORT_CAPACITY_MAP`, and reset `ScalingState` only upon confirmed success

**Checkpoint**: User Stories 1 and 2 (full autonomous scale-up/scale-down lifecycle) work cleanly and pass all tests.

---

## Phase 5: User Story 3 - Runtime Capacity Synchronization & Operational Visibility (Priority: P2)

**Goal**: Keep `active_path_capacity_mbps`, `surge_threshold_mbps`, `available_paths`, and read-only `scaling_state` synchronized in telemetry snapshots (`REST` & `WebSocket`) and frontend NOC views, while safely pausing auto scaling and preserving scaled rates when switching out of `AUTO_AI`.

**Independent Test**: Trigger scaling, verify `GET /api/network/status` reflects `effective_capacity_mbps` and `scaling_state`, switch `mode` to `MANUAL` (verify scaling pauses and preserves active capacity without reverting), re-enable `AUTO_AI` (verify 30s recovery resumes), and run an arbitrary topology metadata swap test with zero code changes (`SC-004`).

### Tests for User Story 3 ⚠️

- [X] T018 [P] [US3] Add unit and integration tests in `tests/unit/test_dynamic_bandwidth_scaling.py` covering non-`AUTO_AI` (`MANUAL`) pause/resume behavior, `TelemetryService` snapshot capacity synchronization, and zero-code-modification scaling on an arbitrary Leaf-Spine/Ring topology (`SC-004`)
- [X] T019 [P] [US3] Add frontend unit tests verifying read-only `scaling_state` store/UI rendering (no manual scale buttons) in `frontend/src/__tests__/telemetryStore.test.ts`

### Implementation for User Story 3

- [X] T020 [US3] Expose read-only `scaling_state` (`ScalingStateInfo`) and live `effective_capacity_mbps` / derived `surge_threshold_mbps` in `TelemetryService` atomic snapshots (`backend_ai/services/telemetry_service.py`) and ensure `on_telemetry_cycle` pauses auto scaling and resets `scale_down_since_monotonic` when `mode != "AUTO_AI"` (`backend_ai/api/routes.py`)
- [X] T021 [P] [US3] Add read-only `ScalingStateInfo` interface and `scaling_state?: ScalingStateInfo` field to `NetworkStatusPayload` in `frontend/src/types/network.ts`
- [X] T022 [US3] Render read-only scaling status indicators (scaled tier vs baseline capacity, hold timer progress, and explicit error warning when `last_scaling_error` is non-null) in `frontend/src/components/common/MetricsCards.tsx` and `frontend/src/components/layout/StatusBanner.tsx` (depends on T021)

**Checkpoint**: All three user stories are independently functional, synchronized end-to-end, and observable read-only.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Final cross-component verification, dead-code hygiene, and quickstart validation (`Principles VIII, XI, XII, XIII`).

- [X] T023 [P] Run full backend validation & scaling test suite (`python -m pytest tests/ -k "scaling or topology_validator or policy" -v`) and verify zero hardcoded node/port/interface assumptions
- [ ] T024 [P] Run frontend test suite (`npm --prefix frontend test -- --run`) and TypeScript check to verify contract compatibility with `backend_ai/schemas.py`
- [ ] T025 Execute end-to-end verification steps in `specs/002-dynamic-bandwidth-scaling/quickstart.md` and audit all modified files for dead code and Principle VIII self-restraint compliance

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Starts immediately (`T001`, `T002` in parallel).
- **Foundational (Phase 2)**: Depends on Setup (`T003`..`T009`); **BLOCKS** all user stories.
- **User Story 1 (Phase 3 - P1 🎯 MVP)**: Starts after Phase 2 (`T010`–`T013`).
- **User Story 2 (Phase 4 - P1)**: Starts after Phase 2 and integrates with US1 scaling state (`T014`–`T017`).
- **User Story 3 (Phase 5 - P2)**: Starts after Phase 2 and synchronizes US1/US2 state into telemetry & UI (`T018`–`T022`).
- **Polish (Phase 6)**: Runs after US1, US2, and US3 complete (`T023`–`T025`).

### Within Each User Story

1. Write tests FIRST (`[P]` test tasks) and confirm they fail before writing implementation.
2. Implement policy/domain evaluation (`backend_ai/decision/policy.py`) before API orchestration (`backend_ai/api/routes.py`) and UI presentation (`frontend/`).
3. Verify checkpoint before moving to the next phase.

### Parallel Opportunities

- **Setup**: `T001` (`network/config.py`) and `T002` (`topology_metadata.json`) run in parallel.
- **Foundational**: `T003`, `T004`, `T005`, `T007`, `T009` touch distinct files and run in parallel before `T006` and `T008`.
- **Per-Story Tests**: `T010` & `T011` (US1), `T014` & `T015` (US2), `T018` & `T019` (US3) run in parallel.
- **Frontend & Backend Sync (US3)**: `T021` (`frontend/src/types/network.ts`) runs in parallel with `T020` (`telemetry_service.py` / `routes.py`).

---

## Parallel Example: User Story 1

```bash
# Run US1 test authoring in parallel:
Task: "T010 [P] [US1] Contract and runner integration tests in tests/integration/test_scaling_orchestration_e2e.py"
Task: "T011 [P] [US1] Unit tests for aggregate trigger, cost math, escalation in tests/unit/test_dynamic_bandwidth_scaling.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete **Phase 1 (Setup)** + **Phase 2 (Foundational)**.
2. Complete **Phase 3 (User Story 1)**: automated scale-up under aggregate saturation + immediate escalation + steering sync.
3. **STOP and VALIDATE**: Run `T010` & `T011` (`pytest`) to confirm MVP works independently.

### Incremental Delivery

1. Setup + Foundational -> Runner control & SSOT runtime capacity sync ready.
2. Add **US1** -> Test independently (Proactive Scale-Up MVP).
3. Add **US2** -> Test independently (30s Hysteresis Scale-Down & Cost Recovery).
4. Add **US3** -> Test independently (`MANUAL` pause/resume + Read-Only Telemetry/UI + Arbitrary Topology migration).
5. Run **Phase 6 (Polish)** -> Full test suites and `quickstart.md` validation.
