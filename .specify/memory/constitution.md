<!--
Sync Impact Report
- Version change: 1.10.0 -> 1.11.0
- Modified principles:
  - Updated Section XIII: Frontend Presentation Decoupling & SSOT Isolation (NON-NEGOTIABLE) — Lifted the temporary exemption on `frontend/`; `frontend/` is now in active scope under Principles VIII, IX, X, XI, and XII while preserving strict SSOT Isolation and layer decoupling from backend/SDN/controller invariants.
  - Updated Governance scope to include `frontend/`.
- Added sections: None
- Removed sections: Temporary exemption on `frontend/` mock/display fallbacks.
- Follow-up TODOs: Design and rebuild `frontend/` UI cleanly as a pure presentation consumer (Spec-Kit specification, React Flow topology UI, and 3-scenario E2E verification).
-->
# PBL4 SDN AI Network Orchestrator Constitution

## Core Principles

### I. Separation of Scenario Definition and Routing (NON-NEGOTIABLE)
Scenario definitions in `scenarios/` and the Scenario Engine MUST describe only workload inputs
(`source`, `destination`, start offset, duration, rate, protocol, concurrent session count, or
physical link/node fault events). Scripts and JSON scenarios MUST NOT hardcode or force
intermediate switch paths; actual forwarding paths MUST be resolved dynamically by the SDN
Controller (OpenFlow rules) and Orchestration Engine.
Rationale: Hardcoding paths in the traffic generator masks real SDN routing bugs and invalidates
orchestration benchmarks.

### II. Topology Truthfulness & Device Capability Discipline
Before authoring any scenario that assumes multiple flows share a bottleneck, contributors MUST
verify physical links, ports, and capacities against `network/topo_v1.py` and
`backend_ai/config/topology_metadata.json` (e.g., DMZ-to-Web traffic does not cross WAN;
Branch A-to-Branch B bridges directly across WAN switches without entering Core; HQ-to-DC runs
over 1 Gbps Core links). Scenarios MUST NOT assume logical labels (`Firewall`, `Load Balancer`,
`Edge Router`) perform packet filtering or load balancing unless actually implemented in the
SDN/OpenFlow layer, and each scenario MUST document assumed versus active device behavior.
Rationale: Prevents impossible test assertions and keeps simulations faithful to the real testbed.

### III. Orchestration-First Scope
The scenario suite and simulation scripts MUST focus exclusively on traffic monitoring, AI
forecasting, and resource orchestration across the five approved test groups. Cybersecurity
scenarios (port scanning, firewall ACL enforcement, VPN authentication, malware propagation,
and L2 broadcast-storm attacks) MUST NOT be included in the orchestration simulation suite.
Rationale: Keeps the benchmark suite tightly aligned with PBL4 resource-orchestration goals.

### IV. Controlled Randomness & Strict Reproducibility
Scenarios MUST NOT merely cycle statically across fixed preset states. Flow arrival times,
durations, bitrates, protocols, `source-destination` pairs, and concurrent session counts MUST
support bounded, controlled randomization per phase so repeated runs (e.g., peak hour) produce
realistic variation. Every Scenario Engine run MUST accept an explicit random `seed` and log the
active `seed` at startup so any execution can be replayed identically.
Rationale: Realistic variability stress-tests orchestration robustness while deterministic seeds
enable root-cause debugging and fair before/after comparisons.

### V. Telemetry Timing, Protocol & Traffic-Generator Alignment
Every timeline scenario MUST align with system observation windows (`0.5s` polling, `2.0s` topology
cache, `20`-sample AI sequence window) and OpenFlow timeouts (`idle_timeout=60s`,
`hard_timeout=120s` in `controller/flow_manager.py`): scenarios MUST include Warm-up, sustained
active phases (except explicit micro-burst blind-spot tests), and Cooldown phases to verify
`RESTORE`. Multi-client `iperf3` flows targeting the same server MUST allocate distinct ports (or
use a multi-connection receiver) to prevent false `"server is busy"` failures, and concurrent
processes MUST stay within VM CPU limits to avoid artificial latency. Scenarios MUST distinguish
**TCP** (rate adapts to loss and RTT shifts) from **UDP** (constant-rate stress and loss tests).
Rationale: Eliminates measurement artifacts, tool-level contention, and false latency spikes.

