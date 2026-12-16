# Phân Tích & Kế Hoạch Tái Cấu Trúc Toàn Diện: Xóa Bỏ `PRIMARY` / `BACKUP` Hướng Tới Kiến Trúc Đa Đường Động (Topology-Agnostic $N$-Path Architecture)

> **Tài liệu tham chiếu:** Hiến pháp dự án [`.specify/memory/constitution.md`](../.specify/memory/constitution.md) (Version 1.6.0 — **Principle VIII, IX, X, XI**)  
> **Cập nhật lần cuối:** 2026-11-19 (Sau khi merge nhánh `origin/feat/traffic-orchestration` và `origin/Huyen-dev`)

---

## 1. Giải Đáp Học Thuật & Kiến Trúc: Đa Đường ($N$-Path) Trên Cả 3 Thuật Toán

### 1.1. Có phải chỉ thuật toán Cost-Based mới đáp ứng được Topology có nhiều đường Backup, còn 2 thuật toán kia thì không?
👉 **KHÔNG PHẢI. Cả 3 thuật toán đều hoàn toàn hoạt động được trên bất kỳ Topology nào có $N$ đường kết nối ($N \ge 1$).**

Sự khác biệt giữa 3 thuật toán **không nằm ở số lượng đường mà chúng hỗ trợ**, mà nằm ở **hàm mục tiêu (Objective Function)** dùng để chọn ra đường đi từ tập các đường khả dụng $\mathcal{P} = \{P_1, P_2, \dots, P_N\}$:

| Thuật toán | Công thức chọn đường trên tập $N$ đường $\mathcal{P}$ | Đặc điểm & Phản ứng khi có nhiều đường truyền |
| :--- | :--- | :--- |
| **1. Baseline 0**<br/>*(Static OSPF Dijkstra)* | $$P^* = \arg\min_{p \in \mathcal{P}} \sum_{(u,v) \in p} \frac{\text{BW}_{\text{ref}}}{\text{BW}_{(u,v)}}$$ | - Tính tổng chi phí OSPF tĩnh cho toàn bộ $N$ đường và luôn chọn 1 đường có chi phí tĩnh nhỏ nhất (`default_path_id`).<br/>- **Khi nghẽn:** Tuyệt đối không bẻ tuyến (chấp nhận rớt gói).<br/>- **Khi đứt cáp vật lý (Link Down):** Dijkstra tự động chạy lại trên đồ thị còn lại và chọn đường tốt tiếp theo trong $N-1$ đường. |
| **2. Baseline 1**<br/>*(Least-Loaded Dynamic)* | $$P^* = \arg\min_{p \in \mathcal{P}} \left( \max_{(u,v) \in p} U_{(u,v)} \right)$$ | - Duyệt qua toàn bộ $N$ đường ứng viên và chọn đường có **mức sử dụng tải tại nút thắt cổ chai thấp nhất** ($U_p$ nhỏ nhất); nếu hòa nhau thì ưu tiên đường có băng thông dư (Residual BW) lớn nhất.<br/>- **Hạn chế:** Chỉ nhìn vào 1 chiều duy nhất là tải băng thông ($U_p$), bị "mù" về độ trễ ($D_p$) và tỷ lệ mất gói ($L_p$). Nếu một đường trong $N$ đường đang rảnh 0% tải nhưng bị suy hao cáp (rớt gói 20%) hoặc độ trễ cực cao, Baseline 1 vẫn chọn đường đó. |
| **3. Proposed Method**<br/>*(Cost-Based Smart Orchestration)* | $$P^* = \arg\min_{p \in \mathcal{P}} \left( \alpha U_p + \beta D'_p + \gamma L_p \right)$$ | - Đánh giá toàn diện cả 3 chiều trên tập $N$ đường: **Tải nút thắt ($U_p$) + Độ trễ chuẩn hóa ($D'_p$) + Tỷ lệ mất gói tích lũy ($L_p$)**.<br/>- Kết hợp **Selective Elephant Flow Rerouting**: Chỉ bóc tách riêng luồng voi (Elephant Flow 5-tuple) chuyển sang đường $P^*$ có $\text{Cost}(P^*)$ thấp nhất, giữ nguyên các luồng nhỏ (Mice Flows) trên đường cũ. |

---

## 2. Phát Hiện Quan Trọng Sau Khi Rà Soát Code Mới Merge (`30db627` & `80ab07b`)

Sau khi rà soát lại toàn bộ mã nguồn vừa được pull và merge từ nhánh `origin/feat/traffic-orchestration` (`30db627`) và `origin/Huyen-dev` (`423eb42` $\rightarrow$ `80ab07b`), có **4 điểm thay đổi lớn** so với trạng thái trước khi merge:

### 2.1. Điểm tích cực: Tầng `controller/routing/` đã có sẵn 3 Strategy hoàn toàn không phụ thuộc `PRIMARY` / `BACKUP`
Nhánh `feat/traffic-orchestration` đã bổ sung hoàn chỉnh 3 class chiến lược trong thư mục `controller/routing/`:
1. [`controller/routing/dijkstra.py`](../controller/routing/dijkstra.py) (`DijkstraRoutingStrategy`)
2. [`controller/routing/least_loaded.py`](../controller/routing/least_loaded.py) (`LeastLoadedRoutingStrategy`)
3. [`controller/routing/cost_based.py`](../controller/routing/cost_based.py) (`CostBasedRoutingStrategy`)

Cả 3 file này đều tìm tập đường đi ứng viên bằng thuật toán duyệt đồ thị BFS (`get_candidate_paths` với điều kiện loop-free và `len(path) <= shortest_len + max_extra_hops`) trực tiếp từ `context.links` mà **không hề sử dụng bất kỳ chuỗi `"PRIMARY"` hay `"BACKUP"` nào**. Đây là nền tảng lý tưởng để đồng bộ sang Backend AI.

