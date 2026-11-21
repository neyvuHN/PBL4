# BÁO CÁO RÀ SOÁT TẦNG 1: MININET & RYU SDN CONTROLLER (DATA PLANE & CONTROL PLANE)
## PHÂN TÍCH CHI TIẾT VI PHẠM NGUYÊN TẮC CONSTITUTION II, V, VI & VIII

---

### TỔNG QUAN TẦNG 1 & DANH MỤC TẬP TRUNG
Căn cứ theo [Các file liên quan đến: data_flow_review_inventory (nhằm fix lỗi hard).md](file:///home/pbl4/PBL4/docs/Các%20file%20liên%20quan%20đến:%20data_flow_review_inventory%20(nhằm%20fix%20lỗi%20hard).md#L161-L198) và Hiến pháp dự án [constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md#L23-L117), Tầng 1 (Data Plane & Control Plane) là nguồn chân lý thực nghiệm (Ground Truth) của toàn bộ hệ thống:
* **Mininet Data Plane:** Nơi sinh tải thực nghiệm bằng các tiến trình hệ điều hành (`iperf3`, `ping`), kết nối 17 OpenFlow Switch (OVS kernel datapath) với các thông số băng thông và độ trễ TCLink thực tế.
* **Ryu SDN Controller:** Ứng dụng điều khiển SDN quản lý mạng tự trị, xử lý ARP Proxy, LLDP Discovery, tính toán định tuyến Dijkstra đa switch, đo đạc OpenFlow Port Stats/Flow Stats, và trực tiếp đo kiểm RTT/Loss qua Active Probing Engine.
* **Controller Monitor & Client:** Định kỳ thu thập dữ liệu đo đạc thực tế từ Ryu REST API và đẩy lên Tầng 2 (Backend AI) qua HTTP POST.
* **Flow Manager:** Đẩy các lệnh OpenFlow Flow Mod và QoS Meter Table xuống switch để thực thi quyết định nắn luồng của AI.

Do Tầng 1 là nguồn phát sinh dữ liệu gốc, bất kỳ sai lệch, hardcode hoặc fallback ngầm nào ở tầng này cũng sẽ **lây lan và làm sai lệch toàn bộ bức tranh giám sát ở Tầng 2 (Backend AI) và Tầng 3 (Frontend Web NOC)**.

---

### MA TRẬN TỔNG HỢP VI PHẠM TẦNG 1 (DATA PLANE & CONTROL PLANE)

```
+-----------------------------------------------------------------------------------------------------------------------------------+
|                                            TẦNG 1: MININET & CONTROLLER VIOLATION MATRIX                                          |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| Tệp nguồn                | Vi phạm Principle VIII (Hardcode / Fallback / Mock)| Vi phạm Principle II, V, VI (Logic & Đo đạc)      |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| controller/monitor.py    | - VIII.1/8: _STANDARD_LINKS_SPEC hardcode 29       | - II: Cung cấp đồ thị 34 nút giả mạo để Backend   |
|                          |   liên kết switch và cổng cắm tĩnh trong Python    |   và Frontend vẽ mạng khi Controller offline      |
|                          | - VIII.1/8: Tự phỏng đoán dung lượng link theo đuôi| - II: Dùng mô hình trễ hàng đợi lý thuyết thay    |
|                          |   số DPID switch (16->50M, 15->20M, 17->10M)       |   cho việc đo RTT thực nghiệm                     |
|                          | - VIII.1/8: get_default_fallback_topology() tự sinh| - II: Sai lệch % Port Util khi switch WAN (s15/   |
|                          |   17 switch, 29 links, 18 hosts tĩnh khi Ryu sập   |   s16/s17) bị tính theo dung lượng 100M mặc định  |
|                          | - VIII.1/8: get_port_capacity() fallback 100M/1000M|                                                   |
|                          |   nếu port không có trong metadata                 |                                                   |
|                          | - VIII.2: _parse_bandwidth_str nuốt lỗi trả 100M  |                                                   |
|                          | - VIII.4/6: Dùng M/M/1 heuristic * 2.0 ms không tag|                                                   |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| controller/client.py     | - VIII.2: Gán đường "PRIMARY" kèm delay/bw danh    | - II: Đánh lừa mạng đang chạy tuyến Primary khi   |
|                          |   định khi mạng thực tế đang IDLE (chưa có flow)   |   thực tế mạng chưa phát sinh bất kỳ luồng nào    |
|                          |                                                    | - VI: Gửi max_bandwidth_mbps toàn mạng thay vì    |
|                          |                                                    |   lọc riêng cho cổng thắt cổ chai WAN             |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| controller/              | - VIII.1: Hardcode match_fields = {"in_port": 1}   | - V & VI: Cài hard_timeout = 120s nhưng thiếu cơ  |
| flow_manager.py          |   làm tham số mặc định                             |   chế gia hạn định kỳ, gây Flapping ngược về tuyến|
|                          | - VIII.1: Ép chuyển toàn bộ lưu lượng cổng 1       | - I: Match thô không phân biệt 5-tuple, gây ra     |
|                          |   không phân biệt IP/Port luồng dữ liệu            |   Asymmetric Routing (chiều đi Backup, chiều về Core)|
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| controller/ryu_app.py &  | - VIII.2: Thiếu cơ chế trượt (sliding window) cho  | - V: Cumulative Loss Bias: biến sent/recv tích    |
| baseline controllers     |   số gói probe sent/recv                           |   lũy vĩnh viễn khiến tỷ lệ rớt gói không bao giờ |
|                          | - VIII.2: Bỏ sót link_capacities trong ryu_app     |   trở về 0% sau khi sự cố mạng đã phục hồi        |
|                          |   khiến Baseline 1 & routing strategies bị crash   | - II: Không đồng bộ dung lượng link với Strategy  |
|                          | - VIII.1/2: Subclass Baseline1/0 còn lặp code thừa |   khiến giải thuật đo đạc bottleneck = 0 / lỗi    |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| network/scenario_engine  | - VIII.3: Tự tính Latency M/M/1 và Loss lý thuyết  | - I: Bộ sinh tải kịch bản kiêm luôn chức năng đo  |
| .py                      |   rồi POST trực tiếp vào /api/network/telemetry    |   đạc, bắn telemetry giả lập đè lên Controller    |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| network/config.py        | - VIII.1: Khai báo EDGE_SWITCH_B = "s13" lệch với  | - II: s13 là Access Switch B (nối host), switch   |
|                          |   topo_v1.py (s14), gây xung đột với Backend routes|   biên WAN thực tế phải là s14 (s_edge_b)         |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
| network/topo_v1.py       | - VIII.1: Nguy cơ lệch pha cấu hình nếu thông số   | - II: Băng thông TCLink Mininet không khớp từng   |
|                          |   băng thông và độ trễ không đồng bộ với metadata  |   bit với metadata Backend sẽ gây nghẽn sai lệch  |
+--------------------------+----------------------------------------------------+---------------------------------------------------+
```

---

### PHẦN 1: RÀ SOÁT CHI TIẾT CÁC TỆP TẦNG 1

---

#### 1. [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py)

##### 1.0. Vi phạm Principle VIII.1 & VIII.8: Hardcoded Danh Sách 29 Liên Kết Switch (_STANDARD_LINKS_SPEC) Trong Python Monitor (DONE)
* **Vị trí vi phạm:** [monitor.py#L21-L34](file:///home/pbl4/PBL4/controller/monitor.py#L21-L34)
* **Đoạn mã vi phạm:**
  ```python
  # Danh sách 29 liên kết switch <-> switch chuẩn theo topo_v1.py (u, u_port, v, v_port)
  _STANDARD_LINKS_SPEC = [
      (1, 3, 2, 1), (2, 2, 3, 1), (3, 2, 4, 1), (4, 2, 5, 1),
      (4, 3, 7, 7), (4, 4, 8, 7),
      (5, 2, 9, 5), (5, 3, 10, 5), (6, 4, 7, 1), (6, 5, 8, 1),
      (7, 2, 9, 6), (7, 3, 10, 6), (8, 2, 9, 7), (8, 3, 10, 7),
      (9, 4, 10, 4), (11, 4, 12, 1), (13, 4, 14, 1),
      (12, 2, 15, 1), (12, 3, 16, 1), (12, 4, 17, 1),
      (14, 2, 15, 2), (14, 3, 16, 2), (14, 4, 17, 2),
      (15, 3, 7, 4), (15, 4, 8, 4),
      (16, 3, 7, 5), (16, 4, 8, 5),
      (17, 3, 7, 6), (17, 4, 8, 6),
  ]
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Thông tin cấu trúc liên kết và cổng switch `(u, u_port, v, v_port)` là thuộc tính của đồ thị mạng, bắt buộc phải được lưu trữ tập trung tại Single Source of Truth duy nhất là `backend_ai/config/topology_metadata.json`.
  * Việc gán cứng 29 bộ tuple này trong file code Python làm `monitor.py` bị phụ thuộc cứng vào topo mạng, khi thay đổi cổng cắm hoặc bổ sung switch thì code sẽ bị lỗi thời.
  * Sự tồn tại của danh sách này xuất phát từ việc file `topology_metadata.json` từng thiếu 2 liên kết `(4, 3, 7, 7)` và `(4, 4, 8, 7)` (Outbound Egress Direct Bypass Core -> DMZ Edge), khiến tác giả trước đây đã "chữa cháy" bằng cách khai báo mảng hardcode này trong Python.
* **Phương án khắc phục (Đã thực hiện):**
  1. Bổ sung 2 liên kết còn thiếu vào mảng `"links"` trong `backend_ai/config/topology_metadata.json`.
  2. Xóa bỏ hoàn toàn biến `_STANDARD_LINKS_SPEC` trong `controller/monitor.py`.
  3. Cập nhật hàm `_load_dpid_metadata()` đọc động 100% danh sách liên kết từ `meta.get("links", [])`.

##### 1.1. Vi phạm Principle VIII.1 & VIII.8: Hardcoded Fallback Capacities Theo Đuôi Số Hiệu Switch (DONE)
* **Vị trí vi phạm:** [monitor.py#L116-L124](file:///home/pbl4/PBL4/controller/monitor.py#L116-L124)
* **Đoạn mã vi phạm:**
  ```python
  else:
      if u in (7, 8, 9, 10) or v in (7, 8, 9, 10) or (u == 6 and v in (7, 8)):
          bw = 1000.0
      elif 16 in (u, v):
          bw = 50.0
      elif 15 in (u, v):
          bw = 20.0
      elif 17 in (u, v):
          bw = 10.0
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong hàm `_load_dpid_metadata()`, khi một liên kết không tìm thấy profile tương ứng trong `topology_metadata.json`, thay vì báo lỗi hoặc fail-fast, code lại tự tiện đoán mò dung lượng dựa trên số đuôi DPID (`16` gán 50M, `15` gán 20M, `17` gán 10M, `7-10` gán 1000M).
  * Đoạn code này hoàn toàn **chưa được gắn tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK`** theo quy định tại Principle VIII.4.
* **Phương án khắc phục:** Bắt buộc nạp cấu hình từ `topology_metadata.json` hoặc `network/config.py`. Nếu thiếu liên kết, phải ném lỗi `KeyError` rõ ràng.

##### 1.2. Vi phạm Principle VIII.1 & VIII.8: Hardcoded Fallback Topology Trong Controller Monitor (DONE)
* **Vị trí vi phạm:** [monitor.py#L314-L400](file:///home/pbl4/PBL4/controller/monitor.py#L314-L400) và [monitor.py#L521](file:///home/pbl4/PBL4/controller/monitor.py#L521)
* **Đoạn mã vi phạm:**
  ```python
  def get_default_fallback_topology(self) -> Dict[str, Any]:
      # Tự sinh 17 switch (s1..s17), 29 links, và 18 hosts với MAC/IP fix cứng:
      switches = [{"dpid": f"{i:016x}", "dpid_int": i, "name": f"s{i}", ...} for i in range(1, 18)]
      hosts_spec = [("00:00:00:00:01:10", ["10.0.1.10"], 1, 1), ...]
      ...
      return {"switches": switches, "links": links, "hosts": hosts, ...}

  # Tại get_raw_topology():
  if not raw_switches:
      return self.get_default_fallback_topology()
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi Ryu Controller chưa kết nối hoặc đang tắt, `get_raw_topology()` tự động gọi `get_default_fallback_topology()`.
  * Hàm này trả về toàn bộ 17 switch giả, 29 links giả, và 18 hosts giả lập ngay trong code Python.
  * Hậu quả: Dữ liệu tĩnh này được `backend_ai/services/topology_service.py` đọc vào, khiến API Backend `/api/network/topology` và Frontend Dashboard luôn vẽ được mạng 34 nút giả mạo dù không có controller nào đang chạy!
* **Phương án khắc phục:** Khi không kết nối được Ryu Controller, phải trả về `switches: [], links: [], hosts: []` kèm cờ `is_live_connected: False` và cảnh báo tường minh, từ chối nạp mạng giả lập.

##### 1.3. Vi phạm Principle VIII.4 & VIII.6: Mô Hình Trễ Hàng Đợi M/M/1 Heuristic Không Tagging (DONE)
* **Vị trí vi phạm:** [monitor.py#L982-L1003](file:///home/pbl4/PBL4/controller/monitor.py#L982-L1003)
* **Đoạn mã vi phạm:**
  ```python
  # Fallback sang mô hình xếp hàng M/M/1
  utilization = min(0.98, throughput_mbps / max(0.1, link_capacity_mbps))
  queueing_delay = (utilization / max(0.02, 1.0 - utilization)) * 2.0  # ms
  total_latency = base_latency_ms + queueing_delay
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi chưa có dữ liệu Active Probing thực tế, code tự ước lượng độ trễ hàng đợi bằng công thức M/M/1 với hệ số nhân ma thuật `* 2.0 ms`. Công thức này hoàn toàn **chưa có tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK - [MM1_QUEUE_MODEL]`** theo Principle VIII.4.
* **Phương án khắc phục:** Bổ sung tag cảnh báo chuẩn Hiến pháp, ưu tiên sử dụng RTT thực nghiệm từ Active Probing và ghi rõ nhãn mô hình ước lượng trên Dashboard.

##### 1.3.1. Vi phạm Principle II & V: Pha Loãng RTT Do Tính Trung Bình Toàn Mạng (Averaging Dilution) (DONE)
* **Vị trí vi phạm:** [monitor.py#L912-L917](file:///home/pbl4/PBL4/controller/monitor.py#L912-L917)
* **Đoạn mã vi phạm:**
  ```python
  probe_data = self.get_active_probe_metrics()
  links_data = probe_data.get("links", {})
  if links_data:
      valid_rtts = [l["avg_rtt_ms"] for l in links_data.values() if l.get("avg_rtt_ms", 0.0) > 0.0]
      if valid_rtts:
          return round(sum(valid_rtts) / float(len(valid_rtts)), 1)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Dưới tầng Ryu Controller, Active Probing đo đạc và lưu trữ RTT riêng biệt cho từng liên kết (`self.probe_stats[pair_key]`).
  * Tuy nhiên, hàm `calculate_latency_ms()` lại lấy trung bình cộng của toàn bộ 29 liên kết trong mạng để tạo ra 1 con số độ trễ "toàn mạng" duy nhất.
  * Hậu quả: ~23 liên kết nội bộ Core/LAN (độ trễ ~1 ms) đã pha loãng triệt để giá trị RTT của các liên kết WAN (10 - 30 ms). Khi tuyến WAN chính bị nghẽn (RTT vọt lên 80 ms), con số trung bình toàn mạng chỉ tăng nhẹ từ 3.2 ms lên 5.8 ms, làm AI và người vận hành bị "mù số liệu", không nhận biết được sự cố nghẽn mạng nghiêm trọng đang xảy ra trên đường WAN.
  * Mặt khác, trong mạng doanh nghiệp, mỗi luồng dữ liệu (DMZ -> Web, Data Center Inter-server, Branch -> DC qua WAN) có tuyến đường (Path) và độ trễ đầu-cuối riêng biệt. Việc cào bằng một card "Độ trễ trung bình toàn mạng" trên Dashboard là phi thực tế và gây hiểu sai bản chất mạng.
* **Phương án khắc phục (Đã thực hiện):**
  1. Xóa bỏ logic tính trung bình toàn mạng `sum(valid_rtts) / len(valid_rtts)` trong `monitor.py`.
  2. Đo và theo dõi RTT theo từng tuyến đường cụ thể (Path-Scoped RTT): Tuyến luồng nào đi qua những link nào thì lấy tổng RTT thực tế của các link đó.
  3. Gỡ bỏ card "Độ trễ trung bình" toàn mạng vô nghĩa trên Dashboard Frontend; thay vào đó hiển thị trực tiếp RTT và dung lượng của từng đường link ngay trên Topology Canvas để phản ánh trung thực trạng thái từng phân đoạn mạng.

##### 1.3.2. Vi phạm Principle V & VIII: Tích Lũy Packet Loss Vô Hạn Không Có Cửa Sổ Trượt (Cumulative Packet Loss Without Sliding Window) (done)
* **Vị trí vi phạm:** [ryu_app.py#L547-L554, L664-L665](file:///home/pbl4/PBL4/controller/ryu_app.py#L547-L554) và [ryu_app_strategy.py#L518-L525, L623-L624](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L518-L525)
* **Đoạn mã vi phạm:**
  ```python
  sent = stat.get("sent", 0)
  recv = stat.get("recv", 0)
  if sent > 0:
      loss = max(0.0, (sent - recv) / float(sent) * 100.0)
      stat["loss_pct"] = round(loss, 2)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Biến `sent` và `recv` được cộng dồn lũy kế vô hạn kể từ khi Ryu Controller khởi động.
  * Trong khi RTT đã được cài đặt cửa sổ trượt 20 mẫu (`RTT_WINDOW_SIZE = 20`, tương đương 60s gần nhất), thì tỷ lệ mất gói `loss_pct` lại tính trên toàn bộ lịch sử chạy của controller.
  * Hậu quả:
    1. Khi mạng chạy ổn định trong 1 giờ (~1200 gói probe) rồi đột ngột bị rớt gói 100% trong 10 giây (3 gói probe bị mất), giá trị `loss_pct` chỉ tăng từ 0% lên `3 / 1203 = 0.25%`, hoàn toàn che giấu sự cố đứt gãy mạng.
    2. Ngược lại, nếu trong quá khứ từng xảy ra rớt gói (ví dụ lúc khởi động mất 10 gói), thì kể cả khi mạng đã hoàn toàn bình phục 1 tiếng sau đó, `loss_pct` vẫn mãi mãi không thể trở về 0.00%.
* **Phương án khắc phục (Đã thực hiện):**
  * Bổ sung cơ chế Sliding Loss Window 60 giây (`self.LOSS_WINDOW_SECONDS = 60.0`).
  * Lưu trữ mốc thời gian phát và nhận gói probe (`sent_times`, `recv_times`).
  * Tính toán tỷ lệ `loss_pct` chỉ dựa trên số gói probe gửi và nhận trong 60 giây gần nhất (`now - 60.0`), đồng bộ với cửa sổ RTT 20 mẫu.

##### 1.3.3. Vi phạm Principle II & V: Cào Bằng Tỷ Lệ Mất Gói Toàn Mạng Trong Backend Routes (done)
* **Vị trí vi phạm:** [backend_ai/api/routes.py#L100-L101](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L100-L101)
* **Đoạn mã vi phạm:**
  ```python
  probe_losses = [l["loss_pct"] for l in probe_links.values() if l.get("loss_pct", 0.0) >= 0.0]
  avg_probe_loss = round(sum(probe_losses) / float(len(probe_losses)), 2) if probe_losses else 0.0
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Backend API gom toàn bộ `loss_pct` của tất cả 29 link trong mạng và tính trung bình cộng để gán vào `system_state["packet_loss"]`.
  * Trong một luồng truyền dữ liệu nối tiếp (Serial Path: Host -> S11 -> S12 -> S16 -> S7 -> S9 -> Server), nếu một liên kết trung gian (như WAN2 S12-S16) bị mất 20% gói tin, thì toàn bộ luồng dữ liệu đó sẽ bị mất ít nhất 20% gói tin.
  * Việc cào bằng chia trung bình cho 29 link làm giá trị mất gói hiển thị trên dashboard chỉ còn `20% / 29 = 0.69%`, khiến hệ thống giám sát và AI Policy Engine không phát hiện được sự cố để kích hoạt bẻ luồng sang đường BACKUP.
* **Phương án khắc phục (Đã thực hiện):**
  * Sử dụng `topology_service.get_active_path_link_keys(active_path=...)` để xác định chính xác danh sách các liên kết thuộc luồng dữ liệu đang hoạt động.
  * Tính toán `active_path_loss` dựa trên điểm nghẽn cao nhất (`max(path_probe_losses)`) của các liên kết trên chính tuyến đường đó.
  * Truyền danh sách `path_links` vào `monitor_instance.calculate_latency_ms` để tính RTT thực nghiệm dọc theo đúng tuyến luồng hoạt động.

##### 1.4. Vi phạm Principle VIII.1 & VIII.8: Hardcoded Fallback Port Capacity Trong `get_port_capacity()` (done)
* **Vị trí vi phạm:** [monitor.py#L810-L814](file:///home/pbl4/PBL4/controller/monitor.py#L810-L814)
* **Đoạn mã vi phạm:**
  ```python
  # Kiểm tra nếu switch là Core hoặc DC Switch (s7, s8, s9, s10)
  if int_dp in (7, 8, 9, 10):
      return 1000.0

  # Mặc định cho access port / host port
  return 100.0
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `get_port_capacity()` nếu không tìm thấy cổng trong `_PORT_CAPACITY_MAP` (ví dụ do key format không khớp hoặc link profile thiếu) thì tự tiện fallback: nếu là s7..s10 thì trả `1000.0`, còn lại tất cả đều trả `100.0` Mbps.
  * Nếu một cổng của switch WAN (`s15` = 20M, `s16` = 50M, `s17` = 10M) rơi vào nhánh fallback này, dung lượng bị phình to lên `100.0` Mbps.
  * Hậu quả: Công thức `% Port Utilization = (throughput / capacity) * 100` bị sai lệch nghiêm trọng. Ví dụ: Cổng WAN3 (s17) chạy 9 Mbps thực chất đã đạt 90% tải (nguy cơ nghẽn đỏ), nhưng do bị fallback thành `100.0M` nên chỉ tính ra 9% (xanh lá an toàn), che giấu hoàn toàn sự cố nghẽn mạng!
* **Phương án khắc phục (Đã thực hiện):**
  * Khai báo chuẩn xác cấu hình băng thông và cổng cắm cho toàn bộ các thiết bị Endpoint (Host: 100M, Server: 1000M, Cloud: 1000M kèm `attached_port: 4` cho `h_cloud`) trực tiếp trong `backend_ai/config/topology_metadata.json`.
  * Mở rộng hàm `_load_dpid_metadata()` trong `monitor.py` để nạp tự động toàn bộ 255 port keys vật lý (29 inter-switch links + 17 endpoints) vào `_PORT_CAPACITY_MAP`.
  * Xóa bỏ hoàn toàn nhánh fallback hardcode `if int_dp in (7, 8, 9, 10): return 1000.0` và `return 100.0`. Nếu truy vấn cổng không tồn tại trong metadata, hàm ghi log `ERROR` và raise `KeyError`, tuyệt đối không silent fallback theo **Principle VIII.1 & VIII.8**.

##### 1.5. Vi phạm Principle V & VIII.2: Cumulative Packet Loss Bias Trong `calculate_packet_loss()` (done)
* **Vị trí vi phạm:** [monitor.py#L922-L968](file:///home/pbl4/PBL4/controller/monitor.py#L922-L968)
* **Đoạn mã vi phạm:**
  ```python
  total_dropped = sum(
      stat.get("rx_dropped", 0) + stat.get("tx_dropped", 0) + stat.get("rx_errors", 0) + stat.get("tx_errors", 0)
      for stat in port_stats
      if str(stat.get("port_no")) not in ("4294967294", "LOCAL", "LOCAL_PORT")
  )
  total_packets = sum(
      stat.get("rx_packets", 0) + stat.get("tx_packets", 0)
      for stat in port_stats
      if str(stat.get("port_no")) not in ("4294967294", "LOCAL", "LOCAL_PORT")
  )
  loss_percent = (total_dropped / float(total_packets + total_dropped)) * 100.0
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong OpenFlow 1.3, các trường `rx_dropped`, `tx_dropped`, `rx_packets` là các counter tích lũy kể từ lúc switch khởi động.
  * Việc tính `loss_percent = total_dropped / (total_packets + total_dropped)` lấy toàn bộ tổng tích lũy lịch sử mà không tính hiệu số delta giữa 2 chu kỳ đo đạc gần nhất (`delta_dropped` và `delta_packets`).
  * Hậu quả: Nếu mạng xảy ra sự cố rớt gói ở phút thứ 1, thì ở phút thứ 10 (khi mạng đã hoàn toàn bình thường 0 rớt gói), công thức này vẫn tính ra `loss_percent > 0%`. Điều này vi phạm nghiêm trọng **Principle V (Observation Window & Timing Alignment)**.
* **Phương án khắc phục (Đã thực hiện):**
  * Khởi tạo `self.prev_loss_port_map` trong `ControllerMonitor` để lưu snapshot `(packets, dropped)` cho từng cặp `(dpid, port_no)`.
  * Cải tiến `calculate_packet_loss()` để tính toán tỷ lệ mất gói tức thời dựa trên hiệu số biến thiên delta: `delta_dropped / max(1, delta_packets + delta_dropped) * 100.0`.
  * Hỗ trợ tự động tính delta giữa các snapshot chu kỳ hoặc tiếp nhận delta tính sẵn; khi lưu lượng hồi phục không còn rớt gói mới, tỷ lệ mất gói tức thời trở về chuẩn xác `0.0%`, triệt tiêu hoàn toàn hiện tượng Cumulative Bias vi phạm **Principle V & VIII.2**.
  * Loại bỏ nhánh fallback sang số tích lũy lũy kế lịch sử `total_packets_cum` trong `get_network_telemetry()`.

##### 1.6. Vi phạm Principle VI & VIII.2: Gộp Chung Packet Loss Toàn Mạng Làm Pha Loãng Nghẽn WAN & Fallback Số Cũ Khi Idle
* **Vị trí vi phạm:** [monitor.py#L766-L772](file:///home/pbl4/PBL4/controller/monitor.py#L766-L772)
* **Đoạn mã vi phạm:**
  ```python
  # Trong get_network_telemetry():
  if (total_packets_delta + total_dropped_delta) > 0:
      calc_loss = (total_dropped_delta / float(total_packets_delta + total_dropped_delta)) * 100.0
  elif (total_packets_cum + total_dropped_cum) > 0:
      calc_loss = (total_dropped_cum / float(total_packets_cum + total_dropped_cum)) * 100.0
  else:
      calc_loss = 0.0
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Biến `total_packets_delta` được cộng dồn từ **toàn bộ 17 switch**. Một gói tin truyền qua 5 hop switch được đếm 5 lần packet nhưng chỉ bị drop 1 lần trên đường WAN. Khi có lưu lượng lớn nội bộ trong Core, mẫu số `total_packets_delta` bị phình to gấp trăm lần, làm tỷ lệ rớt gói trên đường WAN bị pha loãng triệt để về xấp xỉ `0.00%`!
  * Nguy hiểm hơn, tại nhánh `elif`: Khi mạng vừa hết lưu lượng (`total_packets_delta == 0`), code tự động lôi tỷ lệ rớt gói tích lũy trong lịch sử (`total_dropped_cum / total_packets_cum`) ra đắp vào. Kết quả: Vừa hết nghẽn thì Dashboard lại giật bắn tỷ lệ mất gói lên!
* **Phương án khắc phục (Đã thực hiện):**
  * Nạp động tập switch WAN (`_WAN_DPIDS`) và 24 cổng liên kết WAN thắt cổ chai (`_WAN_PORT_KEYS`) trực tiếp từ `topology_metadata.json` trong `_load_dpid_metadata()`, tuyệt đối không hardcode.
  * Bổ sung `port_loss_map` và phương thức `get_port_loss(dpid, port_no)` trong `ControllerMonitor` để đo đạc và lưu trữ tỷ lệ mất gói tức thời riêng biệt cho từng cổng switch.
  * Trong `get_network_telemetry()`: phân lập biến đếm gói và rớt gói trên các cổng WAN (`wan_packets_delta`, `wan_dropped_delta`) tách biệt hoàn toàn khỏi lưu lượng Core/LAN; tính tỷ lệ mất gói `packet_loss` ưu tiên theo điểm nghẽn WAN (`max_wan_loss` kết hợp WAN delta loss), triệt tiêu hoàn toàn sự pha loãng theo **Principle VI (Scoped Bottleneck Measurement)**.
  * Loại bỏ hoàn toàn nhánh fallback sang bộ đếm tích lũy lịch sử (`total_packets_cum`); khi delta = 0 (mạng IDLE), trả về chuẩn xác `0.0%`.

##### 1.7. Vi phạm Principle VIII.2 & VIII.3: `get_switches()` Tự Sinh 17 Switch Ảo Từ Metadata Khi Mất Kết Nối Controller
* **Vị trí vi phạm:** [monitor.py#L525-L570](file:///home/pbl4/PBL4/controller/monitor.py#L525-L570)
* **Đoạn mã vi phạm:**
  ```python
  # Khi không kết nối được tới Ryu REST API:
  _load_dpid_metadata()
  if _DPID_BY_INT:
      logger.warning("[Telemetry Warning] Không kết nối được tới Ryu, sử dụng danh sách switch từ topology_metadata.json.")
      fallback = [str(i) for i in sorted(_DPID_BY_INT.keys())]
      self.cached_switches = fallback
      return fallback
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `get_switches()` có nhiệm vụ lấy danh sách switch **thực tế đang kết nối tới Ryu**.
  * Nhưng khi Ryu Controller không hoạt động, hàm lại tự ý lấy 17 switch từ file JSON metadata đắp vào `self.cached_switches` và trả về.
  * Hậu quả: Đánh lừa toàn bộ các hàm scan bên trên là vẫn đang có 17 switch online trong mạng, che giấu sự cố sập kết nối của Controller.
* **Phương án khắc phục (Đã thực hiện):**
  * Xóa bỏ hoàn toàn logic nạp danh sách 17 switch ảo từ metadata (`_DPID_BY_INT`) cũng như việc lưu cache switch cũ vô hạn khi Controller sập.
  * Khi không thể kết nối tới cả 2 endpoint REST API (`/v1.0/topology/switches` và `/stats/switches`), hàm ghi log `ERROR` và trả về danh sách rỗng `[]`, tuân thủ nghiêm ngặt **Principle II (Topology Truthfulness)** và **Principle VIII (No Silent Fallback & No Mock Data)**.

##### 1.8. Lỗi Crash `ThreadPoolExecutor(max_workers=0)` Trong `get_network_telemetry()` Khi Controller Mất Kết Nối (done)
* **Vị trí vi phạm:** [monitor.py#L645](file:///home/pbl4/PBL4/controller/monitor.py#L645)
* **Đoạn mã vi phạm:**
  ```python
  with ThreadPoolExecutor(max_workers=min(len(switches), 16)) as executor:
      stats_results = list(executor.map(fetch_switch_stats, switches))
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Ở mục 1.7, khi Ryu Controller sập, `get_switches()` trả về danh sách rỗng `[]` để tuân thủ Principle VIII (No Mock Data / No Silent Fallback).
  * Tuy nhiên, `get_network_telemetry()` không kiểm tra điều kiện rỗng mà trực tiếp khởi tạo `ThreadPoolExecutor(max_workers=min(len(switches), 16))`.
  * Khi `switches = []`, `len(switches) == 0` dẫn đến `max_workers = 0`. Thư viện chuẩn `concurrent.futures` của Python ném lỗi ngoại lệ: `ValueError: max_workers must be greater than 0`.
  * Hậu quả: `backend_ai/api/routes.py` (L65) và `controller/client.py` (L137) khi gọi telemetry bị sập ngoại lệ không mong muốn, không nhận được cờ `is_connected: False` một cách êm thuận (graceful).
* **Phương án khắc phục (Đã thực hiện):**
  * Bổ sung kiểm tra ngắn mạch ở đầu hàm `get_network_telemetry()`: nếu `not switches`, lập tức đặt `self.is_connected = False`, reset `self.active_dpids = []` và trả về payload telemetry ngắt kết nối với `active_switches: 0`, `is_connected: False`, triệt tiêu hoàn toàn lỗi crash khi Controller offline.

##### 1.9. Lỗi `ValueError` Khi Parse DPID Chuỗi Tên Switch Hoặc Hex Trong `get_port_stats()` (done)
* **Vị trí vi phạm:** [monitor.py#L610-L620](file:///home/pbl4/PBL4/controller/monitor.py#L610-L620)
* **Đoạn mã vi phạm:**
  ```python
  def get_port_stats(self, dpid: str = "1") -> List[Dict[str, Any]]:
      url = f"{self.base_url}/stats/port/{dpid}"
      ...
      for k in (dpid, int(dpid), str(dpid), f"{int(dpid):016d}", f"{int(dpid):016x}"):
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `get_port_stats` gọi trực tiếp `int(dpid)` và ghép thẳng `dpid` vào URL.
  * Khi các module gọi như `topology_service.py` hoặc `path_tracer.py` truyền tham số dạng tên switch (`"s12"`) hoặc hex 16 ký tự, lệnh `int("s12")` ném ngoại lệ `ValueError`.
  * Ngoại lệ bị bắt trong khối `except Exception as e`, ghi log lỗi và trả về mảng rỗng `[]`, làm mất số liệu thống kê cổng của switch tương ứng.
* **Phương án khắc phục (Đã thực hiện):**
  * Chuẩn hóa toàn bộ tham số `dpid` đầu vào qua hàm tập trung `_, int_id, _ = self._parse_dpid(dpid)`.
  * Truy vấn URL chuẩn `/stats/port/{int_id}` và duyệt key theo `int_id`, đồng bộ 100% với hàm `get_flow_stats()`.

##### 1.10. Dọn Dẹp Trạng Thái Zombie `self.active_dpids` Khi Controller Mất Kết Nối (done)
* **Vị trí vi phạm:** [monitor.py#L780](file:///home/pbl4/PBL4/controller/monitor.py#L780)
* **Đoạn mã vi phạm:**
  ```python
  if new_active_dpids:
      self.active_dpids = new_active_dpids
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi Controller vừa ngắt kết nối, `new_active_dpids` trở thành rỗng (`[]`).
  * Đoạn code trên chỉ cập nhật khi `new_active_dpids` có phần tử, dẫn tới việc giữ nguyên danh sách `self.active_dpids` cũ trong bộ nhớ cache chu kỳ 10 giây.
  * Hậu quả: Làm `get_network_telemetry()` trong các chu kỳ tiếp theo vẫn cố gắng quét các switch cũ (zombie DPIDs) thay vì nhận biết Controller đã offline.
* **Phương án khắc phục (Đã thực hiện):**
  * Bổ sung nhánh `elif active_switch_count == 0: self.active_dpids = []` để dọn dẹp sạch sẽ danh sách switch hoạt động ngay khi không có switch nào phản hồi.

##### 1.11. Vi phạm Principle VIII.1: Hardcode Danh Sách Switch Core/DC `(7, 8, 9, 10)` Trong `_load_dpid_metadata()` (done)
* **Vị trí vi phạm:** [monitor.py#L155](file:///home/pbl4/PBL4/controller/monitor.py#L155)
* **Đoạn mã vi phạm:**
  ```python
  if dev_type in ("server", "cloud") or sw_id in (7, 8, 9, 10):
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong nhánh fallback khi thiết bị endpoint thiếu trường `"bandwidth"`, code tự kiểm tra `sw_id in (7, 8, 9, 10)` để gán profile `default_core` (1000M).
  * Việc gán cứng các switch ID `(7, 8, 9, 10)` làm giả định tĩnh về topology, vi phạm Principle VIII.1 (No Hardcoding).
* **Phương án khắc phục (Đã thực hiện):**
  * Yêu cầu bắt buộc 100% thiết bị endpoint phải khai báo trường `bandwidth` tường minh trong `topology_metadata.json` theo **Principle X (Single Source of Truth - SSOT)**.
  * Xóa bỏ hoàn toàn nhánh suy đoán `if dev_type ... or sw_type ...` trong `monitor.py`. Nếu một thiết bị thiếu trường `bandwidth`, hàm fail-fast ném ngay ngoại lệ `KeyError` và ghi log `ERROR`, triệt tiêu hoàn toàn mọi logic phỏng đoán còn sót lại.

##### 1.12. Vi phạm Principle IX.3 & XI: Ép Kiểu `int(lk.get('src'))` Gây Crash `ValueError` Với Định Danh Switch Dạng Chuỗi (done)
* **Vị trí vi phạm:** [monitor.py#L94-L97](file:///home/pbl4/PBL4/controller/monitor.py#L94-L97)
* **Đoạn mã vi phạm:**
  ```python
  u = int(lk.get("src", 0))
  u_port = int(lk.get("src_port", 0))
  v = int(lk.get("dst", 0))
  v_port = int(lk.get("dst_port", 0))
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi nạp cấu hình liên kết từ `topology_metadata.json`, code trực tiếp gọi `int(lk.get("src", 0))` và `int(lk.get("dst", 0))`.
  * Nếu Topology mới sử dụng định danh switch dạng chuỗi ký tự (ví dụ `"leaf1"`, `"spineA"`, `"s101"`), lệnh `int()` sẽ lập tức ném ngoại lệ `ValueError: invalid literal for int() with base 10: 'leaf1'`.
  * Vi phạm trực tiếp **Principle IX.3 (Type & DPID Polymorphism Normalization)** và **Principle XI (Topology-Agnostic Zero-Code-Modification)**.
* **Phương án khắc phục (Đã hoàn thành):** Chuẩn hóa toàn bộ DPID nguồn và đích qua hàm chuẩn hóa đa hình `_parse_dpid()` thay vì ép kiểu `int()` trực tiếp; hỗ trợ tra cứu đa hình `pair_candidates` theo cả raw string, số nguyên và tên chuẩn hóa, đồng thời nạp linh hoạt cho cả liên kết switch-switch lẫn switch-endpoint. Đã kiểm thử thành công qua test case `test_08_load_metadata_string_switch_ids`.

##### 1.13. Vi phạm Principle VIII.1 & II: Vòng Lặp Đọc Đĩa Vô Hạn Do Điều Kiện Cache Phụ Thuộc Cứng Vào `_WAN_DPIDS` (done)
* **Vị trí vi phạm:** [monitor.py#L63-L89](file:///home/pbl4/PBL4/controller/monitor.py#L63-L89)
* **Đoạn mã vi phạm:**
  ```python
  global _DPID_BY_HEX, _DPID_BY_INT, _DPID_BY_NAME, _PORT_CAPACITY_MAP, _WAN_DPIDS, _WAN_PORT_KEYS
  if _DPID_BY_HEX and _PORT_CAPACITY_MAP and _WAN_DPIDS:
      return
  ...
  if dev_v.get("type") == "wan":
      sw_clean = str(dev_k).strip().lower().replace("s", "")
      if sw_clean.isdigit():
          _WAN_DPIDS.add(int(sw_clean))
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `_load_dpid_metadata()` kiểm tra điều kiện bỏ qua nạp lại: `if _DPID_BY_HEX and _PORT_CAPACITY_MAP and _WAN_DPIDS: return`.
  * Nếu một Topology hoàn toàn mới không định nghĩa switch nào có thuộc tính `type == "wan"` (ví dụ mạng Data Center Leaf-Spine hoặc Enterprise Campus):
    `_WAN_DPIDS` sẽ vĩnh viễn rỗng (`set()`).
  * Hậu quả: Điều kiện cache luôn trả về `False`, khiến `ControllerMonitor` phải **đọc và parse lại toàn bộ file JSON từ đĩa cứng ở mỗi chu kỳ gọi hàm**, gây nghẽn I/O và suy giảm hiệu năng nghiêm trọng.
* **Phương án khắc phục (Đã hoàn thành):** Tách cờ `_METADATA_LOADED: bool` riêng biệt để xác nhận trạng thái nạp metadata thành công, không phụ thuộc vào việc topology có switch mang nhãn `"wan"` hay không. Đồng thời tái cấu trúc bộ đếm loss tổng thể sang mô hình Topology-Agnostic Max-Active-Loss (`max_active_loss`), loại bỏ phụ thuộc vào nhãn WAN khi tính packet loss toàn mạng.

---

#### 2. [controller/client.py](file:///home/pbl4/PBL4/controller/client.py) (DONE)

##### 2.1. Vi phạm Principle II & VIII.2: Gán Tuyến PRIMARY Ảo Khi Mạng Đang Idle (done)
* **Vị trí vi phạm:** [client.py#L97-L101](file:///home/pbl4/PBL4/controller/client.py#L97-L101)
* **Đoạn mã vi phạm:**
  ```python
  # Trường hợp mạng mới khởi tạo chưa có flow cài đặt trên switch:
  # Lấy profile WAN Primary từ topology_metadata.json làm mốc cấu hình ban đầu
  for dev_id, prof in self.wan_profiles.items():
      if not prof["is_backup"]:
          return "PRIMARY", prof["delay"], prof["bw"]
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi mạng hoàn toàn chưa phát sinh luồng dữ liệu (mạng rảnh rỗi/idle), hàm `detect_active_path_profile()` lại tự tiện trả về tuyến `"PRIMARY"` cùng thông số độ trễ và băng thông của Primary. Điều này vi phạm nguyên tắc mạng rảnh rỗi phải trả về trạng thái rỗng hoặc `"IDLE"` để người dùng phân biệt được luồng đã được thiết lập hay chưa.
* **Phương án khắc phục:** Nếu không tìm thấy active route nào, phải trả về nhãn `"IDLE"` hoặc `active_flows = []`.

##### 2.2. Vi phạm Principle VI: Lấy Max Bandwidth Toàn Mạng Làm Telemetry Đẩy Lên Backend (done)
* **Vị trí vi phạm:** [client.py#L146](file:///home/pbl4/PBL4/controller/client.py#L146)
* **Đoạn mã vi phạm:**
  ```python
  effective_bw = float(telemetry.get("max_bandwidth_mbps", 0.0))
  ...
  success = self.send_telemetry(
      bandwidth_mbps=effective_bw,
      latency_ms=latency,
      packet_loss=packet_loss,
      active_path=active_path,
      dpid=bottleneck_dpid
  )
  ```
* **Phân tích kỹ thuật & Hậu quả:** Tương tự như lỗi ở Backend routes, `client.py` lấy giá trị max throughput của toàn bộ 17 switch gửi lên `/api/network/telemetry`. Khi có tải nội bộ Core (ví dụ giữa các server với nhau), biến `effective_bw` vọt lên cao và đánh lừa Backend rằng đường WAN đang quá tải.
* **Phương án khắc phục:** Client phải đo và gửi cụ thể lưu lượng của cổng ra WAN Primary (`s12-eth3`) và Backup (`s12-eth4`).

##### 2.3. Vi phạm Principle VI & VIII.1: Gán Nhầm Switch Cổ Chai và Vọt Trễ Ảo Khi Tính Hàng Đợi WAN (done)
* **Vị trí vi phạm:** [client.py#L153-L166](file:///home/pbl4/PBL4/controller/client.py#L153-L166)
* **Đoạn mã vi phạm:**
  ```python
  # Xác định DPID của switch tải cao nhất (nếu có traffic thực tế)
  bottleneck_dpid = None
  port_bw_map = telemetry.get("port_bandwidth_map", {})
  if port_bw_map:
      highest_port = max(port_bw_map.items(), key=lambda x: x[1])[0]
      bottleneck_dpid = str(highest_port).split("_")[0]
  
  latency = self.monitor.calculate_latency_ms(
      throughput_mbps=effective_bw,
      base_latency_ms=base_lat,
      link_capacity_mbps=path_cap
  )
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Biến `bottleneck_dpid` được xác định bằng cách lấy cổng có lưu lượng lớn nhất trên toàn bộ 17 switch. Nếu có lưu lượng giữa 2 server Data Center (`s9` và `s10`) đạt 200 Mbps, code sẽ gán `bottleneck_dpid = "9"`.
  * Sau đó, nó đưa thông lượng 200 Mbps này vào hàm `calculate_latency_ms()` với dung lượng đường WAN `path_cap = 50.0 Mbps`.
  * Kết quả: Công thức hàng đợi M/M/1 tính ra `utilization = 0.98`, đẩy độ trễ đường WAN vọt lên `98 ms + 14 ms = 112 ms` hoàn toàn giả mạo, trong khi đường WAN thực tế đang rảnh rỗi!
* **Phương án khắc phục:** Chỉ tìm `bottleneck_dpid` và tính toán độ trễ hàng đợi cho các cổng WAN thuộc switch biên (`s12` và `s14`).

##### 2.4. Vi phạm Principle XI: Ép Buộc Phải Có `wan_profiles` Nếu Không Báo Lỗi `UNKNOWN` Và Làm Tê Liệt Đo Đạc (done)
* **Vị trí vi phạm:** [client.py#L98-L106, L207-L209](file:///home/pbl4/PBL4/controller/client.py#L98-L106)
* **Đoạn mã vi phạm:**
  ```python
  # Trong _load_wan_ports_from_metadata():
  if (u_dev.get("type") in ("wan", "transit") or v_dev.get("type") in ("wan", "transit")):
      wan_id = u if u_dev.get("type") in ("wan", "transit") else v
  if not wan_id:
      continue
  ...
  # Trong detect_active_path_profile():
  if not self.wan_profiles:
      print("[Controller Client ERROR] Không tìm thấy WAN profile hợp lệ trong metadata!")
      return "UNKNOWN", 0.0, 0.0, []
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Client lọc cổng và nạp cấu hình đo đạc dựa trên giả định đồ thị mạng bắt buộc phải có phân đoạn switch mang nhãn `type == "wan"` hoặc `"transit"`.
  * Nếu nạp một Topology mới dạng Mesh, Fat-Tree hoặc Data Center không gán nhãn `wan`/`transit` cho các node:
    `self.wan_profiles` và `self.wan_port_map` sẽ hoàn toàn rỗng.
  * Hậu quả: Hàm `detect_active_path_profile()` luôn trả về trạng thái `"UNKNOWN"`, `effective_bw = 0.0 Mbps`, và Client không thể thu thập được thông lượng của tuyến luồng đang chạy.
* **Phương án khắc phục:** Triển khai Kiến trúc Đa đồ thị (Multi-Graph Architecture) hỗ trợ các liên kết song song cấp độ cổng (`PATH_s{u}:{u_p}_s{v}:{v_p}`). Khám phá danh sách liên kết và cổng cần đo đạc dựa trên toàn bộ các simple path kết nối giữa các switch hoặc dựa trên đường đi thực tế của các luồng từ `get_active_routes()`, độc lập 100% với nhãn ngữ nghĩa `"wan"`. Khi mạng rảnh rỗi trả về `"IDLE"`, triệt tiêu hoàn toàn mã lỗi `"UNKNOWN"`.

---

---

#### 3. [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py)

##### 3.1. Vi phạm Principle V & VI: Nguy Cơ Flapping Tuyến Do Hết Hạn Hard Timeout
* **Vị trí vi phạm:** [flow_manager.py#L46-L47](file:///home/pbl4/PBL4/controller/flow_manager.py#L46-L47) và [flow_manager.py#L70-L71](file:///home/pbl4/PBL4/controller/flow_manager.py#L70-L71)
* **Đoạn mã vi phạm:**
  ```python
  def reroute_path(
      self,
      dpid: Any,
      target_port: int,
      match_fields: Optional[Dict[str, Any]] = None,
      priority: int = 200,
      idle_timeout: int = 60,
      hard_timeout: int = 120
  ) -> bool:
  ```
* **Phân tích kỹ thuật & Hậu quả:** Cài đặt `hard_timeout = 120` giây cho flow nắn luồng bẻ tuyến. Trong các kịch bản nghẽn kéo dài (như Scenario 5 - Golden Benchmark kéo dài 190s), khi vượt quá 120s, rule trên switch sẽ tự động bị xóa, luồng sẽ tự động nhảy ngược lại (flap) về tuyến Primary đang nghẽn do Backend AI không có vòng lặp định kỳ gia hạn rule (proactive keep-alive flow renewal).
* **Phương án khắc phục (Đã thực hiện):** Thiết lập cấu hình mặc định `hard_timeout = 0` và `idle_timeout = 0` (vô hạn) trong `flow_manager.py` để ngăn chặn hoàn toàn nguy cơ đập nhả tuyến giữa chừng. Đồng thời bổ sung hàm `delete_reroute_path` để chủ động gỡ bỏ flow khi AI phát lệnh `RESTORE` và `clear_all_reroute_flows` để dọn sạch Zombie state khi khởi động/reconnect.

##### 3.2. Vi phạm Principle I, VIII.1 & VIII.2: Silent Fallback `in_port: 1` Không Phân Biệt Luồng & Gây Asymmetric Routing Ngoài Tầm Kiểm Soát
* **Vị trí vi phạm:** [flow_manager.py#L53-L78](file:///home/pbl4/PBL4/controller/flow_manager.py#L53-L78) đối chiếu với [routes.py#L32-L33](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L32-L33)
* **Đoạn mã vi phạm:**
  ```python
  # Trong flow_manager.py:
  if match_fields is None:
      match_fields = {"in_port": 1}  # VI PHẠM PRINCIPLE VIII.2: SILENT FALLBACK NGUY HIỂM!
  ...
  payload = {
      "dpid": dpid_int,
      "priority": priority,  # priority = 200 (đè lên rule bình thường priority 100)
      "match": match_fields, # {"in_port": 1}
      "actions": [{"type": "OUTPUT", "port": target_port}]
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * **Hành vi Silent Fallback nguy hiểm (Vi phạm Principle VIII.2):** Hàm `reroute_path()` khi caller không truyền `match_fields` thì tự ý ngầm gán `match = {"in_port": 1}` với `priority = 200`. Điều này che giấu lỗi thiếu sót của caller (`routes.py`), biến một giải thuật điều phối tinh vi cấp luồng (Flow-level steering) thành bẻ thô cả cổng (Coarse Aggregate steering).
  * Vì `priority = 200` cao hơn toàn bộ các flow bình thường của Ryu Controller (`priority = 100`), **TOÀN BỘ gói tin** đi vào cổng 1 của Switch biên `s12` và `s14` (kể cả ARP, DNS, ICMP, luồng quản trị, hay các luồng nhạy cảm độ trễ) đều bị cưỡng ép nắn sang đường Backup (port 4)!
  * Đặc biệt, `routes.py` chỉ cài rule này tại 2 Switch biên `s12` và `s14`, hoàn toàn không can thiệp vào các Switch Core hay WAN3 (`s17`). Khi máy chủ Data Center gửi gói tin trả lời (ACK/Reply) về chi nhánh, các Switch Core và Controller vẫn chạy theo OSPF Cost tĩnh và **đẩy gói tin ngược về qua tuyến WAN2 Primary**!
  * Hậu quả: Gây ra hiện tượng **Định tuyến bất đối xứng (Asymmetric Routing)** không kiểm soát: chiều đi thì chạy qua WAN3 (10M), chiều về thì chạy qua WAN2 (50M đang nghẽn), làm gãy logic đo đạc và điều phối của toàn bộ hệ thống!
* **Phương án khắc phục (Đã thực hiện):** 
  1. Loại bỏ Silent Fallback: Trong `flow_manager.py`, nếu `match_fields is None`, hàm từ chối thực thi và log lỗi ngữ cảnh rõ ràng.
  2. Bổ sung hàm `extract_elephant_flow_match` trong `routes.py` trích xuất động 5-tuple từ danh sách `top_flows` để thực hiện Selective Elephant Flow Steering cho `AUTO_AI`. Với `BASELINE_1`, caller chủ động truyền rõ ràng `match_fields={"in_port": 1}` theo đúng bản chất thô sơ của Least-Loaded.
  3. Bổ sung cơ chế `delete_reroute_path` khi `RESTORE` và fail-safe cleanup dọn sạch zombie flow rules.

##### 3.3. Vi phạm OpenFlow 1.3 Bitwise Cookie Matching: `cookie_mask = 1` Gây Xóa Nhầm Toàn Bộ Flow Mặc Định (cookie=0)
* **Vị trí vi phạm:** [flow_manager.py#L77, L133](file:///home/pbl4/PBL4/controller/flow_manager.py#L77)
* **Đoạn mã vi phạm:**
  ```python
  payload: Dict[str, Any] = {
      "dpid": dpid_int,
      "cookie": 100,
      "cookie_mask": 1,  # LỖI BITWISE MASK OPENFLOW 1.3!
      ...
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong OpenFlow 1.3, khi xóa flow theo cookie, switch so khớp: `(flow.cookie & cookie_mask) == (cookie & cookie_mask)`.
  * Với `cookie = 100` ($0b1100100$) và `cookie_mask = 1`, giá trị so sánh là `100 & 1 = 0`.
  * Do đó, mọi flow có cookie số chẵn (kể cả flow định tuyến mặc định của Ryu có `cookie = 0`) đều thỏa mãn `0 & 1 == 0`!
  * Hậu quả: Khi phát lệnh gỡ flow bẻ tuyến hoặc dọn dẹp, lệnh này xóa sạch sành sanh toàn bộ flow table của switch kể cả flow định tuyến mặc định, làm sập mạng toàn diện!
* **Phương án khắc phục (Đã thực hiện):** Cấu hình `cookie_mask = 0xFFFFFFFFFFFFFFFF` (mặt nạ 64-bit toàn 1) để khớp chính xác tuyệt đối duy nhất `cookie = 100`.

##### 3.4. Vi phạm Principle VIII.2 & IX.3: `_parse_dpid_int` Nuốt Lỗi và Fallback Sang `dpid = 0`
* **Vị trí vi phạm:** [flow_manager.py#L31-L38](file:///home/pbl4/PBL4/controller/flow_manager.py#L31-L38)
* **Đoạn mã vi phạm:**
  ```python
  try:
      _, dpid_int, _ = ControllerMonitor._parse_dpid(dpid)
      ...
  except Exception as e:
      logger.error(...)
      return 0  # SILENT FALLBACK SANG 0!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi caller truyền một DPID không tồn tại (ví dụ `"s99"`), hàm nuốt lỗi và trả về `0`. Caller không bắt được lỗi mà tiếp tục đóng gói payload gửi HTTP request tới Ryu với `dpid: 0`.
* **Phương án khắc phục (Đã thực hiện):** `_parse_dpid_int` ném `ValueError` ngay khi `dpid_int <= 0`, giúp caller fail-fast và từ chối thực thi ngay từ đầu.

##### 3.5. Vi phạm Principle X (SSOT): Hardcode URL Ryu Controller Trong `FlowManager.__init__`
* **Vị trí vi phạm:** [flow_manager.py#L23](file:///home/pbl4/PBL4/controller/flow_manager.py#L23)
* **Đoạn mã vi phạm:**
  ```python
  def __init__(self, ryu_base_url: str = "http://localhost:8080"):
  ```
* **Phân tích kỹ thuật & Hậu quả:** Phá vỡ vai trò Single Source of Truth của `network/config.py` (nơi đã khai báo `RYU_REST_URL`).
* **Phương án khắc phục (Đã thực hiện):** Đã import `RYU_REST_URL` từ `network.config` làm giá trị mặc định cho `FlowManager`.

##### 3.6. Rủi ro Định tuyến Bất đối xứng (Asymmetric Routing) tác động từ backend_ai/api/routes.py
* **Bản chất tác động ***:
* File routes.py chỉ ra lệnh cho flow_manager bẻ tuyến tại 2 switch biên chi nhánh s12 và s14.
* Chiều đi (Site → Data Center): Gói tin đi qua switch s12 
* → bị bẻ ra cổng 4 (WAN3 Backup s17) 
* → Core s7 
* →
* → Server Data Center.
* Chiều về (Data Center → Site): Gói tin trả lời (TCP ACK / Reply) từ Data Center đi vào Core Switch s7. Vì routes.py không can thiệp nắn luồng trên Core Switch s7, Ryu Controller vẫn dùng giải thuật Dijkstra theo Cost tĩnh ban đầu (ryu_app.py) 
* → s7 đẩy gói tin trả về qua WAN2 Primary (50M đang nghẽn)!
* Hậu quả: Chiều đi chạy qua WAN3, chiều về chạy qua WAN2, gây lệch số liệu telemetry và đo đạc RTT / Packet Loss bị méo mó.
*Khuyến nghị kiến trúc: Khi cần nắn luồng đối xứng hoàn toàn, routes.py cần gọi reroute_path trên cả Switch Core s7/s8 (cổng 6 nối WAN3) cho chiều ngược lại. **

---

#### 4. [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py) (Đã hợp nhất duy nhất, loại bỏ trùng lặp từ ryu_app_strategy.py) (DONE)

> **GHI CHÚ HỢP NHẤT KIẾN TRÚC (SSOT - NGUYÊN TẮC X):**
> Toàn bộ logic Controller và Strategy Pattern đã được hợp nhất duy nhất vào `controller/ryu_app.py`. Tệp `ryu_app_strategy.py` đóng vai trò wrapper alias tương thích ngược, triệt tiêu 100% tình trạng phân mảnh và trùng lặp mã.

##### 4.1. Vi phạm Principle V: Cumulative Packet Loss Distortion Trong Active Probing (done)
* **Vị trí vi phạm:** [ryu_app.py#L552, L665](file:///home/pbl4/PBL4/controller/ryu_app.py#L552) và [ryu_app_strategy.py#L518-L523, L609-L610](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L518-L523)
* **Đoạn mã vi phạm:**
  ```python
  # Trong cả ryu_app.py và ryu_app_strategy.py:
  sentiêt = stat.get("sent", 1)
  stat["loss_pct"] = round(max(0.0, (sent - stat["recv"]) / float(sent) * 100.0), 2)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Biến `sent` và `recv` được cộng dồn tích lũy liên tục từ khi Controller khởi động mà không có cửa sổ trượt (sliding window) như `rtt_list`.
  * Hậu quả: Nếu kịch bản xảy ra đứt cáp tạm thời làm rớt 3 gói probe, thì trong suốt thời gian dài sau đó (kể cả khi mạng đã thông suốt 100%), `loss_pct` vẫn **không bao giờ trở về 0.00%** vì `(sent - recv) > 0` luôn dương! Điều này làm bóp méo hoàn toàn số liệu rớt gói tức thời, vi phạm **Principle V (Observation Window & Timing Alignment)**.
* **Phương án khắc phục:** Áp dụng sliding window kích thước 20 mẫu cho cả `sent` và `recv` để tính tỷ lệ rơi gói trong cửa sổ 60 giây gần nhất thay vì tích lũy toàn bộ vòng đời tiến trình.

##### 4.2. Vi phạm Principle VIII.2: Silent Fallback `edge_cost = 1` Trong Thuật Toán Dijkstra (done)

* **Vị trí vi phạm:** [ryu_app.py#L352](file:///home/pbl4/PBL4/controller/ryu_app.py#L352)
* **Đoạn mã vi phạm:**
  ```python
  # Trong find_path():
  edge_cost = self.link_costs.get((curr, neighbor), 1)
  new_cost = cost + edge_cost
  ```
  *Thực ra cost này có công thức tính toán: reference bw/link_bw
  -> gán fallback = 1 là hoàn toàn sai
  -> gán đường link yếu thành đường siêu tốc 
  (trường hợp này chỉ xảy ra nếu tệp cấu hình topology_metadata.json bị thiếu)
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong khi các file đối chứng `baseline_controller.py` và `dijkstra.py` đều tuân thủ nguyên tắc `raise KeyError` khi thiếu chi phí liên kết, thì `ryu_app.py` lại âm thầm gán mặc định `1` (`.get(..., 1)`).
  * Chi phí `1` tương đương với đường truyền 1000 Mbps của mạng lõi Core. Nếu một liên kết WAN nghẽn (ví dụ WAN3 10M, chi phí thực tế là 100) bị thiếu trong metadata hoặc lỗi format key, nó sẽ bị fallback gán chi phí `1`.
  * Hậu quả: Thuật toán Dijkstra của Controller chính sẽ coi đường WAN 10M rẻ tương đương đường 1G Core và đẩy lưu lượng vào đường này, gây nghẽn sập mạng mà không hề có cảnh báo!
* **Phương án khắc phục:** [ĐÃ SỬA XONG] Tái cấu trúc `find_path()` theo Strategy Pattern, ủy quyền trực tiếp cho `controller/routing/dijkstra.py`, ném `KeyError` và log chi tiết khi thiếu thông số liên kết.

##### 4.3. Vi phạm Principle XI: Hardcode Giới Hạn Switch ID (1 <= dpid <= 17) Trong `_normalize_dpid` (done)
* **Vị trí vi phạm:** [ryu_app.py#L43](file:///home/pbl4/PBL4/controller/ryu_app.py#L43)
* **Đoạn mã vi phạm:**
  ```python
  if isinstance(dpid, int) and 1 <= dpid <= 17:
      return dpid
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Điều kiện chặn cứng `1 <= dpid <= 17` xuất phát từ giả định đồ thị mạng hiện tại chỉ có 17 switch (s1..s17).
  * Vi phạm **Principle XI (Topology-Agnostic Zero-Code-Modification Architecture)**: Kiến trúc phải vận hành trên đồ thị mạng bất kỳ mà không cần sửa code.
  * Hậu quả thực tế: Khi doanh nghiệp mở rộng mạng (thêm switch s18, s19... hoặc chuyển sang topology khác), hàm sẽ coi các DPID hợp lệ này là dị thường, kích hoạt khối `try-except` và in cảnh báo sai lệch, cản trở việc mở rộng mạng linh hoạt.
* **Phương án khắc phục:** [ĐÃ SỬA XONG] Bỏ chặn cứng giới hạn 17 switch, chuẩn hóa `_normalize_dpid` chấp nhận mọi DPID số nguyên dương ($dpid > 0$), in log mọi exception bắt được và Fail-Fast ném `ValueError` khi gặp dữ liệu không hợp lệ.

##### 4.4. Vi phạm Principle I & XI: Cài Đặt Flow Coarse-Grained Chỉ Match `eth_dst` Trong `install_path_flows` (done)
* **Vị trí vi phạm:** [ryu_app.py#L386, L406](file:///home/pbl4/PBL4/controller/ryu_app.py#L386)
* **Đoạn mã vi phạm:**
  ```python
  # Chiều đi:
  match = parser.OFPMatch(eth_dst=dst_mac)
  # Chiều về:
  match = parser.OFPMatch(eth_dst=src_mac)
  ```
* **Phân tích kỹ thuật & Góc nhìn bài toán thực tế (Local vs Global Optimization):**
  * *Hạn chế cục bộ:* Chỉ match duy nhất `eth_dst` khiến mọi traffic từ nhiều máy trạm khác nhau gửi về cùng một Server đích đều bị gộp chung vào một tuyến đường duy nhất. Controller mất khả năng phân tải linh hoạt giữa các cặp (Client - Server) độc lập qua các liên kết WAN khác nhau (WAN1, WAN2, WAN3).
  * *Xem xét bài toán toàn cục:* Để đạt được sự cân bằng giữa **Độ chi tiết điều phối luồng (Fine-grained Traffic Engineering)** và **Dung lượng bảng chuyển tiếp phần cứng (TCAM Table Capacity của Switch)**:
    * Không nên match quá thô (chỉ `eth_dst` gây nghẽn dồn cục bộ: nếu `h1` và `h2` cùng gửi về một server, rule sau ghi đè rule trước $\rightarrow$ bẻ luồng cả 2 dồn sang cùng 1 đường gây nghẽn tiếp).
    * Cũng không nên match quá sâu (5-tuple chi tiết tới từng L4 port ngẫu nhiên) nếu hệ thống không yêu cầu phân loại QoS dịch vụ, nhằm tránh bùng nổ số lượng flow entry làm tràn TCAM của switch doanh nghiệp.
    * Giải pháp chuẩn mực toàn cục: Match cặp `(eth_src, eth_dst)` đối xứng cả 2 chiều. Điều này vừa đủ mịn để phân phối độc lập các luồng giữa từng cặp thiết bị sang các đường WAN khác nhau cho MỌI thuật toán điều phối (Dijkstra, Least-Loaded, AI Orchestrator), vừa giữ bảng Flow Table gọn gàng, ổn định.
* **Phương án khắc phục:** [ĐÃ SỬA XONG] Nâng cấp bộ lọc thành `OFPMatch(eth_src=src_mac, eth_dst=dst_mac)` cho chiều đi và `OFPMatch(eth_src=dst_mac, eth_dst=src_mac)` cho chiều về trong `install_path_flows()`, đồng thời đồng bộ toàn diện cả các vị trí xóa flow khi đứt cáp (`delete_flows_for_link`) và khi khôi phục cáp (`port_status_handler`).

##### 4.5. Vi phạm Principle II, VIII.2 & IX: Bỏ Sót Nạp `link_capacities` trong `AutonomousSdnController` Gây Crash Baseline (done)
* **Vị trí vi phạm:** [ryu_app.py#L323](file:///home/pbl4/PBL4/controller/ryu_app.py#L323)
* **Đoạn mã vi phạm:**
  ```python
  # Trong controller/ryu_app.py (_load_topology_config):
  # Chỉ tính link_costs nhưng không hề lưu link_capacities:
  cost = max(1, int(self.reference_bandwidth_mbps / bw_val))
  self.link_costs[(u, v)] = cost
  # THIẾU HOÀN TOÀN: self.link_capacities[(u, v)] = bw_val
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Thuật toán Least-Loaded (`LeastLoadedRoutingStrategy`) và Cost-Based cần biết dung lượng vật lý (Capacity Mbps) của từng liên kết giữa các Switch để tính mức sử dụng thắt cổ chai: $util = current\_bw / capacity$.
  * Trong quá trình sáp nhập `ryu_app_strategy.py` vào `ryu_app.py`, dictionary `self.link_capacities` đã bị bỏ quên, không được khởi tạo và nạp giá trị trong `AutonomousSdnController._load_topology_config()`.
  * Hậu quả: Khi các lớp con hoặc chiến lược định tuyến truy cập `self.link_capacities`, chương trình bị lỗi `AttributeError` hoặc đánh giá sai lệch toàn bộ mức sử dụng thắt cổ chai của tuyến đường.
* **Phương án khắc phục (Đã thực hiện):**
  1. Thêm `self.link_capacities = {}` và `self.port_bandwidth_map = {}` vào `__init__()` của `AutonomousSdnController`.
  2. Trong `_load_topology_config()`, nạp song công hai chiều trực tiếp từ `bw_val` của metadata: `self.link_capacities[(u, v)] = bw_val` và `self.link_capacities[(v, u)] = bw_val`.

##### 4.6. Vi phạm Principle V & VII: Đếm Đôi Số Gói Probe (`sent` bị nhân 2) Làm Sai Lệch Tỷ Lệ Packet Loss (done)
* **Vị trí vi phạm:** [ryu_app.py#L508-L543](file:///home/pbl4/PBL4/controller/ryu_app.py#L508-L543)
* **Đoạn mã vi phạm:**
  ```python
  # Trong _active_probe_loop:
  for (u, v), out_port in list(self.links.items()):
      ...
      link_key = f"{min(u, v)}-{max(u, v)}"
      now_probe = time.time()
      ...
      self.probe_stats[link_key].setdefault("sent_times", []).append(now_probe)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Ma trận `self.links` chứa toàn bộ liên kết hai chiều: cả `(u, v)` và `(v, u)`.
  * Khi duyệt qua vòng lặp, với mỗi cặp switch vật lý (ví dụ liên kết `12-16`), vòng lặp chạy qua cả `(12, 16)` và `(16, 12)`.
  * Cả hai lần duyệt đều ánh xạ vào cùng một khóa duy nhất: `link_key = "12-16"`, dẫn đến việc `sent_times` bị ghi nhận **2 lần** trong cùng một chu kỳ probe 3 giây (`recent_sent = 2 * số_chu_kỳ`).
  * Trong khi đó, gói probe phản hồi (`recv_times`) khi quay về chỉ được ghi nhận đúng theo từng gói nhận được thực tế.
  * Hậu quả: Ngay cả khi mạng thông suốt 100% (không rơi gói nào), số lượng `sent` luôn lớn gấp đôi `recv`, khiến công thức tính Loss:
    $$Loss = \frac{sent - recv}{sent} \times 100\% \ge 50\%$$
    luôn hiển thị tỷ lệ mất gói giả tạo từ 50% trở lên! Điều này làm tê liệt hoàn toàn các thuật toán đánh giá chất lượng liên kết QoS và đánh giá sai số liệu đo đạc của đề tài (Vi phạm nghiêm trọng Principle V & VII).
* **Phương án khắc phục:**
  Chuẩn hóa việc gửi và đếm gói probe: Chỉ gửi probe và đếm `sent_times` cho chiều chuẩn hóa $u < v$ trong mỗi chu kỳ thăm dò của một liên kết vật lý không định hướng, hoặc quản lý danh sách `sent_times` tách biệt cho từng hướng truyền.

##### 4.7. Vi phạm Principle I & OpenFlow Flow Pipeline: Race Condition Packet-Out Tại Switch Đích Làm Rơi Gói Đầu Tiên (done)
* **Vị trí vi phạm:** [ryu_app.py#L748-L756](file:///home/pbl4/PBL4/controller/ryu_app.py#L748-L756)
* **Đoạn mã vi phạm:**
  ```python
  # Trong _packet_in_handler:
  self.install_path_flows(src_mac=src, dst_mac=dst, ...)
  
  if target_dpid in self.datapaths:
      target_dp = self.datapaths[target_dpid]
      actions = [parser.OFPActionOutput(target_port)]
      out = parser.OFPPacketOut(
          datapath=target_dp, buffer_id=target_dp.ofproto.OFP_NO_BUFFER,
          in_port=target_dp.ofproto.OFPP_CONTROLLER, actions=actions, data=msg.data
      )
      target_dp.send_msg(out)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi một host bắt đầu truyền thông (ví dụ TCP SYN hoặc ICMP Echo Request), gói tin đầu tiên đi vào switch nguồn (`src_dpid`) kích hoạt `PacketIn`.
  * Sau khi `install_path_flows()` gửi các bản tin `OFPFlowMod` xuống dọc tuyến đường, Controller lại **bỏ qua toàn bộ các switch trung gian và switch nguồn, thực hiện Packet-Out gói tin đó trực tiếp tại switch đích (`target_dp`)**.
  * Hậu quả:
    1. Gói tin đến đích trước khi bảng luồng (Flow Table) của các switch trung gian trên đường truyền kịp nạp xong (OVS hardware TCAM write latency).
    2. Gói tin phản hồi từ host đích (TCP SYN-ACK hoặc ICMP Reply) quay trở lại có thể đâm vào các switch trung gian chưa kịp nạp flow chiều về, dẫn đến **rơi gói hoặc tăng đột biến độ trễ khởi tạo kết nối (Initial Connection Jitter / Latency Spike)**.
    3. Phá vỡ tính toàn vẹn của chuỗi xử lý gói OpenFlow (OpenFlow Pipeline Integrity).
* **Phương án khắc phục:**
  Theo chuẩn OpenFlow Switching: Gói tin đang lưu trong `PacketIn` phải được `PacketOut` tại **chính `datapath` nơi nhận được `PacketIn`** với cổng ra hướng tới nút kế tiếp trên đường đi, hoặc hướng vào bảng luồng `OFPP_TABLE` sau khi đã nạp flow.

##### 4.8. Vi phạm Principle VIII.2: Nuốt Ngữ Cảnh Ngoại Lệ Trong Active Probe Loop (done)
* **Vị trí vi phạm:** [ryu_app.py#L563-L564](file:///home/pbl4/PBL4/controller/ryu_app.py#L563-L564) và [ryu_app.py#L685-L686](file:///home/pbl4/PBL4/controller/ryu_app.py#L685-L686)
* **Đoạn mã vi phạm:**
  ```python
  except Exception as e:
      print(f"[Active Probe Loop Error] {e}")
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khối `except Exception as e` chỉ `print()` một dòng thông báo sơ sài, thiếu hoàn toàn thông tin ngữ cảnh: liên kết `(u, v)` nào, kích thước payload bao nhiêu, lỗi xảy ra ở bước unpack struct hay bước socket send.
  * Khi Mininet thay đổi trạng thái cổng hoặc gói probe bị lỗi định dạng, lỗi bị nuốt mà không ghi nhận log chi tiết, vi phạm **Principle VIII.2 (No Silent Fallback & Log with Context)**.
* **Phương án khắc phục:**
  Ghi nhận lỗi chi tiết kèm ngữ cảnh `(u, v)`, thời điểm và kiểu ngoại lệ để phục vụ audit.

##### 4.9. Vi phạm Principle II & VIII.2: Thất Thoát `link_capacities` Và `link_delays` Khi Sự Cố Cáp Xảy Ra Và Khôi Phục Trong Ryu Controller (done)
* **Vị trí vi phạm:** [ryu_app.py#L868-L904](file:///home/pbl4/PBL4/controller/ryu_app.py#L868-L904)
* **Đoạn mã vi phạm (đã xử lý):**
  * Từng tồn tại việc khi cáp DOWN chỉ pop `links` và `link_costs`, bỏ quên `link_capacities`.
  * Khi cáp UP chỉ phục hồi `links` và `link_costs` từ `original_*`, thiếu hoàn toàn `original_link_capacities` và `original_link_delays`.
* **Kết quả khắc phục:**
  * Đã bổ sung `self.original_link_capacities` và `self.original_link_delays` tại `__init__` ([ryu_app.py#L164-L165](file:///home/pbl4/PBL4/controller/ryu_app.py#L164-L165)).
  * Tại `port_status_handler`, khi `link_status == "DOWN"`, đã xóa đồng bộ cả 4 từ điển: `links`, `link_costs`, `link_capacities`, `link_delays`.
  * Khi `link_status == "UP"`, phục hồi đồng bộ cả 4 từ điển từ `self.original_*`. Toàn bộ dữ liệu dung lượng và trễ của tuyến cáp phục hồi được bảo toàn 100%. Đã kiểm thử tự động vượt qua.

##### 4.10. Vi (phạm Principle IX.3 & XI: Thiếu Chuẩn Hóa Đa Hình DPID Khi Nạp `self.links` Từ Metadata [NEW] ) (done)
* **Vị trí vi phạm:** [ryu_app.py#L246-L253](file:///home/pbl4/PBL4/controller/ryu_app.py#L246-L253)
* **Đoạn mã vi phạm:**
  ```python
  raw_links = metadata.get("links", [])
  for lk in raw_links:
      u = lk.get("src")
      u_port = lk.get("src_port")
      v = lk.get("dst")
      v_port = lk.get("dst_port")
      if u and v and u_port and v_port:
          self.links[(u, v)] = u_port
          self.links[(v, u)] = v_port
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `_load_topology_config()` đọc trực tiếp `u = lk.get("src")` và `v = lk.get("dst")` mà không chuẩn hóa qua `_normalize_dpid()`.
  * Nếu một file topology metadata mới viết `"src": "s1"` hoặc `"src": "1"` (chuỗi string):
    `self.links` sẽ lưu khóa tuple dạng chuỗi: `("s1", "s2")` hoặc `("1", "2")`.
  * Trong khi đó, các sự kiện OpenFlow của Ryu (`dp.id`, `packet_in`) luôn có kiểu số nguyên `int(1)`.
    👉 Khi Ryu tra cứu `self.links.get((dp.id, neighbor))`, Python kiểm tra `(1, 2) in self.links` và trả về `None`! Toàn bộ bảng liên kết bị tê liệt và Ryu không thể tìm thấy đường đi cho bất kỳ switch nào.
* **Phương án khắc phục:** Bắt buộc chuẩn hóa `u_int = _normalize_dpid(u)` và `v_int = _normalize_dpid(v)` trước khi nạp vào `self.links`, `self.link_costs`, và `self.link_capacities`.

---

#### 4.B. [controller/baseline_controller.py & baseline_least_loaded_controller.py] (DONE)

##### 4.B.1. Vi phạm Principle I & XII: Xóa Bỏ Luồng Bắn Gói Thừa Thãi (Zombie Polling Loop) Và Đồng Bộ Nguồn Đo Telemetry (done)
* **Vị trí vi phạm:** [baseline_least_loaded_controller.py](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py)
* **Đoạn mã vi phạm (đã xử lý):**
  * Từng tồn tại vòng lặp `_monitor_port_stats_loop` tự ý gửi `OFPPortStatsRequest` mỗi 1.0 giây xuống switch nhưng không có handler hứng, tạo thành Zombie Polling Loop và vi phạm nguyên tắc một nguồn đo đạc duy nhất (Single Telemetry Source) => Tự thu thập dữ liệu nhưng không thu dữ liệu, khi chạy thì lấy dữ liệu do monitor cung cấp => code thừa.
* **Kết quả khắc phục:** Đã loại bỏ hoàn toàn `_monitor_port_stats_loop` và các import dư thừa (`hub`, `ofproto`). Dữ liệu băng thông cổng được cấp thống nhất từ Telemetry Layer (`ControllerMonitor`) qua `port_bandwidth_map`. Code được rút gọn, chuẩn kiến trúc Strategy Pattern và toàn bộ unit test/benchmark đều PASS.

##### 4.B.2. Vi phạm Principle XI & XII: `Baseline1LeastLoadedController` Ép Buộc Metadata Phải Có Thiết Bị `"WAN"` Và Lặp Code Nạp Metadata (done)
* **Vị trí vi phạm:** [baseline_least_loaded_controller.py#L95-L147](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L95-L147)
* **Đoạn mã vi phạm (đã xử lý):**
  * Từng tồn tại đoạn code kiểm tra cưỡng bức `zone == "WAN"` hoặc `type == "wan"`, nếu không có thì `raise ValueError`.
  * Đồng thời lặp lại logic đọc JSON metadata để nạp `self.link_capacities` trong khi lớp cha `AutonomousSdnController` đã nạp đầy đủ.
* **Kết quả khắc phục:** Đã loại bỏ hoàn toàn `self.wan_switches`, `self.wan_edge_switches` (Principle XII - Purge Zombie Code) và loại bỏ hoàn toàn hàm `_load_capacities_and_wan_topology()`. Controller kế thừa 100% `self.link_capacities` từ lớp cha (Principle X - SSOT, Principle XI - Topology Agnostic). Toàn bộ unit tests và benchmark script đều vượt qua thành công.

---

#### 5. [network/config.py](file:///home/pbl4/PBL4/network/config.py) (DONE)

##### 5.1. Vi phạm Principle II & VIII.1: Khai Báo Sai Switch Biên Site B (Xung Đột Với topo_v1.py) (done)
* **Vị trí vi phạm:** [config.py#L141](file:///home/pbl4/PBL4/network/config.py#L141) đối chiếu với [topo_v1.py#L149-L150](file:///home/pbl4/PBL4/network/topo_v1.py#L149-L150)
* **Đoạn mã vi phạm:**
  ```python
  # Trong network/config.py:
  EDGE_SWITCH_A = "s12"         # Edge Switch A (Remote Site A Gateway)
  EDGE_SWITCH_B = "s13"         # Edge Switch B (Remote Site B Gateway) - SAI!
  
  # Trong khi network/topo_v1.py định nghĩa:
  s_acc_b   = self.addSwitch('s13', dpid='000000000000000d') # Access SW B
  s_edge_b  = self.addSwitch('s14', dpid='000000000000000e') # SDN Edge SW B
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Switch `s13` là Access Switch của Site B (chỉ nối với host `h_b1`, `h_b2`, `h_traf_b` và nối lên `s14`), không hề có kết nối trực tiếp vào các switch WAN (`s15`, `s16`, `s17`).
  * Switch biên thực sự của Site B là `s14` (`s_edge_b`).
  * Khai báo sai trong `config.py` làm cho lập trình viên Backend phải hardcode `dpid="14"` trong `routes.py`, tạo ra sự bất nhất (inconsistency) giữa các tầng và phá vỡ vai trò Single Source of Truth của `config.py`.
* **Phương án khắc phục (Đã thực hiện):** Đã sửa `EDGE_SWITCH_B = "s14"` trong `network/config.py` để đồng bộ hoàn toàn với `topo_v1.py` và `topology_metadata.json`.

---

#### 6. [network/topo_v1.py](file:///home/pbl4/PBL4/network/topo_v1.py)

##### 6.1. Rà Soát Tính Đồng Bộ Cấu Hình Mininet TCLink Với Topology Metadata
* **Vị trí rà soát:** [topo_v1.py#L158-L178](file:///home/pbl4/PBL4/network/topo_v1.py#L158-L178)
* **Phân tích kỹ thuật:**
  * Cần đảm bảo các tham số `bw` và `delay` trong lệnh `self.addLink()` của Mininet khớp từng bit với `link_profiles` trong `topology_metadata.json`:
    - WAN1 (`s12 <-> s15` và `s15 <-> s14`): `bw=20, delay='20ms'`
    - WAN2 (`s12 <-> s16` và `s16 <-> s14`): `bw=50, delay='10ms'`
    - WAN3 (`s12 <-> s17` và `s17 <-> s14`): `bw=10, delay='30ms'`
  * Bất kỳ sự lệch pha nào giữa băng thông cấu hình ảo TCLink và metadata cũng sẽ làm sai lệch ngưỡng kích hoạt của AI Policy Engine.

---

#### 7. [network/scenario_engine.py](file:///home/pbl4/PBL4/network/scenario_engine.py) (DONE)

##### 7.1. Vi phạm Principle I, II & VIII.3: `_sync_telemetry_to_backend()` Tự Chế Số Liệu Lý Thuyết M/M/1 & Loss Rồi Bắn Trực Tiếp Vào Backend (done)
* **Vị trí vi phạm:** [scenario_engine.py#L380-L432](file:///home/pbl4/PBL4/network/scenario_engine.py#L380-L432)
* **Đoạn mã vi phạm:**
  ```python
  # Trong ScenarioEngine._sync_telemetry_to_backend():
  # Tự tính trễ hàng đợi bằng mô hình M/M/1 lý thuyết:
  utilization = min(0.98, current_bw / max(0.1, path_capacity))
  queueing_delay = (utilization / max(0.02, 1.0 - utilization)) * 2.0  # ms
  latency = round(base_latency + queueing_delay, 1)

  # Tự tính Packet Loss bằng công thức toán học:
  loss = round(((current_bw - path_capacity) / current_bw) * 100.0, 2) if current_bw > path_capacity else 0.0

  # Đóng gói và POST trực tiếp lên Backend:
  payload = json.dumps({
      "bandwidth_mbps": current_bw,
      "latency_ms": latency,
      "packet_loss": loss,
      "active_path": active_path,
      ...
  })
  req = urllib.request.Request(f"{BACKEND_URL}/api/network/telemetry", data=payload, ...)
  urllib.request.urlopen(req, timeout=0.15)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * `scenario_engine.py` là bộ điều phối kịch bản sinh tải (iperf3 / ping) của Mininet. Nhiệm vụ duy nhất của nó là sinh lưu lượng thực tế trên data plane.
  * Việc đo đạc OpenFlow Port Stats và đẩy telemetry lên Backend là trách nhiệm độc quyền của Ryu SDN Controller (`controller/client.py`).
  * Tuy nhiên, `scenario_engine.py` lại chứa hàm `_sync_telemetry_to_backend()` đóng vai trò như một **Controller giả lập ngầm** (Simulated Telemetry Injector). Nó tự tính toán độ trễ và mất gói bằng công thức toán lý thuyết rồi liên tục bắn vào Backend qua HTTP POST `/api/network/telemetry`!
  * Hậu quả đặc biệt nghiêm trọng:
    1. **Xung đột luồng dữ liệu (Race Condition / Telemetry Collisions):** Khi cả Controller thật và Scenario Engine cùng chạy, cả 2 tiến trình cùng POST lên `/api/network/telemetry`, khiến Backend bị giằng co giữa số đo thực và số lý thuyết, làm `system_state` nhảy loạn xạ!
    2. **Nuôi dưỡng trạng thái giả (Fake Health State):** Khi tắt hoàn toàn Ryu Controller, hàm này vẫn tiếp tục POST dữ liệu, kích hoạt cờ `has_recent_simulation = True` trong `routes.py`, khiến Backend tiếp tục báo Controller `online` và `active_switches = 17` giả mạo!
* **Phương án khắc phục (ĐÃ THỰC HIỆN):** Xóa bỏ hoàn toàn hàm `_sync_telemetry_to_backend()` và các đoạn code POST telemetry giả lập trong `cleanup()` của `scenario_engine.py`. Scenario Engine chỉ tập trung sinh tải thực nghiệm iperf3; toàn bộ telemetry phải do `controller/client.py` thu thập trung thực từ OpenFlow Switch và đẩy lên Backend.

##### 7.2. Vi phạm Principle II & VIII.3: Tính Băng Thông Bằng Cách Cộng Dồn Thông Số Cấu Hình YAML Thay Vì Đo Đạc Thực Tế (done)
* **Vị trí vi phạm:** [scenario_engine.py#L282-L305](file:///home/pbl4/PBL4/network/scenario_engine.py#L282-L305)
* **Đoạn mã vi phạm:**
  ```python
  # Trong _calculate_active_bandwidth_at_second():
  for ev in self.events_cfg:
      if ev.get("type") == "traffic_burst":
          if self._is_wan_flow(ev.get("src", ""), ev.get("dst_ip", "")):
              start_t = int(ev.get("time_sec", -1))
              duration = int(ev.get("duration_sec", 30))
              if start_t <= current_sec < (start_t + duration):
                  total_bw += float(ev.get("rate_mbps", 50.0))
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm tính toán băng thông tức thời bằng cách duyệt qua cấu hình YAML và cộng dồn các giá trị danh định (`rate_mbps: 50.0`).
  * Thực tế khi mạng nghẽn hoặc packet loss cao, throughput thực sự đo được từ iPerf3 hoặc OpenFlow Port Stats sẽ bị suy giảm (ví dụ chỉ đạt 35-40 Mbps), nhưng hàm này luôn giả định cứng đạt 100% tốc độ cấu hình.
  * Việc dùng số cộng dồn danh định làm đầu vào để đánh giá nghẽn khiến báo cáo benchmark bị sai lệch với hiện trạng thực nghiệm.
* **Phương án khắc phục (ĐÃ THỰC HIỆN):** Đã đổi tên hàm thành `_get_nominal_target_bandwidth_at_second()` và quy định rõ ràng: Hàm này chỉ tính toán mức tải kế hoạch danh định (Nominal Target Load) của kịch bản phát tải iPerf3; xóa bỏ toàn bộ công thức tính độ trễ M/M/1 và loss giả mạo trong `_record_benchmark_tick()`; chuyển đổi báo cáo kết thúc kịch bản thành `Scenario Dispatch Summary` trung thực. Mọi số đo chất lượng mạng được trả về cho Ryu SDN Controller.

##### 7.3. Vi phạm Principle I, II & XI: Tự "Diễn" Quyết Định Bẻ Tuyến Của AI Trong `_determine_active_path` (done)
* **Vị trí vi phạm:** [scenario_engine.py#L330-L385](file:///home/pbl4/PBL4/network/scenario_engine.py#L330-L385)
* **Đoạn mã vi phạm:**
  ```python
  # Trong _determine_active_path():
  default_threshold = default_cap * SURGE_THRESHOLD_UTILIZATION
  if current_bw < default_threshold:
      return str(default_candidate.get("path_id", ""))
  
  # Tự ý bẻ sang tuyến thay thế:
  alternatives = [p for p in surviving_paths if str(p.get("path_id", "")) != str(default_candidate.get("path_id", ""))]
  if alternatives:
      return str(alternatives[0].get("path_id", ""))
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trách nhiệm bẻ tuyến (Traffic Steering / Rerouting) thuộc về **Backend AI Policy Engine** và **Ryu SDN Controller**.
  * `scenario_engine.py` tự cài đặt logic `if/else` để tự chuyển tuyến khi `current_bw >= 85%`, rồi dùng đường đi tự diễn này để ghi nhận số lần chuyển tuyến (`path_switches`) và tính thời gian phản ứng (`reroute_reaction_sec`).
  * Hậu quả: Báo cáo benchmark của Scenario Engine in ra kết quả dựa trên hành vi tự diễn nội bộ của chính nó, hoàn toàn không phản ánh quyết định bẻ tuyến thực tế của AI Policy Engine hay Ryu OpenFlow Flows!
* **Phương án khắc phục (ĐÃ THỰC HIỆN):** Xóa bỏ hoàn toàn hàm `_determine_active_path()` và các biến giả lập chuyển tuyến (`path_history`, `path_switches`, `reroute_reaction_sec`) khỏi `scenario_engine.py`. Scenario Engine chỉ tập trung ghi nhận tiến trình phát tải danh định; mọi việc đánh giá chuyển tuyến và đo lường thời gian phản ứng thực tế thuộc về Ryu SDN Controller và Benchmark Suite chuyên trách dựa trên FlowMod OpenFlow thật.


##### 7.4. Vi phạm Principle VIII.3: Tính Toán Độ Trễ Hàng Đợi (Queueing Delay) Bằng Mô Hình Lý Thuyết M/M/1 (done)
* **Vị trí vi phạm:** [scenario_engine.py#L428-L433](file:///home/pbl4/PBL4/network/scenario_engine.py#L428-L433)
* **Đoạn mã vi phạm:**
  ```python
  # Trong _record_benchmark_tick():
  utilization = min(0.98, bw / max(0.1, path_capacity))
  lat = round(base_latency + (utilization / max(0.02, 1.0 - utilization)) * 2.0, 1)
  self.benchmark_stats["latency_history"].append(lat)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Thay vì thu thập chỉ số RTT thực nghiệm đo bằng các gói Active Probe (Ethertype 0x07C3) của Controller hoặc log `ping` từ các host Mininet, hàm này tự áp công thức lý thuyết hàng đợi $M/M/1$: $W_q = \frac{\rho}{1 - \rho} \times 2.0 \text{ ms}$.
  * Hệ số `2.0 ms` là con số tự chế (magic number), không phản ánh đặc tính hàng đợi FIFO thực tế của OVS Linux Kernel Datapath.
  * Hậu quả: Các chỉ số "Độ trễ trung bình" và "Độ trễ phân vị P95" in trong bảng PBL4 Benchmark Report là số liệu sinh từ công thức toán mô phỏng, vi phạm nghiêm trọng **Principle VIII.3 (Absolute Prohibition of Mock Data)**.
* **Phương án khắc phục (ĐÃ THỰC HIỆN):** Xóa bỏ hoàn toàn công thức M/M/1 và mảng `latency_history` khỏi `_record_benchmark_tick()`. Dữ liệu độ trễ RTT được thu thập trung thực độc quyền từ Active Probing Engine của Ryu Controller.

##### 7.5. Vi phạm Principle VIII.3: Tự Tính Tỷ Lệ Mất Gói (Packet Loss) Bằng Công Thức Trừ Tràn Băng Thông Tuyến Tính (done)
* **Vị trí vi phạm:** [scenario_engine.py#L434](file:///home/pbl4/PBL4/network/scenario_engine.py#L434)
* **Đoạn mã vi phạm:**
  ```python
  # Trong _record_benchmark_tick():
  loss = round(((bw - path_capacity) / bw) * 100.0, 2) if bw > path_capacity else 0.0
  self.benchmark_stats["loss_history"].append(loss)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Công thức giả định ngây thơ: Cứ hễ lưu lượng cấu hình vượt quá dung lượng liên kết bao nhiêu % thì coi như mất bấy nhiêu % gói tin.
  * Trong thực tế mạng máy tính, switch có bộ đệm (Queue Buffer / qdisc) để hấp thụ các xung tải ngắn hạn (Micro-bursts), và giao thức điều khiển luồng TCP sẽ tự động hạ cửa sổ nghẽn (Congestion Window Backoff). Mất gói chỉ xảy ra khi bộ đệm thực tế bị tràn (Buffer Overflow).
  * Hậu quả: Tỷ lệ mất gói trung bình và đỉnh điểm trong báo cáo benchmark không phản ánh thực tế truyền tải của Mininet, gây sai lệch đánh giá khoa học của đề tài.
* **Phương án khắc phục (ĐÃ THỰC HIỆN):** Xóa bỏ hoàn toàn công thức tính Loss lý thuyết và mảng `loss_history` khỏi `_record_benchmark_tick()`. Số liệu Packet Loss được đo lường trung thực từ thống kê dropped packets của Switch OVS và Active Probing của Ryu Controller.



##### 7.6. Vi phạm Principle VIII.1 & XI: Giả Định Đóng Khung Vùng WAN Và Hardcode Logic Trong `_is_wan_flow` (done)
* **Vị trí vi phạm:** [scenario_engine.py#L222-L241](file:///home/pbl4/PBL4/network/scenario_engine.py#L222-L241)
* **Đoạn mã vi phạm (đã xử lý):**
  * Từng tồn tại hardcode `branch_zones = {"REMOTE_A", "REMOTE_B"}`.
  * Sau đó sửa thành kiểm tra `dev.get("type") == "wan"` hoặc `dev.get("zone") == "WAN"`. Cách này vẫn vi phạm **Principle XI (Topology-Agnostic Zero-Code-Modification)** do áp đặt tư duy Multi-WAN framing lên đồ thị mạng tổng quát, làm sai lệch mức tải danh định khi đưa vào topo Data Center/Campus.
* **Kết quả khắc phục:** Đã tái cấu trúc hàm `_is_wan_flow` vận hành thuần túy trên lý thuyết đồ thị (Graph Theory):
  * Một luồng là transit flow giữa các switch khi và chỉ khi `sw_src != sw_dst` (hoặc kiểm tra liên vùng nếu chưa gán switch).
  * Triệt tiêu hoàn toàn sự phụ thuộc vào nhãn `"wan"` hay `"zone == WAN"`. Toàn bộ unit tests của `ScenarioEngine` đều PASS.

---

#### 8. [controller/routing/cost_based.py](file:///home/pbl4/PBL4/controller/routing/cost_based.py) (DONE)

##### 8.1. Vi phạm Principle VIII.2 & X: Silent Fallback Độ Trễ `delay_ms = 1.0` Do Thiếu `link_delays` Trong Controller (done)
* **Vị trí vi phạm:** [cost_based.py#L126](file:///home/pbl4/PBL4/controller/routing/cost_based.py#L126) đối chiếu với [ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py)
* **Đoạn mã vi phạm (đã xử lý):**
  * Từng tồn tại việc `cost_based.py` tự ý gán ngầm `delay_ms = link_delays.get((u, v), 1.0)`.
  * Trong khi đó `AutonomousSdnController` lại chưa từng nạp `self.link_delays` từ metadata.
* **Kết quả khắc phục:**
  1. Trong `controller/ryu_app.py`: Đã nạp đầy đủ `self.link_delays` trực tiếp từ `link_profiles` trong metadata với cơ chế parse an toàn và fail-fast. Đồng thời lưu trữ `original_link_delays` và `original_link_capacities` để tự động phục hồi khi sự cố nối lại cáp xảy ra (xử lý triệt để cả Mục 4.9).
  2. Trong `controller/routing/cost_based.py`: Loại bỏ hoàn toàn fallback `1.0`. Nếu một liên kết thiếu `delay_ms`, tuyến đó lập tức bị đánh dấu vô hạn `float('inf')` để bảo đảm tính trung thực của dữ liệu. Toàn bộ unit tests và benchmark đối đầu 3 thuật toán đều vượt qua thành công.

##### 8.2. Vi phạm Principle IX.1 & IX.3: Lệch Pha Định Dạng Key Cổng Giữa Tuple Và Chuỗi String Trong `cost_based.py` Và `least_loaded.py` (done)
* **Vị trí vi phạm:**
  * [cost_based.py#L84](file:///home/pbl4/PBL4/controller/routing/cost_based.py#L84) (`port_bw_map`) & [cost_based.py#L99](file:///home/pbl4/PBL4/controller/routing/cost_based.py#L99) (`port_loss_map`)
  * [least_loaded.py#L47](file:///home/pbl4/PBL4/controller/routing/least_loaded.py#L47) (`port_bw_map`)
  * Đối chiếu với: [controller/monitor.py#L735-L780](file:///home/pbl4/PBL4/controller/monitor.py#L735-L780)
* **Đoạn mã vi phạm:**
  ```python
  # Trong cost_based.py:
  current_bw = port_bw_map.get((u, out_port), 0.0)
  loss_rate = port_loss_map.get((u, out_port), 0.0)

  # Trong least_loaded.py:
  current_bw = port_bw_map.get((u, out_port), 0.0)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * `ControllerMonitor` lưu trữ khóa cổng dưới dạng chuỗi string: `f"{dpid}_{port_no}"` (vd: `"12_3"`) hoặc `f"{sw_name}_{port_no}"` (vd: `"s12_3"`).
  * Trong khi đó, cả `cost_based.py` và `least_loaded.py` chỉ tra cứu cứng tuple `(u, out_port)` (vd: `(12, 3)`).
  * Hậu quả: Khi chạy thực tế trên Mininet, cả 2 giải thuật này đều không khớp key và trả về mặc định `0.0`. Cả Least-Loaded và Cost-Based đều bị "mù" trước tình trạng nghẽn băng thông và mất gói trên mạng thật.
* **Phương án khắc phục:** Định nghĩa phương thức chuẩn hóa đa hình `get_port_metric(metric_map, dpid, port_no)` dùng chung tại lớp cha `BaseRoutingStrategy` (`controller/routing/base.py`) để hỗ trợ tra cứu cả tuple `(dpid, port_no)` lẫn chuỗi `f"{dpid}_{port_no}"` và `f"s{dpid}_{port_no}"`. Cả 2 lớp con tái sử dụng từ lớp cha.

##### 8.3. Vi phạm Principle VIII.1 & XI: Hardcode Magic Number `ref_max_delay_ms = 50.0` Gây Méo Hàm Mục Tiêu Khi Thay Đổi Topology [NEW] (done)
* **Vị trí vi phạm:** [cost_based.py#L33](file:///home/pbl4/PBL4/controller/routing/cost_based.py#L33) và [cost_based.py#L144](file:///home/pbl4/PBL4/controller/routing/cost_based.py#L144)
* **Đoạn mã vi phạm:**
  ```python
  def __init__(..., ref_max_delay_ms: float = 50.0):
      ...
      self.ref_max_delay_ms = max(1.0, float(ref_max_delay_ms))
  ...
  norm_d = total_delay_ms / self.ref_max_delay_ms
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Giá trị `50.0 ms` là một Magic Number gán cứng, ước lượng chủ quan dựa trên topology hiện tại.
  * **Tại sao không thể dùng thuần Min-Max Normalization giữa các candidate paths cục bộ?**
    1. *Hiện tượng Normalization Collapse khi $N=1$*: Nếu giữa cặp $(src, dst)$ chỉ có 1 đường duy nhất $P_1$, công thức $\frac{D - D_{\min}}{D_{\max} - D_{\min}}$ hoặc chia cho chính nó sẽ ép $norm\_d = 1.0$ (bị phạt trễ tối đa một cách vô lý dù tuyến chỉ trễ $0.5\text{ ms}$).
    2. *Mất thang đo vật lý thực tế*: Nếu tuyến A trễ $10.0\text{ ms}$ và tuyến B trễ $10.1\text{ ms}$, Min-Max sẽ ép tuyến A là $0.0$ và tuyến B là $1.0$, phóng đại độ lệch $0.1\text{ ms}$ thành mức phạt trần ngang ngửa trễ $1000\text{ ms}$!
* **Phương án khắc phục (Đã hoàn thành - Chuẩn hóa SLA Target Bound theo Tiêu chuẩn Quốc tế):** 
  * Áp dụng công thức chuẩn hóa theo cam kết chất lượng dịch vụ SLA (SLA Target Bound Normalization):
    $$\text{norm\_d} = \min\left(1.0, \frac{\text{total\_delay\_ms}}{\text{sla\_max\_delay\_ms}}\right)$$
  * **Cơ sở khoa học xác định `sla_max_delay_ms = 100.0 ms` (SSOT trong `topology_metadata.json`):**
    * *Căn cứ chuẩn ITU-T G.114 & Cisco Campus QoS Design 4.0*: Độ trễ toàn trình tối đa từ miệng người nói đến tai người nghe (Mouth-to-Ear End-to-End Latency) là **$150\text{ ms}$**.
    * *Trừ hao thành phần thiết bị đầu cuối*: Thiết bị đầu cuối của người dùng luôn tiêu tốn một khoản trễ cố định gồm: trễ mã hóa Codec ($20\text{ ms} - 30\text{ ms}$) và bộ đệm chống rung Jitter Buffer ($30\text{ ms} - 50\text{ ms}$), tổng cộng khoảng **$50\text{ ms}$**.
    * *Ngân sách thực tế cho hạ tầng mạng (Network Delay Budget)*: Do đó, độ trễ thuần túy trên hạ tầng mạng truyền dẫn (SDN WAN / LAN) mà controller quản lý chỉ được phép chiếm tối đa:
      $$\text{Network Budget} = 150\text{ ms} - 50\text{ ms} (\text{Terminal Processing}) = \mathbf{100.0\text{ ms}}$$
  * Đưa `sla_max_delay_ms: 100.0` vào `policy_thresholds` của `topology_metadata.json` (SSOT).
  * Trong `CostBasedRoutingStrategy`, hàm `get_topology_ref_delay(context)` đọc trực tiếp từ `policy_thresholds` (hoặc fallback theo cận trên đường kính đồ thị), triệt tiêu 100% hardcode magic number. Đồng bộ hóa với `BaselineCostBasedController` và test suite benchmark.

##### 8.4. Vi phạm DRY Principle & Clean Architecture: Trùng Lặp 100% Mã Nguồn Thuật Toán `get_candidate_paths` Giữa `cost_based.py` Và `least_loaded.py` [NEW] (done)
* **Vị trí vi phạm:** [cost_based.py#L54-L86](file:///home/pbl4/PBL4/controller/routing/cost_based.py#L54-L86) và [least_loaded.py#L26-L58](file:///home/pbl4/PBL4/controller/routing/least_loaded.py#L26-L58)
* **Đoạn mã vi phạm:**
  Toàn bộ 33 dòng code duyệt BFS tìm đường đi đơn loop-free (với tham số `max_extra_hops`) trong `CostBasedRoutingStrategy` được copy nguyên bản từ `LeastLoadedRoutingStrategy`.
* **Phân tích kỹ thuật & Hậu quả:**
  * Vi phạm nguyên tắc DRY (Don't Repeat Yourself) và Clean Architecture (Strategy Pattern).
  * Lớp cơ sở `BaseRoutingStrategy` (`controller/routing/base.py`) chưa cung cấp phương thức dùng chung này, khiến các lớp con phải tự triển khai lại logic giống hệt nhau. Khi cần bảo trì, tối ưu hóa thuật toán duyệt đường đi (như cắt tỉa chu trình, caching), lập trình viên phải sửa đồng thời ở nhiều file khác nhau, dễ dẫn đến bất nhất logic.
* **Phương án khắc phục:**
  * Chuyển toàn bộ phương thức `get_candidate_paths(self, src_dpid: int, dst_dpid: int, links: dict, max_extra_hops: int = 1)` lên lớp cha `BaseRoutingStrategy`.
  * Xóa bỏ mã nguồn trùng lặp ở cả 2 lớp con `CostBasedRoutingStrategy` và `LeastLoadedRoutingStrategy`, để cả 2 kế thừa trực tiếp từ lớp cha.