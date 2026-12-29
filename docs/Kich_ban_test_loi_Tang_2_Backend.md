# KỊCH BẢN KIỂM THỬ LỖI THỰC TẾ TẦNG 2 (BACKEND AI & ORCHESTRATION) TRÊN MININET

Tài liệu này tổng hợp các kịch bản bắn mạng thực tế trên **Mininet + Ryu Controller** dựa trên các lỗi đã ghi nhận trong [TH lỗi hard_BACKEND AI & ORCHESTRATION SERVICES.md](file:///home/pbl4/PBL4/docs/TH%20l%E1%BB%97i%20hard_BACKEND%20AI%20&%20ORCHESTRATION%20SERVICES.md) và các lỗi thực tế dễ phát sinh khi vận hành.

---

## 1. Chuẩn bị 4 Terminal

| Terminal | Vai trò | Lệnh chạy |
| :--- | :--- | :--- |
| **Terminal 1** | **Ryu Controller (AI-SDN)** | `make case-2` |
| **Terminal 2** | **Backend FastAPI** | `make backend` |
| **Terminal 3** | **Mininet (Bắn mạng thực tế)** | `make topo` hoặc `make scenario-1` .. `scenario-5` |
| **Terminal 4** | **Giám sát API Live** | `watch -n 0.5 'curl -s http://127.0.0.1:8000/api/network/status \| jq "{status: .status, conn: .is_controller_connected, bw: .current_bandwidth, pred: .predicted_bandwidth, path: .active_path_id, state: .routing_state, flows: (.top_flows \| length), match: .steered_match}"'` |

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
