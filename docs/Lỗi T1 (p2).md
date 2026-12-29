Analyzed Các file liên quan đến: data_flow_review_inventory (nhằm fix lỗi hard).md:L150-210
Analyzed constitution.md:L1-150
Analyzed agent_mistakes_anti_patterns_audit.md:L1-150
Analyzed client.py:L1-150
Analyzed client.py:L151-300
Analyzed client.py:L301-488
Analyzed monitor.py:L1-150
Ran check file existence
Ran list controller directory
Ran run audit script for primary/backup, exceptions, and hardcoded switches · Exited with code 2
Ran run ast/regex check on tầng 1 files
Ran check .get() defaults and exception handlers
Ran check topo_v1 diff and config.py contents
Analyzed topo_v1.py:L1-23
Analyzed flow_manager.py:L1-160
Analyzed flow_manager.py:L161-281
Ran scan ryu_app.py for suspicious keywords
Ran inspect ryu_app.py exception blocks and .get calls
Ran examine exception blocks in ryu_app.py
Ran analyze monitor.py handlers and keywords
Analyzed monitor.py:L1050-1148
Ran read baseline and routing files
Analyzed base.py:L1-103
Analyzed baseline_least_loaded_controller.py:L1-75
Ran search port_bandwidth_map in ryu_app and baseline_least_loaded_controller
Ran grep port_bandwidth_map in controller
Ran scan network/topo_v1.py for queue, fallback, hardcode
Ran check max_queue_size in topology_metadata.json
Ran scan traffic_generator and scenario_engine
Analyzed traffic_generator.py:L1-150
Analyzed traffic_generator.py:L151-234
Analyzed scenario_engine.py:L200-320
Analyzed scenario_engine.py:L1-70
Analyzed monitor.py:L295-320
Ran check hardcoded ports in ryu_app.py · Exited with code 1
Ran check hardcoded ports in ryu_app.py with re imported
Ran check get, default, fallback, except in network/topo_v1.py
Ran check except blocks in scenario_engine.py

