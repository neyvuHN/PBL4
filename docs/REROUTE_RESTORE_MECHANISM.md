# Cơ chế Điều phối Lưu lượng `REROUTE` và `RESTORE` (Thực tế Triển khai)

> **Phạm vi tài liệu:** Mô tả chính xác 100% cơ chế `REROUTE` (bẻ luồng) và `RESTORE` (khôi phục tuyến mặc định) đã được triển khai trong mã nguồn thực tế tại `backend_ai/decision/policy.py`, `backend_ai/api/routes.py`, `backend_ai/adapters/sdn/flow_manager.py` và `backend_ai/services/topology_service.py`.

---

## 1. Các Actor Tham gia & Vai trò

1. **`PolicyEngine` (`backend_ai/decision/policy.py`):**
   - Bộ não ra quyết định. Nhận `current_bw`, `predicted_bw`, `active_path_id`, `candidate_paths`, `default_path_id`, `live_metrics`.
   - Đánh giá ngưỡng tải động theo `capacity_mbps` của tuyến hiện tại và tuyến mặc định, áp dụng bộ đếm trễ Hysteresis (`_consecutive_normal_count`), chấm điểm các tuyến thay thế bằng `calculate_path_cost()` và trả về hành động `"REROUTE"`, `"RESTORE"`, hoặc `"NONE"`.
2. **FastAPI Orchestrator (`backend_ai/api/routes.py`):**
   - Tiếp nhận kết quả từ `PolicyEngine` qua `_apply_auto_policy_action()` (chế độ `AUTO_AI`) hoặc từ API thủ công (`POST /api/v1/...`).
   - Trích xuất `elephant_match` từ `system_state["top_flows"]` bằng `extract_elephant_flow_match()`.
   - Gọi `apply_path_steering()` để điều phối cài đặt hoặc gỡ bỏ luật OpenFlow, sau đó đồng bộ `system_state` qua `_sync_steering_state()`.
3. **`TopologyService` (`backend_ai/services/topology_service.py`):**
   - Cung cấp danh sách tuyến ứng viên (`discover_transit_paths()`) và kế hoạch nắn luồng đối xứng (`get_path_steering_plan()` trả về `forward_rules` và `reverse_rules`).
4. **`FlowManager` (`backend_ai/adapters/sdn/flow_manager.py`):**
   - Giao tiếp trực tiếp với Ryu Controller qua REST API (`ryu.app.ofctl_rest`).
   - Thực thi `reroute_path()` (`/stats/flowentry/add`) và `delete_reroute_path()` (`/stats/flowentry/delete`) với `REROUTE_COOKIE = 100` và `EXACT_COOKIE_MASK = 0xFFFFFFFFFFFFFFFF`.
5. **Ryu Controller (`ryu.app.ofctl_rest` + `AutonomousSdnController`):**
   - Nhận lệnh HTTP POST JSON từ `FlowManager` và đẩy `OFPFlowMod` xuống các Open vSwitch (OVS).

---

