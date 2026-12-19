# Tasks: SDN AI Network Operations Center (NOC) Web Rebuild

**Input**: Design documents from `/specs/001-noc-frontend-rebuild/`  
**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/backend-api-contract.md`, `quickstart.md`

**Tests**: Unit/component tests (`vitest` + `@testing-library/react`) are included per `plan.md` alongside full E2E verification scenarios in `quickstart.md`.

**Organization**: Tasks are grouped by user story (`US1`–`US5`) to enable independent implementation and testing of each increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps task to specific user story (`US1`, `US2`, `US3`, `US4`, `US5`)
- Exact file paths are included in every task description

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Install graph & test dependencies, enforce fail-fast environment config, and establish Dark/Light theme tokens

- [X] T001 Install `@xyflow/react`, `vitest`, `@vitejs/plugin-react`, `@testing-library/react`, `@testing-library/jest-dom`, and `jsdom` and add `"test": "vitest run"` script in `frontend/package.json`
- [X] T002 [P] Create Vitest configuration with `@/` path alias and `jsdom` test environment in `frontend/vitest.config.ts`
- [X] T003 [P] Verify `frontend/.env.example`, `frontend/.env.local`, and fail-fast environment getters (`getBackendUrl`, `getPublicApiUrl`, `getPublicWsUrl` throwing explicit `Error` when unset) in `frontend/src/lib/config.ts`
- [X] T004 [P] Configure Tailwind `darkMode: 'class'` and semantic CSS custom properties for Dark Mode (default) and Light Mode without `!important` overrides in `frontend/tailwind.config.js` and `frontend/src/app/globals.css`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core contracts, WebSocket/REST client, stateless proxies, and central telemetry/state hook required by all user stories

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete

- [X] T005 Extend TypeScript domain contracts and UI view models (`TopologyNode`, `TopologyLink`, `ActiveFlowPath`, `PathInfo`, `NetworkStatusPayload`, `PortStatusEvent`, `LinkProbeMetric`, `ChartSeriesPoint`, `UnifiedEventLogEntry` with `category: 'CONTROL' | 'PORT' | 'WARNING' | 'ERROR'`, `OperationalConnectionState`, `Custom5TupleMatch`, `NodePositionMap`) in `frontend/src/types/network.ts`
- [X] T006 [P] Upgrade REST + WebSocket client (`getStatus`, `getTopology`, `getPortEvents`, `getProbeMetrics`, `sendControl` surfacing HTTP `400`/`500`/`503` detail, and `connectTelemetrySocket` for `WS /ws/telemetry` with `"ping"`/`"pong"` heartbeat and bounded `1s -> 2s -> 5s` reconnect) in `frontend/src/services/networkService.ts`
- [X] T007 [P] Verify stateless Next.js proxy route handlers returning exact `400`/`500`/`503` statuses without silent fallbacks in `frontend/src/app/api/network/route.ts` and `frontend/src/app/api/network/topology/route.ts`
- [X] T008 Implement central NOC state hook `useNocTelemetry` managing the 5-state connection machine (`BACKEND_CONFIG_ERROR`, `BACKEND_OFFLINE`, `CONTROLLER_OFFLINE`, `LIVE_IDLE`, `LIVE_ACTIVE`), `120`-point `ChartSeriesPoint` buffer (freezing with `isDisconnectionMarker: true` on `BACKEND_OFFLINE`), `2s` topology polling, and `100`-entry deduplicated `UnifiedEventLogEntry` timeline (merging `port_events`, `topology.warnings`, and control actions/errors with Clear support) in `frontend/src/hooks/useNocTelemetry.ts`
- [X] T009 Write unit tests (depends on `T008`) for 5-state connection transitions, chart freeze-on-disconnect marker, empty-state handling (`null` metrics/top_flows), and event deduplication in `frontend/src/__tests__/telemetryStore.test.ts`

**Checkpoint**: Foundation ready — user story phases can proceed in priority order or parallel by team

---

## Phase 3: User Story 1 — Truthful Live Network Topology & Packet Flow Visualization (Priority: P1) 🎯 MVP

**Goal**: Render arbitrary discovered topologies using dark/light rounded-box `node.type` icon cards, parallel-safe curved links colored by `link.is_congested` / `DOWN` / `active_flow_paths`, real-data SVG packet flow animation, persistent node dragging with Reset Layout, and Peak Port Load + incident-link inspection

**Independent Test**: Verify against live/mocked payloads across Backend Offline, Controller Offline, Live `IDLE` (zero particle animation), and Live Active/Congested/Steered states (curved parallel links, `Online` green / `Offline` red / `Unconfigured` dashed amber node cards, `Peak Port Load` + incident links drawer on click)

### Tests for User Story 1

- [X] T010 [P] [US1] Write unit tests for Zone & Tier topology-agnostic layout across diverse topology fixtures (Leaf-Spine, Ring/Mesh, and a large synthetic graph with `>= 35` nodes and `>= 50` links verifying zero coordinate overlap for `SC-003`/`SC-004`), `localStorage` layout persistence/reset keyed by `pbl4_topo_layout_v1_<fingerprint>`, parallel undirected link offset calculation, and node incident-link filtering (`source === node.id || target === node.id`) in `frontend/src/__tests__/layoutEngine.test.ts`

### Implementation for User Story 1

- [X] T011 [P] [US1] Create deterministic `node.type` to `lucide-react` icon mapping and Principle II OpenFlow forwarding switch capability disclosure metadata (`firewall`, `lb`) in `frontend/src/components/topology/deviceIcons.ts`
- [X] T012 [P] [US1] Implement topology-agnostic Zone & Tier auto-layout (`computeZoneTierLayout`), topology fingerprint helper, `localStorage` save/load/reset helpers, and parallel physical link Bezier curve offset grouping (`groupParallelLinks`) in `frontend/src/components/topology/layoutEngine.ts`
- [X] T013 [P] [US1] Build custom React Flow `DeviceNode` component rendering rounded-box card (`#0f172a` dark / crisp light token), centered `node.type` icon, upper-right corner status dot, border strictly reflecting `Online` (green), `Offline` (red), or `Unconfigured` (dashed amber), and device label below (never changing node color on congestion) in `frontend/src/components/topology/DeviceNode.tsx`
- [X] T014 [P] [US1] Build custom React Flow `TrafficEdge` SVG component rendering symmetric curved parallel links, styling strictly by `discovery_status === 'DOWN'`, `is_unconfigured`/`FALLBACK_DEFAULT`, authoritative `link.is_congested`, and `active_flow_paths` `highlight_color`, with `<animateMotion>` packet particles active strictly when `current_traffic_mbps > 0` or flow is active with traffic `> 0` (static when `IDLE` or `DOWN`) in `frontend/src/components/topology/TrafficEdge.tsx`
- [X] T015 [P] [US1] Build `NodeInspectorDrawer` component displaying selected node attributes (`id`, `dpid`, `ip`, `mac`, `zone`), Principle II capability disclosure for `firewall`/`lb`, **Peak Port Load** (`load_percent` labeled as highest incident port load for reference), and full incident links table (`source === node.id || target === node.id`) with capacity, measured traffic, `%` load, RTT, loss, and `is_congested`/`DOWN` state in `frontend/src/components/topology/NodeInspectorDrawer.tsx`
- [X] T016 [US1] Build interactive `@xyflow/react` container `TopologyMap` integrating `DeviceNode`, `TrafficEdge`, zone header overlays, `Zoom In` / `Zoom Out` / `Fit View` / `Reset Layout` controls, hover tooltip, compact Legend, explicit empty/disconnected states, and `NodeInspectorDrawer` on node click in `frontend/src/components/topology/TopologyMap.tsx`
- [X] T017 [US1] Delete superseded legacy 2D Canvas topology files (`frontend/src/components/TopologyCanvas.tsx`, `frontend/src/components/topology/canvasRenderer.ts`, `frontend/src/components/topology/NodeTooltip.tsx`, `frontend/src/components/topology/TopologyLegend.tsx`, `frontend/src/components/topology/types.ts`) after `TopologyMap` integration per Principle XII

