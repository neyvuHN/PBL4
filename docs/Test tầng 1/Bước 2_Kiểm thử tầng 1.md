Analyzed Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md:L1-202
Analyzed 5 tiêu chí ở tầng 1.md:L1-188
Analyzed Lỗi T1 (p2).md:L1-200
Analyzed flow_manager.py:L1-350
Analyzed test_flow_manager.py:L1-256
Analyzed monitor.py:L1-250
Analyzed monitor.py:L900-1200
Analyzed flow_manager.py:L345-427
Analyzed monitor.py:L250-900
Analyzed monitor.py:L1200-1303
Ran run FlowManager unit tests

Để kiểm thử **Bước 2: Test Tích Hợp Flow Manager & Monitor (Ryu REST Contract)** tại [Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md](file:///home/pbl4/PBL4/docs/Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md#L130-L135) đạt độ tin cậy 100% và bao phủ toàn bộ các lỗ hổng tiềm ẩn theo Hiến pháp ([constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md)), chúng ta cần bóc tách toàn bộ các nhánh giao thức giữa [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py) và [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py) với Ryu REST API.

Dưới đây là **Danh mục đầy đủ 20 trường hợp kiểm thử (Test Cases)** chia làm 4 nhóm và **Kế hoạch hướng dẫn test từng bước một**.

---

## PHẦN 1: Tổng Hợp Tất Cả Các Trường Hợp Cần Test (20 Test Cases)

### Nhóm A: Kịch bản Ryu Controller Offline / Lỗi Kết Nối (Fail-Safe & No Silent Fallback)
> **Mục tiêu:** Đảm bảo khi Ryu tắt, treo (timeout), hoặc trả về HTTP 500/404, hệ thống **bắt đúng ngoại lệ, ghi log `ERROR`, xóa sạch zombie cache và trả về `False` / `[]`**, tuyệt đối không báo thành công ảo hoặc trả về dữ liệu giả lập từ metadata.

| Mã TC | Hàm / Module mục tiêu | Tình huống giả lập / Đầu vào | Kết quả kỳ vọng (Pass Criteria) |
| :--- | :--- | :--- | :--- |
| **TC-A1** | `FlowManager.reroute_path()` | Ryu đang tắt (`ConnectionError` / `Timeout`) | Trả về `False`, ghi `logger.error`, `last_status["success"] == False`. |
| **TC-A2** | `FlowManager.reroute_path()` | Ryu trả về `HTTP 500` hoặc `HTTP 404` | Trả về `False`, ghi `logger.error` kèm mã HTTP, `last_status["http_status"] == 500`. |
| **TC-A3** | `FlowManager.clear_all_reroute_flows()` | Ryu đang tắt (`dpids=None` $\rightarrow$ `get_all_switches()` trả về `[]`) | **Bắt buộc trả về `False`** (không được lặp qua mảng rỗng rồi trả về `True` giả mạo). |
| **TC-A4** | `FlowManager.delete_reroute_path()` & `set_meter_qos()` | Ryu đang tắt (`ConnectionRefusedError`) | Trả về `False`, ghi `logger.error`, cập nhật `last_status["error"]`. |
| **TC-A5** | `ControllerMonitor.get_switches()` | Ryu đang tắt (cả `/v1.0/topology/switches` và `/stats/switches` đều lỗi) | Trả về `[]`, `cached_switches == []`, ghi `logger.error`. **Tuyệt đối không** đọc 17 switch từ `topology_metadata.json` để trả về. |
| **TC-A6** | `ControllerMonitor.get_network_telemetry()` | Ryu đang tắt hoặc vừa ngắt kết nối đột ngột (Zombie State Cleanup - Principle IX.4) | Không bị crash `ThreadPoolExecutor(max_workers=0)`. Trả về `is_connected: False`, `active_switches: 0`, `max_bandwidth_mbps: 0.0`, và **xóa sạch** `port_bandwidth_map`, `port_utilization_map`, `port_loss_map`, `active_dpids`. |
| **TC-A7** | `ControllerMonitor.get_raw_topology()` | 1. Ryu tắt từ đầu (chưa có cache)<br>2. Ryu đang chạy có cache rồi tắt đột ngột | 1. Trả về `is_live_connected: False`, `switches: []`, `links: []`.<br>2. Trả về bản cache kèm cờ `is_live_connected: False` và **`is_stale: True`**. |

---

### Nhóm B: Kịch bản Nắn Luồng 2 Chiều Đối Xứng (Bidirectional Symmetric Steering)
> **Mục tiêu:** Đảm bảo [flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py#L26-L264) cài đặt chuẩn xác cả chiều đi (Forward) và chiều về (Reverse), bảo toàn giao thức và không gây hiện tượng Flapping.

| Mã TC | Hàm / Module mục tiêu | Tình huống giả lập / Đầu vào | Kết quả kỳ vọng (Pass Criteria) |
| :--- | :--- | :--- | :--- |
| **TC-B1** | `invert_match_fields()` | 1. Đủ 5-tuple TCP (`ipv4_src`, `ipv4_dst`, `tcp_src`, `tcp_dst`)<br>2. Đủ 5-tuple UDP<br>3. Chỉ có 1 chiều (`ipv4_dst` hoặc `tcp_dst`)<br>4. Rỗng `{}` hoặc `None` | 1 & 2. Hoán đổi chính xác `src <-> dst` cho cả IP và Port.<br>3. Chuyển `ipv4_dst` thành `ipv4_src` và xóa key `ipv4_dst` cũ.<br>4. `{}` trả về `{}`, `None` trả về `None`. |
| **TC-B2** | `FlowManager.reroute_symmetric_path()` | Truyền `forward_rules` (M switch) + `reverse_rules` (K switch) + `match_fields` | Gửi tổng cộng $M + K$ lệnh POST tới `/stats/flowentry/add`. $M$ lệnh đầu mang `match` gốc, $K$ lệnh sau mang `match` đã đảo ngược. |
| **TC-B3** | `FlowManager.reroute_path()` (Payload OpenFlow 1.3 Contract) | Kiểm tra chi tiết JSON payload gửi sang Ryu | `dpid` là `int` (không phải chuỗi `"s12"`), `cookie == 100`, `cookie_mask == 0`, `hard_timeout == 0`, `idle_timeout == 0` (chống Flapping), `priority == 200`, `actions == [{"type": "OUTPUT", "port": target_port}]`. |
| **TC-B4** | `FlowManager.reroute_path()` kèm `meter_id` | Truyền `meter_id=1` khi nắn luồng kèm QoS Rate Limit | JSON payload phải tự động sinh trường `"instructions"` gồm `APPLY_ACTIONS` và `{"type": "METER", "meter_id": 1}`. |
| **TC-B5** | `FlowManager.reroute_symmetric_path()` (Partial Failure) | Chiều Forward thành công (`HTTP 200`), nhưng 1 switch ở chiều Reverse bị lỗi (`HTTP 500` hoặc timeout) | Hàm phải trả về `False` (không được báo `True` khi nắn lệch 1 chiều) và ghi nhận lỗi vào `last_status`. |
| **TC-B6** | `FlowManager.reroute_path()` (Validate Input Fail-Fast) | 1. `match_fields=None`<br>2. `target_port <= 0`<br>3. `dpid="s99_khong_ton_tai"` | Cả 3 trường hợp đều bị chặn ngay lập tức, trả về `False`, ghi `logger.error`, **không gửi** bất kỳ HTTP request nào sang Ryu. |

---

### Nhóm C: Kịch bản Dọn Dẹp Flow & Khôi Phục Nguyên Trạng (Restore & Cookie Mask)
> **Mục tiêu:** Đảm bảo lệnh xóa chỉ gỡ bỏ các flow bẻ tuyến (`cookie=100`), **tuyệt đối không xóa nhầm** các flow định tuyến mặc định (`cookie=0`) của Ryu.

| Mã TC | Hàm / Module mục tiêu | Tình huống giả lập / Đầu vào | Kết quả kỳ vọng (Pass Criteria) |
| :--- | :--- | :--- | :--- |
| **TC-C1** | `FlowManager.delete_reroute_path()` | Gọi xóa flow trên 1 switch bất kỳ (dưới dạng `"s12"`, `"12"`, `12`, hoặc `"000000000000000c"`) | Gửi POST tới `/stats/flowentry/delete` với `dpid: 12`, `cookie: 100`, và **`cookie_mask: 0xFFFFFFFFFFFFFFFF`** (`18446744073709551615`). |
| **TC-C2** | `FlowManager.clear_all_reroute_flows()` | 1. Truyền danh sách `dpids=['s12', 's7', 's8']`<br>2. Không truyền `dpids=None` (Ryu đang online có N switch) | 1. Gửi chính xác 3 lệnh delete tới 3 switch.<br>2. Tự động gọi `get_all_switches()` và gửi lệnh delete tới toàn bộ $N$ switch đang kết nối. |
| **TC-C3** | `FlowManager.clear_all_reroute_flows()` (Partial Failure) | Có 1 switch trong danh sách bị mất kết nối giữa chừng khi đang xóa | Vẫn tiếp tục xóa hết các switch còn lại trong danh sách, nhưng kết quả cuối cùng trả về `False`. |

---

### Nhóm D: Kịch bản Hợp Đồng Telemetry của `ControllerMonitor` (Accuracy & Anti-Mock)
> **Mục tiêu:** Đảm bảo `monitor.py` tính toán đúng công thức vật lý từ bộ đếm OpenFlow, lọc bỏ cổng ảo `LOCAL`, xử lý đúng khi bộ đếm reset và khi mạng rảnh.

| Mã TC | Hàm / Module mục tiêu | Tình huống giả lập / Đầu vào | Kết quả kỳ vọng (Pass Criteria) |
| :--- | :--- | :--- | :--- |
| **TC-D1** | `ControllerMonitor.get_network_telemetry()` (Idle & Delta Rate) | Chu kỳ 1: Snapshot khởi tạo.<br>Chu kỳ 2 ($\Delta t = 1.0\text{s}$):<br>- TH1 (Idle): `rx_bytes`, `tx_bytes` không đổi.<br>- TH2 (Active): Tăng thêm `2,500,000 bytes`. | - TH1 (Idle): `max_bandwidth_mbps == 0.0`, `top_heavy_flows == []`.<br>- TH2 (Active): Tính đúng $\frac{2.5 \times 10^6 \times 8}{1.0 \times 10^6} = 20.0\text{ Mbps}$, cập nhật đủ 3 định dạng key (`"12_4"`, `"s12_4"`) trong `port_bandwidth_map`. |
| **TC-D2** | `ControllerMonitor.get_network_telemetry()` (Counter Reset & LOCAL Port) | 1. Port có `port_no` là `"LOCAL"` hoặc `"4294967294"`.<br>2. Switch khởi động lại làm `rx_bytes < prev_rx_bytes`. | 1. Bỏ qua hoàn toàn cổng `LOCAL`.<br>2. Không sinh số âm! Gán băng thông/loss của cổng đó về `0.0` và cập nhật lại mốc `prev_port_map` mới. |
| **TC-D3** | `ControllerMonitor.get_port_capacity()` (Fail-Fast SSOT) | Truy vấn `get_port_capacity(dpid, port_no)` với một cổng không được khai báo trong `topology_metadata.json` | Ném ngoại lệ **`KeyError`** ngay lập tức và ghi `logger.error` (Cấm trả về `100.0` hay `0.0` ngầm định). |
| **TC-D4** | `ControllerMonitor.calculate_latency_ms()` (Path-Scoped RTT) | 1. Probe có đủ số đo RTT cho mọi hop trong `path_links`.<br>2. Probe bị thiếu 1 hop trong `path_links`. | 1. Trả về tổng RTT thực nghiệm của các hop.<br>2. Ghi `logger.warning` chỉ rõ hop bị thiếu (`missing_hops`) và trả về tổng độ trễ danh định tĩnh từ `_LINK_DELAY_MAP`. |

---

## PHẦN 2: Kế Hoạch Hướng Dẫn Test Từng Cái Một (Step-by-Step)

Bạn nên thực hiện theo đúng **3 giai đoạn** từ cô lập đến thực tế dưới đây:

### Giai Đoạn 1: Kiểm Thử Đơn Vị & Hợp Đồng Mock HTTP (Chạy không cần bật Ryu/Mininet)

Ở giai đoạn này, dùng `unittest.mock.patch` để giả lập `requests.Session.get/post` của Ryu REST API nhằm ép hệ thống vào cả 20 trường hợp trên (đặc biệt là các lỗi HTTP 500, Timeout, Counter Reset mà mạng thật khó tái hiện theo ý muốn).

#### Bước 1.1: Chạy bộ test `test_flow_manager.py` hiện có
```bash
/home/pbl4/PBL4/.venv/bin/python -m unittest -v tests/test_flow_manager.py
```
* **Những gì đã được kiểm chứng trong file này:**
  * `test_01`: Từ chối `match_fields=None` (**TC-B6**).
  * `test_02`: Kiểm tra JSON payload có `hard_timeout=0`, `idle_timeout=0`, `cookie=100` (**TC-B3**).
  * `test_02b`: Kiểm tra `reroute_symmetric_path` đảo ngược 5-tuple `src <-> dst` (**TC-B1, TC-B2**).
  * `test_03`: Kiểm tra `delete_reroute_path` gửi `cookie=100` và `cookie_mask=0xFFFFFFFFFFFFFFFF` (**TC-C1**).
  * `test_04` & `test_04b`: Kiểm tra `clear_all_reroute_flows` khi truyền danh sách switch và khi Ryu offline trả về `False` (**TC-A3, TC-C2**).
  * `test_07` & `test_08`: Kiểm tra DPID không hợp lệ và `target_port <= 0` (**TC-B6**).
  * `test_09`: Kiểm tra `set_meter_qos` (**TC-B4**).

#### Bước 1.2: Bổ sung/Chạy kịch bản kiểm thử toàn diện cho `Monitor` & `FlowManager`Khi Ryu Offline và Edge Cases
Để kiểm tra nốt các trường hợp còn thiếu (**TC-A1, TC-A2, TC-A5, TC-A6, TC-A7, TC-B5, TC-C3, TC-D1 $\rightarrow$ TC-D4**), bạn có thể chạy lệnh kiểm thử nhanh từng nhóm hoặc tạo file test chuyên biệt `tests/test_step2_ryu_rest_contract.py` với cấu trúc kiểm tra từng mục như sau:

1. **Test Nhóm A (Ryu Offline Thực Tế - Không cần Mock):**
   Đảm bảo không có tiến trình `ryu-manager` nào đang chạy trên cổng `8080`, sau đó chạy trực tiếp lệnh Python sau để kiểm chứng phản ứng thật của `monitor.py` và `flow_manager.py` trước lỗi `ConnectionRefusedError`:
   ```bash
   /home/pbl4/PBL4/.venv/bin/python -c '
   from controller.flow_manager import FlowManager
   from controller.monitor import ControllerMonitor

   fm = FlowManager("http://127.0.0.1:18080") # Cổng không có Ryu
   mon = ControllerMonitor("http://127.0.0.1:18080")

   # 1. Test FlowManager khi Ryu tắt
   assert fm.reroute_path("s12", 4, {"ipv4_dst": "10.0.4.1"}) is False, "Lỗi: reroute_path phải trả về False"
   assert fm.delete_reroute_path("s12") is False, "Lỗi: delete_reroute_path phải trả về False"
   assert fm.clear_all_reroute_flows() is False, "Lỗi: clear_all_reroute_flows phải trả về False khi Ryu tắt"

   # 2. Test Monitor khi Ryu tắt
   assert mon.get_switches() == [], "Lỗi: get_switches phải trả về []"
   tele = mon.get_network_telemetry()
   assert tele["is_connected"] is False and tele["active_switches"] == 0, "Lỗi: telemetry phải báo disconnected"
   assert tele["port_bandwidth_map"] == {} and tele["top_heavy_flows"] == [], "Lỗi: phải xóa sạch map khi offline"
   topo = mon.get_raw_topology(force_refresh=True)
   assert topo["is_live_connected"] is False and topo["switches"] == [], "Lỗi: không được sinh topo giả"
   print("✅ PASS TUYỆT ĐỐI: Kịch bản Ryu Controller ĐANG TẮT!")
   '
   ```

2. **Test Nhóm B (Nắn luồng đối xứng 2 chiều & Đảo 5-tuple):**
   Kiểm tra mọi tổ hợp `invert_match_fields` và payload hai chiều:
   ```bash
   /home/pbl4/PBL4/.venv/bin/python -c '
   from unittest.mock import patch, MagicMock
   from controller.flow_manager import FlowManager, invert_match_fields

   # 1. Kiểm tra đảo 5-tuple
   m = {"eth_type": 2048, "ip_proto": 6, "ipv4_src": "10.0.1.1", "ipv4_dst": "10.0.2.2", "tcp_src": 12345, "tcp_dst": 5001}
   rev = invert_match_fields(m)
   assert rev["ipv4_src"] == "10.0.2.2" and rev["ipv4_dst"] == "10.0.1.1"
   assert rev["tcp_src"] == 5001 and rev["tcp_dst"] == 12345

   # 2. Kiểm tra gửi đủ JSON payload cả 2 chiều Forward + Reverse
   fm = FlowManager("http://127.0.0.1:8080")
   with patch.object(fm.session, "post") as mock_post:
       mock_post.return_value = MagicMock(status_code=200)
       ok = fm.reroute_symmetric_path(
           forward_rules=[{"dpid": "s12", "target_port": 4}, {"dpid": "s17", "target_port": 2}],
           reverse_rules=[{"dpid": "s7", "target_port": 6}, {"dpid": "s17", "target_port": 1}],
           match_fields=m
       )
       assert ok is True and mock_post.call_count == 4
       p_fwd = mock_post.call_args_list[0].kwargs["json"]
       p_rev = mock_post.call_args_list[2].kwargs["json"]
       assert p_fwd["dpid"] == 12 and p_fwd["match"]["ipv4_src"] == "10.0.1.1"
       assert p_rev["dpid"] == 7 and p_rev["match"]["ipv4_src"] == "10.0.2.2"
   print("✅ PASS TUYỆT ĐỐI: Kịch bản Bidirectional Symmetric Steering!")
   '
   ```

3. **Test Nhóm C (Dọn dẹp Flow & Bảo vệ Cookie Mask):**
   ```bash
   /home/pbl4/PBL4/.venv/bin/python -c '
   from unittest.mock import patch, MagicMock
   from controller.flow_manager import FlowManager, REROUTE_COOKIE, EXACT_COOKIE_MASK

   fm = FlowManager("http://127.0.0.1:8080")
   with patch.object(fm.session, "get") as mock_get, patch.object(fm.session, "post") as mock_post:
       mock_get.return_value = MagicMock(status_code=200, json=lambda: [12, 16, 17, 7, 8])
       mock_post.return_value = MagicMock(status_code=200)

       ok = fm.clear_all_reroute_flows()
       assert ok is True and mock_post.call_count == 5
       for call in mock_post.call_args_list:
           url = call.args[0]
           payload = call.kwargs["json"]
           assert url.endswith("/stats/flowentry/delete")
           assert payload["cookie"] == REROUTE_COOKIE == 100
           assert payload["cookie_mask"] == EXACT_COOKIE_MASK == 0xFFFFFFFFFFFFFFFF
   print("✅ PASS TUYỆT ĐỐI: Kịch bản Restore & Cookie Mask!")
   '
   ```

4. **Test Nhóm D (Độ chính xác tính toán Delta Telemetry, Counter Reset & Fail-Fast Capacity):**
   ```bash
   /home/pbl4/PBL4/.venv/bin/python -c '
   import time
   from unittest.mock import patch
   from controller.monitor import ControllerMonitor

   mon = ControllerMonitor("http://127.0.0.1:8080")
   # 1. Kiểm tra Fail-Fast khi tra cứu port không tồn tại trong SSOT
   try:
       mon.get_port_capacity("s12", 999)
       assert False, "Phải ném KeyError khi port không tồn tại!"
   except KeyError:
       pass

   # 2. Kiểm tra tính toán Delta Bandwidth & lọc cổng LOCAL
   with patch.object(mon, "get_switches", return_value=["12"]), \
        patch.object(mon, "get_top_heavy_flows", return_value=[]):
       # Chu kỳ 1: Khởi tạo mốc 0
       with patch.object(mon, "get_port_stats", return_value=[
           {"port_no": "LOCAL", "rx_bytes": 99999999, "tx_bytes": 99999999},
           {"port_no": 4, "rx_bytes": 1000000, "tx_bytes": 1000000, "rx_packets": 100, "tx_packets": 100, "rx_dropped": 0, "tx_dropped": 0}
       ]):
           t1 = mon.get_network_telemetry()
           assert t1["max_bandwidth_mbps"] == 0.0
           assert "12_LOCAL" not in t1["port_bandwidth_map"]

       # Lùi mốc thời gian 1.0s và tăng thêm 2,500,000 bytes (= 20.0 Mbps)
       mon.prev_port_map["12_4"] = (1000000, 1000000, time.time() - 1.0, 100, 100, 0, 0)
       with patch.object(mon, "get_port_stats", return_value=[
           {"port_no": 4, "rx_bytes": 1000000, "tx_bytes": 3500000, "rx_packets": 100, "tx_packets": 2000, "rx_dropped": 0, "tx_dropped": 0}
       ]):
           t2 = mon.get_network_telemetry()
           assert 19.0 <= t2["port_bandwidth_map"]["s12_4"] <= 21.0, f"Sai lệch Mbps: {t2}"
   print("✅ PASS TUYỆT ĐỐI: Kịch bản Telemetry Delta, LOCAL Filter & Fail-Fast Capacity!")
   '
   ```

---

### Giai Đoạn 2: Đóng Gói Thành File Unit Test Tự Động Hóa Vĩnh Viễn
Nếu bạn muốn lưu toàn bộ 20 Test Cases trên thành một file test chuẩn trong thư mục `tests/` (ví dụ `tests/test_ryu_rest_contract.py`) để mỗi lần chạy `unittest discover` hệ thống đều tự động kiểm tra lại toàn bộ hợp đồng REST của Bước 2, hãy cho tôi biết để tôi viết file test đó cho bạn.