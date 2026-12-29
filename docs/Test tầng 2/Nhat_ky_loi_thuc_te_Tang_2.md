# NHẬT KÝ LỖI THỰC TẾ TẦNG 2 (BACKEND AI & ORCHESTRATION)

Tài liệu này ghi nhận các lỗi thực tế phát hiện được trong quá trình kiểm thử Live trên Mininet + Ryu + Backend, kèm giải thích nguyên nhân, cách khắc phục và lý do kỹ thuật.

---

## Lỗi #1: Tra cứu nhầm trạng thái `"IDLE"` như một tuyến đường vật lý (`['15', '16', '17']`)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Vị trí:** [topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py) (`get_active_path_metrics` và `get_active_path_link_keys`)
* **Log lỗi thực tế:**
  ```text
  [ERROR] backend_ai.services.topology: [TopologyService ERROR] Không tìm thấy tuyến đường 'IDLE' khả dụng giữa source='None' và target='None' trong đồ thị topology: ['15', '16', '17'].
  ```
* **Giải thích lỗi (Dễ hiểu):**
  * Khi mạng chưa có tải (hoặc vừa khởi động), `TelemetryService` đặt `active_path_id = "IDLE"` để báo hiệu **"mạng đang rảnh, chưa có luồng nào chạy"**.
  * Tuy nhiên, khi Backend định kỳ (0.5s/lần) gọi `get_active_path_metrics(active_path_id="IDLE")` và `get_active_path_link_keys(active_path_id="IDLE")` để lấy thông số băng thông/độ trễ của tuyến đang dùng, 2 hàm này lại hiểu nhầm chữ `"IDLE"` là **tên một con đường thật** (giống như đường `'15'`, `'16'`, `'17'`).
  * Vì trong bản đồ mạng chỉ có các tuyến thật `['15', '16', '17']` chứ không có tuyến nào tên là `'IDLE'`, hệ thống không tìm thấy và báo `[TopologyService ERROR]` liên tục.
* **Cách giải quyết (Đã thực hiện):**
  * Trong cả `get_active_path_metrics()` và `get_active_path_link_keys()`, bổ sung kiểm tra: nếu `req_path_id` là rỗng hoặc bằng `"IDLE"`, tự động quy đổi về `default_path_id` (tuyến mặc định Dijkstra, ví dụ `'16'`).
* **Lý do tại sao xử lý như vậy:**
  * `"IDLE"` là **trạng thái vận hành**, không phải **tuyến đường vật lý**. Khi mạng rảnh, lưu lượng nếu có phát sinh sẽ đi theo tuyến mặc định (`default_path_id`). Việc quy đổi `"IDLE"` về `default_path_id` giúp Backend đo đúng công suất và độ trễ nền của tuyến mặc định mà không cần tạo tuyến giả `"IDLE"` (tuân thủ Principle VIII).

---

## Lỗi #2: Đứt kết nối TCP (`receiver: 0.00 bits/sec`) khi thực hiện `REROUTE` / `RESTORE`
* **Trạng thái:** `[ĐÃ SỬA]`
* **Vị trí liên quan:** `backend_ai/api/routes.py` (`apply_path_steering`, `invert_match_fields`) & `backend_ai/adapters/sdn/flow_manager.py` (`reroute_symmetric_path`)
* **Log lỗi thực tế:**
  ```text
  # Terminal Mininet (iperf3):
  [  5]   0.00-25.00  sec  14.0 MBytes  4.69 Mbits/sec   31             sender
  [  5]   0.00-25.00  sec  0.00 Bytes  0.00 bits/sec                  receiver
  iperf3: error - control socket has closed unexpectedly

  # Terminal Backend:
  [INFO] backend_ai.api.routes: [Backend Path Steering] RESTORE thành công đối xứng: Đã gỡ flow bẻ tuyến trên 4 switch (['12', '7', '14', '8']).
  ```
* **Giải thích lỗi (Dễ hiểu):**
  * Khi `iperf3` đang truyền dữ liệu và Backend kích hoạt bẻ tuyến (`REROUTE`) hoặc trả tuyến (`RESTORE`) trên 4 switch trung chuyển (`['12', '7', '14', '8']`), luồng gói tin bị mất đối xứng (chiều đi qua đường mới nhưng chiều về ACK không quay lại được, hoặc thiếu rule trên một switch trung gian), dẫn tới `receiver` không nhận được dữ liệu (`0.00 bits/sec`) và phiên TCP bị đứt ngang.
  * Khi đổi tuyến (REROUTE) hoặc trả tuyến (RESTORE), chỉ cần một trong hai tình huống sau xảy ra là kết nối TCP sẽ bị mất ngay:
    * Thiếu hoặc lệch luật ở chiều đi / chiều về: Ví dụ chiều đi đã bẻ sang đường mới, nhưng chiều về (ACK từ server) hoặc một switch trung gian chưa có luật khớp chính xác -> gói tin bị rớt hoặc đi lạc.
    * Thứ tự cài/gỡ luật chưa an toàn: Switch đầu vào đã đẩy gói tin sang đường mới trước khi các switch tiếp theo kịp cài xong luật -> gói tin tới nơi bị rớt ngay lập tức.
