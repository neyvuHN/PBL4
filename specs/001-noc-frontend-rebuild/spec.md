# Feature Specification: SDN AI Network Operations Center (NOC) Web Rebuild

**Feature Branch**: `001-noc-frontend-rebuild`  
**Created**: 2026-12-18  
**Status**: Draft  
**Input**: User description: "Rebuild the Web NOC frontend cleanly with zero hardcoding, zero silent fallbacks, and zero mock data; adopt dark rounded-box icon nodes with status indicators and data-driven packet transmission animations for the topology view while presenting the full real-time monitoring, AI forecasting, and traffic orchestration capabilities of the PBL4 system."

## Clarifications

### Session 2026-12-18

- Q: Điều kiện mạng thực tế nào sẽ khiến viền và chấm trạng thái của một hộp thiết bị (node) chuyển sang màu Cảnh báo (vàng cam)? → A: Option C — Hộp node chỉ có 3 trạng thái: Online (xanh lá), Offline (đỏ), Chưa cấu hình (viền nét đứt vàng); cảnh báo nghẽn chỉ hiển thị trên đường dây nối (link), không đổi màu hộp node.
- Q: Khi hệ thống đang ở chế độ tự động (`AUTO_AI`) mà người vận hành muốn bấm điều phối bẻ tuyến/khôi phục thủ công (`REROUTE`/`RESTORE`), giao diện nên xử lý xung đột chế độ như thế nào? → A: Option C — Vô hiệu hóa các nút `REROUTE`/`RESTORE` thủ công khi đang ở chế độ `AUTO_AI`, kèm thông báo rõ yêu cầu chuyển sang `MANUAL` để điều phối thủ công.
- Q: Với các thiết bị được cấu hình kiểu logic như `firewall` hoặc `lb` trong metadata nhưng thực tế chỉ là OpenFlow switch chuyển tiếp gói tin, giao diện Topology nên hiển thị icon và chú thích như thế nào để tuân thủ Principle II? → A: Option A — Hiển thị icon riêng theo đúng `node.type` trên hộp node, kèm chú thích rõ trong tooltip và bảng thiết bị rằng thiết bị đang vận hành như OpenFlow Switch chuyển tiếp thuần túy.
- Q: Chỉ số tải trên mỗi node và thông tin chi tiết khi chọn/inspect một node nên được diễn giải và hiển thị như thế nào? → A: Hiển thị mức tải của node dưới nhãn **Peak Port Load** (chỉ số tham khảo của cổng/liên kết kề có tải cao nhất, không đánh đồng thành nghẽn toàn thiết bị hay offline); khi chọn/inspect một node sẽ hiển thị danh sách tất cả các liên kết kề nối tới node đó kèm dung lượng, lưu lượng đo được, % tải và trạng thái nghẽn/đứt để xác định chính xác cổng gây nghẽn.
- Q: Giao diện Sáng/Tối (Theme) của Web NOC mới nên hỗ trợ ở mức nào? → A: Option B — Hỗ trợ cả Dark Mode (mặc định) và Light Mode với bộ bảng màu tương phản thiết kế riêng cho cả hai chế độ (không dùng CSS ghi đè chắp vá).
- Q: Dữ liệu trong Event Console và biểu đồ thời gian thực khi mất kết nối tới Backend nên xử lý thế nào? → A: Option A — Event Console gộp chung dòng thời gian của sự kiện cổng (`OFPT_PORT_STATUS`), cảnh báo từ backend/topology và thao tác/lỗi điều phối (giữ tối đa 100 sự kiện gần nhất, có bộ lọc & nút Clear); khi mất kết nối Backend, biểu đồ đóng băng chuỗi lịch sử đã đo được (tối đa 120 điểm) kèm dấu mốc mất kết nối (không xóa trắng ngay và không vẽ thêm điểm giả).
- UI Language Convention: Toàn bộ nhãn điều hướng, nút điều khiển, badge trạng thái, tooltip và thông báo giao diện của Web NOC sử dụng **tiếng Anh nhất quán** (ví dụ: `Peak Port Load`, `Reset Layout`, `"Switch to MANUAL mode to perform manual steering."`), trong khi thông báo lỗi/cảnh báo trả về từ Backend được hiển thị nguyên văn.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Truthful Live Network Topology & Packet Flow Visualization (Priority: P1)

