# Phase 0 Research: SDN AI NOC Web Rebuild

**Feature**: `001-noc-frontend-rebuild` | **Date**: 2026-12-19

## 1. Interactive Topology Graph Engine

- **Decision**: Use `@xyflow/react` (React Flow v12) with custom React node (`DeviceNode`) and custom SVG edge (`TrafficEdge`) components, paired with our existing topology-agnostic Zone & Tier auto-layout algorithm.
- **Rationale**:
  - `@xyflow/react` provides native pan, zoom in/out, fit-view, smooth node dragging, viewport controls, and React-rendered custom nodes out of the box—eliminating manual 2D canvas hit-testing (`getBoundingClientRect` math) and enabling crisp Tailwind-styled rounded-box device cards with `lucide-react` icons, status dots, and glowing borders.
  - React Flow's `BaseEdge` / SVG `<path>` lets us mount declarative `<animateMotion>` packet particles directly along edge paths and offset parallel edges cleanly via quadratic Bezier curves.
- **Alternatives Considered**:
  - *HTML5 Canvas 2D (`CanvasRenderingContext2D`)*: Currently in place (`TopologyCanvas.tsx`), requires custom hit-testing, lacks native drag-and-drop, and renders static circles rather than rich interactive UI cards.
  - *D3-force + raw SVG*: Good physics layout, but requires implementing zoom/pan, node dragging, selection, and viewport controls manually.

## 2. Parallel Physical Link Separation & Packet Flow Animation

- **Decision**:
  - Group edges by undirected node pair (`min(u, v) <-> max(u, v)`), compute an edge index and total count per pair, and apply symmetric quadratic Bezier curve offsets (`getCurvedEdgePath`) whenever `count > 1` so parallel physical links (Principle XI.7) never overlap.
  - Drive packet animation strictly from live backend data: render animated SVG `<circle>` particles along `<animateMotion>` only when an edge belongs to `active_flow_paths` with `current_traffic_mbps > 0` OR `link.current_traffic_mbps > 0` and `discovery_status !== 'DOWN'`. Pause/omit particles completely when network is `IDLE` (`0 Mbps`, `active_flow_paths = []`) or disconnected.
- **Rationale**:
  - Declarative SVG `<animateMotion>` runs smoothly at 60 FPS on the browser compositor without React re-render loops per animation frame, while edge/particle color and speed respond reactively to `is_congested`, `highlight_color`, and real utilization (`current_traffic_mbps / capacity`).
- **Alternatives Considered**:
  - *`requestAnimationFrame` JS loop mutating DOM/state*: Causes unnecessary JS CPU load and jitter during graph pan/zoom.

## 3. Topology-Agnostic Auto-Layout & Node Position Persistence

- **Decision**:
  - Compute initial `(x, y)` coordinates deterministically from `zones` (`order`) and `nodes` (`zone`, `tier`, `id`) using a multi-column Zone & Tier layout engine (zero hardcoded switch/host IDs, zero `'s'`-prefix checks, zero Multi-WAN assumptions).
  - Persist user-dragged `(x, y)` positions in browser `localStorage` under key `pbl4_topo_layout_v1_<topologyFingerprint>`, where `<topologyFingerprint>` is a deterministic hash/join of sorted `node.id` values from the current topology. Provide an explicit **"Reset Layout"** button that clears that key and re-applies automatic Zone & Tier coordinates.
- **Rationale**:
  - Satisfies FR-004 (Q2=A) and Principle XI (arbitrary topology compatibility): if the backend switches to a completely different topology, the fingerprint changes automatically so stale coordinates from an old topology never collide with a new one.
- **Alternatives Considered**:
  - *Dagre / ELKjs automatic graph layout*: Adds extra bundle weight and ignores logical `zone.order` grouping unless heavily customized; Zone & Tier column layout preserves logical network zones clearly while remaining 100% topology-agnostic.

## 4. Real-Time Data Transport (`WS /ws/telemetry` + REST Proxy)

- **Decision**:
  - Primary live telemetry stream via native browser `WebSocket` connecting to `NEXT_PUBLIC_WS_URL + "/ws/telemetry"` (implemented in `backend_ai/api/websocket.py`), sending `"ping"` heartbeats and receiving atomic `NetworkStatusResponse` snapshots every `TELEMETRY_POLL_INTERVAL_SEC` (0.5s), with exponential-backoff reconnection and explicit disconnection detection.
  - Topology graph polling (`GET /api/network/topology` every 2s, aligned with backend topology cache) and control mutations (`POST /api/network/control`) via stateless Next.js Route Handlers (`/api/network/*`) or direct `NEXT_PUBLIC_API_URL` calls, strictly propagating HTTP `400`, `500`, and `503` responses without fallback.
  - Require `BACKEND_URL`, `NEXT_PUBLIC_API_URL`, and `NEXT_PUBLIC_WS_URL` via `frontend/src/lib/config.ts` (fail-fast error when missing; zero `|| 'http://localhost:8000'` fallback).
- **Rationale**:
  - Eliminates redundant 1s REST polling for telemetry status, aligns with the backend's atomic snapshot Producer-Consumer architecture (`websocket.py`), and enforces Principle VIII (explicit error surfacing).
- **Alternatives Considered**:
  - *REST-only polling*: Higher HTTP overhead and slower reaction time compared to `/ws/telemetry`.

## 5. Theme System (Dark Mode Default + Light Mode)

- **Decision**: Use Tailwind `darkMode: 'class'` with semantic CSS custom properties (`--bg-canvas`, `--bg-panel`, `--bg-node`, `--text-primary`, `--border-subtle`, etc.) in `globals.css` and `tailwind.config.js` so Dark Mode (default) and Light Mode share clean token switches without `.light !important` override hacks.
- **Rationale**: Satisfies Q4=B (`FR-015`) cleanly while keeping `#0f172a` dark rounded-box node styling crisp in Dark Mode and high-contrast slate surfaces in Light Mode.
- **Alternatives Considered**:
  - *CSS `!important` overrides*: Fragile and hard to maintain across custom React Flow nodes/edges and Chart.js tooltips.

## 6. Device-Type Icon Mapping & Principle II Compliance

- **Decision**: Map `node.type` deterministically to `lucide-react` icons (`switch`, `core`, `wan`, `edge`, `access`, `aggregation`, `leaf`, `spine`, `gateway`, `router`, `firewall`, `lb`, `server`, `host`, `cloud`, `client`, `endpoint`, `workstation`, with a neutral fallback `Box` icon + warning badge only if an unknown type appears from unconfigured discovery). For `firewall` and `lb`, render an explicit OpenFlow capability note (`"OpenFlow Forwarding Switch — no stateful ACL/LB unless configured in controller"`) in tooltips and the Devices inventory table.
- **Rationale**: Satisfies Q3=A (`FR-003`) and Principle II without inspecting device names (`FR-014`, Principle XI.6).

## 7. Frontend Automated Testing Strategy

- **Decision**: Add `vitest` + `@testing-library/react` + `jsdom` (devDependencies) for unit/component testing of pure layout math, parallel edge offsetting, state store disconnect/idle/congested transitions, 5-tuple validation, and zero-fallback invariants—complemented by `npx tsc --noEmit`, `npm run lint`, `npm run build`, and live E2E manual/scripted verification against FastAPI + Ryu + Mininet.
- **Rationale**: Fast, lightweight unit tests inside `frontend/` ensure empty-state, disconnect-state, `AUTO_AI` lockouts, and Peak Port Load / adjacent link filtering are verified automatically on every change.
