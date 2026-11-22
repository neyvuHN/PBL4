# BÁO CÁO RÀ SOÁT TẦNG 2: BACKEND AI & ORCHESTRATION SERVICES (MIDDLEWARE)
## PHÂN TÍCH CHI TIẾT VI PHẠM NGUYÊN TẮC CONSTITUTION I, II, V, VI, VIII, IX, X, XI & LỘ TRÌNH THỰC THI THEO CÂY PHỤ THUỘC (BOTTOM-UP DEPENDENCY)

> **Ngày cập nhật kiểm toán:** 2026-11-22  
> **Căn cứ pháp lý & kỹ thuật:**
> * [constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md) (Phiên bản 1.10.0 - Ratified 2026-11-21)
> * [agent_mistakes_anti_patterns_audit.md](file:///home/pbl4/PBL4/.specify/memory/agent_mistakes_anti_patterns_audit.md)
> * [Các file liên quan đến: data_flow_review_inventory (nhằm fix lỗi hard).md](file:///home/pbl4/PBL4/docs/Các%20file%20liên%20quan%20đến:%20data_flow_review_inventory%20(nhằm%20fix%20lỗi%20hard).md#L127-L158)
> * Đối chiếu commit phát hiện bổ sung: `fd70e02995d8d6928cb08f47acdea42b4e956baf`

---

### TỔNG QUAN KIẾN TRÚC & NGUYÊN TẮC SẮP XẾP THỨ TỰ THỰC THI

Để xử lý triệt để và **ngăn chặn 100% hiện tượng "sửa file A xong sang file B lại làm gãy file A"** (hiện tượng *Cascading Regressions / Contract Mutation Breakage* quy định tại **Principle IX & X**), toàn bộ danh mục tệp và lỗi tương ứng trong tài liệu này được sắp xếp lại chuẩn xác theo **nguyên lý cây phụ thuộc dữ liệu từ dưới lên (Bottom-Up Dependency Flow)**:

```
[BƯỚC 1: SSOT Config] 
       ↓
[BƯỚC 2: Gatekeeper Validator] 
       ↓
[BƯỚC 3: Data Contracts / Schemas]
       ↓
[BƯỚC 4: AI Model & Predictor (Leaf Nodes)] 
       ↓
[BƯỚC 5: Dynamic Graph Topology Service] 
       ↓
[BƯỚC 6: Autonomous Policy Engine] 
       ↓
[BƯỚC 7: REST API & System State Integration] 
       ↓
[BƯỚC 8: Realtime WebSocket Streamer] 
       ↓
[BƯỚC 9: FastAPI Main Lifespan Entrypoint]
```

*Nguyên lý cốt lõi:* Mỗi file chỉ cần sửa duy nhất một lần. File tầng sau hoàn toàn thừa hưởng dữ liệu và hợp đồng sạch (Clean Contract) đã được chuẩn hóa vững chắc từ file tầng trước.

---

### MA TRẬN TỔNG HỢP VI PHẠM THEO TRÌNH TỰ THỰC THI 9 BƯỚC

```
+----------------------------------------------------------------------------------------------------------------------------------------+
|                                           TẦNG 2: BACKEND AI & SERVICES VIOLATION & STATUS MATRIX                                      |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| Tệp nguồn                | Nội dung vi phạm                                      | Nguyên tắc vi phạm  | Trạng thái hiện tại           |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/api/routes.py | - 1.1: Lấy max_bandwidth toàn mạng làm tải WAN        | VI                  | [CHƯA SỬA]                    |
|                          | - 1.2: Hardcode active_switches = 17                  | VIII.1, VIII.3      | [ĐÃ SỬA MỘT PHẦN - đếm động]  |
|                          | - 1.3: Không reset latency_ms khi mất kết nối Ryu     | VIII.2              | [CHƯA SỬA - vẫn đọng số cũ]   |
|                          | - 1.4: Hardcode switch biên s12, s14 và cổng 3, 4     | I, VIII.1, X        | [ĐÃ SỬA - dùng steering plan] |
|                          | - 1.5: Công thức mất gói giả lập congestion_loss      | VIII.3, II          | [ĐÃ SỬA - dùng probe/OF loss] |
|                          | - 1.6: Khởi tạo mảng history tĩnh [0.0]*5             | VIII.1, VIII.3      | [CHƯA SỬA - predictor ra 0.5M]|
|                          | - 1.7: POST /control nuốt lỗi, luôn trả success: True | VIII.2              | [CHƯA SỬA - silent failure]   |
|                          | - 1.8: Backend tự ý bẻ luồng Baseline 1               | I, II               | [CHƯA SỬA - mất tính tự trị]  |
|                          | - 1.9: Bỏ Active Probing, dùng M/M/1                  | II, VIII.3          | [ĐÃ SỬA - ưu tiên probe RTT]  |
|                          | - 1.10 (MỞ RỘNG): Nguy cơ Crash TypeError khi cap=None| IX.2, VIII.2        | [CHƯA SỬA - ở /status,/control|
|                          |   và polling loop                                     |                     |   và polling loop]            |
|                          | - 1.11 (MỚI): Dual Telemetry Ingestion Race Condition | I, VIII.1           | [CHƯA SỬA - 2 luồng nạp đè]   |
|                          | - 1.12 (MỚI): Nuốt kết quả steering tại CẢ 9 VỊ TRÍ   | VIII.2, IX.1        | [CHƯA SỬA - cực kỳ nguy hiểm] |
|                          | - 1.13 (MỚI): Fake latency_ms = 10.0 khi khởi động    | VIII.1, VIII.2      | [CHƯA SỬA - mock data ngầm]   |
|                          | - 1.14 (MỚI): Zombie top_flows, match khi disconnect  | VIII.2, IX.4        | [CHƯA SỬA - không dọn rác]    |
|                          | - 1.15 (MỚI): POST /telemetry cô lập, nhiễm default   | X, VIII.2, VIII.8   | [CHƯA SỬA - không set online] |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/api/          | - 2.1: Broadcast telemetry ngay cả khi offline        | VIII.2, VIII.3      | [ĐÃ SỬA MỘT PHẦN]             |
| websocket.py             | - 2.2: CRASH KeyError 'active_path' khi client        | IX.1, IX.2, XI.2    | [ĐÃ SỬA]                      |
|                          |   kết nối do lệch schema sau refactor                 |                     |                               |
|                          | - 2.3 (MỚI): Gán mock số đo 0.0 & Sửa đối phó lệch    | VIII.2, VIII.3, X   | [ĐÃ SỬA]                      |
|                          |   SSOT với REST API                                   |                     |                               |
|                          | - 2.4 (MỚI): Bỏ sót zombie cache port_events khi rớt  | IX.4                | [ĐÃ SỬA]                      |
|                          | - 2.5 (MỚI): Tiêm trường ngoài schema (port_events,   | IX.1, X             | [ĐÃ SỬA]                      |
|                          |   probe) phá vỡ contract NetworkStatusResponse        |                     |                               |
|                          | - 2.6 (MỚI): Defensive .get() & nuốt traceback lỗi    | VIII.1, VIII.7      | [ĐÃ SỬA]                      |
|                          |   nội bộ bằng except Exception chung chung            |                     |                               |
|                          | - 2.7 (MỚI): Dead code ConnectionManager.broadcast    | XII                 | [ĐÃ SỬA]                      |
|                          |   và zombie connection tracking list                  |                     |                               |
|                          | - 2.8 (MỚI): Magic number asyncio.sleep(1.0) làm giảm | V, VIII.1           | [ĐÃ SỬA]                      |
|                          |   50% độ phân giải telemetry so với observation window|                     |                               |
|                          | - 2.9 (MỚI): Anti-pattern mỗi WebSocket client chạy   | IX.1, Performance   | [CHƯA SỬA - lãng phí CPU]     |
|                          |   vòng lặp tính toán đồ thị độc lập gây nghẽn         |                     |                               |
|                          | - 2.10 (MỚI): Race Condition / Time Skew khi đọc      | IX.1, Thread-Safe   | [CHƯA SỬA - lệch đồng bộ]     |
|                          |   rời rạc get_network_status và system_state          |                     |                               |
|                          | - 2.11 (MỚI): Rò rỉ coroutine khi client ngắt kết nối | VII, Lifecycle      | [CHƯA SỬA - rò rỉ tài nguyên] |
|                          |   nửa chừng (Half-Open Connection leak)               |                     |                               |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/ai/           | - 3.1: Untagged Heuristic Formula & Magic Numbers     | VIII.4, VIII.6      | [CHƯA SỬA - thiếu tag WARNING]|
| predictor.py             |                                                       |                     |                               |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/ai/           | - 4.1: Huấn luyện checkpoint bằng mock torch.randn    | VIII.3              | [CHƯA SỬA - học từ noise]     |
| (model & train)          | - 4.2 (MỚI): Broken Stub Contract trong model.py      | VIII.2, IX.2        | [CHƯA SỬA - thiếu __call__]   |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/schemas.py    | - 5.1: Giá trị default ngầm (latency, loss, capacity) | VIII.2, VIII.8      | [CHƯA SỬA]                    |
|                          | - 5.2: Hardcode confidence_score = 0.95 (95%)         | VIII.1, VIII.3      | [CHƯA SỬA]                    |
|                          | - 5.3: Bỏ sót tuyến WAN1 trong response               | II, VIII.1          | [ĐÃ SỬA - có available_paths] |
|                          | - 5.4 (MỚI): Che giấu thiếu trường trong Node & Flow   | VIII.2, VIII.8      | [CHƯA SỬA - defaults ngầm]    |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/services/     | - 6.1: Sửa đối phó: Vẫn ghi đè băng thông ảo L725-726 | VIII.1, VIII.2      | [CHƯA SỬA - SỬA ĐỐI PHÓ]      |
| topology_service.py      | - 6.2: Hardcode host-to-switch link 1ms và src_port 1 | VIII.1, II, X       | [CHƯA SỬA TRIỆT ĐỂ]           |
|                          | - 6.3: Rớt về trễ 0.0 ms & fallback mù dung lượng     | II, VIII.2          | [ĐÃ SỬA MỘT PHẦN - Tier 2]    |
|                          | - 10.1: Multi-WAN Domain Framing (type=='wan')        | XI.5                | [CHƯA SỬA - đóng khung WAN]   |
|                          | - 10.2: Phân chia Forward/Reverse bằng "core"         | XI.6                | [CHƯA SỬA - string heuristic] |
|                          | - 10.3: Giả định tiền tố chuỗi startswith/lstrip("s") | XI.6                | [CHƯA SỬA]                    |
|                          | - 11.1: Multi-Graph Parallel Link Blindspot           | XI.7                | [CHƯA SỬA - adj ghi đè link]  |
|                          | - 12.1: Lắp đặt rule cụt cho đường > 3 hops           | XI.3                | [CHƯA SỬA - thiếu rule biên]  |
|                          | - 12.2 (MỚI): Brittle parsing filter(str.isdigit)     | XI.6                | [CHƯA SỬA]                    |
|                          | - 12.3 (MỚI): Xóa .lstrip("s") & đè link trong load_meta| XI.6, XI.7         | [CHƯA SỬA - hỏng link SSOT]   |
|                          | - 12.4 (MỚI): Rủi ro gán cổng 0 trong ma trận kề       | VIII.2, II          | [CHƯA SỬA - cổng 0 không hợp lệ]|
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/services/     | - 7.1: Zombie code tàn dư path_tracer.py              | XII                 | [ĐÃ XÓA HOÀN TOÀN - TUÂN THỦ] |
| path_tracer.py           |                                                       |                     |                               |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/decision/     | - 8.1: Hardcode restore_ratio 0.60 & port cố định 3, 4| I, VIII.1           | [ĐÃ SỬA - nạp metadata & Cost]|
| policy.py                | - 8.2: Khóa cứng dung lượng tuyến đơn 50M             | II, VIII.1          | [ĐÃ SỬA - evaluate động cap]  |
|                          | - 13.1: Nuốt ngoại lệ fallback về "DEFAULT"           | VIII.2, VIII.6      | [ĐÃ SỬA - ném lại ngoại lệ & log]|
|                          | - 13.2: Magic Numbers (9999.0, chia trễ 100.0)        | VIII.1, VIII.6      | [ĐÃ SỬA - nạp SLA & inf]      |
|                          | - 13.3 (MỚI): Magic weights (alpha/beta/gamma)        | VIII.1, X           | [GIỮ NGUYÊN - Hyperparameter] |
|                          | - 13.4 (MỚI): Silent Guessing candidate_paths[0]      | VIII.2, VIII.6      | [ĐÃ SỬA - Fail-Fast KeyError] |
|                          | - 6.9 (MỚI): Silent Fallback ngầm biến KeyError thành | VIII.2, VIII.6, X.3 | [ĐÃ SỬA - Fail-Fast KeyError] |
|                          |   Dead Code che giấu active_path_id không tồn tại     | XII.1               |                               |
|                          | - 6.10 (MỚI): Tính restore_trigger_bw theo tuyến phụ  | I, VII, XI.2        | [ĐÃ SỬA - Tính theo default]  |
|                          |   gây Route Flapping hoặc Kẹt tuyến vĩnh viễn         |                     |                               |
|                          | - 6.11 (MỚI): Cắt cụt min(1.0) làm mất khả năng      | II, VIII.3          | [ĐÃ SỬA - Hệ số phạt quá tải] |
|                          |   phân biệt quá tải trong hàm Cost                    |                     |                               |
|                          | - 6.12 (MỚI): Đoán mò sorted_paths[0] khi nạp capacity| VIII.2, VIII.6      | [ĐÃ SỬA - Fail-Fast KeyError] |
|                          | - 6.13 (MỚI): set_threshold_ratio nuốt lỗi im lặng    | VIII.2, VIII.8, VII | [ĐÃ SỬA - Check Hysteresis]   |
|                          |   và nguy cơ phá vỡ Hysteresis (Surge < Restore)      |                     |                               |
|                          | - 6.14 (MỚI): Bỏ qua live latency_ms trong hàm Cost   | II, V, VIII.3       | [ĐÃ SỬA - Ưu tiên live probe] |
|                          | - 6.15 (MỚI): dict.get("capacity_mbps", 0) che giấu   | VIII.1, VIII.8, X.2 | [ĐÃ SỬA - Fail-Fast KeyError] |
|                          |   lỗi thiếu metadata của Candidate Path               |                     |                               |
|                          | - 6.16 (MỚI): Fallback ngầm về (0.5, 0.3, 0.2)        | VIII.2, VIII.8      | [ĐÃ SỬA - Ném ValueError]     |
|                          | - 6.17 (MỚI): Thiếu kiểm tra bắt buộc candidate path_id| X.2, VIII.8         | [ĐÃ SỬA - Bắt buộc path_id]   |
|                          | - 6.18 (MỚI): Lệch cấu trúc hợp đồng trả về           | IX.2                | [ĐÃ SỬA - Chuẩn hóa target_path_id] |
|                          |   (target_path vs target_path_id gây crash KeyError)  |                     |                                     |
|                          | - 6.19 (MỚI): Tàn dư Multi-WAN Domain Framing         | XI.5                | [ĐÃ SỬA - Graph-Agnostic Dijkstra]  |
|                          | - 6.20 (MỚI): Rủi ro nạp Singleton lúc Import-time    | IX.1                | [ĐÃ SỬA - Lazy Proxy Singleton]     |
|                          | - 6.21 (MỚI): AttributeError khi metadata là None     | IX.2, VIII.2        | [ĐÃ SỬA - Safe fallback dict]       |
|                          | - 6.22 (MỚI): Thiếu Hysteresis check trong __init__   | VII, VIII.2         | [ĐÃ SỬA - Validate Hysteresis]      |
|                          | - 6.23 (MỚI): Rủi ro Polymorphism khi tra live_metrics| IX.3                | [ĐÃ SỬA - Hỗ trợ int & str key]     |
|                          | - 6.24 (MỚI): Bỏ sót cap <= 0 và REROUTE sang Cost=inf| VIII.2, X.3         | [ĐÃ SỬA - Chặn cap<=0 & Cost=inf]   |
|                          | - 6.25 (MỚI): Race Condition đa luồng trong Proxy     | IX.1                | [ĐÃ SỬA - Double-Checked Lock]      |
|                          | - 6.26 (MỚI): RESTORE thiếu target_capacity_mbps     | IX.2                | [ĐÃ SỬA - Bổ sung target_capacity]  |
|                          | - 6.27 (MỚI): Tàn dư số tĩnh 85% trong Docstring      | VIII.1, XII.1       | [ĐÃ SỬA - Docstring động chuẩn hóa] |
|                          | - 6.28 (MỚI): Thiếu target_capacity_mbps nhánh NONE   | IX.2                | [ĐÃ SỬA - Đồng bộ 100% contract]    |
|                          | - 6.29 (MỚI): Thiếu kiểm tra capacity_mbps <= 0       | VIII.2, X.3         | [ĐÃ SỬA - Fail-Fast ValueError]     |
|                          |   trong hàm khởi tạo __init__                         |                     |                                     |
|                          | - 6.30 (MỚI): Cắt cụt trễ min(1.0) khi vượt SLA       | II, VIII.3          | [ĐÃ SỬA - Hệ số phạt vượt trần SLA] |
|                          | - 6.31 (MỚI): Thiếu kiểm tra băng thông âm đầu vào    | VIII.2              | [ĐÃ SỬA - Chặn băng thông âm]       |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/config/       | - 9.1: Giả mạo switch s3 thành firewall, s5 thành lb  | II                  | [CHƯA SỬA - metadata còn giữ] |
| topology_metadata.json   |                                                       |                     |                               |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/utils/        | - 14.1: Dùng .lstrip("s") lọc tiền tố giòn            | XI.6                | [CHƯA SỬA]                    |
| topology_validator.py    | - 14.2: Chưa tích hợp vào startup lifespan            | X, VIII             | [CHƯA SỬA - chưa chạy tự động]|
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| Toàn bộ Tầng 2           | - 15.1: Dùng print() thay vì structured logger        | VIII.7              | [CHƯA SỬA]                    |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
```

---

## PHẦN CHI TIẾT: CÁC LỖI & PHÂN TÍCH KỸ THUẬT THEO TRÌNH TỰ 9 BƯỚC

---

### BƯỚC 1: [backend_ai/config/topology_metadata.json](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json) [MIỄN TRỪ - GIỮ CHO UI PRESENTATION (Principle II Tagged)]
> **Vai trò:** Nguồn chân lý dữ liệu cấu hình duy nhất (Single Source of Truth - SSOT) cho toàn bộ hệ thống.

#### 1.1. Vi phạm Principle II: Giả Mạo Năng Lực Switch OpenFlow (Firewall, Load Balancer)
* **Vị trí vi phạm:** [topology_metadata.json#L73-L80, L90-L96](file:///home/pbl4/PBL4/backend_ai/config/topology_metadata.json#L73-L80)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn cấu hình vi phạm:**
  ```json
  "3": {
    "dpid": "0000000000000003",
    "label": "Firewall Gateway",
    "sublabel": "Security S3",
    "type": "firewall",
    "zone": "DMZ",
    "tier": 3,
    "is_critical": true
  },
  "5": {
    "dpid": "0000000000000005",
    "label": "Load Balancer",
    "sublabel": "Reverse Proxy S5",
    "type": "lb",
    "zone": "DMZ",
    "tier": 5
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong mạng Mininet thực nghiệm (`network/topo_v1.py`), switch `s3` và switch `s5` chỉ là các **OpenFlow Switch OVS L2/L3 thông thường** chạy trên nhân Linux kernel. Chúng hoàn toàn không có tính năng kiểm tra trạng thái gói tin chuyên sâu (Stateful Inspection) của Tường lửa Firewall, cũng không có module Reverse Proxy cân bằng tải phần cứng (Load Balancer).
  * Việc metadata gán nhãn `"type": "firewall"` và `"type": "lb"` là tàn dư từ lần chuẩn bị báo cáo ý tưởng để "vẽ giao diện cho đẹp và đa dạng loại thiết bị". Điều này vi phạm trực tiếp **Principle II (Device Capability Discipline - NON-NEGOTIABLE)**: *Cấm tuyệt đối việc giả định hoặc gán nhãn sai lệch chức năng phần cứng của các OpenFlow switch*.
* **Phương án khắc phục [MIỄN TRỪ - GIỮ CHO UI PRESENTATION (Principle II Tagged)]:** Điều chỉnh lại kiểu thiết bị của `s3` và `s5` trong metadata về đúng bản chất: `"type": "switch"` (kèm nhãn ghi chú vai trò phân vùng mạng: "DMZ Access Switch" / "Inspection Switch").

---

### BƯỚC 2: [backend_ai/utils/topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
> **Vai trò:** Cổng kiểm soát thẩm định tính toàn vẹn và bảo mật của đồ thị mạng (Runtime Gatekeeper).

#### 2.1. Vi phạm Principle XI.6: Lọc Tiền Tố Giòn Bằng `.lstrip("s")`
* **Vị trí vi phạm:** [topology_validator.py#L263-L264, L466, L470](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L263-L264)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  att_sw_str = str(dev_v["attached_switch"]).strip()
  att_sw_id = att_sw_str.lstrip("s")
  ...
  src_str = str(lk.get("src", "")).strip().lstrip("s")
  dst_str = str(lk.get("dst", "")).strip().lstrip("s")
  ```
* **Phân tích kỹ thuật & Hậu quả:** Dùng `.lstrip("s")` làm biến dạng các tên switch không theo quy ước đặt tên `s1, s2` đơn thuần. Ví dụ: switch `spine1` sẽ bị cắt cụt thành `pine1`, `sw1` thành `w1`, `south_gw` thành `outh_gw`. Điều này vi phạm nguyên tắc bất khả tri về tên thiết bị trong `agent_mistakes_anti_patterns_audit.md` (Mục 2).
* **Phương án khắc phục:** Sử dụng hàm canonical ID parser an toàn (chỉ bóc tách khi chuỗi có dạng biểu thức chính quy `^s\d+$`, hoặc tra cứu trực tiếp theo khóa dictionary mà không cắt tỉa chuỗi tùy tiện).

#### 2.2. Vi phạm Principle X & VIII: Chưa Tích Hợp Vào Khởi Động Hệ Thống
* **Vị trí vi phạm:** [backend_ai/main.py#L23-L29](file:///home/pbl4/PBL4/backend_ai/main.py#L23-L29)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Validator đã được xây dựng hoàn chỉnh 13 định luật đồ thị nhưng hoàn toàn chưa được gọi trong `lifespan` của ứng dụng. Nếu tệp `topology_metadata.json` bị cấu hình sai, hệ thống vẫn khởi động bình thường và chỉ văng lỗi ngẫu nhiên giữa chừng khi client gọi API.
* **Phương án khắc phục:** Tích hợp hàm `validate_topology_metadata()` vào đầu `lifespan` của `main.py` để ném lỗi Fail-Fast chặn server ngay lập tức nếu metadata không hợp lệ.

---


#### 2.3. Vi phạm Principle X & VIII.2: Bỏ Sót Thẩm Định Bắt Buộc `policy_thresholds` và `zones`, Tạo An Toàn Giả Tạo
* **Vị trí vi phạm:** [topology_validator.py#L150-L195](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L150-L195)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  # 3. Thẩm định Policy Thresholds (nếu có)
  if policy_thresholds:
      cong = policy_thresholds.get("congestion_ratio")
      ...
  # 3.1 Thẩm định Khối Zones bắt buộc (Mục 2.5)
  if zones:
      ...
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong `topology_validator.py`, khối `policy_thresholds` và `zones` bị bọc trong câu lệnh điều kiện `if policy_thresholds:` và `if zones:` (xem như tùy chọn / optional).
  * Nếu một tệp `topology_metadata.json` bị mất hoặc thiếu hai khối này, hàm `validate_topology_metadata()` vẫn trả về `is_valid: True (0 lỗi)`, tạo ra cảm giác an toàn giả tạo (False Sense of Security).
  * Tuy nhiên, ngay khi hệ thống khởi động, `topology_service.py` (L120) và `policy.py` (L48) sẽ lập tức quăng lỗi `KeyError` làm sập toàn bộ backend.
* **Phương án khắc phục:** Đã bổ sung `policy_thresholds` và `zones` vào danh sách `required_root_keys`. Gatekeeper fail-fast ngay lập tức nếu thiếu một trong hai khối này, đồng thời xác thực cấu trúc con (định dạng dictionary không rỗng, kiểm tra `congestion_ratio`, `restore_ratio` và ràng buộc ngưỡng AI $0 < \text{restore} < \text{congestion} \le 1.0$).

#### 2.4. Vi phạm Principle XII.2 & II: Cấu Trúc Dữ Liệu Mồ Côi `connected_nodes` & Bỏ Sót Kiểm Tra Switch Cô Lập
* **Vị trí vi phạm:** [topology_validator.py#L356, L477-L478, L510-L514](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L510-L514)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  connected_nodes = set()
  ...
  connected_nodes.add(u_id)
  connected_nodes.add(v_id)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Tập hợp `connected_nodes` được khởi tạo và ghi nhận các node có trong `links` nhưng hoàn toàn không bao giờ được đọc ở bất kỳ đâu trong file (vi phạm **Principle XII.2**: Cấm duy trì cấu trúc dữ liệu mồ côi).
  * Hậu quả nghiêm trọng hơn là hệ thống bỏ sót hoàn toàn khâu kiểm tra Switch cô lập: Nếu một switch `s99` được khai báo trong `devices` nhưng không nối với bất kỳ sợi cáp nào trong `links`, Validator hoàn toàn không phát hiện ra, vi phạm **Principle II (Topology Truthfulness)**.
* **Phương án khắc phục:** Đã tận dụng `connected_nodes` trong Invariant 6 để duyệt kiểm tra toàn bộ tập `switches`. Báo lỗi ngay lập tức nếu phát hiện switch nào không có mặt trong `connected_nodes` (`errors.append(f"Switch '{sw}' bị cô lập hoàn toàn: không có liên kết nào trong 'links'!")`), vừa loại bỏ cấu trúc mồ côi (Principle XII.2) vừa đảm bảo tính toàn vẹn liên thông đồ thị (Principle II).

#### 2.5. Vi phạm Principle XII.1 & XII.2: Biến Regex Toàn Cục Không Sử Dụng (`BW_REGEX`, `DELAY_REGEX`)
* **Vị trí vi phạm:** [topology_validator.py#L19-L20, L80-L135](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L19-L20)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  BW_REGEX = re.compile(r"^[0-9]+(\.[0-9]+)?\s*(M|G|Mbps|Gbps)?$", re.IGNORECASE)
  DELAY_REGEX = re.compile(r"^[0-9]+(\.[0-9]+)?\s*(ms|s)?$", re.IGNORECASE)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Hai regex này được khai báo ở đầu file nhưng các hàm `parse_bandwidth_mbps` và `parse_delay_ms` bên dưới lại parse bằng logic chuỗi riêng biệt, khiến hai biến này trở thành dead code mồ côi (vi phạm **Principle XII**).
* **Phương án khắc phục:** Đã tích hợp `BW_REGEX` và `DELAY_REGEX` trực tiếp vào hàm `parse_bandwidth_mbps` và `parse_delay_ms` để xác thực định dạng chuỗi trước khi bóc tách, fail-fast ngay lập tức nếu chuỗi sai định dạng hoặc chứa ký tự bất hợp lệ.

#### 2.6. Vi phạm Principle II & VIII.2: Bỏ Sót Kiểm Tra Host Cô Lập Cáp Vật Lý (Silent Bypass Invariant 6 & 7)
* **Vị trí vi phạm:** [topology_validator.py#L523-L529](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L523-L529)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  # Invariant 6:
  for h in hosts:
      dev_h = devices.get(h, {})
      att_sw = dev_h.get("attached_switch")
      if h not in host_connected_to_switch and not att_sw:
          errors.append(f"Host '{h}' bị cô lập hoàn toàn: không có liên kết nào nối tới switch!")
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Giả sử một host khai báo `"attached_switch": "1"`, nhưng trong mảng `links` lại hoàn toàn không có sợi cáp nào cắm vào host này.
  * Vì host có khai báo `attached_switch` nên điều kiện `and not att_sw` trả về `False` $\rightarrow$ Invariant 6 không bắt lỗi.
  * Trong khi đó Invariant 7 chỉ kiểm tra khi `host_in_links` có phần tử $\rightarrow$ Không có link thì Invariant 7 cũng bỏ qua!
  * **Hậu quả:** Host không hề có sợi cáp vật lý nào trong mạng Mininet nhưng Validator vẫn cho là hợp lệ 100%, vi phạm **Principle II (Topology Truthfulness)** và che giấu lỗi cấu hình sai theo **Principle VIII.2**.
* **Phương án khắc phục:** Đã loại bỏ hoàn toàn điều kiện che giấu lỗi `and not att_sw`. Bắt buộc mọi host trong `hosts` phải có mặt trong `host_connected_to_switch` (phải có liên kết thực tế trong `links` nối tới switch), nếu không sẽ bị ném lỗi fail-fast ngay lập tức.

#### 2.7. Vi phạm Principle VIII.2: Bỏ Qua Kiểm Tra `default_route` Khi Switch Không Khai Báo `gateway_ip`
* **Vị trí vi phạm:** [topology_validator.py#L346-L355](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L346-L355)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  sw_key, sw_device = resolve_switch_device(dev_v.get("attached_switch", ""), devices)
  if sw_device:
      sw_gw = sw_device.get("gateway_ip")
      if sw_gw and str(sw_gw).strip().split("/")[0] != def_route_str:
          errors.append(...)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nếu một host khai báo `"default_route": "10.0.1.1"` trỏ về switch đính kèm, nhưng switch đó lại không hề được cấu hình `"gateway_ip"` (`sw_gw is None`), khối `if sw_gw:` sẽ âm thầm bỏ qua mà không cảnh báo, dẫn đến việc cấu hình default gateway ảo không thể định tuyến được trong mạng thực tế.
* **Phương án khắc phục:** Đã bổ sung nhánh kiểm tra `if not sw_gw:`: Báo lỗi ngay lập tức nếu host có `default_route` nhưng switch đính kèm chưa cấu hình `gateway_ip` (`Host '{dev_id}' khai báo default_route nhưng switch '{sw_key}' chưa cấu hình gateway_ip!`).

#### 2.8. Vi phạm Principle VIII.1 & VIII.8: `parse_bandwidth_mbps` Bỏ Sót Kiểm Tra Giá Trị Chuỗi `<= 0` (`-100M`, `0M`)
* **Vị trí vi phạm:** [topology_validator.py#L73-L105](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L73-L105)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if isinstance(val, (int, float)):
      if val <= 0:
          raise ValueError(f"Băng thông phải lớn hơn 0, nhận được: {val}")
      return float(val)
  ...
  if val_str.endswith("MBPS") or val_str.endswith("M"):
      num_part = val_str.replace("MBPS", "").replace("M", "").strip()
      return float(num_part) # Không kiểm tra <= 0
  ```
* **Phân tích kỹ thuật & Hậu quả:** Điều kiện `val <= 0` chỉ kiểm tra cho trường hợp `int/float`. Khi truyền vào chuỗi như `"-100M"` hoặc `"0M"`, hàm trả về `-100.0` hoặc `0.0` mà không hề ném `ValueError`, cho phép băng thông âm hoặc bằng 0 lọt lưới vào hệ thống.
* **Phương án khắc phục:** Áp dụng `BW_REGEX` chặn tiền tố âm, đồng thời đặt chốt chặn cuối `if result <= 0: raise ValueError(...)` áp dụng cho mọi kiểu dữ liệu trước khi trả về.

#### 2.9. Vi phạm Principle X.2 & Anti-Pattern Mục 3: Bẫy Chắp Vá "Or-Fallback" Tên Trường Băng Thông (`capacity` or `bandwidth`)
* **Vị trí vi phạm:** [topology_validator.py#L525-L538](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L525-L538)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  raw_bw = lk.get("capacity") or lk.get("bandwidth")
  ```
* **Phân tích kỹ thuật & Hậu quả:** Vi phạm quy tắc SSOT (Principle X.2): Thông số dung lượng trên đường truyền Switch Link phải nhất quán duy nhất là `"capacity"`, trong khi card mạng Host là `"bandwidth"`. Việc viết `lk.get("capacity") or lk.get("bandwidth")` là bẫy chắp vá "Defensive Or-Fallback Trap", dung túng cho việc cấu hình sai tên trường giữa link và host.
* **Phương án khắc phục:** Đã thống nhất bắt buộc trường `"capacity"` trên mảng `links`. Nếu thiếu `"capacity"`, ném lỗi trực tiếp (`thiếu thông số băng thông 'capacity'`). Đồng thời cấm tuyệt đối việc sử dụng trường `"bandwidth"` trên `links` (`TUYỆT ĐỐI CẤM trường 'bandwidth' trên 'links' (chỉ dùng cho Host NIC); phải dùng 'capacity' theo Principle X.2`).

#### 2.10. Vi phạm Principle XI.6: Biểu Thức Chính Quy `CIDR_IP_REGEX` Cứng Nhắc Giới Hạn Subnet Mask
* **Vị trí vi phạm:** [topology_validator.py#L16](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L16)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  CIDR_IP_REGEX = re.compile(r"^(\d{1,3}\.){3}\d{1,3}/(8|16|24|28|30|32)$")
  ```
* **Phân tích kỹ thuật & Hậu quả:** Regex chỉ cho phép 6 subnet mask cố định `(8|16|24|28|30|32)`. Nếu topology sử dụng các subnet phổ biến khác trong thực tế như `/29` (cụm DMZ 8 IP), `/27`, `/26`, `/25`, `/22`, Validator sẽ báo lỗi sai.
* **Phương án khắc phục:** Đã mở rộng regex để chấp nhận mọi tiền tố CIDR hợp lệ từ 1 đến 32: `^(\d{1,3}\.){3}\d{1,3}/(?:[1-9]|[12]\d|3[0-2])$`.

#### 2.11. Vi phạm Principle II: Thiếu Kiểm Tra Tính Hợp Lệ Của Thuộc Tính `type` Trên Thiết Bị 
* **Vị trí vi phạm:** [topology_validator.py#L22-L34, L295-L305, L400-L412](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L22-L34)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Validator chỉ kiểm tra trường `"type"` là chuỗi không rỗng, nhưng không kiểm tra tập giá trị hợp lệ. Do đó, các nhãn thiết bị ảo tưởng như `"type": "firewall"`, `"type": "lb"` (đã bị cấm trong Principle II) vẫn được Validator chấp nhận mà không cảnh báo.
* **Phương án khắc phục:** Đã định nghĩa tập `ALLOWED_SWITCH_TYPES` hợp lệ cho Switch (`switch`, `core`, `wan`, `edge`, `access`, `aggregation`, `leaf`, `spine`, `gateway`, `router`, kèm nhãn miễn trừ hiển thị NOC `firewall`, `lb` theo Principle II & XIII) và `ALLOWED_HOST_TYPES` cho Endpoint (`host`, `server`, `cloud`, `client`, `endpoint`, `workstation`). Gatekeeper fail-fast ném lỗi nếu xuất hiện nhãn không thuộc danh mục hợp lệ.

#### 2.12. Vi phạm Principle IX.3 & XI: Tra Cứu Node Trong `links` Chưa Đồng Bộ Tính Đa Hình
* **Vị trí vi phạm:** [topology_validator.py#L70-L75, L460-L485](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L460-L485)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if u_id not in devices:
      errors.append(f"Liên kết thứ {idx}: Thiết bị nguồn 'src': '{u_id}' không tồn tại trong 'devices'.")
  if v_id not in devices:
      errors.append(f"Liên kết thứ {idx}: Thiết bị đích 'dst': '{v_id}' không tồn tại trong 'devices'.")
  ```
* **Phân tích kỹ thuật & Hậu quả:** Trong khi trường `attached_switch` của Host đã được hỗ trợ hàm `resolve_switch_device()` để nhận diện cả `"1"` lẫn `"s1"`, thì ở mảng `links`, `u_id` và `v_id` vẫn đang kiểm tra cứng `u_id not in devices`. Nếu trong `devices` đặt key là `"1"` mà trong `links` cấu hình `"src": "s1"`, Validator sẽ báo lỗi không tìm thấy thiết bị nguồn.
* **Phương án khắc phục:** Đã đồng bộ cơ chế phân giải định danh node trong `links` thông qua `resolve_node_device()`, chuẩn hóa đa hình `u_id` và `v_id` về canonical key trong `devices`. Đồng thời phát hiện chính xác các vòng lặp tự thân đa hình chéo như `src: "1"` và `dst: "s1"`.

#### 2.13. Vi phạm Principle IX.3: Nguy Cơ False Positive Ở Invariant 7 Do So Sánh Lệch Kiểu (`src_p == att_port`)
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if (match_switch_id(src_val, att_sw) and str(dst_val) == h and src_p == att_port) or \
     (match_switch_id(dst_val, att_sw) and str(src_val) == h and dst_p == att_port):
  ```
* **Phân tích kỹ thuật & Hậu quả:** `att_port` đã được kiểm tra là số nguyên `int` ở dòng 378, nhưng `src_p = lk.get("src_port")` lấy trực tiếp từ dictionary. Nếu trong JSON hoặc khi viết test nhanh cấu hình `"src_port": "2"` (chuỗi), thì trong Python `"2" == 2` sẽ trả về `False`. Hệ thống sẽ báo lỗi oan (False Positive): *"Bất đồng bộ cổng host..."*.
* **Phương án khắc phục:** Đã chuẩn hóa ép kiểu số nguyên an toàn trước khi so khớp: ép kiểu `src_p_int` và `dst_p_int` sang `int` khi hợp lệ để so khớp với `att_port_int`.

#### 2.14. Vi phạm Principle VIII.2 & X.3: Lỗ Hổng Silent Bypass Kiểm Tra Zone Khi Tập `zones` Rỗng
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if "zone" in dev_v and isinstance(dev_v["zone"], str) and zones and dev_v["zone"] not in zones:
      errors.append(...)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Điều kiện `and zones` (nếu `zones` rỗng `{}` thì `bool(zones)` là `False`). Khi đó, biểu thức `dev_v["zone"] not in zones` bị bỏ qua hoàn toàn. Nếu metadata có `zones: {}` hoặc ở chế độ test, thiết bị khai báo `zone: "KHONG_TON_TAI"` sẽ lọt lưới mà không bị báo lỗi.
* **Phương án khắc phục:** Đã loại bỏ điều kiện ngầm `and zones`. Khi `"zones"` xuất hiện trong topology metadata hoặc khi kích hoạt `require_orchestration_profiles`, bất kỳ switch/host nào khai báo `zone` không nằm trong `zones` đều lập tức bị bắt lỗi.

#### 2.15. Vi phạm Principle VIII.1 & II: Trùng Lặp Địa Chỉ IP Bị Lọt Lưới Do So Sánh Cả Chuỗi Subnet Mask
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  raw_ip = str(dev_v["ip"]).strip()
  ...
  elif raw_ip in ip_set:
      errors.append(f"Trùng lặp địa chỉ IP giữa các host: '{raw_ip}'...")
  else:
      ip_set.add(raw_ip)
  ```
* **Phân tích kỹ thuật & Hậu quả:** `ip_set` lưu cả chuỗi CIDR. Giả sử có 2 host vô tình bị cấu hình trùng IP nhưng khác mask: Host A là `"10.0.1.10/24"`, Host B là `"10.0.1.10/16"`. Vì hai chuỗi khác nhau, `raw_ip in ip_set` trả về `False`! Hai host trùng địa chỉ IP vật lý trên cùng mạng sẽ không bị bắt lỗi, gây xung đột IP/ARP khi vận hành.
* **Phương án khắc phục:** Đã bóc tách địa chỉ IP thuần túy (`raw_ip.split("/")[0].strip()`) và chuẩn hóa qua `ipaddress.ip_interface(raw_ip).ip` trước khi kiểm tra trùng lặp trong `host_ip_set`.

#### 2.16. Vi phạm Principle II & VIII.1: Chưa Kiểm Tra Xung Đột IP Giữa `gateway_ip` Của Switch Và `ip` Của Host
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** `ip_set` trước đây chỉ thu thập IP của các Host. Nếu Switch 1 có `gateway_ip = "10.0.1.1"`, và có một Host bất kỳ cũng đặt IP là `"10.0.1.1/24"`, validator trước đây không phát hiện ra vụ tranh chấp IP (IP conflict/ARP race condition) nghiêm trọng này.
* **Phương án khắc phục:** Đã xây dựng `switch_gw_ips` và `host_ip_set`, xác thực đối chiếu chéo giữa Host IP và Switch Gateway IP để ngăn chặn xung đột IP, đồng thời hỗ trợ đầy đủ kiến trúc anycast / distributed gateway trên nhiều switch mà không gây false positive.

#### 2.17. Vi phạm Principle II: Regex IPv4 Và CIDR Cho Phép Octet Vượt Quá 255 (Ví Dụ: `999.999.999.999`)
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  CIDR_IP_REGEX = re.compile(r"^(\d{1,3}\.){3}\d{1,3}/(?:[1-9]|[12]\d|3[0-2])$")
  IPV4_REGEX = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")
  ```
* **Phân tích kỹ thuật & Hậu quả:** `\d{1,3}` khớp với bất kỳ số nào từ 0 đến 999. Do đó các địa chỉ sai chuẩn RFC 791 như `300.1.1.1` hay `999.888.777.666/24` vẫn vượt qua được kiểm tra regex này.
* **Phương án khắc phục:** Đã bổ sung 2 hàm kiểm tra chuẩn `validate_ipv4_format()` và `validate_ipv4_cidr_format()` tích hợp `ipaddress.IPv4Address()` và `ipaddress.IPv4Interface()`, ném lỗi chuẩn xác khi phát hiện octet vượt quá 255 hoặc định dạng không hợp lệ.

#### 2.18. Vi phạm Principle XI.1 & Invariant 9: Bỏ Quên Kiểm Tra Cổng OpenFlow Bảo Lưu (`OFPP_RESERVED`) Trên `attached_port` Của Host
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if "attached_port" not in dev_v:
      errors.append(...)
  elif not isinstance(dev_v["attached_port"], int) or dev_v["attached_port"] < 1:
      errors.append(...)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Với Switch trong `links`, validator chặn dải cổng $1 \le \text{port} \le 65279$. Tuy nhiên, trên Host, thuộc tính `attached_port` chính là cổng vật lý trên switch mà host đó cắm vào, nhưng ở đây lại chỉ kiểm tra `< 1`. Nếu ai đó đặt `attached_port: 65534` (cổng `OFPP_LOCAL` của OpenFlow) hoặc `70000`, validator trên khối `devices` sẽ không bắt được, gây lỗi xung đột interface khi Mininet tạo link.
* **Phương án khắc phục:** Đã chuẩn hóa bắt buộc `1 <= dev_v["attached_port"] <= 65279` và chặn đứng mọi cổng bảo lưu OpenFlow (`OFPP_RESERVED` $\ge 65280$).

#### 2.19. Vi phạm Principle VIII: Bẫy Ép Kiểu Ngầm Định Của Python (`isinstance(True, int) == True`)
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  # Ví dụ dòng 292:
  elif not isinstance(dev_v["tier"], int) or dev_v["tier"] < 1: ...
  # Dòng 544:
  if int(raw_queue) <= 0: ...
  ```
* **Phân tích kỹ thuật & Hậu quả:** Trong Python, `bool` là lớp con của `int` (`isinstance(True, int)` trả về `True` và `int(True) == 1`). Nếu trong JSON ai đó vô tình viết `"max_queue_size": true` hoặc `"tier": true`, phép kiểm tra `isinstance(..., int)` và `<= 0` sẽ bị lọt lưới.
* **Phương án khắc phục:** Đã bổ sung kiểm tra loại trừ boolean tường minh (`isinstance(..., bool)`) trên toàn bộ các thuộc tính số nguyên và số thực: `tier`, `attached_port`, `max_queue_size`, `order`, `link_ports`, `policy_thresholds`, `parse_bandwidth_mbps` và `parse_delay_ms`.

#### 2.20. Vi phạm Principle II: Chưa Kiểm Tra Tính Hợp Lệ Về Mặt Định Tuyến Giữa Host IP Và Default Gateway
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Validator trước đây chỉ so sánh xem chuỗi `default_route` có bằng với chuỗi `gateway_ip` của switch hay không. Nếu Host có IP là `10.0.3.20/24` nhưng switch lại cấu hình gateway là `192.168.1.1`, thì dù hai bên có khai báo khớp chuỗi `192.168.1.1`, Host này về nguyên lý mạng TCP/IP không thể nào giao tiếp được với gateway vì khác subnet (ARP không tới được, Linux kernel báo `Network is unreachable`).
* **Phương án khắc phục:** Đã dùng `ipaddress.ip_interface(raw_ip).network` để kiểm tra tính toàn vẹn subnet; bắt buộc `default_route` phải nằm trong subnet của host, đồng thời cấm trùng với Network Address hoặc Broadcast Address.

#### 2.21. Vi phạm Principle II & Invariant Đồ Thị SDN: Chưa Cấm Tường Minh Liên Kết Trực Tiếp Giữa Host Với Host
* **Vị trí vi phạm:** [topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Trong SDN OpenFlow, toàn bộ Host bắt buộc phải nối vào Switch để Controller kiểm soát luồng. Nếu topology khai báo liên kết trực tiếp giữa hai host (`h1` nối thẳng `h2`), validator trước đây chỉ phát hiện nếu host đó không nối tới switch nào. Nhưng nếu `h1` vừa nối switch vừa nối `h2`, liên kết `h1 <-> h2` sẽ không hề bị ngăn chặn, tạo ra luồng lưu lượng ngầm nằm ngoài tầm kiểm soát của SDN Controller.
* **Phương án khắc phục:** Đã bổ sung kiểm tra Invariant đồ thị SDN: cấm tuyệt đối liên kết có cả hai đầu mút đều là Host (`if u_id in hosts and v_id in hosts: errors.append(...)`).

---

### BƯỚC 3: [backend_ai/schemas.py](file:///home/pbl4/PBL4/backend_ai/schemas.py)
> **Vai trò:** Hợp đồng giao tiếp dữ liệu chuẩn hóa (Data Contracts) giữa SDN Controller, AI Middleware và Web NOC.

#### 3.1. Vi phạm Principle VIII.2 & VIII.8: Giá Trị Default Ngầm Che Giấu Thiếu Dữ Liệu
* **Vị trí vi phạm:** [schemas.py#L12-L15](file:///home/pbl4/PBL4/backend_ai/schemas.py#L12-L15) và [schemas.py#L130-L131](file:///home/pbl4/PBL4/backend_ai/schemas.py#L130-L131)
* **Trạng thái:** `done`
* **Đoạn mã vi phạm:**
  ```python
  class TelemetryData(BaseModel):
      dpid: str = Field(default="1", description="Switch Datapath ID")
      bandwidth_mbps: float = Field(..., description="Băng thông tức thời hiện tại (Mbps)")
      latency_ms: float = Field(default=12.0, description="Độ trễ phản hồi (ms)")
      packet_loss: float = Field(default=0.01, description="Tỷ lệ mất gói (0.0 - 1.0)")
  ...
  class TopologyLink(BaseModel):
      capacity: str = "100M"
      delay: Optional[str] = "1ms"
  ```
* **Phân tích kỹ thuật & Hậu quả:** Việc gán giá trị mặc định `latency_ms = 12.0` và `packet_loss = 0.01` là hình thức Silent Fallback ngầm: nếu client gửi thiếu trường dữ liệu đo đạc, Pydantic tự động điền giá trị giả thay vì báo lỗi thiếu dữ liệu.
* **Phương án khắc phục:** Xóa bỏ toàn bộ các giá trị gán ngầm định cho các chỉ số đo lường; bắt buộc phải truyền dữ liệu thật hoặc đặt `Optional[float] = None` kèm kiểm tra tường minh.

#### 3.2. Vi phạm Principle VIII.1 & VIII.3: Hardcode Điểm Tin Cậy AI (`confidence_score = 0.95`)
* **Vị trí vi phạm:** [schemas.py#L47](file:///home/pbl4/PBL4/backend_ai/schemas.py#L47)
* **Trạng thái:** 'done`
* **Đoạn mã vi phạm:** `confidence_score: float = 0.95`
* **Phân tích kỹ thuật & Hậu quả:** Cho dù mô hình AI thật sự chạy, hay đang chạy heuristic đoán mò, hoặc dữ liệu lịch sử quá ngắn, API luôn trả về 95% độ tin cậy cố định. Đây là dữ liệu giả lập che giấu độ bất định thực tế của mô hình toán.
* **Phương án khắc phục:** `confidence_score` phải được tính toán động dựa trên độ lệch chuẩn hoặc sai số kiểm định. Nếu chạy Heuristic, điểm tin cậy phải giảm xuống hoặc trả về `None`.

#### 3.3. Vi phạm Principle II & VIII.1: Bỏ Sót Tuyến WAN1 Trong Schema Response
* **Vị trí vi phạm:** [schemas.py#L71-L90](file:///home/pbl4/PBL4/backend_ai/schemas.py#L71-L90)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Đã thay thế hai trường nhị phân cũ (`primary_capacity_mbps` / `backup_capacity_mbps`) bằng danh sách `available_paths: List[PathInfo]`, phản ánh đầy đủ mọi tuyến trung chuyển khám phá từ đồ thị mạng.

#### 3.4. Vi phạm Principle II: Chú Thích Cũ Về Firewall / Load Balancer
* **Vị trí vi phạm:** [schemas.py#L111](file:///home/pbl4/PBL4/backend_ai/schemas.py#L111)
* **Trạng thái:** `[done]`
* **Đoạn mã vi phạm:** `type: str = "switch" # host | switch | core | firewall | lb | server | wan`
* **Phân tích kỹ thuật:** Comment hướng dẫn kiểu thiết bị vẫn còn lưu lại các kiểu phần cứng ảo tưởng (`firewall`, `lb`). Cần dọn sạch để tránh gây hiểu lầm cho các lập trình viên hoặc AI Agent khác.

---


#### 3.5. Vi phạm Principle VIII.2 & VIII.8: Rủi Ro Che Giấu Thiếu Thuộc Tính Trong `TopFlowInfo` & `TopologyNode`
* **Vị trí vi phạm:** [schemas.py#L56-L65](file:///home/pbl4/PBL4/backend_ai/schemas.py#L56-L65) và [schemas.py#L110-L125](file:///home/pbl4/PBL4/backend_ai/schemas.py#L110-L125)
* **Trạng thái:** `[done]`
* **Đoạn mã vi phạm:**
  ```python
  class TopFlowInfo(BaseModel):
      ...
      protocol: str = "TCP"             # Mặc định ngầm TCP!
      dst_port: Optional[Any] = 0        # Mặc định ngầm 0!
      in_port: Optional[Any] = 0         # Mặc định ngầm 0!
      bandwidth_mbps: float = 0.0
      priority: int = 100               # Mặc định ngầm 100!

  class TopologyNode(BaseModel):
      ...
      type: str = "switch"              # Mặc định ngầm switch!
      zone: str = "UNASSIGNED"          # Mặc định ngầm UNASSIGNED!
      tier: Optional[int] = 1           # Mặc định ngầm tier 1!
      status: str = "online"            # Mặc định ngầm online!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Nếu Ryu Controller gửi dữ liệu thống kê luồng flow stats bị thiếu thông tin hoặc `topology_metadata.json` khai báo thiếu thiết bị, Pydantic Schema sẽ tự động gán nhãn giả lập (`"switch"`, `"UNASSIGNED"`, `"TCP"`, `priority=100`), che giấu hoàn toàn các vi phạm cấu hình và làm sai lệch nguồn chân lý duy nhất (SSOT) quy định tại **Principle X**.
  * Việc dùng default values để "chữa cháy" cho dữ liệu thiếu vi phạm trực tiếp **Principle VIII.2 & VIII.8 (Nghiêm cấm Silent Fallbacks & Defaults ngầm)**.
* **Phương án khắc phục:** Loại bỏ các giá trị default giả định, bắt buộc khai báo trường tường minh (`Field(...)`) đối với các thuộc tính bắt buộc, hoặc gán `None` rõ ràng để các tầng sau xử lý kiểm tra.

#### 3.6. Vi phạm Principle VIII.2: Rủi Ro Gán Ngầm Trạng Thái Định Tuyến Trong `ActiveFlowPath`
* **Vị trí vi phạm:** [schemas.py#L148-L151](file:///home/pbl4/PBL4/backend_ai/schemas.py#L148-L151)
* **Trạng thái:** `[done]`
* **Đoạn mã vi phạm:**
  ```python
  class ActiveFlowPath(BaseModel):
      ...
      routing_state: Optional[str] = "DEFAULT"      # Gán ngầm DEFAULT!
      state: str = "NORMAL"                         # Gán ngầm NORMAL!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Việc gán ngầm `routing_state = "DEFAULT"` là một hình thức Silent Fallback nguy hiểm: khi mạng đang ở trạng thái rảnh (`IDLE`) hoặc Controller đang bẻ luồng (`STEERED`) nhưng payload bị thiếu cờ trạng thái, Pydantic tự động điền `"DEFAULT"`.
  * Hậu quả thực tế: Khiến AI Policy Engine hiểu sai trạng thái luồng hiện tại, gây lỗi trượt logic phục hồi tuyến (`RESTORE`) hoặc tạo ra xung đột trạng thái (State Desynchronization) giữa Controller và Backend AI.
* **Phương án khắc phục:** Chuyển `routing_state` và `state` sang `Optional[str] = Field(default=None)`, bắt buộc hệ thống phản ánh đúng trạng thái thực tế từ SDN Controller/Topology Service (`DEFAULT` / `STEERED` / `IDLE`), không tự gán nhãn giả định.

---

### BƯỚC 4: [backend_ai/ai/model.py](file:///home/pbl4/PBL4/backend_ai/ai/model.py), [backend_ai/ai/train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py) & [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py)
> **Vai trò:** Khối dự báo chuỗi thời gian lưu lượng mạng độc lập (Leaf Node).

#### 4.1. Vi phạm Principle VIII.3: Tạo Checkpoint AI Bằng Dữ Liệu Ngẫu Nhiên (Mock Data)
* **Vị trí vi phạm:** [train.py#L24-L36](file:///home/pbl4/PBL4/backend_ai/ai/train.py#L24-L36)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  for epoch in range(epochs):
      dummy_inputs = torch.randn(16, 10, 1)
      dummy_targets = torch.randn(16, 1)
      optimizer.zero_grad()
      outputs = model(dummy_inputs)
      ...
  torch.save(model.state_dict(), save_path)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Script tạo file checkpoint giả bằng cách huấn luyện mô hình trên dữ liệu ngẫu nhiên thuần túy (`torch.randn`). Trọng số của mô hình học từ nhiễu trắng, khiến mô hình AI suy luận ra các giá trị vô nghĩa nhưng vẫn đánh lừa hệ thống rằng "đã nạp checkpoint thành công". Đây là hành vi vi phạm **Principle VIII.3 (Nghiêm cấm tuyệt đối Mock Data)**.
* **Phương án khắc phục:** Script huấn luyện bắt buộc phải nạp dữ liệu ground truth thực tế từ file CSV do Mininet sinh tải. Nếu chưa có dữ liệu huấn luyện, hệ thống phải báo `has_ai_checkpoint: False`.

#### 4.2. Vi phạm Principle VIII.4 & VIII.6: Untagged Heuristic Formula & Magic Numbers
* **Vị trí vi phạm:** [predictor.py#L61-L68](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L61-L68)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if len(recent_sequence) >= 2:
      trend = (recent_sequence[-1] - recent_sequence[0]) / len(recent_sequence)
  else:
      trend = 0.0

  predicted = last_bw + (trend * 1.5) + (2.5 if last_bw > 5.0 else 0.5)
  return max(0.0, round(predicted, 1))
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi thiếu checkpoint PyTorch thật, thuật toán fallback sang công thức heuristic dùng các hằng số ma thuật (`1.5`, `2.5`, `5.0`, `0.5`). Toàn bộ đoạn code này **hoàn toàn chưa có tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK - [AI_HEURISTIC_PREDICTOR]`** theo Principle VIII.4.
* **Phương án khắc phục:** Bổ sung tag cảnh báo chuẩn Hiến pháp, xuất cờ `has_ai_checkpoint: False` để Frontend hiển thị rõ nhãn "Dự báo Heuristic (Chưa có AI Model)".

#### 4.3. Vi phạm Principle VIII.3: Cộng Dồn +0.5 Mbps Dự Báo Ảo Khi Mạng Rảnh Rỗi
* **Vị trí vi phạm:** [predictor.py#L67](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L67)
* **Trạng thái:** `[CHƯA SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Khi mạng rảnh rỗi (`last_bw = 0.0`), công thức `(2.5 if last_bw > 5.0 else 0.5)` luôn cộng thêm `0.5 Mbps`. Kết quả là ngay cả khi mạng không có lưu lượng, AI luôn báo dự báo `0.5 Mbps`.
* **Phương án khắc phục:** Thêm điều kiện `if last_bw <= 0.0: return 0.0` để bảo đảm tính trung thực tuyệt đối khi mạng idle.

---


#### 4.4. Vi phạm Principle VIII.2 & IX.2: Broken Stub Contract Tại `backend_ai/ai/model.py`
* **Vị trí vi phạm:** [model.py#L40-L58](file:///home/pbl4/PBL4/backend_ai/ai/model.py#L40-L58)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  else:
      class LSTMForecaster:
          """Fallback stub khi môi trường chưa cài PyTorch."""
          def __init__(self, *args, **kwargs):
              pass

          def eval(self):
              pass

          def load_state_dict(self, state_dict):
              pass
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi môi trường không có PyTorch (`TORCH_AVAILABLE = False`), lớp `LSTMForecaster` trong nhánh fallback chỉ định nghĩa các hàm rỗng `pass`, nhưng **hoàn toàn không cài đặt phương thức gọi hàm `__call__` hay `forward()`**.
  * Nếu bất kỳ caller nào (hoặc khi `predictor.py` gặp lỗi trạng thái cờ `has_checkpoint = True`) thực hiện gọi `self.model(seq_tensor)`, Python sẽ ném ngoại lệ nghiêm trọng `TypeError: 'LSTMForecaster' object is not callable` làm sập tiến trình backend ngay lập tức.
  * Việc tạo stub class với các hàm rỗng nuốt lỗi vi phạm **Principle VIII.2 (Prohibition of Silent Fallbacks)** và **Principle IX.2 (Contract Mutation Breakage)**.
* **Phương án khắc phục:** Triển khai phương thức `__call__` hoặc `forward` trong stub ném thẳng ngoại lệ `RuntimeError("[AI Model ERROR] PyTorch không có sẵn trong môi trường để thực hiện suy luận mô hình.")` để fail-fast rõ ràng, hoặc bảo đảm `predictor.py` tuyệt đối không chạm vào `self.model` khi `TORCH_AVAILABLE = False`.

---

### BƯỚC 5: [backend_ai/services/topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py)
> **Vai trò:** Dịch vụ nòng cốt khám phá đồ thị mạng, tính toán ma trận kề, lập kế hoạch nắn luồng đối xứng.

#### 5.1. Vi phạm Principle VIII.1 & VIII.2: Sửa Đối Phó - Vẫn Ghi Đè Băng Thông Ảo Vào Link (Cosmetic Comment Anti-Pattern)
* **Vị trí vi phạm:** [topology_service.py#L707-L726](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L707-L726)
* **Trạng thái:** `[done]`
* **Đoạn mã vi phạm (đã xử lý):**
  ```python
  # Trước khi sửa (dòng 723-726):
  if pair in flow_rate_map:
      lk_entry["current_traffic_mbps"] = round(flow_rate_map[pair], 1)
  elif is_in_path and current_bandwidth > 0 and lk_entry["current_traffic_mbps"] == 0.0:
      lk_entry["current_traffic_mbps"] = round(current_bandwidth, 1)  # LỖI: VẪN CÒN SÓT LỆNH GHI ĐÈ BĂNG THÔNG ẢO!

  # Đã sửa thành:
  if pair in flow_rate_map:
      lk_entry["current_traffic_mbps"] = round(flow_rate_map[pair], 1)
  else:
      # Giữ nguyên giá trị đo đạc thực tế per-port đã thu thập trước đó (hoặc 0.0 Mbps nếu không có lưu lượng đo được).
      lk_entry["current_traffic_mbps"] = round(float(lk_entry.get("current_traffic_mbps") or 0.0), 1)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Đây là biểu hiện kinh điển của anti-pattern **Cosmetic Comment / Double-think** nêu trong [agent_mistakes_anti_patterns_audit.md](file:///home/pbl4/PBL4/.specify/memory/agent_mistakes_anti_patterns_audit.md): dòng comment phía trên tuyên bố đã triệt tiêu, nhưng ngay tại dòng 725-726 bên dưới vẫn giữ nguyên logic gán đè `current_bandwidth` vào bất kỳ link nào nằm trên path mà có traffic đo được = 0.
  * Hậu quả: Dữ liệu per-hop trên Dashboard NOC bị làm giả, các liên kết không có tải nhưng nằm trên đường đi đều bị ép nhận số đo cực đại `current_bandwidth`.
* **Phương án khắc phục:** Xóa bỏ hoàn toàn nhánh `elif is_in_path ...` tại dòng 725-726; giữ nguyên giá trị đo thực tế `0.0 Mbps` từ Ryu Port Stats.

#### 5.2. [OUT OF SCOPE - ENHANCEMENT TƯƠNG LAI]: Multi-Graph Parallel Link Blindspot
* **Vị trí đối chiếu:** [topology_service.py#L1034-L1047](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1034-L1047)
* **Trạng thái:** `[KHÔNG PHẢI LỖI HIỆN TẠI - OUT OF SCOPE / TOPOLOGY ĐƠN HIỆN TẠI HOẠT ĐỘNG ỔN ĐỊNH 100%]`
* **Đánh giá thực tế:**
  * Topo Mininet chuẩn (`network/topo_v1.py`) và metadata (`topology_metadata.json`) là đồ thị đơn (Simple Graph: giữa 2 switch bất kỳ chỉ có đúng 1 cáp vật lý), hoàn toàn không có liên kết song song.
  * Việc lưu trữ `adj[u][v] = Dict` hiện tại phản ánh chính xác 100% kiến trúc mạng đang vận hành, không gây bất kỳ lỗi logic hay crash hệ thống nào. Việc nâng cấp lên Multi-graph `adj[u][v] = List[Dict]` sẽ là hạng mục nâng cấp tương lai khi hệ thống hỗ trợ Link Aggregation (LAG/Trunking).

#### 5.3. Vi phạm Principle XI.5 & XI.6: Multi-WAN Domain Framing & Phân Chiều Luồng Bằng Tên "core"
* **Vị trí vi phạm:** [topology_service.py#L1293-L1318](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1293-L1318)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU 100% PHÂN CHIỀU LUỒNG BẰNG CHUỖI "core"]`
* **Đoạn mã vi phạm:**
  ```python
  # Dòng 1157-1160: Lọc các node theo nhãn "wan"/"transit":
  wan_nodes = [
      node for node in p[1:-1]
      if str(devices.get(node, {}).get("type", "")).lower() in ("wan", "transit")
  ]
  ...
  # Dòng 1304: Quyết định rule Forward/Reverse bằng chuỗi "core":
  if str(n_info.get("type", "")).lower() == "core":
      rev_rules.append(rule)
  else:
      fwd_rules.append(rule)
  ```
  * *Trước khi sửa (dòng 1306-1309):* Phân chia `fwd_rules` / `rev_rules` bằng cách so sánh `str(n_info.get("type", "")).lower() == "core"`.
  * *Sau khi sửa:* Phân nhóm láng giềng đối xứng theo trật tự đồ thị định danh tất định (`sorted_neighbors` partition) mà hoàn toàn không phụ thuộc vào bất kỳ tên hay nhãn loại thiết bị nào (`"core"`, `"wan"`, `"leaf"`, `"spine"`), bảo đảm tuân thủ triệt để Principle XI.6 & XI.8.
* **Bổ sung Phân tích Rủi ro tiềm ẩn (Latent Risks):**
  * *Rủi ro về tính bao phủ của Transit Discovery:* Trong chế độ Fabric Discovery (không truyền cặp `source_id/target_id`), việc lọc `wan_candidates` dựa trên `type in ("wan", "transit")` từ `topology_metadata.json` là để giới hạn đúng phạm vi các cổng trung chuyển liên vùng (WAN/Transit paths). Nếu xóa bỏ hoàn toàn điều kiện này ở Fabric Discovery, đồ thị sẽ xem toàn bộ 14 switch là transit paths, làm tăng đột biến số lượng đường ứng viên và gây lệch cấu hình mặc định giữa các vùng. Do đó, logic giữ nguyên: Flow-Specific hoạt động theo đường đi đồ thị thực tế ($p[len(p) // 2]$), còn Fabric Discovery khám phá đúng các tuyến trung chuyển được định nghĩa trong SSOT metadata.

#### 5.4. Vi phạm Principle IX & X: Phân Tích Chuỗi Giòn Trong `_extract_switch_dpid_num` (Lỗi Parse Hex DPID OpenFlow 16 Ký Tự)
* **Vị trí vi phạm:** [topology_service.py#L790-L825](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L790-L825)
* **Trạng thái:** `[ĐÃ SỬA - LOẠI BỎ FILTER CHUỖI, TRA CỨU TRỰC TIẾP SSOT METADATA VÀ HỖ TRỢ CHUẨN DPID 16-HEX]`
* **Đoạn mã vi phạm:**
  ```python
  if s.startswith("host_") or (s.startswith("h") and len(s) > 1 and s[1:].isdigit()):
      return None
  if s.startswith("s") and len(s) > 1 and s[1:].isdigit():
      return int(s[1:])
  ```
* **Đánh giá Over-engineering vs Lỗi thực tế:**
  * *Phần Over-engineering (Đã làm rõ & loại bỏ):* Giả định switch mang tên doanh nghiệp phức tạp (`sw-core-01`, `leaf1`, `spine2`) trong khi mạng SDN Mininet/Ryu quản lý định danh switch theo số nguyên DPID chuẩn.
  * *Lỗi thực tế (Đã khắc phục):* Lệnh `filter(str.isdigit, s)` cũ khi nhận chuỗi Hex 16 ký tự từ Ryu OpenFlow (ví dụ `"000000000000000c"`) sẽ chỉ lọc ra toàn bộ số `0` và trả về `0` thay vì `12`.
* **Đoạn mã vi phạm (đã xử lý):**
  * Đã chuyển sang tra cứu trực tiếp từ metadata `self.devices_by_id` và `self.devices_by_dpid`, sau đó parse hex chuẩn `int(s, 16)`. Loại bỏ hoàn toàn `filter(str.isdigit)`.

#### 5.5. Vi phạm Principle XI.6: Phân Tích Chuỗi Giòn Bằng `filter(str.isdigit)` & `.lstrip("s")`
* **Vị trí vi phạm:** [topology_service.py#L498-L506, L642-L650](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L498-L506)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU 100% FILTER(DIGIT) VÀ LSTRIP("S")]`
* **Đoạn mã vi phạm (đã xử lý):**
  * *Trước khi sửa:* Dùng `filter(str.isdigit)` để lấy `u_num, v_num` và dùng `str(n).lstrip("s").strip()` để nhận diện `traversed_wan_nodes`.
  * *Sau khi sửa:* Thay thế bằng tiện ích chuẩn hóa duy nhất của Tầng Backend `parse_switch_dpid(n, self.devices_by_id)` từ `backend_ai.utils.topology_validator`. Bảo đảm trích xuất chuẩn xác mọi định dạng (`s12`, `12`, `000000000000000c`, `0x0c`), triệt tiêu 100% substring heuristics giòn theo Principle XI.6 & IX.3.

#### 5.6. [OUT OF SCOPE - OVER-ENGINEERING]: Lắp Đặt Rule Cụt Cho Đường Đi Trên 3 Bước Nhảy (> 3 Hops)
* **Vị trí đối chiếu:** [topology_service.py#L1163-L1201](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1163-L1201)
* **Trạng thái:** `[KHÔNG PHẢI LỖI HIỆN TẠI - OUT OF SCOPE]`
* **Phân tích kỹ thuật & Đánh giá ranh giới kiến trúc:**
  * *Bản chất kiến trúc mạng SD-WAN hiện tại:*
    * Topo Mininet chuẩn (`network/topo_v1.py`): Từ máy trạm ở Access SW (SW11) lên Edge SW (SW12) chỉ có **duy nhất 1 đường cáp vật lý (Single Uplink)**; tương tự ở DC/Core LAN, lưu lượng nội bộ không có ngã rẽ khác.
    * Do đó, toàn bộ lưu lượng liên vùng (Inter-site WAN) bắt buộc phải chảy qua cặp **Edge Gateway SW (SW12 / SW14)** và **Core Gateway SW (SW7 / SW8)**.
    * Cơ chế **Edge-to-Edge Steering (Nắn luồng tại switch biên)** hiện tại: Cài đặt OpenFlow Flow Rule ưu tiên cao (Priority 200) tại các switch kề cận WAN (`p[idx - 1]` và `p[idx + 1]`) đã **hoàn toàn đảm bảo 100%** gói tin được bẻ hướng chính xác sang WAN2/WAN3 mà không thể đi lệch.
  * *Lý do xếp vào Over-engineering:*
    * Việc bắt buộc cài rule lên toàn bộ switch nội bộ (Access switches) là giả định thừa thãi cho một topology đa đường trong LAN (vốn không tồn tại trong hệ thống).
    * Hơn nữa, việc cài đặt flow rule dư thừa trên Access Switch làm lãng phí bảng nhớ OpenFlow (Flow Table exhaustion) và làm phức tạp hóa quá trình gỡ bỏ flow khi khôi phục (`RESTORE`).
    * Kiến trúc hiện tại phân định rõ: Định tuyến thông thường do Controller đảm nhiệm (`install_path_flows`), nắn luồng nghẽn tập trung tại Edge Gateway do Orchestrator điều phối. Giữ nguyên kiến trúc hiện tại để tối ưu hiệu năng và độ ổn định của toàn hệ thống.

#### 5.7. Vi phạm Principle VIII.1 & II: Hardcode Thuộc Tính Link Host-to-Switch
* **Vị trí vi phạm:** [topology_service.py#L449-L485](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L449-L485)
* **Trạng thái:** `[ĐÃ SỬA - TRA CỨU TRỰC TIẾP TỪ SSOT LINKS_BY_PAIR]`
* **Đoạn mã vi phạm:**
  ```python
  h_port = h.get("attached_port", 1)  # Hardcode default port 1
  ...
  link_delay = "1ms"                  # Hardcode delay 1ms
  ...
  host_to_switch_links.append({
      "src_port": 1,                  # Hardcode src_port 1
      "dst_port": h_port,
      "capacity": link_capacity,
      "delay": link_delay,
      ...
  })
  ```
  * *Trước khi sửa:* Gán cứng `link_delay = "1ms"` và `src_port: 1` cho tất cả các link Host-to-Switch, làm lệch số hiệu cổng của switch (như `h_cloud` cắm cổng 4 của switch 1 nhưng bị ép hiển thị cổng 1).
  * *Sau khi sửa:* Tra cứu trực tiếp cặp `pair_k = f"{host_id}-{sw_target}"` trong từ điển SSOT `self.links_by_pair` được nạp từ mảng `"links"` của `topology_metadata.json`, lấy chính xác `capacity`, `delay`, `src_port`, `dst_port`. Với thiết bị lạ chưa cấu hình, gán tường minh `0M`/`0ms` kèm cảnh báo `is_unconfigured: True` theo đúng Principle VIII.1 & VIII.2.

#### 5.8. Vi phạm Principle II & VIII.2: Fallback Dung Lượng Tuyến Khi Chưa Có Flow
* **Vị trí vi phạm:** [topology_service.py#L895-L915](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L895-L915)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU FALLBACK CHỒNG CHÉO TRONG SERVICE]`
* **Đoạn mã vi phạm (đã xử lý):**
  * *Trước khi sửa:* Cài đặt nhiều tầng fallback ngầm phỏng đoán (`if target_p_id in paths` -> `elif def_id in paths` -> `elif sorted_paths[0]`), vi phạm nghiêm trọng Principle VIII.2 (Prohibition of Silent Fallbacks).
  * *Sau khi sửa:* Loại bỏ hoàn toàn các tầng fallback thừa thãi. `get_active_path_metrics()` chỉ đọc đúng tuyến yêu cầu hoặc tuyến mặc định `default_path_id` được tính toán trực tiếp từ đồ thị Mininet. Nếu không tìm thấy, lập tức in cảnh báo `[TopologyService ERROR]` rõ ràng và không đoán mò dữ liệu. Tuyệt đối không sửa chắp vá lan sang file `routes.py`, giữ đúng lộ trình phụ thuộc Bottom-Up.

---


#### 5.9. Vi phạm Principle XI.6: Xóa Gọt Tiền Tố Bằng `.lstrip("s")` Khi Nạp Metadata
* **Vị trí vi phạm:** [topology_service.py#L60-L82](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L60-L82)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU 100% LSTRIP("S") & XÁC ĐỊNH PARALLEL LINK LÀ OUT OF SCOPE]`
* **Đánh giá Over-engineering vs Lỗi thực tế:**
  * *Phần Over-engineering (Đã làm rõ & loại trừ):* Giả định mạng có liên kết song song (Parallel Links/Trunking) đòi hỏi cấu trúc `Dict[Tuple, List]`. Thực tế mạng Mininet chuẩn là đồ thị đơn (Simple Graph: 1 cáp/link), bảng băm `links_by_pair` ánh xạ 1-1 hoạt động tối ưu và đúng kiến trúc.
  * *Lỗi thực tế (Đã xử lý):* Lệnh `u = str(lk.get("src", "")).strip().lstrip("s")` cũ đã cắt gọt chữ `s` mù quáng, làm biến dạng các định danh hợp lệ (như `server1` -> `erver1`, `south_gateway` -> `outh_gateway`).
* **Đoạn mã vi phạm (đã xử lý):**
  * Đã thay thế việc cắt chuỗi bằng `parse_switch_dpid()`. Chỉ chuẩn hóa các switch định dạng Mininet (`s12` -> `12`), đồng thời bảo toàn nguyên vẹn 100% các định danh host/endpoint (`h_hr`, `h_sales`, `server1`).

---


#### 5.10. Vi phạm Principle VIII.2 & IX: Làm Rõ Hợp Đồng Báo Lỗi Graceful Failure Tại `get_path_steering_plan()`
* **Vị trí vi phạm:** [topology_service.py#L1400-L1420](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1400-L1420)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU COSMETIC COMMENT & BẢO VỆ HỢP ĐỒNG AN TOÀN TOÀN CỤC]`
* **Đoạn mã vi phạm:**
  ```python
  # Fail-Fast nếu không tìm thấy target_path_id (Nguyên tắc VIII.2 cấm Silent Fallback)
  if not chosen_path:
      print(f"[TopologyService ERROR] Không tìm thấy path_id tương ứng với '{raw_target}'...", flush=True)
      return {
          "forward_rules": [],
          "reverse_rules": [],
          "path_id": None,
          "capacity_mbps": 0.0,
          "base_delay_ms": 0.0,
          "ospf_cost": 9999.0
      }
  ```
* **Đánh giá Over-engineering vs Lỗi thực tế:**
  * *Phần Over-engineering (Đã loại trừ):* Đề xuất đổi thành `raise KeyError` là nguy cơ gây crash nghiêm trọng (Latent Contract Breakage) làm sập FastAPI HTTP 500 và làm gãy bài test phân vùng mạng `test_network_partition_resilience`. Caller trong `routes.py#L178` đã thiết kế đúng chuẩn: kiểm tra `if not forward_rules and not reverse_rules: return False` để từ chối lệnh nắn luồng văn minh.
  * *Lỗi thực tế (Đã xử lý):*
    1. Chú thích cũ ghi "Fail-Fast bằng Silent Fallback" gây ngộ nhận về cơ chế xử lý lỗi. Đã chuẩn hóa thành "Explicit Failure Contract" ghi rõ log ERROR và trả về Empty Plan an toàn.
    2. Lệnh bóc tách `target_norm = target_str.lstrip("s").strip()` cũ đã được thay bằng `parse_switch_dpid()` của Tầng Backend để chuẩn hóa DPID chính xác 100%.

#### 5.11. Vi phạm Principle XI.6 & IX.1: Lệch Pha Tra Cứu Đồ Thị Giữa `_build_switch_adjacency` Và `find_all_simple_paths`
* **Vị trí vi phạm:** [topology_service.py#L1011, L1060-L1063, L1070-L1071, L1097-L1098](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1011)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU 100% LỆCH PHA KHÓA ĐỒ THỊ BẰNG PARSE_SWITCH_DPID]`
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `_build_switch_adjacency()` lưu trữ đỉnh bằng khóa nguyên bản từ metadata (`u = str(lk.get("src", "")).strip()`), ví dụ nếu metadata ghi `"src": "s1"`, thì khóa trong `adj` là `"s1"`.
  * Tuy nhiên, trong `find_all_simple_paths()`, `_compute_switch_distance()`, và `_resolve_switch_for_endpoint()`, code lại tự ý gọt ký tự `s`:
    `src_norm = str(src).lstrip("s").strip()` (biến `"s1"` thành `"1"`).
  * Khi hàm thực hiện duyệt `for neighbor in adj.get(curr, {})`: lệnh tra cứu `adj.get("1", {})` trả về rỗng vì khóa trong `adj` là `"s1"`.
  * Hậu quả: Thuật toán DFS không tìm được bất kỳ láng giềng nào, khiến `find_all_simple_paths()` luôn trả về danh sách rỗng `[]` (báo không tìm thấy đường đi) trên mọi topology mà switch mang tiền tố `s`!
* **Phương án khắc phục (Đã hoàn thành):** Thống nhất chuẩn hóa DPID/Switch ID canonical xuyên suốt qua `parse_switch_dpid(..., self.devices_by_id)` trong cả `_build_switch_adjacency()`, `_resolve_switch_for_endpoint()`, `_compute_switch_distance()`, và `find_all_simple_paths()`. Tuyệt đối không dùng `.lstrip("s")` rải rác gây biến dạng tên switch và lệch pha đồ thị.

#### 5.12. Vi phạm Principle XI.1 & XI.5: Giới Hạn Bước Nhảy Cứng `max_depth = 6` Làm Tê Liệt Topo Lớn
* **Vị trí vi phạm:** [topology_service.py#L1150](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1150)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU 100% HARDCODE BẰNG CÔNG THỨC MIN_NODES + MAX_EXTRA_HOPS]`
* **Đoạn mã vi phạm (Cũ):**
  ```python
  simple_paths = self.find_all_simple_paths(src_sw, dst_sw, max_depth=6)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Giá trị `max_depth=6` bị khóa cứng trong lời gọi hàm tìm đường. Với các topology có đường kính lớn hơn 6 bước nhảy (như mạng Ring 8-12 switch, Bus chuỗi dài, hoặc mạng Campus phân tán), thuật toán DFS sẽ tự động cắt tỉa nhánh đệ quy và âm thầm trả về rỗng, báo sai rằng không có đường đi khả dụng. Ngược lại, việc dùng `len(adj)` hoặc magic number `999`/`+2` lại khiến DFS lượn vòng vô nghĩa làm sai lệch tập rules.
* **Phương án khắc phục (Đã hoàn thành):** 
  * Loại bỏ hoàn toàn mọi magic number (cả `6`, `8`, `999` lẫn `+ 2`).
  * Chuẩn hóa `_compute_switch_distance` trả về `Optional[int]` (trả về `None` khi Network Partition thay vì số giả `999`).
  * Triển khai công thức chuẩn hóa dựa trên lý thuyết đồ thị và SSOT:
    - $\text{min\_nodes} = \text{shortest\_edges} + 1$ (số đỉnh tối thiểu theo cạnh).
    - $\text{max\_extra\_hops} = \text{policy\_thresholds.max\_extra\_hops}$ (nạp từ SSOT, đồng bộ với router).
    - $\text{effective\_max\_depth} = \text{min\_nodes} + \text{max\_extra\_hops}$.
  * Khi Network Partition (`shortest_edges is None`), hàm Fail-Fast trả về `[]` lập tức mà không tốn chi phí đệ quy DFS.

---


#### 5.13. Vi phạm Principle VIII.2 & II: Rủi Ro Gán Cổng 0 Khi Xây Dựng Đồ Thị Switch Kề (`topology_service.py`)
* **Vị trí vi phạm:** [topology_service.py#L1029-L1030](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1029-L1030)
* **Trạng thái:** `[ĐÃ SỬA - TRIỆT TIÊU 100% SILENT FALLBACK CỔNG 0]`
* **Đoạn mã vi phạm (Cũ):**
  ```python
  u_port = int(lk.get("src_port", 0))  # Mặc định về cổng 0 nếu thiếu!
  v_port = int(lk.get("dst_port", 0))  # Mặc định về cổng 0 nếu thiếu!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong chuẩn OpenFlow và kiến trúc chuyển tiếp vật lý (Principle II), các cổng hợp lệ của switch luôn bắt đầu từ `1` (`OFPP_MAX` đến 65535). **Cổng 0 hoàn toàn không tồn tại** trong bảng chuyển tiếp OpenFlow chuẩn.
  * Nếu metadata bị thiếu trường `src_port` hoặc `dst_port`, việc âm thầm gán về `0` sẽ khiến hàm sinh kế hoạch nắn luồng `get_path_steering_plan()` tạo ra các OpenFlow action `output:0`. Khi đẩy xuống switch qua REST FlowMod, Ryu Controller hoặc switch OpenFlow sẽ từ chối hoặc drop toàn bộ gói tin, gây sập luồng mạng trong im lặng.
* **Phương án khắc phục (Đã hoàn thành):** 
  * Áp dụng cơ chế Fail-Fast nghiêm ngặt theo Nguyên tắc VIII.2 & II:
    - Nếu thiếu `src_port` hoặc `dst_port`: ném `KeyError` chi tiết.
    - Nếu giá trị cổng không hợp lệ hoặc `<= 0`: ném `ValueError` rõ ràng.
  * Đảm bảo mọi liên kết cấu thành đồ thị `adj` đều sở hữu các cổng chuyển mạch OpenFlow thực tế hợp lệ.

---

### BƯỚC 6: [backend_ai/decision/policy.py](file:///home/pbl4/PBL4/backend_ai/decision/policy.py)
> **Vai trò:** Khối đánh giá chính sách nắn luồng đa mục tiêu (Multi-Objective AI Policy Engine).

#### 6.1. Vi phạm Principle VIII.2, VIII.6 & VIII.7: Nuốt Ngoại Lệ Bằng Safe Fallback Ngầm
* **Vị trí vi phạm:** [policy.py#L136-L139](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L136-L139)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  except Exception as e:
      print(f"[PolicyEngine WARNING] Không thể nạp transit paths từ topology_service: {e}", flush=True)
      candidate_paths = candidate_paths or []
      default_path_id = default_path_id or "DEFAULT"
  ```
* **Phân tích kỹ thuật & Hậu quả:** Bắt lỗi chung `Exception` rồi âm thầm gán chuỗi `"DEFAULT"` và mảng rỗng `[]` để tiếp tục chạy (Safe Fallback ngầm) thay vì fail-fast hoặc báo lỗi xác thực theo Principle VIII.6. Đồng thời dùng `print()` thay vì `logger.warning()`.
* **Phương án khắc phục (Đã thực hiện):** Đã thay thế bằng `logger.error(..., exc_info=True)` và ném lại ngoại lệ (`raise`), tuyệt đối không gán đè chuỗi giả định `"DEFAULT"`.

#### 6.2. Vi phạm Principle VIII.1 & X: Magic Weights Không Nạp Từ SSOT
* **Vị trí vi phạm:** [policy.py#L37-L39](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L37-L39)
* **Trạng thái:** `[GIỮ NGUYÊN - KHÔNG SỬA (Siêu tham số thuật toán MCDA)]`
* **Đoạn mã:**
  ```python
  def __init__(..., alpha: float = 0.5, beta: float = 0.3, gamma: float = 0.2):
  ```
* **Phân tích kỹ thuật & Hậu quả:** Ban đầu tài liệu coi các trọng số hàm chi phí đa mục tiêu (`alpha, beta, gamma`) là vi phạm Principle X do không nạp từ `topology_metadata.json`. Tuy nhiên, qua phân tích kỹ thuật:
  - `alpha, beta, gamma` là **siêu tham số (hyperparameters)** của thuật toán ra quyết định đa mục tiêu (Multi-Criteria Decision Analysis - MCDA cân bằng giữa Utilization, Delay và Packet Loss) thuộc phạm vi của Policy Engine, **không phải là thuộc tính của hạ tầng mạng (Network Infrastructure Topology Metadata)**.
  - Theo nguyên lý phân tách trách nhiệm (Separation of Concerns), việc ép buộc file sơ đồ mạng `topology_metadata.json` phải chứa các biến số nội bộ của thuật toán định tuyến là không hợp lý và làm giảm tính độc lập của Decision Engine (Topology-Agnostic).
  - Khởi tạo giá trị mặc định (`0.5, 0.3, 0.2`) trong `__init__` đồng thời cho phép caller tùy biến khi khởi tạo là thiết kế chuẩn mực của các thuật toán ML/Heuristic.
* **Quyết định kỹ thuật:** **Giữ nguyên mã nguồn hiện tại, không sửa code**. Không ném `KeyError` và không bắt buộc thêm các trọng số này vào `topology_metadata.json`.

#### 6.3. Vi phạm Principle VIII.1 & VIII.6: Magic Numbers Trong Hàm Chi Phí Đa Mục Tiêu
* **Vị trí vi phạm:** [policy.py#L94, L101](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L94)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  if cap <= 0:
      return 9999.0  # Magic number chi phí vô hạn
  ...
  norm_delay = min(1.0, base_delay / 100.0)  # Magic divisor 100.0 ms
  ```
* **Phân tích kỹ thuật & Hậu quả:** Hằng số `100.0 ms` làm mẫu số chuẩn hóa độ trễ và số `9999.0` được gán cứng trực tiếp trong code.
  - Thực tế thông số này đã được định nghĩa sẵn trong Single Source of Truth `topology_metadata.json` tại dòng 7: `"policy_thresholds": { "sla_max_delay_ms": 100.0, ... }`. Tuy nhiên `policy.py` chưa đọc trường này từ metadata mà lại gán cứng `100.0` trong code.
  - Trên các topology mạng có SLA hoặc RTT khác biệt, tỷ lệ chuẩn hóa bị kịch trần (bão hòa 1.0) hoặc không phản ánh đúng ngưỡng SLA được cấu hình.
* **Phương án khắc phục (Đã thực hiện):**
  1. Trong `AutonomousPolicyEngine.__init__`, nạp `self.sla_max_delay_ms` trực tiếp từ `policy_thresholds` của `topology_metadata.json` (thông qua `topology_service.metadata`).
  2. Tại `calculate_path_cost`, thay số chia cứng `100.0` bằng `self.sla_max_delay_ms`.
  3. Thay số ma thuật `9999.0` (chi phí vô hạn) bằng `float("inf")`.

#### 6.4. Vi phạm Principle VIII.2 & VIII.6: Silent Guessing Fallback Lấy `candidate_paths[0]`
* **Vị trí vi phạm:** [policy.py#L150-L151](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L150-L151)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  elif candidate_paths and "capacity_mbps" in candidate_paths[0]:
      active_capacity = float(candidate_paths[0]["capacity_mbps"])  # ĐOÁN MÒ DUNG LƯỢNG!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi `curr_path` không khớp với bất kỳ tuyến nào trong danh sách, thay vì ném ngoại lệ fail-fast (`KeyError`), thuật toán lại tự tiện gán `active_capacity = float(candidate_paths[0]["capacity_mbps"])`. Đây là hành vi phỏng đoán ngầm định che giấu cấu hình sai, bị nghiêm cấm theo Principle VIII.2 & VIII.6.
* **Phương án khắc phục (Đã thực hiện):** Đã xóa bỏ hoàn toàn nhánh đoán mò; nếu không tìm thấy `curr_path` và không có `self.capacity_mbps` thì ném `KeyError` mô tả rõ tuyến bị thiếu theo đúng tinh thần Fail-Fast.

#### 6.5. Vi phạm Principle IX.2: Rủi Ro Thuộc Tính `self.capacity_mbps` Bị Mang Giá Trị `None`
* **Vị trí vi phạm:** [policy.py#L56](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L56)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Khi khởi tạo `AutonomousPolicyEngine()` không truyền tham số, `self.capacity_mbps` nhận giá trị `None`. Khi `routes.py` đọc biến này làm fallback cho `path_capacity`, nó gây crash `TypeError` tại `routes.py#L344`, `L418`, `L576`.
* **Phương án khắc phục (Đã thực hiện):** Tự động nạp dung lượng của tuyến mặc định từ `topology_service.discover_transit_paths()` (hoặc `reference_bandwidth_mbps` trong metadata) khi khởi tạo, đảm bảo `capacity_mbps` luôn mang giá trị số thực hợp lệ.

#### 6.6. Vi phạm Principle I & VIII.1: Hardcode Ngưỡng Restore & Port Cố Định
* **Vị trí vi phạm:** [policy.py#L41-L73](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L41-L73)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Ngưỡng `surge_threshold_ratio` và `restore_ratio` đã được nạp trực tiếp từ `policy_thresholds` trong metadata. Đã xóa bỏ hoàn toàn `target_port = 3, 4`. Khối Policy chỉ ra quyết định logic (`target_path_id`).

#### 6.7. Vi phạm Principle II & VIII.1: Khóa Cứng Dung Lượng Tuyến Đơn 50M
* **Vị trí vi phạm:** [policy.py#L145-L200](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L145-L200)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Hàm `evaluate()` đánh giá động dung lượng `capacity_mbps` của từng candidate path, tính toán ngưỡng bẻ tuyến và khôi phục thích ứng theo từng tuyến cụ thể.

---


#### 6.8. Vi phạm Principle VIII.2 & VIII.8: Giá Trị Mặc Định Ngầm (Silent Defaults) Trong Hàm Chi Phí
* **Vị trí vi phạm:** [policy.py#L86, L93](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L86)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  cap = float(candidate.get("capacity_mbps", 1.0))        # Fallback ngầm 1.0 Mbps
  ...
  base_delay = float(candidate.get("base_delay_ms", 1.0))  # Fallback ngầm 1.0 ms
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nếu một tuyến ứng viên được khám phá nhưng bị thiếu thông số dung lượng hoặc độ trễ do lỗi dữ liệu metadata, hàm `calculate_path_cost` tự động gán giá trị mặc định `1.0 Mbps` và `1.0 ms` để tính toán tiếp thay vì ném lỗi cảnh báo dữ liệu không hợp lệ.
* **Phương án khắc phục (Đã thực hiện):** Đã bổ sung kiểm tra bắt buộc `if "capacity_mbps" not in candidate: raise KeyError(...)` và `if "base_delay_ms" not in candidate: raise KeyError(...)`, loại bỏ hoàn toàn các giá trị ngầm định 1.0.

---

#### 6.9. Vi phạm Principle VIII.2, VIII.6, X.3 & XII.1: Silent Fallback Ngầm Biến `KeyError` Thành Dead Code
* **Vị trí vi phạm:** [policy.py#L184-L193](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L184-L193)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  curr_obj = next((p for p in candidate_paths if str(p.get("path_id")) == curr_path), None)
  if curr_obj and "capacity_mbps" in curr_obj:
      active_capacity = float(curr_obj["capacity_mbps"])
  elif self.capacity_mbps is not None:
      active_capacity = float(self.capacity_mbps)
  else:
      raise KeyError(...)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Tại `__init__`, `self.capacity_mbps` đã luôn được nạp từ default path hoặc reference bandwidth (L68-L89), do đó `self.capacity_mbps` không bao giờ là `None`.
  * Điều kiện `elif self.capacity_mbps is not None:` **LUÔN LUÔN ĐÚNG**. Khối `else: raise KeyError(...)` (L189-L193) trở thành **Dead Code 100%** không bao giờ chạm tới được trong runtime!
  * **Hậu quả:** Khi caller truyền vào một `active_path_id` không hề tồn tại trên đồ thị mạng (ví dụ `"UNKNOWN_PATH"` hoặc ID rác), `curr_obj` nhận giá trị `None`, nhưng hệ thống không hề ném lỗi fail-fast mà âm thầm lấy `self.capacity_mbps` gán cho tuyến ảo và tiếp tục chạy. Đây là biểu hiện điển hình của **tư duy vá code đối phó (The Defensive Fallback Trap - Mục 3 trong agent_mistakes_anti_patterns_audit.md)**, vi phạm trực tiếp **Principle VIII.2 & VIII.6**.
* **Phương án khắc phục (Đã thực hiện):** Triệt tiêu hoàn toàn nhánh fallback `elif self.capacity_mbps is not None`. Nếu `curr_obj is None` hoặc `"capacity_mbps" not in curr_obj`, ném `KeyError` fail-fast ngay lập tức.

#### 6.10. Vi phạm Principle I, VII & XI.2: Tính `restore_trigger_bw` Theo Tuyến Phụ Gây Route Flapping Hoặc Kẹt Tuyến Vĩnh Viễn
* **Vị trí vi phạm:** [policy.py#L195-L196, L250-L258](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L195-L196)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  surge_trigger_bw = round(active_capacity * self.surge_threshold_ratio, 2)
  restore_trigger_bw = round(active_capacity * self.restore_ratio, 2)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Biến `active_capacity` là dung lượng của **tuyến hiện tại (`curr_path`)**, trong khi hành động `RESTORE` là chuyển luồng trở về **tuyến mặc định (`default_path_id`)**.
  * **Trường hợp 1 (Kẹt tuyến phụ vĩnh viễn - Permanent Starvation):** Giả sử tuyến mặc định $50\text{ Mbps}$, tuyến phụ $20\text{ Mbps}$, `restore_ratio = 0.4`.
    - Ngưỡng restore lúc này bị tính theo tuyến phụ: $20 \times 0.4 = 8.0\text{ Mbps}$.
    - Khi lưu lượng giảm từ $45\text{ Mbps}$ xuống $15\text{ Mbps}$: Tuyến mặc định $50\text{ Mbps}$ hoàn toàn đủ sức gánh $15\text{ Mbps}$ an toàn (vì $15 < 50 \times 0.7 = 35\text{ Mbps}$ và $15 < 50 \times 0.4 = 20\text{ Mbps}$).
    - Nhưng vì $15\text{ Mbps} > 8.0\text{ Mbps}$, điều kiện RESTORE không bao giờ thỏa mãn! Lưu lượng bị kẹt vĩnh viễn trên tuyến phụ $20\text{ Mbps}$ dù mạng đã hạ nhiệt!
  * **Trường hợp 2 (Giật cục tuyến - Route Flapping):** Giả sử tuyến mặc định $50\text{ Mbps}$, tuyến phụ $100\text{ Mbps}$.
    - `restore_trigger_bw` bị tính thành $100 \times 0.4 = 40.0\text{ Mbps}$.
    - Khi tải là $38\text{ Mbps}$ ($38 < 40$), kích hoạt `RESTORE` về tuyến mặc định $50\text{ Mbps}$.
    - Vừa về tuyến mặc định, ngưỡng surge của nó là $50 \times 0.7 = 35.0\text{ Mbps}$. Do $38 \ge 35$, hệ thống lập tức kích hoạt `REROUTE` ngược lại! Quá trình này lặp lại vô tận.
* **Phương án khắc phục (Đã thực hiện):** Ngưỡng `restore_trigger_bw` để quyết định phục hồi an toàn về `default_path_id` bắt buộc phải được tính dựa trên dung lượng của **tuyến mặc định (đích đến)**:
  - Nạp `default_capacity = float(default_obj["capacity_mbps"])`.
  - Tính `restore_trigger_bw = round(default_capacity * self.restore_ratio, 2)`.
  - Đặt điều kiện `RESTORE` lên trước kiểm tra `REROUTE` khi `curr_path != default_path_id` và `max_bw < restore_trigger_bw`, giúp luồng phục hồi về tuyến tối ưu ngay khi an toàn.

#### 6.11. Vi phạm Principle II & VIII.3: Cắt Cụt Utilization `min(1.0)` Làm Mất Khả Năng Phân Biệt Quá Tải Trong Hàm Cost
* **Vị trí vi phạm:** [policy.py#L128-L130](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L128-L130)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  # 1. Thành phần tải U_p (Utilization ước tính khi dồn luồng sang tuyến này)
  utilization = min(1.0, max(0.0, traffic_demand_mbps / cap))
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Giả sử lưu lượng cần chuyển hướng là $50\text{ Mbps}$. Có 2 tuyến ứng viên:
    - Tuyến A: Dung lượng $10\text{ Mbps}$, trễ danh định $5\text{ ms}$.
    - Tuyến B: Dung lượng $50\text{ Mbps}$, trễ danh định $10\text{ ms}$.
  * Với Tuyến A: Tỷ lệ tải thực tế là $50/10 = 5.0$ (quá tải $500\%$). Nhưng do bị `min(1.0)`, `utilization` bị ép về `1.0`.
  * Với Tuyến B: Tỷ lệ tải là $50/50 = 1.0$. `utilization` cũng là `1.0`.
  * Do `utilization` bị cào bằng thành `1.0`, hàm Cost chỉ còn phân biệt bằng độ trễ: Tuyến A ($5\text{ ms}$) có chi phí thấp hơn Tuyến B ($10\text{ ms}$).
  * **Hậu quả:** Thuật toán sẽ **chọn nắn luồng 50 Mbps vào tuyến 10 Mbps**, gây sập tuyến và làm rớt gói 80% lưu lượng!
* **Phương án khắc phục (Đã thực hiện):** Áp dụng hệ số phạt quá tải khi `traffic_demand_mbps > cap`:
  ```python
  raw_util = max(0.0, traffic_demand_mbps / cap)
  utilization = raw_util if raw_util <= 1.0 else (1.0 + (raw_util - 1.0) * 5.0)  # Phạt nặng link quá tải
  ```

#### 6.12. Vi phạm Principle VIII.2 & VIII.6: Đoán Mò Ngầm Định `sorted_paths[0]` Khi Khởi Tạo `capacity_mbps`
* **Vị trí vi phạm:** [policy.py#L78-L80](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L78-L80)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  if default_obj and "capacity_mbps" in default_obj:
      self.capacity_mbps = float(default_obj["capacity_mbps"])
  elif sorted_paths and "capacity_mbps" in sorted_paths[0]:
      self.capacity_mbps = float(sorted_paths[0]["capacity_mbps"])
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nếu không tìm thấy `default_obj` (do `default_path_id` bị cấu hình sai hoặc không khớp), code lại tự tiện đoán mò lấy phần tử đầu tiên `sorted_paths[0]`. Điều này vi phạm nguyên tắc cấm Silent Guessing Fallback.
* **Phương án khắc phục (Đã thực hiện):** Đã loại bỏ hoàn toàn nhánh đoán mò `sorted_paths[0]`. Bắt buộc phải tìm thấy `default_obj` trong `sorted_paths`; nếu không có thì kiểm tra `reference_bandwidth_mbps` hoặc fail-fast ném `KeyError`.

#### 6.13. Vi phạm Principle VIII.2, VIII.8 & VII: `set_threshold_ratio` Nuốt Lỗi Im Lặng & Nguy Cơ Phá Vỡ Hysteresis
* **Vị trí vi phạm:** [policy.py#L103-L109](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L103-L109)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  def set_threshold_ratio(self, ratio: float) -> None:
      """Cập nhật tỷ lệ ngưỡng kích hoạt trong runtime (Hot-Reloading)."""
      if 0.1 <= ratio <= 1.0:
          self.surge_threshold_ratio = float(ratio)
          self.surge_threshold_mbps = round(self.capacity_mbps * self.surge_threshold_ratio, 2)
          logger.info(f"[PolicyEngine] Đã cập nhật ngưỡng kích hoạt: {self.surge_threshold_ratio * 100:.1f}%")
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  1. **Nuốt lỗi (Silent No-Op):** Nếu truyền `ratio < 0.1` hoặc `ratio > 1.0` (ví dụ `0.05` hay `1.5`), hàm không làm gì cả, không ném ngoại lệ, không ghi log cảnh báo. Caller gọi hàm tưởng đã cập nhật thành công nhưng thực tế giá trị không đổi (vi phạm **Principle VIII.2**).
  2. **Phá vỡ Hysteresis:** Không kiểm tra ràng buộc `ratio > self.restore_ratio`. Nếu người dùng đặt `ratio = 0.3` trong khi `restore_ratio = 0.4`, khoảng trễ chống dao động bị đảo ngược (`surge < restore`), gây Route Flapping liên tục.
* **Phương án khắc phục (Đã thực hiện):** Xác thực chặt chẽ giá trị đầu vào (`0.1 <= ratio <= 1.0`) và bắt buộc `ratio > self.restore_ratio` để bảo toàn khoảng trễ Hysteresis, nếu sai phạm lập tức ném `ValueError`.

#### 6.14. Vi phạm Principle II, V & VIII.3: Bỏ Qua Độ Trễ Thời Gian Thực (`latency_ms` trong `live_metrics`)
* **Vị trí vi phạm:** [policy.py#L132-L144](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L132-L144)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  base_delay = float(candidate["base_delay_ms"])
  norm_delay = min(1.0, max(0.0, base_delay / self.sla_max_delay_ms))

  # 3. Thành phần mất gói L_p (từ live probe telemetry nếu có)
  path_id = str(candidate.get("path_id", ""))
  loss_pct = 0.0
  if live_metrics and path_id in live_metrics:
      loss_pct = float(live_metrics[path_id].get("loss_pct", 0.0))
  norm_loss = min(1.0, max(0.0, loss_pct / 100.0))
  ```
* **Phân tích kỹ thuật & Hậu quả:** Mặc dù nhận tham số `live_metrics`, code chỉ đọc `loss_pct` mà hoàn toàn bỏ qua `latency_ms` đo được từ live active probing. Khi một tuyến phụ bị nghẽn đệm (bufferbloat) khiến RTT tăng vọt lên 200ms, hàm Cost vẫn lấy `base_delay_ms = 10ms` từ metadata, khiến thuật toán đánh giá sai và tiếp tục nắn luồng vào tuyến nghẽn.
* **Phương án khắc phục (Đã thực hiện):** Đã ưu tiên sử dụng `live_latency` từ `live_metrics[path_id]["latency_ms"]` nếu có số đo (> 0), chỉ dùng `base_delay_ms` làm giá trị danh định khi mạng rảnh rỗi chưa có số đo probe.

#### 6.15. Vi phạm Principle VIII.1, VIII.8 & X.2: Dùng `dict.get("capacity_mbps", 0)` Che Giấu Lỗi Metadata
* **Vị trí vi phạm:** [policy.py#L205, L226, L239](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L205)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  if str(p.get("path_id")) != curr_path and float(p.get("capacity_mbps", 0)) > 0
  ...
  "capacity_mbps": float(cand.get("capacity_mbps", 0)),
  ...
  "target_capacity_mbps": float(best_candidate.get("capacity_mbps", 0)),
  ```
* **Phân tích kỹ thuật & Hậu quả:** Code lén lút fallback ngầm về `0` qua `.get("capacity_mbps", 0)`. Nếu một candidate path bị lỗi dữ liệu thiếu trường `capacity_mbps`, nó âm thầm bị coi là `0` và bị lọc bỏ mà không có log WARNING hay ném KeyError fail-fast.
* **Phương án khắc phục (Đã thực hiện):** Bắt buộc kiểm tra `if "capacity_mbps" not in p: raise KeyError(...)` cho mọi tuyến trong `candidate_paths`, loại bỏ hoàn toàn các fallback ngầm `.get(..., 0)`.

#### 6.16. Vi phạm Principle VIII.2 & VIII.8: Fallback Ngầm Về `(0.5, 0.3, 0.2)` Khi Tổng Trọng Số `<= 0`
* **Vị trí vi phạm:** [policy.py#L95-L101](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L95-L101)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  total_w = alpha + beta + gamma
  if total_w > 0:
      self.alpha = alpha / total_w
      self.beta = beta / total_w
      self.gamma = gamma / total_w
  else:
      self.alpha, self.beta, self.gamma = 0.5, 0.3, 0.2
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nếu caller truyền các trọng số không hợp lệ (`alpha=0, beta=0, gamma=0` hoặc các số âm), code lại âm thầm gán về `0.5, 0.3, 0.2` thay vì ném `ValueError` để cảnh báo caller cấu hình sai.
* **Phương án khắc phục (Đã thực hiện):** Đã kiểm tra `if alpha < 0 or beta < 0 or gamma < 0: raise ValueError(...)` và `if total_w <= 0: raise ValueError(...)` để Fail-Fast dứt khoát.

#### 6.17. Vi phạm Principle X.2 & VIII.8: Thiếu Kiểm Tra Bắt Buộc Trường `candidate["path_id"]`
* **Vị trí vi phạm:** [policy.py#L140](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L140)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  path_id = str(candidate.get("path_id", ""))
  ```
* **Phân tích kỹ thuật & Hậu quả:** Trong khi `capacity_mbps` và `base_delay_ms` đều bị kiểm tra bắt buộc, trường `path_id` lại fallback về chuỗi rỗng `""`. Candidate path thiếu ID sẽ tạo ra candidate vô danh tra cứu sai lệch telemetry.
* **Phương án khắc phục (Đã thực hiện):** Kiểm tra bắt buộc `if "path_id" not in candidate or not str(candidate["path_id"]).strip(): raise KeyError(...)` trong cả `calculate_path_cost` và `evaluate`.

#### 6.18. Vi phạm Principle IX.2: Lệch Cấu Trúc Hợp Đồng Trả Về (`target_path` vs `target_path_id`)
* **Vị trí vi phạm:** [policy.py#L209-L217, L236-L247, L251-L258, L261-L265](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L209-L217)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:**
  * Tại L211-L212 (nhánh tải cao nhưng không có alt_candidate): Trả về cả `"target_path_id"` VÀ `"target_path"`.
  * Tại L238 (REROUTE), L253 (RESTORE), L263 (NONE bình thường): Chỉ trả về `"target_path_id"`, KHÔNG có trường `"target_path"`.
  * Hậu quả: Bất kỳ caller nào truy cập `decision_meta["target_path"]` sẽ bị `KeyError` và đánh sập tiến trình khi hệ thống thực hiện REROUTE hoặc RESTORE.
* **Phương án khắc phục:** Thống nhất chuẩn hóa hợp đồng trả về: Mọi nhánh return đều phải có cùng một tập key nhất quán (chuẩn hóa `target_path_id: str`).

#### 6.19. Vi phạm Principle XI.5: Tàn Dư Multi-WAN Domain Framing & Fixed Docstring
* **Vị trí vi phạm:** [policy.py#L3-L4, L256](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L3-L4)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Docstring module ghi: *"Đồng bộ 100% với thông số WAN trong network/config.py và topo_v1.py"*, và lý do phục hồi L256 ghi: `"(OSPF Shortest Path)"`. Cả hai đều vi phạm tính bất khả tri về topo và kiến trúc mạng tổng quát theo Principle XI.5.
* **Phương án khắc phục:** Điều chỉnh docstring và reason string sang thuật ngữ đồ thị tổng quát (Graph-Agnostic): "Tuyến mặc định Dijkstra / Shortest Path".

#### 6.20. Vi phạm Principle IX.1: Rủi Ro Khởi Tạo Singleton Ngay Khi Import Module
* **Vị trí vi phạm:** [policy.py#L268](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L268)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  policy_engine = AutonomousPolicyEngine()
  ```
* **Phân tích kỹ thuật & Hậu quả:** Việc gọi `AutonomousPolicyEngine()` ngay ở cấp module khiến lệnh `import policy` phụ thuộc cứng vào trạng thái sẵn sàng của `topology_service.metadata`. Nếu metadata bị lỗi cú pháp hoặc chưa load xong, server sẽ sập ngay khi nạp code thay vì qua cổng kiểm soát lifespan validator.
* **Phương án khắc phục (Đã thực hiện):** Chuyển sang cơ chế Lazy Singleton kết hợp Proxy Pattern (`_LazyPolicyEngineProxy` và `get_policy_engine()`), chỉ khởi tạo instance khi được gọi thực tế lần đầu tiên mà vẫn giữ 100% tương thích ngược với biến `policy_engine`.



#### 6.21. Vi phạm Principle IX.2 & VIII.2: Rủi Ro Crash `AttributeError` Khi `topology_service.metadata` Mang Giá Trị `None`
* **Vị trí vi phạm:** [policy.py#L44](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L44)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  policy_cfg = getattr(topology_service, "metadata", {}).get("policy_thresholds", {})
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nếu thuộc tính `metadata` trên đối tượng `topology_service` tồn tại nhưng mang giá trị `None` (chưa load xong hoặc load lỗi lúc khởi động), `getattr(topology_service, "metadata", {})` sẽ trả về chính giá trị `None` (chứ không trả về `{}`). Khi đó, việc gọi tiếp `.get("policy_thresholds", {})` sẽ lập tức gây sập server với ngoại lệ `AttributeError: 'NoneType' object has no attribute 'get'`.
* **Phương án khắc phục (Đã thực hiện):** Chuẩn hóa cú pháp an toàn:
  ```python
  policy_cfg = (getattr(topology_service, "metadata", None) or {}).get("policy_thresholds", {})
  ```

#### 6.22. Vi phạm Principle VII & VIII.2: Bỏ Sót Kiểm Tra Hysteresis và Khoảng Giá Trị Hợp Lệ Của Ngưỡng Trong `__init__`
* **Vị trí vi phạm:** [policy.py#L46-L59](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L46-L59)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  if surge_threshold_ratio is not None:
      self.surge_threshold_ratio = float(surge_threshold_ratio)
  else:
      ...
  if restore_ratio is not None:
      self.restore_ratio = float(restore_ratio)
  ```
* **Phân tích kỹ thuật & Hậu quả:** Trong khi phương thức `set_threshold_ratio()` kiểm tra rất nghiêm ngặt `0.1 <= ratio <= 1.0` và `surge_threshold_ratio > restore_ratio` (Hysteresis chống flapping), thì hàm khởi tạo `__init__` hoàn toàn không kiểm tra hai ràng buộc này. Nếu metadata cấu hình ngược (`congestion_ratio: 0.5`, `restore_ratio: 0.6`) hoặc caller truyền tham số không hợp lệ, hệ thống sẽ khởi động với thông số sai lệch và gây ra Route Flapping liên tục.
* **Phương án khắc phục (Đã thực hiện):** Thêm kiểm tra hợp lệ và điều kiện Hysteresis ngay trong `__init__`:
  ```python
  if not (0.1 <= self.surge_threshold_ratio <= 1.0):
      raise ValueError(f"[PolicyEngine ERROR] surge_threshold_ratio phải nằm trong [0.1, 1.0], nhận: {self.surge_threshold_ratio}")
  if not (0.05 <= self.restore_ratio < self.surge_threshold_ratio):
      raise ValueError(f"[PolicyEngine ERROR] restore_ratio ({self.restore_ratio}) phải nằm trong [0.05, 1.0] và nhỏ hơn surge_threshold_ratio ({self.surge_threshold_ratio})!")
  ```

#### 6.23. Vi phạm Principle IX.3: Rủi Ro Lệch Kiểu Định Danh (Polymorphism) Khi Tra Cứu `live_metrics`
* **Vị trí vi phạm:** [policy.py#L155, L164](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L155)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  path_id = str(candidate["path_id"]).strip()
  ...
  if live_metrics and path_id in live_metrics:
      live_latency = float(live_metrics[path_id].get("latency_ms", 0.0))
  ...
  if live_metrics and path_id in live_metrics:
      loss_pct = float(live_metrics[path_id].get("loss_pct", 0.0))
  ```
* **Phân tích kỹ thuật & Hậu quả:** `path_id` được chuẩn hóa thành chuỗi (`"14"`, `"15"`). Nếu caller hoặc daemon giám sát truyền `live_metrics` với key là số nguyên (`{14: {...}, 15: {...}}`), biểu thức `path_id in live_metrics` sẽ trả về `False` (do `"14" != 14`). Hệ thống sẽ âm thầm bỏ qua số đo live latency và loss thực nghiệm, lùi về dùng độ trễ danh định mà không có cảnh báo.
* **Phương án khắc phục (Đã thực hiện):** Chuẩn hóa tra cứu hỗ trợ đa hình kiểu key:
  ```python
  metric_entry = None
  if live_metrics:
      metric_entry = live_metrics.get(path_id)
      if metric_entry is None and (path_id.isdigit() or (path_id.startswith("-") and path_id[1:].isdigit())):
          metric_entry = live_metrics.get(int(path_id))
  ```

#### 6.24. Vi phạm Principle VIII.2, VIII.3 & X.3: Bỏ Sót Kiểm Tra Dung Lượng Âm/Bằng 0 và REROUTE Sang Tuyến `Cost = inf`
* **Vị trí vi phạm:** [policy.py#L212, L221](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L212) và [policy.py#L278-L283](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L278)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  # 1. Tại tính toán ngưỡng:
  active_capacity = float(curr_obj["capacity_mbps"])
  default_capacity = float(default_obj["capacity_mbps"])
  surge_trigger_bw = round(active_capacity * self.surge_threshold_ratio, 2)
  # Nếu active_capacity <= 0 -> surge_trigger_bw <= 0.0 -> max_bw >= surge_trigger_bw luôn True!

  # 2. Tại lựa chọn ứng viên tốt nhất:
  best_candidate = scored_candidates[0]["candidate"]
  best_cost = scored_candidates[0]["cost"]
  # Nếu mọi tuyến đều hỏng/không khả dụng (best_cost == inf), vẫn phát lệnh REROUTE sang best_path_id!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  1. Nếu metadata bị lỗi nhập `capacity_mbps <= 0`, `surge_trigger_bw <= 0`. Khi mạng hoàn toàn rảnh rỗi (`0.0 Mbps`), điều kiện `0.0 >= 0.0` vẫn kích hoạt `REROUTE`, khiến hệ thống bẻ tuyến liên tục không ngừng.
  2. Nếu tất cả các candidate paths thay thế đều hỏng (chi phí `float("inf")`), hệ thống vẫn ra quyết định `REROUTE` bẻ lưu lượng sang tuyến có chi phí vô hạn thay vì giữ nguyên `NONE`.
* **Phương án khắc phục (Đã thực hiện):**
  1. Kiểm tra `active_capacity <= 0` hoặc `default_capacity <= 0` thì lập tức raise `ValueError`.
  2. Nếu `best_cost == float("inf")`, trả về `"NONE"` kèm lý do: *"Mọi tuyến ứng viên thay thế đều không khả dụng (Cost = inf)"*.

#### 6.25. Vi phạm Principle IX.1: Race Condition Đa Luồng Trong Lazy Singleton Proxy (`_LazyPolicyEngineProxy`)
* **Vị trí vi phạm:** [policy.py#L309-L312](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L309-L312)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  def _get_instance(self) -> AutonomousPolicyEngine:
      if self.__dict__["_instance"] is None:
          self.__dict__["_instance"] = AutonomousPolicyEngine()
      return self.__dict__["_instance"]
  ```
* **Phân tích kỹ thuật & Hậu quả:** Trong kiến trúc FastAPI, các request đồng bộ chạy trên các worker thread riêng của `ThreadPoolExecutor`. Nếu 2 request đồng thời truy cập `policy_engine` khi server vừa khởi động, cả 2 luồng đều thấy `_instance is None` và cùng tạo 2 đối tượng `AutonomousPolicyEngine` độc lập, vi phạm mẫu thiết kế Singleton và gây lãng phí tài nguyên hoặc phân mảnh trạng thái.
* **Phương án khắc phục (Đã thực hiện):** Áp dụng mẫu **Double-Checked Locking** với `threading.Lock()` để đảm bảo thread-safe tuyệt đối khi khởi tạo instance lười.

#### 6.26. Vi phạm Principle IX.2: Bất Đối Xứng Hợp Đồng Dữ Liệu Trả Về Giữa `REROUTE` và `RESTORE`
* **Vị trí vi phạm:** [policy.py#L231-L238](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L231) đối chiếu với [policy.py#L282-L293](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L282)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  # Nhánh RESTORE:
  return "RESTORE", {
      "action": "RESTORE",
      "target_path_id": str(default_path_id),
      "reason": ...
      # LỖI: Thiếu target_capacity_mbps!
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nhánh `REROUTE` trả về cả `"target_capacity_mbps"` và `"cost"`. Trong khi nhánh `RESTORE` chỉ trả về `"target_path_id"`, `"action"` và `"reason"`. Nếu client/caller đọc `decision_meta["target_capacity_mbps"]` sau khi khôi phục tuyến, họ sẽ nhận `None` hoặc vấp `KeyError`.
* **Phương án khắc phục (Đã thực hiện):** Bổ sung `"target_capacity_mbps": default_capacity` vào payload trả về của nhánh `RESTORE`.

#### 6.27. Vi phạm Principle VIII.1 & XII.1: Tàn Dư Số Tĩnh "85%" Trong Docstring Mô Tả Của Module
* **Vị trí vi phạm:** [policy.py#L3](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L3)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  Logic ra quyết định điều phối tự trị dựa trên luật (Rule-based: if-else ngưỡng 85% băng thông) và kết quả dự đoán AI.
  ```
* **Phân tích kỹ thuật & Hậu quả:** Mặc dù mã nguồn logic đã nạp động `surge_threshold_ratio` từ cấu hình metadata, câu mô tả docstring ở đầu file vẫn ghi cứng con số "85%". Nếu cấu hình metadata được điều chỉnh (ví dụ 75% hay 90%), docstring này sẽ làm sai lệch nhận thức của người bảo trì mã nguồn.
* **Phương án khắc phục (Đã thực hiện):** Cập nhật docstring thành: *"Logic ra quyết định điều phối tự trị dựa trên luật (ngưỡng tỷ lệ băng thông động nạp từ metadata) và kết quả dự đoán AI"*.

#### 6.28. Vi phạm Principle IX.2: Thiếu `target_capacity_mbps` Trong Các Nhánh Trả Về `"NONE"`
* **Vị trí vi phạm:** [policy.py#L281-L288, L308-L316, L332-L336](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L281)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  # Nhánh NONE khi không có ứng viên thay thế hoặc mọi ứng viên có Cost=inf:
  return "NONE", {
      "action": "NONE",
      "target_path_id": curr_path,
      "reason": (...)
      # LỖI: Thiếu target_capacity_mbps!
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Nhánh `REROUTE` trả về `"target_capacity_mbps": float(best_candidate["capacity_mbps"])`.
  * Nhánh `RESTORE` trả về `"target_capacity_mbps": default_capacity`.
  * Tuy nhiên, cả 3 vị trí trả về `"NONE"` chỉ trả về `action`, `target_path_id`, và `reason`.
  * Nếu caller thượng tầng (như `routes.py`, telemetry streamer, websocket) đọc trực tiếp `meta["target_capacity_mbps"]` mà không dùng `.get()` hoặc không kiểm tra `if action != "NONE"`, hệ thống sẽ ném ngoại lệ `KeyError: 'target_capacity_mbps'` làm sập luồng xử lý.
* **Phương án khắc phục (Đã thực hiện):** Bổ sung `"target_capacity_mbps": active_capacity` vào cả 3 nhánh trả về `"NONE"`, đảm bảo tính đối xứng và nhất quán 100% hợp đồng dữ liệu trả về theo Principle IX.2.

#### 6.29. Vi phạm Principle VIII.2 & X.3: Bỏ Sót Kiểm Tra `capacity_mbps <= 0` Trong Hàm Khởi Tạo `__init__`
* **Vị trí vi phạm:** [policy.py#L78-L92](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L78-L92)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  if capacity_mbps is not None:
      self.capacity_mbps = float(capacity_mbps)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong khi `self.sla_max_delay_ms <= 0` đã có chốt chặn fail-fast (`raise ValueError`), thì thuộc tính `self.capacity_mbps` hoàn toàn không kiểm tra điều kiện `<= 0`.
  * Nếu caller hoặc metadata truyền giá trị âm hoặc bằng 0 (`capacity_mbps = -50.0` hoặc `0.0`), các thuộc tính ngưỡng phụ thuộc:
    - `self.surge_threshold_mbps = round(self.capacity_mbps * self.surge_threshold_ratio, 2)`
    - `self.restore_threshold_mbps = round(self.capacity_mbps * self.restore_ratio, 2)`
    sẽ nhận giá trị âm hoặc bằng 0 mà không có cảnh báo.
* **Phương án khắc phục (Đã thực hiện):** Bổ sung kiểm tra fail-fast ngay sau khi xác định `self.capacity_mbps`:
  ```python
  if self.capacity_mbps <= 0:
      raise ValueError(f"[PolicyEngine ERROR] capacity_mbps phải > 0, nhận được: {self.capacity_mbps}")
  ```

#### 6.30. Vi phạm Principle II & VIII.3: Cắt Cụt Độ Trễ `min(1.0)` Khi Vượt Quá SLA (`norm_delay`) Làm Mờ Mức Độ Suy Thoái
* **Vị trí vi phạm:** [policy.py#L177](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L177)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  norm_delay = min(1.0, max(0.0, effective_delay / self.sla_max_delay_ms))
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Giả sử `sla_max_delay_ms = 100ms`. Tuyến A có độ trễ $120\text{ ms}$ (vượt SLA nhẹ) và Tuyến B có độ trễ $2500\text{ ms}$ (nghẽn cực kỳ nghiêm trọng hoặc bufferbloat sâu).
  * Do dùng `min(1.0)`, cả hai tuyến đều bị ép về `norm_delay = 1.0`.
  * Thuật toán MCDA bị "mù" trước độ trễ vượt trần và coi Tuyến A và Tuyến B tệ như nhau về trễ. Nếu Tuyến B có tải thấp hơn một chút, thuật toán có thể ưu tiên chọn Tuyến B ($2500\text{ ms}$) thay vì Tuyến A ($120\text{ ms}$).
* **Phương án khắc phục (Đã thực hiện):** Cho phép độ trễ phản ánh trung thực mức độ suy thoái vượt trần SLA (tương tự như cách đã khắc phục với `utilization` ở Mục 6.11):
  ```python
  raw_norm_delay = max(0.0, effective_delay / self.sla_max_delay_ms)
  norm_delay = raw_norm_delay if raw_norm_delay <= 1.0 else (1.0 + (raw_norm_delay - 1.0) * 2.0)
  ```

#### 6.31. Vi phạm Principle VIII.2: Bỏ Sót Kiểm Tra Miền Giá Trị Vật Lý Băng Thông Âm Trong `evaluate()`
* **Vị trí vi phạm:** [policy.py#L188-L196](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L188-L196)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm (cũ):**
  ```python
  def evaluate(self, current_bw: float, predicted_bw: float, ...):
      ...
      max_bw = max(current_bw, predicted_bw)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Về mặt vật lý mạng (Principle II), băng thông là đại lượng không âm ($\ge 0$).
  * Nếu mô hình AI hoặc telemetry bị lỗi trả về giá trị âm (ví dụ `-15.0 Mbps`), `max_bw` có thể nhận giá trị âm, dẫn đến việc so sánh điều kiện ngưỡng `max_bw < restore_trigger_bw` bị sai lệch nghiêm trọng.
* **Phương án khắc phục (Đã thực hiện):** Kiểm tra fail-fast các tham số băng thông đầu vào của hàm `evaluate()`:
  ```python
  if current_bw < 0 or predicted_bw < 0:
      raise ValueError(f"[PolicyEngine ERROR] Băng thông không thể âm! (current_bw={current_bw}, predicted_bw={predicted_bw})")
  ```

---

### BƯỚC 7: [backend_ai/api/routes.py](file:///home/pbl4/PBL4/backend_ai/api/routes.py)
> **Vai trò:** Tầng trung tâm tích hợp toàn bộ các dịch vụ (Orchestrator) và duy trì `system_state`.

#### 7.1. Vi phạm Principle VI: Scoped Bottleneck Measurement
* **Vị trí vi phạm:** [routes.py#L233-L236, L311-L318](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L233-L236)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  telemetry = await asyncio.to_thread(monitor_instance.get_network_telemetry)
  if telemetry.get("is_connected"):
      bw = telemetry.get("max_bandwidth_mbps", 0.0)
      ...
      if system_state["mode"] == "AUTO_AI":
          action, meta = policy_engine.evaluate(
              current_bw=bw,
              predicted_bw=predicted,
              active_path_id=system_state["active_path_id"],
              ...
          )
  ```
* **Phân tích kỹ thuật & Hậu quả:** Biến `max_bandwidth_mbps` trả về từ `monitor_instance.get_network_telemetry()` là giá trị cực đại trên toàn bộ các cổng của tất cả switch trong mạng. Nếu lưu lượng nội bộ Core hoặc DC đạt 200 Mbps (trên liên kết 1000 Mbps, tải chỉ 20%), `max_bandwidth_mbps` sẽ nhận giá trị 200 Mbps. Khi đưa vào `policy_engine.evaluate()`, thuật toán so sánh 200 Mbps với ngưỡng của tuyến WAN hiện tại (42.5 Mbps). Kết quả là hệ thống phát lệnh **REROUTE oan uổng**, bẻ luồng sang WAN khác trong khi tuyến WAN hiện tại không hề nghẽn!
* **Phương án khắc phục:** Bóc tách lưu lượng thắt cổ chai riêng theo từng tuyến: chỉ lấy băng thông cổng thuộc `path_link_keys` của tuyến đang hoạt động đưa vào `evaluate()`.

#### 7.2. Vi phạm Principle IX.2 & VIII.2: Rủi Ro Crash `TypeError` Do `capacity_mbps = None` Tại Cả 3 Vị Trí
* **Vị trí vi phạm:** [routes.py#L262-L264, L344](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L262-L264), [routes.py#L388, L418](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L388) và [routes.py#L566, L576](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L566)
* **Trạng thái:** `[CỰC KỲ NGUY HIỂM - CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  # 1. Tại ryu_polling_loop() (dòng 262-264 và dòng 344):
  base_latency, path_capacity = topology_service.get_active_path_metrics(...)
  if path_capacity <= 0:
      path_capacity = policy_engine.capacity_mbps  # Đang là None!
  ...
  if bw > (path_capacity * 0.8):  # None * 0.8 => CRASH TypeError!

  # 2. Tại endpoint GET /status (dòng 388 và dòng 418):
  active_cap = float(active_obj.get("capacity_mbps", policy_engine.capacity_mbps)) if active_obj else policy_engine.capacity_mbps
  ...
  surge_threshold_mbps = round(active_cap * policy_engine.surge_threshold_ratio, 2)  # Nếu active_obj=None -> None * float => CRASH!

  # 3. Tại endpoint POST /control (dòng 566 và dòng 576):
  curr_cap = float(curr_path_obj.get("capacity_mbps", policy_engine.capacity_mbps)) if curr_path_obj else policy_engine.capacity_mbps
  ...
  surge_threshold_mbps = round(curr_cap * policy_engine.surge_threshold_ratio, 2)  # CRASH tương tự!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi khởi tạo, `policy_engine.capacity_mbps` mang giá trị `None`. Khi mạng rảnh rỗi hoặc chưa tìm thấy active path, cả 3 vị trí trên đều rơi vào bẫy nhân `None * float`, đánh sập ngay lập tức vòng lặp nền `ryu_polling_loop` hoặc ném HTTP 500 tại `/status` và `/control`.
* **Phương án khắc phục:** Tra cứu dung lượng mặc định từ `default_path_id` của đồ thị thay vì fallback sang thuộc tính `None`.

#### 7.3. Vi phạm Principle I & VIII.1: Xung Đột Cạnh Tranh Dữ Liệu Do Duy Trì 2 Nguồn Nạp Telemetry (Dual Telemetry Ingestion Race Condition)
* **Vị trí vi phạm:** [backend_ai/main.py#L26](file:///home/pbl4/PBL4/backend_ai/main.py#L26) đối chiếu với endpoint `POST /api/network/telemetry` tại [routes.py#L446-L519](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L446-L519)
* **Trạng thái:** `[CHƯA SỬA]`
* **Phân tích kỹ thuật & Hậu quả:**
  * Hiện tại hệ thống có **2 cơ chế thu thập dữ liệu độc lập cùng ghi đè vào một biến `system_state`**:
    1. Vòng lặp nền `ryu_polling_loop()` (chu kỳ 0.5s) truy vấn trực tiếp Ryu REST API và gọi `policy_engine.evaluate()`.
    2. Endpoint `@router.post("/telemetry")` nhận dữ liệu từ `controller/client.py` (chu kỳ 1.0s) và cũng tự cập nhật `system_state["history"]` rồi gọi `policy_engine.evaluate()`.
  * Hậu quả: Mảng `history` bị nạp đúp các mẫu đo từ 2 nguồn khác nhau, làm méo mó chuỗi thời gian nạp vào AI Predictor. Hai tiến trình cùng đánh giá và đồng thời phát lệnh nắn luồng `apply_path_steering()`, gây nghẽn REST API xuống Ryu Controller và tạo ra hiện tượng giật cục (Route Flapping).
* **Phương án khắc phục:** Hợp nhất một đường nạp duy nhất: Chọn `ryu_polling_loop()` nội bộ làm nguồn thu thập chính; nếu sử dụng daemon ngoài `controller/client.py` thì phải tắt vòng lặp nền trong FastAPI để tránh ghi đè dữ liệu.

#### 7.4. Vi phạm Principle VIII.2: Stale Telemetry Residue (Không Reset Latency và History)
* **Vị trí vi phạm:** [routes.py#L212, L361-L368](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L212)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  # Khi Controller mất kết nối (nhánh else):
  system_state["status"] = "controller_disconnected"
  system_state["is_controller_connected"] = False
  system_state["active_switches"] = 0
  system_state["current_bandwidth"] = 0.0
  system_state["predicted_bandwidth"] = 0.0
  system_state["packet_loss"] = 0.0
  # LỖI: latency_ms và history hoàn toàn không được reset!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi Ryu mất kết nối, Backend reset bandwidth và loss về 0 nhưng giữ nguyên `latency_ms`. Điều này khiến Dashboard tiếp tục hiển thị độ trễ cũ (stale metrics) hoặc số `10.0 ms` giả định. Đồng thời `history` vẫn lưu lại các điểm đo cũ gây sai lệch dự báo khi kết nối lại.
* **Phương án khắc phục:** Bổ sung `system_state["latency_ms"] = 0.0` (hoặc `None`) và `system_state["history"] = []` khi Ryu offline.

#### 7.5. Vi phạm Principle VIII.1 & VIII.3: Khởi Tạo Mảng History Tĩnh Gây Sai Lệch Dự Báo Ban Đầu
* **Vị trí vi phạm:** [routes.py#L224](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L224)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:** `"history": [0.0] * 5`
* **Phân tích kỹ thuật & Hậu quả:** Mảng 5 số `0.0` giả định khiến AI Predictor khi mạng rảnh rỗi (`bw = 0.0`) suy luận ra `predicted = 0.0 + 0.0 + 0.5 = 0.5 Mbps`. Hệ thống liên tục báo ảo 0.5 Mbps dù không có lưu lượng.
* **Phương án khắc phục:** Khởi tạo `history = []`. Khi chưa đủ `>= 3` mẫu đo thực tế, trả về `predicted_bandwidth = 0.0` (hoặc `None`).

#### 7.6. Vi phạm Principle VIII.2: Silent Failure ở Endpoint Điều Khiển `POST /api/network/control`
* **Vị trí vi phạm:** [routes.py#L556-L569](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L556-L569)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  apply_path_steering(target_p, match_fields=match_to_use)
  ...
  return {
      "success": True,
      "action": req.action,
      ...
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:** Hàm `apply_path_steering()` trả về `bool` (`True`/`False`), nhưng endpoint `/control` không hề kiểm tra giá trị này mà luôn trả về `{"success": True}`. Nếu Switch từ chối FlowMod hoặc Controller mất kết nối, người vận hành vẫn thấy báo "Thành công", trong khi phần cứng bên dưới chưa hề cài đặt rule.
* **Phương án khắc phục:** Kiểm tra `ok = apply_path_steering(...)`. Nếu `not ok`, raise `HTTPException(status_code=502, detail="Cài đặt FlowMod nắn luồng thất bại")`.

#### 7.7. Vi phạm Principle I & II: Can Thiệp Bẻ Luồng Thủ Công Vào Giải Thuật Đối Chứng Baseline 1
* **Vị trí vi phạm:** [routes.py#L341-L355](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L341-L355)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  elif system_state["mode"] == "BASELINE_1":
      if bw > (path_capacity * 0.8) and system_state["routing_state"] != "STEERED":
          alt_cands = [p for p in available_paths if str(p.get("path_id")) != default_path_id]
          alt_target = str(alt_cands[0]["path_id"]) if alt_cands else default_path_id
          ...
          apply_path_steering(alt_target, match_fields=elephant_match or {})
  ```
* **Phân tích kỹ thuật & Hậu quả:** Baseline 1 (Least-Loaded Dynamic Routing) phải do Ryu Controller tự động tính toán per-packet hoặc per-flow trên OpenFlow packet-in. Việc Backend can thiệp bằng if-else biến Baseline 1 thành phiên bản thô sơ của chính AI Policy, làm mất tính trung thực khi so sánh hiệu năng khoa học (Benchmark Truthfulness).
* **Phương án khắc phục:** Ở chế độ `BASELINE_1`, Backend chỉ đóng vai trò giám sát thụ động; việc đổi tuyến do Ryu Controller tự kích hoạt và đồng bộ ngược lên.

#### 7.8. Vi phạm Principle VIII.1 & VIII.3: Hardcoded Active Switches
* **Vị trí vi phạm:** [routes.py#L248](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L248)
* **Trạng thái:** `[ĐÃ SỬA MỘT PHẦN]`
* **Đánh giá mã hiện tại:** `system_state["active_switches"] = telemetry.get("active_switches", 0)` đã thay thế chuỗi hardcode `17`.

#### 7.9. Vi phạm Principle I, VIII.1 & X: Hardcoded Switch DPID, Thiếu match_fields
* **Vị trí vi phạm:** [routes.py#L116-L202](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L116-L202)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Hàm `apply_path_steering` đã loại bỏ hoàn toàn hardcode `s12`, `s14`, cổng `3, 4`. Hệ thống đã tích hợp `topology_service.get_path_steering_plan()` để sinh rules động từ đồ thị, kết hợp `extract_elephant_flow_match()` để nắn luồng voi hạt mịn và `invert_match_fields()` để định tuyến đối xứng hai chiều.

#### 7.10. Vi phạm Principle VIII.3 & II: Tự Chế Công Thức Tính Mất Gói Giả Lập
* **Vị trí vi phạm:** [routes.py#L291-L296](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L291-L296)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Đã xóa bỏ hoàn toàn công thức toán học mô hình hóa `((bw - cap) / bw) * 100.0`. Hiện tại `system_state["packet_loss"] = max(active_path_loss, of_loss)`, lấy trực tiếp từ Active Probing và OpenFlow Port Stats.

#### 7.11. Vi phạm Principle II & VIII.3: Vứt Bỏ Số Đo RTT Thực Nghiệm Của Active Probing
* **Vị trí vi phạm:** [routes.py#L270-L273](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L270-L273)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Code đã truyền `path_link_keys` vào `calculate_latency_ms()`. Phương thức này trong `monitor.py` đã ưu tiên tổng hợp số đo RTT thực nghiệm từ Active Probing Engine của các liên kết trên tuyến.

---


#### 7.12. Vi phạm Principle VIII.2 & IX.1: Nuốt Kết Quả Trả Về Của `apply_path_steering()` Tại TẤT CẢ 9 VỊ TRÍ Trong `routes.py`
* **Vị trí vi phạm:** [routes.py#L327, L333, L340, L350, L354, L504, L510, L556, L562](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L327)
* **Trạng thái:** `[CHƯA SỬA - SILENT FAILURE TOÀN HỆ THỐNG]`
* **Đoạn mã vi phạm:**
  ```python
  # Trong ryu_polling_loop():
  apply_path_steering(target_p, match_fields=match_to_use)            # L327 - Vứt bỏ boolean!
  apply_path_steering(default_path_id, match_fields=steered_match)    # L333 - Vứt bỏ!
  apply_path_steering(default_path_id, match_fields=None)             # L340 - Vứt bỏ!
  apply_path_steering(alt_target, match_fields=elephant_match or {})  # L350 - Vứt bỏ!
  apply_path_steering(default_path_id)                                # L354 - Vứt bỏ!

  # Trong POST /telemetry:
  apply_path_steering(target_p, match_fields=match_to_use)            # L504 - Vứt bỏ!
  apply_path_steering(default_path_id, match_fields=steered_match)    # L510 - Vứt bỏ!

  # Trong POST /control:
  apply_path_steering(target_p, match_fields=match_to_use)            # L556 - Vứt bỏ!
  apply_path_steering(default_path_id, match_fields=steered_match)    # L562 - Vứt bỏ!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Hàm `apply_path_steering()` thực thi giao tiếp REST với Ryu Controller và trả về `bool` (`True` nếu mọi switch nạp rule thành công, `False` nếu thất bại). Tuy nhiên, **ở toàn bộ 9 vị trí gọi hàm này trong `routes.py`**, giá trị trả về bị bỏ qua hoàn toàn.
  * Biến trạng thái `system_state["routing_state"]` và `system_state["active_path_id"]` bị ép gán thành công trước hoặc ngay sau lệnh gọi, bất chấp Ryu Controller có bị sập hoặc switch từ chối.
  * Hậu quả: Vi phạm nghiêm trọng **Principle VIII.2 (Cấm nuốt lỗi)** và **Principle IX.1 (Toàn vẹn trạng thái hệ thống)**. Dashboard hiển thị tuyến màu cam "STEERED" thành công trong khi dưới tầng vật lý Mininet lưu lượng vẫn nghẽn trên tuyến cũ.
* **Phương án khắc phục:** Bắt buộc kiểm tra `ok = apply_path_steering(...)`. Nếu `not ok`:
  * Không cập nhật `system_state["routing_state"] = "STEERED"`.
  * Tại endpoint `POST /control`: Trả về HTTP 502 Bad Gateway kèm lý do thất bại chi tiết.
  * Ghi log cảnh báo `logger.error` nêu rõ switch nào thất bại.

#### 7.13. Vi phạm Principle VIII.1 & VIII.2: Khởi Tạo Trạng Thái Số Đo Giả `system_state["latency_ms"] = 10.0` Khi Vừa Bật Server
* **Vị trí vi phạm:** [routes.py#L212](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L212)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  system_state = {
      "status": "waiting_controller",
      "is_controller_connected": False,
      "active_switches": 0,
      "current_bandwidth": 0.0,
      "predicted_bandwidth": 0.0,
      "latency_ms": 10.0,  # VI PHẠM: Gán cứng 10.0 ms số đo giả mạo!
      "packet_loss": 0.0,
      ...
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi backend vừa khởi động và Controller chưa kết nối (`is_controller_connected: False`), hệ thống lại hiển thị độ trễ `10.0 ms`. Đây là số liệu giả tạo (fake metric) không qua đo đạc thực nghiệm.
* **Phương án khắc phục:** Khởi tạo `latency_ms = 0.0` tại L212.

#### 7.14. Vi phạm Principle VIII.2 & IX.4: Bỏ Quên Reset `top_flows`, `steered_match`, `active_probe_links` Khi Controller Disconnect (Zombie State)
* **Vị trí vi phạm:** [routes.py#L361-L368](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L361-L368)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  else:
      system_state["status"] = "controller_disconnected"
      system_state["is_controller_connected"] = False
      system_state["active_switches"] = 0
      system_state["current_bandwidth"] = 0.0
      system_state["predicted_bandwidth"] = 0.0
      system_state["packet_loss"] = 0.0
      system_state["active_flows"] = []
      system_state["down_links"] = []
      # LỖI: Bỏ quên reset latency_ms, top_flows, steered_match, port_events, active_probe_links!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi Controller ngắt kết nối, danh sách Top Heavy Flows cũ và các liên kết thăm dò probe cũ vẫn tồn tại trong RAM và tiếp tục được trả về qua API. Vi phạm **Principle IX.4 (Zombie State Cleanup)**.
* **Phương án khắc phục:** Bổ sung reset toàn bộ: `system_state["latency_ms"] = 0.0`, `system_state["top_flows"] = []`, `system_state["steered_match"] = None`, `system_state["active_probe_links"] = {}`, `system_state["history"] = []`.

#### 7.15. Vi phạm Principle X, VIII.2 & VIII.8: `POST /telemetry` Bị Cô Lập Không Cập Nhật Online Status & Nhiễm Độc Default Schema
* **Vị trí vi phạm:** [routes.py#L445-L474](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L445-L474)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  @router.post("/telemetry")
  def receive_telemetry(telemetry: TelemetryData):
      system_state["current_bandwidth"] = telemetry.bandwidth_mbps
      system_state["latency_ms"] = telemetry.latency_ms
      system_state["packet_loss"] = telemetry.packet_loss
      # LỖI 1: Không set is_controller_connected = True hay status = "online"!
      # LỖI 2: telemetry.latency_ms và packet_loss bị Pydantic gán mặc định ngầm 12.0 ms và 0.01 loss!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Nếu client đẩy telemetry qua endpoint này, hệ thống vẫn giữ nguyên `status: waiting_controller`. Đồng thời, nếu client không truyền độ trễ hay mất gói, Pydantic schema tự động gán `12.0 ms` và `0.01` (1%), đầu độc trực tiếp `system_state`.
* **Phương án khắc phục:** Cập nhật `is_controller_connected = True`, `status = "online"`, và kiểm tra trường bắt buộc thay vì nhận giá trị mặc định ngầm.

---


#### 7.16. Vi phạm Principle IX.1: Race Condition Trên Biến Toàn Cục `system_state` Giữa Async Loop và Worker Threads
* **Vị trí vi phạm:** [routes.py#L206-L225](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L206-L225)
* **Trạng thái:** `[CHƯA SỬA - RỦI RO CONCURRENCY NGUY HIỂM]`
* **Phân tích kỹ thuật & Hậu quả:**
  * Trong kiến trúc FastAPI/Starlette, các endpoint được khai báo bằng hàm đồng bộ chuẩn `def` (như `def receive_telemetry`, `def control_network`, `def get_network_status`) sẽ được đẩy sang thực thi trên các worker thread độc lập của `ThreadPoolExecutor`.
  * Trong khi đó, `async def ryu_polling_loop()` và `async def websocket_telemetry_endpoint()` chạy trên luồng chính (Main Thread Event Loop).
  * Tất cả các luồng này đều đọc và ghi đồng thời vào một biến từ điển Python toàn cục duy nhất `system_state` (đặc biệt là thao tác `.append()` và `.pop(0)` trên mảng `system_state["history"]`) mà **hoàn toàn không có bất kỳ cơ chế khóa đồng bộ nào (`threading.Lock`)**.
  * Hậu quả: Dễ dẫn đến lỗi `IndexError: pop from empty list`, rách dữ liệu (Data Race Condition), làm sai lệch chuỗi đầu vào của mô hình dự báo AI và xung đột cờ trạng thái điều phối nắn luồng.
* **Phương án khắc phục:** Bọc các thao tác cập nhật và đọc `system_state` bằng một `threading.Lock()` an toàn luồng, hoặc chuyển đổi toàn bộ các sync endpoint sang `async def`.

#### 7.17. Vi phạm Principle VIII.2: Nuốt Lỗi Khi Ngưỡng Bẻ Tuyến Nằm Ngoài Khoảng Hợp Lệ Tại `set_threshold_ratio()`
* **Vị trí vi phạm:** [policy.py#L74-L81](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L74-L81) và [routes.py#L528-L531](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L528-L531)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  def set_threshold_ratio(self, ratio: float) -> None:
      if 0.1 <= ratio <= 1.0:
          self.surge_threshold_ratio = float(ratio)
          ...
      # LỖI: Nếu ratio < 0.1 hoặc ratio > 1.0 (ví dụ 0.05 hoặc 1.5), hàm âm thầm BỎ QUA không làm gì!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi người dùng gửi yêu cầu `POST /control` với `surge_threshold_ratio` không hợp lệ (ví dụ `1.5` hoặc `-0.5`), hàm `set_threshold_ratio` âm thầm bỏ qua mà không ném lỗi. Endpoint `POST /control` vẫn trả về `{"success": True}`, khiến người quản trị tưởng rằng ngưỡng đã được thay đổi nhưng thực tế hệ thống vẫn giữ nguyên ngưỡng cũ.
* **Phương án khắc phục:** Ném `ValueError(f"Tỷ lệ ngưỡng không hợp lệ: {ratio}, yêu cầu nằm trong đoạn [0.1, 1.0]")` để endpoint trả về HTTP 400 Bad Request.

---

### BƯỚC 8: [backend_ai/api/websocket.py](file:///home/pbl4/PBL4/backend_ai/api/websocket.py)
> **Vai trò:** Kênh phát luồng Telemetry thời gian thực (1Hz) cho Frontend Web NOC Dashboard.

#### 8.1. Vi phạm Principle IX.1, IX.2 & XI.2: Lỗi Crash Nghiêm Trọng `KeyError: 'active_path'` (Blocker P0)
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L65](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L65)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  telemetry_payload = {
      "status": system_state["status"],
      "current_bandwidth": current_bw,
      "predicted_bandwidth": predicted_bw,
      "latency_ms": system_state["laten
      cket_loss"],
      "active_path": system_state["active_path"],  # LỖI: KeyError 'active_path'
      "mode": system_state["mode"],
      ...
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi tái cấu trúc `system_state` trong [routes.py#L206-L225](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L206-L225), trường `active_path` đã bị xóa để thay bằng `active_path_id` và `routing_state`.
  * Do không thực hiện **Touchpoint Audit (Principle IX.1)**, `websocket.py` bị bỏ quên. Ngay khi có bất kỳ WebSocket client nào kết nối tới `/ws/telemetry`, tiến trình văng ngoại lệ `KeyError: 'active_path'` và sập toàn bộ kết nối WebSocket!
* **Phương án khắc phục (Đã thực hiện):** Đồng bộ cấu trúc dữ liệu với `get_network_status().model_dump()`, sử dụng `active_path_id` và `routing_state`, loại bỏ hoàn toàn khóa legacy `active_path`.

#### 8.2. Vi phạm Principle VIII.2 & VIII.3: Broadcast Dữ Liệu Đọng Khi Offline
* **Vị trí vi phạm:** [websocket.py#L55-L73](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L55-L73)
* **Trạng thái:** `[ĐÃ SỬA MỘT PHẦN - CÒN TỒN TẠI LỖI SỬA ĐỐI PHÓ (COSMETIC PATCH)]`
* **Phân tích kỹ thuật & Hậu quả:** 
  * Trước đây, khi Ryu ngắt kết nối, WebSocket vẫn tiếp tục đẩy payload mỗi giây với các trường cũ.
  * Bản vá trước đây gán cứng các biến thành `0.0`, `[]`, `False` ngay trong `websocket.py` khi `not is_controller_connected`. Tuy nhiên, cách sửa này vi phạm Nguyên tắc VIII.3 (gán số đo giả lập 0.0ms độ trễ và 0% mất gói khi mất mạng) và gây lệch nguồn chân lý SSOT với REST API (xem chi tiết mục 8.5).

#### 8.3. Vi phạm Principle XI.2 & X: Thiếu Đồng Bộ Các Trường Trạng Thái Cốt Lõi
* **Vị trí vi phạm:** [websocket.py#L59-L71](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L59-L71)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Payload thiếu trường `is_controller_connected`, `active_path_id`, `routing_state`, `active_path_capacity_mbps`.
* **Phương án khắc phục (Đã thực hiện):** Bổ sung đầy đủ các trường này vào payload thông qua `status_obj = get_network_status()` đồng bộ với schema `NetworkStatusResponse`.

#### 8.4. Vi phạm Principle VIII.3: Chú Thích Định Hướng Mô Phỏng Giả Lập
* **Vị trí vi phạm:** [websocket.py#L55](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L55)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:** `# Tự động phát sinh dòng telemetry mô phỏng nếu không có controller thật kết nối`
* **Phân tích kỹ thuật & Phương án khắc phục:** Đã loại bỏ hoàn toàn dòng chú thích thể hiện tư duy giả lập số liệu vi phạm Principle VIII.3.

#### 8.5 (MỚI). Vi phạm Principle VIII.2, VIII.3 & X: Sửa Đối Phó (Cosmetic Patch) Gán Mock 0.0 & Lệch SSOT Với REST API
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L58-L67](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L58-L67)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  # Principle VIII.2 & VIII.3: Khi Controller ngắt kết nối, triệt tiêu toàn bộ số đo đọng (stale metrics)
  if not telemetry_payload.get("is_controller_connected", False):
      telemetry_payload["current_bandwidth"] = 0.0
      telemetry_payload["predicted_bandwidth"] = 0.0
      telemetry_payload["latency_ms"] = 0.0
      telemetry_payload["packet_loss"] = 0.0
      telemetry_payload["active_switches"] = 0
      telemetry_payload["top_flows"] = []
      telemetry_payload["surge_active"] = False
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  1. **Tạo số đo Mock vi phạm Principle VIII.3 & VIII.6:** Khi Controller rớt kết nối, việc gán `latency_ms = 0.0` và `packet_loss = 0.0` là ngụy tạo trạng thái lý tưởng (0ms trễ, 0% rớt gói) cho một hệ thống đang bị mất kết nối hoàn toàn. Điều này vi phạm nghiêm trọng quy tắc *"Never fail silently or substitute fake defaults to 'keep the UI pretty'"*.
  2. **Split-Brain Inconsistency (Lệch nguồn chân lý SSOT):** Trong `backend_ai/api/routes.py` (hàm `ryu_polling_loop` L360-L368), khi Ryu ngắt kết nối, `system_state` quên reset `latency_ms`, `top_flows`, `surge_active`. Thay vì sửa triệt để tại gốc dữ liệu `system_state` trong `routes.py`, `websocket.py` lại viết code vá tạm bợ cục bộ (patching at the edge).
  3. **Hệ quả phân mảnh:** Cùng một thời điểm Controller ngắt kết nối:
     - Client gọi REST API `GET /api/network-status` vẫn nhận dữ liệu đọng cũ (`latency_ms: 15.2`, `top_flows: [...]`).
     - Client kết nối qua WebSocket lại nhận dữ liệu bị đè cục bộ (`latency_ms: 0.0`, `top_flows: []`).
     Hai kênh API của cùng một backend trả về 2 kết quả mâu thuẫn nhau cho cùng một trạng thái hệ thống.
* **Phương án khắc phục chuẩn kiến trúc (Đã thực hiện):**
  - Xóa bỏ hoàn toàn khối gán đè cục bộ trong `websocket.py`.
  - Chuyển toàn bộ logic dọn dẹp số đo khi mất kết nối về SSOT tại `routes.py:ryu_polling_loop`: khi controller offline, gán `system_state["latency_ms"] = None` (phản ánh trung thực trạng thái mất kết nối, không tạo mock số đo 0.0ms), `system_state["packet_loss"] = None`, `system_state["top_flows"] = []`, `system_state["surge_active"] = False`, `system_state["port_events"] = []`, `system_state["active_probe_links"] = {}`. WebSocket chỉ việc serialize trung thực `get_network_status().model_dump()`.

#### 8.6 (MỚI). Vi phạm Principle IX.4: Bỏ Sót Zombie Cache `port_events` Khi Controller Ngắt Kết Nối
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L68-L73](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L68-L73)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  telemetry_payload["port_events"] = system_state.get("port_events", [])
  telemetry_payload["active_probe_links"] = (
      system_state.get("active_probe_links", {})
      if telemetry_payload.get("is_controller_connected", False)
      else {}
  )
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  - Khi `is_controller_connected` là `False`, `active_probe_links` được reset về `{}`, nhưng `port_events` lại được gán thẳng từ `system_state.get("port_events", [])` mà không có điều kiện kiểm tra kết nối.
  - Do `system_state["port_events"]` không hề được dọn dẹp trong `routes.py` khi rớt mạng Ryu, danh sách sự kiện cổng cũ (link down/up của phiên trước) tiếp tục bị đẩy lên WebSocket như thể đang xảy ra ở phiên hiện tại.
  - Vi phạm trực tiếp **Principle IX.4** (*State Lifecycle & Zombie Cache Clearance*).
* **Phương án khắc phục (Đã thực hiện):** Khi Controller ngắt kết nối trong `ryu_polling_loop`, reset triệt để `system_state["port_events"] = []` và `system_state["active_probe_links"] = {}`. Khởi tạo mặc định các trường này trong `system_state`.

#### 8.7 (MỚI). Vi phạm Principle IX.1 & X: Tiêm Tùy Tiện Trường Ngoài Schema Phá Vỡ Contract Của `NetworkStatusResponse`
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L68-L73](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L68-L73)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  status_obj = get_network_status()
  telemetry_payload = status_obj.model_dump()
  ...
  telemetry_payload["port_events"] = ...
  telemetry_payload["active_probe_links"] = ...
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  - Dòng L54 ghi chú: `# Đồng bộ toàn diện cấu trúc payload với NetworkStatusResponse (Principle IX.1, X, XI.2)`.
  - Tuy nhiên, trong [backend_ai/schemas.py#L71-L90](file:///home/pbl4/PBL4/backend_ai/schemas.py#L71-L90), lớp `NetworkStatusResponse` hoàn toàn **không khai báo** hai trường `port_events` và `active_probe_links`.
  - Việc lấy `status_obj.model_dump()` rồi tùy tiện tiêm thêm các khóa tự do biến payload thành một untyped dictionary không được kiểm soát bởi Pydantic schema validator. Điều này dẫn đến sự sai lệch dữ liệu (Schema Drift) giữa REST endpoint `/api/network-status` (chỉ trả các trường trong Pydantic) và WebSocket `/ws/telemetry` (trả thêm các trường tự biên tự diễn).
* **Phương án khắc phục (Đã thực hiện):**
  - Khai báo tường minh hai trường `port_events: List[Dict[str, Any]] = Field(default=[])` và `active_probe_links: Dict[str, Any] = Field(default={})` vào trong `NetworkStatusResponse` trong `schemas.py`.
  - Hàm `get_network_status()` nạp trực tiếp dữ liệu này vào model Pydantic.
  - Loại bỏ hoàn toàn thao tác gán thủ công `telemetry_payload["..."] = ...` trong `websocket.py`. Payload WebSocket hoàn toàn là output từ `status_obj.model_dump()`.

#### 8.8 (MỚI). Vi phạm Principle VIII.1 & VIII.7: Lạm Dụng `.get()` Phòng Thủ Ngầm & Bắt Ngoại Lệ Bao Trùm Thiếu `exc_info=True`
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L39-L42](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L39-L42) và [L81-L84](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L81-L84)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  except Exception as e:
      client_info = getattr(websocket, "client", "unknown")
      logger.warning(f"[WebSocket Warning] Lỗi kết nối luồng telemetry với client {client_info}: {e}")
      manager.disconnect(websocket)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  1. **Lạm dụng `.get()`:** `telemetry_payload.get("is_controller_connected", False)` ngụy trang giá trị mặc định `False` nếu trường bị thiếu, vi phạm Agent Mistakes Mục 1 (Zero Silent Fallbacks).
  2. **Bắt ngoại lệ bao trùm nuốt lỗi sập backend:** Khối `try...except Exception as e` bao trùm toàn bộ vòng lặp `while True`. Nếu hàm `get_network_status()` bên trong gặp lỗi cú pháp, `KeyError` do thiếu metadata, hoặc lỗi suy diễn AI, nó sẽ bị bắt chung vào khối này, ghi log mức `WARNING` với thông báo *"Lỗi kết nối luồng telemetry với client..."* mà **hoàn toàn không có `exc_info=True`**.
  3. **Hệ quả:** Lỗi logic nội bộ nghiêm trọng ở backend bị ngụy trang thành lỗi rớt mạng của client, che giấu hoàn toàn nguyên nhân gốc rễ và vị trí dòng lệnh bị crash.
* **Phương án khắc phục (Đã thực hiện):**
  - Tách biệt rõ ràng: Ngoại lệ tầng ứng dụng / dữ liệu được bọc riêng và log bằng `logger.error(..., exc_info=True)` theo Principle VIII.7.
  - Ngoại lệ tầng mạng socket (`WebSocketDisconnect`, `ConnectionResetError`, `BrokenPipeError`) được xử lý riêng biệt ở mức INFO.
  - Sử dụng truy cập chỉ mục trực tiếp `telemetry_payload["is_controller_connected"]` để Fail-Fast nếu dữ liệu thiếu trường, không dùng `.get()` ngầm.

#### 8.9 (MỚI). Vi phạm Principle XII: Mã Chết (Dead Code) `ConnectionManager.broadcast` & Zombie State `active_connections`
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L21-L43](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L21-L43)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  class ConnectionManager:
      def __init__(self):
          self.active_connections: List[WebSocket] = []
      ...
      async def broadcast(self, message: dict):
          for connection in list(self.active_connections):
              ...
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  - Kiểm tra toàn bộ mã nguồn dự án (`grep -rn "broadcast" backend_ai/`), phương thức `manager.broadcast()` **hoàn toàn không bao giờ được gọi**.
  - Mỗi client kết nối vào endpoint `/ws/telemetry` đều tự duy trì một vòng lặp `while True` riêng để tự gửi qua `await websocket.send_json(telemetry_payload)`.
  - Danh sách `self.active_connections` được thêm vào ở `connect()` và xóa ở `disconnect()` nhưng không dùng vào bất kỳ mục đích nghiệp vụ nào.
  - Vi phạm trực tiếp **Principle XII** (*Dead Code Elimination & Refactoring Hygiene: All obsolete entities, dead variables, orphaned lookup sets... MUST be completely purged immediately*).
* **Phương án khắc phục (Đã thực hiện):**
  - Đã xóa bỏ hoàn toàn phương thức `broadcast()` và dọn sạch danh sách orphaned state `self.active_connections` trong `ConnectionManager`.
  - Tinh giản `ConnectionManager` thành lớp quản lý vòng đời socket không lưu trữ trạng thái thừa (Zero Dead Code & Zero Zombie State).

#### 8.10 (MỚI). Vi phạm Principle V & VIII.1: Magic Number `asyncio.sleep(1.0)` Làm Giảm 50% Độ Phân Giải Telemetry
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L76](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L76)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đoạn mã vi phạm:** `await asyncio.sleep(1.0)`
* **Phân tích kỹ thuật & Hậu quả:**
  - **Principle V** quy định rõ: *"Every timeline scenario MUST align with system observation windows (0.5s polling, 2.0s topology cache, 20-sample AI sequence window)..."*
  - Vòng lặp thu thập telemetry ở backend (`ryu_polling_loop()` tại `routes.py:374`) hoạt động với chu kỳ `0.5s`.
  - Việc `websocket.py` hardcode con số `1.0` (1Hz) khiến WebSocket bỏ qua 50% mẫu dữ liệu thời gian thực được thu thập từ Ryu, làm giảm độ mượt và làm chậm thời gian phản hồi của biểu đồ NOC Frontend khi xảy ra nghẽn mạng đột biến.
* **Phương án khắc phục (Đã thực hiện):**
  - Khai báo hằng số cấu hình SSOT `TELEMETRY_POLL_INTERVAL_SEC = 0.5` trong [network/config.py](file:///home/pbl4/PBL4/network/config.py).
  - Đồng bộ cả `routes.py:ryu_polling_loop` và `websocket.py:websocket_telemetry_endpoint` sử dụng `TELEMETRY_POLL_INTERVAL_SEC` (0.5s).
  - Loại bỏ các docstring ghi chú cố định `1Hz` / `1s/lần`.

#### 8.11 (MỚI). Rủi Ro Kiến Trúc & Hiệu Năng: Vòng Lặp Polling Độc Lập Cho Từng Client (Per-Client Heavy Graph Polling Loop)
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L53-L76](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L53-L76)
* **Trạng thái:** `[CHƯA SỬA - PERFORMANCE BOTTLENECK HAZARD]`
* **Phân tích kỹ thuật & Hậu quả:**
  - Hiện tại, mỗi khi có $N$ tab trình duyệt NOC kết nối vào WebSocket, backend sẽ sinh ra $N$ coroutine chạy song song.
  - Mỗi coroutine cứ mỗi 1 giây lại tự gọi `get_network_status()`. Hàm này kích hoạt `topology_service.discover_transit_paths()` để chạy thuật toán Dijkstra, tính chi phí OSPF, phân loại candidate paths và serialize Pydantic model.
  - Khi có nhiều dashboard hoặc giám sát viên cùng mở theo dõi, máy chủ backend AI sẽ bị nghẽn CPU do phải tính đi tính lại đồ thị mạng một cách dư thừa, làm chậm trễ các tác vụ điều phối OpenFlow quan trọng.
* **Phương án khắc phục:**
  - Tách bạch vai trò Producer - Consumer: Để background loop duy nhất (`ryu_polling_loop`) tính toán và chuẩn bị sẵn `latest_telemetry_snapshot`.
  - Vòng lặp WebSocket của các client chỉ việc đọc snapshot đã tính sẵn (hoặc nhận qua `asyncio.Queue` / broadcast) và gửi đi, triệt tiêu 100% việc tính toán lặp đồ thị mạng.

#### 8.12 (MỚI). Vi phạm Principle IX.1 & Thread-Safety: Nguy Cơ Race Condition / Time Skew Khi Đọc Trạng Thái Rời Rạc
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L55-L73](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L55-L73)
* **Trạng thái:** `[CHƯA SỬA - RACE CONDITION & DATA SKEW]`
* **Đoạn mã vi phạm:**
  ```python
  status_obj = get_network_status()         # Đọc cycle T
  telemetry_payload = status_obj.model_dump()
  ...
  telemetry_payload["port_events"] = system_state.get("port_events", [])      # Đọc cycle T+1
  telemetry_payload["active_probe_links"] = system_state.get(...)             # Đọc cycle T+1
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  - `websocket.py` trước tiên gọi hàm `get_network_status()` để chụp một phần trạng thái mạng, sau đó ở các dòng tiếp theo mới tiếp tục truy cập trực tiếp vào từ điển chia sẻ mutable `system_state` để lấy `port_events` và `active_probe_links`.
  - Do tiến trình nền `ryu_polling_loop()` cập nhật liên tục vào `system_state` mà không thông qua bất kỳ cơ chế khóa đồng bộ (lock) hay tạo bản sao nguyên khối (atomic snapshot) nào, giữa hai thời điểm đọc này `system_state` có thể đã bị ghi đè bởi chu kỳ polling mới.
  - **Hệ quả:** Dữ liệu gửi xuống client bị trượt thời gian (Time Skew), trong đó `status_obj` mang giá trị băng thông/độ trễ của chu kỳ cũ nhưng `port_events` hay `active_probe_links` lại mang sự kiện của chu kỳ mới, dẫn đến xung đột trạng thái hiển thị trên Dashboard NOC.
* **Phương án khắc phục:**
  - Gom toàn bộ việc thu thập trạng thái vào một điểm chụp duy nhất (Atomic Snapshot) bên trong `get_network_status()`, không đọc chắp vá thêm các trường ngoài từ điển `system_state` tại tầng phát WebSocket.

#### 8.13 (MỚI). Vi phạm Principle VII & Clean Lifecycle: Rò Rỉ Coroutine Khi Client Ngắt Kết Nối Nửa Chừng (Half-Open Connection Leak)
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L53-L77](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L53-L77)
* **Trạng thái:** `[CHƯA SỬA - RESOURCE LEAK HAZARD]`
* **Đoạn mã vi phạm:**
  ```python
  while True:
      ...
      await websocket.send_json(telemetry_payload)
      await asyncio.sleep(1.0)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  - Vòng lặp `while True` là một luồng phát đơn hướng (One-Way Streaming) thuần túy chỉ gọi `send_json` rồi `sleep(1.0)`. Nó hoàn toàn **không gọi `websocket.receive_text()` hoặc `websocket.receive()`** để lắng nghe tín hiệu từ phía client hoặc cơ chế ping/pong heartbeat từ giao thức WebSocket.
  - Khi client bị rớt mạng bất thường (cúp điện, treo máy, đóng browser đột ngột mà TCP FIN/RST không được gửi đi hoàn chỉnh - trạng thái Half-Open Connection), socket của hệ điều hành vẫn giữ kết nối mở cho đến khi buffer gửi bị đầy hoặc hết timeout TCP (thường mất từ vài chục giây đến hàng chục phút).
  - Trong suốt khoảng thời gian đó, coroutine vẫn tiếp tục chạy vô nghĩa, tính toán telemetry và tiêu tốn CPU/RAM của server.
  - Vi phạm trực tiếp **Principle VII** (*Clean Lifecycle: Đảm bảo giải phóng sạch sẽ tài nguyên, không để lại tiến trình hay coroutine zombie treo lơ lửng*).
* **Phương án khắc phục:**
  - Bổ sung cơ chế Heartbeat / Ping-Pong hoặc sử dụng `asyncio.gather` / `asyncio.wait` để vừa phát dữ liệu vừa lắng nghe `receive()` từ client; khi nhận `WebSocketDisconnect` thì hủy (cancel) coroutine phát ngay lập tức.

---

### BƯỚC 9: [backend_ai/main.py](file:///home/pbl4/PBL4/backend_ai/main.py)
> **Vai trò:** Điểm khởi chạy ứng dụng FastAPI và quản lý vòng đời (Lifespan).

#### 9.1. Vi phạm Principle X & VIII: Chưa Tích Hợp Validator Khởi Động (Startup Gatekeeper)
* **Vị trí vi phạm:** [main.py#L23-L29](file:///home/pbl4/PBL4/backend_ai/main.py#L23-L29)
* **Trạng thái:** `[CHƯA SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Chưa gọi `validate_topology_metadata` trong hàm `lifespan`. Hệ thống không có chốt chặn tự động bảo vệ dữ liệu mạng lúc bật server.
* **Phương án khắc phục:** Gọi thẩm định metadata ngay khi server bắt đầu khởi chạy; nếu có lỗi đồ thị thì raise `RuntimeError` dừng tiến trình ngay lập tức.

#### 9.2. Vi phạm Principle VIII.7: Thiếu Tag Cảnh Báo Cho Cấu Hình Terminal
* **Vị trí vi phạm:** [main.py#L9-L13](file:///home/pbl4/PBL4/backend_ai/main.py#L9-L13)
* **Trạng thái:** `[CHƯA SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Khối `try...except` cấu hình `sys.stdout.reconfigure` thiếu tag bắt buộc `# WARNING: SILENT_EXCEPTION_ALLOWED - [REASON]`.
* **Phương án khắc phục:** Bổ sung tag cảnh báo chuẩn Hiến pháp.

---


#### 9.3. Vi phạm Principle VIII.7 & IX.4: Thiếu Graceful Shutdown Await Và Done Callback Cho `polling_task`
* **Vị trí vi phạm:** [main.py#L22-L28](file:///home/pbl4/PBL4/backend_ai/main.py#L22-L28)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  @asynccontextmanager
  async def lifespan(app: FastAPI):
      polling_task = asyncio.create_task(ryu_polling_loop())
      yield
      polling_task.cancel()  # LỖI: Cancel nhưng không await task kết thúc!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Lệnh `polling_task.cancel()` không được theo sau bởi `await polling_task` trong khối bắt lỗi `asyncio.CancelledError`. Khi server FastAPI tắt, tiến trình có thể ném cảnh báo `RuntimeWarning: Task was destroyed but it is pending!`.
  * Đồng thời, task chạy nền không có `done_callback` hay cơ chế giám sát ngoại lệ: nếu `ryu_polling_loop` bị văng lỗi nghiêm trọng chưa được bắt, task sẽ âm thầm chết mà không có bất kỳ dòng log nào cảnh báo cho quản trị viên, khiến hệ thống tê liệt thu thập số liệu.
* **Phương án khắc phục:** Thêm callback ghi nhận lỗi sập task và thực hiện graceful shutdown chuẩn:
  ```python
  polling_task.cancel()
  try:
      await polling_task
  except asyncio.CancelledError:
      pass
  ```

---

### PHỤ LỤC: CÁC NỘI DUNG CHUNG & TỆP TÀN DƯ

#### 1. [backend_ai/services/path_tracer.py](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py) - Vi phạm Principle XII (Dead Code Elimination)
* **Trạng thái thực tế:** `[ĐÃ XÓA HOÀN TOÀN KHỎI MÃ NGUỒN - TUÂN THỦ NGUYÊN TẮC XII]`
* **Đánh giá kiểm toán:** Qua rà soát cây thư mục thực tế, tệp `backend_ai/services/path_tracer.py` và bộ test tương ứng `tests/test_path_tracer.py` đã được gỡ bỏ hoàn toàn khỏi cây thư mục sản phẩm (chuyển vào lưu trữ tại `backup/`). Hệ thống đã tuân thủ triệt để Principle XII.

#### 2. Toàn Bộ Tầng 2: Vi phạm Kỷ Luật Ghi Log Cấu Trúc (Principle VIII.7)
* **Nguyên tắc vi phạm:** **Principle VIII.7 (Mandatory Error Context & Structured Logging)**
* **Vị trí vi phạm:** Xuất hiện xuyên suốt trong `main.py`, `routes.py`, `topology_service.py`, `policy.py`, `predictor.py`.
* **Phân tích kỹ thuật:** Thay vì dùng module `logging` chuẩn (`logger.error(...)`, `logger.warning(...)` kèm `exc_info=True`), hầu hết các file đều dùng lệnh `print(...)` hoặc `sys.stderr.write(...)`.
* **Phương án khắc phục:** Chuyển đổi toàn bộ lệnh `print()` thông báo lỗi/cảnh báo sang `logger.error` và `logger.warning`.

---

## KẾ HOẠCH HÀNH ĐỘNG KHẮC PHỤC THEO THỨ TỰ THỰC THI 9 BƯỚC

```
+---------------------------------------------------------------------------------------------------------------------------------+
|                                    BẢNG KẾ HOẠCH HÀNH ĐỘNG THEO THỨ TỰ THỰC THI 9 BƯỚC                                          |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| B. | Mức độ   | Tác vụ khắc phục cụ thể                                 | Tệp liên quan                   | Nguyên tắc          |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 1  | P2 (Data)| [Miễn trừ UI] Switch 3, 5 giữ nhãn phục vụ hiển thị NOC | backend_ai/config/              | II                  |
|    |          | Xác nhận 16 link host-to-switch đầy đủ trong metadata   |   topology_metadata.json        | X, VIII.1           |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 2  | P2 (Gate)| Xóa .lstrip("s") lọc tiền tố giòn, chuẩn hóa ID         | backend_ai/utils/               | XI.6                |
|    |          | Thêm policy_thresholds & zones vào required_root_keys   |   topology_validator.py         | X, VIII.2           |
|    |          | Sẵn sàng hàm validate_topology_metadata                 |                                 | X, VIII             |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 3  | P2 (Sche)| Xóa bỏ default ngầm: latency, loss, capacity, delay     | backend_ai/schemas.py           | VIII.2, VIII.8      |
|    |          | Xóa defaults ngầm trong TopFlowInfo & TopologyNode      |                                 | VIII.2, VIII.8      |
|    |          | Xóa bỏ hardcode confidence_score = 0.95                 |                                 | VIII.1, VIII.3      |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 4  | P2 (AI)  | Xóa mock data torch.randn trong train.py                | backend_ai/ai/train.py          | VIII.3              |
|    |          | Gắn tag WARNING & xóa +0.5M ảo khi idle ở predictor     | backend_ai/ai/predictor.py      | VIII.4, VIII.3      |
|    |          | Cài __call__ ném RuntimeError cho Stub trong model.py   | backend_ai/ai/model.py          | VIII.2, IX.2        |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 5  | P0-P1    | P0: Xóa triệt để đoạn ghi đè băng thông ảo L725-726     | backend_ai/services/            | VIII.1, VIII.2      |
|    | (Topo)   | P1: Thay return dummy dict bằng raise KeyError L1385    |   topology_service.py           | VIII.2              |
|    |          | P1: Sửa lệch pha .lstrip("s") giữa adj và DFS tìm đường |                                 | XI.6, IX.1          |
|    |          | P1: Nâng cấp adj hỗ trợ đa đồ thị Multi-Graph           |                                 | XI.7                |
|    |          | P1: Xóa bỏ lọc type=="wan" và phân chia chiều bằng "core"|                                | XI.5, XI.6          |
|    |          | P1: Sinh rule nắn luồng end-to-end cho tuyến > 3 hops   |                                 | XI.3                |
|    |          | P1: Sửa xóa gọt .lstrip("s") & đè link trong load_meta  |                                 | XI.6, XI.7          |
|    |          | P1: max_depth động theo len(adj) thay vì gán cứng 6     |                                 | XI.1, XI.5          |
|    |          | P1: Fail-fast KeyError khi thiếu port (xóa cổng 0 ngầm) |                                 | VIII.2, II          |
|    |          | P2: Xóa filter(isdigit) L498 & .lstrip("s") L642        |                                 | XI.6                |
|    |          | P2: Tra cứu link host từ metadata, xóa delay=1ms, port=1|                                 | VIII.1, X           |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 6  | P1 (Poli)| Khử triệt để capacity_mbps bị None khi init             | backend_ai/decision/policy.py   | IX.2                |
|    |          | Nạp trọng số alpha, beta, gamma từ metadata thresholds  |                                 | VIII.1, X           |
|    |          | Xóa silent defaults 1.0M và 1.0ms trong hàm Cost        |                                 | VIII.2, VIII.8      |
|    |          | Xóa silent guessing candidate_paths[0]                  |                                 | VIII.2, VIII.6      |
|    |          | Xóa bỏ nuốt ngoại lệ fallback về "DEFAULT"              |                                 | VIII.2, VIII.6      |
|    |          | Cấu hình hóa các magic numbers (divisor 100.0, 9999.0)  |                                 | VIII.1, VIII.6      |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 7  | P0-P1    | P0: Sửa crash TypeError khi cap=None tại CẢ 3 VỊ TRÍ    | backend_ai/api/routes.py        | IX.2, VIII.2        |
|    | (Rout)   |     (/status, /control, và ryu_polling_loop)            |                                 |                     |
|    |          | P0: Bắt buộc kiểm tra return apply_path_steering ở CẢ 9 |                                 | VIII.2, IX.1        |
|    |          |     VỊ TRÍ; cấm nuốt lỗi gán STEERED khi switch fail    |                                 |                     |
|    |          | P1: Thu hẹp đo thắt cổ chai về Scoped Path (xóa max mạng)|                                | VI                  |
|    |          | P1: Giải quyết xung đột Dual Telemetry Ingestion        |                                 | I, VIII.1           |
|    |          | P1: POST /control trả lỗi 502 khi steering thất bại     |                                 | VIII.2              |
|    |          | P1: POST /telemetry set status online & check non-def   |                                 | X, VIII.2, VIII.8   |
|    |          | P1: Xóa bỏ Backend tự bẻ luồng Baseline 1               |                                 | I, II               |
|    |          | P2: Reset latency_ms=0.0, top_flows, match khi offline  |                                 | VIII.2, IX.4        |
|    |          | P2: Khởi tạo latency_ms=0.0 (xóa 10.0ms) & history: []  |                                 | VIII.1, VIII.3      |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 8  | P0-P2    | P0: SỬA LỖI BLOCKER: KeyError 'active_path' [ĐÃ SỬA]    | backend_ai/api/websocket.py     | IX.1, IX.2, XI.2    |
|    | (WS)     | P1: Xóa gán đè mock 0.0 cục bộ; chuyển dọn số đọng về   |                                 | VIII.2, VIII.3, X   |
|    |          |     SSOT system_state trong ryu_polling_loop            |                                 |                     |
|    |          | P1: Khai báo port_events, active_probe_links vào schema |                                 | IX.1, X             |
|    |          |     NetworkStatusResponse; xóa tiêm trường ngoài schema |                                 |                     |
|    |          | P1: Dọn rác port_events khi disconnect (chặn zombie)    |                                 | IX.4                |
|    |          | P1: Bắt lỗi socket riêng, log exc_info lỗi sập backend  |                                 | VIII.7              |
|    |          | P2: Xóa dead code broadcast() & zombie connection list  |                                 | XII                 |
|    |          | P2: Đồng bộ sleep(0.5s) hoặc nạp từ cấu hình SSOT       |                                 | V, VIII.1           |
|    |          | P2: Chuyển sang đọc snapshot thay vì tính lặp đồ thị    |                                 | Performance, IX.1   |
|    |          | P2: Đọc atomic snapshot chống race condition / time skew|                                 | IX.1                |
|    |          | P2: Quản lý timeout/heartbeat chống rò rỉ half-open ws  |                                 | VII                 |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| 9  | P2 (Main)| Kích hoạt validator trong lifespan startup              | backend_ai/main.py              | X, VIII             |
|    |          | Thêm tag WARNING: SILENT_EXCEPTION_ALLOWED terminal     |                                 | VIII.7              |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
| All| P1-P3    | P1: Xóa hoàn toàn tệp zombie code path_tracer.py        | backend_ai/services/path_tracer | XII                 |
|    |          | P3: Thay thế print() bằng logging chuẩn kèm context     | Toàn bộ Tầng 2                  | VIII.7              |
+----+----------+---------------------------------------------------------+---------------------------------+---------------------+
```
