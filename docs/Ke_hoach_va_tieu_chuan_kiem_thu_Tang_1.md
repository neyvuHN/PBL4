# Kế Hoạch & Tiêu Chuẩn Kiểm Thử Nghiệm Thu Tầng 1: Mininet & SDN Control Plane

> **Tài liệu chuẩn hóa:** Phục vụ công tác kiểm thử độc lập, đảm bảo Tầng 1 (Data Plane & SDN Control Plane) đạt chuẩn 100% theo các định luật trong [`.specify/memory/constitution.md`](../.specify/memory/constitution.md) trước khi tích hợp lên Tầng 2 (Backend AI) và Tầng 3 (Frontend Web NOC).

---

## 1. Mục Đích Tối Thượng Của Tầng 1 (Data Plane & Control Plane)

Trong toàn bộ chuỗi luồng dữ liệu 3 tầng:
$$\text{TẦNG 1 (Mininet / OVS / Ryu)} \longrightarrow \text{TẦNG 2 (FastAPI / AI Services)} \longrightarrow \text{TẦNG 3 (Frontend Web NOC)}$$

Tầng 1 đóng vai trò là **"Ground Truth" (Cội nguồn Sự thật Thực nghiệm)**. Nếu Tầng 1 bị sai lệch số liệu, bị "mù tải", hardcode dpid/cổng, hoặc sinh số liệu giả (mock data / silent fallback), thì toàn bộ suy luận AI ở Tầng 2 và hiển thị đồ thị ở Tầng 3 sẽ hoàn toàn vô nghĩa (*Garbage In, Garbage Out*).

### Bốn Trụ Cột Trách Nhiệm Của Tầng 1:
1. **Khởi tạo Data Plane trung thực từ SSOT (`network/topo_v1.py` & `topology_metadata.json`):**
   * Khởi tạo Switch OVS, Host, Link vật lý, Queue đệm (`max_queue_size`), độ trễ và băng thông đúng từng chi tiết, không được tự ý gán giá trị mặc định ngầm hay suy đoán heuristic.
2. **Điều khiển chuyển tiếp gói tin tự động & Bất khả tri Topology (`ryu_app.py`, `baseline_*`):**
   * Tự động khám phá đồ thị mạng qua LLDP, giải quyết ARP proxy, tính toán đường đi hop-by-hop dựa trên lý thuyết đồ thị tổng quát $G = (V, E)$ (Dijkstra, Least-Loaded, Cost-Based).
   * **Topology-Agnostic:** Hệ thống phải chạy đúng trên bất kỳ cấu trúc liên kết mạng nào (Mesh, Leaf-Spine, Ring, Star, Arbitrary Graph) mà không cần sửa code.
3. **Thu thập Telemetry vi mô trung thực thời gian thực (`monitor.py`, `client.py`):**
   * Đọc trực tiếp bộ đếm phần cứng từ OVS qua OpenFlow Port Stats (`delta_bytes / dt`), Flow Stats và Probe Ping. Phản ánh đúng trạng thái mạng: mạng bận báo bận, mạng rảnh báo rỗng (`[]`), tuyệt đối không lấp liếm bằng flow mẫu.
4. **Thực thi nắn tuyến đối xứng & Sinh tải có kiểm soát (`flow_manager.py`, `traffic_generator.py`):**
   * Nhận lệnh từ Tầng 2 để cài FlowMod nắn dòng đối xứng 2 chiều (Forward + Reverse).
   * Sinh tải tiến trình thực tế (`iperf3`), có kiểm soát `seed`, và dọn dẹp sạch sẽ 100% khi kết thúc (Clean Lifecycle).

---

## 2. Danh Mục 15 File Tầng 1 Cần Nghiệm Thu

Theo tài liệu kiểm kê [`Các file liên quan đến: data_flow_review_inventory (nhằm fix lỗi hard).md`](./Các%20file%20liên%20quan%20đến:%20data_flow_review_inventory%20(nhằm%20fix%20lỗi%20hard).md):

