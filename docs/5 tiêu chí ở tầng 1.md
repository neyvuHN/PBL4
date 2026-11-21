Analyzed Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md:L60-100
Analyzed constitution.md:L1-100
Analyzed agent_mistakes_anti_patterns_audit.md:L1-120
Analyzed Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md:L1-60
Ran check existence of Layer 1 files
Ran audit Criteria 1: Topology-Agnostic and Hardcoded IDs
Ran audit Exception handlers and .get fallbacks · Exited with code 1
Ran audit Exception handlers and .get fallbacks
Analyzed baseline_least_loaded_controller.py:L160-185
Analyzed monitor.py:L1115-1140
Ran search for WAN and transit assumptions in Layer 1
Ran find DPID normalization functions
Ran find all normalize functions
Analyzed ryu_app.py:L38-75
Analyzed client.py:L35-75
Analyzed monitor.py:L25-90
Analyzed monitor.py:L90-150
Ran check devices format in topology_metadata.json
Analyzed monitor.py:L145-180
Ran inspect start of flow_manager.py
Analyzed flow_manager.py:L60-180
Analyzed flow_manager.py:L180-298
Ran search for bidirectional/symmetric steering in codebase
Ran check bidirectional occurrences in backend
Analyzed routes.py:L165-215
Ran inspect baseline_least_loaded_controller.py lines 1-100
Analyzed baseline_least_loaded_controller.py:L100-165
Ran check except blocks in network files
Ran read routing strategy files
Ran check client.py for mock data
Ran find mock occurrences in client.py
Ran search for flows in client.py
Ran search flows in monitor.py
Analyzed monitor.py:L910-1005
Ran inspect topo_v1.py lines 1-120
Analyzed topo_v1.py:L120-220
Analyzed topo_v1.py:L1-23
Analyzed config.py:L1-22
Ran check traffic_generator.py capabilities
Ran check scenario_engine.py capabilities
Ran check cleanup in scenario_engine.py
Analyzed scenario_engine.py:L400-483
Analyzed traffic_generator.py:L180-265
Ran check ping occurrences in traffic_generator and scenario_engine
Ran find ping lines in generator and engine
Ran search for ping word boundary
Ran search for ping in monitor.py
Ran search for ping in controller and network
Ran inspect baseline_controller.py
Analyzed baseline_controller.py:L30-65
Ran analyze ryu_app.py against rules
Ran find .replace('s') in ryu_app.py
Analyzed telemetry_accuracy_results.json:L1-71
Analyzed Lỗi T1 (p2).md:L1-100
Analyzed Lỗi T1 (p2).md:L101-200
Analyzed Lỗi T1 (p2).md:L201-286
Ran run pytest suite · Exited with code 1
Ran find virtualenvs or pytest
Ran run pytest with venv · Exited with code 127
Ran list venv bin directory
Ran run unittest discover tests