## 2. Luồng Tương tác Giữa Các Actor (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    participant PE as PolicyEngine<br/>(policy.py)
    participant API as FastAPI Orchestrator<br/>(routes.py)
    participant TS as TopologyService<br/>(topology_service.py)
    participant FM as FlowManager<br/>(flow_manager.py)
    participant Ryu as Ryu Controller<br/>(ofctl_rest / OVS)

    Note over PE,API: Chu kỳ đánh giá AUTO_AI
    API->>PE: evaluate(current_bw, predicted_bw, active_path_id, candidate_paths, default_path_id, live_metrics)
    PE-->>API: ("REROUTE", {target_path_id, cost, ...}) hoặc ("RESTORE", {target_path_id: default_path_id, ...})

    alt Action == "REROUTE"
        API->>API: extract_elephant_flow_match(top_flows, target_path_id)
        alt elephant_match is None
            API-->>API: Hoãn nắn tuyến (Cấm fallback match={})
        else Có elephant_match tường minh
            API->>TS: get_path_steering_plan(target_path_id, source_id, target_id)
            TS-->>API: {forward_rules, reverse_rules}
            loop Cho mỗi rule trong forward_rules & reverse_rules
                API->>FM: reroute_path(dpid, target_port, match_fields, priority=200)
                FM->>Ryu: POST /stats/flowentry/add (cookie=100, cookie_mask=0, priority=200)
                Ryu-->>FM: HTTP 200 OK
            end
            API->>API: _sync_steering_state(target_p, default_path_id, elephant_match)
        end
    else Action == "RESTORE"
        API->>TS: discover_transit_paths()
        TS-->>API: sorted_paths (lấy tập all_dpids)
        loop Cho mỗi dpid trong all_dpids
            API->>FM: delete_reroute_path(dpid, match_fields=None, priority=200)
            FM->>Ryu: POST /stats/flowentry/delete (cookie=100, cookie_mask=0xFFFFFFFFFFFFFFFF, priority=200)
            Ryu-->>FM: HTTP 200 OK
        end
        API->>API: _sync_steering_state(default_path_id, default_path_id, None)
    end
```

---

## 3. Chi tiết Điều kiện, Ràng buộc & Mã nguồn Chứng minh

### 3.1. Điều kiện Kích hoạt `REROUTE` & `RESTORE` (`backend_ai/decision/policy.py`)
1. **Kiểm tra hợp lệ vật lý (Fail-Fast):**
   - `current_bw < 0` hoặc `predicted_bw < 0` $\rightarrow$ `raise ValueError`.
   - Tuyến hiện tại (`curr_path`) hoặc `default_path_id` thiếu `capacity_mbps` hoặc `<= 0` $\rightarrow$ `raise KeyError` / `ValueError`.
2. **Ngưỡng động (Dynamic Thresholds):**
   - `surge_trigger_bw = round(active_capacity * self.surge_threshold_ratio, 2)`
   - `restore_trigger_bw = round(default_capacity * self.restore_ratio, 2)` (tính trên `default_capacity` để chống *Permanent Starvation* & *Route Flapping*).
   - `max_bw = max(current_bw, predicted_bw)`
3. **Kịch bản `RESTORE` (Ưu tiên kiểm tra trước `REROUTE`):**
   - Điều kiện: `curr_path != str(default_path_id)` VÀ `max_bw < restore_trigger_bw`.
   - **Ràng buộc Hysteresis:** Phải duy trì `max_bw < restore_trigger_bw` liên tiếp ít nhất `self.consecutive_normal_threshold` chu kỳ (được bảo vệ bởi `self._state_lock`). Nếu chưa đủ, trả về `"NONE"`; nếu một chu kỳ vượt ngưỡng, reset `_consecutive_normal_count = 0`.
4. **Kịch bản `REROUTE`:**
   - Điều kiện: `max_bw >= surge_trigger_bw`.
   - Lọc bỏ `curr_path` khỏi `candidate_paths`. Nếu không còn ứng viên hoặc mọi ứng viên có `cost == float("inf")`, trả về `"NONE"`.
   - Sắp xếp ứng viên theo `(cost, -capacity_mbps, path_id)` và chọn tuyến tốt nhất.

```python
# backend_ai/decision/policy.py (trích đoạn evaluate)
        if default_path_id and curr_path != str(default_path_id):
            if max_bw < restore_trigger_bw:
                with self._state_lock:
                    self._consecutive_normal_count += 1
                    current_count = self._consecutive_normal_count

                if current_count >= self.consecutive_normal_threshold:
                    with self._state_lock:
                        self._consecutive_normal_count = 0
                    return "RESTORE", {
                        "action": "RESTORE",
                        "target_path_id": str(default_path_id),
                        "target_capacity_mbps": default_capacity,
                        "consecutive_normal_cycles": current_count,
                        ...
                    }
