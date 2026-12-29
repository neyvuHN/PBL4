# Feature Specification: Dynamic Bandwidth Scaling

**Feature Branch**: `002-dynamic-bandwidth-scaling`  
**Created**: 2026-12-19  
**Status**: Draft  
**Input**: User description: "Mở rộng băng thông động (Dynamic Bandwidth Scaling): Kích hoạt khi AI dự báo tổng lưu lượng sắp vượt quá tổng năng lực khả dụng của tất cả các tuyến ứng viên; ưu tiên mở rộng tuyến có chi phí thuê bao thấp nhất (hoặc tuyến trục chính) theo các bậc băng thông đủ gánh phần lưu lượng dư thừa cộng thêm 20% biên độ an toàn; tự động hạ băng thông về mức cũ sau khi lưu lượng thực tế và dự báo đều giảm xuống dưới 60% capacity ban đầu và duy trì ổn định trong 30–60 giây."

## Clarifications

### Session 2026-12-19

- **Trigger Condition (Topology-Agnostic)**: When no path is currently scaled (`is_scaled == false`), bandwidth scaling MUST trigger only when traffic demand (`max(current_bandwidth, predicted_bandwidth)`) exceeds the aggregate safe capacity across all available candidate paths—summed over distinct bottleneck links (`sum(distinct_bottleneck_capacity * congestion_ratio)`) so paths sharing a bottleneck link are never double-counted (after zero-cost path rerouting cannot absorb the aggregate overload). Once a path is already scaled to an intermediate tier (`is_scaled == true`), upward escalation to a higher tier triggers whenever demand exceeds the active scaled path's congestion threshold (`effective_capacity * congestion_ratio`) and no un-congested alternative path can carry the load.
- **Scaling Target & Tier Selection**: Candidate scalable paths are evaluated using the `scaling_cost_per_mbps` and `scaling_tiers_mbps` declared on their upgradable links in authoritative topology metadata. The target capacity is calculated as `max(current_bw, predicted_bw) * (1.0 + safety_margin_ratio)` (20% safety margin), selecting the lowest tier `>= target_capacity` (or the highest configured tier if demand exceeds all tiers). Among eligible paths, the system selects the path with the lowest total incremental scaling cost `sum((tier_capacity - link_base_capacity) * link_scaling_cost_per_mbps)` across constituent links whose `link_base_capacity < tier_capacity`, breaking ties by lowest base delay and then the default shortest path.
- **Multi-Link Path Consistency**: When a path is selected for scaling, all constituent links along that path whose baseline capacity is below `selected_tier_mbps` MUST be scaled synchronously up to `selected_tier_mbps`, while higher-capacity links (`>= selected_tier_mbps`) remain unchanged (and do not require `scaling_tiers_mbps` metadata) so downstream hops never bottleneck and core/access links are never throttled down.
- **Scale-Down Hysteresis**: Scale-down restores all scaled links back to their baseline capacities when BOTH current measured bandwidth and AI-predicted bandwidth remain strictly below `60%` of the baseline capacity continuously for **`30.0` seconds** (configurable in metadata within the `30–60s` window, measured by elapsed wall-clock time rather than fixed tick counts).
- **Cross-Environment Control Plane**: Data-plane link rate updates MUST be executed dynamically via an explicit control channel to the privileged network emulation runner (lookup by link endpoints rather than hardcoded interface names), supporting both co-located and split-host deployments.
- Q: Hệ thống kích hoạt mở rộng băng thông khi nào so với chuyển tuyến? → A: Chỉ kích hoạt khi `max(current_bw, predicted_bw)` vượt quá tổng năng lực an toàn (`sum(path_capacity * congestion_ratio)`) của các tuyến ứng viên (sau khi chuyển tuyến đơn thuần không còn đủ tải).
- Q: Khi tuyến đa chặng có cả liên kết thắt cổ chai và liên kết tốc độ cao, hệ thống nâng cấp liên kết nào và tính chi phí ra sao? → A: Chỉ nâng cấp các liên kết thành phần có băng thông `< selected_tier_mbps` (giữ nguyên liên kết `>= selected_tier_mbps` kể cả khi không khai báo tier); chi phí tuyến bằng tổng `(selected_tier_mbps - link_base_bw) * link_scaling_cost_per_mbps` trên các liên kết được nâng cấp.
- Q: Khi tuyến mở rộng khác `active_path_id` hiện tại thì xử lý luồng định tuyến ra sao? → A: Đồng thời chuyển/khôi phục luồng sang đúng tuyến vừa mở rộng thành công (`RESTORE` nếu là `default_path_id`, ngược lại `REROUTE`) ngay sau khi nâng cấp tầng dữ liệu.
- Q: Khi hệ thống không ở `AUTO_AI` (ví dụ chuyển sang `MANUAL`) trong lúc tuyến đang mở rộng băng thông thì xử lý ra sao? → A: Tạm dừng hoàn toàn auto `SCALE_UP`/`SCALE_DOWN`, giữ nguyên băng thông hiện tại (không tự hạ ngang giữa chừng) và tạm dừng/reset bộ đếm 30s; khi bật lại `AUTO_AI`, cơ chế tự động thu hồi sau 30s an toàn tiếp tục hoạt động bình thường.
- Q: Nếu liên kết trên tuyến đang mở rộng bị đứt (`down_links`) thì xử lý trạng thái đang scale và các liên kết còn sống ra sao? → A: Ngoài phạm vi tính năng này (Out of Scope) — không bổ sung luồng thu hồi/chuyển đổi scaling đặc biệt khi đứt cáp; chỉ giữ hành vi loại trừ `down_links` khỏi đồ thị ứng viên như hiện có để không làm crash vòng lặp.
- Q: Có cần thêm thao tác mở rộng/hạ băng thông thủ công qua API hoặc dashboard ngoài `AUTO_AI` không? → A: Không — cơ chế mở rộng/thu hồi chỉ chạy hoàn toàn tự động trong `AUTO_AI`; API và dashboard chỉ hiển thị trạng thái `ScalingState` ở chế độ chỉ đọc (không bổ sung lệnh scale thủ công).
- Q: Khi tuyến đã mở rộng lên bậc trung gian mà tải tiếp tục tăng thì việc nâng lên bậc cao hơn thực hiện ngay hay chờ cooldown? → A: Nâng bậc ngay ở chu kỳ telemetry tiếp theo (`<= 1.0s`, không áp dụng cooldown cho chiều tăng); chỉ áp dụng `scale_down_hold_sec` (`30s`) cho chiều hạ băng thông.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Proactive Cost-Optimal Bandwidth Scale-Up Under Multi-Path Saturation (Priority: P1)

