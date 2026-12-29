# Implementation Plan: SDN AI Network Operations Center (NOC) Web Rebuild

**Branch**: `001-noc-frontend-rebuild` | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)  
**Input**: Feature specification from `specs/001-noc-frontend-rebuild/spec.md`

## Summary

Rebuild the Next.js Web NOC frontend cleanly as a **100% pure presentation consumer** of the FastAPI SDN AI Orchestrator backend (`backend_ai`), strictly eliminating all hardcoding, mock data, silent fallbacks, and topology assumptions. The rebuilt interface adopts React Flow (`@xyflow/react`) to render dark rounded-box device cards (with centered `node.type` icons, corner status indicator dots, and labels underneath), parallel-safe curved links driven by authoritative `link.is_congested`, data-driven SVG packet animations strictly along active flows/traffic, Peak Port Load + incident-link inspection, WebSocket `/ws/telemetry` live streaming with chart freeze-on-disconnect, unified event logging, and four cohesive workspace views (`Dashboard`, `Topology Map`, `AI & Traffic Control`, `Devices & Diagnostics`) plus `Settings`, supporting both Dark Mode (default) and Light Mode.

## Technical Context

**Language/Version**: TypeScript 5.6, React 18.3, Next.js 14.2 (App Router)  
**Primary Dependencies**: `@xyflow/react` (interactive node/edge graph, to be installed), `lucide-react` (device/UI icons), `chart.js` & `react-chartjs-2` (time-series charts), `tailwindcss` 3.4, `clsx`, `tailwind-merge`  
**Storage**: Browser `localStorage` strictly for UI preferences (`pbl4_theme`) and user-dragged node positions keyed by topology fingerprint (`pbl4_topo_layout_v1_<fingerprint>`); zero persisted mock network state  
**Testing**: `vitest` + `@testing-library/react` + `jsdom` (unit & component verification), `npx tsc --noEmit`, `npm run lint`, `npm run build`, plus live 4-scenario verification in `quickstart.md`  
**Target Platform**: Modern desktop/laptop web browsers (`Chrome`/`Firefox`/`Edge`) connecting to FastAPI Backend (Linux host)  
**Project Type**: Web application frontend (`frontend/` inside the 5-module PBL4 workspace; backend `backend_ai/` already exposes all required endpoints)  
**Performance Goals**: Interactive pan/zoom/drag at 60 FPS for topologies $\ge$ 35 nodes and $\ge$ 50 links; reflect live WebSocket telemetry updates within 1–2s  
**Constraints**: Zero hardcoded topologies/IDs/capacities/thresholds; zero silent fallbacks; zero mock data; strict compliance with Constitution Principles II and VIII–XIII  
**Scale/Scope**: 4 primary views (`Dashboard`, `Topology Map`, `AI & Traffic Control`, `Devices & Diagnostics`) + `Settings` modal; arbitrary topology scale ($N \ge 1$ candidate paths, parallel links, multi-zone graphs)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

- **Principle II (Topology Truthfulness & Device Capability Discipline)**: **PASS**. Device icons map strictly from `node.type`, and logical switch subtypes (`firewall`, `lb`) explicitly disclose in tooltips and the Devices table that they operate as OpenFlow forwarding switches unless stateful packet filtering/LB is implemented in the controller. Node cards reflect operational/metadata state only (`Online`, `Offline`, `Unconfigured`), never fabricating device-wide congestion; congestion is represented strictly on `TopologyLink` via `link.is_congested`, while `node.load_percent` is labeled **Peak Port Load** alongside the incident-link list on inspection.
- **Principle VIII (No Hardcoding, Silent Fallbacks & Mock Data)**: **PASS**. `frontend/src/lib/config.ts` fails fast when `BACKEND_URL`, `NEXT_PUBLIC_API_URL`, or `NEXT_PUBLIC_WS_URL` is missing (zero `localhost` fallback). All API proxies propagate `400`/`500`/`503` explicitly. When Backend or Controller is offline, metrics display `N/A`, topology shows explicit empty/error state, and the chart freezes with a disconnection marker rather than generating synthetic data. All catch blocks log explicitly (`console.error`/`console.warn`) and surface errors to the operator.
- **Principle IX (Cross-Component Impact & Empty-State Discipline)**: **PASS**. Every component handles `status === null`, `topology === null`, `available_paths === []`, `top_flows === []`, and nullable `latency_ms`/`packet_loss`/`load_percent` cleanly without division-by-zero or unhandled exceptions.
- **Principle X (SSOT Architecture Discipline)**: **PASS**. All topology metadata, link capacities, congestion flags, and thresholds originate strictly from FastAPI (`backend_ai/config/topology_metadata.json` + Ryu live telemetry).
- **Principle XI (Topology-Agnostic Zero-Code-Modification)**: **PASS**. Zero hardcoded switch IDs (`s12`, `s16`, `s17`), zero `'s'`-prefix parsing, zero binary `PRIMARY`/`BACKUP` assumptions, zero Multi-WAN domain framing. Switch vs. endpoint distinction uses structural `Boolean(node.dpid)`. Candidate paths render dynamically from `available_paths[]`. Parallel physical links between the same node pair offset symmetrically via Bezier curves.
- **Principle XII (Dead Code Elimination)**: **PASS**. Legacy `CanvasRenderingContext2D` rendering code (`TopologyCanvas.tsx`, `canvasRenderer.ts`, `NodeTooltip.tsx`, `TopologyLegend.tsx`) and unused helpers will be completely replaced and purged as `@xyflow/react` components take over—leaving zero orphaned files.
- **Principle XIII (Frontend Presentation Decoupling & SSOT Isolation)**: **PASS**. All changes are confined strictly to `frontend/` as a pure presentation consumer of `backend_ai/schemas.py`, `routes.py`, and `websocket.py` with zero backend logic modifications.