| Nhóm chức năng | File thực thi | Trách nhiệm chính trong Tầng 1 |
| :--- | :--- | :--- |
| **Telemetry & Client** | `controller/client.py` | Đẩy JSON telemetry định kỳ lên Backend `:8000/api/network/telemetry`. |
| | `controller/monitor.py` | Truy vấn Ryu REST (`/stats/port`, `/stats/flow`, `/v1.0/topology/switches`). |
| **Control Plane & Routing** | `controller/flow_manager.py` | Cài đặt / xóa FlowMod nắn tuyến, cấu hình Meter QoS qua Ryu REST API. |
| | `controller/ryu_app.py` | Ryu Controller chính (LLDP Discovery, ARP Proxy, Strategy Pattern). |
| | `controller/baseline_controller.py` | Controller đối chứng Baseline 0 (Static Shortest Path Dijkstra). |
| | `controller/baseline_least_loaded_controller.py` | Controller đối chứng Baseline 1 (Least-Loaded Dynamic Port Stats). |
| | `controller/routing/base.py` | Lớp trừu tượng BaseRoutingStrategy & helper metric port. |
| | `controller/routing/dijkstra.py` | Thuật toán định tuyến Dijkstra trọng số OSPF cost. |
| | `controller/routing/least_loaded.py` | Thuật toán định tuyến Least-Loaded $\arg\min U_p$. |
| **Topology & Data Plane** | `network/topo_v1.py` | Dynamic Mininet Topology nạp từ metadata SSOT. |
| | `topo_v1.py` | Wrapper thư mục gốc trỏ tới `network/topo_v1.py`. |
| | `network/config.py` | Cấu hình IP/Port controller và dịch vụ REST. |
| **Workload & Kịch bản** | `network/traffic_generator.py` | Quản lý tiến trình OS thực tế (`iperf3`, `ping`). |
| | `network/scenario_engine.py` | Đọc kịch bản YAML, điều phối dòng sự kiện tải và fault injection. |
| *(Đã dọn dẹp)* | `controller/ryu_app_strategy.py` | Đã hợp nhất sạch sẽ vào `ryu_app.py` (loại bỏ ghost reference). |

---

## 3. Năm Nhóm Tiêu Chí Bắt Buộc Phải Thỏa Mãn (Acceptance Criteria)

```mermaid
flowchart LR
    C1["1. TOPOLOGY-AGNOSTIC<br/>(Principle XI & X)"]
    C2["2. ZERO MOCK & FAIL-FAST<br/>(Principle VIII)"]
    C3["3. REALTIME TELEMETRY<br/>(Principle VIII & IX)"]
    C4["4. BIDIRECTIONAL STEERING<br/>(Principle XI.3)"]
    C5["5. CLEAN LIFECYCLE<br/>(Principle I, IV, VII)"]

    C1 --- C2 --- C3 --- C4 --- C5
```

### Tiêu Chí 1: Bất Khả Tri Topology (Topology-Agnostic Architecture - Principle XI & X)
- [x] **Cấm tuyệt đối Hardcoded ID/Port:** Không có bất kỳ switch name/dpid (`"s12"`, `"s16"`, `"s17"`, `12`, `14`) hay số cổng (`port=3`, `port=4`) cố định trong mã nguồn. Mọi cổng và target switch phải được phát hiện động từ topology metadata và OpenFlow flow table.
- [x] **Cấm suy đoán tên thiết bị (Device-Name-Agnostic):** Loại bỏ hoàn toàn các hàm bóc tách chuỗi thô sơ như `.replace("s", "")`. Code phải xử lý đúng tên switch bất kỳ (vd: `sw_spine_1`, `edgeA`, `101`).
- [x] **Cấm giả định nhị phân `PRIMARY` / `BACKUP`:** Định tuyến phải giải quyết trên tập $N$ đường đi ($P_1, \dots, P_N$) thông qua hàm mục tiêu (Dijkstra, Least-Loaded, Cost-Based), không dùng trạng thái toggle 2 nhánh (`if active_path == "PRIMARY"`).
- [x] **Cấm định kiến miền (No Multi-WAN Domain Framing):** Hệ thống không đòi hỏi node phải có nhãn `"wan"` hay `"transit"`, hoạt động chuẩn xác trên đồ thị bất kỳ ($G = (V, E)$).