As a network operator running autonomous traffic orchestration, I want the system to automatically expand link bandwidth on the lowest-cost eligible path whenever AI-predicted or measured traffic exceeds the aggregate capacity of all available paths, so that extreme traffic surges do not cause packet drops or prolonged congestion even after alternative rerouting options are exhausted.

**Why this priority**: When heavy demand exceeds the combined capacity of every available path, path rerouting alone cannot prevent congestion. Automated scale-up with a 20% safety margin is the core business capability of this feature.

**Independent Test**: Can be tested independently by feeding a sustained traffic surge exceeding the combined capacity of all discovered candidate paths into the autonomous decision loop and verifying that: (1) the system selects the lowest-cost scalable path, (2) computes the required tier covering `demand * 1.20`, (3) enforces the new rate across all links of the selected path in the data plane, and (4) updates runtime path capacity and congestion thresholds accordingly.

**Acceptance Scenarios**:

1. **Given** the network is in autonomous orchestration mode and all discovered candidate paths have finite baseline capacities declared in authoritative metadata, **When** measured or AI-predicted traffic exceeds the congestion threshold of the active path while at least one alternative path remains under its congestion threshold, **Then** the system performs path rerouting rather than scaling bandwidth.
2. **Given** measured or AI-predicted traffic exceeds the aggregate safe capacity across distinct bottleneck links (`sum(distinct_bottleneck_capacity * congestion_ratio)`) of all available candidate paths (zero-cost rerouting cannot absorb the total load), **When** the autonomous policy evaluates the telemetry cycle, **Then** the system selects the eligible path with the minimum total incremental scaling cost `sum((tier - link_base_capacity) * link_scaling_cost_per_mbps)` across constituent links whose `link_base_capacity < tier`, chooses the smallest configured tier `>= demand * 1.20`, and applies the upgraded bandwidth along that path (leaving links `>= tier` unchanged).
3. **Given** a path has already been scaled up to an intermediate tier (e.g., 100 Mbps) and traffic climbs further beyond that tier's congestion threshold while no alternative path remains under its own congestion threshold for that demand, **When** the required capacity with the 20% safety margin exceeds the current scaled tier, **Then** the system escalates immediately on that telemetry cycle (no upward cooldown delay) to the next higher configured tier (e.g., 120 Mbps or 150 Mbps) up to the maximum configured tier.
4. **Given** a bandwidth scale-up command fails to reach or apply on the data-plane runner, **When** the failure occurs, **Then** the system logs an explicit error, preserves the previous baseline capacity in runtime state (no false success or silent capacity inflation), and surfaces the failure warning.

