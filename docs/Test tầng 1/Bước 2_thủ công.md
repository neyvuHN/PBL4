Để tự tay kiểm thử **Nhóm A: Kịch bản Ryu Controller Offline / Lỗi Kết Nối (TC-A1 $\rightarrow$ TC-A7)** tại [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py) và [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py), bạn chỉ cần mở một cửa sổ Terminal tại thư mục gốc `/home/pbl4/PBL4` và chạy từng lệnh dưới đây.

> **Mẹo hay:** Ta trỏ URL vào cổng `http://127.0.0.1:18080` (một cổng chắc chắn không có dịch vụ nào lắng nghe) để **tạo ra lỗi `ConnectionRefusedError` thật 100% từ hệ điều hành** (ngay cả khi bạn đang bật Ryu ở cổng `8080`, bài test vẫn mô phỏng chính xác trạng thái Ryu bị sập).

---

### 1. Test TC-A1: `FlowManager.reroute_path()` khi Ryu đang tắt
* **Mục đích:** Kiểm tra xem khi không kết nối được tới Ryu, hàm có bắt đúng `ConnectionError`, in ra log `[ERROR]`, cập nhật `last_status` và trả về `False` hay không.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:18080")
kq = fm.reroute_path(dpid="s12", target_port=4, match_fields={"ipv4_dst": "10.0.4.1"})

print("1. Kết quả trả về:", kq)
print("2. Trạng thái lưu lại (last_status):", fm.last_status)
assert kq is False and fm.last_status["success"] is False
print("=> KẾT LUẬN TC-A1: ĐẠT (PASS)!")
'
```
* **Dấu hiệu ĐẠT bạn sẽ thấy trên màn hình:**
  * Xuất hiện dòng log: `[FlowManager] [ERROR] Không thể kết nối tới Ryu Controller tại http://127.0.0.1:18080 (ConnectionError: ...). Thao tác REROUTE dpid=12 -> port 4 THẤT BẠI.`
  * `Kết quả trả về: False` và `=> KẾT LUẬN TC-A1: ĐẠT (PASS)!`.

---

### 2. Test TC-A2: `FlowManager.reroute_path()` khi Ryu bị lỗi nội bộ (`HTTP 500` hoặc `HTTP 404`)
* **Mục đích:** Kiểm tra trường hợp Ryu vẫn mở cổng nhưng trả về mã lỗi HTTP $\neq 200$ (ví dụ switch chưa đăng ký hoặc lỗi cú pháp OpenFlow).
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:8080")
with patch.object(fm.session, "post") as mock_post:
    mock_post.return_value = MagicMock(status_code=500, text="Internal OpenFlow Datapath Error")
    kq = fm.reroute_path(dpid="s12", target_port=4, match_fields={"ipv4_dst": "10.0.4.1"})

print("1. Kết quả trả về:", kq)
print("2. Trạng thái lưu lại (last_status):", fm.last_status)
assert kq is False and fm.last_status.get("http_status") == 500
print("=> KẾT LUẬN TC-A2: ĐẠT (PASS)!")
'
```
* **Dấu hiệu ĐẠT bạn sẽ thấy trên màn hình:**
  * Log in rõ: `[FlowManager] [ERROR] Ryu Controller trả về HTTP 500: Internal OpenFlow Datapath Error khi cấu hình dpid=12 -> port 4`
  * `last_status` ghi nhận `'http_status': 500`.

---

### 3. Test TC-A3: `FlowManager.clear_all_reroute_flows()` khi Ryu đang tắt (Chống báo `True` giả mạo ở cả 2 cách gọi)
* **Mục đích:** Đây là bài test cực kỳ quan trọng theo **Principle IX.2**. Kiểm tra cả 2 trường hợp khi Ryu tắt:
  1. Gọi `clear_all_reroute_flows()` không truyền tham số (`dpids=None` -> tự gọi `get_all_switches()` trả về `[]`).
  2. Gọi `clear_all_reroute_flows(dpids=[])` (khi module phía trên truyền danh sách switch rỗng lấy từ `monitor.get_switches()` sang).
  Cả 2 trường hợp **bắt buộc phải trả về `False`**, tuyệt đối không được rơi vào vòng lặp rỗng `for dp in []: return True` để báo xóa thành công giả mạo!
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:18080")
kq_none = fm.clear_all_reroute_flows()
print("1. Kết quả khi dpids=None:", kq_none, "| Lỗi:", fm.last_status.get("error"))

kq_empty = fm.clear_all_reroute_flows(dpids=[])
print("2. Kết quả khi dpids=[]  :", kq_empty, "| Lỗi:", fm.last_status.get("error"))

assert kq_none is False and kq_empty is False, "VI PHẠM: Ryu đang tắt hoặc dpids rỗng mà clear_all_reroute_flows lại trả về True!"
print("=> KẾT LUẬN TC-A3: ĐẠT (PASS)!")
'
```
* **Dấu hiệu ĐẠT bạn sẽ thấy trên màn hình:**
  * Log in rõ 2 dòng `[ERROR]` cho cả `dpids=None` lẫn `dpids=[]`.
  * Cả `kq_none` và `kq_empty` đều là `False`.

---

### 4. Test TC-A4: `delete_reroute_path()` và `set_meter_qos()` khi Ryu đang tắt
* **Mục đích:** Đảm bảo cả lệnh gỡ flow bẻ tuyến lẫn lệnh cài đặt băng thông Meter QoS đều fail-safe về `False` khi mất kết nối.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:18080")
kq_del = fm.delete_reroute_path(dpid="s12")
kq_qos = fm.set_meter_qos(dpid="s12", meter_id=1, rate_limit_mbps=15.0)

print("1. Kết quả delete_reroute_path:", kq_del)
print("2. Kết quả set_meter_qos:", kq_qos)
assert kq_del is False and kq_qos is False
print("=> KẾT LUẬN TC-A4: ĐẠT (PASS)!")
'
```

---

### 5. Test TC-A5: `ControllerMonitor.get_switches()` khi Ryu đang tắt (Chống bịa 17 switch từ metadata & Chống trả về Zombie Cache 5s)
* **Mục đích:** Kiểm tra 2 kịch bản khắc nghiệt của `get_switches()`:
  1. Ryu tắt ngay từ đầu: Trả về mảng rỗng `[]` (không được lấy danh sách 17 switch từ `topology_metadata.json` đắp vào).
  2. **Chống Zombie Cache 5s:** Giả sử chỉ 1 giây trước (`now - last_switches_fetch < 5.0`), `cached_switches` đang lưu `["12", "16"]`, rồi Ryu đột ngột sập (`is_connected = False` hoặc gọi `force_refresh=True`). Hàm `get_switches()` **không được trả về `["12", "16"]` cũ trong cache** mà phải trả về `[]` và xóa sạch `cached_switches`!
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
import time
from controller.monitor import ControllerMonitor

mon = ControllerMonitor("http://127.0.0.1:18080")
# TH1: Ryu tắt từ đầu
sw1 = mon.get_switches()
print("1. Khi Ryu tắt từ đầu:", sw1)
assert sw1 == [], f"VI PHẠM: Ryu tắt mà lại trả về switch giả: {sw1}"

# TH2: Giả lập vừa mới kết nối thành công 1 giây trước (is_connected=True, có cached_switches), sau đó Ryu đột ngột sập!
mon.cached_switches = ["12", "16"]
mon.last_switches_fetch = time.time()
mon.is_connected = True  # Đang ở trạng thái True trước khi phát hiện Ryu sập!
sw2 = mon.get_switches()
print("2. Khi đang is_connected=True và có cache < 5s nhưng Ryu đột ngột sập:", sw2, "| is_connected:", mon.is_connected, "| cached_switches:", mon.cached_switches)
assert sw2 == [] and mon.is_connected is False and mon.cached_switches == [], f"VI PHẠM: Ryu đã sập mà vẫn trả về cache cũ: {sw2}"

print("=> KẾT LUẬN TC-A5: ĐẠT (PASS)!")
'
```