### Tiêu Chí 2: Chống Mock Data & Cấm Silent Fallback (Principle VIII)
- [x] **Trạng thái Mạng Idle trung thực:** Khi không có lưu lượng, danh sách flow trả về rỗng `[]`, tải trả về `0.0 Mbps`. Cấm tự bịa flow danh định hoặc gán nhãn `"PRIMARY"` khi mạng rảnh rỗi.
- [x] **Cấm Nuốt Lỗi (`except: pass` & `return 0` ngầm):** 100% các khối `except` phải bắt biến `as e` và ghi log `logger.error(..., exc_info=True)`. Cấm việc bắt ngoại lệ rồi âm thầm trả về `0.0`, `1000.0` hoặc `return False` mà không log.
- [x] **Fail-Fast khi thiếu thuộc tính cấu hình:** Khi `topology_metadata.json` thiếu các thuộc tính bắt buộc (`capacity_mbps`, `base_delay_ms`, `ospf_cost`, `max_queue_size`), hệ thống phải lập tức ném ngoại lệ `KeyError` hoặc `ValueError`, cấm dùng `.get("capacity_mbps", 0.0)` để che giấu lỗi cấu hình.
- [x] **Chuẩn hóa ID đa hình (Polymorphism Normalization):** DPID ở bất kỳ dạng biểu diễn nào (`"0x0c"`, `"s12"`, `"12"`, `12`, `"000000000000000c"`) đều phải được parse thành công, không phát sinh `ValueError`.

### Tiêu Chí 3: Telemetry Sống Động & Khắc Phục Triệt Để Mù Tải (Principle VIII & IX)
- [x] **Port Bandwidth Map sống động:** `self.port_bandwidth_map` trong `Baseline1LeastLoadedController` phải được luồng ngầm gửi `OFPPortStatsRequest` định kỳ và cập nhật qua sự kiện `EventOFPPortStatsReply`.
- [x] **Độ trung thực Telemetry (Fidelity):** Thông lượng đo được từ OpenFlow Port Stats phải khớp với lưu lượng thực tế sinh ra từ `iperf3` với độ lệch $\le 5\%$.

### Tiêu Chí 4: Nắn Tuyến Đối Xứng & Fail-Safe (Principle XI.3 & Flow Mod Contract)
- [x] **Nắn luồng đối xứng 2 chiều (Bidirectional Symmetric Steering):** Khi nắn luồng qua đường mới, `FlowManager` phải cài đặt đồng thời:
  * Forward Rule: Edge SW nguồn $\rightarrow$ Transit SW $\rightarrow$ Core/Edge SW đích.
  * Reverse Rule: Đảo ngược 5-tuple (`ipv4_src <-> ipv4_dst`, `tcp_src <-> tcp_dst`) từ đích $\rightarrow$ Transit SW $\rightarrow$ nguồn.
- [x] **Phục hồi sạch (Restore):** Lệnh xóa flow mod theo `cookie` phải dọn sạch các rule can thiệp trên toàn bộ các switch tham gia.
- [x] **An toàn khi Ryu Offline:** Nếu Ryu Controller không khả dụng, `FlowManager` phải bắt lỗi kết nối, log `ERROR`, và trả về `False`, cấm trả về `True` (báo thành công giả mạo).

### Tiêu Chí 5: Độc Lập Kịch Bản & Vòng Đời Sạch (Clean Lifecycle - Principle I, IV, VII)
- [x] **Phân tách kịch bản và định tuyến:** File kịch bản YAML chỉ khai báo tham số sinh tải (`src`, `dst`, `rate`, `protocol`, `seed`). Không được can thiệp chỉ định tuyến đi của gói tin.
- [x] **Clean Lifecycle 100%:** Khi kịch bản kết thúc hoặc bị ngắt (`Ctrl+C`), 100% tiến trình con `iperf3`, `ping` phải bị tiêu diệt hoàn toàn, các link mô phỏng sự cố phải được phục hồi `UP`, không để lại zombie process.

---

## 4. Chiến Lược Kiểm Thử 3 Cấp Độ (Testing Roadmap)