---

### User Story 2 - Safe Hysteresis-Protected Scale-Down & Cost Recovery (Priority: P1)

As a network operator, I want the system to automatically revert scaled links back to their baseline capacities only after both actual and predicted traffic stay safely below 60% of the baseline capacity continuously for 30 seconds, so that temporary lulls do not trigger wasteful oscillation while sustained off-peak periods recover subscription costs.

**Why this priority**: Scaling up without automated, jitter-safe scale-down wastes leased bandwidth budget; conversely, scaling down too eagerly causes bandwidth flapping.

**Independent Test**: Can be tested independently starting from a scaled-up state (e.g., 120 Mbps on a 50 Mbps baseline path) by keeping both current and predicted traffic below 60% of baseline capacity (`< 30 Mbps`) and verifying that scale-down does NOT occur before `30.0` seconds elapse, resets immediately if any spike `>= 30 Mbps` occurs mid-window, and executes cleanly back to baseline capacity (`50 Mbps`) once `30.0` consecutive seconds are satisfied.

**Acceptance Scenarios**:

1. **Given** a path is currently scaled above its baseline capacity, **When** both measured bandwidth and AI-predicted bandwidth drop below 60% of the baseline capacity for less than the configured hold window (`30.0` seconds), **Then** the system keeps the scaled bandwidth active and tracks the elapsed cooldown duration without reverting.
2. **Given** the cooldown timer is progressing while traffic is below 60% of baseline capacity, **When** either measured bandwidth or AI-predicted bandwidth rises to or above 60% of baseline capacity before `30.0` seconds complete, **Then** the cooldown timer resets to zero and scaling remains active.
3. **Given** both measured bandwidth and AI-predicted bandwidth remain strictly below 60% of baseline capacity continuously for at least `30.0` seconds, **When** the policy evaluates the next cycle, **Then** the system reverts all constituent links of the scaled path back to their original baseline capacities and updates runtime path capacity and congestion thresholds back to baseline values.

---

### User Story 3 - Runtime Capacity Synchronization & Operational Visibility (Priority: P2)

As a network operator, I want runtime path capacities, congestion thresholds, and scaling status to stay synchronized whenever bandwidth scales up or down, so that monitoring dashboards and downstream policy checks reflect true active link limits rather than stale baseline capacities.

**Why this priority**: If runtime capacity remains stuck at the baseline value after scaling up, the policy engine and monitoring views will falsely flag healthy traffic as congested on every subsequent polling cycle.

**Independent Test**: Can be tested independently by triggering a scale-up and inspecting the live telemetry status output, verifying that effective path capacity reflects the newly applied tier, congestion threshold scales proportionally (`effective_capacity * congestion_ratio`), and scale-down restores the original baseline capacity.

**Acceptance Scenarios**:

1. **Given** a path's bandwidth has been scaled from a baseline capacity to a higher tier, **When** telemetry status is queried or streamed, **Then** the reported active path capacity and derived congestion threshold reflect the scaled tier, and scaling state indicates the active scaled capacity and baseline capacity.
2. **Given** the topology configuration is replaced with a different arbitrary graph whose links declare valid `scaling_tiers_mbps` and `scaling_cost_per_mbps`, **When** the system runs, **Then** dynamic scaling discovers eligible paths and applies scaling strictly from metadata and runtime topology without requiring any code modifications.
3. **Given** a path is currently scaled above its baseline capacity and the operator switches the system out of `AUTO_AI` (e.g., to `MANUAL` or baseline modes), **When** traffic surges or drops below 60% of baseline capacity, **Then** automatic `SCALE_UP` and `SCALE_DOWN` are both paused, the current scaled bandwidth is preserved unchanged, and the 30s scale-down cooldown timer does not advance until `AUTO_AI` is re-enabled (after which normal 30s safe scale-down evaluation resumes).

