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
| controller/monitor.py    | - VIII.1/8: Tự phỏng đoán dung lượng link theo đuôi| - II: Cung cấp đồ thị 34 nút giả mạo để Backend   |
|                          |   số DPID switch (16->50M, 15->20M, 17->10M)       |   và Frontend vẽ mạng khi Controller offline      |
|                          | - VIII.1/8: get_default_fallback_topology() tự sinh| - II: Dùng mô hình trễ hàng đợi lý thuyết thay    |
|                          |   17 switch, 29 links, 18 hosts tĩnh khi Ryu sập   |   cho việc đo RTT thực nghiệm                     |
|                          | - VIII.1/8: get_port_capacity() fallback 100M/1000M| - II: Sai lệch % Port Util khi switch WAN (s15/   |
|                          |   nếu port không có trong metadata                 |   s16/s17) bị tính theo dung lượng 100M mặc định  |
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
| ryu_app_strategy.py      |   số gói probe sent/recv                           |   lũy vĩnh viễn khiến tỷ lệ rớt gói không bao giờ |
|                          |                                                    |   trở về 0% sau khi sự cố mạng đã phục hồi        |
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

##### 1.1. Vi phạm Principle VIII.1 & VIII.8: Hardcoded Fallback Capacities Theo Đuôi Số Hiệu Switch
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

##### 1.2. Vi phạm Principle VIII.1 & VIII.8: Hardcoded Fallback Topology Trong Controller Monitor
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

##### 1.3. Vi phạm Principle VIII.4 & VIII.6: Mô Hình Trễ Hàng Đợi M/M/1 Heuristic Không Tagging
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

##### 1.4. Vi phạm Principle VIII.1 & VIII.8: Hardcoded Fallback Port Capacity Trong `get_port_capacity()`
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
* **Phương án khắc phục:** Tra cứu chuẩn xác từ `topology_metadata.json`; nếu không tìm thấy cổng thì raise exception hoặc log ERROR rõ ràng, tuyệt đối không âm thầm gán `100.0`.