```mermaid
flowchart TD
    subgraph S1["CẤP ĐỘ 1: Unit Test & Topo Bất Kỳ (Isolated Topologies)"]
        U1["Test định tuyến trên đồ thị tam giác 3-node, Leaf-Spine, Parallel Links"]
        U2["Test Fail-Fast: Cố tình xóa metadata bắt buộc -> Kỳ vọng KeyError"]
        U3["Test Chuẩn hóa DPID & Port đa hình"]
    end

    subgraph S2["CẤP ĐỘ 2: Tích Hợp Flow Manager & Monitor (Ryu REST Contract)"]
        I1["Test nắn luồng đối xứng Forward + Reverse"]
        I2["Test xử lý ngắt kết nối khi Ryu Controller Offline"]
        I3["Test dọn dẹp flow mod phục hồi nguyên trạng"]
    end

    subgraph S3["CẤP ĐỘ 3: Thực Nghiệm Mạng Sống (Live Mininet + Ryu OVS Kernel)"]
        L1["Khởi động OVS switches & Ryu Controller thực tế"]
        L2["Kiểm tra Pingall & Học địa chỉ động không flood"]
        L3["Bắn tải iperf3 thật & Đối chứng độ lệch Port Stats (< 5%)"]
        L4["Kích hoạt Nắn luồng Live & Soi bảng flow table (ovs-ofctl dump-flows)"]
        L5["Thử nghiệm ngắt Ctrl+C kiểm tra Clean Lifecycle"]
    end

    S1 --> S2 --> S3
```

### 4.1. Chi Tiết Thực Hiện Từng Bước Kiểm Thử

#### Bước 1: Test Cô Lập Tĩnh & Topo Bất Kỳ (Isolated Topo Tests)
* **Mục tiêu:** Chứng minh code thuật toán định tuyến (`dijkstra.py`, `least_loaded.py`, `base.py`) và nạp cấu hình (`topo_v1.py`) hoạt động đúng với topo bất kỳ, không phụ thuộc vào topo 17 switch hiện tại.
* **Cách test:**
  * **Test Topo Tam Giác 3 Switch (`sw_A`, `sw_B`, `sw_C`):** Gán các mức băng thông link khác nhau $\rightarrow$ Kiểm tra xem thuật toán có tìm đúng đường và tính đúng tải mà không cần chữ `"s"` trong tên node.
  * **Test Topo Đa Liên Kết Song Song (Parallel Links):** Kiểm tra xem thuật toán có phân biệt được hop-by-hop port tuple `(u, p_out, v, p_in)` hay bị gộp chung.
  * **Test Fail-Fast:** Cố tình xóa trường `capacity_mbps` hoặc `ospf_cost` trong dict đầu vào $\rightarrow$ Kiểm tra xem hàm có `raise KeyError` ngay lập tức hay không.

#### Bước 2: Test Tích Hợp Flow Manager & Monitor (Ryu REST Contract)
* **Mục tiêu:** Kiểm tra tầng giao tiếp điều khiển OpenFlow và thu thập chỉ số.
* **Cách test:**
  * **Test khi Ryu Controller ĐANG TẮT:** Chạy `monitor.py` và `flow_manager.py` $\rightarrow$ Đảm bảo code bắt đúng `ConnectionRefusedError`, ghi log `logger.error`, và trả về `False` hoặc danh sách rỗng `[]`, không crash không báo thành công ảo.
  * **Test nắn luồng 2 chiều (Bidirectional Steering):** Truyền 1 cặp host ngẫu nhiên vào `flow_manager.reroute_path()` $\rightarrow$ Kiểm tra JSON payload gửi tới Ryu xem có đủ cả 2 chiều Forward & Reverse không.
  * **Test dọn dẹp flow (Restore):** Gọi `clear_all_reroute_flows()` $\rightarrow$ Kiểm tra có gửi lệnh xóa đúng `cookie` trên toàn bộ switch không.

