# KỊCH BẢN VÀ TIÊU CHUẨN KIỂM THỬ TẦNG 1 - BƯỚC 3: LIVE MININET & RYU

Tài liệu này hướng dẫn chi tiết quy trình kiểm thử nghiệm thu thực tế trên môi trường mạng sống (Live Mininet + Ryu OVS Kernel) theo đúng Kế hoạch kiểm thử Tầng 1 (`docs/Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md:L137-L152`).

File mã nguồn test tự động độc lập:
👉 [`tests/test_live_mininet_layer1.py`](../tests/test_live_mininet_layer1.py)

---

## 1. Chuẩn Bị Môi Trường Mạng Sống (3 Cửa Sổ Terminal)

Để chạy kiểm thử mạng sống, bạn mở 3 cửa sổ terminal riêng biệt:

### Terminal 1: Khởi động Ryu SDN Controller
```bash
cd /home/pbl4/PBL4
uv run ryu-manager controller/ryu_app.py --verbose
```
* **Dấu hiệu sẵn sàng:** Xuất hiện log `[Ryu SDN Controller] ✅ Tải THÀNH CÔNG cấu hình mạng...` và REST API lắng nghe tại `http://localhost:8080`.

### Terminal 2: Khởi động Mininet OVS Network
```bash
cd /home/pbl4/PBL4
sudo python3 network/topo_v1.py
```
* **Dấu hiệu sẵn sàng:** Xuất hiện prompt điều khiển `mininet>`.

---

## 2. Kịch Bản Kiểm Thử Chi Tiết Từng Phần

### Kịch bản 1: Kiểm tra Kết nối Cơ bản & Zero-Flood (`mininet> pingall`)
* **Mục tiêu:** Kiểm tra 100% các host ping thông nhau qua cơ chế ARP Proxy & Dijkstra của Ryu, tuyệt đối không bị bão broadcast flood.
* **Thực hiện (tại Terminal 2):**
  ```text
  mininet> pingall
  ```
* **Kết quả đối sánh chuẩn:**
  - Tỷ lệ thành công: `Results: 0% dropped (306/306 received)` (hoặc 100% packet received).
  - Không xuất hiện packet flood tràn ngập console controller.

---

### Kịch bản 2: Kiểm tra Telemetry Ground Truth (Sai số $\le 5.0\%$)
* **Mục tiêu:** Bơm 1 luồng iperf3 20 Mbps thực tế và đối chứng độ lệch tốc độ giữa Ryu Port Stats và iPerf3.
* **Thực hiện (tại Terminal 2):**
  ```text
  mininet> h_b1 iperf3 -s -D
  mininet> h_a1 iperf3 -c 10.0.2.10 -b 20M -t 30
  ```
* **Kiểm tra Port Stats qua Ryu REST (tại Terminal 3):**
  ```bash
  curl -s http://localhost:8080/stats/port/12 | jq .
  ```
* **Chạy script kiểm chứng tự động đối soát sai số:**
  ```bash
  uv run python3 tests/verify_telemetry_accuracy.py
  ```
* **Tiêu chuẩn nghiệm thu:** Sai số Throughput $\le 5.0\%$, Sai số RTT $\le 5.0\%$.

---

### Kịch bản 3: Kiểm tra Nắn luồng Trực tiếp & Soi Bảng Flow Table OVS
* **Mục tiêu:** Khi luồng traffic đang chạy, gửi lệnh reroute qua `FlowManager` và soi bảng flow table trên switch vật lý.
* **Thực hiện (tại Terminal 3):**
  1. Gửi lệnh nắn tuyến từ xa qua FlowManager:
     ```python
     from controller.flow_manager import FlowManager
     fm = FlowManager("http://localhost:8080")
     fm.reroute_path(dpid=12, target_port=4, match_fields={"eth_type": 2048, "ipv4_src": "10.0.1.10", "ipv4_dst": "10.0.2.10"}, priority=200)
     ```
  2. Soi flow table switch 12 qua lệnh Linux OVS:
     ```bash
     sudo ovs-ofctl dump-flows s12 -O OpenFlow13
     ```
* **Kết quả đối sánh chuẩn:**
  - Xuất hiện flow rule có `priority=200`, `cookie=0xbeef...`, `actions=output:4`.
  - Kết nối iperf3 ở Terminal 2 không bị đứt (`0 retransmits`), lưu lượng chuyển tức thì sang cổng 4.

---

### Kịch bản 4: Kiểm tra Clean Lifecycle (Bắt Ctrl+C / SIGINT)
* **Mục tiêu:** Đảm bảo khi ngắt kịch bản giữa chừng, toàn bộ tiến trình iperf3 được thu hồi sạch sẽ 100%.
* **Thực hiện (tại Terminal 3):**
  1. Chạy kịch bản:
     ```bash
     uv run python3 -m network.scenario_engine scenarios/scenario_1_normal_traffic.yaml
     ```
  2. Khi kịch bản đang chạy, nhấn `Ctrl+C`.
  3. Kiểm tra xem còn tiến trình rác chạy ngầm hay không:
     ```bash
     ps aux | grep -i iperf3 | grep -v grep
     ```
* **Kết quả đối sánh chuẩn:** Lệnh `ps aux` trả về rỗng, chứng minh 100% tiến trình iperf3 đã bị thu hồi sạch sẽ.

---

## 3. Chạy Toàn Bộ Test Suite Tự Động Bước 3

Khi Terminal 1 và Terminal 2 đang chạy, tại Terminal 3 bạn chỉ cần thực hiện lệnh:
```bash
uv run python3 -m unittest tests/test_live_mininet_layer1.py -v
```

Hệ thống sẽ tự động quét trạng thái sống của Ryu REST `:8080`, gửi lệnh nắn tuyến, soi bảng flow table, đối soát telemetry và kiểm tra lifecycle.
