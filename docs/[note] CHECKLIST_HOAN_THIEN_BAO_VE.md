# [NOTE] Checklist Hoàn Thiện Thực Nghiệm & Chuẩn Bị Bảo Vệ Đồ Án

> File ghi chú nhắc việc trước khi nghiệm thu / bảo vệ đồ án. Mọi phiên AI hỗ trợ sau này khi kiểm tra mức độ hoàn thiện dự án cần đối chiếu và nhắc lại các mục `[ ]` dưới đây.

---

## 1. Ưu tiên số 1 — Chứng minh bằng số liệu đối chứng thực nghiệm live

- [ ] **Chạy thực nghiệm đối chứng cả 4 chế độ (`Case 0`, `Case 1`, `Case 2`, `Case 3`) trên Mininet + Ryu + Backend + UI:**
  - Chạy `scenarios/scenario_5_ai_rerouting_benchmark.yaml` (cùng `seed=42`) qua lần lượt 4 chế độ:
    1. `BASELINE_0` (Case 0 — Static Dijkstra / OSPF)
    2. `BASELINE_1` (Case 1 — Reactive Cost Steering theo tải hiện tại)
    3. `AUTO_AI_STEER` (Case 2 — Proactive AI-SDN Steering theo GRU `T+2s`)
    4. `AUTO_AI_SCALE` / `AUTO_AI` (Case 3 — Proactive AI Steering + Dynamic Bandwidth Scaling)
  - [ ] **Chạy thêm kịch bản tải tăng dốc (`ramp-load`) + bộ đối chứng 4 Case:**
    - Bổ sung 1 file kịch bản ramp trong `scenarios/` (tăng dần đều thay vì chỉ step-burst tức thời) để thấy rõ trên biểu đồ Web NOC: đường dự báo GRU `T+2s` vượt ngưỡng **trước** đường tải thực tế, giúp hệ thống chuyển sang `STEERED` **trước khi nghẽn xảy ra** — khắc phục lập luận *"chỉ tốt trên step-burst thì không khác reactive"* so với `Case 1`.
  - Dùng nút **Export CSV** trên biểu đồ `TrafficChart` ở Web NOC (hoặc bật công tắc `RECORD_RUN=case0`..`case3` khi chạy `make ryu` / `make backend` / `make topo` để tự động lưu `telemetry.csv`, `backend.log`, `ryu.log`, và `iperf/` dưới `logs/experiments/<ten_phien>/`) để tổng hợp thành bảng và biểu đồ so sánh đưa vào báo cáo/slide:
    - Thời gian mạng bị nghẽn (`>= 85%` utilization)
    - Tỷ lệ mất gói (`Packet Loss %`) & Độ trễ (`RTT` trung bình / P95)
    - Thời điểm/độ trễ phản ứng bẻ tuyến & số lần chuyển tuyến (kiểm tra route-flapping)
    - Chi phí mở rộng băng thông ước tính (`VNĐ/Mbps` khi kích hoạt `SCALE_UP` ở Case 3)

### 1.1. Cách chạy ghi log/CSV tự động theo từng Case (`RECORD_RUN`)

- **Chạy thường (TẮT ghi file, 0 overhead):** chạy `make ryu`, `make backend`, `make topo`, `make frontend` như bình thường.
- **Chạy đo thực nghiệm (BẬT ghi file cho từng lượt — đặt tên `RECORD_RUN` riêng để không ghi đè):**
  ```bash
  # Terminal 1 (Ryu Controller)
  make ryu RECORD_RUN=case3_seed42

  # Terminal 2 (Backend AI)
  make backend RECORD_RUN=case3_seed42

  # Terminal 3 (Mininet + Scaling Agent + iPerf3 logs)
  make topo RECORD_RUN=case3_seed42

  # Terminal 4 (Web NOC Dashboard)
  make frontend
  ```
  *(Thực hiện tương tự cho `case0_seed42`, `case1_seed42`, `case2_seed42`, `case3_seed42`; và nếu chạy thêm kịch bản tải tăng dốc ramp thì dùng `case1_ramp`, `case2_ramp`.)*