---

### 6. Test TC-A6: `ControllerMonitor.get_network_telemetry()` & Zombie State Cleanup
* **Mục đích:** Kiểm tra 2 kịch bản liên tiếp:
  1. Ryu tắt ngay từ đầu: Không bị crash `ThreadPoolExecutor(max_workers=0)` (do `len(switches) == 0`).
  2. **Zombie State Cleanup (Principle IX.4):** Giả sử trước đó mạng đang chạy và trong bộ nhớ của `monitor` đang lưu `active_dpids = ['12', '16']` và `port_bandwidth_map = {'s12_4': 45.0}`. Đột nhiên Ryu bị sập! Khi gọi `get_network_telemetry()`, toàn bộ dữ liệu cũ trong map phải được `.clear()` sạch sẽ về `{}` và `0.0 Mbps`, không được giữ lại con số `45.0 Mbps` bóng ma của chu kỳ trước.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from controller.monitor import ControllerMonitor

mon = ControllerMonitor("http://127.0.0.1:18080")
# Giả lập trạng thái chu kỳ trước đang có tải cao (Zombie state) mà KHÔNG cần ép last_full_scan = 0.0
import time
mon.is_connected = True
mon.active_dpids = ["12", "16"]
mon.cached_switches = ["12", "16"]
mon.last_switches_fetch = time.time()
mon.last_full_scan = time.time()
mon.port_bandwidth_map = {"s12_4": 45.0, "12_4": 45.0}
mon.port_utilization_map = {"s12_4": 90.0}
mon.port_loss_map = {"s12_4": 5.2}
mon.prev_port_map = {"12_4": (1000, 1000, 100.0, 10, 10, 0, 0)}
mon.prev_loss_port_map = {"12_4": (10, 1)}
mon.prev_flow_map = {"flow_1": (5000, 50, 100.0)}

# Gọi thu thập telemetry khi Ryu đã sập
tele = mon.get_network_telemetry()

print("Telemetry trả về khi Ryu sập:", tele)
assert tele["is_connected"] is False
assert tele["active_switches"] == 0
assert tele["max_bandwidth_mbps"] == 0.0
assert tele["port_bandwidth_map"] == {} and mon.port_bandwidth_map == {}
assert tele["port_utilization_map"] == {} and mon.port_utilization_map == {}
assert tele["port_loss_map"] == {} and mon.port_loss_map == {}
assert mon.active_dpids == [] and mon.cached_switches == []
assert mon.prev_port_map == {} and mon.prev_loss_port_map == {} and mon.prev_flow_map == {}
print("=> KẾT LUẬN TC-A6: ĐẠT (PASS) - Đã dọn sạch 100% Zombie State (bao gồm cả prev_port_map & prev_flow_map)!")
'
```

---

### 7. Test TC-A7: `ControllerMonitor.get_raw_topology()` (Không có cache vs. Có cache bị Stale)
* **Mục đích:** Kiểm tra cơ chế khám phá đồ thị mạng của `monitor.py` khi Ryu tắt:
  1. Nếu chưa từng kết nối: Trả về đồ thị rỗng (`switches: []`, `is_live_connected: False`, `is_stale: False`).
  2. Nếu trước đó đã khám phá được đồ thị rồi Ryu mới mất kết nối: Trả về đồ thị cache nhưng **bắt buộc phải đánh dấu `is_live_connected: False` và `is_stale: True`** (kể cả khi không truyền `force_refresh=True` mà còn trong TTL 2 giây sau khi `is_connected` chuyển sang `False`).
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
import time
from controller.monitor import ControllerMonitor

mon = ControllerMonitor("http://127.0.0.1:18080")

# TH1: Ryu tắt ngay từ đầu (chưa có cache)
topo1 = mon.get_raw_topology()
print("1. Khi chưa có cache:", {k: topo1[k] for k in ("is_live_connected", "is_stale", "raw_switches_count")})
assert topo1["is_live_connected"] is False and topo1["is_stale"] is False and topo1["switches"] == []

# TH2: Giả lập đang kết nối bình thường (is_connected=True, đã có cache < 2s), sau đó Ryu đột ngột bị tắt (KHÔNG gán mớm is_connected=False và KHÔNG truyền force_refresh=True)
mon.cached_topology = {"switches": [{"name": "s12"}], "links": [], "hosts": [], "raw_switches_count": 1, "raw_links_count": 0, "raw_hosts_count": 0, "is_live_connected": True, "is_stale": False}
mon.last_topology_fetch = time.time()
mon.is_connected = True  # Đang True trước khi gọi hàm!
topo2 = mon.get_raw_topology()
print("2. Khi đang is_connected=True nhưng Ryu đột ngột sập:", {k: topo2[k] for k in ("is_live_connected", "is_stale", "raw_switches_count")})
assert topo2["is_live_connected"] is False and topo2["is_stale"] is True and mon.is_connected is False
assert mon.cached_topology["is_live_connected"] is False and mon.cached_topology["is_stale"] is True

print("=> KẾT LUẬN TC-A7: ĐẠT (PASS)!")
'
```

---

Bạn hãy chạy thử lần lượt 7 lệnh trên trong Terminal của mình. Khi bạn xác nhận Nhóm A đã `PASS` hết hoặc có bất kỳ thắc mắc nào về kết quả in ra, hãy báo tôi để chúng ta chuyển sang **Nhóm B (Test Nắn Luồng 2 Chiều Đối Xứng)**!



---
---