### 2.2. Tình trạng Ryu Controller & Thống nhất phạm vi xử lý
* Ở commit `423eb42` (`fix: ryu_app.py & delete ryu_app_strategy`), toàn bộ file `controller/ryu_app_strategy.py` đã bị xóa để thống nhất chạy duy nhất qua [`controller/ryu_app.py`](../controller/ryu_app.py).
* **Quyết định thống nhất:** **Tuyệt đối KHÔNG merge ngược 373 dòng code cũ từ `ryu_app_strategy.py` vào `ryu_app.py`**. File `ryu_app.py` hiện tại đã được dọn sạch các mã nguồn rác và không còn vi phạm `constitution.md`. Phần tinh chỉnh và hoàn thiện logic nội bộ của Ryu Controller sẽ do bạn trong nhóm đảm nhiệm riêng để đảm bảo tuân thủ tuyệt đối các nguyên tắc của `constitution.md`.
* Dự án tập trung giải quyết bài toán cốt lõi: **Xóa bỏ hoàn toàn tư duy nhị phân `PRIMARY` / `BACKUP`** trên toàn bộ hệ thống (Metadata, Topology Service, Policy Engine, REST API Routes, Schemas, Telemetry Client, Scenario Engine, và Frontend).

### 2.3. File `backend_ai/services/path_tracer.py` đã được gỡ bỏ
* File `backend_ai/services/path_tracer.py` (nơi trước đây chứa dòng hardcode `is_backup = "s17" in path_nodes` và `active_path == "BACKUP"`) đã được xóa khỏi `backend_ai/services/` và chuyển vào thư mục tạm `backup/path_tracer.py`.
* [`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py) hiện chỉ lấy tuyến thực tế từ Ryu REST API `/v1.0/topology/active_routes` (đúng Principle VIII).
* Tuy nhiên, file unit test cũ [`tests/test_path_tracer.py`](../tests/test_path_tracer.py) vẫn đang import `backend_ai.services.path_tracer`, gây lỗi `ModuleNotFoundError` khi chạy test suite.

### 2.4. Hai điểm trong code mới merge cần chuẩn hóa theo Principle XI
1. **Trong [`tests/run_tri_algorithm_benchmark.py`](../tests/run_tri_algorithm_benchmark.py) (dòng 34–39):** Đang gán tạm `bl1.link_delays = {(12, 16): 10.0, (16, 7): 10.0, ...}` vì [`controller/ryu_app.py`](../controller/ryu_app.py) chưa có đoạn nạp `self.link_delays` và `self.link_capacities` từ `topology_metadata.json`. Khi hợp nhất logic nạp `link_delays` và `link_capacities` từ `30db627` vào `ryu_app.py`, đoạn hardcode trong benchmark này sẽ được xóa bỏ.
2. **Trong hàm `_reroute_elephant_flow` (từ commit `30db627`):** Khi cài đặt FlowMod `priority=20` cho luồng voi trên `new_path`, code mới chỉ cài chiều đi (Forward: `src_dpid` $\rightarrow$ `dst_dpid`), chưa cài chiều về đối xứng (Reverse: `dst_dpid` $\rightarrow$ `src_dpid` với cặp IP nguồn/đích đảo ngược). Khi đưa vào `ryu_app.py`, cần cài đặt đối xứng cả 2 chiều theo **Principle XI.3**.

---

## 3. Danh Sách Toàn Bộ Các File Đang Kiểm Tra Điều Kiện `PRIMARY` / `BACKUP` & Lý Do

Hiện tại trong dự án có **27 files đang hoạt động** sử dụng trực tiếp tư duy nhị phân `PRIMARY` / `BACKUP`, được chia thành 5 tầng kiến trúc:

### 3.1. Tầng Cấu hình & Metadata (2 files)
1. **[`network/config.py`](../network/config.py) (dòng 103–141)**:
   - **Đang làm gì:** Định nghĩa hằng số `PRIMARY_PATH_PORT`, `BACKUP_PATH_PORT`, `PRIMARY_WAN_SWITCH = "s16"`, `BACKUP_WAN_SWITCH = "s17"`, `WAN2_PATH_B_BW_MBPS`, `WAN3_BACKUP_BW_MBPS`.
   - **Tại sao lại làm vậy:** Ban đầu dự án được thiết kế xoay quanh kịch bản cố định 1 đường chính (`s16`) và 1 đường phụ (`s17`), nên gom thành hằng số để các module khác import.
2. **[`backend_ai/config/topology_metadata.json`](../backend_ai/config/topology_metadata.json) (dòng 400–763)**:
   - **Đang làm gì:** Gán thuộc tính `"role": "WAN2_PRIMARY"`, `"role": "WAN3_BACKUP"`, `"role": "WAN_PRIMARY_A"`, `"role": "WAN_BACKUP"` trên các liên kết.
   - **Tại sao lại làm vậy:** Dùng từ khóa tĩnh để đánh dấu đường nào là chính, đường nào là dự phòng thay vì để thuật toán tự suy ra từ trọng số đồ thị.

### 3.2. Tầng Ra Quyết Định & Điều Phối Backend AI (3 files)
3. **[`backend_ai/decision/policy.py`](../backend_ai/decision/policy.py) (dòng 48–85)**:
   - **Đang làm gì:** Hàm `evaluate()` kiểm tra cứng:
     - `if max_bw >= self.surge_threshold_mbps and current_path == "PRIMARY": return "REROUTE", {"target_path": "BACKUP", "target_port": BACKUP_PATH_PORT}`
     - `if max_bw < self.restore_threshold_mbps and current_path == "BACKUP": return "RESTORE", {"target_path": "PRIMARY", "target_port": PRIMARY_PATH_PORT}`
   - **Tại sao lại làm vậy:** Được thiết kế dưới dạng **Máy trạng thái nhị phân 2 nấc (2-State Toggle)**, chỉ biết chuyển đổi qua lại giữa 2 nhãn `"PRIMARY"` và `"BACKUP"`.
4. **[`backend_ai/api/routes.py`](../backend_ai/api/routes.py) (dòng 122–469)**:
   - **Đang làm gì:** Dùng biến `system_state["active_path"] = "PRIMARY"` hoặc `"BACKUP"`. Khi `apply_path_steering("PRIMARY")` thì gỡ bỏ flow reroute; khi `apply_path_steering("BACKUP")` thì cài đặt flow reroute.
   - **Tại sao lại làm vậy:** Gộp chung "tên đường đang chạy" và "trạng thái đã bẻ tuyến hay chưa" vào cùng 1 chuỗi nhị phân `"PRIMARY"` / `"BACKUP"`.
5. **[`backend_ai/schemas.py`](../backend_ai/schemas.py) (dòng 16, 69, 74–75)**:
   - **Đang làm gì:** Định nghĩa trường `active_path: str = "PRIMARY"`, `primary_capacity_mbps`, `backup_capacity_mbps`.
   - **Tại sao lại làm vậy:** Khóa cứng cấu trúc JSON trả về cho Web UI theo 2 đường chính/phụ.

### 3.3. Tầng Dịch Vụ Đồ Thị & Flow Manager (2 files)
6. **[`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py) (dòng 563–825)**:
   - **Đang làm gì:**
     - Quét chữ `"backup"` trong `label` hoặc `role` của node/link để gán `state = "REROUTED_BACKUP"` (màu cam) hoặc `"NORMAL_PRIMARY"` (màu xanh).
     - Hàm `get_path_steering_plan(target_path)` tìm các liên kết có `role` chứa chữ `"BACKUP"` hoặc `"PRIMARY"`.
   - **Tại sao lại làm vậy:** Dựa vào nhãn chữ trong metadata để tô màu đường đi trên giao diện và tìm cổng switch bẻ tuyến.