```

### 3.2. Ràng buộc Thực thi tại Orchestrator (`backend_ai/api/routes.py`)
- **Bắt buộc `match_fields` tường minh (Principle VIII):** Trong `_apply_auto_policy_action()`, nếu `extract_elephant_flow_match()` trả về `None`, hệ thống **hoãn nắn tuyến** chứ tuyệt đối không fallback về `match={}` (vì `match={}` sẽ bẻ toàn bộ lưu lượng mạng thay vì chỉ luồng voi).
- **Cài đặt đối xứng (Symmetric Steering):** `apply_path_steering()` cài đặt cả `forward_rules` và `reverse_rules` cho `REROUTE`.
- **Gỡ bỏ toàn diện khi `RESTORE`:** Khi `target_path_id` là `"RESTORE"`, `"DEFAULT"`, hoặc trùng `default_path_id`, `apply_path_steering()` thu thập toàn bộ `dpid` từ `sorted_paths` và gọi `delete_reroute_path(dpid=dp, match_fields=None, priority=200)`.

### 3.3. Cô lập Luật OpenFlow bằng Cookie (`backend_ai/adapters/sdn/flow_manager.py`)
- **`REROUTE` (`/stats/flowentry/add`):** Gắn `cookie = REROUTE_COOKIE (100)`, `cookie_mask = 0`, `priority = 200` (đè lên luật mặc định `priority = 10`, `cookie = 0`).
- **`RESTORE` (`/stats/flowentry/delete`):** Gắn `cookie = REROUTE_COOKIE (100)` và `cookie_mask = EXACT_COOKIE_MASK (0xFFFFFFFFFFFFFFFF)` để **chỉ xóa đúng các luật bẻ tuyến**, tuyệt đối không xóa nhầm luật định tuyến mặc định (`cookie = 0`).

---

## 4. Bộ Câu hỏi Phản biện & Trả lời (22 Câu: Từ Cơ bản đến Nâng cao)

### Phần A: Cơ bản (Kiến thức nền tảng & Luồng hoạt động)
1. **Hỏi:** Tại sao `REROUTE` dùng `priority = 200` trong khi luật định tuyến mặc định của controller dùng `priority = 10`?
   **Đáp:** Trong OpenFlow, switch khớp gói tin theo thứ tự `priority` giảm dần. Đặt `priority = 200` giúp luật bẻ tuyến luôn được ưu tiên khớp trước luật mặc định (`priority = 10`) mà không cần xóa luật mặc định.
2. **Hỏi:** `REROUTE_COOKIE = 100` có tác dụng gì?
   **Đáp:** Cookie đóng vai trò như "nhãn đánh dấu" (tag) để phân biệt các Flow Entry do AI Orchestrator cài đặt (`cookie = 100`) với các Flow Entry mặc định của Ryu Controller (`cookie = 0`).
3. **Hỏi:** Khi thực hiện `RESTORE`, hệ thống gửi lệnh gì tới Ryu Controller?
   **Đáp:** `FlowManager.delete_reroute_path()` gửi HTTP POST tới `/stats/flowentry/delete` với `cookie = 100`, `cookie_mask = 0xFFFFFFFFFFFFFFFF` và `priority = 200` trên tất cả các switch tham gia nắn tuyến.
4. **Hỏi:** Tại sao `RESTORE` không cần cài đặt lại luật cho tuyến mặc định?
   **Đáp:** Vì luật mặc định (`priority = 10`, `cookie = 0`) chưa bao giờ bị xóa. Khi luật `priority = 200` bị gỡ bỏ, gói tin tự động rơi xuống khớp lại với luật `priority = 10` (tuyến Dijkstra mặc định).
5. **Hỏi:** Điều kiện nào để `PolicyEngine` kích hoạt `REROUTE`?
   **Đáp:** Khi `max(current_bw, predicted_bw) >= active_capacity * surge_threshold_ratio` VÀ có ít nhất một tuyến ứng viên thay thế khác `curr_path` có `cost != inf`.
6. **Hỏi:** `PolicyEngine` lấy `candidate_paths` và `default_path_id` từ đâu nếu không được truyền vào?
   **Đáp:** Nó gọi `topology_service.discover_transit_paths()` để khám phá động từ đồ thị topology thực tế.
7. **Hỏi:** Nếu `current_bw` hoặc `predicted_bw` bị âm thì hệ thống xử lý thế nào?
   **Đáp:** `PolicyEngine.evaluate()` thực hiện Fail-Fast: ném `ValueError` ngay lập tức thay vì tự động kẹp về `0`.

### Phần B: Trung bình (Ràng buộc, Hysteresis & An toàn dữ liệu)
8. **Hỏi:** Tại sao `PolicyEngine` kiểm tra kịch bản `RESTORE` trước `REROUTE`?
   **Đáp:** Để đảm bảo khi lưu lượng đã hạ nhiệt an toàn dưới ngưỡng phục hồi trên tuyến bị bẻ, hệ thống ưu tiên trả mạng về tuyến mặc định tối ưu thay vì tiếp tục giữ trạng thái nắn tuyến.
9. **Hỏi:** Bộ đếm `_consecutive_normal_count` (Hysteresis) giải quyết vấn đề gì?
   **Đáp:** Nó chống hiện tượng *Route Flapping* (dao động tuyến liên tục). Lưu lượng phải nằm dưới `restore_trigger_bw` liên tiếp ít nhất `consecutive_normal_threshold` chu kỳ thì mới được phép `RESTORE`.
10. **Hỏi:** Tại sao `restore_trigger_bw` được tính theo `default_capacity` chứ không phải `active_capacity`?
    **Đáp:** Để tránh *Permanent Starvation* (mắc kẹt vĩnh viễn ở tuyến phụ) nếu tuyến phụ có dung lượng lớn hơn hoặc nhỏ hơn tuyến mặc định, đảm bảo điều kiện phục hồi phản ánh đúng khả năng chịu tải của tuyến mặc định khi quay về.
11. **Hỏi:** Tại sao `FlowManager.delete_reroute_path()` phải truyền `cookie_mask = 0xFFFFFFFFFFFFFFFF`?
    **Đáp:** Trong OpenFlow, khi xóa flow, `cookie_mask = 0` nghĩa là bỏ qua cookie (wildcard) — sẽ xóa sạch mọi flow kể cả `cookie = 0`. Đặt mask `0xFFFFFFFFFFFFFFFF` ép switch khớp chính xác tuyệt đối `cookie == 100`.
12. **Hỏi:** Điều gì xảy ra nếu `extract_elephant_flow_match()` trả về `None` khi đang chuẩn bị `REROUTE`?
    **Đáp:** `_apply_auto_policy_action()` ghi log cảnh báo và **hoãn nắn tuyến** trong chu kỳ đó. Hệ thống tuyệt đối không fallback về `match={}` vì làm vậy sẽ bẻ toàn bộ lưu lượng nền (Mice flows).
13. **Hỏi:** Nếu tất cả các tuyến ứng viên thay thế đều có `Cost = inf` thì `PolicyEngine` làm gì?
    **Đáp:** Trả về `"NONE"` kèm lý do mọi tuyến thay thế đều không khả dụng, giữ nguyên tuyến hiện tại để tránh đẩy luồng vào đường chết.
14. **Hỏi:** Nếu một tuyến ứng viên thiếu trường `capacity_mbps`, `PolicyEngine` có tự lấy giá trị mặc định không?
    **Đáp:** Không. Theo Principle VIII & X (No Silent Fallback), hệ thống ném `KeyError` ngay lập tức.

### Phần C: Nâng cao (Kiến trúc, Đa luồng & Edge Cases)
15. **Hỏi:** Tại sao `PolicyEngine` sử dụng `self._state_lock` xung quanh `_consecutive_normal_count`?
    **Đáp:** Vì `PolicyEngine` có thể được gọi từ các thread/coroutine khác nhau (ví dụ `asyncio.to_thread` trong FastAPI). Lock đảm bảo tính nguyên tử (atomicity) khi đọc/tăng/reset bộ đếm Hysteresis.
16. **Hỏi:** Trong `apply_path_steering()`, tại sao phải cài đặt cả `forward_rules` và `reverse_rules`?
    **Đáp:** Để đảm bảo định tuyến đối xứng (Bidirectional Symmetric Steering - Principle XI). Nếu chỉ bẻ chiều đi (Forward) mà không bẻ chiều về (Reverse), các giao thức như TCP (SYN/ACK) hoặc Ping (ICMP Echo Request/Reply) sẽ đi một đường về một nẻo (Asymmetric Routing), gây sai lệch đo lường RTT và trạng thái NAT/Firewall.
17. **Hỏi:** Khi `REROUTE` thất bại trên một switch giữa đường, `system_state` có bị cập nhật sang `target_p` không?
    **Đáp:** Không. `_sync_steering_state()` chỉ được gọi khi `apply_path_steering()` trả về `True`. Nếu thất bại, hệ thống ghi log `ERROR` và giữ nguyên trạng thái cũ.
18. **Hỏi:** Nếu `system_state["routing_state"] == "STEERED"` nhưng `active_path_id == default_path_id` (lệch trạng thái), `_apply_auto_policy_action()` xử lý thế nào?
    **Đáp:** Nó có nhánh tự phục hồi: gọi `apply_path_steering(default_path_id, match_fields=system_state.get("steered_match"))` để dọn sạch các FlowMod dư thừa và đồng bộ lại trạng thái về `default_path_id`.
19. **Hỏi:** Tại sao `CostBasedRoutingStrategy` không tự ý thực hiện `REROUTE` trong `ryu_app.py` mà tách sang `backend_ai/`?
    **Đáp:** Tách lớp (Decoupling): Ryu Controller chỉ tập trung vào Data Plane / Path Calculation thuần túy theo Strategy Pattern, còn `backend_ai/` tập trung vào AI Prediction, Policy Hysteresis, và Orchestration qua REST API.
20. **Hỏi:** Trong `PolicyEngine.evaluate()`, nếu hai tuyến thay thế có `cost` bằng nhau tuyệt đối, tiêu chí phụ nào được dùng để chọn?
    **Đáp:** Tuple sắp xếp là `(x["cost"], -x["capacity_mbps"], x["path_id"])` — tức là ưu tiên tuyến có `capacity_mbps` lớn hơn, và nếu vẫn bằng nhau thì chọn theo thứ tự từ điển của `path_id` để đảm bảo tính tất định (deterministic).
21. **Hỏi:** Làm thế nào `FlowManager` xử lý các định dạng DPID khác nhau (ví dụ `'s12'`, `'12'`, `12`, `'000000000000000c'`)?
    **Đáp:** `FlowManager` gọi `self._parse_dpid_int(dpid)` (tuân thủ Principle IX - DPID Polymorphism Normalization) để chuẩn hóa về số nguyên `int` trước khi đóng gói JSON gửi Ryu `ofctl_rest`.
22. **Hỏi:** Nếu kết nối HTTP tới Ryu Controller bị timeout khi đang `REROUTE`, `FlowManager` xử lý ngoại lệ ra sao?
    **Đáp:** Bắt `requests.exceptions.RequestException as e`, ghi log `ERROR` với đầy đủ ngữ cảnh (`base_url`, tên ngoại lệ, `dpid`, `target_port`), cập nhật `self.last_status = {"success": False, "error": msg}` và trả về `False` (không bao giờ `except: pass`).