Dưới đây là hướng dẫn chi tiết từng bước để bạn tự tay kiểm thử **Nhóm B: Kịch bản Nắn Luồng 2 Chiều Đối Xứng (TC-B1 $\rightarrow$ TC-B6)** theo đúng tài liệu [Bước 2_Kiểm thử tầng 1.md](file:///home/pbl4/PBL4/docs/Test%20tầng%201/Bước%202_Kiểm%20thử%20tầng%201.md#L36-L47), kèm giải thích cặn kẽ từng dòng lệnh trong Terminal.

---

### 1. Test TC-B1: `invert_match_fields()` (Đảo ngược 5-tuple cho chiều về)
* **Mục đích:** Kiểm tra hàm [invert_match_fields()](file:///home/pbl4/PBL4/controller/flow_manager.py#L26-L69) có đảo ngược chính xác `src <-> dst` cho cả 4 trường hợp: (1) Đủ 5-tuple TCP, (2) Đủ 5-tuple UDP, (3) Chỉ có 1 chiều (`ipv4_dst`, `tcp_dst`), và (4) Rỗng `{}` hoặc `None`.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from controller.flow_manager import invert_match_fields

# TH1: Đủ 5-tuple TCP
m_tcp = {"eth_type": 2048, "ip_proto": 6, "ipv4_src": "10.0.1.2", "ipv4_dst": "10.0.4.1", "tcp_src": 45678, "tcp_dst": 5001}
rev_tcp = invert_match_fields(m_tcp)
print("1. Đảo 5-tuple TCP:", rev_tcp)
assert rev_tcp["ipv4_src"] == "10.0.4.1" and rev_tcp["ipv4_dst"] == "10.0.1.2"
assert rev_tcp["tcp_src"] == 5001 and rev_tcp["tcp_dst"] == 45678

# TH2: Đủ 5-tuple UDP
m_udp = {"eth_type": 2048, "ip_proto": 17, "ipv4_src": "10.0.1.2", "ipv4_dst": "10.0.4.1", "udp_src": 55000, "udp_dst": 5002}
rev_udp = invert_match_fields(m_udp)
print("2. Đảo 5-tuple UDP:", rev_udp)
assert rev_udp["udp_src"] == 5002 and rev_udp["udp_dst"] == 55000

# TH3: Chỉ có 1 chiều đích (ipv4_dst, tcp_dst) -> Phải chuyển thành nguồn (ipv4_src, tcp_src) và xóa key cũ
m_one = {"eth_type": 2048, "ipv4_dst": "10.0.4.1", "tcp_dst": 80}
rev_one = invert_match_fields(m_one)
print("3. Đảo match 1 chiều:", rev_one)
assert rev_one == {"eth_type": 2048, "ipv4_src": "10.0.4.1", "tcp_src": 80}
assert "ipv4_dst" not in rev_one and "tcp_dst" not in rev_one

# TH4: Rỗng {} và None
assert invert_match_fields({}) == {} and invert_match_fields(None) is None
print("4. Đảo {} và None: OK")
print("=> KẾT LUẬN TC-B1: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * **TH1 & TH2:** Gói tin chiều đi từ `10.0.1.2:45678 -> 10.0.4.1:5001`. Khi gói tin phản hồi (ACK / Return Traffic) quay về từ Server, IP nguồn của nó sẽ là `10.0.4.1`, port nguồn là `5001`. Hàm `invert_match_fields()` hoán đổi vị trí `ipv4_src <-> ipv4_dst` và `tcp_src <-> tcp_dst` (hoặc `udp_src <-> udp_dst`) trong khi vẫn giữ nguyên `eth_type: 2048` (IPv4) và `ip_proto`.
  * **TH3 (`m_one`):** Nếu chiều đi chỉ bắt theo đích (`"ipv4_dst": "10.0.4.1", "tcp_dst": 80`), thì chiều về gói tin xuất phát từ chính máy đó nên phải đổi thành `"ipv4_src": "10.0.4.1", "tcp_src": 80` và dùng `del` xóa sạch khóa `"ipv4_dst"`, `"tcp_dst"` cũ ([flow_manager.py#L42-L58](file:///home/pbl4/PBL4/controller/flow_manager.py#L42-L58)).

---

### 2. Test TC-B2: `FlowManager.reroute_symmetric_path()` (Đẩy đồng thời $M$ luật Forward + $K$ luật Reverse)
* **Mục đích:** Kiểm tra khi truyền `forward_rules` ($M=2$ switch) và `reverse_rules` ($K=2$ switch) vào [reroute_symmetric_path()](file:///home/pbl4/PBL4/controller/flow_manager.py#L182-L263), hàm có tự động gửi đủ $M + K = 4$ lệnh POST tới `/stats/flowentry/add` với đúng `match` xuôi cho 2 lệnh đầu và `match` ngược cho 2 lệnh sau không.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:8080")
fwd = [{"dpid": "s12", "target_port": 4}, {"dpid": "s17", "target_port": 2}]
rev = [{"dpid": "s7", "target_port": 6}, {"dpid": "s17", "target_port": 1}]
match = {"eth_type": 2048, "ip_proto": 6, "ipv4_src": "10.0.1.2", "ipv4_dst": "10.0.4.1", "tcp_dst": 5001}

with patch.object(fm.session, "post") as mock_post:
    mock_post.return_value = MagicMock(status_code=200)
    ok = fm.reroute_symmetric_path(forward_rules=fwd, reverse_rules=rev, match_fields=match)

    print("1. Kết quả trả về:", ok, "| Tổng số lệnh POST đã gửi:", mock_post.call_count)
    assert ok is True and mock_post.call_count == 4

    # Lấy JSON payload của 2 lệnh Forward đầu và 2 lệnh Reverse sau
    p_fwd_1 = mock_post.call_args_list[0].kwargs["json"]
    p_fwd_2 = mock_post.call_args_list[1].kwargs["json"]
    p_rev_1 = mock_post.call_args_list[2].kwargs["json"]
    p_rev_2 = mock_post.call_args_list[3].kwargs["json"]

    print("2. Payload Forward (s12):", p_fwd_1["dpid"], "-> port", p_fwd_1["actions"][0]["port"], "| match:", p_fwd_1["match"])
    print("3. Payload Reverse (s7) :", p_rev_1["dpid"], "-> port", p_rev_1["actions"][0]["port"], "| match:", p_rev_1["match"])

    assert p_fwd_1["dpid"] == 12 and p_fwd_1["match"]["ipv4_src"] == "10.0.1.2" and p_fwd_1["match"]["tcp_dst"] == 5001
    assert p_fwd_2["dpid"] == 17 and p_fwd_2["actions"][0]["port"] == 2
    assert p_rev_1["dpid"] == 7  and p_rev_1["match"]["ipv4_src"] == "10.0.4.1" and p_rev_1["match"]["tcp_src"] == 5001
    assert p_rev_2["dpid"] == 17 and p_rev_2["actions"][0]["port"] == 1

print("=> KẾT LUẬN TC-B2: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * `mock_post.call_args_list` là danh sách lưu lại toàn bộ 4 lần `FlowManager` gọi `self.session.post(url, json=payload)` sang Ryu.
  * Phần tử `[0]` và `[1]` là 2 switch chiều đi (`s12 -> port 4`, `s17 -> port 2`): ta kiểm tra `p_fwd_1["match"]` giữ nguyên `ipv4_src = 10.0.1.2`, `tcp_dst = 5001`.
  * Phần tử `[2]` và `[3]` là 2 switch chiều về (`s7 -> port 6`, `s17 -> port 1`): ta kiểm tra `p_rev_1["match"]` đã tự động đảo thành `ipv4_src = 10.0.4.1` và `tcp_src = 5001`.

---

### 3. Test TC-B3: Kiểm tra chi tiết Hợp đồng JSON Payload OpenFlow 1.3 (`reroute_path`)
* **Mục đích:** Soi từng trường trong JSON payload gửi tới `/stats/flowentry/add` của Ryu xem có tuân thủ đúng chuẩn OpenFlow 1.3 và quy định chống Flapping (`hard_timeout=0`, `idle_timeout=0`, `cookie=100`, `dpid` kiểu `int`) hay không.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager, REROUTE_COOKIE

fm = FlowManager("http://127.0.0.1:8080")
with patch.object(fm.session, "post") as mock_post:
    mock_post.return_value = MagicMock(status_code=200)
    ok = fm.reroute_path(dpid="000000000000000c", target_port=4, match_fields={"ipv4_dst": "10.0.4.1"})

    url_called = mock_post.call_args.args[0]
    payload = mock_post.call_args.kwargs["json"]
    print("URL gọi tới:", url_called)
    print("JSON Payload gửi đi:", payload)

    assert url_called == "http://127.0.0.1:8080/stats/flowentry/add"
    assert isinstance(payload["dpid"], int) and payload["dpid"] == 12
    assert payload["cookie"] == REROUTE_COOKIE == 100
    assert payload["cookie_mask"] == 0
    assert payload["hard_timeout"] == 0 and payload["idle_timeout"] == 0
    assert payload["priority"] == 200
    assert payload["actions"] == [{"type": "OUTPUT", "port": 4}]

print("=> KẾT LUẬN TC-B3: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * Ta cố tình truyền `dpid="000000000000000c"` (chuỗi 16 ký tự hex). Nếu gửi chuỗi này nguyên xi sang Ryu `ofctl_rest`, Ryu sẽ báo lỗi vì Ryu yêu cầu `dpid` trong JSON phải là số nguyên hệ 10 (`12`). Dòng `assert isinstance(payload["dpid"], int) and payload["dpid"] == 12` chứng minh hàm `_parse_dpid_int` đã chuyển đổi chuẩn xác.
  * `hard_timeout == 0` và `idle_timeout == 0`: Đảm bảo luật bẻ tuyến tồn tại bền vững cho đến khi AI chủ động gỡ bỏ, không tự hết hạn giữa chừng gây dao động đường truyền (Route Flapping).

---

### 4. Test TC-B4: `FlowManager.reroute_path()` đính kèm `meter_id` (QoS Rate Limiting)
* **Mục đích:** Kiểm tra xem khi truyền thêm tham số `meter_id=1`, JSON payload có tự động sinh ra trường `"instructions"` chứa cả `APPLY_ACTIONS` và chỉ thị `{"type": "METER", "meter_id": 1}` theo đặc tả OpenFlow 1.3 hay không.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:8080")
with patch.object(fm.session, "post") as mock_post:
    mock_post.return_value = MagicMock(status_code=200)
    ok = fm.reroute_path(dpid="s12", target_port=4, match_fields={"ipv4_dst": "10.0.4.1"}, meter_id=1)

    payload = mock_post.call_args.kwargs["json"]
    print("Instructions sinh ra khi có meter_id=1:", payload.get("instructions"))

    assert ok is True
    assert "instructions" in payload
    assert {"type": "METER", "meter_id": 1} in payload["instructions"]
    assert {"type": "APPLY_ACTIONS", "actions": [{"type": "OUTPUT", "port": 4}]} in payload["instructions"]

print("=> KẾT LUẬN TC-B4: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * Trong OpenFlow 1.3 ([flow_manager.py#L154-L158](file:///home/pbl4/PBL4/controller/flow_manager.py#L154-L158)), để áp dụng bộ giới hạn băng thông (Meter Table) lên một luồng đang bẻ tuyến, gói JSON gửi tới Ryu phải có danh sách `"instructions"` gồm 2 phần tử: thực thi đẩy ra cổng (`APPLY_ACTIONS`) và đi qua bộ đo (`METER` với `meter_id: 1`).

---

### 5. Test TC-B5: `FlowManager.reroute_symmetric_path()` khi bị lỗi 1 chiều (Partial Failure & Atomic Rollback)
* **Mục đích:** Giả sử chiều đi (Forward `s12`) và chặng đầu chiều về (Reverse `s7`) cài đặt thành công (`HTTP 200`), nhưng đến chặng cuối chiều về (`s8`) bị lỗi (`HTTP 500`). Hàm không chỉ phải trả về `False`, mà còn **bắt buộc phải tự động gọi `/stats/flowentry/delete` để gỡ bỏ (Rollback) 2 luật vừa cài trên `s12` và `s7`**, đảm bảo không để lại luật mồ côi một chiều trên switch gây **Asymmetric Routing**!
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:8080")
fwd = [{"dpid": "s12", "target_port": 4}]
rev = [{"dpid": "s7", "target_port": 6}, {"dpid": "s8", "target_port": 6}]

with patch.object(fm.session, "post") as mock_post:
    # Giả lập:
    # 1. ADD Forward s12 -> 200 OK
    # 2. ADD Reverse s7  -> 200 OK
    # 3. ADD Reverse s8  -> 500 ERROR (Kích hoạt Atomic Rollback!)
    # 4. DELETE Rollback s12 -> 200 OK
    # 5. DELETE Rollback s7  -> 200 OK
    mock_post.side_effect = [
        MagicMock(status_code=200),
        MagicMock(status_code=200),
        MagicMock(status_code=500, text="Switch s8 Flow Table Full"),
        MagicMock(status_code=200),
        MagicMock(status_code=200),
    ]
    ok = fm.reroute_symmetric_path(forward_rules=fwd, reverse_rules=rev, match_fields={"ipv4_dst": "10.0.4.1"})

    print("1. Kết quả trả về khi 1 switch chiều về bị lỗi:", ok)
    print("2. Trạng thái last_status:", fm.last_status)
    delete_calls = [c for c in mock_post.call_args_list if "/stats/flowentry/delete" in c.args[0]]
    print("3. Số lệnh DELETE Rollback đã tự động gửi:", len(delete_calls))
    assert ok is False and fm.last_status["success"] is False
    assert len(delete_calls) == 2 and fm.last_status["rolled_back_count"] == 2

print("=> KẾT LUẬN TC-B5: ĐẠT (PASS) - Đã Rollback sạch 100% luật cài dở dang!")
'
```
* **Giải thích code trong Terminal:**
  * `mock_post.side_effect = [...]`: 3 lệnh đầu là `/stats/flowentry/add` (trong đó lệnh thứ 3 ở `s8` thất bại với `500`), ngay lập tức kích hoạt 2 lệnh `/stats/flowentry/delete` tiếp theo để thu hồi 2 luật đã cài trên `s12` và `s7`.
  * Tại [flow_manager.py#L212-L276](file:///home/pbl4/PBL4/controller/flow_manager.py#L212-L276), danh sách `installed_rules` ghi lại từng cặp `(dpid, match)` đã cài thành công; hễ `all_ok == False` là thực thi Atomic Rollback ngay lập tức.

---

### 6. Test TC-B6: `FlowManager.reroute_path()` chặn sớm đầu vào sai (Fail-Fast Input Validation)
* **Mục đích:** Kiểm tra 3 trường hợp truyền tham số sai: (1) `match_fields=None` (cấm tự tạo match rỗng ngầm theo **Principle VIII.2**), (2) `target_port <= 0`, (3) `dpid="s99"` hoặc `dpid=99` (switch có định dạng số hợp lệ nhưng không tồn tại trong `topology_metadata.json`). Cả 3 phải bị từ chối ngay tại Python và **không được phát sinh bất kỳ lệnh HTTP POST nào** sang Ryu (`mock_post.call_count == 0`).
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:8080")
with patch.object(fm.session, "post") as mock_post:
    # 1. match_fields = None
    kq1 = fm.reroute_path(dpid="s12", target_port=4, match_fields=None)
    print("1. Khi match_fields=None ->", kq1, "| Lỗi:", fm.last_status.get("error"))

    # 2. target_port <= 0
    kq2 = fm.reroute_path(dpid="s12", target_port=0, match_fields={"ipv4_dst": "10.0.4.1"})
    print("2. Khi target_port=0     ->", kq2, "| Lỗi:", fm.last_status.get("error"))

    # 3. dpid="s99" hoặc 99 (không tồn tại trong topology_metadata.json)
    kq3 = fm.reroute_path(dpid="s99", target_port=4, match_fields={"ipv4_dst": "10.0.4.1"})
    kq4 = fm.reroute_path(dpid=99, target_port=4, match_fields={"ipv4_dst": "10.0.4.1"})
    print("3. Khi dpid=\"s99\" / 99   ->", kq3, kq4, "| Lỗi:", fm.last_status.get("error"))

    print("4. Số lần gọi HTTP POST sang Ryu:", mock_post.call_count)
    assert kq1 is False and kq2 is False and kq3 is False and kq4 is False
    assert mock_post.call_count == 0, "VI PHẠM: Đầu vào sai mà vẫn gửi HTTP request sang Ryu!"

print("=> KẾT LUẬN TC-B6: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * `assert mock_post.call_count == 0`: Chứng minh cả 3 bộ lọc tại [flow_manager.py#L115-L135](file:///home/pbl4/PBL4/controller/flow_manager.py#L115-L135) đã chặn đứng dữ liệu rác ngay từ cửa ngõ, không bao giờ gửi `dpid: 0`, `port: 0` hay `match: None` sang làm hỏng bảng Flow Table của OpenFlow Switch.

---

Bạn có thể tự copy từng lệnh trên vào Terminal để trải nghiệm, hoặc nếu muốn tôi chạy trực tiếp cả 6 lệnh Nhóm B này trên Terminal và in kết quả thực tế cho bạn xem như Nhóm A thì hãy nhắn tôi nhé!


---
---


Dưới đây là hướng dẫn chi tiết từng bước để bạn tự tay kiểm thử **Nhóm C (TC-C1 $\rightarrow$ TC-C3)** và **Nhóm D (TC-D1 $\rightarrow$ TC-D4)** theo đúng tài liệu [Bước 2_Kiểm thử tầng 1.md](file:///home/pbl4/PBL4/docs/Test%20tầng%201/Bước%202_Kiểm%20thử%20tầng%201.md#L50-L69), kèm giải thích cặn kẽ từng dòng lệnh trong Terminal.

---

## PHẦN 1: Hướng Dẫn Test Nhóm C (Dọn Dẹp Flow & Khôi Phục Nguyên Trạng)

### 1. Test TC-C1: `FlowManager.delete_reroute_path()` (Bảo vệ Cookie Mask & Chuẩn hóa DPID đa hình)
* **Mục đích:** Kiểm tra 2 yếu tố sống còn trong [delete_reroute_path()](file:///home/pbl4/PBL4/controller/flow_manager.py#L265-L316):
  1. Truyền DPID ở bất kỳ dạng nào (`"s12"`, `"12"`, `12`, `"0x0c"`, `"000000000000000c"`) cũng đều gửi lên Ryu đúng `dpid: 12` (kiểu `int`).
  2. Gói JSON gửi tới `/stats/flowentry/delete` bắt buộc phải có `cookie: 100` và mặt nạ 64-bit **`cookie_mask: 0xFFFFFFFFFFFFFFFF`** (`18446744073709551615`) để chỉ xóa đúng luật bẻ tuyến, tuyệt đối không xóa nhầm các luật định tuyến mặc định (`cookie=0`) của Ryu.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager, REROUTE_COOKIE, EXACT_COOKIE_MASK

fm = FlowManager("http://127.0.0.1:8080")
with patch.object(fm.session, "post") as mock_post:
    mock_post.return_value = MagicMock(status_code=200)

    # Thử truyền cả 5 định dạng DPID khác nhau của cùng switch 12 (theo đúng mô tả)
    for raw_dpid in ["s12", "12", 12, "0x0c", "000000000000000c"]:
        ok = fm.delete_reroute_path(dpid=raw_dpid, match_fields={"ipv4_dst": "10.0.4.1"}, priority=200)
        assert ok is True

    print("1. Số lần gọi POST /stats/flowentry/delete:", mock_post.call_count)
    assert mock_post.call_count == 5
    payload = mock_post.call_args.kwargs["json"]
    print("2. JSON Payload lệnh xóa gửi sang Ryu:", payload)

    for call in mock_post.call_args_list:
        url = call.args[0]
        p = call.kwargs["json"]
        assert url == "http://127.0.0.1:8080/stats/flowentry/delete"
        assert p["dpid"] == 12
        assert p["cookie"] == REROUTE_COOKIE == 100
        assert p["cookie_mask"] == EXACT_COOKIE_MASK == 0xFFFFFFFFFFFFFFFF
        assert p["priority"] == 200

print("=> KẾT LUẬN TC-C1: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * Vòng lặp `for raw_dpid in ["s12", "12", 12, "000000000000000c"]:` kiểm chứng **Principle IX.3 (Polymorphism Normalization)**: dù caller truyền chuỗi tên switch, số nguyên hay chuỗi hex 16 ký tự, `p["dpid"]` gửi sang Ryu luôn là số nguyên `12`.
  * `assert p["cookie_mask"] == 0xFFFFFFFFFFFFFFFF`: Trong chuẩn OpenFlow 1.3, khi xóa flow (`OFPFC_DELETE`), nếu `cookie_mask = 0` thì switch sẽ **bỏ qua trường `cookie` và xóa sạch toàn bộ bảng Flow Table** (làm sập mạng!). Nhờ đặt `cookie_mask = 0xFFFFFFFFFFFFFFFF` (tất cả 64 bit đều bằng 1), OVS bị ép phải so khớp chính xác 100% `cookie == 100`.

---

### 2. Test TC-C2: `FlowManager.clear_all_reroute_flows()` (Truyền danh sách `dpids` vs. Tự khám phá `dpids=None`)
* **Mục đích:** Kiểm tra cả 2 chế độ hoạt động của [clear_all_reroute_flows()](file:///home/pbl4/PBL4/controller/flow_manager.py#L332-L364):
  1. Truyền danh sách cụ thể `dpids=['s12', 's7', 's8']`: Chỉ gửi đúng 3 lệnh xóa tới 3 switch đó.
  2. Không truyền tham số (`dpids=None`): Tự động gọi `get_all_switches()` tới `/stats/switches` của Ryu để lấy danh sách $N$ switch đang online và xóa sạch trên cả $N$ switch.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:8080")

# TH1: Truyền danh sách dpids cụ thể (3 switch)
with patch.object(fm.session, "post") as mock_post:
    mock_post.return_value = MagicMock(status_code=200)
    ok1 = fm.clear_all_reroute_flows(dpids=["s12", "s7", "s8"])
    deleted_dpids_1 = [c.kwargs["json"]["dpid"] for c in mock_post.call_args_list]
    print("1. Khi truyền dpids=[\"s12\",\"s7\",\"s8\"] -> Kết quả:", ok1, "| Các DPID đã xóa:", deleted_dpids_1)
    assert ok1 is True and deleted_dpids_1 == [12, 7, 8]

# TH2: Không truyền dpids (dpids=None) -> Tự động khám phá từ Ryu GET /stats/switches
with patch.object(fm.session, "get") as mock_get, patch.object(fm.session, "post") as mock_post:
    mock_get.return_value = MagicMock(status_code=200, json=lambda: [1, 7, 8, 12, 16, 17])
    mock_post.return_value = MagicMock(status_code=200)
    ok2 = fm.clear_all_reroute_flows()
    deleted_dpids_2 = [c.kwargs["json"]["dpid"] for c in mock_post.call_args_list]
    print("2. Khi dpids=None (Auto-Discover)     -> Kết quả:", ok2, "| Các DPID đã xóa:", deleted_dpids_2)
    assert ok2 is True and deleted_dpids_2 == [1, 7, 8, 12, 16, 17]

print("=> KẾT LUẬN TC-C2: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * `[c.kwargs["json"]["dpid"] for c in mock_post.call_args_list]`: Trích xuất danh sách các `dpid` thực tế mà `FlowManager` đã gửi lệnh xóa sang Ryu.
  * Ở TH2, `mock_get` giả lập Ryu trả về 6 switch đang hoạt động `[1, 7, 8, 12, 16, 17]`. Hàm `clear_all_reroute_flows()` tự động duyệt qua đúng 6 switch này mà không cần hardcode bất kỳ tên switch nào (**Principle XI - Zero Hardcoding**).

---

### 3. Test TC-C3: `FlowManager.clear_all_reroute_flows()` khi 1 switch bị lỗi giữa chừng (Partial Failure Resilience)
* **Mục đích:** Giả sử cần dọn dẹp 3 switch `['s12', 's7', 's8']`, nhưng switch ở giữa (`s7`) bị lỗi `HTTP 500`. Hàm **không được dừng đột ngột** (phải tiếp tục dọn nốt `s8`), nhưng kết quả tổng hợp cuối cùng bắt buộc phải trả về `False` và **`fm.last_status["success"]` phải là `False`** (tuyệt đối không để kết quả thành công của `s8` ở cuối vòng lặp ghi đè `last_status` thành `True`!).
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch, MagicMock
from controller.flow_manager import FlowManager

fm = FlowManager("http://127.0.0.1:8080")
with patch.object(fm.session, "post") as mock_post:
    # Giả lập: s12 (200 OK), s7 (500 Error), s8 (200 OK)
    mock_post.side_effect = [
        MagicMock(status_code=200),
        MagicMock(status_code=500, text="Switch s7 Timeout"),
        MagicMock(status_code=200)
    ]
    ok = fm.clear_all_reroute_flows(dpids=["s12", "s7", "s8"])
    deleted_dpids = [c.kwargs["json"]["dpid"] for c in mock_post.call_args_list]

    print("1. Các switch đã được gửi lệnh xóa:", deleted_dpids)
    print("2. Kết quả tổng hợp trả về:", ok, "| last_status:", fm.last_status)
    assert deleted_dpids == [12, 7, 8], "Lỗi: Không được bỏ sót switch s8 phía sau khi s7 lỗi!"
    assert ok is False and fm.last_status["success"] is False, "Lỗi: Có 1 switch thất bại thì cả ok và last_status[\"success\"] phải là False!"
    assert fm.last_status.get("failed_dpids") == ["s7"]

print("=> KẾT LUẬN TC-C3: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * Tại [flow_manager.py#L356-L364](file:///home/pbl4/PBL4/controller/flow_manager.py#L356-L364), vòng lặp `for dp in dpids:` dùng cờ `all_ok = False` chứ không dùng `return False` sớm bên trong vòng lặp. Nhờ đó, dù switch `s7` bị lỗi, switch `s8` vẫn được dọn sạch (`deleted_dpids == [12, 7, 8]`), và cuối hàm vẫn trả về `False` trung thực.

---

## PHẦN 2: Hướng Dẫn Test Nhóm D (Hợp Đồng Telemetry của `ControllerMonitor`)

### 4. Test TC-D1: `ControllerMonitor.get_network_telemetry()` (Mạng Idle `0.0 Mbps` vs. Tính toán Delta Rate `20.0 Mbps`)
* **Mục đích:** Kiểm chứng công thức vật lý tại [monitor.py#L775-L805](file:///home/pbl4/PBL4/controller/monitor.py#L775-L805):
  $$\text{Throughput (Mbps)} = \frac{\Delta\text{bytes} \times 8}{\Delta t \times 10^6}$$
  1. Ở lần đo đầu tiên (snapshot khởi tạo) hoặc khi mạng rảnh ($\Delta\text{bytes} = 0$): Băng thông trả về `0.0 Mbps`, danh sách `top_heavy_flows` trả về rỗng `[]`.
  2. Sau $\Delta t = 1.0\text{s}$, bộ đếm `tx_bytes` tăng thêm `2,500,000 bytes`: Băng thông phải nhảy lên đúng $\frac{2,500,000 \times 8}{1.0 \times 10^6} = 20.0\text{ Mbps}$ và lưu đủ các định dạng khóa (`"12_4"`, `"s12_4"`).
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
import time
from unittest.mock import patch
from controller.monitor import ControllerMonitor

mon = ControllerMonitor("http://127.0.0.1:8080")
with patch.object(mon, "get_switches", return_value=["12"]), \
     patch.object(mon, "get_flow_stats", return_value=[]):

    # Chu kỳ 1: Khởi tạo mốc byte ban đầu (1,000,000 bytes)
    with patch.object(mon, "get_port_stats", return_value=[
        {"port_no": 4, "rx_bytes": 1000000, "tx_bytes": 1000000, "rx_packets": 100, "tx_packets": 100, "rx_dropped": 0, "tx_dropped": 0}
    ]):
        t1 = mon.get_network_telemetry()
        print("1. Chu kỳ 1 (Snapshot khởi tạo):", t1["max_bandwidth_mbps"], "Mbps | top_flows:", t1["top_heavy_flows"])
        assert t1["max_bandwidth_mbps"] == 0.0 and t1["top_heavy_flows"] == []

    # Chu kỳ 2 (TH1 - Mạng Idle): Sau 1.0s nhưng số byte vẫn giữ nguyên 1,000,000
    mon.prev_port_map["12_4"] = (1000000, 1000000, time.time() - 1.0, 100, 100, 0, 0)
    with patch.object(mon, "get_port_stats", return_value=[
        {"port_no": 4, "rx_bytes": 1000000, "tx_bytes": 1000000, "rx_packets": 100, "tx_packets": 100, "rx_dropped": 0, "tx_dropped": 0}
    ]):
        t_idle = mon.get_network_telemetry()
        print("2. Chu kỳ 2 (Mạng Idle 0 byte) :", t_idle["max_bandwidth_mbps"], "Mbps")
        assert t_idle["max_bandwidth_mbps"] == 0.0

    # Chu kỳ 3 (TH2 - Mạng Active): Sau 1.0s, tx_bytes tăng thêm 2,500,000 bytes (-> 3,500,000 bytes = 20.0 Mbps)
    # Mock time.time() cách mốc prev đúng 1.000000s để kiểm tra công thức chính xác tuyệt đối 20.0 Mbps (không dùng dung sai 19.5..20.5)
    t0 = 1000.0
    mon.prev_port_map["12_4"] = (1000000, 1000000, t0, 100, 100, 0, 0)
    with patch("controller.monitor.time.time", return_value=t0 + 1.0), \
         patch.object(mon, "get_port_stats", return_value=[
             {"port_no": 4, "rx_bytes": 1000000, "tx_bytes": 3500000, "rx_packets": 100, "tx_packets": 2000, "rx_dropped": 0, "tx_dropped": 0}
         ]):
        t_active = mon.get_network_telemetry()
        bw_s12 = t_active["port_bandwidth_map"]["s12_4"]
        bw_12  = t_active["port_bandwidth_map"]["12_4"]
        bw_hex = t_active["port_bandwidth_map"]["000000000000000c_4"]
        util   = t_active["port_utilization_map"]["s12_4"]
        print(f"3. Chu kỳ 3 (+2.5MB sau đúng 1.0s): s12_4 = {bw_s12} Mbps | 12_4 = {bw_12} Mbps | hex_4 = {bw_hex} Mbps | Utilization = {util}%")
        assert bw_s12 == 20.0 and bw_12 == 20.0 and bw_hex == 20.0 and util == 100.0

print("=> KẾT LUẬN TC-D1: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * `mon.prev_port_map["12_4"] = (1000000, 1000000, time.time() - 1.0, ...)`: Ta đặt mốc thời gian của chu kỳ trước lùi lại đúng `1.0` giây (`dt = 1.0s`) để không phải dùng `time.sleep(1)` chờ đợi.
  * Khi `tx_bytes` nhảy từ `1,000,000` lên `3,500,000` ($\Delta = 2,500,000\text{ bytes} = 20,000,000\text{ bits}$), chia cho `1.0s` ra đúng `20.0 Mbps`. Đồng thời `monitor.py` tự động tra cứu công suất cổng `s12_4` trong `topology_metadata.json` (`10.0 Mbps`) và tính ra `% Utilization = 100.0%`.

---

### 5. Test TC-D2: `ControllerMonitor.get_network_telemetry()` (Lọc bỏ mọi định dạng cổng ảo `LOCAL` & Chống số âm / Zombie Loss khi Counter Reset)
* **Mục đích:** Kiểm tra 3 bẫy dữ liệu phần cứng OpenFlow tại [monitor.py#L773-L865](file:///home/pbl4/PBL4/controller/monitor.py#L773-L865):
  1. Mỗi OVS switch có thể trả về cổng quản trị nội bộ ở mọi dạng của `OFPP_LOCAL`: `"LOCAL"`, `"LOCAL_PORT"`, `"4294967294"`, `"fffffffe"`, hoặc `"0xfffffffe"`. Hệ thống phải chuẩn hóa qua `_parse_port()` và bỏ qua hoàn toàn mọi định dạng cổng `LOCAL` này.
  2. Nếu OVS switch bị reset bộ đếm `rx_bytes`/`tx_bytes` về giá trị nhỏ hơn `prev_bytes`, hệ thống **tuyệt đối không được sinh ra số Mbps âm**, mà phải đưa về `0.0 Mbps` và cập nhật lại mốc mới.
  3. Ngay cả khi `rx_bytes` vẫn tăng nhưng bộ đếm gói (`rx_packets` hoặc `rx_dropped`) bị reset về số nhỏ hơn chu kỳ trước, `port_loss_map` phải lập tức được reset về `0.0%` chứ không được giữ lại con số `% loss` Zombie của chu kỳ trước.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
import time
from unittest.mock import patch
from controller.monitor import ControllerMonitor

mon = ControllerMonitor("http://127.0.0.1:8080")
# Giả lập chu kỳ trước cổng 12_4 đang có bộ đếm rất lớn (5,000,000 bytes, 5000 pkts, 500 drops) và loss cũ 25.0%
mon.prev_port_map["12_4"] = (5000000, 5000000, time.time() - 1.0, 5000, 5000, 500, 500)
mon.port_loss_map["s12_4"] = 25.0

with patch.object(mon, "get_switches", return_value=["12"]), \
     patch.object(mon, "get_flow_stats", return_value=[]), \
     patch.object(mon, "get_port_stats", return_value=[
         {"port_no": "LOCAL", "rx_bytes": 999999999, "tx_bytes": 999999999},
         {"port_no": "4294967294", "rx_bytes": 999999999, "tx_bytes": 999999999},
         {"port_no": "fffffffe", "rx_bytes": 999999999, "tx_bytes": 999999999},
         {"port_no": "0xfffffffe", "rx_bytes": 999999999, "tx_bytes": 999999999},
         {"port_no": 4, "rx_bytes": 100, "tx_bytes": 100, "rx_packets": 1, "tx_packets": 1, "rx_dropped": 0, "tx_dropped": 0}
     ]):
    tele = mon.get_network_telemetry()
    print("1. Các cổng được ghi nhận trong port_bandwidth_map:", list(tele["port_bandwidth_map"].keys()))
    print("2. Giá trị Mbps và Loss của s12_4 khi counter bị reset:", tele["port_bandwidth_map"]["s12_4"], "Mbps | Loss:", tele["port_loss_map"]["s12_4"], "%")

    assert set(tele["port_bandwidth_map"].keys()) == {"12_4", "s12_4", "000000000000000c_4"}, "VI PHẠM: Để lọt cổng ảo LOCAL/fffffffe hoặc thiếu định dạng key!"
    assert tele["port_bandwidth_map"]["s12_4"] == 0.0 and tele["port_loss_map"]["s12_4"] == 0.0
    assert mon.prev_port_map["12_4"][0] == 100

    # Kiểm tra thêm: Nếu chu kỳ kế tiếp rx_bytes tăng (100 -> 200) nhưng rx_packets lại bị reset (1 -> 0)
    mon.prev_port_map["12_4"] = (100, 100, time.time() - 1.0, 500, 500, 50, 50)
    mon.port_loss_map["s12_4"] = 25.0
    with patch.object(mon, "get_port_stats", return_value=[
        {"port_no": 4, "rx_bytes": 200, "tx_bytes": 200, "rx_packets": 10, "tx_packets": 10, "rx_dropped": 0, "tx_dropped": 0}
    ]):
        tele2 = mon.get_network_telemetry()
        print("3. Khi chỉ packet counter reset -> Loss của s12_4 được reset về:", tele2["port_loss_map"]["s12_4"], "%")
        assert tele2["port_loss_map"]["s12_4"] == 0.0, "VI PHẠM: Giữ lại Zombie Loss 25.0% khi packet counter reset!"

print("=> KẾT LUẬN TC-D2: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * Ta truyền vào 3 cổng: `"LOCAL"`, `"4294967294"` (có số byte khổng lồ `999,999,999`) và cổng thật số `4` (bộ đếm bị tụt từ `5,000,000` xuống `100`).
  * Kết quả chứng minh 2 cổng ảo `LOCAL` đã bị loại bỏ hoàn toàn tại dòng [monitor.py#L763](file:///home/pbl4/PBL4/controller/monitor.py#L763), và nhánh `else:` tại [monitor.py#L805-L815](file:///home/pbl4/PBL4/controller/monitor.py#L805-L815) đã xử lý an toàn trường hợp `rx_bytes < prev_rx`, đưa `s12_4` về `0.0 Mbps` đồng thời cập nhật lại mốc `mon.prev_port_map["12_4"]` về `100`.

---

### 6. Test TC-D3: `ControllerMonitor.get_port_capacity()` (Fail-Fast `KeyError` khi cổng không tồn tại trong SSOT)
* **Mục đích:** Kiểm chứng **Principle VIII.1 & Principle X (SSOT)** tại [monitor.py#L892-L918](file:///home/pbl4/PBL4/controller/monitor.py#L892-L918):
  1. Nếu hỏi công suất của một cổng có thực trong `topology_metadata.json` (ví dụ `s12` cổng `3` nối sang `s16` có dung lượng `50M`), hàm phải trả về đúng `50.0`.
  2. Nếu hỏi công suất của một cổng không tồn tại trong metadata (ví dụ `s12` cổng `999`), hàm **bắt buộc phải ném ngoại lệ `KeyError`** và ghi `logger.error`, tuyệt đối cấm trả về số mặc định `100.0` hay `1000.0`.
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from controller.monitor import ControllerMonitor

mon = ControllerMonitor("http://127.0.0.1:8080")

# 1. Cổng có thật trong topology_metadata.json (s12 port 3 -> s16: 50Mbps, s12 port 4 -> s17: 10Mbps)
cap_p3 = mon.get_port_capacity("s12", 3)
cap_p4 = mon.get_port_capacity("000000000000000c", 4)
print(f"1. Công suất cổng thật từ SSOT: s12:p3 = {cap_p3} Mbps | s12:p4 = {cap_p4} Mbps")
assert cap_p3 == 50.0 and cap_p4 == 10.0

# 2. Cổng không tồn tại (s12 port 999) -> Bắt buộc phải ném KeyError Fail-Fast
da_nem_key_error = False
try:
    mon.get_port_capacity("s12", 999)
except KeyError as e:
    da_nem_key_error = True
    print("2. Đã bắt đúng KeyError Fail-Fast:", e)

assert da_nem_key_error is True, "VI PHẠM: Cổng không tồn tại trong SSOT mà không ném KeyError!"
print("=> KẾT LUẬN TC-D3: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * Ở bước 1, ta thử truy vấn `s12` cổng 3 và `000000000000000c` (hex của `s12`) cổng 4 $\rightarrow$ Hàm đọc đúng từ `_PORT_CAPACITY_MAP` ra `50.0 Mbps` và `10.0 Mbps`.
  * Ở bước 2, khi truyền cổng `999` không có trong file JSON, khối `try...except KeyError` xác nhận hàm đã ném lỗi `KeyError` ngay lập tức (`da_nem_key_error == True`).

---

### 7. Test TC-D4: `ControllerMonitor.calculate_latency_ms()` (Path-Scoped RTT từ Probe vs. Cảnh báo thiếu Hop)
* **Mục đích:** Kiểm tra thuật toán tính độ trễ theo tuyến đường (Path-Scoped RTT) tại [monitor.py#L1201-L1294](file:///home/pbl4/PBL4/controller/monitor.py#L1201-L1294):
  1. **Khi Active Probe đo đủ mọi chặng (hop) trên tuyến `['s12-s16', 's16-s7']`:** Ví dụ hop `12-16` đo được `14.2 ms` và hop `16-7` đo được `3.1 ms` $\rightarrow$ Hàm phải trả về tổng thực nghiệm $14.2 + 3.1 = 17.3\text{ ms}$ (không lấy trung bình cộng toàn mạng).
  2. **Khi Active Probe bị thiếu số đo của 1 hop trên tuyến:** Hàm phải in `logger.warning` chỉ rõ hop nào bị thiếu (`missing_hops: ['s16-s7']`) và trả về tổng độ trễ danh định tĩnh của tuyến đó từ `_LINK_DELAY_MAP` (`10.0ms + 10.0ms = 20.0ms`, theo đúng khai báo `"delay": "10ms"` cho cả hai chặng `12-16` và `16-7` trong [topology_metadata.json](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json#L610-L698)).
* **Lệnh chạy trên Terminal:**
```bash
/home/pbl4/PBL4/.venv/bin/python -c '
from unittest.mock import patch
from controller.monitor import ControllerMonitor

mon = ControllerMonitor("http://127.0.0.1:8080")
path = ["s12-s16", "s16-s7"]

# TH1: Active Probe có đủ số đo RTT thực nghiệm cho cả 2 chặng (14.2ms + 3.1ms = 17.3ms)
with patch.object(mon, "get_active_probe_metrics", return_value={
    "links": {
        "12-16": {"avg_rtt_ms": 14.2},
        "7-16":  {"avg_rtt_ms": 3.1}
    }
}):
    rtt_live = mon.calculate_latency_ms(path_links=path)
    print("1. Khi Probe đủ mọi hop trên tuyến [\"s12-s16\", \"s16-s7\"] -> RTT thực tế:", rtt_live, "ms")
    assert rtt_live == 17.3

# TH2: Active Probe bị thiếu chặng "s16-s7" -> Phải log warning chỉ rõ missing_hops và trả về tổng delay danh định (10ms + 10ms = 20.0ms)
with patch.object(mon, "get_active_probe_metrics", return_value={
    "links": {
        "12-16": {"avg_rtt_ms": 14.2}
    }
}):
    rtt_fallback = mon.calculate_latency_ms(path_links=path)
    print("2. Khi Probe thiếu chặng \"s16-s7\" -> RTT danh định từ SSOT:", rtt_fallback, "ms")
    assert rtt_fallback == 20.0

# TH3: Active Probe CÓ bản ghi của chặng "s16-s7" nhưng avg_rtt_ms = 0.0 (Nhánh 1 của missing_hops)
with patch.object(mon, "get_active_probe_metrics", return_value={
    "links": {
        "12-16": {"avg_rtt_ms": 14.2},
        "7-16":  {"avg_rtt_ms": 0.0}
    }
}):
    rtt_zero = mon.calculate_latency_ms(path_links=path)
    print("3. Khi Probe có bản ghi \"7-16\" nhưng avg_rtt_ms=0.0 -> RTT danh định từ SSOT:", rtt_zero, "ms")
    assert rtt_zero == 20.0

# TH4: Truyền chặng không tồn tại trong SSOT ("s12-s7" không nối trực tiếp) -> Bắt buộc ném KeyError Fail-Fast (cấm trả về 0.0 ms ngầm)
da_chan_link_ao = False
with patch.object(mon, "get_active_probe_metrics", return_value={"links": {}}):
    try:
        mon.calculate_latency_ms(path_links=["s12-s7"])
    except KeyError as e:
        da_chan_link_ao = True
        print("4. Đã chặn liên kết không có trong SSOT [\"s12-s7\"] bằng KeyError:", e)
assert da_chan_link_ao is True, "VI PHẠM: Liên kết không có trong SSOT mà lại trả về 0.0ms ngầm định!"

print("=> KẾT LUẬN TC-D4: ĐẠT (PASS)!")
'
```
* **Giải thích code trong Terminal:**
  * Ở TH1, dù chuỗi đầu vào viết là `"s12-s16"` và `"s16-s7"` nhưng bảng probe lưu key chuẩn hóa là `"12-16"` và `"7-16"`, hàm `calculate_latency_ms` vẫn tự phân giải DPID hai đầu để khớp chính xác và cộng tổng $14.2 + 3.1 = 17.3\text{ ms}$.
  * Ở TH2 và TH3, khi chặng `"s16-s7"` bị thiếu bản ghi trong dữ liệu probe (Nhánh 2) hoặc có bản ghi nhưng `avg_rtt_ms <= 0.0` (Nhánh 1), dòng [monitor.py#L1294](file:///home/pbl4/PBL4/controller/monitor.py#L1294) (`if path_rtts and len(path_rtts) == len(path_links):`) phát hiện mới chỉ có $1/2$ hop hợp lệ nên không trả về con số nửa vời `14.2 ms`, mà in cảnh báo `[Telemetry Latency Warning] Tuyến ['s12-s16', 's16-s7'] không thể đo đủ RTT thực nghiệm (thiếu 1/2 hops: ['s16-s7'])` rồi trả về tổng độ trễ danh định của cả 2 chặng từ `topology_metadata.json` ($10\text{ ms} + 10\text{ ms} = 20.0\text{ ms}$).

---

Bạn hãy thử chạy các lệnh của **Nhóm C** và **Nhóm D** trên Terminal, hoặc nếu bạn muốn tôi trực tiếp chạy toàn bộ các test case trên trong Terminal và xuất kết quả kiểm định cho bạn xem ngay như Nhóm A thì hãy nhắn tôi nhé!