Dưới đây là kết quả rà soát chi tiết từng tệp ở **Tầng 1 (Mininet & Ryu SDN Controller - Data Plane & Control Plane)** đối chiếu trực tiếp với các định luật trong [`.specify/memory/constitution.md`](file:///home/pbl4/PBL4/.specify/memory/constitution.md) và cẩm nang [`.specify/memory/agent_mistakes_anti_patterns_audit.md`](file:///home/pbl4/PBL4/.specify/memory/agent_mistakes_anti_patterns_audit.md).

> **Lưu ý:** Tuyệt đối tuân thủ yêu cầu của bạn, toàn bộ mã nguồn **không bị chỉnh sửa bất kỳ ký tự nào**, chỉ rà soát và chỉ ra các điểm vi phạm / rủi ro tiềm ẩn.

---

### PHẦN 1: TỔNG QUAN TÌNH TRẠNG CÁC FILE TẦNG 1

| STT | File rà soát | Tình trạng | Số lỗi / Rủi ro phát hiện |
| :--- | :--- | :---: | :---: |
| 1 | [controller/client.py](file:///home/pbl4/PBL4/controller/client.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã khắc phục hoàn toàn cả 5 vi phạm) |
| 2 | [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py) | **Cần khắc phục** | 3 vi phạm (Fallback danh định tag `# WARNING`, Nuốt lỗi port, Return 0) |
| 3 | [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã khắc phục hoàn toàn cả 2 vi phạm) |
| 4 | [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py) | **Cần khắc phục** | 4 vi phạm (Zombie state `port_bandwidth_map`, MAC Heuristic, Print thay Log) |
| 5 | `controller/ryu_app_strategy.py` | **ĐÃ DỌN DẸP** | 0 vi phạm (Đã dọn dẹp sạch toàn bộ docstring và tài liệu tham chiếu) |
| 6 | [controller/baseline_controller.py](file:///home/pbl4/PBL4/controller/baseline_controller.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã khắc phục hoàn toàn cả 3 vi phạm) |
| 7 | [controller/baseline_least_loaded_controller.py](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã khắc phục hoàn toàn cả 2 vi phạm) |
| 8 | [controller/routing/base.py](file:///home/pbl4/PBL4/controller/routing/base.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã khắc phục hoàn toàn vi phạm Silent Fallback) |
| 9 | [controller/routing/dijkstra.py](file:///home/pbl4/PBL4/controller/routing/dijkstra.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã fail-fast bằng `KeyError` đúng chuẩn) |
| 10 | [controller/routing/least_loaded.py](file:///home/pbl4/PBL4/controller/routing/least_loaded.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã khắc phục hoàn toàn cả 2 vi phạm) |
| 11 | [network/topo_v1.py](file:///home/pbl4/PBL4/network/topo_v1.py) | **Cần khắc phục** | 2 vi phạm (ImportError thiếu tag cảnh báo, Mininet info thay vì Logging) |
| 12 | [topo_v1.py](file:///home/pbl4/PBL4/topo_v1.py) | **Cảnh báo kiến trúc** | Trùng tên wrapper ở thư mục gốc (Rủi ro phân mảnh file) |
| 13 | [network/config.py](file:///home/pbl4/PBL4/network/config.py) | **ĐẠT CHUẨN** | 0 vi phạm (Chỉ chứa biến môi trường dịch vụ, không chứa shadow mapping) |
| 14 | [network/traffic_generator.py](file:///home/pbl4/PBL4/network/traffic_generator.py) | **ĐẠT CHUẨN** | 0 vi phạm (Đã khắc phục hoàn toàn cả 3 vi phạm) |
| 15 | [network/scenario_engine.py](file:///home/pbl4/PBL4/network/scenario_engine.py) | **Cần khắc phục** | 3 vi phạm (Fallback seed 42, Multi-WAN framing naming, Print thay Log) |

---

### PHẦN 2: CHI TIẾT VI PHẠM TỪNG FILE

#### 1. [controller/client.py](file:///home/pbl4/PBL4/controller/client.py)
* **Vi phạm 1 (Principle VIII.7 & VIII.8) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L40-L43](file:///home/pbl4/PBL4/controller/client.py#L40-L43):
  ```python
  try:
      return str(int(s, 16))
  except ValueError:
      return s
  ```
  Khối `except ValueError` không bắt biến (`as e`), không ghi log mức `ERROR`/`WARNING`, và trả về `s` ngầm định (Silent Fallback Return).
  *(Đã sửa: Chuẩn hóa tường minh với tiền tố `0x` và chuẩn 16-hex DPID OpenFlow; bắt ngoại lệ `as e`, log `logger.error` và `raise ValueError` fail-fast).*
* **Vi phạm 2 (Principle VIII.1 & Anti-Patterns Mục 1) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L110-L112](file:///home/pbl4/PBL4/controller/client.py#L110-L112):
  ```python
  "bw": float(p_info.get("capacity_mbps", 0.0)),
  "delay": float(p_info.get("base_delay_ms", 0.0)),
  "ospf_cost": float(p_info.get("ospf_cost", 0.0)),
  ```
  Sử dụng `.get(..., 0.0)` cho các thuộc tính mạng cốt lõi (băng thông, độ trễ danh định). Nếu metadata thiếu trường này, hệ thống sẽ âm thầm nhận `0.0` thay vì báo lỗi `KeyError` fail-fast.
  *(Đã sửa: Kiểm tra bắt buộc sự tồn tại của `capacity_mbps`, `base_delay_ms`, `ospf_cost`; ném `KeyError` và `ValueError` fail-fast nếu thiếu hoặc không hợp lệ).*
* **Vi phạm 3 (Principle VIII.1 & X) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L153](file:///home/pbl4/PBL4/controller/client.py#L153):
  ```python
  ospf_cost = (1000.0 / bw_val) + delay_val
  ```
  Số ma thuật `1000.0` bị hardcode làm băng thông tham chiếu (reference bandwidth) thay vì đọc từ cấu hình `reference_bandwidth_mbps` trong `topology_metadata.json` (SSOT).
  *(Đã sửa: Bổ sung `reference_bandwidth_mbps` vào `policy_thresholds` của `topology_metadata.json` làm SSOT; đồng thời tích hợp cơ chế Dynamic Max Bandwidth Discovery tự động quét `max(discovered_bws)` khi metadata tối giản không khai báo, triệt tiêu 100% số ma thuật hardcode).*
* **Vi phạm 4 (Principle XI & Anti-Patterns Mục 2 - Brittle Prefix Assumption) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L277](file:///home/pbl4/PBL4/controller/client.py#L277) và [L456](file:///home/pbl4/PBL4/controller/client.py#L456):
  ```python
  norm_lk = str(lk).replace("s", "").strip()
  bottleneck_dpid = str(highest_util_port).replace("s", "").split("_")[0]
  ```
  Sử dụng `.replace("s", "")` để bóc tách switch name. Nếu chạy trên topology khác có tên switch như `spine1`, `server1`, lệnh này sẽ biến thành `pine1`, `erver1` làm gãy phân giải DPID. Phải dùng hàm chuẩn hóa `_normalize_node_id` hoặc regex.
  *(Đã sửa: Loại bỏ triệt để `.replace("s", "")`. Ánh xạ link dùng phân tách `split("-")` kết hợp `_normalize_node_id` cho từng node; switch cổ chai dùng `split("_")[0]` kết hợp `_normalize_node_id` để chuẩn hóa DPID đa hình an toàn).*
* **Vi phạm 5 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Các dòng [L79](file:///home/pbl4/PBL4/controller/client.py#L79), [L118](file:///home/pbl4/PBL4/controller/client.py#L118), [L171](file:///home/pbl4/PBL4/controller/client.py#L171), [L258](file:///home/pbl4/PBL4/controller/client.py#L258), [L377](file:///home/pbl4/PBL4/controller/client.py#L377), [L410](file:///home/pbl4/PBL4/controller/client.py#L410) sử dụng lệnh `print(f"[Controller Client ERROR] ...")` thay vì module `logging` chuẩn mực với `logger.error(..., exc_info=True)`.
  *(Đã sửa: Chuyển toàn bộ 100% các câu lệnh `print(...)` trong file `controller/client.py` sang `logger.error(...)` và `logger.info(...)`).*

---

#### 2. [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py) (DONE)
* **Vi phạm 1 (Principle VIII.2, VIII.4 & VIII.8) (done):** Tại dòng [L1136-L1138](file:///home/pbl4/PBL4/controller/monitor.py#L1136-L1138): 
  - *Trước khi sửa:* Tồn tại tag `# WARNING: HARDCODED / MOCK / FALLBACK` và âm thầm fallback về `base_latency_ms` mà không có log khi thiếu probe.
  - *Đã khắc phục:* Loại bỏ hoàn toàn tag cảnh báo fallback tĩnh. Bổ sung thu thập danh sách `missing_hops` và ghi log `logger.warning(...)` tường minh chỉ rõ các hop thiếu số đo thực nghiệm trước khi cung cấp `base_latency_ms` danh định để duy trì vòng lặp telemetry mà không che giấu lỗi.
* **Vi phạm 2 (Principle VIII.2 & VIII.8) - (done):** Tại dòng [L86](file:///home/pbl4/PBL4/controller/monitor.py#L86):
  - *Trước khi sửa:* Trong `_parse_dpid`, khi chuỗi đầu vào không khớp với các format thông thường, hàm trả về `return s, 0, f"s_{s}"` tạo tuple giả lập âm thầm.
  - *Đã khắc phục:* Loại bỏ return fallback dummy tuple. Ghi log `logger.error(...)` và ném ngoại lệ `ValueError` fail-fast theo đúng Nguyên tắc VIII.2 & IX.3.
* **Vi phạm 3 (Principle VIII.8) - (done):** Tại dòng [L307-L309](file:///home/pbl4/PBL4/controller/monitor.py#L307-L309):
  - *Trước khi sửa:* Trong `_normalize_port`: `except Exception as e: logger.warning(...); return 0`. Trả về số 0 giả định khi port không thể parse hoặc khi `val is None`.
  - *Đã khắc phục:* Loại bỏ hoàn toàn fallback về `0`. Ghi log `logger.error(...)` và ném ngoại lệ `ValueError` fail-fast khi `val is None` hoặc khi giá trị port không thể parse thành số nguyên theo đúng Nguyên tắc VIII.2 & VIII.8.

---

#### 3. [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py)
* **Vi phạm 1 (Principle VIII.7 & VIII.8) - [ĐÃ KHẮC PHỤC]:** Tại các dòng [L84-L88](file:///home/pbl4/PBL4/controller/flow_manager.py#L84-L88), [L147-L151](file:///home/pbl4/PBL4/controller/flow_manager.py#L147-L151), [L238-L242](file:///home/pbl4/PBL4/controller/flow_manager.py#L238-L242):
  ```python
  try:
      dpid_int = self._parse_dpid_int(dpid)
  except ValueError as e:
      self.last_status = {"success": False, "error": str(e)}
      return False
  ```
  Khối `except ValueError as e:` nuốt ngoại lệ và `return False` mà không hề gọi `logger.error(...)` tại điểm bắt lỗi.
  *(Đã sửa: Bổ sung `logger.error(...)` ghi nhận lỗi phân giải DPID chi tiết kèm tên hàm và đối số tại cả 3 vị trí `reroute_path`, `delete_reroute_path`, `set_meter_qos`).*
* **Vi phạm 2 (Principle IX.2) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L196-L198](file:///home/pbl4/PBL4/controller/flow_manager.py#L196-L198) và [L208-L219](file:///home/pbl4/PBL4/controller/flow_manager.py#L208-L219):
  Hàm `get_all_switches()` khi mất kết nối tới Ryu sẽ trả về mảng rỗng `[]`. Khi đó hàm `clear_all_reroute_flows()` lặp qua mảng rỗng và trả về `True` (báo thành công giả mạo dù Ryu đang offline hoàn toàn).
  *(Đã sửa: Trong `clear_all_reroute_flows`, nếu `dpids is None` và `get_all_switches()` trả về rỗng do Ryu offline, hàm lập tức ghi `logger.error` và trả về `False` fail-safe, cập nhật `last_status["error"]`).*

---

#### 4. [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py) (DONE)
* **Vi phạm 1 (Principle IX.4 & XII - Orphaned State & Latent Failure) - (done):** Tại dòng [L154](file:///home/pbl4/PBL4/controller/ryu_app.py#L154):
  - *Trước khi sửa:* `self.port_bandwidth_map = {}` và `self.port_loss_map = {}` được khởi tạo mồ côi trong `AutonomousSdnController`, không bao giờ được cập nhật hay sử dụng trong toàn bộ vòng đời của `ryu_app.py`.
  - *Đã khắc phục:* Loại bỏ hoàn toàn 2 thuộc tính mồ côi này khỏi lớp cha `AutonomousSdnController`. Trách nhiệm đo telemetry do `ControllerMonitor` đảm nhiệm độc quyền; các controller con phục vụ thử nghiệm đối chứng (Baseline 1 Least-Loaded, Baseline 2 Cost-Based) tự quản lý trạng thái riêng biệt theo đúng nguyên tắc đơn nhiệm (SRP & DRY).
* **Vi phạm 2 (Principle X & XI - Gateway MAC Heuristic) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L265](file:///home/pbl4/PBL4/controller/ryu_app.py#L265):
  - *Trước khi sửa:* Tự động sinh MAC ảo của Gateway switch bằng phép dịch bit `00:00:...:fe` bỏ qua metadata.
  - *Đã khắc phục:* Ưu tiên tra cứu trường `gateway_mac` được khai báo tường minh từ metadata thiết bị (SSOT - Principle X). Khi metadata không cấu hình trường này, áp dụng thuật toán sinh MAC 6-octet chuẩn theo DPID đảm bảo tính nhất quán trên mọi topology.
* **Vi phạm 3 (Principle VIII.1) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L297](file:///home/pbl4/PBL4/controller/ryu_app.py#L297):
  - *Trước khi sửa:* `bw_s = lk.get("capacity") or lk.get("bandwidth", "")` sử dụng giá trị mặc định chuỗi rỗng `""`.
  - *Đã khắc phục:* Loại bỏ giá trị mặc định `""`. Kiểm tra bắt buộc phải có `capacity` hoặc `bandwidth`, ném ngoại lệ `KeyError` fail-fast khi thiếu thông số băng thông liên kết theo đúng Principle VIII.1 & X.3.
* **Vi phạm 4 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Tại các khối `try...except` trong [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py):
  - *Trước khi sửa:* Các khối ngoại lệ (dòng 30, 61, 69, 141, 222, 253, 272, 292, 314, 349, 367, 398, 666, 793) sử dụng lệnh `print(...)` thay vì module logging chuẩn.
  - *Đã khắc phục:* Chuyển đổi 100% các câu lệnh bắt lỗi sang `logger.error(..., exc_info=True)` và `logger.warning(...)`, tuân thủ nghiêm ngặt Principle VIII.7 & VIII.8.

---

#### 5. `controller/ryu_app_strategy.py` (done)
* **Vi phạm (Principle XII - Dead Code / Ghost Reference) - [ĐÃ DỌN DẸP / KHẮC PHỤC]:**
  File này từng được liệt kê trong danh sách kiểm kê [inventory L179](file:///home/pbl4/PBL4/docs/Các%20file%20liên%20quan%20đến:%20data_flow_review_inventory%20(nhằm%20fix%20lỗi%20hard).md#L179) và được docstring của `baseline_controller.py` nhắc đến, nhưng **hoàn toàn không tồn tại trên ổ đĩa** (đã được dọn dẹp/hợp nhất duy nhất vào `ryu_app.py`).
  *(Đã sửa: Dọn dẹp sạch toàn bộ docstring trong `controller/baseline_controller.py` và toàn bộ các tài liệu `MININET_LIVE_EXPERIMENT_GUIDE.md`, `ORCHESTRATION_EVALUATION_METRICS.md`, `Thắc mắc và giải đáp.md`, `PLAN_BASELINE2_...` để chỉ tham chiếu duy nhất tới `controller/ryu_app.py`).*

---

#### 6. [controller/baseline_controller.py](file:///home/pbl4/PBL4/controller/baseline_controller.py) (done)
* **Vi phạm 1 (Principle XII - Lingering Deprecated Reference) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L7](file:///home/pbl4/PBL4/controller/baseline_controller.py#L7):
  Docstring ghi: `1. Kế thừa trực tiếp từ AutonomousSdnController (ryu_app_strategy.py)` trong khi thực tế import từ `controller.ryu_app`.
  *(Đã sửa: Cập nhật docstring thành `1. Kế thừa trực tiếp từ AutonomousSdnController (controller/ryu_app.py)`).*
* **Vi phạm 2 (Principle XI.2 & Anti-Patterns Mục 2) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L46](file:///home/pbl4/PBL4/controller/baseline_controller.py#L46):
  Docstring ghi: `Đường đi cố định luôn ưu tiên tuyến có chi phí OSPF nhỏ nhất (WAN2 - s16)`. Đây là tàn dư tư duy hardcode nhãn WAN và switch cụ thể (`WAN2 - s16`) trong phần diễn giải.
  *(Đã sửa: Viết lại docstring theo lý thuyết đồ thị tổng quát: `Tìm đường đi ngắn nhất dựa trên tổng chi phí OSPF Cost tối ưu trên đồ thị mạng`, triệt tiêu hoàn toàn nhãn WAN/switch cứng).*
* **Vi phạm 3 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Dòng [L49](file:///home/pbl4/PBL4/controller/baseline_controller.py#L49) và [L57](file:///home/pbl4/PBL4/controller/baseline_controller.py#L57) sử dụng `print()` thay vì `logging`.
  *(Đã sửa: Chuyển toàn bộ 100% các câu lệnh `print(...)` trong file `controller/baseline_controller.py` sang `logger.info(...)` và `logger.error(...)`).*

---

#### 7. [controller/baseline_least_loaded_controller.py](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py) (done)
* **Vi phạm 1 (Principle IX, XII & VIII.3 - LỖI KIẾN TRÚC NGHIÊM TRỌNG) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L39](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L39):
  ```python
  self.port_bandwidth_map: Dict[Tuple[int, int], float] = {}
  ```
  Biến `self.port_bandwidth_map` được khai báo nhưng **không hề có bất kỳ tiến trình ngầm (thread/hub worker) nào trong Ryu cập nhật dữ liệu cho nó**. Dữ liệu port stats chỉ được thu thập bên ngoài bởi `ControllerMonitor` (tiến trình riêng biệt).
  * **Hậu quả:** Khi `find_path()` chạy, `port_bw_map` luôn luôn rỗng (`{}`). Hàm `evaluate_path()` trong `least_loaded.py` luôn tính ra `util = 0.0` cho mọi cổng và mọi tuyến. **Bộ điều khiển Baseline 1 hoàn toàn bị "mù tải"**, luôn hòa điểm tải ở mức 0% và thoái hóa thành so sánh số bước nhảy tĩnh, làm sai lệch hoàn toàn kết quả Golden Benchmark!
  * *(Đã sửa: Triển khai toàn diện bộ máy thu thập OpenFlow Port Stats thời gian thực trong Ryu:
    1. Khởi chạy Greenlet `_monitor_port_stats_loop()` (chu kỳ 1.0s) tự động gửi `OFPPortStatsRequest` đến toàn bộ switch đang kết nối qua `hub.spawn()`.
    2. Đăng ký xử lý sự kiện `@set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)` để tính toán thông lượng thực tế `port_mbps = max(rx_mbps, tx_mbps)` qua độ lệch byte `delta_bytes` và khoảng thời gian `dt`, cập nhật trực tiếp vào `self.port_bandwidth_map`.
    3. Cung cấp hàm `update_port_bandwidth_map(bw_map, monitor)` hỗ trợ đồng bộ đa hình key (tuple, string) cho Telemetry Layer ngoài `ControllerMonitor` và bộ test benchmark.
    4. Cảnh báo tường minh `logger.warning` khi `port_bandwidth_map` rỗng, chấm dứt việc mù tải âm thầm).*
* **Vi phạm 2 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Sử dụng `print()` thay vì `logging`.
  * *(Đã sửa: Thay thế 100% các câu lệnh `print(...)` trong `__init__`, `find_path()`, `_monitor_port_stats_loop()`, và `__main__` sang module logging chuẩn với logger `Baseline1LeastLoadedController`).*

---

#### 8. [controller/routing/base.py](file:///home/pbl4/PBL4/controller/routing/base.py) (done)
* **Vi phạm (Principle VIII.8 - Silent Fallback Return) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L92-L93](file:///home/pbl4/PBL4/controller/routing/base.py#L92-L93) và [L103](file:///home/pbl4/PBL4/controller/routing/base.py#L103):
  ```python
  if not metric_map:
      return 0.0
  ...
  return 0.0
  ```
  Hàm `get_port_metric` âm thầm trả về `0.0` khi `metric_map` rỗng hoặc không tìm thấy cổng mà không có cảnh báo nào, dẫn đến việc nuốt trôi lỗi thiếu số liệu đo đạc.
  * *(Đã sửa: Triệt tiêu 100% việc nuốt lỗi âm thầm bằng cách tích hợp module logging `logger = logging.getLogger("BaseRoutingStrategy")`:
    1. Bổ sung tham số `allow_fallback: bool = True` và `default_val: float = 0.0`.
    2. Ở chế độ nghiêm ngặt (`allow_fallback=False`), code fail-fast lập tức ném `KeyError` nếu `metric_map` rỗng hoặc cổng chưa có số đo, ném `ValueError` nếu số liệu bị hỏng.
    3. Ở chế độ ngăn cascade crash (`allow_fallback=True`), trước khi trả về `default_val`, bắt buộc chú thích `# WARNING: HARDCODED / MOCK / FALLBACK` và ghi log `logger.warning(...)` nêu rõ thông tin switch, cổng bị thiếu và giá trị mặc định được áp dụng theo đúng quy định Principle VIII.8).*

---

#### 9. [controller/routing/dijkstra.py](file:///home/pbl4/PBL4/controller/routing/dijkstra.py)
* **ĐẠT CHUẨN:** File này tuân thủ xuất sắc các nguyên tắc. Tại dòng [L49](file:///home/pbl4/PBL4/controller/routing/dijkstra.py#L49), khi phát hiện thiếu OSPF cost cho link, code lập tức ném `raise KeyError(...)` fail-fast, không fallback ngầm.

---

#### 10. [controller/routing/least_loaded.py](file:///home/pbl4/PBL4/controller/routing/least_loaded.py) (done)
* **Vi phạm 1 (Principle VIII.2 & Anti-Patterns Mục 1 - Fallback qua `dict.get`) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L48](file:///home/pbl4/PBL4/controller/routing/least_loaded.py#L48):
  ```python
  total_cost += link_costs.get((u, v), 1)
  ```
  Tự tiện gán giá trị mặc định `1` khi `(u, v)` không có trong `link_costs`. Trái ngược hoàn toàn với `dijkstra.py` (ném `KeyError`). Đây là lỗi ngụy trang fallback qua `dict.get()` điển hình bị cấm tuyệt đối ở Mục 1 của cẩm nang.
  * *(Đã sửa: Loại bỏ 100% việc gán mặc định `1` qua `dict.get()`. Thay thế bằng cấu trúc kiểm tra tường minh `if (u, v) not in link_costs: raise KeyError(...)` và cộng trực tiếp `total_cost += link_costs[(u, v)]`, đồng bộ chặt chẽ với hành vi fail-fast của `dijkstra.py`).*
* **Vi phạm 2 (Principle VIII.2 & VIII.8) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L39](file:///home/pbl4/PBL4/controller/routing/least_loaded.py#L39):
  ```python
  if out_port is None or cap is None or cap <= 0:
      return float('inf'), 0.0, float('inf')
  ```
  Khi thiếu `out_port` hoặc `cap is None`, hàm tự động trả về `float('inf')` để loại tuyến một cách âm thầm thay vì ghi log lỗi hoặc ném ngoại lệ cấu hình thiếu.
  * *(Đã sửa: Triệt tiêu việc âm thầm nuốt lỗi bằng `return float('inf')`. Khi phát hiện `out_port is None` hoặc `cap is None or cap <= 0`, code lập tức ghi log `logger.error(...)` và ném `KeyError` fail-fast báo lỗi cấu hình metadata hoặc đồ thị liên kết).*

---

#### 11. [network/topo_v1.py](file:///home/pbl4/PBL4/network/topo_v1.py) (DONE)
* **Vi phạm 1 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L38](file:///home/pbl4/PBL4/network/topo_v1.py#L38):
  - *Trước khi sửa:* Khối `except ImportError:` tạo lớp `StandaloneTopo` để chạy trên môi trường không có Mininet kernel nhưng chưa bắt biến lỗi và chưa đánh dấu tag chú thích `# WARNING: SILENT_EXCEPTION_ALLOWED`.
  - *Đã khắc phục:* Bắt biến `except ImportError as e:`, in thông báo giải thích ra `stderr` và gắn tag chú thích `# WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency for testing outside Mininet VM` theo đúng Principle VIII.7.
* **Vi phạm 2 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L268](file:///home/pbl4/PBL4/network/topo_v1.py#L268) và [L276](file:///home/pbl4/PBL4/network/topo_v1.py#L276), khi gặp lỗi khởi chạy hoặc dọn dẹp Scenario Engine:
  - *Trước khi sửa:* Chỉ gọi `info(...)` của Mininet thay vì ghi nhận vào hệ thống `logging.error`.
  - *Đã khắc phục:* Thêm `import logging`, thiết lập `logger = logging.getLogger(__name__)`, ghi log đầy đủ `logger.error(..., exc_info=True)` trước khi gọi `info(...)` hiển thị trên Mininet CLI console.
*(Điểm tốt: Đã cài đặt kiểm tra `max_queue_size` fail-fast bằng `KeyError` tại L174-L177, đúng chuẩn Hiến pháp).*

---

#### 12. [topo_v1.py](file:///home/pbl4/PBL4/topo_v1.py) (Wrapper ở thư mục gốc) (skip)
* **Cảnh báo (Principle X & XII):**
  File này chỉ dài 23 dòng, là wrapper bọc gọi `network/topo_v1.py`. Việc tồn tại 2 file cùng tên `topo_v1.py` ở 2 thư mục khác nhau có thể gây nhầm lẫn khi review và bảo trì.

---

#### 13. [network/config.py](file:///home/pbl4/PBL4/network/config.py)
* **ĐẠT CHUẨN 100%:** File cấu hình rất gọn gàng, chỉ chứa các biến môi trường kết nối dịch vụ (`CONTROLLER_IP`, `CONTROLLER_PORT`, `RYU_REST_PORT`, `RYU_REST_URL`, `BACKEND_URL`), hoàn toàn không chứa bất kỳ cấu trúc mạng hay shadow mapping nào, tuân thủ hoàn hảo Nguyên tắc X và Mục 6.

---

#### 14. [network/traffic_generator.py](file:///home/pbl4/PBL4/network/traffic_generator.py)
* **Vi phạm 1 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L215-L217](file:///home/pbl4/PBL4/network/traffic_generator.py#L215-L217):
  ```python
  except subprocess.TimeoutExpired:
      print(f"  [Cleanup Info] Tiến trình {flow.name} chưa dừng sau 0.2s, leo thang sang SIGKILL.")
      flow.process_handle.kill()
  ```
  Bắt ngoại lệ `subprocess.TimeoutExpired` không gán biến (`as e`) và dùng `print` thay vì `logger.warning`.
  * *(Đã sửa: Bắt ngoại lệ tường minh `except subprocess.TimeoutExpired as e_timeout:` và ghi log qua `logger.warning(...)`).*
* **Vi phạm 2 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Các khối `except` tại dòng [L218](file:///home/pbl4/PBL4/network/traffic_generator.py#L218), [L221](file:///home/pbl4/PBL4/network/traffic_generator.py#L221), [L230](file:///home/pbl4/PBL4/network/traffic_generator.py#L230) dùng `print(...)` thay vì `logger.error(...)`.
  * *(Đã sửa: Toàn bộ 100% các khối except trong hàm `stop_all` được gán biến `as e` và ghi log bằng `logger.error(..., exc_info=True)`).*
* **Vi phạm 3 (Principle VIII.1 - Magic Number) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L89](file:///home/pbl4/PBL4/network/traffic_generator.py#L89):
  `rate = max(0.5, base_rate_mbps + delta)` hardcode mức sàn băng thông `0.5` Mbps.
  * *(Đã sửa: Triệt tiêu magic number `0.5`. Thay bằng hằng số lớp `DEFAULT_MIN_RATE_MBPS = 0.1` và cho phép cấu hình linh hoạt qua `__init__(min_rate_mbps=...)` cũng như tham số `compute_rate(..., min_rate_mbps=...)`).*

---

#### 15. [network/scenario_engine.py](file:///home/pbl4/PBL4/network/scenario_engine.py)
* **Vi phạm 1 (Principle IV & Anti-Patterns Mục 1 - Fallback Seed) (ko ct):** Tại dòng [L66](file:///home/pbl4/PBL4/network/scenario_engine.py#L66):
  ```python
  effective_seed = seed if seed is not None else self.config.get("seed", 42)
  ```
  Sử dụng giá trị mặc định ngầm `42` khi cả CLI và YAML không cung cấp seed, vi phạm yêu cầu cấm fallback seed tự động.
* **Vi phạm 2 (Principle XI.3 & Anti-Patterns Mục 2 - Multi-WAN Domain Framing) - [ĐÃ KHẮC PHỤC]:** Tại dòng [L222-L265](file:///home/pbl4/PBL4/network/scenario_engine.py#L222-L265):
  - *Trước khi sửa:* Tên hàm `_is_wan_flow` và các comment tại dòng 248, 257 (`# 1. Tải nền (chỉ tính các luồng đi qua WAN)`) mang nặng tư duy đóng khung vào nhãn WAN.
  - *Đã khắc phục:* Đổi tên hàm thành `_is_transit_flow(cls, src: str, dst_ip: str) -> bool` và cập nhật comment thành luồng trung chuyển giữa các switch (Inter-Switch Transit Flow) theo chuẩn lý thuyết đồ thị tổng quát (Principle XI).
* **Vi phạm 3 (Principle VIII.7) - [ĐÃ KHẮC PHỤC]:** Các khối ngoại lệ tại dòng [L205](file:///home/pbl4/PBL4/network/scenario_engine.py#L205), [L353](file:///home/pbl4/PBL4/network/scenario_engine.py#L353), [L418](file:///home/pbl4/PBL4/network/scenario_engine.py#L418):
  - *Trước khi sửa:* Sử dụng lệnh `print(...)` thay vì ghi log hệ thống.
  - *Đã khắc phục:* Bổ sung `logger.error(..., exc_info=True)` và `logger.warning(..., exc_info=True)` trước khi in thông báo ra console.

---

### PHẦN 3: BÁO CÁO TỰ KIỂM SOÁT & RỦI RO (SELF-RESTRAINT & RISK DISCLOSURE)
Theo quy định bắt buộc của **Principle VIII.5**:
1. **Điểm tự kiềm chế đã thực hiện:** Tuân thủ triệt để chỉ thị của bạn, không tự ý can thiệp vào các logic chưa được duyệt, không tạo commit hay chỉnh sửa tạm thời bất kỳ file nào ngoài phạm vi yêu cầu.
2. **Rủi ro tiềm tàng nghiêm trọng nhất được phát hiện:** 
   * Lỗi **`port_bandwidth_map` luôn rỗng** tại `Baseline1LeastLoadedController` ([L39](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L39)) - *(Đã khắc phục hoàn toàn)*.
   * Lỗi **fallback chi phí OSPF bằng 1** tại `least_loaded.py` ([L48](file:///home/pbl4/PBL4/controller/routing/least_loaded.py#L48)) - *(Đã khắc phục hoàn toàn)*.
   * Lỗi **bóc tách chuỗi `.replace("s", "")`** tại `client.py` - *(Đã khắc phục hoàn toàn)*.

---

### PHẦN 4: HẠN CHẾ CỦA PHƯƠNG PHÁP ĐỊNH TUYẾN HIỆN TẠI & ĐỊNH HƯỚNG NÂNG CẤP TẦNG 1 (KHÔNG PHẢI LỖI CODE)

Dưới đây là các **hạn chế về mặt thuật toán / mô hình toán học (Methodological Limitations)** của phương pháp hiện tại (Baseline 2: Cost-Based Dynamic Routing) đã được chứng minh qua kiểm thử giải tích độc lập, phục vụ cho việc cải tiến và làm rõ trong báo cáo khoa học / đồ án:

1. **Hạn Chế Về Mặt Mô Hình Toán Học Của Hàm Chi Phí Tuyến Tính (Linear Cost Function Limitation):**
   * **Bản chất kỹ thuật:** Thuật toán hiện tại sử dụng hàm kết hợp tuyến tính đa mục tiêu:
     $$\text{Cost}(p) = \alpha U_p + \beta D_p + \gamma L_p \quad (\alpha=0.5, \beta=0.3, \gamma=0.2)$$
   * **Hạn chế cố hữu:** Do là hàm tuyến tính (Linear Weighted Sum), các chỉ số có thể "bù trừ" lẫn nhau. Khi một tuyến ngắn có độ trễ rất thấp ($10\text{ ms}$) nhưng rớt gói cao ($10\%$), và một tuyến tránh dài hơn có độ trễ lớn ($35\text{ ms}$) nhưng $0\%$ rớt gói:
     - Tuyến ngắn: $\text{Cost}(A) = 0.5 \times 0 + 0.3 \times \frac{10}{50} + 0.2 \times 0.10 = 0.060 + 0.020 = 0.080$
     - Tuyến dài: $\text{Cost}(B) = 0.5 \times 0 + 0.3 \times \frac{35}{50} + 0.2 \times 0.00 = 0.210$
     - Kết quả giải tích: $\text{Cost}(A) < \text{Cost}(B)$ $\rightarrow$ Thuật toán vẫn chọn Tuyến A.
   * **Khẳng định:** Đây **KHÔNG PHẢI LÀ BUG CODE** (code tính toán hoàn toàn đúng công thức đã thiết kế), mà là **hạn chế tự nhiên của mô hình trọng số tuyến tính cố định** khi không có điều kiện biên phi tuyến.
   * **Định hướng nâng cấp (Future Work / Tầng 2 AI Orchestration):**
     - Giữ nguyên core toán học ở Tầng 1 để làm baseline so sánh khách quan.
     - Tầng 2 (AI Orchestration / Policy Engine) sẽ đóng vai trò cấp cao hơn: Đọc ngưỡng SLA động từ `topology_metadata.json` hoặc tự động điều chỉnh bộ trọng số thích nghi (Adaptive Weights) / áp dụng mô hình Reinforcement Learning (RL) để giải quyết triệt để bài toán đa mục tiêu này.

2. **Hạn Chế Của Bộ Phân Phối Dòng Theo Ngưỡng Tĩnh:**
   * Trong module `extract_elephant_flow_match`, việc lọc luồng dựa trên ngưỡng danh định cần được phối hợp cùng bộ giám sát cửa sổ trượt (Sliding Window Monitor) ở Tầng 2 để nhận diện chính xác các luồng Elephant thực thụ thay vì các luồng burst ngắn hạn.

3. **Lỗi Phụ Thuộc Môi Trường Toàn Cục Khi Chạy Test Bằng Python Mặc Định (Environment Coupling Error):**
   * **Vị trí:** Các file test nhập khẩu từ `backend_ai/api/routes.py` (`test_flow_manager.py`, `test_topology_service.py`, `test_unit_routing_math.py`).
   * **Bản chất lỗi:** Khi chạy bằng trình thông dịch python3 mặc định của hệ thống (`/usr/bin/python3`) thay vì môi trường ảo chuẩn của dự án (`uv run python3`), test bị crash với lỗi `ModuleNotFoundError: No module named 'fastapi'` và `No module named 'pydantic'`.
   * **Hậu quả:** Gây thất bại cho 5 test case khi người dùng chạy lệnh `python3 -m unittest` ở terminal thông thường.
   * **Giải pháp ghi nhận:** Cần import lazy bên trong hàm hoặc bắt buộc chạy qua virtualenv/uv, hoặc bóc tách độc lập các hàm tiện ích parsing 5-tuple ra khỏi module phụ thuộc FastAPI (`routes.py`).

4. **Lỗ hổng Cấu Trúc Đồ Thị Phẳng Khi Có Đa Liên Kết Song Song (Multi-Link Parallel Collision):**
   * **Vị trí:** `controller/routing/base.py`, `controller/routing/dijkstra.py`, `controller/routing/least_loaded.py`.
   * **Bản chất:** Bảng `context.links` hiện dùng key tuple 2 phần tử `(u, v) -> port`. Nếu giữa 2 switch vật lý có từ 2 sợi cáp trở lên (ví dụ: port 1 nối port 1 dung lượng 100M, port 2 nối port 2 dung lượng 10M), việc dùng key `(u, v)` khiến Python dictionary bị ghi đè (overwrite). Cần nâng cấp sang cấu trúc Multi-Graph `(u, v, link_id)` hoặc lưu danh sách các cổng kết nối giữa cặp node.



---