- **Dữ liệu tự động gom vào `logs/experiments/<RECORD_RUN>/`:**
  - `telemetry.csv`: toàn bộ chuỗi `0.5s` gồm `current_bandwidth_mbps`, `predicted_bandwidth_mbps`, `surge_threshold_mbps`, `active_path_capacity_mbps`, `latency_ms`, `packet_loss_pct`, `mode`, `active_path_id`, `routing_state`, `is_scaled`, `effective_capacity_mbps`, `last_scaling_action`, `last_scaling_reason`.
  - `backend.log`: toàn bộ log xử lý của Backend AI / Policy / Scaling.
  - `ryu.log`: toàn bộ log OpenFlow / Active Probing / FlowMod của Ryu Controller.
  - `iperf/*.log`: output chi tiết từng luồng `iperf3` client (Transfer, Bitrate, Jitter, Lost/Total Datagrams, Retransmits).

### 1.2. Mục tiêu chứng minh & Cách tổng hợp số liệu lên Slide/Báo cáo

- **4 luận điểm cần chứng minh (trên cùng đề bài `scenario_5_ai_rerouting_benchmark.yaml`, `seed=42`):**
  1. **Case 0 (`BASELINE_0`) vs Case 1 (`BASELINE_1`):** Chứng minh SDN động giải quyết nghẽn — cùng tải đầu vào, OSPF tĩnh nghẽn kéo dài với loss/RTT cao, còn SDN động tự bẻ tuyến khi chạm ngưỡng.
  2. **Case 1 (`BASELINE_1`) vs Case 2 (`AUTO_AI_STEER`):** Chứng minh AI GRU `T+2s` (rõ nhất trên kịch bản tải tăng dốc ramp) giúp chuyển sang `STEERED` **sớm hơn** trước khi `current_bandwidth_mbps` vượt `surge_threshold_mbps`, giảm/triệt tiêu thời gian nghẽn.
  3. **Case 2 (`AUTO_AI_STEER`) vs Case 3 (`AUTO_AI_SCALE`):** Chứng minh ở Đợt 1 (`~65 Mbps`) Case 3 vẫn chỉ bẻ tuyến (chi phí scale = `0`), còn ở Đợt 2 (`~115 Mbps` > tổng năng lực WAN) khi bẻ tuyến bất lực thì Case 3 tự `SCALE_UP` tuyến rẻ nhất (biên `20%`) để hết nghẽn rồi `SCALE_DOWN` sau `30s` hạ nhiệt.
  4. **Tính ổn định & trung thực:** Ít đổi tuyến (không route-flapping) và số liệu switch (`telemetry.csv`) khớp với đầu cuối (`iperf/*.log`).

- **Bảng chỉ số cần rút từ `telemetry.csv` và `iperf/*.log`:**
  - **Tổng thời gian nghẽn (giây):** Số dòng trong `telemetry.csv` có `current_bandwidth_mbps >= surge_threshold_mbps` (khi `surge_threshold_mbps > 0`) $\times 0.5\text{s}$.
  - **Thời điểm phản ứng (giây):** So sánh `epoch_sec` lúc `routing_state` đổi sang `STEERED` (hoặc `last_scaling_action == SCALE_UP`) với mốc tải thực tế chạm ngưỡng.
  - **Độ trễ RTT trung bình & P95 (ms):** Tính `mean` và `P95` trên cột `latency_ms` (bỏ dòng rỗng lúc `IDLE`).
  - **Tỷ lệ mất gói (`Packet Loss %`):** Lấy `packet_loss_pct` trong `telemetry.csv` **kèm** tổng kết `Lost/Total Datagrams (%)` ở cuối các file `iperf/*.log`.
  - **Số lần đổi tuyến & Chi phí Scale:** Đếm số lần chuyển `active_path_id` (trừ chuyển tiếp từ `IDLE`); và tính thời lượng `is_scaled == True` $\times$ `(effective_capacity_mbps - baseline_capacity_mbps)` $\times$ đơn giá `VNĐ/Mbps`.

- **Cách trình bày khi bảo vệ (5–10 phút):**
  - **Slide / Báo cáo:** Trình bày 1 biểu đồ đường theo thời gian so sánh 4 Case + 1 bảng/biểu đồ cột tổng hợp 5 chỉ số trên.
  - **Demo Live:** Chạy trực tiếp 1 lượt `Case 3` (hoặc đoạn cao điểm) để hội đồng thấy luồng thật, đồ thị WebSocket `0.5s`, bản đồ `@xyflow/react`, `SCALE_UP` nâng ngưỡng, rồi đối chiếu ngay file `telemetry.csv` & `iperf/*.log` sinh ra với bảng tổng kết trên slide.