##### 1.5. Vi phạm Principle V & VIII.2: Cumulative Packet Loss Bias Trong `calculate_packet_loss()`
* **Vị trí vi phạm:** [monitor.py#L960-L980](file:///home/pbl4/PBL4/controller/monitor.py#L960-L980)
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
* **Phương án khắc phục:** Lưu `prev_dropped` và `prev_packets` của từng cổng switch; tính tỷ lệ mất gói tức thời theo công thức `delta_dropped / max(1, delta_packets + delta_dropped) * 100.0`.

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
* **Phương án khắc phục:** Tính `packet_loss` riêng biệt cho từng cổng WAN thắt cổ chai; khi delta = 0, trả về 0.0%, tuyệt đối không fallback về bộ đếm tích lũy lịch sử.

##### 1.7. Vi phạm Principle VIII.2 & VIII.3: `get_switches()` Tự Sinh 17 Switch Ảo Từ Metadata Khi Mất Kết Nối Controller
* **Vị trí vi phạm:** [monitor.py#L591-L598](file:///home/pbl4/PBL4/controller/monitor.py#L591-L598)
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
* **Phương án khắc phục:** Khi Controller không phản hồi, trả về danh sách rỗng `[]` và báo lỗi kết nối rõ ràng, cấm trả về switch từ metadata.

---

#### 2. [controller/client.py](file:///home/pbl4/PBL4/controller/client.py)

##### 2.1. Vi phạm Principle II & VIII.2: Gán Tuyến PRIMARY Ảo Khi Mạng Đang Idle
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

##### 2.2. Vi phạm Principle VI: Lấy Max Bandwidth Toàn Mạng Làm Telemetry Đẩy Lên Backend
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

##### 2.3. Vi phạm Principle VI & VIII.1: Gán Nhầm Switch Cổ Chai và Vọt Trễ Ảo Khi Tính Hàng Đợi WAN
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
* **Phương án khắc phục:** Thiết lập cơ chế gia hạn định kỳ (Keep-alive renewal loop) trong Backend hoặc cấu hình `hard_timeout = 0` (vô hạn) và chủ động xóa flow khi AI phát lệnh `RESTORE`.

##### 3.2. Vi phạm Principle I & VIII.1: Match Thô `in_port: 1` Không Phân Biệt Luồng & Gây Asymmetric Routing Ngoài Tầm Kiểm Soát
* **Vị trí vi phạm:** [flow_manager.py#L53-L78](file:///home/pbl4/PBL4/controller/flow_manager.py#L53-L78)
* **Đoạn mã vi phạm:**
  ```python
  if match_fields is None:
      match_fields = {"in_port": 1}
  ...
  payload = {
      "dpid": dpid_int,
      "priority": priority,  # priority = 200 (đè lên rule bình thường priority 100)
      "match": match_fields, # {"in_port": 1}
      "actions": [{"type": "OUTPUT", "port": target_port}]
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `reroute_path()` khi không truyền `match_fields` thì mặc định ép `match = {"in_port": 1}` với `priority = 200`.
  * Vì `priority = 200` cao hơn toàn bộ các flow bình thường của Ryu Controller (`priority = 100`), **TOÀN BỘ gói tin** đi vào cổng 1 của Switch biên `s12` và `s14` (kể cả ARP, DNS, ICMP, luồng quản trị, hay các luồng không phải surge) đều bị cưỡng ép nắn sang đường Backup (port 4)!
  * Đặc biệt, `routes.py` chỉ cài rule này tại 2 Switch biên `s12` và `s14`, hoàn toàn không can thiệp vào các Switch Core hay WAN3 (`s17`). Khi máy chủ Data Center gửi gói tin trả lời (ACK/Reply) về chi nhánh, các Switch Core và Controller vẫn chạy theo OSPF Cost tĩnh và **đẩy gói tin ngược về qua tuyến WAN2 Primary**!
  * Hậu quả: Gây ra hiện tượng **Định tuyến bất đối xứng (Asymmetric Routing)** không kiểm soát: chiều đi thì chạy qua WAN3 (10M), chiều về thì chạy qua WAN2 (50M đang nghẽn), làm gãy logic đo đạc và điều phối của toàn bộ hệ thống!
* **Phương án khắc phục:** Bắt buộc cài đặt bộ lọc 5-tuple (IP nguồn, IP đích, Protocol, L4 Port) để chỉ nắn đúng luồng gây nghẽn (Selective Flow Steering); đồng thời phải cài đặt quy tắc End-to-End đối xứng cả 2 chiều thay vì chỉ vá víu cục bộ ở switch biên.

---

#### 4. [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py) & [controller/ryu_app_strategy.py](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py)

##### 4.1. Vi phạm Principle V: Cumulative Packet Loss Distortion Trong Active Probing
* **Vị trí vi phạm:** [ryu_app.py#L552, L665](file:///home/pbl4/PBL4/controller/ryu_app.py#L552) và [ryu_app_strategy.py#L518-L523, L609-L610](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L518-L523)
* **Đoạn mã vi phạm:**
  ```python
  # Trong cả ryu_app.py và ryu_app_strategy.py:
  sent = stat.get("sent", 1)
  stat["loss_pct"] = round(max(0.0, (sent - stat["recv"]) / float(sent) * 100.0), 2)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Biến `sent` và `recv` được cộng dồn tích lũy liên tục từ khi Controller khởi động mà không có cửa sổ trượt (sliding window) như `rtt_list`.
  * Hậu quả: Nếu kịch bản xảy ra đứt cáp tạm thời làm rớt 3 gói probe, thì trong suốt thời gian dài sau đó (kể cả khi mạng đã thông suốt 100%), `loss_pct` vẫn **không bao giờ trở về 0.00%** vì `(sent - recv) > 0` luôn dương! Điều này làm bóp méo hoàn toàn số liệu rớt gói tức thời, vi phạm **Principle V (Observation Window & Timing Alignment)**.
* **Phương án khắc phục:** Áp dụng sliding window kích thước 20 mẫu cho cả `sent` và `recv` để tính tỷ lệ rơi gói trong cửa sổ 60 giây gần nhất thay vì tích lũy toàn bộ vòng đời tiến trình.

##### 4.2. Vi phạm Principle VIII.2: Silent Fallback `edge_cost = 1` Trong Thuật Toán Dijkstra
* **Vị trí vi phạm:** [ryu_app.py#L352](file:///home/pbl4/PBL4/controller/ryu_app.py#L352)
* **Đoạn mã vi phạm:**
  ```python
  # Trong find_path():
  edge_cost = self.link_costs.get((curr, neighbor), 1)
  new_cost = cost + edge_cost
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong khi các file đối chứng `baseline_controller.py` và `dijkstra.py` đều tuân thủ nguyên tắc `raise KeyError` khi thiếu chi phí liên kết, thì `ryu_app.py` lại âm thầm gán mặc định `1` (`.get(..., 1)`).
  * Chi phí `1` tương đương với đường truyền 1000 Mbps của mạng lõi Core. Nếu một liên kết WAN nghẽn (ví dụ WAN3 10M, chi phí thực tế là 100) bị thiếu trong metadata hoặc lỗi format key, nó sẽ bị fallback gán chi phí `1`.
  * Hậu quả: Thuật toán Dijkstra của Controller chính sẽ coi đường WAN 10M rẻ tương đương đường 1G Core và đẩy lưu lượng vào đường này, gây nghẽn sập mạng mà không hề có cảnh báo!
* **Phương án khắc phục:** Triệt tiêu fallback mặc định `1`, bắt buộc ném ngoại lệ rõ ràng (`raise KeyError`) nếu liên kết thiếu thông số chi phí danh định.

---

#### 5. [network/config.py](file:///home/pbl4/PBL4/network/config.py)

##### 5.1. Vi phạm Principle II & VIII.1: Khai Báo Sai Switch Biên Site B (Xung Đột Với topo_v1.py)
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
* **Phương án khắc phục:** Sửa ngay `EDGE_SWITCH_B = "s14"` trong `network/config.py` để đồng bộ hoàn toàn với `topo_v1.py` và `topology_metadata.json`.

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

#### 7. [network/scenario_engine.py](file:///home/pbl4/PBL4/network/scenario_engine.py)

##### 7.1. Vi phạm Principle I, II & VIII.3: `_sync_telemetry_to_backend()` Tự Chế Số Liệu Lý Thuyết M/M/1 & Loss Rồi Bắn Trực Tiếp Vào Backend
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
* **Phương án khắc phục:** Triệt tiêu hoàn toàn hàm `_sync_telemetry_to_backend()` trong `scenario_engine.py`. Scenario Engine chỉ tập trung sinh tải thực nghiệm iperf3; toàn bộ telemetry phải do `controller/client.py` thu thập trung thực từ OpenFlow Switch và đẩy lên Backend.