---

### Edge Cases

- What happens when total demand with the 20% safety margin exceeds even the highest configured tier in `scaling_tiers_mbps`? The system MUST scale up to the highest available tier rather than failing or inventing an unconfigured rate, and log a warning that demand exceeds maximum scalable capacity.
- What happens when a path has links below `selected_tier_mbps` that do not declare `scaling_tiers_mbps` or `scaling_cost_per_mbps` in authoritative metadata? Such paths are excluded from scaling candidates (without guessing costs or tiers); higher-capacity links already `>= selected_tier_mbps` do not require scaling metadata and remain untouched. If no scalable path exists at all, the system logs an explicit warning and leaves link capacities unchanged.
- What happens when a scaled path experiences a physical link failure (`down_links`)? Physical link-failure failover/re-scaling during active scaling is explicitly **out of scope** for this feature; standard topology discovery simply treats `down_links` as unavailable (`cost = inf`) and excludes them from candidate paths without crashing the policy loop.
- What happens if `scale_down_hold_sec` is configured outside valid bounds (e.g., `<= 0`) or `safety_margin_ratio` / `scale_down_ratio` are missing or invalid in metadata? The system MUST fail fast at initialization with a descriptive `KeyError` or `ValueError` rather than falling back to hardcoded defaults.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST read all bandwidth-scaling parameters—including `safety_margin_ratio` (`0.20`), `scale_down_ratio` (`0.60`), `scale_down_hold_sec` (`30.0`), per-link `scaling_tiers_mbps`, and per-link `scaling_cost_per_mbps`—exclusively from authoritative topology metadata, failing fast with explicit errors if required configuration keys are missing or invalid.
- **FR-002**: System MUST trigger bandwidth scale-up and scale-down evaluations exclusively in `AUTO_AI` mode: (a) when no path is currently scaled (`is_scaled == false`), scale-up triggers only if `max(current_bandwidth, predicted_bandwidth)` exceeds aggregate safe capacity deduplicated across distinct bottleneck links (`sum(distinct_bottleneck_capacity * congestion_ratio)`) of all candidate paths (ensuring zero-cost rerouting handles sub-aggregate loads first without double-counting shared links); (b) when a path is already scaled to an intermediate tier (`is_scaled == true`), upward tier escalation triggers immediately if `max(current_bandwidth, predicted_bandwidth)` exceeds the active scaled path's congestion threshold (`effective_capacity * congestion_ratio`) and no alternative candidate path has sufficient safe capacity to absorb the demand; and (c) when switching out of `AUTO_AI`, both auto scale-up and auto scale-down MUST pause while preserving the active scaled bandwidth and pausing/resetting the scale-down hold timer until `AUTO_AI` resumes.
- **FR-003**: System MUST compute required capacity as `max(current_bandwidth, predicted_bandwidth) * (1.0 + safety_margin_ratio)` and select the lowest configured tier in `scaling_tiers_mbps` greater than or equal to the required capacity (capping at the maximum configured tier if demand exceeds all tiers), allowing immediate upward tier escalation on the very next telemetry cycle whenever demand exceeds the current scaled tier (no scale-up cooldown delay).
- **FR-004**: System MUST evaluate all candidate scalable paths in a topology-agnostic manner by summing incremental scaling costs `sum((selected_tier_mbps - link_base_capacity_mbps) * link_scaling_cost_per_mbps)` across constituent links whose `link_base_capacity_mbps < selected_tier_mbps` and selecting the minimum-cost path (breaking ties by lowest base delay and then default path preference), without hardcoding device names, path IDs, or port numbers.
- **FR-005**: System MUST enforce rate changes synchronously across all constituent links along the selected path whose baseline capacity is `< selected_tier_mbps` (leaving links with capacity `>= selected_tier_mbps` unchanged) by dynamically resolving link endpoint interfaces on the data-plane runner rather than using hardcoded interface names.
- **FR-006**: System MUST verify data-plane rate enforcement succeeded before updating runtime effective capacity, logging an explicit `ERROR` and keeping runtime state unchanged if enforcement fails.
- **FR-007**: System MUST synchronize the updated effective capacity into runtime path discovery and telemetry status outputs immediately upon successful scaling so subsequent congestion checks evaluate utilization against the new effective capacity, and if the scaled path differs from `active_path_id`, MUST simultaneously steer or restore active traffic onto that scaled path (`RESTORE` when equal to `default_path_id`, otherwise `REROUTE`).
- **FR-008**: System MUST execute automatic scale-down back to baseline capacities only when BOTH `current_bandwidth` and `predicted_bandwidth` remain strictly below `baseline_capacity_mbps * scale_down_ratio` continuously for at least `scale_down_hold_sec` seconds of elapsed monotonic time, resetting the timer immediately on any sample at or above that threshold.
- **FR-009**: System MUST expose clear read-only scaling state attributes (whether scaling is active, scaled path identifier, baseline capacity, active effective capacity, and hold timer progress) in telemetry snapshots for monitoring consumers, without introducing manual scale-up or manual revert control actions.
- **FR-010**: System MUST prevent silent fallbacks or mocked scaling confirmations: if the data-plane scaling executor is unreachable or rejects a rate change, the failure MUST be logged and surfaced explicitly.