* **Định hướng giải quyết cốt lõi (Chờ duyệt):**
  * 1. **Kiểm tra tính đối xứng của `invert_match_fields` & `reverse_rules`:** Đảm bảo khi bẻ luồng TCP (`tcp_dst=5201`), chiều về (`reverse_rules`) phải đảo đúng sang `tcp_src=5201` (nếu giữ nguyên `tcp_dst=5201` cho chiều về thì gói ACK sẽ không khớp rule và bị rớt hoặc đi lệch đường).
  * 2. **Cài đặt Make-Before-Break:** Cài rule ở các switch đích/trung gian trước rồi mới cài ở switch đầu vào (`s12`), và khi `RESTORE` thì gỡ từ switch đầu vào trước để tránh tạo lỗ hổng đen (blackhole) tạm thời làm rớt gói TCP.
  * Make-Before-Break hiểu đơn giản là "Xây đường mới thông suốt xong hết rồi mới bẻ lái", tránh việc gói tin rẽ sang đường mới khi các switch phía sau chưa kịp cài luật.

    Ví dụ gói tin đi qua chuỗi: Switch Đầu (A) ➔ Switch Giữa (B) ➔ Switch Cuối (C):

    * Cách làm cũ (cài xuôi A ➔ B ➔ C — dễ rớt gói):

      Cài luật bẻ lái ở A trước.
      Ngay tích tắc đó, A đẩy gói tin sang B, nhưng B và C chưa kịp nhận luật mới -> gói tin tới B bị rớt hoặc đi lạc -> đứt kết nối TCP.

    * Cách sửa Make-Before-Break (cài ngược C ➔ B ➔ A):

      * Khi REROUTE (Bẻ tuyến):
        Cài luật ở C và B trước (lúc này lưu lượng vẫn đi bình thường trên đường cũ, không hề bị ảnh hưởng).
        Khi B và C đã sẵn sàng, mới cài luật bẻ lái ở A sau cùng -> gói tin vừa rẽ sang là đường mới đã thông suốt 100%.
      * Khi RESTORE (Trả tuyến):
        Gỡ luật ở A trước để gói tin quay về đường mặc định ngay, sau đó mới gỡ luật ở B và C.

---

## Lỗi #3: Cài đặt `match={}` (Wildcard) lên cả chiều đi và chiều về gây vòng lặp / đứt 100% lưu lượng
* **Trạng thái:** `[ĐÃ SỬA]`
* **Vị trí liên quan:** [routes.py](file:///home/pbl4/PBL4/backend_ai/api/routes.py) (`on_telemetry_cycle`, `receive_telemetry`, `control_network`) & `controller_monitor.py` (`get_top_heavy_flows`)
* **Log lỗi thực tế:**
  ```text
  # Terminal Backend:
  [FlowManager] [INFO] Đẩy FlowMod thành công: Switch dpid=12 (cổng đích 2, priority 200, match={})
  [FlowManager] [INFO] Đẩy FlowMod thành công: Switch dpid=8 (cổng đích 4, priority 200, match={})
  [FlowManager] [INFO] Đẩy FlowMod thành công: Switch dpid=7 (cổng đích 4, priority 200, match={})

  # Terminal Mininet (sau giây thứ 2):
  [  5]   3.00-4.00   sec  0.00 Bytes  0.00 bits/sec    1   1.41 KBytes
  (và ping cũng im bặt hoàn toàn)
  ```
* **Giải thích lỗi (Dễ hiểu):**
  * Khi `top_flows` chưa kịp có dữ liệu ở chu kỳ đầu, `routes.py` fallback về `match={}`.
  * Vì `match={}` không có `ipv4_src` và `ipv4_dst`, hàm đảo chiều `invert_match_fields({})` vẫn trả về `{}`.
  * Khi cài `match={}` lên cả chiều đi (`s12 -> p2`) và chiều về (`s8 -> p4`, `s7 -> p4`), gói tin chiều đi chạy tới `s7`/`s8` **bị khớp nhầm với rule chiều về `match={}`** và bị đá ngược lại cổng `p4`, gây đứt 100% cả `iperf3` lẫn `ping`.
* **Hướng khắc phục (Đề xuất):**
  1. **Loại bỏ hoàn toàn fallback `match={}`** tại cả 3 vị trí trong `routes.py`.
  2. **Nhận diện luồng voi tức thời (Mahout/Hedera)** trong `get_top_heavy_flows` (ước tính tốc độ từ `byte_count / duration_sec` ngay chu kỳ đầu) để luôn có 5-tuple (`ipv4_src`, `ipv4_dst`, `tcp_dst`) cho `invert_match_fields` tách bạch 2 chiều đi/về.
  3. **Fallback có kiểm soát (Guarded Transport Steering):** Nếu vẫn chưa có 5-tuple đơn lẻ, dùng tối thiểu `{"eth_type": 0x0800, "ip_proto": 6}` (chỉ nắn TCP, bảo vệ `ping`/ARP/LLDP) và không cài rule chiều về nếu không có `ipv4_src`/`ipv4_dst` để tránh đá ngược gói tin.