### VI. Scoped Bottleneck Measurement & Live Execution Prerequisites
When concurrent traffic includes non-WAN segments (e.g., `HR -> File Server` on 1 Gbps Core or
`External -> Web` on 100 Mbps DMZ), monitoring and policy evaluation MUST scope utilization to
the target link/port capacity rather than comparing global max switch throughput against the
50 Mbps WAN threshold (`42.5 Mbps`), preventing false WAN reroutes. Live Mininet scenarios
traversing `s10`-`s17` or exceeding `120s` MUST ensure hex/decimal DPID consistency in
`controller/ryu_app.py` and proactive flow-rule renewal before `hard_timeout` expiry.
Rationale: Fixes real integration hazards before multi-flow scenarios run against live OVS/Ryu.

### VII. Clean Lifecycle, Idempotency & Quantitative Benchmarking
Before starting and upon exiting any scenario run (including `Ctrl+C` interruption), the Scenario
Engine MUST terminate all spawned traffic-generator processes and confirm residual port traffic
returns to baseline (`0 Mbps`) so no phantom traffic contaminates subsequent runs. Every run MUST
output quantitative benchmark metrics: reroute reaction time, total path switches (route-flapping
check), congestion duration (`>= 85%` utilization), average and P95 latency, and packet-loss rate.
Rationale: Guarantees clean test isolation and objective evaluation of orchestration improvements.

### VIII. Absolute Prohibition of Hardcoding, Silent Fallbacks & Mock Data (NON-NEGOTIABLE)
1. **No Hardcoding**: IP/MAC addresses, DPIDs, switch ports, link capacities, network topologies,
   thresholds, and flow paths MUST NOT be hardcoded in application logic, services, or controllers.
   All values must be dynamically discovered or read directly from the authoritative configuration files
   (`network/topo_v1.py`, `backend_ai/config/topology_metadata.json`, `network/config.py`).
2. **No Silent Fallback**: Under no circumstances should components swallow exceptions, catch-all errors
   to return fake defaults, or silently substitute missing live data/endpoints with fallback static values.
   Errors MUST be explicitly logged and surfaced to the caller/user.
3. **No Mock Data**: Mocking, stubbing, or synthesizing fake metric data (whether in the backend, SDN
   controller, or frontend) is strictly banned unless explicitly requested by the user prompt.
4. **Mandatory Notification & Code Tagging**: If a hardcoded value, fallback, or mock data is ever
   strictly required or explicitly requested by the user, the developer/agent MUST:
   - Add a prominent code comment warning: `# WARNING: HARDCODED / MOCK / FALLBACK - [REASON]`
   - Clearly notify the user in the prompt/chat report.
5. **Self-Restraint & Risk Disclosure Reporting**: Whenever the developer or AI agent refrains from
   introducing a hardcoded shortcut, silent fallback, or mock data (or spots a risk of one in existing
   code), it MUST explicitly report this self-restraint decision and potential risk in the final chat
   response after code modification.
6. **Rejection of "Safe Fallbacks" & Mandatory Explicit Error Surfacing**:
   Components MUST NOT implement "safe" or "graceful" fallbacks (such as if-else backup guessing,
   heuristic path synthesis, unverified offline topologies, or dummy routes) to mask offline controllers,
   unlearned ARP hosts, unpopulated LLDP links, or missing endpoints.
   - When a controller or live endpoint is unreachable or fails, the component MUST log an explicit `ERROR`
     detailing the failed endpoint/reason and propagate a clear, descriptive warning message (e.g., via
     `warnings.append(...)` or error response payloads) to the user/developer.
   - When the network is idle and has no active flows, services MUST return an empty flow list (`[]`),
     faithfully reflecting ground truth without synthesizing phantom baseline paths.
   - Never fail silently or substitute fake defaults to "keep the UI pretty" or "avoid showing empty states".
