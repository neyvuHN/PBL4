# Project Guidelines: Spec-Driven Development (Spec-Kit)

This project integrates **GitHub Spec-Kit** for Spec-Driven Development (SDD) alongside the Antigravity agent.

## Core Rules & Constitution
- **Ratified Constitution**: Adhere strictly to the project constitution defined in [`.specify/memory/constitution.md`](.specify/memory/constitution.md).
- **Agent Anti-Pattern Prevention Guide**: Adhere strictly to the self-restraint rules and lessons learned defined in [`.specify/memory/agent_mistakes_anti_patterns_audit.md`](.specify/memory/agent_mistakes_anti_patterns_audit.md). Before writing code or proposing plans, the agent MUST review these rules to prevent silent fallbacks, string heuristics, default flow assumptions, shadow mappings, and premature file edits.
  - **Principle I**: Separation of Scenario Definition and Routing (No hardcoding switch paths in scenarios).
  - **Principle II**: Topology Truthfulness & Device Capability Discipline (Check `network/topo_v1.py` and `backend_ai/config/topology_metadata.json`).
  - **Principle III**: Orchestration-First Scope (SDN AI resource orchestration; no out-of-scope cyber-attack scenarios).
  - **Principle IV**: Controlled Randomness & Strict Reproducibility (Explicit random seeds).
  - **Principle V - VII**: Telemetry alignment, scoped bottleneck measurement, and clean lifecycle.
  - **Principle VIII (NON-NEGOTIABLE)**: **Absolute Prohibition of Hardcoding, Silent Fallbacks & Mock Data**.
    - **No Hardcoding**: Never hardcode IP/MAC, DPIDs, switch ports, thresholds, capacities, or paths. All must be discovered dynamically or loaded from authoritative configs (`network/topo_v1.py`, `backend_ai/config/topology_metadata.json`, `network/config.py`).
    - **No Silent Fallback**: Do not swallow exceptions or silently fallback to fake defaults. Failures must be surfaced and logged as `ERROR`.
    - **No Implicit Queue/Buffer Defaults**: Never use default buffer sizes or queue limits (such as `max_queue_size = 100`). Every physical link must have an explicit queue size configured in metadata or fail fast via `KeyError`.
    - **No 'except: pass'**: Never use `pass` or bare empty blocks in exception handlers. All exceptions MUST be captured (`as e`) and logged with descriptive context (`{e}`, endpoint/function) at `ERROR` or `WARNING` level, or re-raised. Using `try...except...pass` as control flow to filter loop items is strictly forbidden.
    - **No Mock Data**: Generating mock/synthetic metric data is strictly banned unless explicitly requested by the user prompt.
    - **Notification & Tagging**: If a hardcode, fallback, or mock is strictly required or requested by the user, you MUST annotate with `# WARNING: HARDCODED / MOCK / FALLBACK - [REASON]` and notify the user.
    - **Self-Restraint & Risk Reporting**: In every response after editing code, you MUST explicitly report:
      1. Any place where you prevented yourself from using a hardcode/silent fallback/mock data.
      2. Any latent risks of hardcoding or silent fallbacks identified in the touched code.
  - **Principle IX (NON-NEGOTIABLE)**: **Holistic Cross-Component Impact Analysis & Latent Bug Prevention**.
    - **Overview Touchpoint Audit**: Reviewing or fixing any file requires mapping all upstream/downstream callers touching that module.
    - **Empty-State & Contract Mutation Check**: If a return contract changes (e.g. returning `[]` instead of fake objects), verify all callers handle the empty state without cascading crashes (such as `ThreadPoolExecutor(0)` or division by zero).
    - **Type & DPID Polymorphism Normalization**: Ensure polymorphic inputs (`'s12'`, `'12'`, `12`, hex) are canonically parsed to avoid `ValueError`.
    - **Zombie State Cleanup**: Ensure active entity caches (`active_dpids`) are explicitly cleared upon disconnects.
  - **Principle X (NON-NEGOTIABLE)**: **Single Source of Truth (SSOT) Architecture Discipline**.
    - **No Shadow Mappings**: Network attributes must never be duplicated or hardcoded in Python code.
    - **Entity Attribute Mandate**: Switch bandwidth is defined per physical link in `links`/`link_profiles`; Endpoint bandwidth is explicitly declared via `"bandwidth"` on each device.
    - **Fail-Fast on Missing Attributes**: Never guess or infer missing metadata via type/switch heuristics; immediately raise `KeyError`.
  - **Principle XI (NON-NEGOTIABLE)**: **Topology-Agnostic Zero-Code-Modification Architecture**.
    - **No Hardcoded Nodes or Ports**: Never hardcode switch names/DPIDs (`"s12"`, `"s14"`, `"s16"`, `"s17"`) or port numbers (`port=3`, `port=4`) in Python/TypeScript code.
    - **No Binary `PRIMARY` / `BACKUP` Assumptions**: Never hardcode or rely on binary `"PRIMARY"` / `"BACKUP"` path labels, role strings, or 2-state toggle conditions (`if active_path == "PRIMARY"`). Discover all candidate paths ($P_1, \dots, P_N$) dynamically from the topology graph, compute `default_path_id` via weighted Dijkstra, and select alternative paths algorithmically so the system works on ANY arbitrary topology without code modification.
    - **No Multi-WAN Domain Framing**: Absolutely prohibit assuming or requiring nodes to carry `"wan"` or `"transit"` types, or failing when WAN profiles are absent. System logic must operate strictly on generalized graph theory (simple paths, Dijkstra, min-cut bottlenecks) across any arbitrary topology (Leaf-Spine, Mesh, Ring, Campus).
    - **No Device Name or Label Dependency**: Never inspect or guess device roles, routing paths, or handling logic based on device names, labels, or substring heuristics (`"s"`, `"leaf"`, `"spine"`, `"wan"`, `"core"`, `"srv"`).
    - **Bidirectional Symmetric Steering**: Dynamically generate both Forward and Reverse OpenFlow rules for any steered path.
  - **Principle XII (NON-NEGOTIABLE)**: **Dead Code Elimination & Refactoring Hygiene**.
    - **Immediate Purge of Superseded Logic**: Whenever modifying, refactoring, or repairing a file, all obsolete entities, dead variables, orphaned lookup sets, and unreachable branching conditions replaced by new architectures MUST be completely purged immediately.
    - **No Orphaned State / Zombie Code**: Module-level variables, sets, and dictionaries that are populated but never read must be deleted; loops must never execute solely to populate dead collections.
    - **Verification Before Deletion**: Verify across the repository that no external consumer or test relies on the symbol before deletion.
  - **Principle XIII (NON-NEGOTIABLE)**: **Frontend Presentation Decoupling & SSOT Isolation**.
    - **Active Scope & Compliance**: The temporary exemption on `frontend/` is LIFTED. `frontend/` is IN SCOPE and MUST strictly follow Principles VIII, IX, X, XI, and XII (zero hardcoding, zero silent fallbacks, zero mock data, topology-agnostic UI).
    - **Layer Decoupling & SSOT Isolation**: Frontend is purely a presentation consumer of FastAPI contracts (`backend_ai/schemas.py`). When working on SDN controller, Mininet topology, AI orchestration, or backend services, frontend display heuristics MUST NEVER dictate or relax backend networking invariants.