**Checkpoint**: User Story 1 (`TopologyMap` MVP) is independently functional and testable

---

## Phase 4: User Story 2 — Honest Connectivity & Real-Time Telemetry Monitoring (Priority: P1)

**Goal**: Surface explicit connectivity banners, truthful `'N/A'` metric cards when disconnected, and real-time Chart.js bandwidth/forecast plotting that freezes cleanly on backend disconnect

**Independent Test**: Toggle Backend and Ryu Controller off/on while observing `StatusBanner`, `MetricsCards`, and `TrafficChart`—verifying explicit offline banners, `'N/A'` placeholders, zero fabricated waves, and chart freeze marker on mid-session disconnect

- [X] T018 [P] [US2] Build `StatusBanner` displaying explicit alerts for `BACKEND_CONFIG_ERROR`, `BACKEND_OFFLINE`, `CONTROLLER_OFFLINE`, and `topology.warnings[]` in `frontend/src/components/layout/StatusBanner.tsx`
- [X] T019 [P] [US2] Rebuild `MetricsCards` displaying `current_bandwidth`, `predicted_bandwidth` (T+5s) with `has_ai_checkpoint` state, and `latency_ms` / `packet_loss` showing `'N/A'` when null or disconnected (zero hardcoded packet-loss/confidence values) in `frontend/src/components/common/MetricsCards.tsx`
- [X] T020 [P] [US2] Rebuild `TrafficChart` plotting `actualBandwidth`, `predictedBandwidth`, and `thresholdMbps` from `ChartSeriesPoint[]` with Chart.js Theme-aware styling and visual disconnection freeze marker when `isDisconnectionMarker` is true in `frontend/src/components/common/TrafficChart.tsx`