7. **Absolute Prohibition of Empty / Bare Exception Handlers (`No 'pass' in Catch Blocks`)**:
   Under no circumstances may an `except` block contain only `pass`, ellipsis (`...`), or no-op statements without logging or re-raising.
   - **Mandatory Error Context**: Every exception handler MUST capture the exception variable (`except <Type> as e:`) and log an informative message at level `ERROR` (or `WARNING` if handled by an intentional secondary path with documented rationale). The log message MUST include:
     1. The component/module name and the specific operation/endpoint attempted.
     2. The exception object and its string representation (`{e}`).
     3. For unexpected internal crashes or system errors, full traceback information (`exc_info=True`).
   - **No Exception-Driven Flow Control**: Using `try...except...pass` to skip unparseable text lines, ignore missing dictionary keys, or filter loop elements (the "swallow-and-continue" anti-pattern) is strictly prohibited. Developers MUST use explicit conditional checks (`if ...: continue`) or log warnings for malformed entries.
   - **Environment Quirks Exception**: Non-critical platform initialization (such as terminal encoding `sys.stdout.reconfigure`) may only omit `ERROR` logs if explicitly annotated with `# WARNING: SILENT_EXCEPTION_ALLOWED - [REASON]` and logged at `DEBUG` level.
8. **Prohibition of Silent Default Assignment on Error (`No Silent Fallback Returns`)**:
   Catching an exception (`ValueError`, `TypeError`, `Exception`) and immediately returning a hardcoded default (e.g., `except ValueError: return 1000.0` or `return 0.0`) without logging is strictly classified as a Silent Fallback violation. If a fallback value is returned to prevent cascade failures, an explicit `WARNING` or `ERROR` log MUST precede the return statement, identifying why the nominal data could not be computed.
Rationale: Silent fallbacks and dummy mock metrics deceive both developers and AI models, concealing
network failures and invalidating SDN routing, telemetry fidelity, and benchmark veracity.

### IX. Holistic Cross-Component Impact Analysis & Latent Bug Prevention (NON-NEGOTIABLE)
When inspecting, reviewing, or modifying any module (such as `controller/monitor.py`, `controller/client.py`, or `backend_ai/services/topology_service.py`), developers and AI agents MUST NOT evaluate the target file in isolation. Latent bugs and system regressions frequently emerge at component boundaries, particularly when a Principle VIII compliance fix alters return contracts, error handling, or empty-state assumptions in downstream consumers.
1. **Mandatory Architectural Touchpoint Overview**:
   Before declaring a file as "clean" or "fully fixed", the developer/agent MUST perform a cross-file audit mapping all upstream producers and downstream consumers that invoke or depend on the module's public interfaces.
2. **Contract & Empty-State Mutation Audit**:
   When eliminating mock data or silent fallbacks causes an interface to return empty collections (`[]`, `{}`), `None`, or fail-fast exceptions during network disconnects or idle states (e.g., `get_switches()` returning `[]` when Ryu is down), the developer/agent MUST inspect every downstream caller to ensure it handles the empty/disconnected state gracefully without triggering secondary crashes (such as `ThreadPoolExecutor(max_workers=0)`, division by zero, unhandled indexing, or key errors).
3. **Type & Identifier Polymorphism Normalization**:
   All methods accepting polymorphic entity identifiers (e.g., DPIDs, switch names, port numbers) MUST normalize inputs via canonical parsers (e.g., `_parse_dpid()`, `_parse_port()`) at the method entrypoint, ensuring that varying caller representations (`"s12"`, `"12"`, `12`, `"000000000000000c"`) do not produce unhandled `ValueError`, format mismatches, or invalid REST URLs.