7. **[`controller/flow_manager.py`](../controller/flow_manager.py)**:
   - **Đang làm gì:** Trong docstring và comment mô tả việc nắn luồng sang đường dự phòng (Backup) và khôi phục về đường chính (Primary).
   - **Tại sao lại làm vậy:** Giải thích ngữ cảnh sử dụng của hàm `reroute_path()` và `delete_reroute_path()`.

### 3.4. Tầng Thu Thập Telemetry & Kịch Bản Mininet (2 files)
8. **[`controller/client.py`](../controller/client.py) (dòng 86–200)**:
   - **Đang làm gì:** Chia danh sách cổng WAN thành 2 tập `port_mapping["PRIMARY"]` và `port_mapping["BACKUP"]`. Trong `detect_active_path_profile()`, kiểm tra `prof["is_backup"]` để trả về chuỗi `"BACKUP"` hoặc `"PRIMARY"`.
   - **Tại sao lại làm vậy:** Để lọc tập cổng switch cần lấy số đo `port_stats` theo nhánh WAN đang hoạt động.
9. **[`network/scenario_engine.py`](../network/scenario_engine.py) (dòng 47, 328–347, 628)**:
   - **Đang làm gì:** Hàm `_determine_active_path()` kiểm tra xem `PRIMARY_WAN_SWITCH` (`s16`) có nằm trong `modified_links` (bị cắt cáp) hoặc lưu lượng vượt ngưỡng không để trả về `"BACKUP"` hoặc `"PRIMARY"`.
   - **Tại sao lại làm vậy:** Mô phỏng trạng thái tuyến khi chạy kịch bản ở chế độ `dry_run`.

### 3.5. Tầng Giao Diện Người Dùng Frontend (15 files) & Unit Tests (3 files)
10. **15 files trong `frontend/src/`** (`TopologyCanvas.tsx`, `DeviceUtilizationTable.tsx`, `SdnControlView.tsx`, `TrafficEngineeringView.tsx`, `ManualOrchestrationView.tsx`, `Header.tsx`, `SettingsModal.tsx`, `SettingsView.tsx`, `DeviceInventoryView.tsx`, `DeviceHeatmap.tsx`, `page.tsx`, `route.ts`, `simulator.ts`, `defaultTopology.ts`, `constants.ts`):
    - **Đang làm gì:** Kiểm tra `activePath === 'PRIMARY'` hoặc `'BACKUP'` để đổi màu badge, chọn công suất mẫu số (`primaryCapacity` vs `backupCapacity`), và hiển thị trạng thái.
    - **Tại sao lại làm vậy:** Giao diện Dashboard ban đầu được thiết kế cố định cho kịch bản đối chứng 2 đường.
11. **3 files trong `tests/`** (`test_topology_service.py`, `test_flow_manager.py`, và file cũ `test_path_tracer.py`):
    - **Đang làm gì:** Kiểm tra assert với các giá trị `"PRIMARY"`, `"BACKUP"`, `"NORMAL_PRIMARY"`, `"REROUTED_BACKUP"`.

### 3.6. Các Lỗ Hổng & Điểm Nghẽn Mới Phát Hiện Sau Kiểm Tra Đa Đường (Touchpoint Audit — Principle VIII, IX, X, XI)

Rà soát chuyên sâu ở các phase còn lại phát hiện thêm **10 điểm vi phạm tiềm ẩn** trong tầng Backend AI, Routing và Graph Services nếu nạp một topology mới:

1. **[`backend_ai/api/routes.py`](../backend_ai/api/routes.py) (dòng 179–180 & 196–200)**:
   - **Lỗi:** Fallback ngầm `fwd_match = match_fields or {"in_port": 1}` cho chiều đi khi `match_fields` là `None`, và **bỏ qua hoàn toàn việc cài đặt chiều về** (`reverse_rules`) vì `invert_match_fields(None)` trả về `None`.
   - **Tác động:** Trên topology mới, cổng vào có thể là port 2, 3, 4 $\implies$ OpenFlow switch không khớp gói tin; đồng thời gây hiện tượng **Định tuyến bất đối xứng (Asymmetric Routing / One-way FlowMod)**, vi phạm nghiêm trọng **Principle XI.3 (Bidirectional Symmetric Steering)**.