---

## 2. Các hạng mục nghiệm thu thực tế & demo kỹ thuật khác

- [ ] **Hoàn tất nghiệm thu live Spec-Kit còn mở:**
  - `specs/001-noc-frontend-rebuild/tasks.md` (`T033`): chạy 4 kịch bản A, B, C, D trong `quickstart.md` với FastAPI + Ryu + Mininet và kiểm tra độ mượt pan/zoom/drag trên topology `>= 35` nodes / `>= 50` links.
  - `specs/002-dynamic-bandwidth-scaling/tasks.md` (`T025`): xác thực live `SCALE_UP` ở Wave 2 và `SCALE_DOWN` tự động sau `30.0s` cooldown dưới `60%` baseline.
- [x] **Chuẩn bị kịch bản demo tính Topology-Agnostic (điểm cộng lớn khi bảo vệ):**
  - Đã tạo sẵn cấu trúc mạng Data Center 3x3 Leaf-Spine (`backend_ai/config/topology_metadata_leaf_spine.json`, không chứa nhãn `wan`) kèm kịch bản `scenarios/scenario_leaf_spine_demo.yaml` và đồng bộ `TOPOLOGY_METADATA_PATH` xuyên suốt Ryu, `dpid_utils`, Backend, Mininet và `Makefile`.
  - Lệnh demo nhanh (mỗi terminal thêm `TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json`):
    - `make ryu TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json`
    - `make backend TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json`
    - `make topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json` (rồi chạy `scenario_leaf_spine_demo.yaml` từ UI hoặc `sudo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json PYTHONPATH=. python3 network/topo_v1.py -c scenarios/scenario_leaf_spine_demo.yaml`)
- [ ] **Chạy demo live chuyển đổi `TOPOLOGY_METADATA_PATH` trên Mininet + Ryu + Web NOC trước khi bảo vệ.**
- [ ] **Chạy kiểm chứng & đo 3 chỉ số trên Topology quy mô lớn (`backend_ai/config/topology_metadata_large.json` — 59 thiết bị: 25 switch + 34 host, 84 liên kết):**
  - *Cấu trúc:* `DMZ` + 4 chi nhánh (`BRANCH_A..D`) + `Regional Agg` (`19, 20`) + 4 tuyến `WAN` (`21..24`, hỗ trợ `Dynamic Bandwidth Scaling`) + `HQ Dual Core` (`7, 8`) + `Data Center` (`3, 4, 9, 10, 25`). Tạo qua `TOPOLOGY_METADATA_PATH` không sửa code Python/TypeScript, vừa chứng minh mở rộng trên cụm 2 Server (Server 1: Mininet/OVS, Server 2: Ryu + Backend AI) vừa đạt dư tiêu chí `>= 35 nodes / >= 50 links` của `T033`.
  - *Lệnh chạy nhanh:*
    - `make ryu TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json`
    - `make backend TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json`
    - `make topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json`
  - **3 chỉ số cần đo & ghi nhận khi chạy topo lớn:**
    1. **Thời gian khám phá đồ thị của Ryu + Backend:** thời gian từ lúc Mininet kết nối tới khi Ryu/LLDP và `TopologyService` đồng bộ đủ 59 thiết bị & 84 liên kết lên Web NOC.
    2. **Độ ổn định chu kỳ `poll_once()` (~`0.5s`):** đo phân bố chu kỳ polling trong `backend.log`, **so sánh trực tiếp** với lúc chạy 1 VM đơn lẻ từng bị vọt lên `1.24–2.54s` (xem `docs/MONITORING_SC4_EVALUATION.md`).
    3. **Độ mượt pan/zoom/drag trên `@xyflow/react`:** kiểm tra trực quan trên trình duyệt (Laptop Windows) khi dựng toàn bộ 59 nodes / 84 links kèm animation luồng.
- [ ] **Kiểm tra trạng thái các lỗi tooling/test phụ (nếu cần chạy full CI):**
  - Cài `httpx` trong `.venv` nếu chạy nhóm `tests/e2e_layer2/` dùng `TestClient` (`test_e2e_01`, `test_e2e_02`, `test_e2e_06`, `test_layer2_independent_acceptance.py`).
  - Cài `eslint` + `eslint-config-next` trong `frontend/` nếu cần chạy `npm run lint` tự động.