4. **State Lifecycle & Zombie Cache Clearance**:
   Any cache or stateful collection tracking live network entities (e.g., `self.active_dpids`, port maps, or socket sessions) MUST implement deterministic reset/clearance logic upon component disconnects or zero-response cycles, preventing stale or zombie entities from contaminating telemetry or subsequent scan cycles.
Rationale: Isolated fixes within a single file often introduce cascading breakages across callers if contract changes, polymorphic inputs, and offline edge cases are not analyzed holistically across file boundaries.

### X. Single Source of Truth (SSOT) Architecture Discipline (NON-NEGOTIABLE)
Authoritative network topology specifications, device hardware capabilities, interface capacities, link profiles, zones, and addressing schemas MUST strictly reside in designated configuration authorities (`backend_ai/config/topology_metadata.json`, `network/topo_v1.py`, `network/config.py`).
1. **Absolute Prohibition of Shadow Mappings**:
   Controllers, AI services, monitoring daemons, and scenarios MUST NOT maintain shadow configuration dictionaries, duplicated link tables, or hardcoded port-bandwidth assumptions in Python source files.
2. **Explicit Attribute Mandate on Entities**:
   Every network entity declared in metadata MUST provide all attributes required by runtime systems. Specifically:
   - **Switch Nodes**: Are multi-port forwarding fabrics whose bandwidth is defined per physical link in `"links"` and `"link_profiles"` (not as a singular flat attribute on the switch).
   - **Endpoint Devices** (hosts, servers, cloud instances, traffic generators): Possess an explicit `"bandwidth"` string representing their dedicated NIC capacity (e.g., `"100M"`, `"1000M"`).
3. **Fail-Fast on Missing Metadata**:
   When runtime components ingest metadata, any entity lacking mandatory configuration attributes MUST immediately raise an explicit, descriptive `KeyError` or `ValueError`. Systems MUST NEVER implement heuristic guesses, type-based defaults, or silent inferences (e.g., guessing 1000M because an entity has `"type": "server"` or is attached to a core switch) to compensate for incomplete configuration.
Rationale: A unified, unambiguous Single Source of Truth eliminates configuration drift, guarantees that topology modifications take effect system-wide without touching code, and prevents metric skew caused by hidden heuristic assumptions.

### XI. Topology-Agnostic Zero-Code-Modification Architecture (NON-NEGOTIABLE)
The entire system (SDN Controller, Telemetry Monitor, AI Prediction Engine, Traffic Steering, Policy Engine, REST APIs, and Frontend UI) MUST be 100% topology-agnostic. The system MUST guarantee that substituting any valid, arbitrary new network topology—supplied strictly via `network/topo_v1.py`, `network/config.py`, and `backend_ai/config/topology_metadata.json`—functions with absolute correctness without requiring modification to any application source code.
1. **Absolute Ban on Hardcoded Node IDs, Roles, or Port Numbers in Code**:
   Source files (including `routes.py`, `flow_manager.py`, `monitor.py`, `policy.py`, `topology_service.py`, `path_tracer.py`, `client.py`, and Frontend components) MUST NOT contain hardcoded switch names/DPIDs (`"s12"`, `"s14"`, `"s7"`, `"s16"`, `"s17"`, `12`, `14`) or fixed port numbers (`port=3`, `port=4`, `port=5`, `port=6`). All steering targets, gateway switches, egress ports, and core return ports MUST be discovered dynamically from topology metadata at runtime.