**Checkpoint**: User Stories 1 & 2 deliver truthful live monitoring and topology visualization

---

## Phase 5: User Story 3 — Autonomous & Manual Traffic Engineering (Priority: P2)

**Goal**: Provide dynamic path discovery controls, `AUTO_AI` / `MANUAL` switching (locking manual steering when `AUTO_AI` is active), active flow selection + custom 5-tuple entry when `IDLE`, threshold adjustment, and explicit HTTP `400`/`503` error surfacing

**Independent Test**: Switch `AUTO_AI`/`MANUAL`, verify manual `REROUTE`/`RESTORE` buttons disable under `AUTO_AI`, trigger `REROUTE` in `MANUAL` with selected `top_flows` item and with custom 5-tuple while `IDLE`, verify HTTP `400` surfaced when criteria missing, and adjust `surge_threshold_ratio` via Settings

### Tests for User Story 3

- [X] T021 [P] [US3] Write unit tests for `AUTO_AI` lockout of manual `REROUTE`/`RESTORE`, `Custom5TupleMatch` IPv4/port validation & `match_fields` serialization, and explicit HTTP `400` error logging in `frontend/src/__tests__/trafficControl.test.ts`

### Implementation for User Story 3

- [X] T022 [P] [US3] Build `AiTrafficControlView` (depends on `T020` `TrafficChart`) displaying AI checkpoint readiness, forecast chart, `AUTO_AI` / `MANUAL` mode toggle, dynamic `available_paths` selector (`PathInfo[]` with capacity/delay/OSPF cost, zero `PRIMARY`/`BACKUP` strings), `top_flows` selector + toggleable `Custom5TupleMatch` form for `IDLE` pre-install, and `REROUTE` / `RESTORE` buttons (disabled with explicit English prompt `"Switch to MANUAL mode to perform manual steering."` when `mode === 'AUTO_AI'`) in `frontend/src/components/control/AiTrafficControlView.tsx`
- [X] T023 [P] [US3] Rebuild `SettingsModal` in `frontend/src/components/common/SettingsModal.tsx` to configure `surge_threshold_ratio` within `[0.1, 1.0]` (`10%–100%`), disable saving when disconnected, and display backend HTTP `400` validation rejections
- [X] T024 [US3] Wire `setMode`, `rerouteFlow`, `restoreDefault`, and `setThresholdRatio` actions in `frontend/src/hooks/useNocTelemetry.ts` (extending `T008` sequentially) to append `CONTROL`/`ERROR` entries to `UnifiedEventLogEntry[]` and immediately trigger topology/status sync

**Checkpoint**: User Story 3 enables full topology-agnostic manual & AI traffic steering

---

## Phase 6: User Story 4 — AI Forecasting Transparency, Device Inventory & Live Diagnostics (Priority: P2)

