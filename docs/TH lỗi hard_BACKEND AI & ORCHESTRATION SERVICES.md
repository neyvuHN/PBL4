# BÁO CÁO RÀ SOÁT TẦNG 2: BACKEND AI & ORCHESTRATION SERVICES (MIDDLEWARE)
## PHÂN TÍCH CHI TIẾT VI PHẠM NGUYÊN TẮC CONSTITUTION I, II, V, VI, VIII, IX, X, XI & LỘ TRÌNH THỰC THI THEO CÂY PHỤ THUỘC (BOTTOM-UP DEPENDENCY)

> **Ngày cập nhật kiểm toán:** 2026-11-22  
> **Căn cứ pháp lý & kỹ thuật:**
> * [constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md) (Phiên bản 1.10.0 - Ratified 2026-11-21)
> * [agent_mistakes_anti_patterns_audit.md](file:///home/pbl4/PBL4/.specify/memory/agent_mistakes_anti_patterns_audit.md)
> * [Các file liên quan đến: data_flow_review_inventory (nhằm fix lỗi hard).md](file:///home/pbl4/PBL4/docs/Các%20file%20liên%20quan%20đến:%20data_flow_review_inventory%20(nhằm%20fix%20lỗi%20hard).md#L127-L158)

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
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/api/          | - 2.1: Broadcast telemetry ngay cả khi offline        | VIII.2, VIII.3      | [CHƯA SỬA]                    |
| websocket.py             | - 2.2: CRASH KeyError 'active_path' khi client        | IX.1, IX.2, XI.2    | [CỰC KỲ NGUY HIỂM - CHƯA SỬA] |
|                          |   kết nối do lệch schema sau refactor                 |                     |                               |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/ai/           | - 3.1: Untagged Heuristic Formula & Magic Numbers     | VIII.4, VIII.6      | [CHƯA SỬA - thiếu tag WARNING]|
| predictor.py             |                                                       |                     |                               |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/ai/train.py   | - 4.1: Huấn luyện checkpoint bằng mock torch.randn    | VIII.3              | [CHƯA SỬA - học từ noise]     |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/schemas.py    | - 5.1: Giá trị default ngầm (latency, loss, capacity) | VIII.2, VIII.8      | [CHƯA SỬA]                    |
|                          | - 5.2: Hardcode confidence_score = 0.95 (95%)         | VIII.1, VIII.3      | [CHƯA SỬA]                    |
|                          | - 5.3: Bỏ sót tuyến WAN1 trong response               | II, VIII.1          | [ĐÃ SỬA - có available_paths] |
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
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/services/     | - 7.1: Zombie code tàn dư path_tracer.py              | XII                 | [CHƯA SỬA - VI PHẠM XII]      |
| path_tracer.py           |                                                       |                     |                               |
+--------------------------+-------------------------------------------------------+---------------------+-------------------------------+
| backend_ai/decision/     | - 8.1: Hardcode restore_ratio 0.60 & port cố định 3, 4| I, VIII.1           | [ĐÃ SỬA - nạp metadata & Cost]|
| policy.py                | - 8.2: Khóa cứng dung lượng tuyến đơn 50M             | II, VIII.1          | [ĐÃ SỬA - evaluate động cap]  |
|                          | - 13.1: Nuốt ngoại lệ fallback về "DEFAULT"           | VIII.2, VIII.6      | [CHƯA SỬA - safe fallback]    |
|                          | - 13.2: Magic Numbers (9999.0, chia trễ 100.0)        | VIII.1, VIII.6      | [CHƯA SỬA]                    |
|                          | - 13.3 (MỚI): Magic weights (alpha/beta/gamma)        | VIII.1, X           | [CHƯA SỬA - chưa nạp metadata]|
|                          | - 13.4 (MỚI): Silent Guessing candidate_paths[0]      | VIII.2, VIII.6      | [CHƯA SỬA - đoán mò cap]      |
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
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  att_sw_str = str(dev_v["attached_switch"]).strip()
  att_sw_id = att_sw_str.lstrip("s")
  ...
  src_str = str(lk.get("src", "")).strip().lstrip("s")
  dst_str = str(lk.get("dst", "")).strip().lstrip("s")
  ```
* **Phân tích kỹ thuật & Hậu quả:** Dùng `.lstrip("s")` làm biến dạng các tên switch không theo quy ước đặt tên `s1, s2` đơn thuần. Ví dụ: switch `spine1` sẽ bị cắt cụt thành `pine1`, `sw1` thành `w1`, `site_a` thành `ite_a`. Điều này vi phạm nguyên tắc bất khả tri về tên thiết bị trong `agent_mistakes_anti_patterns_audit.md` (Mục 2).
* **Phương án khắc phục:** Sử dụng hàm canonical ID parser an toàn (chỉ bóc tách khi chuỗi có dạng biểu thức chính quy `^s\d+$`, hoặc tra cứu trực tiếp theo khóa dictionary mà không cắt tỉa chuỗi tùy tiện).

#### 2.2. Vi phạm Principle X & VIII: Chưa Tích Hợp Vào Khởi Động Hệ Thống
* **Vị trí vi phạm:** [backend_ai/main.py#L23-L29](file:///home/pbl4/PBL4/backend_ai/main.py#L23-L29)
* **Trạng thái:** `[CHƯA SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Validator đã được xây dựng hoàn chỉnh 13 định luật đồ thị nhưng hoàn toàn chưa được gọi trong `lifespan` của ứng dụng. Nếu tệp `topology_metadata.json` bị cấu hình sai, hệ thống vẫn khởi động bình thường và chỉ văng lỗi ngẫu nhiên giữa chừng khi client gọi API.
* **Phương án khắc phục:** Tích hợp hàm `validate_topology_metadata()` vào đầu `lifespan` của `main.py` để ném lỗi Fail-Fast chặn server ngay lập tức nếu metadata không hợp lệ.

---

### BƯỚC 3: [backend_ai/schemas.py](file:///home/pbl4/PBL4/backend_ai/schemas.py)
> **Vai trò:** Hợp đồng giao tiếp dữ liệu chuẩn hóa (Data Contracts) giữa SDN Controller, AI Middleware và Web NOC.

#### 3.1. Vi phạm Principle VIII.2 & VIII.8: Giá Trị Default Ngầm Che Giấu Thiếu Dữ Liệu
* **Vị trí vi phạm:** [schemas.py#L12-L15](file:///home/pbl4/PBL4/backend_ai/schemas.py#L12-L15) và [schemas.py#L130-L131](file:///home/pbl4/PBL4/backend_ai/schemas.py#L130-L131)
* **Trạng thái:** `[CHƯA SỬA]`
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
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:** `confidence_score: float = 0.95`
* **Phân tích kỹ thuật & Hậu quả:** Cho dù mô hình AI thật sự chạy, hay đang chạy heuristic đoán mò, hoặc dữ liệu lịch sử quá ngắn, API luôn trả về 95% độ tin cậy cố định. Đây là dữ liệu giả lập che giấu độ bất định thực tế của mô hình toán.
* **Phương án khắc phục:** `confidence_score` phải được tính toán động dựa trên độ lệch chuẩn hoặc sai số kiểm định. Nếu chạy Heuristic, điểm tin cậy phải giảm xuống hoặc trả về `None`.

#### 3.3. Vi phạm Principle II & VIII.1: Bỏ Sót Tuyến WAN1 Trong Schema Response
* **Vị trí vi phạm:** [schemas.py#L71-L90](file:///home/pbl4/PBL4/backend_ai/schemas.py#L71-L90)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Đã thay thế hai trường nhị phân cũ (`primary_capacity_mbps` / `backup_capacity_mbps`) bằng danh sách `available_paths: List[PathInfo]`, phản ánh đầy đủ mọi tuyến trung chuyển khám phá từ đồ thị mạng.

#### 3.4. Vi phạm Principle II: Chú Thích Cũ Về Firewall / Load Balancer
* **Vị trí vi phạm:** [schemas.py#L111](file:///home/pbl4/PBL4/backend_ai/schemas.py#L111)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:** `type: str = "switch" # host | switch | core | firewall | lb | server | wan`
* **Phân tích kỹ thuật:** Comment hướng dẫn kiểu thiết bị vẫn còn lưu lại các kiểu phần cứng ảo tưởng (`firewall`, `lb`). Cần dọn sạch để tránh gây hiểu lầm cho các lập trình viên hoặc AI Agent khác.

---

### BƯỚC 4: [backend_ai/ai/train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py) & [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py)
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

### BƯỚC 5: [backend_ai/services/topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py)
> **Vai trò:** Dịch vụ nòng cốt khám phá đồ thị mạng, tính toán ma trận kề, lập kế hoạch nắn luồng đối xứng.

#### 5.1. Vi phạm Principle XI.7: Multi-Graph Parallel Link Blindspot (Ghi Đè Liên Kết Song Song)
* **Vị trí vi phạm:** [topology_service.py#L1034-L1047](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1034-L1047)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  adj[u][v] = {
      "out_port": u_port,
      "in_port": v_port,
      "capacity_mbps": cap_mbps,
      "delay_ms": delay_ms,
      "ospf_cost": ospf_cost
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:** Bảng kề `adj[u][v]` chỉ lưu một dictionary duy nhất giữa cặp đỉnh $(u, v)$. Nếu giữa 2 switch có nhiều liên kết vật lý song song (Parallel Links / LAG / Trunking, ví dụ Cáp 1: 10G/1ms, Cáp 2: 1G/5ms), liên kết duyệt sau sẽ **ghi đè và xóa sạch thông số** của liên kết duyệt trước. Hệ thống mất khả năng nhận diện và phân giải đường đi theo cặp cổng bước nhảy: $Path_k = [(u_1, p_{out}^{(1)}, v_1, p_{in}^{(1)}), \dots]$.
* **Phương án khắc phục:** Lưu trữ danh sách liên kết đa đồ thị `adj[u][v] = List[Dict[str, Any]]` kèm định danh port-tuple rõ ràng.

#### 5.2. Vi phạm Principle XI.5 & XI.6: Multi-WAN Domain Framing & Phân Chiều Luồng Bằng Tên "core"
* **Vị trí vi phạm:** [topology_service.py#L1157-L1160, L1253-L1256, L1304](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1157-L1160)
* **Trạng thái:** `[CHƯA SỬA]`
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
* **Phân tích kỹ thuật & Hậu quả:**
  * **Principle XI.5** cấm định kiến hệ thống vào bài toán WAN: giải thuật phải vận hành trên lý thuyết đồ thị tổng quát ($G = (V, E)$, Simple Paths, Dijkstra), chạy bình đẳng trên Data Center Leaf-Spine, Ring, Mesh...
  * **Principle XI.6** cấm tuyệt đối phỏng đoán chức năng bằng tên/loại thiết bị (`"core"`). Dòng 1304 kiểm tra `if type == "core"` để quyết định rule là Reverse: Nếu chạy trên mạng Data Center (chỉ có nhãn Spine/Leaf), hệ thống sẽ nhét 100% rules vào `fwd_rules` và bỏ trống `rev_rules`, gây ra hiện tượng **đứt gãy luồng chiều về (Asymmetric Routing Failure)**!
* **Phương án khắc phục:** Xác định chiều Forward/Reverse dựa trên quan hệ topo bước nhảy giữa Source Switch và Destination Switch, hoàn toàn không kiểm tra chuỗi `"core"`.

#### 5.3. Vi phạm Principle XI.6: Giả Định Tiền Tố Chuỗi Giòn (`startswith("s")`, `startswith("host_")`)
* **Vị trí vi phạm:** [topology_service.py#L91, L801-L806](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L91)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if s.startswith("host_") or (s.startswith("h") and len(s) > 1 and s[1:].isdigit()):
      return None
  if s.startswith("s") and len(s) > 1 and s[1:].isdigit():
      return int(s[1:])
  ```
* **Phân tích kỹ thuật & Hậu quả:** Vi phạm trực tiếp Mục 2 trong `agent_mistakes_anti_patterns_audit.md` ("Cấm lọc tiền tố chuỗi giòn"). Nếu switch được đặt tên theo quy chuẩn doanh nghiệp (`sw-core-01`, `leaf1`, `spine2`), logic này sẽ bỏ qua hoặc bóc tách sai DPID.
* **Phương án khắc phục:** Chuẩn hóa DPID dựa trên tra cứu metadata `devices[id]["dpid"]` hoặc ép kiểu số nguyên an toàn.

#### 5.4. Vi phạm Principle XI.3: Lắp Đặt Rule Cụt Cho Đường Đi Trên 3 Bước Nhảy (> 3 Hops)
* **Vị trí vi phạm:** [topology_service.py#L1163-L1201](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1163-L1201)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  idx = p.index(transit_node)
  fwd_sw = p[idx - 1]
  rev_sw = p[idx + 1]

  fwd_port = adj[fwd_sw][transit_node]["out_port"]
  rev_port = adj[rev_sw][transit_node]["out_port"]
  ```
* **Phân tích kỹ thuật & Hậu quả:** Thuật toán chỉ tạo rule trên 2 switch kề cận `transit_node` (`p[idx - 1]` và `p[idx + 1]`). Nếu đường đi có 4, 5 bước nhảy (ví dụ: `src_sw -> dist_sw -> transit_sw -> core_sw -> dst_sw`), thì switch biên ingress (`src_sw`) và switch biên egress (`dst_sw`) **hoàn toàn không được cài rule**. Kết quả là gói tin rời host sẽ đi theo định tuyến mặc định và không bao giờ đi vào tuyến được nắn luồng!
* **Phương án khắc phục:** Duyệt toàn bộ chuỗi đỉnh từ `p[0]` đến `p[idx]` để sinh Forward Rules trên tất cả các switch trung gian, và từ `p[-1]` về `p[idx]` để sinh Reverse Rules.

#### 5.5. Vi phạm Principle VIII.1 & II: Hardcode Thuộc Tính Link Host-to-Switch
* **Vị trí vi phạm:** [topology_service.py#L375, L452-L463](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L375)
* **Trạng thái:** `[CHƯA SỬA TRIỆT ĐỂ]`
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
* **Phân tích kỹ thuật & Hậu quả:** Băng thông đã được đọc từ thuộc tính `bandwidth` của Host, nhưng `link_delay` vẫn bị ép cứng `"1ms"` và `src_port` bị ép cứng `1` thay vì tra cứu từ mảng `"links"` trong `topology_metadata.json`.
* **Phương án khắc phục:** Tra cứu cặp liên kết `(host_id, sw_target)` trong từ điển `self.links_by_pair` để lấy chính xác `capacity`, `delay`, `src_port`, `dst_port` đã được cấu hình trong metadata.

#### 5.6. Vi phạm Principle VIII.1 & VIII.2: Ghi Đè Băng Thông Ảo Vào Link
* **Vị trí vi phạm:** [topology_service.py#L707](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L707)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Đoạn code gán đè `current_traffic_mbps = current_bandwidth` khi link có traffic = 0 đã bị xóa hoàn toàn.

#### 5.7. Vi phạm Principle II & VIII.2: Fallback Dung Lượng Tuyến Khi Chưa Có Flow
* **Vị trí vi phạm:** [topology_service.py#L895-L913](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L895-L913)
* **Trạng thái:** `[ĐÃ SỬA MỘT PHẦN]`
* **Đánh giá mã hiện tại:** Hàm `get_active_path_metrics()` đã bổ sung Tier 2 Graph Mode để tra cứu từ `discover_transit_paths()` khi mạng idle. Tuy nhiên, nếu không tìm thấy vẫn trả về `(0.0, 0.0)`, dẫn đến nguy cơ crash tại `routes.py` (xem Mục 7.2).
* **Phương án khắc phục:** Đảm bảo khi trả về Tier 2 Graph Mode, nếu dung lượng là 0.0 thì phải ném ngoại lệ hoặc tra cứu dung lượng tuyến mặc định thay vì trả về `0.0` gây crash phép nhân ở `routes.py`.

---

### BƯỚC 6: [backend_ai/decision/policy.py](file:///home/pbl4/PBL4/backend_ai/decision/policy.py)
> **Vai trò:** Khối đánh giá chính sách nắn luồng đa mục tiêu (Multi-Objective AI Policy Engine).

#### 6.1. Vi phạm Principle VIII.2, VIII.6 & VIII.7: Nuốt Ngoại Lệ Bằng Safe Fallback Ngầm
* **Vị trí vi phạm:** [policy.py#L136-L139](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L136-L139)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  except Exception as e:
      print(f"[PolicyEngine WARNING] Không thể nạp transit paths từ topology_service: {e}", flush=True)
      candidate_paths = candidate_paths or []
      default_path_id = default_path_id or "DEFAULT"
  ```
* **Phân tích kỹ thuật & Hậu quả:** Bắt lỗi chung `Exception` rồi âm thầm gán chuỗi `"DEFAULT"` và mảng rỗng `[]` để tiếp tục chạy (Safe Fallback ngầm) thay vì fail-fast hoặc báo lỗi xác thực theo Principle VIII.6. Đồng thời dùng `print()` thay vì `logger.warning()`.
* **Phương án khắc phục:** Sử dụng `logger.error(..., exc_info=True)` và ném lại ngoại lệ hoặc trả về mã lỗi rõ ràng, tuyệt đối không gán đè chuỗi giả định `"DEFAULT"`.

#### 6.2. Vi phạm Principle VIII.1 & VIII.6: Magic Numbers Trong Hàm Chi Phí Đa Mục Tiêu
* **Vị trí vi phạm:** [policy.py#L94, L101](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L94)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  if cap <= 0:
      return 9999.0  # Magic number chi phí vô hạn
  ...
  norm_delay = min(1.0, base_delay / 100.0)  # Magic divisor 100.0 ms
  ```
* **Phân tích kỹ thuật & Hậu quả:** Hằng số `100.0 ms` làm mẫu số chuẩn hóa độ trễ và số `9999.0` được gán cứng trực tiếp trong code, không được quy định trong cấu hình metadata hay hằng số hệ thống.
* **Phương án khắc phục:** Đưa các hệ số này vào cấu hình chính sách hoặc khai báo hằng số có tài liệu giải thích.

#### 6.3. Vi phạm Principle IX.2: Rủi Ro Thuộc Tính `self.capacity_mbps` Bị Mang Giá Trị `None`
* **Vị trí vi phạm:** [policy.py#L56](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L56)
* **Trạng thái:** `[CHƯA SỬA]`
* **Phân tích kỹ thuật & Hậu quả:** Khi khởi tạo `AutonomousPolicyEngine()` không truyền tham số, `self.capacity_mbps` nhận giá trị `None`. Khi `routes.py` đọc biến này làm fallback cho `path_capacity`, nó gây crash `TypeError` tại `routes.py#L344`.
* **Phương án khắc phục:** Khởi tạo `capacity_mbps` bằng dung lượng của tuyến mặc định từ `topology_service.discover_transit_paths()`.

#### 6.4. Vi phạm Principle I & VIII.1: Hardcode Ngưỡng Restore & Port Cố Định
* **Vị trí vi phạm:** [policy.py#L41-L73](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L41-L73)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Ngưỡng `surge_threshold_ratio` và `restore_ratio` đã được nạp trực tiếp từ `policy_thresholds` trong metadata. Đã xóa bỏ hoàn toàn `target_port = 3, 4`. Khối Policy chỉ ra quyết định logic (`target_path_id`).

#### 6.5. Vi phạm Principle II & VIII.1: Khóa Cứng Dung Lượng Tuyến Đơn 50M
* **Vị trí vi phạm:** [policy.py#L145-L200](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L145-L200)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Hàm `evaluate()` đánh giá động dung lượng `capacity_mbps` của từng candidate path, tính toán ngưỡng bẻ tuyến và khôi phục thích ứng theo từng tuyến cụ thể.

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

#### 7.2. Vi phạm Principle IX.2 & VIII.2: Rủi Ro Crash `TypeError` Khi `path_capacity <= 0`
* **Vị trí vi phạm:** [routes.py#L262-L264, L344](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L262-L264)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:**
  ```python
  base_latency, path_capacity = topology_service.get_active_path_metrics(
      active_path_id=system_state.get("active_path_id")
  )
  if path_capacity <= 0:
      path_capacity = policy_engine.capacity_mbps  # Đang là None!
  ...
  # Tại dòng 344:
  if bw > (path_capacity * 0.8):  # None * 0.8 => CRASH TypeError!
  ```
* **Phân tích kỹ thuật & Hậu quả:** Khi khởi tạo, `policy_engine.capacity_mbps` mang giá trị `None`. Khi mạng rảnh rỗi hoặc chưa có route, `path_capacity` bị gán bằng `None`. Ở chế độ `BASELINE_1`, phép nhân `path_capacity * 0.8` ném `TypeError`, đánh sập vòng lặp `ryu_polling_loop`.
* **Phương án khắc phục:** Tra cứu dung lượng mặc định từ `default_path_id` của đồ thị thay vì fallback sang thuộc tính `None`.

#### 7.3. Vi phạm Principle VIII.2: Stale Telemetry Residue (Không Reset Latency và History)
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

#### 7.4. Vi phạm Principle VIII.1 & VIII.3: Khởi Tạo Mảng History Tĩnh Gây Sai Lệch Dự Báo Ban Đầu
* **Vị trí vi phạm:** [routes.py#L224](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L224)
* **Trạng thái:** `[CHƯA SỬA]`
* **Đoạn mã vi phạm:** `"history": [0.0] * 5`
* **Phân tích kỹ thuật & Hậu quả:** Mảng 5 số `0.0` giả định khiến AI Predictor khi mạng rảnh rỗi (`bw = 0.0`) suy luận ra `predicted = 0.0 + 0.0 + 0.5 = 0.5 Mbps`. Hệ thống liên tục báo ảo 0.5 Mbps dù không có lưu lượng.
* **Phương án khắc phục:** Khởi tạo `history = []`. Khi chưa đủ `>= 3` mẫu đo thực tế, trả về `predicted_bandwidth = 0.0` (hoặc `None`).

#### 7.5. Vi phạm Principle VIII.2: Silent Failure ở Endpoint Điều Khiển `POST /api/network/control`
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

#### 7.6. Vi phạm Principle I & II: Can Thiệp Bẻ Luồng Thủ Công Vào Giải Thuật Đối Chứng Baseline 1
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

#### 7.7. Vi phạm Principle VIII.1 & VIII.3: Hardcoded Active Switches
* **Vị trí vi phạm:** [routes.py#L248](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L248)
* **Trạng thái:** `[ĐÃ SỬA MỘT PHẦN]`
* **Đánh giá mã hiện tại:** `system_state["active_switches"] = telemetry.get("active_switches", 0)` đã thay thế chuỗi hardcode `17`.

#### 7.8. Vi phạm Principle I, VIII.1 & X: Hardcoded Switch DPID, Thiếu match_fields
* **Vị trí vi phạm:** [routes.py#L116-L202](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L116-L202)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Hàm `apply_path_steering` đã loại bỏ hoàn toàn hardcode `s12`, `s14`, cổng `3, 4`. Hệ thống đã tích hợp `topology_service.get_path_steering_plan()` để sinh rules động từ đồ thị, kết hợp `extract_elephant_flow_match()` để nắn luồng voi hạt mịn và `invert_match_fields()` để định tuyến đối xứng hai chiều.

#### 7.9. Vi phạm Principle VIII.3 & II: Tự Chế Công Thức Tính Mất Gói Giả Lập
* **Vị trí vi phạm:** [routes.py#L291-L296](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L291-L296)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Đã xóa bỏ hoàn toàn công thức toán học mô hình hóa `((bw - cap) / bw) * 100.0`. Hiện tại `system_state["packet_loss"] = max(active_path_loss, of_loss)`, lấy trực tiếp từ Active Probing và OpenFlow Port Stats.

#### 7.10. Vi phạm Principle II & VIII.3: Vứt Bỏ Số Đo RTT Thực Nghiệm Của Active Probing
* **Vị trí vi phạm:** [routes.py#L270-L273](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L270-L273)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Code đã truyền `path_link_keys` vào `calculate_latency_ms()`. Phương thức này trong `monitor.py` đã ưu tiên tổng hợp số đo RTT thực nghiệm từ Active Probing Engine của các liên kết trên tuyến.

---

### 2. [backend_ai/api/websocket.py](file:///home/pbl4/PBL4/backend_ai/api/websocket.py)

#### 2.1. Vi phạm Principle VIII.2 & VIII.3: Broadcast Dữ Liệu Đọng Khi Offline
* **Vị trí vi phạm:** [websocket.py#L55-L73](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L55-L73)
* **Trạng thái:** `[CHƯA SỬA]`
* **Phân tích kỹ thuật:** Khi Ryu ngắt kết nối, WebSocket vẫn tiếp tục đẩy payload mỗi giây với các trường cũ. Nếu client không kiểm tra `status`, giao diện sẽ lầm tưởng hệ thống đang chạy bình thường.

---

### 3. [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py)

#### 3.1. Vi phạm Principle VIII.4 & VIII.6: Untagged Heuristic Formula & Magic Numbers
* **Vị trí vi phạm:** [predictor.py#L61-L68](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L61-L68)
* **Trạng thái:** `[CHƯA SỬA]`
* **Mã vi phạm:**
  ```python
  predicted = last_bw + (trend * 1.5) + (2.5 if last_bw > 5.0 else 0.5)
  return max(0.0, round(predicted, 1))
  ```
* **Phân tích kỹ thuật:** Thuật toán dùng các hằng số ma thuật (`1.5`, `2.5`, `5.0`, `0.5`) mà **hoàn toàn chưa được gắn tag cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK - [REASON]`** theo Principle VIII.4. Khi mạng idle, công thức này luôn cộng thêm `0.5 Mbps` ảo.

---

### 4. [backend_ai/ai/train.py](file:///home/pbl4/PBL4/backend_ai/ai/train.py)

#### 4.1. Vi phạm Principle VIII.3: Tạo Checkpoint AI Bằng Mock Data
* **Vị trí vi phạm:** [train.py#L24-L36](file:///home/pbl4/PBL4/backend_ai/ai/train.py#L24-L36)
* **Trạng thái:** `[CHƯA SỬA]`
* **Mã vi phạm:**
  ```python
  dummy_inputs = torch.randn(16, 10, 1)
  dummy_targets = torch.randn(16, 1)
  ```
* **Phân tích kỹ thuật:** Script huấn luyện mô hình trên dữ liệu ngẫu nhiên thuần túy (`torch.randn`). Trọng số mô hình học từ nhiễu trắng, tạo ra checkpoint suy luận vô nghĩa nhưng đánh lừa cờ `has_ai_checkpoint: True`. Vi phạm nghiêm trọng **Principle VIII.3 (Nghiêm cấm tuyệt đối Mock Data)**.

---

### 5. [backend_ai/schemas.py](file:///home/pbl4/PBL4/backend_ai/schemas.py)

#### 5.1. Vi phạm Principle VIII.2 & VIII.8: Giá Trị Default Ngầm Che Giấu Thiếu Dữ Liệu
* **Vị trí vi phạm:** [schemas.py#L12-L15](file:///home/pbl4/PBL4/backend_ai/schemas.py#L12-L15) và [schemas.py#L130-L131](file:///home/pbl4/PBL4/backend_ai/schemas.py#L130-L131)
* **Trạng thái:** `[CHƯA SỬA]`
* **Mã vi phạm:**
  ```python
  dpid: str = Field(default="1", ...)
  latency_ms: float = Field(default=12.0, ...)
  packet_loss: float = Field(default=0.01, ...)
  capacity: str = "100M"
  delay: Optional[str] = "1ms"
  ```
* **Phân tích kỹ thuật:** Nếu telemetry gửi thiếu trường, Pydantic tự động điền `12.0 ms` và `0.01 loss` thay vì báo lỗi thiếu dữ liệu (Silent Fallback).

#### 5.2. Vi phạm Principle VIII.1 & VIII.3: Hardcode Điểm Tin Cậy AI (`confidence_score = 0.95`)
* **Vị trí vi phạm:** [schemas.py#L47](file:///home/pbl4/PBL4/backend_ai/schemas.py#L47)
* **Trạng thái:** `[CHƯA SỬA]`
* **Mã vi phạm:** `confidence_score: float = 0.95`
* **Phân tích kỹ thuật:** Cố định 95% độ tin cậy trong mọi tình huống (kể cả khi chạy Heuristic hoặc thiếu dữ liệu lịch sử).

#### 5.3. Vi phạm Principle II & VIII.1: Bỏ Sót Tuyến WAN1 Trong Response
* **Vị trí vi phạm:** [schemas.py#L71-L90](file:///home/pbl4/PBL4/backend_ai/schemas.py#L71-L90)
* **Trạng thái:** `[ĐÃ SỬA]`
* **Đánh giá mã hiện tại:** Đã thay thế hai trường nhị phân cũ bằng danh sách `available_paths: List[PathInfo]`, phản ánh đầy đủ mọi tuyến trung chuyển khám phá từ đồ thị.

---

### 6. [backend_ai/services/topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py)

#### 6.1. Vi phạm Principle VIII.1 & VIII.2: Sửa Đối Phó - Vẫn Ghi Đè Băng Thông Ảo Vào Link (Cosmetic Comment Anti-Pattern)
* **Vị trí vi phạm:** [topology_service.py#L707-L726](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L707-L726)
* **Trạng thái:** `[CHƯA SỬA - SỬA ĐỐI PHÓ]`
* **Đoạn mã vi phạm:**
  ```python
  # Dòng 707-708 ghi comment khẳng định:
  # Tính toán trạng thái nghẽn liên kết (is_congested) TUYỆT ĐỐI dựa trên dữ liệu đo đạc thực tế per-port
  # Triệt tiêu 100% việc gán đè băng thông ảo (Silent Fallback Overwrite) vào các link
  for lk_entry in links:
      ...
      if pair in flow_rate_map:
          lk_entry["current_traffic_mbps"] = round(flow_rate_map[pair], 1)
      elif is_in_path and current_bandwidth > 0 and lk_entry["current_traffic_mbps"] == 0.0:
          lk_entry["current_traffic_mbps"] = round(current_bandwidth, 1)  # LỖI: VẪN CÒN SÓT LỆNH GHI ĐÈ BĂNG THÔNG ẢO!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Đây là biểu hiện kinh điển của anti-pattern **Cosmetic Comment / Double-think** nêu trong [agent_mistakes_anti_patterns_audit.md](file:///home/pbl4/PBL4/.specify/memory/agent_mistakes_anti_patterns_audit.md): dòng comment phía trên tuyên bố đã triệt tiêu, nhưng ngay tại dòng 725-726 bên dưới vẫn giữ nguyên logic gán đè `current_bandwidth` vào bất kỳ link nào nằm trên path mà có traffic đo được = 0.
  * Hậu quả: Dữ liệu per-hop trên Dashboard NOC bị làm giả, các liên kết không có tải nhưng nằm trên đường đi đều bị ép nhận số đo cực đại `current_bandwidth`.
* **Phương án khắc phục:** Xóa bỏ hoàn toàn nhánh `elif is_in_path ...` tại dòng 725-726; giữ nguyên giá trị đo thực tế `0.0 Mbps` từ Ryu Port Stats.

#### 6.2. Vi phạm Principle VIII.1 & II: Hardcode Thuộc Tính Link Host-to-Switch
* **Vị trí vi phạm:** [topology_service.py#L452-L463](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L452-L463)
* **Trạng thái:** `[CHƯA SỬA TRIỆT ĐỂ]`
* **Mã vi phạm:**
  ```python
  link_capacity = str(meta["bandwidth"])
  link_delay = "1ms"                       # Hardcode delay 1ms
  ...
  host_to_switch_links.append({
      "src_port": 1,                       # Hardcode src_port 1
      "dst_port": h_port,
      "capacity": link_capacity,
      "delay": link_delay,
      ...
  })
  ```
* **Phân tích kỹ thuật:** Băng thông đã được đọc từ thuộc tính `bandwidth` của Host, nhưng `link_delay` vẫn bị ép cứng `"1ms"` và `src_port` bị ép cứng `1` thay vì tra cứu từ mảng `"links"` trong `topology_metadata.json`.

#### 6.3. Vi phạm Principle II & VIII.2: Fallback Dung Lượng Tuyến Khi Chưa Có Flow
* **Vị trí vi phạm:** [topology_service.py#L895-L913](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L895-L913)
* **Trạng thái:** `[ĐÃ SỬA MỘT PHẦN]`
* **Đánh giá mã hiện tại:** Hàm `get_active_path_metrics()` đã bổ sung Tier 2 Graph Mode để tra cứu từ `discover_transit_paths()` khi mạng idle. Tuy nhiên, nếu không tìm thấy vẫn trả về `(0.0, 0.0)`, dẫn đến nguy cơ crash tại `routes.py` (xem Mục 1.10 bên dưới).

---

### 7. [backend_ai/services/path_tracer.py](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py)
* **Nguyên tắc vi phạm:** **Principle XII (Dead Code Elimination & Refactoring Hygiene - NON-NEGOTIABLE)**
* **Trạng thái:** `[CHƯA SỬA - VI PHẠM NGUYÊN TẮC XII]`
* **Phân tích kỹ thuật & Hậu quả:**
  * Tệp này là tàn dư từ phiên bản phát triển trước và đã được thay thế hoàn toàn bằng `Controller-Authoritative Routing` từ Ryu REST API (`/v1.0/topology/active_routes`). Toàn bộ hệ thống hiện tại không có bất kỳ dòng mã nào import hay sử dụng file này.
  * Hiến pháp Principle XII.1 quy định: *“When new logic or algorithms replace legacy architectures, all corresponding dead variables, orphaned lookup sets, deprecated helper functions, and superseded branching conditions MUST be deleted immediately. Leaving zombie logic in touched files is strictly prohibited”*.
  * Việc lưu trữ file dead code hàng trăm dòng trong thư mục sản phẩm `backend_ai/services/` với lý do "để đối chiếu lịch sử" là vi phạm trực tiếp Hiến pháp, gây nhiễu nhận thức cho các Agent và nhà phát triển khác.
* **Phương án khắc phục:** Xóa bỏ hoàn toàn tệp `backend_ai/services/path_tracer.py` khỏi cây mã nguồn (lịch sử git đã lưu trữ đầy đủ).

---

### 8. [backend_ai/decision/policy.py](file:///home/pbl4/PBL4/backend_ai/decision/policy.py)

#### 8.1. Vi phạm Principle IX.1, IX.2 & XI.2: Lỗi Crash Nghiêm Trọng `KeyError: 'active_path'` (Blocker P0)
* **Vị trí vi phạm:** [backend_ai/api/websocket.py#L65](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L65)
* **Trạng thái:** `[CỰC KỲ NGUY HIỂM - BLOCKER P0]`
* **Đoạn mã vi phạm:**
  ```python
  telemetry_payload = {
      "status": system_state["status"],
      "current_bandwidth": current_bw,
      "predicted_bandwidth": predicted_bw,
      "latency_ms": system_state["latency_ms"],
      "packet_loss": system_state["packet_loss"],
      "active_path": system_state["active_path"],  # LỖI: KeyError 'active_path'
      "mode": system_state["mode"],
      ...
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khi tái cấu trúc `system_state` trong [routes.py#L206-L225](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L206-L225), trường `active_path` đã bị xóa để thay bằng `active_path_id` và `routing_state`.
  * Do không thực hiện **Touchpoint Audit (Principle IX.1)**, `websocket.py` bị bỏ quên. Ngay khi có bất kỳ WebSocket client nào kết nối tới `/ws/telemetry`, tiến trình văng ngoại lệ `KeyError: 'active_path'` và sập toàn bộ kết nối WebSocket!
  * Đồng thời, payload WebSocket bị thiếu các trường trạng thái: `is_controller_connected`, `active_path_id`, `routing_state`, `active_path_capacity_mbps`.
* **Phương án khắc phục:**
  * Cập nhật payload: `"active_path_id": system_state.get("active_path_id")`, `"routing_state": system_state.get("routing_state", "DEFAULT")`.
  * Bổ sung `"is_controller_connected": system_state.get("is_controller_connected", False)`.

---

### 11. `backend_ai/services/topology_service.py`: Multi-WAN Domain Framing & Phân Chiều Luồng Bằng Tên "core"
* **Nguyên tắc vi phạm:** **Principle XI.5 (No Multi-WAN Domain Framing)** và **Principle XI.6 (No Device Name / Type Heuristics)**
* **Vị trí vi phạm:** [topology_service.py#L1157-L1160](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1157-L1160), [topology_service.py#L1253-L1256](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1253-L1256) và [topology_service.py#L1304](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1304)
* **Đoạn mã vi phạm:**
  ```python
  # Dòng 1157-1160: Lọc các node theo nhãn "wan"/"transit":
  wan_nodes = [
      node for node in p[1:-1]
      if str(devices.get(node, {}).get("type", "")).lower() in ("wan", "transit")
  ]

  # Dòng 1304: Quyết định rule Forward/Reverse bằng chuỗi "core":
  if str(n_info.get("type", "")).lower() == "core":
      rev_rules.append(rule)
  else:
      fwd_rules.append(rule)
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * **Principle XI.5** cấm định kiến hệ thống vào bài toán WAN: giải thuật phải vận hành trên lý thuyết đồ thị tổng quát ($G = (V, E)$, Simple Paths, Dijkstra), chạy bình đẳng trên Data Center Leaf-Spine, Ring, Mesh...
  * **Principle XI.6** cấm tuyệt đối phỏng đoán chức năng bằng tên/loại thiết bị (`"core"`). Dòng 1304 kiểm tra `if type == "core"` để quyết định rule là Reverse: Nếu chạy trên mạng Data Center (chỉ có nhãn Spine/Leaf), hệ thống sẽ nhét 100% rules vào `fwd_rules` và bỏ trống `rev_rules`, gây ra hiện tượng **đứt gãy luồng chiều về (Asymmetric Routing Failure)**!
* **Phương án khắc phục:**
  * Xác định chiều Forward/Reverse dựa trên quan hệ topo bước nhảy giữa Source Switch và Destination Switch, hoàn toàn không kiểm tra chuỗi `"core"`.

---

### 12. `backend_ai/services/topology_service.py`: Multi-Graph Parallel Link Blindspot
* **Nguyên tắc vi phạm:** **Principle XI.7 (Multi-Graph Port-Tuple Path Identification & Parallel Link Support)**
* **Vị trí vi phạm:** [topology_service.py#L1034-L1047](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1034-L1047)
* **Đoạn mã vi phạm:**
  ```python
  adj[u][v] = {
      "out_port": u_port,
      "in_port": v_port,
      "capacity_mbps": cap_mbps,
      "delay_ms": delay_ms,
      "ospf_cost": ospf_cost
  }
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Bảng kề `adj[u][v]` chỉ lưu một dictionary duy nhất giữa cặp đỉnh $(u, v)$.
  * Nếu giữa 2 switch có nhiều liên kết vật lý song song (Parallel Links / LAG / Trunking, ví dụ Cáp 1: 10G/1ms, Cáp 2: 1G/5ms), liên kết duyệt sau sẽ **ghi đè và xóa sạch thông số** của liên kết duyệt trước.
  * Hệ thống mất khả năng nhận diện và phân giải đường đi theo cặp cổng bước nhảy: $Path_k = [(u_1, p_{out}^{(1)}, v_1, p_{in}^{(1)}), \dots]$.
* **Phương án khắc phục:** Lưu trữ danh sách liên kết đa đồ thị `adj[u][v] = List[Dict[str, Any]]` kèm port-tuple định danh.

---

### 13. `backend_ai/services/topology_service.py`: Lắp Đặt Rule Cụt Cho Đường Đi Trên 3 Bước Nhảy (> 3 Hops)
* **Nguyên tắc vi phạm:** **Principle XI.3 (End-to-End Bidirectional Symmetric Steering Contract)**
* **Vị trí vi phạm:** [topology_service.py#L1163-L1201](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L1163-L1201)
* **Đoạn mã vi phạm:**
  ```python
  idx = p.index(transit_node)
  fwd_sw = p[idx - 1]
  rev_sw = p[idx + 1]

  fwd_port = adj[fwd_sw][transit_node]["out_port"]
  rev_port = adj[rev_sw][transit_node]["out_port"]
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Thuật toán chỉ tạo rule trên 2 switch kề cận `transit_node` (`p[idx - 1]` và `p[idx + 1]`).
  * Nếu đường đi có 4, 5 bước nhảy (ví dụ: `src_sw -> dist_sw -> transit_sw -> core_sw -> dst_sw`), thì switch biên ingress (`src_sw`) và switch biên egress (`dst_sw`) **hoàn toàn không được cài rule**. Kết quả là gói tin rời host sẽ đi theo định tuyến mặc định và không bao giờ đi vào tuyến được nắn luồng!
* **Phương án khắc phục:** Duyệt toàn bộ chuỗi đỉnh từ `p[0]` đến `p[idx]` để sinh Forward Rules trên tất cả các switch trung gian, và từ `p[-1]` về `p[idx]` để sinh Reverse Rules.

---

### 14. `backend_ai/api/routes.py`: Rủi Ro Crash `TypeError` Do `capacity_mbps = None` Tại Cả 3 Vị Trí
* **Nguyên tắc vi phạm:** **Principle IX.2 (Contract Mutation & Empty-State Handling)** và **Principle VIII.2**
* **Vị trí vi phạm:** [routes.py#L262-L264, L344](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L262-L264), [routes.py#L388, L418](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L388) và [routes.py#L566, L576](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L566)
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
  surge_threshold_mbps = round(curr_cap * policy_engine.surge_threshold_ratio, 2)  # Tương tự => CRASH!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Khối `AutonomousPolicyEngine` được khởi tạo singleton mặc định với `capacity_mbps = None`.
  * Khi mạng đang khởi động, mạng rảnh rỗi hoặc chưa tìm thấy đối tượng tuyến (`active_obj = None`), các biến `active_cap`, `curr_cap`, `path_capacity` đều nhận giá trị `None`.
  * Bất kỳ phép toán số học nào (`* 0.8` hoặc `* surge_threshold_ratio`) đều lập tức kích hoạt `TypeError: unsupported operand type(s) for *: 'NoneType' and 'float'`, làm sập hoàn toàn tiến trình ngầm `ryu_polling_loop` và trả về lỗi HTTP 500 cho các API chính của hệ thống.
* **Phương án khắc phục:**
  * Tra cứu dung lượng mặc định từ cấu hình đồ thị `topology_service.discover_transit_paths().get("sorted_paths")` thay vì fallback sang giá trị `None` của singleton policy engine.
  * Đặt kiểm tra an toàn `if active_cap is None: active_cap = 0.0`.

---

### 15. `backend_ai/decision/policy.py`: Magic Weights, Hằng Số Ma Thuật & Silent Guessing Fallback
* **Nguyên tắc vi phạm:** **Principle VIII.1 (No Magic Numbers), VIII.2, VIII.6 (No Safe Fallbacks & Guessing) & X (SSOT)**
* **Vị trí vi phạm:** [policy.py#L37-L39](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L37-L39), [policy.py#L94](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L94), [policy.py#L101](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L101), [policy.py#L136-L139](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L136-L139) và [policy.py#L150-L151](file:///home/pbl4/PBL4/backend_ai/decision/policy.py#L150-L151)
* **Đoạn mã vi phạm:**
  ```python
  # 1. Magic Weights gán cứng trong constructor (dòng 37-39):
  def __init__(..., alpha: float = 0.5, beta: float = 0.3, gamma: float = 0.2):

  # 2. Magic Penalty & Scale (dòng 94 và dòng 101):
  if cap <= 0: return 9999.0
  norm_delay = min(1.0, base_delay / 100.0)  # Mẫu số chia trễ 100.0 ms cố định

  # 3. Nuốt ngoại lệ fallback về chuỗi giả "DEFAULT" (dòng 136-139):
  except Exception as e:
      print(f"[PolicyEngine WARNING] ...: {e}")
      candidate_paths = candidate_paths or []
      default_path_id = default_path_id or "DEFAULT"

  # 4. Silent Guessing Fallback lấy candidate_paths[0] (dòng 150-151):
  elif candidate_paths and "capacity_mbps" in candidate_paths[0]:
      active_capacity = float(candidate_paths[0]["capacity_mbps"])  # ĐOÁN MÒ DUNG LƯỢNG!
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * **Trọng số hàm chi phí đa mục tiêu (`alpha, beta, gamma`)** không được nạp từ cấu hình `policy_thresholds` của `topology_metadata.json` (vi phạm Principle X).
  * **Silent Guessing Fallback:** Khi `curr_path` không khớp với bất kỳ tuyến nào, thay vì ném ngoại lệ fail-fast (`KeyError`), thuật toán lại tự tiện gán `active_capacity = float(candidate_paths[0]["capacity_mbps"])`. Đây là hành vi phỏng đoán ngầm định bị cấm theo Principle VIII.2 & VIII.6.
  * **Magic Scale `100.0 ms`:** Tự quy ước độ trễ tối đa là 100ms. Trên các topology WAN liên lục địa có RTT > 100ms, tỷ lệ chuẩn hóa bị kịch trần (bão hòa 1.0) làm mất tính chính xác của hàm chi phí.
* **Phương án khắc phục:**
  * Nạp `alpha, beta, gamma, max_nominal_delay_ms` trực tiếp từ `policy_thresholds` trong metadata.
  * Khi không tìm thấy `curr_path`, ném `KeyError` fail-fast có mô tả rõ ràng.

---

### 16. `backend_ai/utils/topology_validator.py`: Lọc Tiền Tố Giòn `.lstrip("s")` & Chưa Tích Hợp Khởi Động
* **Nguyên tắc vi phạm:** **Principle XI.6 (String Prefix Assumption)** và **Principle X, VIII (Runtime Gatekeeper)**
* **Vị trí vi phạm:** [topology_validator.py#L263-L264, L466, L470](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L263-L264)
* **Đoạn mã vi phạm:**
  ```python
  att_sw_str = str(dev_v["attached_switch"]).strip()
  att_sw_id = att_sw_str.lstrip("s")
  ```
* **Phân tích kỹ thuật:** Dùng `.lstrip("s")` làm biến dạng tên switch không có tiền tố `s` đơn thuần (ví dụ `spine1` thành `pine1`, `sw1` thành `w1`). Ngoài ra, validator chưa được gọi trong `lifespan` của [backend_ai/main.py](file:///home/pbl4/PBL4/backend_ai/main.py#L23-L29), làm mất vai trò chốt chặn khởi động (Startup Gatekeeper).

---

### 17. Toàn Bộ Tầng 2: Vi phạm Kỷ Luật Ghi Log Cấu Trúc (Principle VIII.7)
* **Nguyên tắc vi phạm:** **Principle VIII.7 (Mandatory Error Context & Structured Logging)**
* **Vị trí vi phạm:** Xuyên suốt trong `main.py`, `routes.py`, `topology_service.py`, `policy.py`, `predictor.py`.
* **Phân tích kỹ thuật:** Thay vì dùng module `logging` chuẩn (`logger.error(...)`, `logger.warning(...)` kèm `exc_info=True`), hầu hết các file đều dùng lệnh `print(...)` hoặc `sys.stderr.write(...)`. Trong `backend_ai/main.py`, khối `try...except` cấu hình terminal thiếu tag bắt buộc `# WARNING: SILENT_EXCEPTION_ALLOWED - [REASON]`.

---

### 18. `backend_ai/api/routes.py`: Xung Đột Cạnh Tranh Dữ Liệu Do Duy Trì 2 Nguồn Nạp Telemetry (Dual Telemetry Ingestion Race Condition)
* **Nguyên tắc vi phạm:** **Principle I (Separation of Concerns) & Principle VIII.1 (Architectural Truthfulness)**
* **Vị trí vi phạm:** [backend_ai/main.py#L26](file:///home/pbl4/PBL4/backend_ai/main.py#L26) đối chiếu với endpoint `POST /api/network/telemetry` tại [routes.py#L446-L519](file:///home/pbl4/PBL4/backend_ai/api/routes.py#L446-L519)
* **Phân tích kỹ thuật & Hậu quả:**
  * Hiện tại hệ thống có **2 cơ chế thu thập dữ liệu độc lập cùng ghi đè vào một biến `system_state`**:
    1. Vòng lặp nền `ryu_polling_loop()` (chu kỳ 0.5s) truy vấn trực tiếp Ryu REST API và gọi `policy_engine.evaluate()`.
    2. Endpoint `@router.post("/telemetry")` nhận dữ liệu từ `controller/client.py` (chu kỳ 1.0s) và cũng tự cập nhật `system_state["history"]` rồi gọi `policy_engine.evaluate()`.
  * Hậu quả:
    - Xảy ra hiện tượng **tranh chấp dữ liệu (Race Condition)**: Mảng `history` bị nạp đúp các mẫu đo từ 2 nguồn khác nhau, làm méo mó chuỗi thời gian nạp vào AI Predictor.
    - Hai tiến trình cùng đánh giá và đồng thời phát lệnh nắn luồng `apply_path_steering()`, gây nghẽn REST API xuống Ryu Controller và tạo ra hiện tượng giật cục (Route Flapping).
* **Phương án khắc phục:** Hợp nhất một đường nạp duy nhất: Chọn `ryu_polling_loop()` nội bộ làm nguồn thu thập chính; nếu sử dụng daemon ngoài `controller/client.py` thì phải tắt vòng lặp nền trong FastAPI để tránh ghi đè dữ liệu.

---

### 19. `backend_ai/services/topology_service.py`: Phân Tích Chuỗi Giòn & Giả Định Cú Pháp Đặt Tên Thiết Bị
* **Nguyên tắc vi phạm:** **Principle XI.6 (Absolute Prohibition of Device Name, Label, or Substring Dependency)**
* **Vị trí vi phạm:** [topology_service.py#L498-L501](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L498-L501) và [topology_service.py#L642-L644](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L642-L644)
* **Đoạn mã vi phạm:**
  ```python
  # Dòng 498-501: Dùng filter(str.isdigit) để rút trích số hiệu switch:
  u_num = int(''.join(filter(str.isdigit, src_name))) if any(c.isdigit() for c in src_name) else 0
  v_num = int(''.join(filter(str.isdigit, dst_name))) if any(c.isdigit() for c in dst_name) else 0
  pair_key = f"{min(u_num, v_num)}-{max(u_num, v_num)}"

  # Dòng 642: Dùng .lstrip("s") để lọc tên node:
  traversed_wan_nodes = [
      str(n).lstrip("s").strip()
      for n in full_path_nodes
      if str(n).lstrip("s").strip() in wan_paths
  ]
  ```
* **Phân tích kỹ thuật & Hậu quả:**
  * Lệnh `filter(str.isdigit, src_name)` giả định mọi switch đều có số nguyên định danh nhúng trong tên. Nếu một topology tổng quát đặt tên switch là `sw_edge_alpha`, `spine_west`, `leaf_dc`, hàm sẽ rút ra `0` và tạo ra `pair_key = "0-0"`, dẫn đến xung đột toàn bộ các liên kết trong mạng!
  * Lệnh `.lstrip("s")` là một substring heuristic giòn (brittle heuristic): nó xóa ký tự `s` đầu tiên một cách vô tội vạ, làm biến dạng các định danh hợp lệ (ví dụ `server1` -> `erver1`, `south_gateway` -> `outh_gateway`).
* **Phương án khắc phục:**
  * Chuẩn hóa đỉnh và cặp liên kết dựa trên DPID Hex chuẩn (`_parse_dpid()`) hoặc ID canonical chuỗi khai báo tường minh trong `topology_metadata.json`, tuyệt đối không dùng `filter(str.isdigit)` hay `.lstrip("s")`.

---

## KẾ HOẠCH HÀNH ĐỘNG KHẮC PHỤC THEO THỨ TỰ THỰC THI 9 BƯỚC

```
+---------------------------------------------------------------------------------------------------------------------------------+
|                                                 ACTION ITEM MATRIX (THEO MỨC ĐỘ ƯU TIÊN)                                       |
+----------+---------------------------------------------------------+---------------------------------+--------------------------+
| Mức độ   | Tác vụ khắc phục                                        | Tệp liên quan                   | Nguyên tắc liên quan     |
+----------+---------------------------------------------------------+---------------------------------+--------------------------+
| P0       | Sửa lỗi KeyError 'active_path' làm sập WebSocket        | backend_ai/api/websocket.py     | IX.1, IX.2, XI.2         |
| (Blocker)| Sửa lỗi Crash TypeError (None * ratio) tại cả 3 vị trí  | backend_ai/api/routes.py        | IX.2, VIII.2             |
|          | (/status, /control, và ryu_polling_loop)                |                                 |                          |
|          | Xóa bỏ triệt để đoạn ghi đè băng thông ảo tại L725-726  | backend_ai/services/            | VIII.1, VIII.2           |
|          |                                                         |   topology_service.py           |                          |
+----------+---------------------------------------------------------+---------------------------------+--------------------------+
| P1       | Xóa bỏ phân loại chiều Forward/Reverse bằng "core"       | backend_ai/services/            | XI.5, XI.6               |
| (Critical| Thu hẹp đo đạc thắt cổ chai về Scoped Bottleneck Path   |   topology_service.py           | VI                       |
| SDD)     | Sinh rule nắn luồng end-to-end cho tuyến > 3 hops       | backend_ai/api/routes.py        | XI.3                     |
|          | Sửa silent failure tại endpoint POST /control           |                                 | VIII.2                   |
|          | Giải quyết xung đột Dual Telemetry Ingestion            |                                 | I, VIII.1                |
|          | Xóa bỏ hoàn toàn tệp zombie code path_tracer.py         | backend_ai/services/path_tracer | XII                      |
+----------+---------------------------------------------------------+---------------------------------+--------------------------+
| P2       | Tích hợp topology_validator vào startup lifespan        | backend_ai/main.py              | X, VIII                  |
| (High    | Xóa mock data torch.randn trong train.py                | backend_ai/ai/train.py          | VIII.3                   |
| Data     | Loại bỏ giá trị default ngầm trong Schemas              | backend_ai/schemas.py           | VIII.2, VIII.8           |
| Truth)   | Điều chỉnh switch 3, 5 trong metadata về "type": switch | backend_ai/config/metadata.json | II                       |
|          | Reset latency_ms và history khi Controller offline      | backend_ai/api/routes.py        | VIII.2                   |
|          | Nạp trọng số alpha/beta/gamma từ metadata thresholds    | backend_ai/decision/policy.py   | VIII.1, X                |
|          | Xóa silent guessing candidate_paths[0] trong Policy     |                                 | VIII.2, VIII.6           |
|          | Thay thế filter(str.isdigit) & .lstrip("s") bằng DPID   | backend_ai/services/            | XI.6                     |
|          | canonical parsing                                       |   topology_service.py           |                          |
+----------+---------------------------------------------------------+---------------------------------+--------------------------+
| P3       | Thay thế toàn bộ print() bằng structured logger         | Toàn bộ Tầng 2                  | VIII.7                   |
| (Hygiene)| Bổ sung tag cảnh báo # WARNING: HARDCODED cho Predictor | backend_ai/ai/predictor.py      | VIII.4                   |
+----------+---------------------------------------------------------+---------------------------------+--------------------------+
```