2. **Absolute Ban on Binary `PRIMARY` / `BACKUP` Assumptions (Dynamic Multi-Path Graph Architecture)**:
   The system MUST NOT hardcode or rely on binary `"PRIMARY"` / `"BACKUP"` path labels, role strings (`"WAN2_PRIMARY"`, `"WAN3_BACKUP"`), or 2-state toggle conditions (`if active_path == "PRIMARY": target = "BACKUP"`). Instead, all path discovery, telemetry scoping, and traffic steering MUST operate on a dynamic multi-path graph ($P_1, P_2, \dots, P_N$) derived directly from `topology_metadata.json`:
   - **Default Path (`default_path_id`)**: MUST be determined mathematically at runtime via weighted shortest-path (Dijkstra OSPF cost) over the topology graph, without requiring any `"PRIMARY"` tag.
   - **Candidate Alternative Paths (`candidate_paths`)**: All redundant/alternative paths between zones or endpoints MUST be discovered dynamically from the topology graph and selected via algorithmic evaluation (e.g., Least-Loaded $\arg\min U_p$ for Baseline 1, or Multi-Objective Cost $\text{Cost}(p) = \alpha U_p + \beta D_p + \gamma L_p$ for AI/Cost-Based Orchestration), seamlessly supporting any topology structure (Multi-WAN, Mesh, Leaf-Spine, Ring, or Arbitrary Graph) with any number of paths ($N \ge 1$).
   - **Routing State Separation**: System state MUST decouple the active path identifier (`active_path_id`, e.g., transit switch/path ID) from the orchestration state (`routing_state`: `"DEFAULT"`, `"STEERED"`, or `"IDLE"`).
3. **End-to-End Bidirectional Symmetric Steering Contract**:
   Any path steering operation (`STEER` / `REROUTE`, `RESTORE`) MUST dynamically generate symmetric OpenFlow rules for both Forward directions (source edge switches to the selected transit path) and Reverse directions (destination core/edge switches to the selected transit path with inverted 5-tuple match fields), preventing asymmetric routing on any arbitrary network topology.
4. **Zero-Code Topology Migration Verification**:
   If an operator replaces the topology with any arbitrary new topology (changing switch IDs, adding/removing sites, varying the number of WAN/transit paths from 3 to $N$, or altering port allocations), the entire system MUST adapt automatically at runtime based solely on the configuration files. Requiring code changes to support a valid metadata-compliant topology constitutes an immediate critical architectural violation.
5. **Absolute Prohibition of Multi-WAN Domain Framing & Architectural Bias**:
   Architects, developers, and AI agents MUST NOT frame system architecture, metric telemetry, path discovery, or decision logic around a fixed "Multi-WAN" mindset. The system MUST NOT assume or require network nodes to be labeled `"wan"` or `"transit"`, nor assume the existence of a segregated WAN bottleneck. All routing, path profiling, telemetry scoping, and steering logic MUST operate strictly on generalized Graph Theory primitives ($G = (V, E)$, Simple Paths, Hop-by-Hop Adjacencies, Dijkstra Shortest Path, Min-Cut Bottlenecks), functioning with 100% equivalence on Data Center (Leaf-Spine, Fat-Tree), Enterprise Campus LAN, Ring, Mesh, Star, and Arbitrary topologies without behavioral degradation or error states.
6. **Absolute Prohibition of Device Name, Label, or Substring Dependency (Device-Name-Agnostic)**:
   Source code, algorithms, services, and daemons MUST NOT inspect, match, or depend on device names, hostnames, switch labels, or substring naming conventions (such as checking `"s"` prefix, `"leaf"`, `"spine"`, `"wan"`, `"core"`, `"srv"`, `"host"`, `"h_"`). All device role determination, port mapping, telemetry isolation, and path discovery MUST be strictly structural and graph-topological (derived mathematically from graph degree, adjacency matrices, link capacities, explicit SSOT attribute declarations, and OpenFlow flow matches). Assuming a device's function from its name or label constitutes an immediate critical architectural violation.