**Goal**: Provide searchable/zone-filterable device and link tables (with Peak Port Load, Principle II disclosure, and active probe RTT/loss), `OFPT_PORT_STATUS` feed, and unified filterable Event Console

**Independent Test**: Search/filter discovered devices by name/IP/MAC/DPID/zone, inspect Peak Port Load and link RTT/loss metrics, verify `port_events` and warnings populate the unified Event Console with category filters and Clear action

- [X] T025 [P] [US4] Build `DevicesDiagnosticsView` with searchable & zone-filterable discovered Devices table (showing `Peak Port Load` and Principle II forwarding disclosure for `firewall`/`lb`), Physical Links table (`capacity`, `current_traffic_mbps`, `rtt_ms`, `loss_pct` from `active_probe_links`, `is_congested`, `discovery_status`), and `OFPT_PORT_STATUS` events list in `frontend/src/components/diagnostics/DevicesDiagnosticsView.tsx`
- [X] T026 [P] [US4] Rebuild `EventConsole` displaying the `100`-entry `UnifiedEventLogEntry` timeline with category filter (`ALL`, `CONTROL`, `PORT`, `WARNING`, `ERROR`), text filter, and Clear button in `frontend/src/components/common/EventConsole.tsx`
- [X] T027 [US4] Delete superseded legacy UI view files (`frontend/src/components/AiPredictionView.tsx`, `frontend/src/components/DeviceHeatmap.tsx`, `frontend/src/components/DeviceInventoryView.tsx`, `frontend/src/components/TrafficEngineeringView.tsx`, `frontend/src/components/MetricsCards.tsx`, `frontend/src/components/TrafficChart.tsx`, `frontend/src/components/EventConsole.tsx`, `frontend/src/components/SettingsModal.tsx`, `frontend/src/components/Header.tsx`) once replaced in new subdirectories per Principle XII

**Checkpoint**: User Story 4 completes full inventory, active probing, and audit console diagnostics

---

## Phase 7: User Story 5 — Workspace Navigation & Information Architecture (Priority: P3)

**Goal**: Deliver the 4-view NOC workspace shell (`Dashboard`, `Topology Map`, `AI & Traffic Control`, `Devices & Diagnostics`) + `Settings` modal with seamless Dark/Light theme switching

**Independent Test**: Switch across all 4 tabs, open `Settings`, toggle Dark/Light mode (`pbl4_theme`), and confirm zero broken links, zero dead tabs, and consistent high contrast

- [X] T028 [P] [US5] Build left-sidebar navigation `TopNavBar` with 4 primary workspace tabs (`Dashboard`, `Topology Map`, `AI & Traffic Control`, `Devices & Diagnostics`), live connectivity badge, `AUTO_AI`/`MANUAL` & `routing_state` pills, Dark/Light theme switcher, and `Settings` trigger in `frontend/src/components/layout/TopNavBar.tsx`
- [X] T029 [US5] Assemble the uncluttered 4-view NOC shell (Sidebar + `Dashboard` with `MetricsCards` + Topology summary + `TrafficChart` + `EventConsole`; dedicated full-viewport `Topology Map`; `AI & Traffic Control`; `Devices & Diagnostics`; and `SettingsModal`) in `frontend/src/app/page.tsx` and update root metadata in `frontend/src/app/layout.tsx`
- [X] T030 [US5] Refine Dark & Light theme contrast tokens and React Flow control/minimap styling in `frontend/src/app/globals.css` (extending `T004` sequentially)

**Checkpoint**: All 5 user stories are integrated into the cohesive 4-view Web NOC application

---

## Phase 8: Polish & Cross-Cutting Verification

**Purpose**: Verify Constitutional compliance, static type/lint/test/build checks, and end-to-end scenario truthfulness