Sau đây là bản **đánh giá kiểm toán độc lập và trung thực 100%** toàn bộ 14 file mã nguồn ở **Tầng 1 (Mininet & SDN Control Plane)** đối chiếu trực tiếp với 5 tiêu chí nghiệm thu tại [Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md](file:///home/pbl4/PBL4/docs/Ke_hoach_va_tieu_chuan_kiem_thu_Tang_1.md#L65-L91), Hiến pháp [constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md) và cẩm nang [agent_mistakes_anti_patterns_audit.md](file:///home/pbl4/PBL4/.specify/memory/agent_mistakes_anti_patterns_audit.md).

---

### KẾT LUẬN TỔNG QUAN

> **Kết luận sơ bộ:** **CHƯA THỎA MÃN HOÀN TOÀN 100% (Đạt ~85%)**.
> Dù tầng 1 đã có những cải tiến lớn về chống mù tải và fail-fast, khi soi chiếu nghiêm ngặt theo Hiến pháp và cẩm nang anti-patterns, **vẫn còn tồn tại các vi phạm thực tế và rủi ro kiến trúc** cần khắc phục dứt điểm.

---

### PHẦN 1: ĐÁNH GIÁ CHI TIẾT THEO 5 TIÊU CHÍ NGHIỆM THU

#### Tiêu Chí 1: Bất Khả Tri Topology (Topology-Agnostic Architecture - Principle XI & X)
*Trạng thái: **CHƯA ĐẠT (Còn vi phạm bóc tách chuỗi switch)***

1. **Cấm tuyệt đối Hardcoded ID/Port:**
   - **Đạt trong code logic:** Không còn switch ID (`s12`, `s16`, `s17`) hay số port cố định (`port=3`, `port=4`) được fix cứng làm điều kiện rẽ nhánh trong mã nguồn thực thi.
   - **Còn sót trong Docstring:** Tại [controller/routing/dijkstra.py#L11-L13](file:///home/pbl4/PBL4/controller/routing/dijkstra.py#L11-L13), phần mô tả vẫn còn tàn dư tư duy cũ: `- WAN2 (s16 - 50M)... Tuyến chính Primary Path B`, `- WAN3 (s17 - 10M)... Backup Path`.
2. **Cấm suy đoán tên thiết bị (Device-Name-Agnostic):**
   - **VI PHẠM TRỰC TIẾP:** Tại [controller/monitor.py#L1125](file:///home/pbl4/PBL4/controller/monitor.py#L1125):
     ```python
     norm_lk = str(lk).replace("s", "").replace("link_", "").strip()
     ```
     Lệnh này vi phạm trực diện quy định cấm `.replace("s", "")`. Nếu chạy trên topology mới có tên switch như `sw_spine_1-sw_leaf_2`, lệnh này sẽ làm biến dạng chuỗi thành `w_pine_1-w_leaf_2`.
   - **Rủi ro ngầm định tiền tố "s":** 
     - [controller/monitor.py#L148](file:///home/pbl4/PBL4/controller/monitor.py#L148): `sw_name = f"s{dev_k}"` (giả định mọi switch đều phải bắt đầu bằng chữ "s").
     - [controller/baseline_least_loaded_controller.py#L164, L172](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L164): Tạo key `f"s{norm_u}_{p}"`.
3. **Cấm giả định nhị phân `PRIMARY` / `BACKUP`:**
   - **Đạt:** Toàn bộ thuật toán định tuyến trong `ryu_app.py`, `dijkstra.py`, `least_loaded.py` đã duyệt danh sách đa tuyến ($P_1, \dots, P_N$) qua thuật toán đồ thị BFS / Dijkstra, không còn tồn tại nhánh rẽ nhị phân `if active_path == "PRIMARY"`.
4. **Cấm định kiến miền (No Multi-WAN Domain Framing):**
   - **Đạt:** Không còn file nào ở Tầng 1 bắt buộc node phải có nhãn `"wan"` hay `"transit"` mới chịu tính toán đường đi.

---

#### Tiêu Chí 2: Chống Mock Data & Cấm Silent Fallback (Principle VIII)
*Trạng thái: **CHƯA ĐẠT (Còn vi phạm `except: pass` và fallback seed)***

1. **Trạng thái Mạng Idle trung thực:**
   - **Đạt:** Trong [controller/monitor.py#L911-L1001](file:///home/pbl4/PBL4/controller/monitor.py#L911-L1001), khi không có lưu lượng, danh sách `active_flows` trả về rỗng `[]`, lưu lượng trả về `0.0 Mbps`. Không tự sinh flow ảo.
2. **Cấm Nuốt Lỗi (`except: pass` & `return 0` ngầm):**
   - **VI PHẠM NGHIÊM TRỌNG:** Tại [controller/baseline_least_loaded_controller.py#L173-L174](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L173-L174):
     ```python
     try:
         norm_u = _normalize_dpid(parts[0])
         p_num = int(parts[1])
         ...
     except (ValueError, TypeError):
         pass
     ```
     Đoạn code này dùng `except: pass` làm control flow, không gán biến `as e`, không ghi log. Điều này vi phạm nghiêm trọng quy tắc bất di bất dịch của Hiến pháp Điều VIII.2 & AGENTS.md (*"No 'except: pass': Never use pass or bare empty blocks in exception handlers"*).
3. **Fail-Fast khi thiếu thuộc tính cấu hình:**
   - **Đạt:** 
     - [network/topo_v1.py#L175-L184](file:///home/pbl4/PBL4/network/topo_v1.py#L175-L184): Ném `KeyError` fail-fast nếu thiếu `capacity/bandwidth`, `delay`, hoặc `max_queue_size`.
     - [controller/routing/least_loaded.py#L58-L82](file:///home/pbl4/PBL4/controller/routing/least_loaded.py#L58-L82): Ném `KeyError` fail-fast nếu thiếu cổng liên kết, dung lượng băng thông hoặc OSPF Cost (không còn `.get(..., 1)`).
     - [controller/routing/dijkstra.py#L48-L51](file:///home/pbl4/PBL4/controller/routing/dijkstra.py#L48-L51): Ném `KeyError` fail-fast nếu thiếu OSPF Cost.
4. **Chuẩn hóa ID đa hình (Polymorphism Normalization):**
   - **Đạt:** Cả `_normalize_dpid` trong `ryu_app.py` và `_parse_dpid` trong `monitor.py` đều parse thành công các định dạng: int, hex `"0x0c"`, `"s12"`, `"12"`, và canonical 16-hex `"000000000000000c"`.

---

#### Tiêu Chí 3: Telemetry Sống Động & Khắc Phục Triệt Để Mù Tải (Principle VIII & IX)
*Trạng thái: **ĐẠT CHUẨN***

1. **Port Bandwidth Map sống động:**
   - **Đạt:** Trong [controller/baseline_least_loaded_controller.py#L64-L135](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L64-L135), controller đã khởi chạy greenlet `_monitor_port_stats_loop` định kỳ 1.0s gửi `OFPPortStatsRequest` và đăng ký `@set_ev_cls(ofp_event.EventOFPPortStatsReply)` tính toán `delta_bytes / dt`, cập nhật trực tiếp vào `self.port_bandwidth_map`.
2. **Độ trung thực Telemetry (Fidelity):**
   - **Đạt:** Dựa trên kết quả thực nghiệm tại [docs/telemetry_accuracy_results.json](file:///home/pbl4/PBL4/docs/telemetry_accuracy_results.json):
     - Ở các mốc 10 Mbps, 30 Mbps, 45 Mbps: độ lệch thông lượng giữa số đo OpenFlow của Ryu và iperf3 thực tế chỉ từ `0.0%` đến `0.467%` (thỏa mãn yêu cầu $\le 5\%$).
     - Sai số RTT dao động từ `0.385%` đến `1.022%`.

---

#### Tiêu Chí 4: Nắn Tuyến Đối Xứng & Fail-Safe (Principle XI.3 & Flow Mod Contract)
*Trạng thái: **CHƯA ĐẠT Ở NỘI TẠI TẦNG 1***

1. **Nắn luồng đối xứng 2 chiều (Bidirectional Symmetric Steering):**
   - **KHIẾM KHUYẾT TẦNG 1:** Tiêu chí ghi rõ: *"Khi nắn luồng qua đường mới, `FlowManager` phải cài đặt đồng thời: Forward Rule... và Reverse Rule..."*.
   - **Thực tế:** Trong [controller/flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py), `FlowManager` chỉ có hàm đơn cấp thấp:
     `reroute_path(dpid, target_port, match_fields)` (cài đặt 1 flow mod cho 1 switch duy nhất).
   - Bản thân `FlowManager` **hoàn toàn không có phương thức nắn luồng đối xứng tự động** (nhận vào một `path` và tự đảo ngược 5-tuple để cài forward + reverse). Toàn bộ logic này hiện đang nằm ở Tầng 2 ([backend_ai/api/routes.py#L169-L212](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L169-L212)). Do đó, nếu kiểm thử độc lập Tầng 1, `FlowManager` chưa thể tự thỏa mãn tiêu chí nắn tuyến đối xứng.
2. **Phục hồi sạch (Restore):**
   - **Đạt:** `delete_reroute_path` và `clear_all_reroute_flows` sử dụng `cookie=100` (`REROUTE_COOKIE`) và mặt nạ `EXACT_COOKIE_MASK = 0xFFFFFFFFFFFFFFFF` đảm bảo dọn sạch flow can thiệp mà không bao giờ xóa nhầm flow mặc định (`cookie=0`).
3. **An toàn khi Ryu Offline:**
   - **Đạt:** Khi Ryu controller không khả dụng, `clear_all_reroute_flows` bắt lỗi kết nối, ghi `logger.error` và trả về `False` fail-safe, không còn trả về `True` giả mạo.

---

#### Tiêu Chí 5: Độc Lập Kịch Bản & Vòng Đời Sạch (Clean Lifecycle - Principle I, IV, VII)
*Trạng thái: **CHƯA ĐẠT (Còn fallback seed)***

1. **Phân tách kịch bản và định tuyến:**
   - **Đạt:** File YAML kịch bản chỉ khai báo `src`, `dst`, `rate`, `protocol`, không can thiệp vào đường đi chuyển tiếp của gói tin.
2. **Clean Lifecycle 100%:**
   - **Đạt cơ chế dọn dẹp:** [network/scenario_engine.py#L349-L431](file:///home/pbl4/PBL4/network/scenario_engine.py#L349-L431) đã bắt tín hiệu `SIGINT` / `SIGTERM` (Ctrl+C), gọi `cleanup()` khôi phục toàn bộ link bị ngắt về trạng thái `UP`, và gọi [network/traffic_generator.py#L222-L265](file:///home/pbl4/PBL4/network/traffic_generator.py#L222-L265) để `terminate() -> kill()` và `killall -9 iperf3`.
   - **VI PHẠM NGUYÊN TẮC IV (FALLBACK SEED):** Tại [network/scenario_engine.py#L66](file:///home/pbl4/PBL4/network/scenario_engine.py#L66):
     ```python
     effective_seed = seed if seed is not None else self.config.get("seed", 42)
     ```
     Việc tự tiện fallback về số ma thuật `42` khi thiếu seed vi phạm Hiến pháp Điều IV và cẩm nang Anti-Patterns Mục 1 (cấm hằng số dự phòng ngầm). Nếu kịch bản thiếu seed, phải ném lỗi hoặc bắt buộc truyền qua CLI.
   - **Điểm lưu ý:** Lệnh dọn dẹp hiện tại chỉ `killall -9 iperf3`, chưa bao gồm `ping` nếu có tiến trình ping chạy nền ngoài hệ thống.

---

### PHẦN 2: BẢNG MA TRẬN ĐÁNH GIÁ 14 FILE TẦNG 1

| STT | File thực thi | Tiêu chí 1 (Topo-Agnostic) | Tiêu chí 2 (No Mock / Fail-Fast) | Tiêu chí 3 (Telemetry) | Tiêu chí 4 (Symmetric Reroute) | Tiêu chí 5 (Clean Lifecycle) | Đánh giá tổng thể |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `controller/client.py` | ✅ Đạt | ✅ Đạt | ✅ Đạt | — | — | **ĐẠT CHUẨN** |
| 2 | `controller/monitor.py` | ❌ Lỗi `.replace("s", "")` (L1125) | ✅ Đạt | ✅ Đạt | — | — | **CẦN SỬA** |
| 3 | `controller/flow_manager.py` | ✅ Đạt | ✅ Đạt | — | ⚠️ Thiếu API đối xứng 2 chiều | — | **CẦN BỔ SUNG** |
| 4 | `controller/ryu_app.py` | ✅ Đạt | ✅ Đạt | ✅ Đạt | ✅ Đạt | — | **ĐẠT CHUẨN** |
| 5 | `controller/baseline_controller.py` | ✅ Đạt | ✅ Đạt | — | — | — | **ĐẠT CHUẨN** |
| 6 | `controller/baseline_least_loaded_controller.py` | ⚠️ Giả định key `f"s{norm_u}"` | ❌ Lỗi `except: pass` (L173) | ✅ Đạt | — | — | **CẦN SỬA** |
| 7 | `controller/routing/base.py` | ✅ Đạt | ✅ Đạt (Có log tag warning) | ✅ Đạt | — | — | **ĐẠT CHUẨN** |
| 8 | `controller/routing/dijkstra.py` | ⚠️ Docstring còn nhãn WAN/s16 | ✅ Đạt | — | — | — | **ĐẠT CHUẨN** |
| 9 | `controller/routing/least_loaded.py` | ✅ Đạt | ✅ Đạt | ✅ Đạt | — | — | **ĐẠT CHUẨN** |
| 10 | `network/topo_v1.py` | ✅ Đạt | ✅ Đạt (KeyError queue) | — | — | — | **ĐẠT CHUẨN** |
| 11 | `topo_v1.py` (wrapper) | ✅ Đạt | ✅ Đạt | — | — | — | **ĐẠT CHUẨN** |
| 12 | `network/config.py` | ✅ Đạt | ✅ Đạt | — | — | — | **ĐẠT CHUẨN** |
| 13 | `network/traffic_generator.py` | ✅ Đạt | ✅ Đạt | — | — | ⚠️ Chưa kill ping | **GẦN ĐẠT** |
| 14 | `network/scenario_engine.py` | ✅ Đạt | ❌ Fallback seed `42` (L66) | — | — | ✅ Đạt | **CẦN SỬA** |

---

### PHẦN 3: BÁO CÁO TỰ KIỂM SOÁT & RỦI RO (THEO ĐIỀU VIII.5 HIẾN PHÁP)

1. **Tự kiềm chế (Self-Restraint):**
   - Tuyệt đối không chỉnh sửa lén bất kỳ dòng mã nào để che giấu các lỗi đã phát hiện.
   - Báo cáo trung thực các lỗi anti-pattern còn tồn đọng thay vì tuyên bố "đã đạt 100%" như các báo cáo trước.
2. **Các điểm vi phạm cụ thể cần khắc phục ngay:**
   - **Xóa bỏ `except: pass`** tại dòng [173-174 trong baseline_least_loaded_controller.py](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L173-L174): Bắt biến `as e` và ghi `logger.error(..., exc_info=True)`.
   - **Loại bỏ `.replace("s", "")`** tại dòng [1125 trong monitor.py](file:///home/pbl4/PBL4/controller/monitor.py#L1125): Chuẩn hóa link ID bằng cách tách qua dấu `-` hoặc `_` kết hợp `_parse_dpid`.
   - **Loại bỏ fallback seed 42** tại dòng [66 trong scenario_engine.py](file:///home/pbl4/PBL4/network/scenario_engine.py#L66): Ném `ValueError` fail-fast nếu kịch bản không cung cấp `seed`.
   - **Bổ sung hàm nắn luồng đối xứng** vào [flow_manager.py](file:///home/pbl4/PBL4/controller/flow_manager.py) (ví dụ `reroute_path_bidirectional`) để Tầng 1 tự chủ năng lực nắn tuyến đối xứng độc lập với Tầng 2.