7. **Multi-Graph Port-Tuple Path Identification & Parallel Link Support**:
   When multiple physical links connect the same pair of nodes (Parallel Links / Multi-Link Trunking / LAG) or when paths share the same sequence of nodes, paths MUST NOT collapse into a single coarse node sequence or generic label (such as `"DIRECT"`). Every candidate path MUST be identified, profiled, and distinguished at the hop-by-hop port-tuple level:
   $$Path_k = [(u_1, p_{out}^{(1)}, v_1, p_{in}^{(1)}), (u_2, p_{out}^{(2)}, v_2, p_{in}^{(2)}), \dots]$$
   with an explicit, deterministic path identifier (e.g., `PATH_sA:1_sB:1` vs `PATH_sA:2_sB:2`). Flow rules and telemetry scoping MUST resolve directly to the active egress port (`actions=[OUTPUT:port]`) from OpenFlow installed routes, enabling the system to independently measure throughput, calculate queueing delay, and steer traffic between parallel physical links without ambiguity.
Rationale: Eliminating hardcoded node/port identifiers, binary `PRIMARY`/`BACKUP` state assumptions, Multi-WAN domain framing, device-name heuristics, and single-link approximations transforms the platform from a fixed-scenario prototype into a true universal SDN Orchestrator capable of operating on any arbitrary multi-graph network topology.

### XII. Dead Code Elimination & Refactoring Hygiene (NON-NEGOTIABLE)
Whenever modifying, refactoring, or repairing any file in the repository, developers and AI agents MUST aggressively eliminate obsolete code, abandoned artifacts, and unused structures.
1. **Immediate Purge of Superseded Logic**:
   When new logic or algorithms replace legacy architectures (e.g., replacing manual WAN filter sets with topology-agnostic bottleneck metrics), all corresponding dead variables, orphaned lookup sets, deprecated helper functions, and superseded branching conditions MUST be deleted immediately. Leaving zombie logic, commented-out dead code blocks, or unused tracking variables in touched files is strictly prohibited.
2. **No Orphaned Data Structures or Unused State**:
   Stateful objects, module-level variables, dictionary caches, and sets that are populated but never read, or whose downstream consumers have been refactored away, MUST be cleaned up. Code MUST NOT execute loops or allocations solely to populate collections that are no longer part of active runtime decisions.
3. **Holistic Dead Code Impact Verification**:
   Before removing an obsolete entity, developers MUST verify via full-repo search (`grep`) that no external consumer or test relies on the symbol. If external backward compatibility is required temporarily, it must be annotated explicitly with `# DEPRECATED: TO BE REMOVED - [REASON]` and scheduled for immediate removal.
Rationale: Dead code causes architectural confusion, misleads future developers and AI agents into believing obsolete paths are active, introduces cognitive bloat, and risks latent bugs when stale structures diverge from live system state.

### XIII. Frontend Presentation Decoupling & SSOT Isolation (NON-NEGOTIABLE)
1. **Active Scope & Constitutional Compliance**:
   The temporary exemption on `frontend/` is LIFTED. Code in `frontend/` (Next.js/React UI, Canvas/React Flow graph, API proxy routes, styling, and state stores) is IN SCOPE and MUST strictly comply with Principles VIII (No Hardcoding, Silent Fallbacks & Mock Data), IX (Empty-State & Cross-Component Discipline), X (SSOT Discipline), XI (Topology-Agnostic Zero-Code-Modification), and XII (Dead Code Elimination).
2. **Layer Decoupling & Hallucination Prevention**:
   When working on core SDN controller, Mininet topology, AI orchestration, or backend services (`scenarios/`, `network/`, `controller/`, `backend_ai/`), AI agents and contributors MUST NOT allow frontend presentation assumptions or display heuristics to dictate, relax, or alter backend logic, validation rules, or SDN routing invariants.
3. **SSOT Isolation (Pure Presentation Consumer)**:
   The Single Source of Truth (SSOT) for topology and policy metadata belongs strictly to `backend_ai/config/topology_metadata.json` (`network/topo_v1.py` is a dynamic Mininet loader reading from it, while `network/config.py` holds runtime service/env parameters and Ryu Controller provides live OpenFlow telemetry). The frontend is strictly a pure presentation consumer of FastAPI REST and WebSocket contracts (`backend_ai/schemas.py`).