- [X] T031 [P] Run full `frontend/src/` compliance scan verifying zero hardcoded topologies/IDs, zero `'s'`-prefix parsing, zero `PRIMARY`/`BACKUP`, zero silent catches, and zero dead files (Principles VIII–XIII)
- [X] T032 Run `cd frontend && npx tsc --noEmit && npm run lint && npm test && npm run build` and fix any issues until all checks pass cleanly
- [ ] T033 Execute live verification Scenarios A, B, C, and D documented in `specs/001-noc-frontend-rebuild/quickstart.md` against FastAPI + Ryu + Mininet, and confirm smooth interactive pan/zoom/drag under a `>= 35`-node / `>= 50`-link topology (`SC-003`)
- [X] T034 [P] Update remediation status note in `docs/TH lỗi hard_FRONTEND WEB NOC (PRESENTATION LAYER).md` referencing the completed clean frontend rebuild

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Starts immediately — blocks Foundational (Phase 2)
- **Foundational (Phase 2)**: Depends on Setup — BLOCKS all user stories (`US1`–`US5`)
- **User Story 1 (Phase 3 — P1 MVP)**: Depends on Foundational — independent of `US2`–`US5`
- **User Story 2 (Phase 4 — P1)**: Depends on Foundational — independent of `US1`
- **User Story 3 (Phase 5 — P2)**: Depends on Foundational and `T020` (`TrafficChart` from `US2`)
- **User Story 4 (Phase 6 — P2)**: Depends on Foundational — independent of `US1`–`US3`
- **User Story 5 (Phase 7 — P3)**: Integrates views from `US1`–`US4` into `frontend/src/app/page.tsx`
- **Polish (Phase 8)**: Depends on all user stories (`US1`–`US5`)

### Parallel Opportunities

- Phase 1: `T002`, `T003`, `T004` run in parallel after `T001`
- Phase 2: `T006`, `T007` run in parallel with/after `T005`; `T009` runs sequentially after `T008`
- Phase 3 (`US1`): `T010`, `T011`, `T012`, `T013`, `T014`, `T015` can all be developed in parallel before wiring `T016` and purging legacy files in `T017`
- Phase 4 (`US2`): `T018`, `T019`, `T020` all run in parallel
- Phase 5 (`US3`): `T021`, `T022` (once `T020` completes), `T023` run in parallel before `T024`
- Phase 6 (`US4`): `T025`, `T026` run in parallel before cleanup `T027`

---

## Parallel Example: User Story 1 (`TopologyMap`)

```bash
# Launch US1 independent building blocks together:
Task: "T010 [P] [US1] Layout/parallel-link/incident-link unit tests in frontend/src/__tests__/layoutEngine.test.ts"
Task: "T011 [P] [US1] Device-type icon mapping in frontend/src/components/topology/deviceIcons.ts"
Task: "T012 [P] [US1] Zone/Tier layout & parallel link grouping in frontend/src/components/topology/layoutEngine.ts"
Task: "T013 [P] [US1] Custom DeviceNode rounded-box card in frontend/src/components/topology/DeviceNode.tsx"
Task: "T014 [P] [US1] Custom TrafficEdge parallel SVG edge & packet flow in frontend/src/components/topology/TrafficEdge.tsx"
Task: "T015 [P] [US1] NodeInspectorDrawer (Peak Port Load + incident links) in frontend/src/components/topology/NodeInspectorDrawer.tsx"
```

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 2)

1. Complete Phase 1 (Setup) + Phase 2 (Foundational)
2. Complete Phase 3 (`US1`: Interactive `@xyflow/react` `TopologyMap` with rounded-box `DeviceNode`, `TrafficEdge`, and `NodeInspectorDrawer`)
3. Complete Phase 4 (`US2`: `StatusBanner`, `MetricsCards`, `TrafficChart` with freeze-on-disconnect)
4. Validate `US1` + `US2` independently before moving to `US3`–`US5`

### Incremental Delivery

1. Setup + Foundational $\rightarrow$ Real-time WS + REST proxy + state machine ready
2. Add `US1` (`TopologyMap`) $\rightarrow$ Core visual topology & packet animation ready
3. Add `US2` (Monitoring) $\rightarrow$ Honest telemetry & disconnect handling ready
4. Add `US3` (Traffic Engineering) $\rightarrow$ Dynamic steering & `AUTO_AI` lockout ready
5. Add `US4` (Diagnostics & Unified Events) + `US5` (4-View Workspace Shell + Dual Theme) $\rightarrow$ Full feature complete
6. Run Phase 8 (Compliance scan, `tsc`/`lint`/`test`/`build`, and 4-scenario live E2E validation)
