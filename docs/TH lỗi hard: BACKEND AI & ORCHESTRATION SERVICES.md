# BÁO CÁO RÀ SOÁT TẦNG 2: BACKEND AI & ORCHESTRATION SERVICES (MIDDLEWARE)
## PHÂN TÍCH CHI TIẾT VI PHẠM NGUYÊN TẮC CONSTITUTION I, II, V, VI & VIII

---

### TỔNG QUAN TẦNG 2 & DANH MỤC TẬP TRUNG
Căn cứ theo [Các file liên quan đến: data_flow_review_inventory (nhằm fix lỗi hard).md](file:///home/pbl4/PBL4/docs/Các%20file%20liên%20quan%20đến:%20data_flow_review_inventory%20(nhằm%20fix%20lỗi%20hard).md#L127-L158) và Hiến pháp dự án [constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md#L23-L117), Tầng 2 (Backend AI & Orchestration Services) đóng vai trò trung gian cốt lõi (Middleware):
* Tiếp nhận và phân tích số liệu OpenFlow Telemetry từ Ryu SDN Controller.
* Chạy mô hình dự báo lưu lượng AI (LSTM Traffic Predictor).
* Đánh giá chính sách tự trị (Autonomous Policy Engine) để phát lệnh điều phối nắn luồng (Traffic Steering / Reroute).
* Hợp nhất đồ thị khám phá LLDP với metadata thành đồ thị mạng động thống nhất (Unified Dynamic Topology Graph).
* Cung cấp RESTful API và luồng WebSocket thời gian thực cho Tầng 3 (Frontend Web NOC).

Trong quá trình rà soát chi tiết toàn diện Tầng 2, chúng tôi phát hiện nhiều đoạn mã vi phạm nghiêm trọng các nguyên tắc Hiến pháp:
* **Principle I (Separation of Scenario Definition and Routing):** Can thiệp gán cứng DPID switch biên và port chuyển tuyến trực tiếp trong hàm điều khiển và logic đánh giá chính sách.
* **Principle II (Topology Truthfulness & Device Capability Discipline):** Giả mạo năng lực phần cứng của switch OVS thông thường thành "Tường lửa Stateful" (Firewall) và "Bộ cân bằng tải phần cứng" (Load Balancer); gán cứng dung lượng và độ trễ liên kết Host-to-Switch; làm mất thông số của các tuyến đường song song.
* **Principle V (Observation Window & Timing Alignment):** Không đồng bộ chu kỳ duy trì Flow Mod với thời lượng của các kịch bản thực tế.
* **Principle VI (Scoped Bottleneck Measurement):** Nhầm lẫn giữa băng thông cực đại toàn mạng với băng thông trên liên kết thắt cổ chai WAN, gây ra các quyết định bẻ tuyến sai lầm.
* **Principle VIII (Absolute Prohibition of Hardcoding, Silent Fallbacks & Mock Data - NON-NEGOTIABLE):** Sử dụng dữ liệu huấn luyện giả lập ngẫu nhiên, tự chế công thức toán học tính Packet Loss giả khi nghẽn mạng, gán cứng điểm tin cậy AI `0.95`, gán cứng số lượng switch, ép cờ kết nối `True`, và tạo các giá trị mặc định che giấu việc thiếu trường dữ liệu.

---

### MA TRẬN TỔNG HỢP VI PHẠM TẦNG 2 (MIDDLEWARE LAYER)

```
+-----------------------------------------------------------------------------------------------------------------------------------+
|                                                 TẦNG 2: BACKEND AI & SERVICES VIOLATION MATRIX                                   |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| Tệp nguồn                | Vi phạm Principle VIII (Hardcode / Fallback / Mock)| Vi phạm Principle I, II, V, VI (Logic & Đo đạc)   |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/api/routes.py | - VIII.1/3: Hardcode active_switches = 17          | - VI: Lấy max_bandwidth toàn mạng làm tải WAN,    |
|                          | - VIII.3: Ép is_controller_connected = True khi    |   so sánh nhầm với ngưỡng WAN gây REROUTE oan     |
|                          |   có client POST /telemetry giả lập                | - I & VIII.1: Hardcode switch biên s12, s14 và    |
|                          | - VIII.2: Không reset latency_ms khi mất kết nối   |   cổng 3, 4 trong apply_path_steering()           |
|                          | - VIII.3: Tự chế công thức congestion_loss giả lập | - II: Packet loss không đo từ OVS kernel drop     |
|                          | - VIII.1/3: Khởi tạo mảng history tĩnh [0.0]*5     | - II: Ép AI Predictor sinh số dự báo ảo khi idle  |
|                          | - VIII.2: POST /control nuốt lỗi apply steering    | - II: Che giấu sự cố nắn luồng thất bại, trả      |
|                          |   nhưng vẫn trả "success": True về Web NOC         |   success giả mạo đánh lừa kỹ sư vận hành NOC     |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/api/          | - VIII.2/3: Broadcast telemetry chu kỳ 1s ngay cả  | - II: Đánh lừa Frontend là mạng vẫn hoạt động     |
| websocket.py             |   khi controller offline do dữ liệu đọng lại       |   bình thường trong khi Controller đã sập         |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/ai/           | - VIII.4: Chưa gắn tag cảnh báo bắt buộc           | - II: Đưa ra dự báo tăng trưởng cố định không dựa |
| predictor.py             |   WARNING: HARDCODED / MOCK / FALLBACK             |   trên mô hình toán học đã được kiểm chứng        |
|                          | - VIII.1/6: Dùng hằng số ma thuật (1.5, 2.5, 5.0)  |                                                   |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/ai/train.py   | - VIII.3: HUẤN LUYỆN CHECKPOINT BẰNG MOCK DATA     | - II: Mô hình PyTorch học từ nhiễu trắng ngẫu     |
|                          |   torch.randn(16, 10, 1) để tạo file checkpoint giả|   nhiên (Gaussian noise) thay vì ground truth     |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/schemas.py    | - VIII.2: Đặt giá trị default (latency=12.0,       | - II: Chỉ cung cấp 1 biến scalar current_bandwidth|
|                          |   loss=0.01) che giấu lỗi thiếu trường dữ liệu     |   làm mù thông tin tải của tuyến WAN dự phòng     |
|                          | - VIII.1/3: Hardcode confidence_score = 0.95 (95%) | - II: Giả mạo độ tin cậy AI cố định bất kể thực tế|
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/services/     | - VIII.1/2: Tự gán đè current_bandwidth vào các    | - II: Làm sai lệch lưu lượng thực tế đo đạc       |
| topology_service.py      |   link nếu Port Stats chưa kịp phản hồi            |   per-port trên từng hop mạng vật lý              |
|                          | - VIII.1: Hardcode link host-to-switch 1000M/100M  | - II: Ép cứng độ trễ 1ms cho mọi host             |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/services/     | - VIII.1: Hardcode IP đích "10.0.4.11"             | - II: Tạo phantom path (đường đi ảo) khi Dijkstra |
| path_tracer.py           | - VIII.1: Hardcode switch Backup "s17" và mã màu   |   không tới đích bằng cách lấy valid_neighbors[0] |
|                          | - VIII.2: Tự chọn bừa valid_neighbors[0]           |                                                   |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/decision/     | - VIII.1: Hardcode restore_ratio = 0.60 tĩnh       | - I: Trả về target_port = 3, 4 cố định, vi phạm   |
| policy.py                | - VIII.1: Cố định capacity = 50.0 Mbps mặc định   |   nguyên tắc phân tách chính sách và cơ chế       |
|                          | - VIII.1: Khóa cứng dung lượng đơn 50M             | - II: Mù thông tin dung lượng khi đổi sang WAN3/1 |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| backend_ai/config/       | - VIII.1: Khai báo tĩnh các thông số thiết bị      | - II: Giả mạo năng lực switch OVS s3 thành        |
| topology_metadata.json   |                                                    |   "firewall", switch s5 thành "load balancer"     |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
```

---

### PHẦN 1: RÀ SOÁT CHI TIẾT CÁC TỆP TẦNG 2

---

#### 1. [backend_ai/api/routes.py](file:///home/pbl4/PBL4/backend_ai/api/routes.py)

##### 1.1. Vi phạm Principle VI: Scoped Bottleneck Measurement (CỰC KỲ NGUY HIỂM)
* **Vị trí vi phạm:** [routes.py#L67-L71](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L67-L71) và [routes.py#L112-L116](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L112-L116)
* **Đoạn mã vi phạm:**
  ```python
  bw = telemetry.get("max_bandwidth_mbps", 0.0)
  system_state["status"] = "online"
  system_state["is_controller_connected"] = True
  system_state["active_switches"] = telemetry.get("active_switches", 0)
  system_state["current_bandwidth"] = bw
  ...
  # Đánh giá Policy tự động nếu ở chế độ AUTO_AI
  if system_state["mode"] == "AUTO_AI":
      action, meta = policy_engine.evaluate(
          current_bw=bw,
          predicted_bw=predicted,
          current_path=system_state["active_path"]
      )
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Biến `max_bandwidth_mbps` trả về từ `monitor_instance.get_network_telemetry()` là giá trị cực đại trên **toàn bộ các cổng của tất cả 17 switches**.
  * Trong mạng thực tế hoặc Mininet, khi 2 switch Core (`s7` và `s9`) có luồng dữ liệu 200 Mbps (trên liên kết 1000 Mbps, tải chỉ 20%), `max_bandwidth_mbps` sẽ bằng 200.0 Mbps.
  * Khi đưa vào `policy_engine.evaluate()`, thuật toán so sánh 200 Mbps với ngưỡng 42.5 Mbps của tuyến WAN Primary (`s12-eth3` 50 Mbps). Kết quả là hệ thống phát lệnh **REROUTE oan uổng**, bẻ luồng sang WAN Backup trong khi tuyến WAN Primary thực tế hoàn toàn rảnh rỗi!
* **Phương án khắc phục:**
  * Bóc tách lưu lượng riêng biệt cho từng cổng WAN: đọc cụ thể băng thông cổng `s12-eth3` (Primary WAN2) và `s12-eth4` (Backup WAN3).
  * Chỉ đưa băng thông của cổng WAN thắt cổ chai vào `policy_engine.evaluate()`.

##### 1.2. Vi phạm Principle VIII.1 & VIII.3: Hardcoded Active Switches & Fake Connection State
* **Vị trí vi phạm:** [routes.py#L146-L150](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L146-L150) và [routes.py#L218-L219](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L218-L219)
* **Đoạn mã vi phạm:**
  ```python
  # Trong ryu_polling_loop():
  has_recent_simulation = (_time_mod.time() - system_state.get("last_telemetry_post_time", 0.0)) < 3.0
  if has_recent_simulation:
      system_state["status"] = "online"
      system_state["is_controller_connected"] = True
      system_state["active_switches"] = 17
  ...
  # Trong receive_telemetry():
  system_state["status"] = "online"
  system_state["is_controller_connected"] = True
  system_state["active_switches"] = 17
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Số lượng switch đang hoạt động bị gán cứng là `17`. Nếu topology bị mất 1 switch (ví dụ switch bị crash hoặc link đứt), Dashboard vẫn báo đủ 17 switch.
  * Cờ `is_controller_connected` bị ép thành `True` bất kỳ khi nào có request POST tới `/api/network/telemetry`. Nếu Ryu Controller bị tắt hoàn toàn nhưng có một script ngoài liên tục POST, Backend vẫn báo là "Controller đang kết nối".
* **Phương án khắc phục:**
  * Đếm switch thực tế từ `len(telemetry.get("switches", []))` do LLDP discovery phát hiện.
  * Cờ `is_controller_connected` chỉ được bật `True` khi heartbeat tới cổng `8080` của Ryu thành công.

##### 1.3. Vi phạm Principle VIII.2: Stale Telemetry Residue (Không Reset Latency)
* **Vị trí vi phạm:** [routes.py#L47](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L47) và [routes.py#L151-L158](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L151-L158)
* **Đoạn mã vi phạm:**
  ```python
  # Khởi tạo mặc định:
  "latency_ms": 10.0,
  ...
  # Khi Controller mất kết nối:
  system_state["status"] = "controller_disconnected"
  system_state["is_controller_connected"] = False
  system_state["active_switches"] = 0
  system_state["current_bandwidth"] = 0.0
  system_state["predicted_bandwidth"] = 0.0
  system_state["packet_loss"] = 0.0
  # LỖI: latency_ms không được reset!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi Ryu mất kết nối, Backend reset bandwidth và loss về 0 nhưng giữ nguyên `latency_ms`. Điều này khiến UI hiển thị độ trễ cũ (stale metrics) hoặc số 10.0 ms giả định.
* **Phương án khắc phục:** Reset `system_state["latency_ms"] = 0.0` (hoặc `None`) khi mất kết nối.

##### 1.4. Vi phạm Principle I, VIII.1 & X: Hardcoded Switch DPID, Thiếu match_fields Gây Bẻ Cả Cổng (Coarse Aggregate Steering)
* **Vị trí vi phạm:** [routes.py#L25-L38](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L25-L38) đối chiếu với [config.py#L140-L141](file:///home/pbl4/PBL4/network/config.py#L140-L141) và [flow_manager.py#L40-L55](file:///home/pbl4/PBL4/controller/flow_manager.py#L40-L55)
* **Đoạn mã vi phạm:**
  ```python
  # Trong routes.py:
  def apply_path_steering(target_path: str) -> None:
      target_port = BACKUP_PATH_PORT if target_path == "BACKUP" else PRIMARY_PATH_PORT
      # LỖI: Không truyền match_fields, gọi trực tiếp target_port
      ok_a = flow_manager_instance.reroute_path(dpid="12", target_port=target_port)
      ok_b = flow_manager_instance.reroute_path(dpid="14", target_port=target_port)
  
  # Nhưng trong network/config.py lại định nghĩa:
  EDGE_SWITCH_A = "s12"         # Edge Switch A (Remote Site A Gateway)
  EDGE_SWITCH_B = "s13"         # Edge Switch B (Remote Site B Gateway)
  ```
* **Phân tích kỹ thuật & Hậu quả:** 
  * **Thiếu `match_fields` gây gãy logic Elephant Flow Steering:** Hàm `apply_path_steering` gọi `reroute_path` mà hoàn toàn bỏ trống `match_fields`. Hệ quả là `flow_manager.py` tự động kích hoạt fallback ngầm `match = {"in_port": 1}`. Điều này khiến cho toàn bộ lưu lượng của cổng 1 (kể cả Web, ERP, DNS, VoIP) bị bẻ sạch sang đường Backup, đi ngược lại hoàn toàn với nguyên lý *"chỉ bẻ riêng luồng voi (Elephant Flow), giữ luồng nhỏ ở lại"* của giải thuật Cost-based/AI.
  * **Hardcode DPID switch biên:** DPID switch biên bị gán cứng là `"12"` và `"14"`.
  * Có sự **xung đột mâu thuẫn trực tiếp (Inconsistency)** giữa `network/config.py` và `backend_ai/api/routes.py`: Trong khi file cấu hình chuẩn mạng khai báo switch biên Site B là `s13`, thì code điều khiển bẻ tuyến ở Backend lại hardcode `dpid="14"`. Hậu quả là lệnh Flow Mod nắn luồng có thể bị đẩy sai thiết bị hoặc bỏ sót switch biên thực sự!
  * Ngoài ra, khi mở rộng thêm các Edge Switch khác kết nối vào WAN (ví dụ `s11`), hàm này hoàn toàn không thể nắn luồng cho các switch đó.
* **Phương án khắc phục (Đã thực hiện):** 
  1. Đã nâng cấp `apply_path_steering` nhận tham số `match_fields: Optional[Dict[str, Any]] = None` và tích hợp hàm `extract_elephant_flow_match()` để trích xuất 5-tuple của luồng nặng nhất từ `top_flows` trong telemetry cho chế độ AUTO_AI.
  2. Đã import trực tiếp `EDGE_SWITCH_A` (`s12`), `EDGE_SWITCH_B` (`s14`) từ `network/config.py`, xóa bỏ hoàn toàn các chuỗi hardcode `"12"`, `"14"`. Đồng thời tích hợp cơ chế xóa flow khi RESTORE (`delete_reroute_path`) và dọn dẹp Zombie state khi reconnect.


##### 1.5. Vi phạm Principle VIII.3 & II: Tự Chế Công Thức Tính Mất Gói Giả Lập (Synthetic Congestion Loss)
* **Vị trí vi phạm:** [routes.py#L104-L105](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L104-L105)
* **Đoạn mã vi phạm:**
  ```python
  congestion_loss = round(((bw - path_capacity) / bw) * 100.0, 2) if bw > path_capacity else 0.0
  system_state["packet_loss"] = max(avg_probe_loss, of_loss, congestion_loss)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi `bw > path_capacity`, biến `congestion_loss` được tính bằng công thức toán học tỷ lệ phần trăm vượt ngưỡng `((bw - path_capacity) / bw) * 100.0`.
  * Đây là **Packet Loss giả lập mô hình hóa**, không phản ánh số gói tin thật sự bị rớt trên bộ đệm hàng đợi (buffer queue) của OVS kernel switch thông qua thống kê cổng `rx_dropped / tx_dropped` hay gói tin Active Probe bị mất.
  * Việc đưa giá trị này vào `max()` khiến Dashboard hiển thị số phần trăm mất gói giả lập thay vì phản ánh tình trạng phần cứng thực tế. Đoạn code này hoàn toàn không có tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK`.
* **Phương án khắc phục:** Chỉ lấy `packet_loss` từ số đo thực tế của OpenFlow Port Stats (`rx_dropped / (rx_packets + rx_dropped) * 100`) hoặc tỷ lệ thất thoát gói tin thực từ Active Probing Engine. Tuyệt đối không tự tính mất gói bằng công thức băng thông.

##### 1.6. Vi phạm Principle VIII.1 & VIII.3: Khởi Tạo Mảng History Tĩnh Gây Sai Lệch Dự Báo Ban Đầu
* **Vị trí vi phạm:** [routes.py#L56](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L56)
* **Đoạn mã vi phạm:**
  ```python
  system_state = {
      ...
      "history": [0.0] * 5
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Việc nạp sẵn 5 số `0.0` giả định vào mảng `history` khiến chuỗi thời gian nạp vào AI Predictor bị bẩn ngay từ khi khởi động.
  * Khi mạng đang rảnh rỗi (`bw = 0.0`), hàm `predict([0.0, 0.0, 0.0, 0.0, 0.0])` tính toán `trend = 0.0` và rơi vào nhánh `last_bw + (trend * 1.5) + 0.5 = 0.5 Mbps`.
  * Kết quả: Ngay cả khi chưa hề có luồng mạng nào chạy, hệ thống vẫn liên tục báo dự báo AI là `0.5 Mbps` do hằng số ma thuật cộng dồn vào mảng tĩnh.
* **Phương án khắc phục:** Khởi tạo `history = []` rỗng; khi chưa đủ số mẫu tối thiểu (ví dụ `< 3` mẫu đo thực tế), `predicted_bandwidth` phải trả về `0.0` hoặc `None`, tuyệt đối không đắp số giả.

##### 1.7. Vi phạm Principle VIII.2: Silent Failure ở Endpoint Điều Khiển `POST /api/network/control`
* **Vị trí vi phạm:** [routes.py#L34-L38](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L34-L38) và [routes.py#L277-L293](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L277-L293)
* **Đoạn mã vi phạm:**
  ```python
  # Trong apply_path_steering:
  ok_a = flow_manager_instance.reroute_path(dpid="12", target_port=target_port)
  ok_b = flow_manager_instance.reroute_path(dpid="14", target_port=target_port)
  if not (ok_a and ok_b):
      print(f"[Backend Warning] Nắn luồng sang {target_path} (port {target_port}) tới s12/s14 chưa thành công hoàn toàn.")

  # Trong endpoint @router.post("/control"):
  if req.action == "REROUTE":
      system_state["active_path"] = "BACKUP"
      apply_path_steering("BACKUP")
  elif req.action == "RESTORE":
      system_state["active_path"] = "PRIMARY"
      apply_path_steering("PRIMARY")

  return {
      "success": True,
      "action": req.action,
      "active_path": system_state["active_path"],
      "message": f"Hành động điều khiển [{req.action or 'UPDATE_CONFIG'}] đã được tiếp nhận thành công."
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `apply_path_steering()` không trả về kết quả thành bại (`-> None`) và chỉ `print()` một dòng cảnh báo nếu cài đặt rule xuống switch thất bại (`ok_a` hoặc `ok_b` là `False`).
  * Endpoint `POST /api/network/control` tự tiện gán `system_state["active_path"] = "BACKUP"` (hoặc `"PRIMARY"`) ngay lập tức, bất chấp việc Ryu Controller có thể đang offline hoặc OpenFlow Switch từ chối tiếp nhận FlowMod!
  * Endpoint luôn trả về `"success": True` cho Web NOC.
  * Hậu quả: Đây là một **Silent Failure** cực kỳ nghiêm trọng. Kỹ sư vận hành nhìn trên giao diện thấy báo "Thành công - Tuyến hiện tại: BACKUP", nhưng thực tế dưới switch vật lý rule chưa hề được cài, các gói tin vẫn đang lao vào tuyến nghẽn cũ và tiếp tục bị drop hàng loạt!
* **Phương án khắc phục:**
  * `apply_path_steering()` phải trả về `bool` (hoặc raise `RuntimeError`).
  * Endpoint `POST /control` chỉ được cập nhật `system_state["active_path"]` khi 100% switch biên đã nạp rule thành công; nếu thất bại phải trả HTTP 502 Bad Gateway kèm thông báo lỗi chi tiết, tuyệt đối không trả `"success": True` giả tạo.

##### 1.8. Vi phạm Principle I & II: Can Thiệp Bẻ Luồng Thủ Công Vào Giải Thuật Đối Chứng Baseline 1
* **Vị trí vi phạm:** [routes.py#L128-L138](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L128-L138)
* **Đoạn mã vi phạm:**
  ```python
  elif system_state["mode"] == "BASELINE_1":
      # Chế độ Baseline 1 (Least-Loaded Dynamic Routing):
      if bw > (path_capacity * 0.8) and system_state["active_path"] != "BACKUP":
          system_state["active_path"] = "BACKUP"
          apply_path_steering("BACKUP")
      elif bw <= (path_capacity * 0.6) and system_state["active_path"] != "PRIMARY":
          system_state["active_path"] = "PRIMARY"
          apply_path_steering("PRIMARY")
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Giải thuật Least-Loaded Dynamic Routing (Baseline 1) theo nguyên lý SDN chuẩn phải do SDN Controller tính toán độc lập trên đồ thị luồng mạng (dựa vào `port_stats` tức thời của từng candidate path) khi có gói tin mới `PACKET_IN`.
  * Tuy nhiên, Backend routes lại tự ý can thiệp vào chế độ này bằng cách viết luật `if-else` cứng: nếu `bw > 80%` thì bẻ sang BACKUP, `<= 60%` thì về PRIMARY!
  * Hậu quả: Baseline 1 bị Backend biến thành một bản sao rule-based thô sơ của chính AI Policy, tước đoạt hoàn toàn tính tự trị của Controller và làm mất tính trung thực khoa học khi đo kiểm so sánh hiệu năng (Benchmark Truthfulness).
* **Phương án khắc phục:** Ở chế độ `BASELINE_1`, Backend tuyệt đối không can thiệp nắn luồng; việc chuyển tuyến do chính `Baseline1LeastLoadedController` dưới Ryu tự thực thi và thông báo ngược lên Backend.

##### 1.9. Vi phạm Principle II & VIII.3: Vứt Bỏ Số Đo RTT Thực Nghiệm Của Active Probing, Thay Bằng Mô Hình Toán M/M/1
* **Vị trí vi phạm:** [routes.py#L88-L92](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L88-L92)
* **Đoạn mã vi phạm:**
  ```python
  # 1. Tính độ trễ RTT thực tế theo độ trễ tuyến + mô hình trễ hàng đợi M/M/1
  system_state["latency_ms"] = monitor_instance.calculate_latency_ms(
      throughput_mbps=bw,
      base_latency_ms=base_latency,
      link_capacity_mbps=path_capacity
  )
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hệ thống đã xây dựng công cụ Active Probing Engine đo RTT thực nghiệm từng giây giữa các switch bằng gói tin probe chuẩn OpenFlow (`get_active_probe_metrics()`).
  * Nhưng tại dòng 88-92, `system_state["latency_ms"]` lại không hề lấy giá trị RTT thực đo này mà gọi `calculate_latency_ms()` - một hàm tính toán lý thuyết bằng mô hình hàng đợi M/M/1 với hệ số ma thuật `* 2.0 ms`.
  * Hậu quả: Người dùng trên Web NOC nhìn thấy độ trễ được tính từ một công thức toán giả định thay vì phản ánh độ trễ vật lý thực tế của gói tin đang truyền trên mạng Mininet.
* **Phương án khắc phục:** Gán trực tiếp RTT đo được từ `monitor_instance.get_active_probe_metrics()` vào `system_state["latency_ms"]`; chỉ sử dụng M/M/1 khi active probe chưa kịp thu thập dữ liệu và phải đánh dấu tag cảnh báo rõ ràng.

---

#### 2. [backend_ai/api/websocket.py](file:///home/pbl4/PBL4/backend_ai/api/websocket.py)

##### 2.1. Vi phạm Principle VIII.2 & VIII.3: Phát Sinh Luồng Dữ Liệu Ảo Đều Đặn
* **Vị trí vi phạm:** [websocket.py#L55-L73](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L55-L73)
* **Đoạn mã vi phạm:**
  ```python
  # Tự động phát sinh dòng telemetry mô phỏng nếu không có controller thật kết nối
  current_bw = system_state["current_bandwidth"]
  predicted_bw = system_state["predicted_bandwidth"]
  ...
  telemetry_payload = {
      "status": system_state["status"],
      "current_bandwidth": current_bw,
      "predicted_bandwidth": predicted_bw,
      "latency_ms": system_state["latency_ms"],
      "packet_loss": system_state["packet_loss"],
      "active_path": system_state["active_path"],
      ...
  }
  await websocket.send_json(telemetry_payload)
  await asyncio.sleep(1.0)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Mặc dù payload đọc từ `system_state`, nhưng do `system_state` chứa các giá trị khởi tạo cứng và có thể bị nuôi dữ liệu bởi REST `/telemetry` POST ảo, WebSocket vẫn đều đặn broadcast các gói tin "bình thường", làm Frontend không nhận diện được hệ thống đang mất kết nối Ryu thực tế nếu không kiểm tra chặt chẽ cờ `is_controller_connected`.
* **Phương án khắc phục:** Bổ sung rõ trường `is_controller_connected` trong payload WebSocket và loại bỏ hoàn toàn các comment định hướng mô phỏng.

---

#### 3. [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py)

##### 3.1. Vi phạm Principle VIII.4 & VIII.6: Untagged Heuristic Formula & Magic Numbers
* **Vị trí vi phạm:** [predictor.py#L61-L68](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L61-L68)
* **Đoạn mã vi phạm:**
  ```python
  # Heuristic Predictor (Moving Average + Trend Growth)
  if len(recent_sequence) >= 2:
      trend = (recent_sequence[-1] - recent_sequence[0]) / len(recent_sequence)
  else:
      trend = 0.0

  predicted = last_bw + (trend * 1.5) + (2.5 if last_bw > 5.0 else 0.5)
  return max(0.0, round(predicted, 1))
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi thiếu checkpoint PyTorch thật, thuật toán fallback sang công thức heuristic dùng các hằng số ma thuật (`1.5`, `2.5`, `5.0`, `0.5`). Toàn bộ đoạn code này **hoàn toàn chưa có tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK - [AI_HEURISTIC_PREDICTOR]`** theo Principle VIII.4.
* **Phương án khắc phục:** Bổ sung tag cảnh báo chuẩn Hiến pháp, xuất cờ `has_ai_checkpoint: False` để Frontend hiển thị rõ nhãn "Dự báo Heuristic (Chưa có AI Model)".

---

#### 4. [backend_ai/ai/train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py)

##### 4.1. Vi phạm Principle VIII.3: Tạo Checkpoint AI Bằng Dữ Liệu Ngẫu Nhiên (Mock Data)
* **Vị trí vi phạm:** [train.py#L24-L36](file:///home/pbl4/PBL4/backend_ai/ai/train.py#L24-L36)
* **Đoạn mã vi phạm:**
  ```python
  # Giả lập vòng lặp huấn luyện ngắn để tạo sẵn file checkpoint
  for epoch in range(epochs):
      # Dummy data sequence: batch_size=16, seq_len=10, feature=1
      dummy_inputs = torch.randn(16, 10, 1)
      dummy_targets = torch.randn(16, 1)

      optimizer.zero_grad()
      outputs = model(dummy_inputs)
      loss = criterion(outputs, dummy_targets)
      loss.backward()
      optimizer.step()

  torch.save(model.state_dict(), save_path)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Script tạo file checkpoint giả bằng cách huấn luyện mô hình trên dữ liệu ngẫu nhiên thuần túy (`torch.randn`). Trọng số của mô hình học từ nhiễu trắng, khiến mô hình AI suy luận ra các giá trị vô nghĩa nhưng vẫn đánh lừa hệ thống rằng "đã nạp checkpoint thành công". Đây là hành vi vi phạm **Principle VIII.3 (Nghiêm cấm tuyệt đối Mock Data)**.
* **Phương án khắc phục:** Script huấn luyện bắt buộc phải nạp dữ liệu ground truth thực tế từ file CSV do Mininet sinh tải. Nếu chưa huấn luyện, hệ thống phải báo `has_ai_checkpoint: False`.

---

#### 5. [backend_ai/schemas.py](file:///home/pbl4/PBL4/backend_ai/schemas.py)

##### 5.1. Vi phạm Principle VIII.2 & II: Default Fake Values & Thiếu Chi Tiết Multi-Path
* **Vị trí vi phạm:** [schemas.py#L14-L16](file:///home/pbl4/PBL4/backend_ai/schemas.py#L14-L16) và [schemas.py#L59-L77](file:///home/pbl4/PBL4/backend_ai/schemas.py#L59-L77)
* **Đoạn mã vi phạm:**
  ```python
  class TelemetryData(BaseModel):
      dpid: str = Field(default="1", description="Switch Datapath ID")
      bandwidth_mbps: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
      latency_ms: float = Field(default=12.0, description="Độ trễ phản hồi (ms)")
      packet_loss: float = Field(default=0.01, description="Tỷ lệ mất gói (0.0 - 1.0)")
      active_path: str = Field(default="PRIMARY", description="Tuyến đường đang dùng (PRIMARY/BACKUP)")
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Việc gán giá trị mặc định `latency_ms = 12.0` và `packet_loss = 0.01` là hình thức Silent Fallback ngầm: nếu client gửi thiếu trường, Pydantic tự động điền giá trị giả thay vì báo lỗi thiếu dữ liệu.
  * Schema `NetworkStatusResponse` chỉ cung cấp một biến scalar `current_bandwidth`, không có các trường bóc tách `primary_path_bw_mbps`, `backup_path_bw_mbps`, `primary_path_load_pct`, `backup_path_load_pct`. Hậu quả là Frontend bị mù thông số của tuyến dự phòng, buộc phải tự gán 0.0 Mbps.
* **Phương án khắc phục:** Loại bỏ giá trị mặc định cho các chỉ số đo lường; bổ sung các trường chi tiết cho từng tuyến WAN vào Schema response.

##### 5.2. Vi phạm Principle VIII.1 & VIII.3: Hardcode Độ Tin Cậy Dự Báo AI (Confidence Score = 0.95)
* **Vị trí vi phạm:** [schemas.py#L35](file:///home/pbl4/PBL4/backend_ai/schemas.py#L35)
* **Đoạn mã vi phạm:**
  ```python
  class PredictionResponse(BaseModel):
      current_bandwidth: float
      predicted_bandwidth: float
      confidence_score: float = 0.95
      surge_risk: bool = False
      horizon_seconds: int = 5
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Điểm tin cậy dự báo `confidence_score` bị fix cứng `0.95` (95%).
  * Cho dù mô hình AI thật sự chạy, hay đang chạy heuristic đoán mò, hoặc dữ liệu lịch sử quá ngắn, API luôn trả về 95% độ tin cậy. Đây là dữ liệu giả lập che giấu độ bất định thực tế của mô hình toán.
* **Phương án khắc phục:** `confidence_score` phải được tính toán động dựa trên phương sai sai số kiểm định (Validation MSE/RMSE) hoặc độ lệch chuẩn của dự báo. Nếu chạy Heuristic, điểm tin cậy phải giảm xuống (ví dụ 0.50) hoặc đặt `None`.

##### 5.3. Vi phạm Principle II & VIII.1: Bỏ Sót Hoàn Toàn Tuyến WAN1 (Path A - 20 Mbps) Trong Schema Response
* **Vị trí vi phạm:** [schemas.py#L74-L75](file:///home/pbl4/PBL4/backend_ai/schemas.py#L74-L75)
* **Đoạn mã vi phạm:**
  ```python
  class NetworkStatusResponse(BaseModel):
      ...
      primary_capacity_mbps: float = Field(..., description="Dung lượng tuyến chính WAN2 (Mbps)")
      backup_capacity_mbps: float = Field(..., description="Dung lượng tuyến dự phòng WAN3 (Mbps)")
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Cấu trúc liên mạng vật lý trong [network/topo_v1.py#L158-L165](file:///home/pbl4/PBL4/network/topo_v1.py#L158-L165) và [backend_ai/config/topology_metadata.json](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json) có 3 tuyến WAN: WAN1 (`s15` - 20M/20ms), WAN2 (`s16` - 50M/10ms - Primary), WAN3 (`s17` - 10M/30ms - Backup).
  * Nhưng trong Schema của Backend chỉ khai báo đúng 2 tuyến (`primary` và `backup`), làm "mù" hoàn toàn tuyến WAN1 (Path A). Backend không thể hiển thị tải của WAN1 lên Web NOC và không thể nắn luồng sang WAN1 khi cả WAN2 và WAN3 cùng bị tắc nghẽn.
* **Phương án khắc phục:** Mở rộng Schema để phản ánh đầy đủ danh sách cấu hình của tất cả các tuyến WAN có trong mạng (`wan_links: List[WanPathInfo]`) thay vì giả định nhị phân cứng chỉ có 2 đường.

---

#### 6. [backend_ai/services/topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py)

##### 6.1. Vi phạm Principle VIII.1 & VIII.2: Ghi Đè Băng Thông Ảo Vào Các Liên Kết
* **Vị trí vi phạm:** [topology_service.py#L652-L653](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L652-L653)
* **Đoạn mã vi phạm:**
  ```python
  elif is_in_path and current_bandwidth > 0 and lk_entry["current_traffic_mbps"] == 0.0:
      lk_entry["current_traffic_mbps"] = round(current_bandwidth, 1)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nếu một link nằm trên đường đi nhưng Ryu Port Stats đo được 0.0 Mbps (do gói tin đi theo luồng khác hoặc chưa kịp cập nhật delta), code lại tự động lấy biến `current_bandwidth` gán đè vào link đó. Đây là hành vi chế biến số liệu (Synthetic Overwrite) làm sai lệch ground truth của từng hop mạng vật lý.
* **Phương án khắc phục:** Chỉ hiển thị đúng băng thông đọc được từ OpenFlow Port Stats của cổng tương ứng; nếu bằng 0.0 Mbps thì giữ nguyên 0.0 Mbps kèm trạng thái đang đợi cập nhật.

##### 6.2. Vi phạm Principle VIII.1 & II: Hardcode Dung Lượng và Độ Trễ Liên Kết Host-to-Switch
* **Vị trí vi phạm:** [topology_service.py#L390-L391](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L390-L391)
* **Đoạn mã vi phạm:**
  ```python
  host_to_switch_links.append({
      "id": f"link_{host_id}_{sw_target}",
      "source": host_id,
      "target": sw_target,
      "src_port": 1,
      "dst_port": h_port,
      "capacity": "1000M" if node_entry.get("type") == "server" else "100M",
      "delay": "1ms",
      "current_traffic_mbps": round(host_traffic, 1),
      ...
  })
  ```
* **Phân tích kỹ thuật & Hậu quả:** Toàn bộ liên kết từ Host tới Switch bị gán cứng: nếu type là `"server"` thì ép `capacity = "1000M"`, ngược lại ép `"100M"`, và ép `delay = "1ms"`. Code không hề tra cứu thông số liên kết từ `link_profiles` trong `topology_metadata.json` hay cấu hình TCLink Mininet.
* **Phương án khắc phục:** Tra cứu dung lượng và độ trễ liên kết Host từ cấu hình metadata; nếu không có cấu hình thì đánh dấu trạng thái `is_unconfigured: True`.

##### 6.3. Vi phạm Principle II & VIII.2: Rớt Về Trễ 0.0 ms & Fallback Mù Dung Lượng Tuyến Khi Chưa Có Flow
* **Vị trí vi phạm:** [topology_service.py#L739-L741](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L739-L741) và [routes.py#L84-L86](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L84-L86)
* **Đoạn mã vi phạm:**
  ```python
  # Trong topology_service.py:
  if not target_flow or not target_flow.get("links"):
      return 0.0, 0.0

  # Trong routes.py:
  base_latency, path_capacity = topology_service.get_active_path_metrics(
      active_path=system_state["active_path"]
  )
  if path_capacity <= 0:
      path_capacity = policy_engine.capacity_mbps  # Fallback cứng về 50.0M!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi mạng đang rảnh rỗi (idle, chưa phát sinh flow giữa source và target), `target_flow` là rỗng. Hàm `get_active_path_metrics()` trả về `base_latency = 0.0` và `path_capacity = 0.0`.
  * Tại `routes.py`, `path_capacity` bị fallback mù quáng về `policy_engine.capacity_mbps` (= 50.0 Mbps, bất kể tuyến đang chọn là Primary hay Backup!).
  * Đồng thời `base_latency = 0.0 ms` làm cho độ trễ hệ thống biến thành 0.0 ms, mất hoàn toàn độ trễ lan truyền vật lý danh định của đường truyền (10ms hoặc 30ms).
* **Phương án khắc phục:** Khi chưa có active flow, phải tra cứu độ trễ danh định và dung lượng từ cấu hình profile tuyến (`link_profiles` trong metadata) thay vì trả về 0.0 rồi fallback mù.

---

#### 7. [backend_ai/services/path_tracer.py](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py) - [ĐÃ NGỪNG SỬ DỤNG / ARCHIVED THEO CHỈ THỊ]

> [!NOTE]
> **Trạng thái tệp:** Tệp này là tàn dư từ phiên bản phát triển trước và **ĐÃ ĐƯỢC XÁC NHẬN NGỪNG SỬ DỤNG HOÀN TOÀN** trong toàn bộ hệ thống (kiến trúc mới sử dụng trực tiếp `Controller-Authoritative Routing` từ endpoint `/v1.0/topology/active_routes` của Ryu Controller). Tệp được giữ lại nguyên trạng trong workspace để đối chiếu lịch sử, không xóa và không duyệt sửa thêm.

---

#### 8. [backend_ai/decision/policy.py](file:///home/pbl4/PBL4/backend_ai/decision/policy.py)

##### 8.1. Vi phạm Principle I & VIII.1: Hardcode Ngưỡng Restore & Ép Cứng Cổng Chuyển Tuyến
* **Vị trí vi phạm:** [policy.py#L33](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L33) và [policy.py#L61, L73](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L61)
* **Đoạn mã vi phạm:**
  ```python
  def __init__(
      self,
      capacity_mbps: float = DEFAULT_LINK_BANDWIDTH_MBPS,
      surge_threshold_ratio: float = SURGE_THRESHOLD_UTILIZATION,
      restore_ratio: float = 0.60
  ):
      ...
      self.restore_threshold_mbps = capacity_mbps * restore_ratio  # 30.0 Mbps
  ...
  # Trong evaluate():
  if max_bw >= self.surge_threshold_mbps and current_path == "PRIMARY":
      return "REROUTE", {
          "action": "REROUTE",
          "target_path": "BACKUP",
          "target_port": BACKUP_PATH_PORT,  # Cổng 4 (WAN3 s17 Backup)
          ...
      }

  if max_bw < self.restore_threshold_mbps and current_path == "BACKUP":
      return "RESTORE", {
          "action": "RESTORE",
          "target_path": "PRIMARY",
          "target_port": PRIMARY_PATH_PORT,  # Cổng 3 (WAN2 s16 Primary)
          ...
      }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Tỷ lệ khôi phục `restore_ratio = 0.60` (60%) là hằng số ma thuật (magic number) không được khai báo cấu hình trong `network/config.py` và không có cơ chế hot-reload như `surge_threshold_ratio`.
  * Khối Policy Engine (Logic nghiệp vụ tầng cao) lại trực tiếp quyết định và trả về số hiệu cổng phần cứng `target_port: 3` và `target_port: 4`. Điều này vi phạm nghiêm trọng **Principle I (Separation of Scenario Definition and Routing)**: Policy chỉ nên ra quyết định logic (như `REROUTE sang BACKUP_PROFILE`), việc ánh xạ profile sang port nào trên switch nào phải do tầng SDN Routing/Controller đảm trách.
* **Phương án khắc phục:** Chuyển `restore_ratio` thành tham số có thể cấu hình từ `network/config.py`; tách riêng kết quả quyết định logic (`target_path`) khỏi số hiệu cổng phần cứng cụ thể (`target_port`).

##### 8.2. Vi phạm Principle II & VIII.1: Khóa Cứng Dung Lượng Tuyến Đơn 50M, Mất Khả Năng Thích Ứng Băng Thông Đa Tuyến
* **Vị trí vi phạm:** [policy.py#L31-L39](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L31-L39)
* **Đoạn mã vi phạm:**
  ```python
  def __init__(
      self,
      capacity_mbps: float = DEFAULT_LINK_BANDWIDTH_MBPS, # 50.0 Mbps
      surge_threshold_ratio: float = SURGE_THRESHOLD_UTILIZATION, # 0.85
      restore_ratio: float = 0.60
  ):
      self.capacity_mbps = capacity_mbps  # 50.0 Mbps (Tuyến chính WAN2 s16)
      self.surge_threshold_mbps = capacity_mbps * surge_threshold_ratio  # 42.5 Mbps
      self.restore_threshold_mbps = capacity_mbps * restore_ratio  # 30.0 Mbps
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khối Policy Engine chỉ được khởi tạo một giá trị `self.capacity_mbps = 50.0` duy nhất (tuyến WAN2).
  * Khi luồng dữ liệu đã được nắn sang đường Backup WAN3 (Switch `s17`, dung lượng chỉ có **10.0 Mbps**) hoặc chạy trên WAN1 (Switch `s15`, dung lượng **20.0 Mbps**), Policy Engine hoàn toàn **không hề biết dung lượng của tuyến mới là bao nhiêu**.
  * Ngưỡng khôi phục `restore_threshold_mbps` vẫn bị tính dựa trên 50M (`50 * 0.6 = 30.0 Mbps`). Hậu quả nghiêm trọng: Trên đường Backup 10 Mbps, nếu lưu lượng là 15 Mbps (đã quá tải 150% trên đường Backup), nhưng do `15 < 30 Mbps`, thuật toán lại tưởng mạng đã "hạ nhiệt an toàn" và có thể phát lệnh `RESTORE` sai lầm!
* **Phương án khắc phục:** Dung lượng tuyến (`capacity_mbps`) phải được truyền động vào hàm `evaluate()` tương ứng với tuyến đường thực tế đang chạy (`current_path`), hoặc tra cứu động từ profile của tuyến đó trong `topology_metadata.json`, tuyệt đối không dùng một con số 50M cố định cho mọi trạng thái mạng.

---

#### 9. [backend_ai/config/topology_metadata.json](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json)

##### 9.1. Vi phạm Principle II: Giả Mạo Năng Lực Phần Cứng OpenFlow Switch (Firewall, Load Balancer)
* **Vị trí vi phạm:** [topology_metadata.json#L73-L80](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json#L73-L80) và [topology_metadata.json#L90-L96](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json#L90-L96)
* **Đoạn cấu hình vi phạm:**
  ```json
  "3": {
    "dpid": "0000000000000003",
    "label": "Firewall Gateway",
    "sublabel": "Security S3",
    "type": "firewall",
    "zone": "DMZ",
    "tier": 3,
    "is_critical": true
  },
  "5": {
    "dpid": "0000000000000005",
    "label": "Load Balancer",
    "sublabel": "Reverse Proxy S5",
    "type": "lb",
    "zone": "DMZ",
    "tier": 5
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong mạng Mininet thực nghiệm (`network/topo_v1.py`), switch `s3` và switch `s5` chỉ là các **OpenFlow Switch OVS L2/L3 thông thường** chạy trên nhân Linux kernel. Chúng hoàn toàn không có tính năng kiểm tra trạng thái gói tin chuyên sâu (Stateful Inspection) của Tường lửa Firewall, cũng không có module Reverse Proxy cân bằng tải phần cứng (Load Balancer).
  * Việc metadata gán nhãn `"type": "firewall"` và `"type": "lb"` là tàn dư từ lần chuẩn bị báo cáo ý tưởng để "vẽ giao diện cho đẹp và đa dạng loại thiết bị". Điều này vi phạm trực tiếp **Principle II (Device Capability Discipline - NON-NEGOTIABLE)**: *Cấm tuyệt đối việc giả định hoặc gán nhãn sai lệch chức năng phần cứng của các OpenFlow switch*.
* **Phương án khắc phục:** Điều chỉnh lại kiểu thiết bị của `s3` và `s5` trong metadata về đúng bản chất: `"type": "switch"` (kèm nhãn ghi chú vai trò phân vùng mạng: "DMZ Access Switch" / "Inspection Switch").
