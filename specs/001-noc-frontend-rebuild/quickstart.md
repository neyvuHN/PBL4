# Quickstart & Validation Guide: SDN AI NOC Web Rebuild

**Feature**: `001-noc-frontend-rebuild` | **Date**: 2026-12-19  
**Contracts**: [backend-api-contract.md](contracts/backend-api-contract.md) | **Data Model**: [data-model.md](data-model.md)

## 1. Prerequisites & Setup

1. Ensure `frontend/.env.local` defines all required environment variables (see `frontend/.env.example`):
   ```env
   BACKEND_URL=http://localhost:8000
   NEXT_PUBLIC_API_URL=http://localhost:8000
   NEXT_PUBLIC_WS_URL=ws://localhost:8000
   ```
2. Install frontend dependencies (including `@xyflow/react` and test tools once added in implementation):
   ```bash
   cd frontend
   npm install
   ```
3. Run static type-check, build, and frontend unit tests:
   ```bash
   cd frontend
   npx tsc --noEmit
   npm test
   npm run build
   ```

---

## 2. End-to-End Truthfulness Verification Scenarios

### Scenario A — Backend Offline (Zero Silent Fallback)
1. Start only the frontend (`cd frontend && npm run dev`) with FastAPI stopped.
2. Open `http://localhost:3000`.
3. **Expected**:
   - Global `BACKEND OFFLINE` banner is shown.
   - Metric cards display `N/A` (never synthetic `0.0` or sine-wave values).
   - Topology view shows explicit disconnected empty state (zero static fallback nodes/links).
   - Control actions (`AUTO_AI`/`MANUAL`, `REROUTE`, `RESTORE`, threshold save) are blocked/error clearly.
   - If Backend disconnects mid-session while running, the chart freezes previously measured samples with an explicit disconnection marker.

### Scenario B — Backend Online, SDN Controller Disconnected
1. Start FastAPI (`uvicorn backend_ai.main:app --port 8000`) without Ryu Controller.
2. **Expected**:
   - `CONTROLLER OFFLINE` banner is displayed; connected switches show `0`.
   - Topology displays empty/disconnected state or backend `warnings[]` verbatim—never fake `online` nodes.

### Scenario C — Live Mininet + Ryu Controller (Idle → Surge → Steering → Restore)
1. Start Ryu Controller (`ryu-manager controller/ryu_app.py`), Mininet (`sudo python3 topo_v1.py`), and FastAPI (`uvicorn backend_ai.main:app --port 8000`).
2. **Idle State**:
   - Verify rounded-box device cards show `Online` (green) with centered `node.type` icons and corner dots, zero packet animations, and `0.0 Mbps` / `IDLE`.
   - Drag nodes, test `Zoom In/Out/Fit`, reload page (positions persist), and click **Reset Layout** (auto-layout restores).
   - Click a switch node: confirm **Peak Port Load** and the full incident link list appear cleanly.
   - Switch to `MANUAL` in `AI & Traffic Control`, test `REROUTE` without 5-tuple $\rightarrow$ verify backend HTTP `400` error appears in alert & Event Console; test custom 5-tuple pre-install form.
3. **Active Traffic & Congestion**:
   - Run `iperf3` to generate traffic exceeding `surge_threshold_mbps`.
   - Verify real-time WebSocket updates chart/metrics, animated packets flow only along `active_flow_paths`, and congested link turns red via `link.is_congested` while node box borders remain strictly operational (`Online` green) and node inspection highlights the congested incident link.
   - Test `AUTO_AI` mode lockout (manual `REROUTE`/`RESTORE` disabled with prompt) and `MANUAL` mode steering (`REROUTE` to alternate path, verify parallel/steered edge animation updates, then `RESTORE`).

### Scenario D — Arbitrary Topology Substitution (Principle XI)
1. Point `TOPOLOGY_METADATA_PATH` to an alternate valid topology metadata file (different switch names, ring/leaf-spine layout, parallel links, $N$ paths).
2. Restart Mininet/Backend and refresh Frontend.
3. **Expected**: Zero code changes needed; zones, nodes, parallel curved links, candidate paths, and packet animations adapt automatically.