2. **[`backend_ai/api/routes.py`](../backend_ai/api/routes.py) (dòng 362–372 - Chế độ `BASELINE_1`)**:
   - **Lỗi:** Code gán cứng `alt_target = str(alt_cands[0]["path_id"])` và `match_fields={"in_port": 1}` cả khi REROUTE và RESTORE.
   - **Tác động:** Mang tư duy nhị phân ngầm (coi `alt_cands[0]` là đường backup duy nhất), không đánh giá tải thắt cổ chai giữa các đường ứng viên $P_1, \dots, P_N$ theo đúng bản chất của thuật toán Least-Loaded, đồng thời fix cứng cổng vào `in_port: 1`.

3. **[`backend_ai/api/routes.py`](../backend_ai/api/routes.py) (dòng 574–576 & 584 - Endpoint `/control`)**:
   - **Lỗi:** Khi caller không truyền `target_path_id`, code tự ý fallback chọn `alt_cands[0]`; khi không có elephant flow, lại fallback ngầm `{"in_port": 1}`.
   - **Tác động:** Bỏ qua thuật toán chấm điểm đa mục tiêu, cưỡng ép bẻ thô toàn bộ cổng 1 sang tuyến thay thế đầu tiên.

4. **[`backend_ai/api/routes.py`](../backend_ai/api/routes.py) (dòng 278–279, 412, 596)**:
   - **Lỗi:** Fallback `path_capacity = policy_engine.capacity_mbps` (vốn là `None`) khi không lấy được dung lượng của tuyến.
   - **Tác động:** Tại dòng 312 (`if bw > path_capacity:`) và dòng 606 (`round(curr_cap * ...)`), tiến trình FastAPI sẽ crash ngay lập tức với lỗi `TypeError: '>' not supported between instances of 'float' and 'NoneType'`.

5. **[`backend_ai/api/websocket.py`](../backend_ai/api/websocket.py) (dòng 65)**:
   - **Lỗi:** Đọc khóa cũ `"active_path": system_state["active_path"]`.
   - **Tác động:** Khóa `active_path` đã bị xóa khỏi `system_state` và thay bằng `active_path_id` cùng `routing_state`. Khi client kết nối WebSocket `/ws/telemetry`, tiến trình sẽ ném `KeyError: 'active_path'` và ngắt kết nối.

6. **[`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py) (dòng 1267–1281)**:
   - **Lỗi:** Phân loại quy tắc nắn luồng trong Fabric Discovery dựa trên việc kiểm tra cứng nhãn `if str(n_info.get("type", "")).lower() == "core": rev_rules.append(rule) else: fwd_rules.append(rule)`.
   - **Tác động:** Trên mọi topology mới không gắn nhãn type `"core"` (như Leaf-Spine, Mesh, Ring, hoặc mạng mang type `"spine"`, `"aggregation"`), toàn bộ switch láng giềng bị đẩy vào `fwd_rules`, còn `reverse_rules` bị rỗng (`[]`). Hệ thống mất hoàn toàn khả năng nắn luồng chiều về.

7. **[`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py) (dòng 468–475 & 492–498)**:
   - **Lỗi:** Dùng string heuristic quét từ khóa `"core"` trong tên/nhãn switch để fallback gán profile `default_core` (1000M) hoặc `default_access` (100M).
   - **Tác động:** Tự bịa thông số băng thông thay vì fail-fast cảnh báo thiếu dữ liệu theo Principle VIII.1 & X.

8. **[`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py) (dòng 1121–1123)**:
   - **Lỗi:** Điều kiện `if len(p) < 3: continue` trong `discover_transit_paths()`.
   - **Tác động:** Loại bỏ hoàn toàn các tuyến nối trực tiếp 1-hop ($S_{\text{src}} \leftrightarrow S_{\text{dst}}$, đường đi có 2 hop: `[src, dst]`), chỉ tìm các đường vòng qua switch thứ 3.

9. **[`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py) (dòng 1129–1166)**:
   - **Lỗi:** Khóa cứng mô hình bẻ tuyến cho cấu trúc 3-Switch (`Edge -> WAN -> Core`): chỉ sinh rule cho switch kề trước (`p[idx-1]`) và kề sau (`p[idx+1]`) của `transit_node`.
   - **Tác động:** Nếu đường đi có từ 4 hop trở lên, các switch trung gian còn lại dọc theo tuyến đường không được cài FlowMod, làm đứt gãy luồng chuyển tiếp.