As a network operator, I want to view the live discovered network topology rendered with distinct dark rounded-box device cards (each showing a device-role icon in the center, a corner status indicator dot, a glowing status border, and a clear device label) and real-time packet flow animations along active paths so that I can immediately understand network structure, device health, link load, and active traffic steering without misleading static placeholders.

**Why this priority**: Topology visibility and truthful real-time traffic flow animation are the core visual foundation of the NOC. Without accurate topology representation and honest state indicators, operators cannot trust any downstream monitoring or steering decisions.

**Independent Test**: Can be tested independently by connecting the UI to a running orchestration backend across four distinct states: (1) backend offline, (2) backend online with SDN controller disconnected, (3) controller connected with idle network (zero traffic), and (4) active data transfer with path steering triggered—verifying that node icons, status dots, link states, warnings, and packet animations match ground truth in every state.

**Acceptance Scenarios**:

1. **Given** the backend and SDN controller are connected and have discovered network switches, endpoints, and links, **When** the operator opens the Topology view, **Then** each discovered device is rendered as a dark rounded-box card with a centered icon matching its configured `node.type`, a status indicator dot in the upper-right corner, a status-colored border strictly reflecting device operational/metadata state (Online green, Offline red, or Unconfigured dashed amber), and its label underneath, grouped or organized by logical network zones, while congestion states appear strictly on links and logical switch subtypes (`firewall`, `lb`) disclose their actual OpenFlow forwarding capability in inspection details.
2. **Given** active traffic flows are traversing discovered forwarding paths, **When** the operator views the Topology map, **Then** animated data packets move strictly along the active flow links (or links with measured traffic above zero), visually distinguishing default routes from steered routes and highlighting congested or failed links.
3. **Given** the network is idle with zero active flows and zero measured link traffic, **When** the operator views the Topology map, **Then** all links remain static with zero packet animations and zero fabricated load values.
4. **Given** the operator wants to adjust node arrangement or inspect details, **When** the operator drags any node card, zooms/pans, fits the view, or hovers/selects a node or link, **Then** the node repositions smoothly and detailed attributes (identifier, IP/MAC, datapath ID, zone, Peak Port Load, and—upon selecting a node—the full list of incident links connected to it with each link's capacity, measured throughput, utilization percentage, RTT, packet loss, discovery status, and congestion/down state) are displayed accurately.
5. **Given** a switch, endpoint, or link is unconfigured in authoritative metadata or physically down, **When** the topology updates, **Then** the affected element displays its unconfigured/down visual indicator and surfaces the exact backend warning messages without substituting fake online devices or links.

---

### User Story 2 - Honest Connectivity & Real-Time Telemetry Monitoring (Priority: P1)

As a network operator, I want the NOC to truthfully reflect system connectivity (backend offline, controller disconnected, or live OpenFlow monitoring) and display real-time throughput, AI congestion forecasts, latency, and packet loss so that I never mistake disconnected or idle states for healthy live traffic.

**Why this priority**: Eliminating silent fallbacks and fake metrics is a non-negotiable requirement of the project. Operators must immediately see when telemetry is unavailable versus idle versus congested.

**Independent Test**: Can be tested independently by toggling the backend service and SDN controller off and on while observing global status banners, metric cards, and time-series charts—confirming explicit error banners and "N/A" placeholders appear when disconnected, and real live measurements update continuously when connected.

**Acceptance Scenarios**:

1. **Given** the backend service is unreachable, **When** the NOC polls or subscribes for updates, **Then** an explicit Backend Offline alert banner is displayed, control actions are blocked or explicitly warn of unavailability, metric cards show unavailable ("N/A") rather than fake numbers, and no synthetic topology or historical wave is generated.
2. **Given** the backend service is running but the SDN controller is disconnected, **When** the operator views any screen, **Then** a Controller Disconnected status indicator and warning banner are shown, active switch count reflects zero (or actual connected count), and no fake "online" status is presented.
3. **Given** live telemetry is streaming from the backend, **When** network traffic fluctuates, **Then** current bandwidth, predicted bandwidth (T+5s), link utilization against active path capacity, latency, packet loss, and the time-series comparison chart (actual vs. predicted vs. congestion threshold line) update continuously in real time.

---

### User Story 3 - Autonomous & Manual Traffic Engineering (Priority: P2)

As a network operator, I want to inspect active heavy flows, switch between Autonomous AI orchestration and Manual control, select from all dynamically discovered candidate paths, manually steer a flow or restore default routing, and tune the congestion threshold so that I can verify and intervene in SDN traffic engineering across any arbitrary network topology.

**Why this priority**: Interactive path orchestration and AI/Manual switching demonstrate the core control capabilities of the SDN AI Orchestrator without hardcoding binary primary/backup routes or fixed switch IDs.

**Independent Test**: Can be tested independently on any multi-path topology by toggling AUTO_AI/MANUAL mode, adjusting the threshold ratio, triggering manual reroute on an active heavy flow, attempting manual reroute during idle state (verifying clear error feedback), and restoring the default shortest path.

**Acceptance Scenarios**:

1. **Given** the backend has discovered multiple candidate paths for the active topology, **When** the operator opens Traffic Engineering controls, **Then** all candidate paths are listed dynamically with their real labels, bottleneck capacities, base delays, and routing costs—without hardcoded "Primary/Backup" labels or fixed switch identifiers.
2. **Given** active heavy flows are present and the system is in `MANUAL` mode, **When** the operator selects a target candidate path and triggers a reroute action, **Then** the system sends the explicit flow match criteria to steer traffic symmetrically, updates the active routing state indicator and topology flow visualization, and logs the action in the event console; **when** `AUTO_AI` mode is active, manual `REROUTE` and `RESTORE` controls are disabled with a clear prompt to switch to `MANUAL` mode first.
3. **Given** the network is idle with no active flows, **When** the operator attempts a manual reroute without explicit flow criteria, **Then** the system clearly surfaces the backend's rejection reason in both an error alert and the event console instead of silently pretending the reroute succeeded.
4. **Given** the operator wants to revert manual steering or change policy sensitivity, **When** the operator triggers Restore Default Route or updates the congestion threshold percentage, **Then** the backend applies the change and the updated threshold line and routing state immediately reflect across all views.

---

### User Story 4 - AI Forecasting Transparency, Device Inventory & Live Diagnostics (Priority: P2)

As a network operator, I want dedicated views for AI prediction status (trained neural model vs. unready/heuristic state), searchable device and link inventory, link-level active probe RTT/loss metrics, port status events, and a live orchestration event console so that I can audit every automated or manual decision and troubleshoot physical link issues.

**Why this priority**: Providing full visibility into AI model readiness, per-link probe telemetry, port up/down events, and audit logs surfaces every genuine capability already produced by the backend without inventing fake analytics.

**Independent Test**: Can be tested independently by inspecting the AI prediction status with and without a loaded model checkpoint, searching/filtering discovered devices by name/IP/DPID/zone, unplugging or failing a link to verify port status and probe updates, and verifying that every control action or error appends a timestamped entry to the event console.

**Acceptance Scenarios**:

1. **Given** the backend reports whether a trained AI model checkpoint is loaded, **When** the operator views AI Analytics, **Then** the interface truthfully displays whether predictions come from the trained model or are skipped/unready, alongside real observed samples, active path details, and threshold comparisons—with zero fabricated accuracy or error metrics.
2. **Given** switches and endpoints have been discovered, **When** the operator opens the Device & Link Inventory or Health Matrix view, **Then** only actually discovered devices and links are listed, searchable by name, IP, MAC, or DPID and filterable by discovered zones, showing live port/link probe RTT, packet loss, and unconfigured flags.
3. **Given** OpenFlow port status changes, active probe updates, or steering actions/errors occur, **When** the operator inspects the Diagnostics / Event Console, **Then** chronological timestamped events, port state transitions, and explicit error messages are visible and searchable.

---

### User Story 5 - Workspace Navigation & Information Architecture (Priority: P3)

As a network operator, I want a clean, cohesive dark-first NOC navigation layout that organizes all project capabilities logically without clutter so that I can switch effortlessly between high-level overview, full-screen topology inspection, traffic engineering, AI/flow analytics, and system settings.

**Why this priority**: Clean layout and intuitive navigation ensure all monitoring and control tools fit harmoniously around the upgraded topology visualization, while remaining adaptable to light/dark preferences.

**Independent Test**: Can be tested independently by navigating across all top-level workspace sections, switching themes if supported, and confirming zero dead tabs or placeholder views exist.

**Acceptance Scenarios**:

1. **Given** the operator accesses the NOC web application, **When** navigating between workspace views, **Then** every navigation item corresponds to a real, data-backed capability of the PBL4 system organized into four primary views (`Dashboard`, `Topology Map`, `AI & Traffic Control`, and `Devices & Diagnostics`) plus a `Settings` modal.

### Edge Cases

- **Missing Backend Configuration**: When required backend connection settings are missing or malformed, the application surfaces an explicit configuration error rather than silently connecting to an assumed address.
- **Arbitrary / Replaced Network Topology**: When the backend loads an entirely different topology (different switch naming conventions, different number of paths $N \ge 1$, ring/mesh/leaf-spine structures, or custom zones), the UI adapts automatically with zero code modifications and zero assumptions about switch prefixes or Multi-WAN roles.
- **Parallel Links Between Same Switch Pair**: When multiple physical links connect the same pair of switches, the topology view renders each link distinctly with its own port identifiers, capacity, measured traffic, and congestion/down status without collapsing them into one edge.
- **Real-Time Stream Interruption**: When the live telemetry stream disconnects unexpectedly, the UI immediately notifies the operator of the lost live feed, attempts controlled reconnection, and never continues animating stale/cached data as live.
- **Incomplete Zone/Node Metadata**: When a discovered device or zone lacks expected metadata attributes, the UI surfaces an explicit warning indicator on the affected entity without crashing the page or silently fabricating default attributes.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST act strictly as a pure presentation consumer of the backend orchestration service, maintaining zero hardcoded network topologies, zero synthetic metric generators, zero hardcoded switch/host identifiers, and zero hardcoded capacities or congestion thresholds.
- **FR-002**: System MUST explicitly distinguish and display five operational states: (a) Backend Misconfigured (missing required environment configuration), (b) Backend Unreachable, (c) Backend Online / SDN Controller Disconnected, (d) Live Controller Connected & Network Idle, and (e) Live Controller Connected with Active Flows.
- **FR-003**: System MUST render each discovered topology node as a dark rounded-box card containing: a centered icon mapped deterministically from the device's configured type attribute, a corner status indicator dot, a border strictly reflecting device operational/metadata state—Online (green), Offline (red), or Unconfigured (dashed amber)—and the device label positioned cleanly outside/below the box; congestion warnings MUST be rendered strictly on links rather than node cards, and switch nodes carrying logical labels (`firewall`, `lb`) MUST explicitly disclose in tooltip and inventory details that they operate as pure OpenFlow forwarding switches unless otherwise implemented (Principle II).
- **FR-004**: System MUST support interactive topology manipulation including node drag-and-drop repositioning, zoom in, zoom out, fit-to-view, and node/link hover or click inspection. Inspecting/selecting a node MUST display its identity, addressing, zone, **Peak Port Load** (explicitly labeled as highest incident port load for reference rather than device-wide failure), and the list of all incident links connected to that node with each link's capacity, measured traffic, utilization percentage, and congested/down state. Custom dragged node positions MUST persist across page reloads for the current topology identifier, accompanied by an explicit "Reset Layout" action to restore automatic zone-and-tier layout.
- **FR-005**: System MUST support automatic topology-agnostic node layout based on discovered logical zones and tiers so any arbitrary topology renders legibly without hardcoded node IDs or coordinate tables.
- **FR-006**: System MUST render parallel physical links between the same pair of nodes separately (visually offset/curved so they do not overlap), displaying per-link capacity, measured traffic, authoritative congestion state (driven strictly by the backend link congestion indicator rather than hardcoded frontend thresholds), and down/unconfigured states.
- **FR-007**: System MUST animate packet transmission along topology links strictly when active flow paths or measured traffic (`> 0`) are reported by the backend, matching route colors (`DEFAULT_PATH` vs `STEERED_PATH`), and pausing all animations when the network is idle or disconnected.
- **FR-008**: System MUST stream real-time telemetry updates (bandwidth, AI prediction, latency, packet loss, active switches, active path, routing state, top flows, port events, and active probe metrics) with automatic reconnection, periodic topology synchronization (`2s`), and explicit stale/disconnected state handling.
- **FR-009**: System MUST present real-time and recent-history charts (retaining up to `120` observed samples) comparing actual bandwidth, AI-predicted bandwidth, and the active congestion threshold received from the backend, omitting unreceived data rather than fabricating zero baselines; when the backend connection is lost, the chart MUST freeze the previously observed history with an explicit disconnection marker without appending synthetic points.
- **FR-010**: System MUST allow operators to switch between Autonomous AI (`AUTO_AI`) and Manual (`MANUAL`) orchestration modes, adjust the congestion threshold ratio within backend-validated bounds, trigger path steering (`REROUTE`) to any dynamically discovered candidate path, and trigger route restoration (`RESTORE`); manual `REROUTE` and `RESTORE` controls MUST be disabled while `AUTO_AI` mode is active, accompanied by an explicit English prompt (`"Switch to MANUAL mode to perform manual steering."`).
- **FR-011**: System MUST support manual flow steering selection both when active heavy flows are observed (selecting an active flow to populate its 5-tuple match criteria) and when the network is idle (allowing operators to enter a custom 5-tuple flow match — source IP, destination IP, protocol, and destination port — to pre-install steering rules), while clearly surfacing backend validation errors whenever a request lacks valid criteria.
- **FR-012**: System MUST capture and visibly display all backend validation errors, HTTP errors, controller warnings, port status change events, and orchestration actions in both inline alerts and a unified chronological event console (retaining up to `100` recent deduplicated entries with category filtering and a Clear action).
- **FR-013**: System MUST provide searchable and zone-filterable views of discovered devices, physical links (including active probe RTT and packet loss), and active top heavy flows using only live backend data.
- **FR-014**: System MUST NOT assume binary `PRIMARY`/`BACKUP` path roles, `"wan"`/`"core"` domain framing, or switch naming prefixes anywhere in presentation logic or labels.
- **FR-015**: System MUST support both Dark Mode (default) and Light Mode with dedicated high-contrast color tokens for node cards, links, charts, and panels across both themes, while keeping all UI labels, tooltips, and prompts in consistent English.

### Key Entities

- **Topology Node**: Represents a discovered OpenFlow switch or endpoint device with unique identifier, optional datapath ID, configured type, display label/sublabel, logical zone, tier, IP/MAC addressing, operational status, peak incident-link utilization percentage ("Peak Port Load", nullable, reference-only indicator of the busiest attached port; authoritative congestion status resides on Topology Link), and unconfigured warning state.
- **Topology Link**: Represents a physical or logical link between two nodes with source/target identifiers, port numbers, configured capacity, measured throughput, RTT, packet loss, congestion flag, discovery status (`DISCOVERED`, `EXPECTED`, `DOWN`, `FALLBACK_DEFAULT`), and unconfigured state.
- **Active Flow Path**: Represents an active forwarding route installed by the SDN controller, containing flow identifier, source/target endpoints, ordered hop links/nodes, routing state (`DEFAULT` or `STEERED`), transit path ID, and display highlight color.
- **Candidate Transit Path**: Represents a dynamically discovered path option available for orchestration, defined by path ID, display label, bottleneck capacity, base delay, and OSPF cost.
- **Telemetry Snapshot**: Represents a point-in-time system observation containing connectivity status, connected switch count, AI checkpoint readiness, current and predicted bandwidth, latency, packet loss, active path ID, routing state, mode, threshold ratio/Mbps, top heavy flows, port events, and active probe link metrics.
- **Orchestration Event / Log**: Represents a timestamped record of system state changes, operator control commands, AI/policy transitions, port status events, or surfaced errors.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In automated and manual audits across 100% of frontend source files, zero hardcoded topology nodes/links, zero mock metric generators, zero silent error-swallowing blocks, and zero binary `PRIMARY`/`BACKUP` assumptions exist.
- **SC-002**: Under disconnected scenarios (backend stopped or SDN controller stopped), the NOC displays the accurate disconnected status and zero fabricated metrics/animations within 3 seconds of state change.
- **SC-003**: Under live traffic and path-steering scenarios, real-time telemetry updates and topology packet animations reflect backend flow changes within 2 seconds while maintaining smooth interactive panning, zooming, and node dragging on graphs of at least 35 nodes and 50 links.
- **SC-004**: Substituting a completely different valid network topology configuration (different node names, zone names, parallel links, and $N$ paths) renders accurately and supports full monitoring and manual/AI steering with zero frontend code changes.
- **SC-005**: Operators can complete end-to-end tasks—identifying a congested link, inspecting the top heavy flow, steering it to an alternate path, and verifying packet animation rerouting—in under 30 seconds with clear confirmation or explicit validation error feedback.

## Assumptions

- The backend service remains the sole source for all topology discovery, AI predictions, policy evaluation, active probe metrics, port status events, and OpenFlow steering execution.
- Backend API and real-time streaming endpoints already exist and expose all data entities listed in Key Entities; no backend logic changes are required for this frontend rebuild.
- Any topology replacement still conforms to the project's authoritative topology configuration validation rules before backend startup.
- Dark mode is the primary default visual theme optimized for NOC readability, and Light mode is supported via dedicated theme tokens with full contrast and status clarity.