### Key Entities *(include if feature involves data)*

- **ScalingPolicyConfig**: Authoritative threshold rules loaded from metadata, containing `safety_margin_ratio` (`0.20`), `scale_down_ratio` (`0.60`), and `scale_down_hold_sec` (`30.0`).
- **ScalableLinkSpec**: Per-link scaling metadata attached to links in topology metadata, defining `scaling_tiers_mbps` (ordered capacity steps in Mbps) and `scaling_cost_per_mbps` (subscription cost weight per added Mbps).
- **ScalingState**: Runtime orchestration state tracking `is_scaled`, `scaled_path_id`, `baseline_capacity_mbps`, `effective_capacity_mbps`, `scale_down_since_monotonic` (cooldown timer start), and `last_scaling_reason`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: When aggregate demand exceeds the combined capacity of all candidate paths during overload scenarios (e.g., 115 Mbps peak), the system automatically scales the minimum-cost path within 1 telemetry cycle (`<= 1.0s` from threshold breach) to a tier covering `demand * 1.20` (or the maximum configured tier).
- **SC-002**: Zero packet loss or false re-triggering occurs due to stale capacity tracking after scaling: once scaled, computed utilization and congestion thresholds immediately reflect the scaled tier across all downstream monitoring outputs.
- **SC-003**: When traffic drops below `60%` of baseline capacity, zero premature scale-downs occur before `30.0` continuous seconds elapse, and scale-down completes within 1 telemetry cycle once `30.0` continuous safe seconds are reached.
- **SC-004**: Replacing the topology metadata with any arbitrary multi-path graph declaring valid `scaling_tiers_mbps` and `scaling_cost_per_mbps` works with 100% accuracy without modifying any application source code.
- **SC-005**: Automated unit and integration tests achieve 100% pass rate covering scale-up selection, multi-tier escalation, 30s scale-down hysteresis (including mid-window reset), error handling when the executor fails, and runtime capacity synchronization.

## Assumptions

- The network emulation runner executes with root privileges on Linux and exposes a local control channel reachable by the backend orchestration service.
- All upgradable links belonging to a scalable transit path (`link_base_capacity < selected_tier_mbps`) declare compatible `scaling_tiers_mbps` definitions, with the path's effective scalable ceiling determined by the intersection/minimum maximum tier across those upgradable links.
- Baseline capacities of bottleneck links targeted for scaling remain below or equal to the lowest scale-up tier declared in their `scaling_tiers_mbps`, while higher-capacity core/access links (`>= selected_tier_mbps`) remain untouched.
- The existing AI traffic forecasting model remains valid across scaled bandwidth ranges without retraining because it normalizes input windows dynamically relative to local peak values.