10. **[`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py) (dòng 874–875)** & **[`policy.py`](../backend_ai/decision/policy.py) (dòng 150–151)**:
    - **Lỗi:** `get_active_path_metrics()` nuốt lỗi trả về `(0.0, 0.0)` khi không tìm thấy tuyến; trong `policy.py`, code tự ý silent fallback mượn dung lượng của `candidate_paths[0]["capacity_mbps"]` khi `curr_path` không tồn tại trong danh sách ứng viên.
    - **Tác động:** Che giấu lỗi sai lệch ID tuyến, tính sai ngưỡng kích hoạt quá tải và gây sập server dây chuyền.

---

## 4. Kế Hoạch Chỉnh Sửa Toàn Bộ Dự Án (6 Phases)

Để xóa bỏ hoàn toàn sự phụ thuộc vào `PRIMARY` / `BACKUP` và đảm bảo tuân thủ tuyệt đối **Principle XI (Topology-Agnostic Zero-Code-Modification Architecture)** trong [`.specify/memory/constitution.md`](../.specify/memory/constitution.md), dự án sẽ được tái cấu trúc theo **6 Phases** dưới đây:

```mermaid
flowchart TD
    P1["Phase 1: Chuẩn hóa Metadata & Config<br/>Loại bỏ hằng số & role PRIMARY/BACKUP cứng"] --> P2["Phase 2: Dynamic Multi-Path Discovery<br/>Tự động tìm default_path_id & candidate_paths từ đồ thị"]
    P2 --> P3["Phase 3: Multi-Path Policy & Steering API<br/>Tách active_path_id và routing_state (DEFAULT / STEERED)"]
    P3 --> P4["Phase 4: Telemetry Client & Scenario Engine<br/>Đo đạc theo path_id động trên đồ thị"]
    P4 --> P5["Phase 5: Frontend UI Động<br/>Render danh sách tuyến & trạng thái từ API"]
    P5 --> P6["Phase 6: Unit Tests & Arbitrary Topology Proof<br/>Kiểm thử với cả Topo hiện tại và Topo mới bất kỳ"]
```

---

### Phase 1: Chuẩn Hóa Cấu Hình & Metadata (`topology_metadata.json`, `network/config.py`)
**Mục tiêu:** Loại bỏ các nhãn và hằng số gắn cứng với mô hình 2 đường Primary/Backup.
1. **[`backend_ai/config/topology_metadata.json`](../backend_ai/config/topology_metadata.json)**:
   - Thay các nhãn `"WAN2_PRIMARY"`, `"WAN3_BACKUP"`, `"WAN1_PATH_A"`, `"WAN_BRANCH_B_BACKUP"` bằng định danh trung tính mô tả đúng liên kết vật lý (ví dụ `"role": "WAN_TRANSIT_15"`, `"role": "WAN_TRANSIT_16"`, `"role": "WAN_TRANSIT_17"`), phân biệt tuyến dựa hoàn toàn vào thuộc tính vật lý `bandwidth` và `delay` trong `link_profiles`.
   - Chuẩn hóa nhãn node từ `"WAN3 (Backup)"` thành `"WAN3 (Path C)"`, Core switches từ `"Master Core"` / `"Backup Core"` thành `"Core Switch 1"` / `"Core Switch 2"`.
2. **[`network/config.py`](../network/config.py)**:
   - Đánh dấu deprecated các hằng số `PRIMARY_PATH_PORT`, `BACKUP_PATH_PORT`, `PRIMARY_WAN_SWITCH`, `BACKUP_WAN_SWITCH` và cấm sử dụng trong bất kỳ logic điều phối mạng mới nào.
3. **Phân tích tác động liên hoàn (Touchpoint Audit - Principle IX & XI)**:
   - *Tác động:* Khi xóa chuỗi `"PRIMARY"` và `"BACKUP"` khỏi `topology_metadata.json`, các hàm ở Phase 2 (`topology_service.py`) và Phase 4 (`client.py`) nếu còn tìm chuỗi `"BACKUP"` trong `role` sẽ không tìm thấy liên kết.
   - *Cấm tuyệt đối vi phạm Hiến pháp:* Không được "chữa cháy" tạm thời bằng cách hardcode ID switch (như kiểm tra `"17"` hay `"16"`). Thay vào đó, phải triển khai ngay Phase 2 để chuyển đổi toàn diện sang cơ chế khám phá đồ thị động (Dynamic Graph Discovery).

---

### Phase 2: Nâng Cấp Engine Đồ Thị Đa Đường Động Thuần Túy (`topology_service.py`)
**Mục tiêu:** Tự động khám phá mọi tuyến đường song song/trung chuyển bằng thuật toán duyệt đồ thị (Graph Simple Paths) giữa Source và Destination.
- **Triệt tiêu 100% định kiến ngữ nghĩa (Zero Semantic Hardcoding)**: Không phụ thuộc vào các nhãn `"core"`, `"switch"` hay `"wan"`.
- **Hỗ trợ mọi chiều luồng (Full Directional Agnostic)**: Luồng xuôi (Branch $\to$ DC), luồng ngược (DC $\to$ Branch - Group 4), hay luồng ngang (Branch $\leftrightarrow$ Branch) đều tự động tìm đúng điểm phân kỳ chiều đi (Forward Divergence Point) và điểm phân kỳ chiều về (Reverse Divergence Point).
- **Hỗ trợ mọi cấu trúc Topology**: Mesh, Ring, Leaf-Spine, Fat-Tree, Multi-WAN.
- **Cơ chế An Toàn Toán Học**:
  - *ECMP Deterministic Tie-Breaker (Nguy cơ 1)*: Sắp xếp các tuyến theo `(ospf_cost, -capacity_mbps, str(path_id))` nhằm đảm bảo thứ tự chọn tuyến 100% tất định và chống hiện tượng Route Flapping khi có 2 tuyến bằng điểm.
  - *Separation of Concerns (Nguy cơ 2)*: `topology_service.py` chỉ phụ trách tầng hiện trạng đồ thị vật lý tĩnh (Dijkstra SPF danh định). Tải động thực tế ($U_p$) và dự báo AI thuộc trách nhiệm độc quyền của Tầng Quyết Định Chính Sách (Phase 3 trong `backend_ai/decision/policy.py`).
  - *Network Partition Guard (Nguy cơ 3)*: Khi mạng bị phân mảnh/chia cắt không tìm thấy đường đi giữa Source và Destination, hệ thống phát cảnh báo `[TopologyService ERROR]`, gán `default_path_id = None` và trả về tập luật rỗng `{}` an toàn, tuyệt đối không văng ngoại lệ `IndexError` hay `KeyError`.

1. **Hàm `discover_transit_paths(source_id=None, target_id=None)` trong [`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py)**:
   - Xây dựng đồ thị có hướng $G = (V, E)$ từ danh sách liên kết vật lý `links` và `link_profiles`:
     - Mỗi liên kết có trọng số: Băng thông (`bandwidth`), Độ trễ (`delay`), Chi phí OSPF tĩnh: $\text{ospf\_cost} = \frac{1000.0}{\text{bandwidth}} + \text{delay}$.
   - **Chế độ 1 - Flow-Specific (Khi có cặp `source_id` và `target_id`)**:
     - Xác định switch gắn với Nguồn ($S_{\text{src}}$) và switch gắn với Đích ($S_{\text{dst}}$) từ `source_id` / `target_id` hoặc trích xuất từ luồng hoạt động thực tế do Ryu Controller giám sát (`active_routes`).
     - Dùng thuật toán tìm tất cả các đường đi đơn không chu trình (All Simple Loop-Free Paths qua DFS) từ $S_{\text{src}}$ đến $S_{\text{dst}}$:
       $$P_1 = [S_{\text{src}}, v_{1,1}, \dots, S_{\text{dst}}], \quad P_2 = [S_{\text{src}}, v_{2,1}, \dots, S_{\text{dst}}], \quad \dots, \quad P_N = [S_{\text{src}}, v_{N,1}, \dots, S_{\text{dst}}]$$
     - Với mỗi đường đi $P_k$:
       - `capacity_mbps` = $\min_{(u, v) \in P_k} \text{bandwidth}(u, v)$ (băng thông thắt cổ chai).
       - `base_delay_ms` = $\sum_{(u, v) \in P_k} \text{delay}(u, v)$ (tổng độ trễ tích lũy).
       - `ospf_cost` = $\sum_{(u, v) \in P_k} \text{ospf\_cost}(u, v)$ (tổng chi phí OSPF tĩnh).
       - **Forward Rules (Chiều đi):** Trên đường đi $P_k$, sinh FlowMod tại switch phân kỳ hướng về đích $S_{\text{dst}}$.
       - **Reverse Rules (Chiều về):** Trên đường về đảo ngược $P_k^{\text{rev}}$, sinh FlowMod tại switch phân kỳ hướng về nguồn $S_{\text{src}}$ (kèm match fields đảo ngược `src <-> dst`).
   - **Chế độ 2 - Fabric Topology Discovery (Khi caller không truyền `source_id`/`target_id`)**:
     - Tuyệt đối KHÔNG đoán mò endpoint theo đường kính đồ thị (Graph Diameter) hay fallback ngầm sang IP mặc định của `network/config.py`.
     - Thay vào đó, hệ thống khám phá cấu trúc vật lý các switch trung chuyển (WAN/Transit Nodes) trực tiếp từ đồ thị liên kết.
     - Tính toán `capacity_mbps`, `base_delay_ms`, `ospf_cost` của từng tuyến trung chuyển độc lập với luồng, gán `forward_rules = []` và `reverse_rules = []` (quy tắc nắn luồng chỉ được sinh khi có luồng lưu lượng cụ thể).