## Spec-Kit SDD Workflow
When developing new features, bugfixes, or test suites, follow the Spec-Kit pipeline:
1. **Specify** (`speckit-specify`): Define the feature specification in `specs/<feature>/spec.md`.
2. **Clarify** (`speckit-clarify`): Resolve ambiguities before planning.
3. **Plan** (`speckit-plan`): Draft the technical implementation plan in `specs/<feature>/plan.md`.
4. **Tasks** (`speckit-tasks`): Break down the plan into ordered, testable tasks in `specs/<feature>/tasks.md`.
5. **Analyze / Checklist** (`speckit-analyze`, `speckit-checklist`): Verify consistency across spec, plan, and tasks.
6. **Implement** (`speckit-implement`): Execute the tasks incrementally with automated validation.

## Pending Defense & Verification Reminders
- Whenever the user asks about project completeness, remaining work, or defense/demo readiness, check [`docs/[note] CHECKLIST_HOAN_THIEN_BAO_VE.md`](docs/[note] CHECKLIST_HOAN_THIEN_BAO_VE.md) and explicitly remind the user of any unchecked (`[ ]`) items—especially running the 4-case (`Case 0/1/2/3`) live comparison on `scenarios/scenario_5_ai_rerouting_benchmark.yaml` (and a ramp-load scenario showing `T+2s` AI lead-time) with UI **Export CSV** for report/slide charts.
