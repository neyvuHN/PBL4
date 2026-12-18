# KỊCH BẢN KIỂM THỬ LỖI THỰC TẾ TẦNG 2 (BACKEND AI & ORCHESTRATION) TRÊN MININET

Tài liệu này tổng hợp các kịch bản bắn mạng thực tế trên **Mininet + Ryu Controller** dựa trên các lỗi đã ghi nhận trong [TH lỗi hard_BACKEND AI & ORCHESTRATION SERVICES.md](file:///home/pbl4/PBL4/docs/TH%20l%E1%BB%97i%20hard_BACKEND%20AI%20&%20ORCHESTRATION%20SERVICES.md) và các lỗi thực tế dễ phát sinh khi vận hành.

---

## 1. Chuẩn bị 4 Terminal

| Terminal | Vai trò | Lệnh chạy |
| :--- | :--- | :--- |
| **Terminal 1** | **Ryu Controller (AI-SDN)** | `make case-2` |
| **Terminal 2** | **Backend FastAPI** | `make backend` |
| **Terminal 3** | **Mininet (Bắn mạng thực tế)** | `make topo` hoặc `make scenario-1` .. `scenario-5` |
| **Terminal 4** | **Giám sát API Live** | `watch -n 0.5 'curl -s http://127.0.0.1:8000/api/network/status \| python3 -c "import sys,json; d=json.load(sys.stdin); tf=d.get(\"top_flows\",[]); f=tf[0] if tf else {}; print(\"STATUS:\", d.get(\"status\"), \"| CONN:\", d.get(\"is_controller_connected\"), \"| SW:\", d.get(\"active_switches\")); print(\"BW:\", d.get(\"current_bandwidth\"), \"Mbps | PRED:\", d.get(\"predicted_bandwidth\"), \"Mbps | LAT:\", d.get(\"latency_ms\"), \"ms | LOSS:\", d.get(\"packet_loss\")); print(\"PATH:\", d.get(\"active_path_id\"), \"| STATE:\", d.get(\"routing_state\"), \"| MODE:\", d.get(\"mode\")); print(\"TOP_FLOW:\", (str(f.get(\"src_ip\"))+\"->\"+str(f.get(\"dst_ip\"))+\" (\"+str(f.get(\"protocol\"))+\":\"+str(f.get(\"dst_port\"))+\") \"+str(f.get(\"bandwidth_mbps\"))+\"M\" if f else \"None\")); print(\"MATCH:\", d.get(\"steered_match\"))"'` |

*(Trước khi bắt đầu toàn bộ bài test, chạy `make clean-all` để dọn sạch tiến trình cũ).*

---

## 2. Danh sách Kịch bản Test (Từ Nhỏ đến Lớn)

### Kịch bản 1: Trạng thái khởi tạo Offline & Mạng rảnh rỗi (`IDLE`)
* **Loại:** Nhỏ (`P3/P2`) — Lỗi spam `[TopologyService ERROR]` khi `active_path_id == "IDLE"`, hoặc lỗi mock số đo khi chưa có Ryu.
* **Lệnh Mininet test:**
  * Bước 1: Chưa bật Mininet và chưa bật Ryu, chỉ bật Backend (`make backend` ở Terminal 2).
  * Bước 2: Bật Ryu (`make case-2` ở Terminal 1), sau đó bật Mininet không tải trên **Terminal 3**:
    ```bash
    make topo
    ```
* **Quan sát ở đâu:**
  * **Terminal 2 (Backend log):** Kiểm tra xem có bị spam dòng `[TopologyService ERROR] Không tìm thấy tuyến đường 'IDLE'` mỗi 0.5s không.
  * **Terminal 4 (`watch`):** Kiểm tra trạng thái `status`, `conn`, `bw`, `path`.
* **Đầu ra mong muốn:**
  * Bước 1 (chưa có Ryu): `status: "offline"`, `conn: false`, `bw: 0.0`, Backend không crash.
  * Bước 2 (có Ryu + Mininet rảnh): `status: "online"`, `conn: true`, `bw: 0.0`, Terminal 2 **không** spam lỗi `IDLE`.

---

### Kịch bản 2: Tải nền bình thường & Lưu lượng nội bộ (Scoped Bottleneck)
* **Loại:** Trung bình (`P2`) — Lỗi `REROUTE` oan do đo nhầm `max_bandwidth_mbps` toàn mạng thay vì đo đúng tuyến WAN (Mục 7.1), hoặc AI dự báo sai lệch.
* **Lệnh Mininet test (Terminal 3):**
  * Chạy kịch bản tải nền chuẩn:
    ```bash
    make clean-mn && make clean-iperf && make scenario-1
    ```
  * Hoặc bắn tải nhẹ trực tiếp trong `mininet>` CLI (ví dụ 10 Mbps < ngưỡng 35 Mbps):
    ```text
    mininet> h_web1 iperf3 -s -D
    mininet> h_a1 iperf3 -c h_web1 -b 10M -t 15
    ```
* **Quan sát ở đâu:**
  * **Terminal 4 (`watch`):** Theo dõi `bw`, `pred`, `state`.
  * **Terminal 2 (Backend log):** Đảm bảo không có lệnh `REROUTE` nào được kích hoạt.
* **Đầu ra mong muốn:**
  * `bw` dao động đúng quanh mức tải thực (~10 Mbps), `pred` bám sát xu hướng.
  * `state` giữ nguyên `"DEFAULT"`, **không** bị `REROUTE` oan.

---

### Kịch bản 3: Quá tải Luồng Voi (`iperf3`) + Kiểm tra Bắt 5-Tuple & Không Bẻ Nhầm `ping`
* **Loại:** Nghiêm trọng (`P1`) — Lỗi Silent Fallback `match: {}` làm bẻ thô toàn bộ cổng switch (Mục 7.21), hoặc chậm nhận diện `top_flows` ở chu kỳ đầu.
* **Lệnh Mininet test (Terminal 3):**
  * Chạy kịch bản nghẽn mạng chuẩn:
    ```bash
    make clean-mn && make clean-iperf && make scenario-3
    ```
  * Hoặc tự bắn đồng thời 1 luồng `ping` (nhạy cảm độ trễ) và 1 luồng `iperf3` nặng (> 40 Mbps) trong `mininet>` CLI:
    ```text
    mininet> h_web1 iperf3 -s -D
    mininet> h_a1 ping h_web1 &
    mininet> h_a1 iperf3 -c h_web1 -b 45M -t 25
    ```
* **Quan sát ở đâu:**
  * **Terminal 4 (`watch`):** Theo dõi `flows` (`top_flows | length`), `state`, `match`.
  * **Terminal 3 (`mininet>`):** Xem `ping` có bị rớt gói hay tăng vọt RTT bất thường khi `REROUTE` xảy ra không.
  * **Kiểm tra bảng flow thực tế trên switch (Terminal phụ):**
    ```bash
    sudo ovs-ofctl -O OpenFlow13 dump-flows s12 | grep priority=200
    ```
* **Đầu ra mong muốn:**
  * `flows >= 1` ngay chu kỳ đầu khi `iperf3` chạy, `state` chuyển `"STEERED"`.
  * `match` chứa **5-tuple cụ thể** (hoặc tối thiểu `{"eth_type": 2048, "ip_proto": 6}`), **tuyệt đối không** phải `{}`.
  * `ping` vẫn thông suốt, không bị ngắt kết nối.

---

### Kịch bản 4: Giảm tải sau khi `REROUTE` (Kiểm tra Route Flapping / Hysteresis)
* **Loại:** Nghiêm trọng (`P1`) — Lỗi `RESTORE` tức thì sau 0.75s gây Route Flapping liên tục (Mục 6.32).
* **Lệnh Mininet test (Terminal 3):**
  * Tiếp nối ngay sau Kịch bản 3: cho `iperf3` chạy 25s xong tự tắt (hoặc `killall iperf3` trong `mininet>`), rồi bắn lại tải nhẹ nhấp nhô (burst 15s rồi nghỉ).
* **Quan sát ở đâu:**
  * **Terminal 2 (Backend log):** Đếm thời gian và số lần log `[Backend Path Steering] RESTORE`.
  * **Terminal 4 (`watch`):** Theo dõi `state` chuyển từ `"STEERED"` về `"DEFAULT"`.
* **Đầu ra mong muốn:**
  * Khi `bw` vừa hạ xuống dưới ngưỡng, hệ thống **không** `RESTORE` ngay sau 0.75s.
  * Hệ thống giữ nguyên `"STEERED"` qua ít nhất **3 chu kỳ bình thường liên tiếp** rồi mới `RESTORE` dứt khoát về `"DEFAULT"`.

---

### Kịch bản 5: Đứt cáp vật lý & Phục hồi (`Link Failure & Failover`)
* **Loại:** Nghiêm trọng (`P1`) — Lỗi `NetworkXNoPath`, chết vòng lặp `ryu_polling_loop`, hoặc không chuyển được tuyến dự phòng khi đứt link chính.
* **Lệnh Mininet test (Terminal 3):**
  * Chạy kịch bản đứt cáp chuẩn:
    ```bash
    make clean-mn && make clean-iperf && make scenario-4
    ```
  * Hoặc ngắt/nối cáp trực tiếp trong `mininet>` CLI:
    ```text
    mininet> link s12 s16 down
    # Chờ 10 giây rồi nối lại:
    mininet> link s12 s16 up
    ```
* **Quan sát ở đâu:**
  * **Terminal 2 (Backend log):** Kiểm tra có bị văng `Traceback` làm dừng `ryu_polling_loop` không.
  * **Terminal 4 (`watch`):** Xem `path` có tự động chuyển sang tuyến dự phòng khác không.
* **Đầu ra mong muốn:**
  * Khi `s12-s16 down`: Backend phát hiện link down, chuyển lưu lượng sang tuyến dự phòng khả dụng, không crash.
  * Khi `s12-s16 up`: Hệ thống ổn định trở lại, polling vẫn chạy đều.

---

### Kịch bản 6: Ngắt đột ngột Ryu Controller & Bật lại (Zombie State & Auto-Recovery)
* **Loại:** Rất nghiêm trọng (`P0 / Blocker`) — Lỗi đọng số đo cũ (`top_flows`, `bw`, `steered_match` không reset) khi Ryu sập, hoặc không tự kết nối lại khi Ryu lên lại (Mục 7.14).
* **Lệnh Mininet test:**
  * Trong lúc đang chạy `make scenario-3` (hoặc `iperf3`) ở **Terminal 3**, bấm `Ctrl+C` ở **Terminal 1** để tắt đột ngột Ryu.
  * Chờ 10 giây, sau đó chạy lại `make case-2` ở **Terminal 1**.
* **Quan sát ở đâu:**
  * **Terminal 4 (`watch`):** Quan sát ngay lúc Ryu tắt và lúc Ryu bật lại.
  * **Terminal 2 (Backend log):** Xem log reconnect và dọn flow cũ (`Clean State`).
* **Đầu ra mong muốn:**
  * Khi Ryu tắt: `status` chuyển `"offline"`, `conn: false`, `flows: 0`, `match: null` (sạch Zombie State).
  * Khi Ryu bật lại: Backend tự động kết nối lại (`conn: true`), xóa flow reroute cũ và tiếp tục điều phối bình thường mà **không cần restart Backend**.

---

### Kịch bản 7: Chạy Benchmark Tổng Hợp Liên Hoàn 190s
* **Loại:** Tổng hợp (`P0`) — Kiểm tra rò rỉ bộ nhớ, kẹt socket/WebSocket và độ ổn định dài hạn.
* **Lệnh Mininet test (Terminal 3):**
  ```bash
  make clean-mn && make clean-iperf && make scenario-5
  ```
* **Quan sát ở đâu:**
  * **Terminal 1, 2, 3, 4:** Theo dõi xuyên suốt 190 giây.
* **Đầu ra mong muốn:**
  * Chạy trọn vẹn 190s không crash Ryu, không crash Backend, không có lỗi `KeyError` hay `RuntimeError` chưa được xử lý.

---

### Kịch bản 8: Đa luồng đồng thời (1 Luồng Voi TCP + Nhiều Luồng Nhỏ Mice/UDP)
* **Loại:** Nghiêm trọng (`P1`) — Kiểm tra khả năng xếp hạng đúng `top_flows` và nắn đúng luồng nặng nhất, không bẻ nhầm luồng nhỏ.
* **Lệnh Mininet test (Terminal 3 - `mininet>`):**
  ```text
  mininet> h_web1 iperf3 -s -D
  mininet> h_db iperf3 -s -D
  # Luồng nhỏ (Mice flow) 2 Mbps:
  mininet> h_a2 iperf3 -c h_db -b 2M -t 25 &
  # Luồng voi (Elephant flow) 45 Mbps:
  mininet> h_a1 iperf3 -c h_web1 -b 45M -t 25
  ```
* **Quan sát ở đâu:**
  * **Terminal 4 (`watch`):** Xem `steered_match` có khớp đúng IP của `h_a1 -> h_web1` (`10.0.5.10 -> 10.0.4.11`) không.
  * **Terminal 2 (Backend log):** Xem log `Nắn chính xác luồng voi 5-tuple`.
* **Đầu ra mong muốn:**
  * `steered_match` bắt đúng `ipv4_src: 10.0.5.10`, `ipv4_dst: 10.0.4.11` (của luồng 45M), **không** bắt nhầm luồng `h_a2 -> h_db` (2M).
  * Cả 2 luồng `iperf3` đều chạy hết 25s không bị đứt.

---

### Kịch bản 9: Đổi ngưỡng `surge_threshold_ratio` động qua API khi đang có tải
* **Loại:** Trung bình (`P2`) — Kiểm tra cập nhật ngưỡng nóng (Hot-reload threshold) và từ chối ngưỡng sai (`400 Bad Request`).
* **Lệnh Mininet test:**
  * **Terminal 3 (`mininet>`):** Bắn tải trung bình 25 Mbps (thấp hơn ngưỡng mặc định 35–42.5M):
    ```text
    mininet> h_a1 iperf3 -c h_web1 -b 25M -t 30
    ```
  * **Terminal phụ (trong lúc đang bắn 25M):** Hạ ngưỡng xuống `0.4` (tức `20 Mbps` trên đường 50M), sau đó thử gửi ngưỡng lỗi `1.5`:
    ```bash
    curl -s -X POST http://127.0.0.1:8000/api/network/control -H "Content-Type: application/json" -d '{"surge_threshold_ratio": 0.4}' | jq
    curl -s -X POST http://127.0.0.1:8000/api/network/control -H "Content-Type: application/json" -d '{"surge_threshold_ratio": 1.5}' | jq
    ```
  * *(Sau khi test xong nhớ trả lại ngưỡng `0.85` hoặc `0.7`)*.
* **Quan sát ở đâu:**
  * **Terminal phụ:** Kiểm tra response của 2 lệnh `curl`.
  * **Terminal 4 (`watch`):** Xem `routing_state` có tự động chuyển sang `"STEERED"` ngay sau khi hạ ngưỡng xuống `0.4` không.
* **Đầu ra mong muốn:**
  * Lệnh `0.4`: `200 OK`, ngay chu kỳ sau Backend tự động `REROUTE` vì `25 Mbps > 20 Mbps`.
  * Lệnh `1.5`: Trả về `400 Bad Request` (không chấp nhận ngưỡng > 1.0).

---

### Kịch bản 11: Kiểm thử WebSocket `/ws/telemetry` & Ngắt kết nối đột ngột
* **Loại:** Nghiêm trọng (`P1`) — Phát hiện lỗi `KeyError`, kẹt `asyncio.Lock`, hoặc rò rỉ task khi client WebSocket đóng kết nối bất ngờ.
* **Lệnh Mininet test:**
  * **Terminal 3:** Chạy `make scenario-1` (hoặc `iperf3`).
  * **Terminal phụ:** Mở kết nối WebSocket tới `ws://127.0.0.1:8000/ws/telemetry` bằng Python trong 5 giây rồi ngắt đột ngột:
    ```bash
    /home/pbl4/PBL4/.venv/bin/python -c "import asyncio, websockets; asyncio.run((lambda: None)())" 2>/dev/null || \
    curl -i -N -H "Connection: Upgrade" -H "Upgrade: websocket" -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: SGVsbG8sIHdvcmxkIQ==" http://127.0.0.1:8000/ws/telemetry --max-time 5
    ```
* **Quan sát ở đâu:**
  * **Terminal 2 (Backend log):** Kiểm tra xem có văng `Traceback` `KeyError` hay `RuntimeError` không.
* **Đầu ra mong muốn:**
  * Backend nhận kết nối, stream JSON bình thường và khi client ngắt sau 5s thì log đóng kết nối sạch sẽ, không làm ảnh hưởng tới `ryu_polling_loop`.

---

### Kịch bản 12: Kiểm tra Giao tiếp Tầng 1 ➔ Tầng 2 (Lấy đủ Topology, Active Probing RTT/Loss & Top Flows từ Ryu)
* **Loại:** Nghiêm trọng (`P1`) — Kiểm tra Backend có lấy đủ dữ liệu thật từ Ryu (`/v1.0/topology/*`, `/stats/*`, `active_probe_links`) hay đang trả rỗng/mất đồng bộ.
* **Lệnh Mininet test:**
  * **Terminal 3 (`mininet>`):** Chạy `pingall` để Ryu học đủ 18 hosts, sau đó bắn `iperf3`:
    ```text
    mininet> pingall
    mininet> h_web1 iperf3 -s -D
    mininet> h_a1 iperf3 -c h_web1 -b 30M -t 20
    ```
  * **Terminal phụ (trong lúc `iperf3` đang chạy):** Kiểm tra cả 2 API trả dữ liệu tổng hợp của Backend:
    ```bash
    curl -s http://127.0.0.1:8000/api/network/topology | jq '{nodes: (.nodes | length), links: (.links | length)}'
    curl -s http://127.0.0.1:8000/api/network/status | jq '{switches: .active_switches, bw: .current_bandwidth, latency: .latency_ms, loss: .packet_loss, top_flows: .top_flows[0], probe_links: (.active_probe_links | keys | length)}'
    ```
* **Quan sát ở đâu:**
  * **Terminal phụ:** Kiểm tra kết quả JSON trả về từ `/topology` và `/status`.
* **Đầu ra mong muốn:**
  * `nodes >= 17`, `links > 0`, `switches == 17`.
  * `bw > 0`, `latency > 0` (lấy từ Active Probing thực tế nếu sẵn sàng), `probe_links > 0`, và `top_flows[0]` có đủ `src_ip`, `dst_ip`, `protocol`, `dst_port`, `bandwidth_mbps`.

---

### Kịch bản 13: Kiểm tra Hợp đồng Dữ liệu trả ra cho API/WebSocket (Schema Contract & Không đọng Zombie State)
* **Loại:** Nghiêm trọng (`P1`) — Dựa trên Mục 7.14 & 8.1 trong `TH lỗi hard`: đảm bảo `GET /status` và `/ws/telemetry` trả về đúng schema, không thiếu trường, và tự dọn sạch khi mất kết nối.
* **Lệnh Mininet test:**
  * **Bước 1:** Khi `iperf3` đang chạy (`bw > 0`, `top_flows` có dữ liệu), gọi kiểm tra schema:
    ```bash
    curl -s http://127.0.0.1:8000/api/network/status | jq 'keys'
    ```
  * **Bước 2:** Bấm `Ctrl+C` tắt Ryu ở Terminal 1, chờ 3 giây rồi gọi lại:
    ```bash
    curl -s http://127.0.0.1:8000/api/network/status | jq '{status, conn: .is_controller_connected, bw: .current_bandwidth, latency: .latency_ms, top_flows: (.top_flows | length), match: .steered_match}'
    ```
* **Quan sát ở đâu:**
  * **Terminal phụ:** Soi danh sách `keys` và giá trị sau khi Ryu tắt.
* **Đầu ra mong muốn:**
  * Bước 1: Đầy đủ các trường chuẩn (`active_path_id`, `routing_state`, `available_paths`, `active_path_capacity_mbps`, `top_flows`, `port_events`, `active_probe_links`, `has_ai_checkpoint`).
  * Bước 2 (Ryu tắt): `status: "offline"`, `conn: false`, `bw: 0.0`, `top_flows: 0`, `match: null` — không giữ số đo cũ.

---

### Kịch bản 14: Kiểm tra Giao tiếp Điều phối Tầng 2 ➔ Tầng 1 (Verify FlowMod thực tế trên OVS Switch)
* **Loại:** Rất nghiêm trọng (`P0`) — Đảm bảo lệnh `REROUTE` / `RESTORE` của Backend thực sự đẩy xuống được bảng OpenFlow của OVS Switch chứ không chỉ log ảo trên Backend.
* **Lệnh Mininet test:**
  * **Terminal 3 (`mininet>`):** Bắn tải > 45M để Backend kích hoạt `REROUTE`:
    ```text
    mininet> h_a1 iperf3 -c h_web1 -b 45M -t 25
    ```
  * **Terminal phụ (trong lúc `routing_state == "STEERED"`):** Soi trực tiếp bảng OpenFlow trên switch `s12`:
    ```bash
    sudo ovs-ofctl -O OpenFlow13 dump-flows s12 | grep "priority=200"
    ```
  * Sau khi `iperf3` tắt và Backend log `RESTORE`, chạy lại lệnh `dump-flows s12 | grep "priority=200"`.
* **Quan sát ở đâu:**
  * **Terminal phụ:** Kết quả `ovs-ofctl dump-flows`.
* **Đầu ra mong muốn:**
  * Lúc `STEERED`: Thấy đúng rule `priority=200` với `cookie=0x64` (`100`), có `nw_src`/`nw_dst` (hoặc `tcp`) và `actions=output:<cổng_tuyến_mới>`.
  * Lúc `RESTORE` xong: Rule `priority=200, cookie=0x64` biến mất hoàn toàn khỏi `s12` (không bị kẹt rule cũ).