#### Bước 3: Test Mạng Thực Nghiệm Sống (Live Mininet + Ryu Controller)
* **Mục tiêu:** Xác minh tính chính xác tuyệt đối trên môi trường mạng thực tế trước khi bước lên Tầng 2.
* **Các bước thực hiện:**
  * **Khởi động Controller:** `ryu-manager controller/ryu_app.py --verbose`
  * **Khởi động Mạng Mininet:** `sudo python3 network/topo_v1.py`
  * **Kiểm tra Kết nối Cơ bản:** Trong console Mininet chạy `mininet> pingall` $\rightarrow$ 100% các host phải ping thông qua cơ chế ARP proxy & Dijkstra của Ryu, không bị flood broadcast.
  * **Kiểm tra Telemetry Ground Truth:**
    * Bật 1 luồng iperf3 20 Mbps giữa 2 host: `h_a1 iperf3 -c <ip_h_b1> -b 20M -t 30`
    * Chạy script đọc port stats từ Ryu: Kiểm tra xem cổng nối tương ứng có ghi nhận tốc độ nhảy lên xấp xỉ `20.0 Mbps` (dung sai $\le 5\%$) hay không.
  * **Kiểm tra Nắn luồng Trực tiếp:**
    * Trong lúc iperf3 đang chạy, gửi lệnh reroute sang tuyến phụ qua `flow_manager`.
    * Kiểm tra lệnh `sudo ovs-ofctl dump-flows <switch>`: Xem flow table có xuất hiện flow rule mới với priority cao hơn không, và gói tin có lập tức chuyển hướng sang cổng mới mà không làm đứt kết nối TCP hay không.
  * **Kiểm tra Clean Lifecycle:**
    * Chạy thử 1 kịch bản: `python3 -m network.scenario_engine scenarios/scenario_1_normal_traffic.yaml`
    * Nhấn `Ctrl+C` giữa chừng $\rightarrow$ Kiểm tra lệnh `ps aux | grep iperf3`: Đảm bảo không còn bất kỳ tiến trình iperf3 nào chạy ngầm.

---

## 5. Hướng Dẫn Thực Hiện & Câu Lệnh Kiểm Thử

### 5.1. Chạy Toàn Bộ Unit Test Hiện Có Của Hệ Thống
```bash
# Kích hoạt môi trường ảo và chạy toàn bộ 105 tests
/home/pbl4/PBL4/.venv/bin/python -m unittest discover -s tests -p "test_*.py"
```

### 5.2. Chạy Riêng Các Test Chuyên Biệt Cho Tầng 1
```bash
# Kiểm thử Flow Manager, Ryu Strategy, Baseline Controllers, Scenario Engine
/home/pbl4/PBL4/.venv/bin/python -m unittest \
    tests/test_flow_manager.py \
    tests/test_ryu_strategy_pattern.py \
    tests/test_baseline_controller.py \
    tests/test_baseline_least_loaded.py \
    tests/test_scenario_engine.py \
    tests/test_dynamic_topo.py \
    tests/test_topology_validator.py
```

### 5.3. Quy Trình Khởi Động Thử Nghiệm Mạng Sống (Live Mininet Integration)
1. **Terminal 1: Khởi động Ryu SDN Controller**
   ```bash
   ryu-manager controller/ryu_app.py --verbose
   ```
2. **Terminal 2: Khởi động Mininet Topology**
   ```bash
   sudo python3 network/topo_v1.py
   ```
3. **Trong Mininet CLI: Kiểm tra thông mạng cơ bản**
   ```mininet
   mininet> pingall
   ```
4. **Terminal 3: Kiểm tra đo đạc Telemetry đối chứng**
   ```bash
   /home/pbl4/PBL4/.venv/bin/python tests/verify_telemetry_accuracy.py
   ```
5. **Terminal 4: Kiểm tra nắn luồng trực tiếp**
   ```bash
   # Soi bảng flow table của OVS switch
   sudo ovs-ofctl -O OpenFlow13 dump-flows s12
   ```

---

## 6. Kết Luận
Khi toàn bộ 5 nhóm tiêu chí trên được thỏa mãn và kết quả test ở cả 3 cấp độ đều màu xanh (`OK`), **Tầng 1 được nghiệm thu tuyệt đối**. Khi đó, việc tích hợp Tầng 2 (FastAPI & AI Policy) sẽ hoàn toàn kế thừa một nền tảng dữ liệu trung thực, không còn nguy cơ phát sinh lỗi tiềm ẩn từ phần cứng hay điều khiển mạng.