2. **Tự động xác định `default_path_id`**:
   - Tuyến có `ospf_cost` nhỏ nhất (hoặc `capacity_mbps` lớn nhất khi hòa, và `str(path_id)` nhỏ nhất khi hòa hoàn toàn) được tự động chọn làm `default_path_id` (chính là Shortest Path theo Dijkstra OSPF).
3. **Cập nhật `get_path_steering_plan(target_path, source_id=None, target_id=None)`**:
   - Nếu `target_path` là `"PRIMARY"` hoặc `"DEFAULT"`: Trả về quy tắc của `default_path_id`.
   - Nếu `target_path` là `"BACKUP"` (tương thích ngược tạm thời cho các caller cũ trước khi chuyển sang Phase 3): Chọn tuyến thay thế tốt nhất từ danh sách các tuyến khác `default_path_id`. Gắn thẻ `# WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_BACKUP_PATH_ALIAS]`.
   - Nếu `target_path` là một `path_id` cụ thể (ví dụ hop trung chuyển hoặc hash của đường đi): Trả về quy tắc tương ứng của tuyến đó.
4. **Trạng thái hiển thị luồng (`active_flow_paths`) trong `get_unified_topology()`**:
   - Đối chiếu đường đi thực tế do Controller báo cáo với `default_path_id`:
     - Nếu đường đi trùng với `default_path_id`: gán `state = "NORMAL_PRIMARY"` (hoặc `"DEFAULT_PATH"`), màu sắc zone chuẩn (`zone_color`).
     - Nếu đường đi trùng với một tuyến thay thế: gán `state = "REROUTED_BACKUP"` (hoặc `"STEERED_PATH"`), màu sắc cảnh báo (`#f97316`).

---