Rationale: Ensures scientific honesty and zero-fallback discipline across the entire stack—including the Web NOC UI—while preserving clean architectural separation between data/control planes and presentation.

## Architectural & Scenario Suite Structure

All orchestration JSON scenarios in `scenarios/` MUST organize into five focused suites:

1. **Group 1 — Baseline Multi-Flow (`baseline_workday`):** Concurrent normal operations (local
   branch/HQ traffic, Branch-to-DC `< 70%`, DMZ Web load, Branch-to-HQ HR/Sales, HQ IT-to-Branch,
   Branch A-to-Branch B, and DC East-West server traffic) verifying zero false reroutes.
2. **Group 2 — Basic Rerouting & Stability (`wan_congestion_ai`):** Multi-flow WAN overload
   triggering AI `REROUTE` (`>= 42.5 Mbps`) and `RESTORE` (`< 30.0 Mbps`), hysteresis checks
   (`30-42.5 Mbps`), TCP RTT-shift shock, `hard_timeout` endurance (`> 120s`), and AI Cold Start /
   Flash Crowd tests.
3. **Group 3 — Multipath, Per-Flow & QoS (`advanced_multipath`):** Bandwidth-hog isolation,
   cascading multi-branch contention, secondary Backup (`10 Mbps`) overflow prevention, 3-WAN
   load splitting (`WAN1 20M + WAN2 50M + WAN3 10M`), per-flow/application steering, and OpenFlow
   Meter QoS rate limiting.
4. **Group 4 — Bidirectional, Core & Server Orchestration (`bidirectional_and_core`):** Downstream
   congestion (`DC/HQ -> Branch`) without asymmetric routing, plus non-WAN Core/Server/Office
   bottleneck balancing (`Core SW1/SW2`, `DC1/DC2`, `Web1/Web2`).
5. **Group 5 — Failover, Multi-Metric & Operations (`failures_and_ops`):** Link-down/unidirectional
   failover, soft degradation (high latency/loss at low Mbps), Host Roaming flow cleanup, telemetry
   micro-burst/noise filtering, `MANUAL` override, `Zero-Config` (`UNASSIGNED`) handling, and
   dynamic capacity updates after link upgrades.

`network/config.py`, `network/topo_v1.py`, and `backend_ai/config/topology_metadata.json` remain
the single source of truth for device IDs, IPs, MACs, and nominal link profiles.

## Simulation & Verification Workflow

1. **Spec-Driven Changes:** All Scenario Engine scripts, JSON schemas, and orchestration upgrades
   MUST follow `/speckit-specify` -> `/speckit-plan` -> `/speckit-tasks` -> `/speckit-implement`.
2. **Pre-Run Topology & Seed Audit:** New scenarios MUST document target bottlenecks, expected
   orchestration behavior, protocol mix, and at least one deterministic `seed` for regression runs.
3. **Comparative Benchmarking:** Any modification to `controller/flow_manager.py`,
   `controller/monitor.py`, `controller/ryu_app.py`, or `backend_ai/decision/policy.py` MUST be
   evaluated by re-running the relevant scenario suites with identical seeds before and after the
   change and comparing the quantitative metrics defined in Principle VII.

## Governance

This Constitution supersedes ad-hoc simulation scripts and informal testing practices across the
repository. All specifications, implementation plans, and code reviews touching `scenarios/`,
`network/`, `controller/`, `backend_ai/`, or `frontend/` MUST explicitly verify compliance with
Principles I through XIII; any temporary deviation MUST be justified in writing within the feature
plan.

Amendments follow semantic versioning (`MAJOR` for incompatible principle removals or
redefinitions, `MINOR` for new principles or material expansions, `PATCH` for clarifications) and
MUST update `Version` and `Last Amended` using `YYYY-MM-DD` dates.

**Version**: 1.11.0 | **Ratified**: 2026-11-12 | **Last Amended**: 2026-12-18