## Project Structure

### Documentation (this feature)

```text
specs/001-noc-frontend-rebuild/
├── plan.md                             # This file (/speckit-plan output)
├── research.md                         # Phase 0 research decisions
├── data-model.md                       # Phase 1 entities, state machine, view models
├── quickstart.md                       # Phase 1 validation & 4-scenario verification guide
└── contracts/
    └── backend-api-contract.md         # REST & WebSocket interface contracts
```

### Source Code (`frontend/`)

```text
frontend/
├── .env.example                        # Required env var template (BACKEND_URL, NEXT_PUBLIC_API_URL, NEXT_PUBLIC_WS_URL)
├── .env.local                          # Local runtime env configuration (gitignored)
├── package.json                        # Adds @xyflow/react + vitest/@testing-library/react/jsdom
├── tailwind.config.js                  # Semantic Dark/Light CSS variable theme bindings
├── vitest.config.ts                    # Unit/component test runner configuration
└── src/
    ├── app/
    │   ├── layout.tsx                  # Root HTML shell & metadata
    │   ├── globals.css                 # Dedicated Dark (default) & Light theme CSS tokens + React Flow styling
    │   ├── page.tsx                    # 4-view NOC Shell (Dashboard, Topology Map, AI & Traffic Control, Devices & Diagnostics) + Settings modal
    │   └── api/
    │       └── network/
    │           ├── route.ts            # Stateless proxy for /status, /topology, /control (explicit 400/500/503)
    │           └── topology/
    │               └── route.ts        # Stateless proxy for /api/network/topology
    ├── lib/
    │   └── config.ts                   # Fail-fast env reader (no hardcoded URL fallback)
    ├── types/
    │   └── network.ts                  # Pure TypeScript contracts matching backend_ai/schemas.py + UI view models
    ├── services/
    │   └── networkService.ts           # Typed REST & WS /ws/telemetry client (heartbeat + reconnect)
    ├── hooks/
    │   └── useNocTelemetry.ts          # Real-time WS stream, 2s topology refresh, frozen chart buffer, deduplicated Event Console
    ├── components/
    │   ├── layout/
    │   │   ├── TopNavBar.tsx           # 4-view switcher, live connectivity pills, mode/routing badges, theme toggle, settings button
    │   │   └── StatusBanner.tsx        # Explicit banners for Config Error, Backend Offline, Controller Offline
    │   ├── common/
    │   │   ├── MetricsCards.tsx        # Current BW, AI Forecast (T+5s), Latency & Packet Loss ('N/A' when absent)
    │   │   ├── TrafficChart.tsx        # Chart.js Actual vs Predicted vs Threshold with disconnection freeze marker
    │   │   ├── EventConsole.tsx        # Unified timeline (Port Events + Warnings + Control/Error logs), category filter & Clear
    │   │   └── SettingsModal.tsx       # Threshold ratio configuration (bounds validated by backend)
    │   ├── topology/
    │   │   ├── TopologyMap.tsx         # React Flow canvas, Zone labels, Zoom/Fit/Reset Layout controls, Legend, Node/Link Inspector
    │   │   ├── DeviceNode.tsx          # Dark/Light rounded-box card, centered node.type icon, corner status dot, label underneath
    │   │   ├── TrafficEdge.tsx         # Parallel-link curved SVG edge, link.is_congested/DOWN styling, active SVG packet animation
    │   │   ├── NodeInspectorDrawer.tsx # Selected node identity, Peak Port Load, incident links table, Principle II note
    │   │   ├── deviceIcons.ts          # Deterministic node.type -> Lucide icon & Principle II capability metadata
    │   │   └── layoutEngine.ts         # Topology-agnostic Zone & Tier layout + localStorage persistence by fingerprint
    │   ├── control/
    │   │   └── AiTrafficControlView.tsx # AI readiness, forecast chart, AUTO_AI/MANUAL toggle, dynamic paths, top_flows + 5-tuple form
    │   └── diagnostics/
    │       └── DevicesDiagnosticsView.tsx # Searchable/filterable Devices (Peak Port Load + Principle II), Links (RTT/Loss), Port Events
    └── __tests__/
        ├── layoutEngine.test.ts        # Topology-agnostic layout, parallel edge grouping, fingerprint persistence
        ├── telemetryStore.test.ts      # Disconnect chart freeze, event deduplication, empty-state handling
        └── trafficControl.test.ts      # AUTO_AI manual lockout, 5-tuple serialization, Peak Port Load & incident links filter
```

**Structure Decision**: Clean modular Web Frontend structure inside `frontend/src/` organized by operational domain (`layout`, `common`, `topology`, `control`, `diagnostics`, `hooks`, `services`, `types`). Replaces all legacy 2D Canvas files (`TopologyCanvas.tsx`, `canvasRenderer.ts`, `NodeTooltip.tsx`, `TopologyLegend.tsx`) cleanly during implementation so zero dead code remains.

## Post-Design Constitution Check

Re-verified against `research.md`, `data-model.md`, `contracts/backend-api-contract.md`, and `quickstart.md`:
- All 15 Functional Requirements (`FR-001`–`FR-015`) and all 5 Success Criteria (`SC-001`–`SC-005`) map directly to dedicated modules and automated/E2E verification steps.
- Zero Constitutional violations detected; Complexity Tracking table remains empty.

## Complexity Tracking

> No Constitution violations; no special deviations required.