### Phase 3: Nâng Cấp Bộ Chọn Đường Đa Tuyến & API Điều Phối (`policy.py`, `routes.py`, `schemas.py`) — [ĐÃ HOÀN THÀNH ✅]
**Mục tiêu:** Thay thế máy trạng thái 2 nấc (`PRIMARY`/`BACKUP`) bằng bộ chọn đường đa mục tiêu trên $N$ đường.
> [!IMPORTANT]
> **Checklist Dọn Dẹp Kế Thừa (Touchpoint Clean-up Checklist)**:
> Khi triển khai Phase 3, các module sau bắt buộc phải xóa bỏ toàn bộ chuỗi hardcode tương thích ngược ở Phase 2:
> 1. Trong [`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py): Xóa bỏ nhánh fallback chuỗi `"PRIMARY"` và `"BACKUP"` (`# WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_BACKUP_PATH_ALIAS]`) trong `get_path_steering_plan()`. Hàm này sẽ chỉ chấp nhận `target_path_id` hợp lệ và bắt buộc truyền `source_id`/`target_id`.
> 2. Trong [`backend_ai/decision/policy.py`](../backend_ai/decision/policy.py) & [`backend_ai/api/routes.py`](../backend_ai/api/routes.py): Thay thế toàn bộ tham số chuỗi `"PRIMARY"` / `"BACKUP"` bằng `target_path_id: str` động. (Đã hoàn thành và xác nhận qua bộ test `tests/test_policy_engine.py`).

1. **[`backend_ai/decision/policy.py`](../backend_ai/decision/policy.py)**:
   - Tách rõ trạng thái:
     - `active_path_id`: Định danh tuyến hiện tại (mặc định khởi tạo bằng `default_path_id`).
     - `routing_state`: `"DEFAULT"` (đang ở tuyến mặc định) hoặc `"STEERED"` (đang bẻ tuyến).
   - Khi tải hiện tại hoặc tải AI dự báo trên `active_path_id` vượt ngưỡng `active_path_capacity * surge_threshold_ratio`:
     - Duyệt tập `candidate_paths` (loại trừ tuyến đang nghẽn), chấm điểm từng tuyến theo hàm chi phí đa mục tiêu của thuật toán đề xuất (Multi-Objective Cost):
       $$\text{Cost}(p) = \alpha U_p + \beta D'_p + \gamma L_p$$
     - Tuyến có $\text{Cost}(p)$ nhỏ nhất được chọn làm `best_candidate`.
     - *Lưu ý kiến trúc (Separation of Concerns)*: `policy.py` thuần túy là bộ não điều phối của giải pháp AI đề xuất, **tuyệt đối không nhúng `if-else` các thuật toán đối chứng (Baseline 0, Baseline 1)** vào đây. Các Baseline được chạy độc lập dưới dạng controller riêng (`controller/baseline_controller.py`, `controller/baseline_least_loaded_controller.py`) khi thực hiện các bài đo đạc so sánh (Benchmarking).
     - Trả về hành động `"REROUTE"` cùng `target_path_id = best_candidate.path_id`.
   - Khi tải giảm xuống dưới ngưỡng an toàn `restore_threshold` và `active_path_id != default_path_id`:
     - Trả về hành động `"RESTORE"` về `target_path_id = default_path_id`.

2. **[`backend_ai/api/routes.py`](../backend_ai/api/routes.py) & [`backend_ai/schemas.py`](../backend_ai/schemas.py)**:
   - **Giải quyết triệt để vấn đề ở Mục 3.2 (L69–L74)**:
     - *Trong `schemas.py`*: Xóa bỏ 2 trường dung lượng tĩnh `primary_capacity_mbps` và `backup_capacity_mbps`. Bổ sung trường danh sách đa đường `available_paths: List[PathInfo]` chứa đầy đủ thông tin của $N$ tuyến (ID, nhãn, dung lượng, độ trễ danh định, OSPF cost). Bổ sung `active_path_id: str` và `routing_state: str` (`"DEFAULT"` | `"STEERED"` | `"IDLE"`). Nhờ đó, schema hoạt động chuẩn xác trên MỌI topology bất kỳ (2 đường, 3 đường, 5 đường...) mà không bị ép cứng 2 biến.
     - *Trong `routes.py`*: Cập nhật biến runtime `system_state` lưu trữ `active_path_id` động và `routing_state`.
     - Cập nhật hàm điều phối `apply_path_steering(target_path_id, source_id=None, target_id=None, match_fields=None)`:
       - Nếu `target_path_id == default_path_id`: Tự động suy luận là hành động **RESTORE** $\implies$ Gỡ bỏ các flow bẻ tuyến ưu tiên, trả luồng về đường đi mặc định của Dijkstra.
       - Nếu `target_path_id != default_path_id`: Tự động suy luận là hành động **REROUTE** $\implies$ Cài đặt cặp FlowMod đối xứng hai chiều dẫn luồng qua tuyến `target_path_id`.
       - Truyền rõ ngữ cảnh luồng (`match_fields` 5-tuple hoặc cặp `source_id`/`target_id`) để chỉ áp dụng FlowMod lên các switch nằm trên đường đi thực tế của luồng đó.

---

### Phase 4: Nâng Cấp Telemetry Client & Scenario Engine (`controller/client.py`, `network/scenario_engine.py`) — [ĐÃ HOÀN THÀNH ✅]
1. **[`controller/client.py`](../controller/client.py)**:
   - Nạp cấu hình `wan_profiles` động từ `TopologyService` (hoặc đồ thị metadata), loại bỏ hoàn toàn thuộc tính `"is_backup"` và việc rà soát từ khóa `"backup"` trong metadata.
   - Thay vì gom cổng vào 2 tập cố định `port_mapping["PRIMARY"]` và `port_mapping["BACKUP"]`, ánh xạ động danh sách cổng theo từng `path_id` trong `wan_port_map["path_to_ports"]`.
   - Hàm `detect_active_path_profile()` trả về trực tiếp `path_id` thực tế mà luồng đang đi qua (hoặc `"IDLE"` khi không có luồng) thay vì ép về chuỗi nhị phân `"PRIMARY"` / `"BACKUP"`.
   - Hàm `send_telemetry()` truyền lên Backend API các trường định danh động: `active_path_id: str`, `routing_state: str` (`"DEFAULT"` | `"STEERED"` | `"IDLE"`), đồng thời bảo toàn trường legacy `active_path` phục vụ tương thích Frontend trước Phase 5.
2. **[`network/scenario_engine.py`](../network/scenario_engine.py)**:
   - Trong chế độ `dry_run`, xác định tuyến mặc định (`default_path_id`) và tập đường khả dụng động từ cấu hình đồ thị `TopologyService.discover_transit_paths()` thay vì import và kiểm tra cứng các hằng số `PRIMARY_WAN_SWITCH`, `WAN2_PATH_B_BW_MBPS`, `WAN3_BACKUP_BW_MBPS`.
   - Hàm `_determine_active_path(current_bw)` tự động phát hiện liên kết bị ngắt cáp (`modified_links`) để loại bỏ tuyến hỏng khỏi danh sách ứng viên, so sánh tải với ngưỡng động `capacity * SURGE_THRESHOLD_UTILIZATION` của tuyến mặc định để chọn tuyến thay thế tối ưu theo Dijkstra OSPF Cost.
   - `_sync_telemetry_to_backend()`, `_record_benchmark_tick()`, và `cleanup()` đồng bộ telemetry và tính toán độ trễ, tổn thất gói tin hoàn toàn dựa trên thông số động của `active_path_id` lấy từ `paths_dict`.
3. **Đồng bộ hóa ảnh hưởng ngược tới các Phase trước (Principle IX & XI)**:
   - **[`backend_ai/schemas.py`](../backend_ai/schemas.py)**: Bổ sung 2 trường `active_path_id: Optional[str]` và `routing_state: Optional[str]` vào schema `TelemetryData`.
   - **[`backend_ai/api/routes.py`](../backend_ai/api/routes.py)**: Trong endpoint `receive_telemetry()`, tự động cập nhật `system_state["active_path_id"]` và `system_state["routing_state"]` từ dữ liệu telemetry gửi lên (giải quyết triệt để lỗi trước đó khi `system_state["active_path_id"]` không được cập nhật từ telemetry post).
4. **Kiểm chứng hoàn tất qua bộ test suite**:
   - `tests/test_phase4_telemetry_scenario.py` (9/9 tests passed, bao gồm cả Arbitrary Topology Proof với 3 tuyến mới `s201`, `s202`, `s203`).
   - `tests/test_scenario_engine.py` (5/5 tests passed).

---

### Phase 5: Đồng Bộ Frontend Dashboard Động (`frontend/src/...`) [HOÀN TẤT]
> [!IMPORTANT]
> **Checklist Dọn Dẹp Kế Thừa (Touchpoint Clean-up Checklist)**:
> Khi triển khai Phase 5, toàn bộ các điểm neo tương thích ngược (Legacy Compatibility Anchors) được gắn thẻ `# WARNING: HARDCODED / MOCK / FALLBACK - [LEGACY_UI_COMPAT]` ở Phase 2, Phase 3, và Phase 4 bắt buộc phải được dọn dẹp sạch sẽ:
> 1. Trong [`backend_ai/services/topology_service.py`](../backend_ai/services/topology_service.py):
>    - Xóa bỏ giá trị trạng thái cũ `"NORMAL_PRIMARY"` và `"REROUTED_BACKUP"` trong `get_unified_topology()`.
>    - Đổi chuẩn trạng thái luồng sang: `state: "DEFAULT_PATH" | "STEERED_PATH"`.
> 2. Trong [`backend_ai/schemas.py`](../backend_ai/schemas.py):
>    - Trong model `NetworkStatusResponse`: Xóa bỏ 3 trường legacy `active_path`, `primary_capacity_mbps`, `backup_capacity_mbps`.
>    - Trong model `TelemetryData`: Xóa bỏ trường legacy `active_path`.
> 3. Trong [`backend_ai/api/routes.py`](../backend_ai/api/routes.py):
>    - Xóa bỏ key runtime legacy `system_state["active_path"]` trong `get_network_status()`, `ryu_polling_loop()`, và `receive_telemetry()`.
>    - Trong `receive_telemetry()`: Xóa bỏ hoàn toàn nhánh fallback chuyển đổi chuỗi legacy `elif telemetry.active_path:` (nơi gán `PRIMARY` -> `default_path_id`, `BACKUP` -> `alts[0]`). Hệ thống sẽ chỉ tiếp nhận `telemetry.active_path_id`.
> 4. Trong [`controller/client.py`](../controller/client.py):
>    - Trong `send_telemetry()`: Xóa bỏ việc gửi trường legacy `"active_path": legacy_active_path`.
>    - Trong `_load_wan_ports_from_metadata()`: Xóa bỏ 2 tập legacy `port_mapping["PRIMARY"]` và `port_mapping["BACKUP"]`.
> 5. Trong [`network/scenario_engine.py`](../network/scenario_engine.py):
>    - Trong `_sync_telemetry_to_backend()` và `cleanup()`: Xóa bỏ việc gửi trường legacy `"active_path": legacy_active_path`.

1. Thay thế các phép kiểm tra cứng `activePath === 'PRIMARY'` / `'BACKUP'` hoặc `node.id.includes('17')` trong các component Frontend bằng dữ liệu động từ API:
   - Sử dụng `routing_state === 'STEERED'` (hoặc `flow.state === 'STEERED_PATH'`) để hiển thị màu cam cảnh báo khi bẻ tuyến và màu xanh khi ở tuyến mặc định (`'DEFAULT'`).
   - Lấy dung lượng đường truyền (`active_path_capacity_mbps`) và danh sách thiết bị/đường truyền trực tiếp từ phản hồi của Backend API.

---

### Phase 6: Cập Nhật Unit Tests & Kiểm Chứng Tính Tổng Quát (`tests/...`)
1. Cập nhật các bài test trong `tests/test_topology_service.py`, `tests/test_flow_manager.py`, `tests/test_baseline_controller.py`, `tests/test_baseline_least_loaded.py`, `tests/test_cost_based_routing.py`.
2. **Bổ sung bài test kiểm chứng Nguyên tắc XI (Arbitrary Topology Proof Test)**:
   - Tạo một cấu hình đồ thị hoàn toàn mới trong test (ví dụ: 4 đường trung chuyển song song với các switch mang ID mới `s101`, `s102`, `s103`, `s104`, các băng thông `100M`, `40M`, `25M`, `10M`).
   - Chứng minh hệ thống tự động tìm ra `default_path_id = "s101"`, tự động bẻ tuyến đối xứng 2 chiều sang `"s102"` khi `"s101"` nghẽn, và tự động nhảy sang `"s103"` nếu `"s102"` bị rớt gói cao — **mà không cần sửa bất kỳ dòng code nào của hệ thống**.
