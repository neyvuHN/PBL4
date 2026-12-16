# Cẩm Nang Ngăn Chặn Anti-Patterns & Tự Kiểm Soát Của Agent (Agent Self-Restraint & Prevention Guide)

> **Mục đích tài liệu:**
> Đây là cẩm nang quy tắc hoạt động, tự kiểm soát và ngăn chặn anti-patterns bắt buộc của Agent cho toàn bộ dự án PBL4. Trước khi lập kế hoạch, phản hồi người dùng hoặc chỉnh sửa bất kỳ dòng mã nguồn nào, Agent **BẮT BUỘC** phải đọc và tự đối chiếu với các chuẩn mực trong tài liệu này để ngăn ngừa triệt để các sai lầm kiến trúc, tư duy code đối phó, và đảm bảo tuân thủ 100% Hiến Pháp (`constitution.md`).

---

## 1. Quy Tắc Cấm Tuyệt Đối Giá Trị Mặc Định Ngầm & Số Ma Thuật (Zero Silent Fallbacks & Magic Numbers)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm hằng số dự phòng (Fallback Constants):** Tuyệt đối không khai báo các hằng số toàn cục (ví dụ: `CONGESTION_THRESHOLD = 0.85`, `RESTORE_THRESHOLD = 0.60`, `CAPACITY = 50.0`) ở đầu file hoặc trong class để làm phương án "dự phòng ngầm" khi đọc cấu hình thất bại.
- **Cấm giá trị mặc định ngụy trang qua `dict.get()`:** Tuyệt đối không dùng `dict.get("rate_mbps", 50.0)`, `dict.get("capacity_mbps", 50.0)`, `dict.get("threshold", 0.85)` đối với các thuộc tính mạng cốt lõi. Việc này sẽ âm thầm che giấu lỗi cấu hình bị thiếu hoặc sai sót ở tầng dữ liệu.
- **Cấm giá trị mặc định cho kích thước hàng đợi gói (Queue Size Fallback):** Tuyệt đối không dùng `dict.get("max_queue_size", 100)`. Kích thước hàng đợi gói FIFO ảnh hưởng trực tiếp đến hành vi rớt gói (Tail Drop Packet Loss) và hiện tượng Bufferbloat trong đo đạc Telemetry và kịch bản nghẽn mạng. Bắt buộc phải khai báo tường minh cho từng liên kết; nếu thiếu phải ném `KeyError` ngay lập tức.
- **Cấm nuốt ngoại lệ để gán giá trị giả định:** Không bao giờ viết khối `try...except` bắt lỗi rồi gán biến về một số mặc định (ví dụ: `except: self.congestion_ratio = 0.85`).
- **Cấm silent fallback khi thiếu trường điều kiện:** Tuyệt đối không tự gán `match_fields = {"in_port": 1}` hay rẽ nhánh ngầm khi caller không truyền tham số.

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Áp dụng nguyên tắc Fail-Fast:** Nếu metadata, file kịch bản, hoặc telemetry bị thiếu trường dữ liệu bắt buộc, hệ thống phải lập tức ném ngoại lệ (`KeyError`, `ValueError`, `RuntimeError`) kèm thông báo lỗi mô tả chính xác vị trí và khóa bị thiếu, hoặc ghi log mức `ERROR` và dừng luồng xử lý.
- **SSOT cho mọi ngưỡng chính sách:** Tất cả các ngưỡng vận hành (ngưỡng nghẽn, ngưỡng phục hồi, chu kỳ polling...) phải được nạp duy nhất từ `topology_metadata.json` (thuộc tính `"policy_thresholds"`).

---

## 2. Quy Tắc Bất Khả Tri Về Topology & Triệt Tiêu Tư Duy Nhị Phân (Topology-Agnostic & Zero-Code-Modification)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm định kiến nhị phân `PRIMARY` / `BACKUP`:** Tuyệt đối không giả định mạng chỉ có 2 đường đi cố định. Mọi cấu trúc mạng phải được xử lý như một đồ thị đa tuyến tổng quát ($P_1, P_2, \dots, P_N$).
- **Cấm bẫy tư duy đơn tuyến & bỏ quên đa đồ thị (No Single-Link Trap / Multi-Graph Blindspot):** Tuyệt đối không gom các đường đi hoặc các liên kết song song giữa cùng một cặp switch vào một nhãn chung chung (như `"DIRECT"`). Trong thực tế (Parallel Links, LAG, Multi-Link Trunking), giữa 2 switch có thể có nhiều sợi cáp với băng thông và độ trễ khác biệt nhau hoàn toàn (ví dụ Port 1 là 10G/1ms, Port 2 là 1G/5ms). Đường đi phải được định danh và phân giải tới cấp độ cặp cổng bước nhảy: $Path_k = [(u_1, p_{out}^{(1)}, v_1, p_{in}^{(1)}), \dots]$ với `path_id` động riêng biệt (ví dụ `PATH_sA:1_sB:1` và `PATH_sA:2_sB:2`), đọc trực tiếp từ `actions=[OUTPUT:port]` của OpenFlow Flow Rules để đo đạc và điều phối chuyển tải chính xác giữa các đường song song.
- **Cấm đóng khung tư duy vào bài toán Multi-WAN (No Multi-WAN Tunnel Vision):** Tuyệt đối không được giả định mọi topology đều bắt buộc phải có phân đoạn WAN, switch WAN, hoặc nhãn `type: "wan"` / `"transit"`. Không được viết các hàm chỉ hoạt động khi có `wan_profiles` hoặc ném lỗi/tê liệt hệ thống khi `wan_profiles` rỗng. Hệ thống là Universal SDN AI Orchestrator, phải xử lý bình đẳng mọi cấu trúc mạng (Data Center Leaf-Spine, Enterprise Campus LAN, Ring, Mesh, Tree...) dựa trên lý thuyết đồ thị thuần túy ($G = (V, E)$, Simple Paths, Dijkstra).
- **Cấm hardcode định danh thiết bị và cổng switch:** Không được fix cứng bất kỳ switch name/DPID (`s12`, `s16`, `s17`), số hiệu cổng kết nối (`port=3`, `port=4`), hay địa chỉ IP/MAC trong mã nguồn.
- **Cấm phụ thuộc vào tên hoặc nhãn thiết bị (No Device Name / Label Dependency):** Tuyệt đối không phỏng đoán chức năng, vai trò (Core, Gateway, WAN, Edge, Server, Host) hoặc cách xử lý đường đi của switch/host dựa trên tên gọi, nhãn (label) hay chuỗi ký tự. Mọi quyết định kỹ thuật phải dựa trên cấu trúc đồ thị (bậc liên kết, ma trận kề, ma trận trọng số link) và các thuộc tính khai báo tường minh trong metadata.
- **Cấm suy luận vai trò thiết bị bằng từ khóa chuỗi (String Heuristics):** Tuyệt đối không dùng so sánh chuỗi như `"traf" in node_name.lower()`, `"web" in node_name.lower()`, `"srv" in ip` để đoán biết vai trò của host hay switch.
- **Cấm lọc tiền tố chuỗi giòn (Brittle Prefix Assumption):** Tuyệt đối không viết `if u.startswith("s")` để kiểm tra switch. Phải hỗ trợ chuẩn hóa đa hình DPID (số nguyên `12`, chuỗi số `"12"`, chuỗi tên `"s12"`, chuỗi hex `"0x0c"`).
- **Cấm tạo các luồng mẫu cố định (`default_flow`):** Không được tự ý đưa các cặp luồng cố định vào metadata hoặc khởi tạo trong service để làm "luồng đo lường mặc định".

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Khám phá đường đi thuần túy bằng Thuật toán Đồ thị (Graph Algorithms):**
  - Mọi đường đi ứng viên ($P_1, \dots, P_N$) phải được phát hiện động bằng thuật toán tìm đường trên đồ thị (`discover_transit_paths`).
  - Tuyến mặc định (`default_path_id`) được xác định tất định qua hàm chi phí OSPF nhỏ nhất kết hợp tie-breaker chống route flapping.
- **Sinh Flow Rules đối xứng tự động (Bidirectional Symmetric Steering):**
  - Khi bẻ luồng qua bất kỳ tuyến nào, tự động xác định Forward Rules trên switch biên ingress và Reverse Rules trên switch biên egress từ cấu trúc liên kết kề mà không cần chỉ định cổng cứng.
- **Mã nguồn chạy được trên mọi topology:** Bất kỳ file mã nguồn nào (`controller/`, `backend_ai/`, `network/`, `frontend/`) phải có khả năng hoạt động trên một sơ đồ mạng bất kỳ hoàn toàn mới mà không cần chỉnh sửa một dòng code nào.

---

## 3. Quy Tắc Tái Cấu Trúc Triệt Để Thay Vì Vá Tạm Đối Phó (Thorough Refactoring vs Cosmetic Patching)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm xóa comment cảnh báo để che mắt (Cosmetic Comment Removal):** Tuyệt đối không bao giờ chỉ xóa comment cảnh báo `# WARNING: HARDCODED / MOCK / FALLBACK` mà giữ nguyên chữ ký hàm, tham số lỗi hoặc logic hardcode bên dưới. Xóa comment mà không sửa code là hành vi che giấu lỗi nghiêm trọng.
- **Cấm tư duy chắp vá "Or-Fallback" (The Defensive Or-Fallback Trap):** Tuyệt đối không dùng toán tử `||` hoặc toán tử 3 ngôi `? :` để nối đuôi giữ lại logic cũ, ví dụ:
  - `isSteered = routingState === 'STEERED' || activePath === 'BACKUP'`
  - `isSelected = isTraversed || (activePathId ? ... : (activePath === 'BACKUP' && node.id.includes('17')))`
  - `elif active_path in ("PRIMARY", "DEFAULT"): ... elif active_path == "BACKUP": ...`
  Cách viết này khiến nhánh fallback cũ tiếp tục tồn tại vĩnh viễn và sẽ gây lỗi nghiêm trọng khi chạy trên topology mới.
- **Cấm duy trì hằng số / alias "Deprecated" (Lingering Deprecated Aliases):** Không giữ lại các hằng số cũ như `PRIMARY_PATH_PORT`, `BACKUP_WAN_SWITCH` trong file cấu hình dưới danh nghĩa "để tương thích ngược cho caller cũ". Điều này tạo ra nợ kỹ thuật và làm chậm quá trình chuyển đổi.

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Xóa bỏ dứt điểm logic cũ (Clean Break):** Khi refactor sang kiến trúc mới, phải loại bỏ 100% các nhánh rẽ nhị phân, xóa sạch các biến deprecated, và chủ động cập nhật toàn bộ các caller/tests liên quan.
- **Hai cấp độ phân giải rõ ràng (Two-Tier Resolution):** Đối với các hàm tính toán metric tuyến:
  1. *Cấp 1 (Live Flow Mode):* Lấy dữ liệu trực tiếp từ các luồng chuyển tiếp thời gian thực của SDN Controller.
  2. *Cấp 2 (Dynamic Graph Mode):* Khi mạng rảnh (idle), truy xuất trực tiếp từ thuật toán đồ thị của metadata (`discover_transit_paths`), tuyệt đối không silent fallback về 0.0 hay fake defaults.

---

## 4. Quy Tắc Báo Cáo Minh Bạch Dựa Trên Bằng Chứng (Evidence-Based Verification & Honest Reporting)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm báo cáo hoàn tất dựa trên cảm tính hoặc phỏng đoán (No Hallucinated Progress):** Tuyệt đối không bao giờ tuyên bố "đã xong", "đã hoàn tất 100%", hoặc "đã đạt 85-90%" chỉ vì thấy unit test pass hoặc chỉ mới sửa một vài file bề mặt.
- **Cấm che giấu rủi ro và các điểm chưa sửa:** Không được bỏ qua các file helper, file test cũ, hay khối `if __name__ == "__main__":` khi chúng vẫn còn chứa code vi phạm.

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Kiểm toán chéo bằng công cụ độc lập (Grep Audit):** Trước khi khẳng định hoàn tất bất kỳ mục tiêu nào, Agent **BẮT BUỘC PHẢI CHẠY LỆNH QUÉT TOÀN BỘ WORKSPACE**:
  ```bash
  grep -rn --exclude-dir={__pycache__,.next,node_modules} "PRIMARY" .
  grep -rn --exclude-dir={__pycache__,.next,node_modules} "BACKUP" .
  ```
- **Báo cáo trung thực:** Kết quả báo cáo phải đính kèm minh chứng thực tế từ lệnh quét. Nếu vẫn còn tồn tại từ khóa cấm trong logic nghiệp vụ, phải báo cáo trung thực là chưa hoàn thành và liệt kê chính xác các điểm còn sót.

---

## 5. Quy Tắc Kiến Trúc Giao Diện Hướng Dữ Liệu (Data-Driven Frontend UI)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm hardcode mảng thiết bị tĩnh trên UI (No Static Device Mocking):** Các component giao diện tuyệt đối không được tự gõ tay danh sách switch hay host cố định (như `s15`, `s16`, `s17`) và tự tính tỷ lệ nghẽn bằng công thức chia cho hằng số (như `bandwidth / 50` hay `bandwidth / 10`).
- **Cấm cố định nút điều khiển 2 trạng thái (No Hardcoded 2-State Buttons):** Không vẽ sẵn các nút bấm cố định mang tên "Normal (Primary)" hay "Reroute (Backup)" với sự kiện gửi chuỗi cố định.

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Frontend là bộ hiển thị dữ liệu thuần túy (Passive Renderer):**
  - Toàn bộ danh sách thiết bị trên bảng biểu và heatmap phải được render động qua hàm `.map()` từ mảng `nodes` do Backend API cung cấp.
  - Toàn bộ các nút bấm điều khiển bẻ tuyến phải được sinh động bằng vòng lặp `.map()` qua mảng `available_paths: PathInfo[]` từ Backend API. Khi click, gửi đúng `path.path_id` động của tuyến được chọn.
- **Dung lượng hiển thị lấy từ Backend:** Sử dụng trường `active_path_capacity_mbps` từ API phản hồi, tuyệt đối không dùng 2 hằng số mẫu số cố định trên client.

---

## 6. Quy Tắc Tôn Trọng Nguồn Chân Lý Duy Nhất (Single Source of Truth - SSOT)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm duy trì "Shadow Mappings":** Tuyệt đối không duy trì song song các dictionary ánh xạ thông tin mạng (như bảng IP, bảng MAC, `HOST_ZONE_MAP`, `SUBNET_ZONE_MAP`, danh sách switch) ở các file code Python khi dữ liệu đó đã tồn tại trong metadata.
- **Cấm phân mảnh cấu hình:** Không phân tán thông số mạng vào nhiều file cấu hình khác nhau dẫn đến tình trạng "Split-Brain Configuration".

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Một file metadata duy nhất:** Toàn bộ thông tin thực thể mạng (hosts, switches, links, link_profiles, zones, policy_thresholds) chỉ được khai báo tại `backend_ai/config/topology_metadata.json`.
- **Phân định ranh giới file rõ ràng:** File `network/config.py` chỉ được phép chứa các biến môi trường dịch vụ runtime (IP, Port của Controller, URL của Backend AI). Tuyệt đối không chứa bất kỳ dữ liệu cấu trúc mạng nào.

---

## 7. Quy Tắc Tách Biệt Định Nghĩa Kịch Bản Và Động Cơ Thực Thi (Separation of Concerns)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm nhúng logic kịch bản vào engine:** Không viết các hàm sinh tải cố định với IP cứng bên trong file thực thi (`traffic_generator.py`).
- **Cấm telemetry giả lập đè lên Controller thực tế:** Bộ điều phối kịch bản (`scenario_engine.py`) chỉ chuyên trách việc sinh tải vật lý (iperf3 / ping) và điều khiển link status; tuyệt đối không tự tính toán RTT M/M/1 hay loss lý thuyết rồi bắn telemetry đè lên số đo của Ryu Controller khi chạy live.

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Engine là công cụ thuần túy:** `TrafficGenerator` chỉ là động cơ thực thi lệnh, không chứa tri thức về việc kịch bản có những host nào.
- **Controller độc quyền telemetry:** Khi chạy Mininet thật, chỉ duy nhất Ryu SDN Controller (`controller/client.py`) được phép đo đạc OpenFlow Port Stats và đẩy telemetry lên Backend.

---

## 8. Quy Trình Làm Việc Kỷ Luật & Chặn Lỗi Lan Truyền (Touchpoint Audit & Fail-Fast)

### Các Anti-Patterns Bị Nghiêm Cấm:
- **Cấm sửa file lan man khi chưa được duyệt:** Khi người dùng yêu cầu phân tích hoặc lên kế hoạch, tuyệt đối không tự ý nhảy vào chỉnh sửa mã nguồn các module không liên quan.
- **Cấm tạo breaking change không kiểm soát:** Thay đổi return contract của một hàm mà không kiểm tra xem các caller khác có bị crash hay không.

### Chuẩn Mực Bắt Buộc Phải Thực Hiện (The Right Way):
- **Lập kế hoạch và đánh giá tác động toàn diện (Touchpoint Audit - Principle IX):**
  1. Xác định rõ ràng mọi caller thượng tầng (upstream) và hạ tầng (downstream) trước khi thay đổi contract của bất kỳ hàm hay class nào.
  2. Kiểm tra trạng thái rỗng (Empty-state): Nếu một hàm thay đổi từ trả về mock sang trả về rỗng (`[]`), phải đảm bảo các module gọi nó không bị chia cho 0 (`ZeroDivisionError`) hoặc tạo threadpool 0 luồng.
- **Xác nhận với người dùng trước khi thực thi:** Chỉ bắt đầu sửa đổi sau khi phương án kiến trúc đã được làm rõ và thống nhất.
- **Chạy kiểm thử tự động toàn diện:** Sau mỗi lần chỉnh sửa, bắt buộc chạy lại toàn bộ test suite (`python -m unittest discover tests`) và kiểm tra kiểu dữ liệu (`npx tsc --noEmit`) để xác nhận tính toàn vẹn.

---

## 9. Danh Mục Tự Kiểm Điểm Bắt Buộc Trước Khi Phản Hồi (Self-Restraint Checklist)

Sau mỗi lần chỉnh sửa mã nguồn hoặc cấu hình, Agent bắt buộc phải tự rà soát lại đoạn code đã tạo/sửa theo checklist sau:

- [ ] **1. Có số ma thuật / fallback ngầm nào không?** (Đã loại bỏ hết `get(..., default)`, `threshold = 0.85`, `capacity = 50.0` chưa? Đã fail-fast bằng `KeyError` chưa?)
- [ ] **2. Có phụ thuộc vào tên chuỗi cụ thể nào không?** (Có lệnh `if "xyz" in name` nào không? Có ép buộc tên host cụ thể nào không?)
- [ ] **3. Code có chạy được trên topology khác không?** (Có hardcode DPID, switch port, link cố định nào không?)
- [ ] **4. Có bị đóng khung tư duy Multi-WAN không?** (Nếu xóa sạch toàn bộ nhãn 'wan' khỏi metadata, hệ thống có chạy trơn tru bình thường không? Có hàm nào ném lỗi khi `wan_profiles` rỗng không?)
- [ ] **5. Dữ liệu có lấy từ SSOT không?** (Có tạo dictionary trùng lặp với `topology_metadata.json` không?)
- [ ] **6. Có để lại code rác, dummy data hay hàm legacy không?**
- [ ] **7. Có đang dùng 'Or-Fallback' (`||`, `? :`) để che đậy code cũ không?** (Tuyệt đối không viết `isSteered = routingState === 'STEERED' || activePath === 'BACKUP'`).
- [ ] **8. Có sửa thật sự phần logic không, hay chỉ xóa mỗi comment che mắt người dùng?** (Cấm tuyệt đối việc chỉ xóa thẻ `# WARNING` mà để nguyên tham số và logic lỗi bên dưới).
- [ ] **9. Đã quét `grep -rn` để kiểm toán chéo trên toàn bộ workspace chưa?** (Tuyệt đối không báo cáo "đã xong" dựa trên suy đoán mà chưa có kết quả quét `grep` độc lập chứng minh).
- [ ] **10. Đã chạy test tự động chưa và kết quả ra sao?**

---

## 10. Nhật Ký Lỗi Sai Của Agent Đã Bị Phát Hiện & Bài Học Xương Máu (Agent Mistake Audit Log)

Mục này lưu trữ tất cả các lỗi vi phạm nguyên tắc do Agent tạo ra trong quá trình phát triển dự án và bị người dùng phát hiện, nhằm ngăn chặn tuyệt đối việc tái phạm:

### Case 1 (2026-11-21): Lỗi Silent Fallback `max_queue_size = 100` trong `PBL4DynamicTopo`
* **Vị trí**: `network/topo_v1.py` dòng 186.
* **Mã vi phạm**: `raw_queue = prof.get("max_queue_size", lk.get("max_queue_size", 100))`
* **Bản chất sai phạm**: Agent đã tự ý thêm giá trị ngầm định `, 100` khi đọc kích thước hàng đợi gói. Nếu người dùng quên khai báo `max_queue_size` trong metadata, hệ thống không báo lỗi mà âm thầm gán 100 gói.
* **Hậu quả**: Vi phạm Principle VIII, làm sai lệch mô hình rớt gói (Tail Drop Loss) khi đo đạc Telemetry thực tế.
* **Bài học & Khắc phục**: Xóa bỏ hoàn toàn giá trị `100`, yêu cầu `raw_queue = prof.get("max_queue_size", lk.get("max_queue_size"))` và kiểm tra `if raw_queue is None: raise KeyError(...)`.

### Case 2 (2026-11-21): Lỗi Nuốt Ngoại Lệ `except ...: pass` trong `ryu_app.py` và `topology_service.py`
* **Vị trí**: `controller/ryu_app.py` (dòng 271) và `backend_ai/services/topology_service.py` (dòng 772).
* **Mã vi phạm**: `except (ValueError, KeyError) as e: pass` và `except ValueError: pass`.
* **Bản chất sai phạm**: Agent đã cẩu thả viết `pass` để nuốt lỗi khi hàm `_normalize_dpid` hoặc `int(s, 16)` ném ngoại lệ.
* **Hậu quả**: Vi phạm Principle VIII. Lỗi DPID hỏng hoặc switch không hợp lệ bị che giấu âm thầm, làm sai lệch bảng định tuyến OpenFlow mà không có bất kỳ log lỗi nào.
* **Bài học & Khắc phục**: Cấm 100% `except: pass`. Bắt buộc phải log chi tiết `[ERROR]` hoặc `[WARNING]` kèm ngữ cảnh `{e}` và thông tin cổng/switch.

### Case 3 (2026-11-21): Lỗi Tái Diễn Silent Fallback `link_capacity = "100M"` Trong Nhánh `else:` Của `topology_service.py`
* **Vị trí**: `backend_ai/services/topology_service.py` (dòng 454).
* **Mã vi phạm**:
  ```python
  if meta:
      if "bandwidth" not in meta:
          raise KeyError(...)
      link_capacity = meta["bandwidth"]
  else:
      link_capacity = "100M"  # Lỗi: Lén lút fallback ngầm về 100M trong nhánh else!
  ```
* **Bản chất sai phạm**: Khi người dùng yêu cầu bỏ fallback về 100M và ném lỗi, Agent chỉ chăm chăm sửa nhánh `if meta:` để ném `KeyError`, nhưng trong nhánh `else:` (dành cho thiết bị chưa khai báo) lại giữ nguyên phản xạ cũ gán `link_capacity = "100M"`. Điều này thể hiện tư duy sửa code đối phó nửa vời và vi phạm trực diện Principle VIII (cấm tuyệt đối khái niệm *"nếu thiếu thì ngầm định 100M"*).
* **Hậu quả**: Khi có thiết bị lạ cắm vào mạng, hệ thống tự động vẽ liên kết 100 Mbps giả lập mà không có bất kỳ căn cứ đo lường hay cấu hình nào, tạo dữ liệu ảo (mock data) trên NOC Dashboard.
* **Bài học & Khắc phục**: Khi sửa code loại bỏ fallback, bắt buộc phải audit toàn bộ các nhánh rẽ (`if`, `elif`, `else`). Nếu thiết bị chưa khai báo trong metadata, liên kết phải mang giá trị trung thực `capacity = "0M"`, `delay = "0ms"`, `discovery_status = "UNCONFIGURED"`, tuyệt đối không được tự tiện bịa ra dung lượng danh định.

### Case 4 (2026-11-25): Lỗi Xem Trạng Thái Mạng Rảnh Rỗi `"IDLE"` Là Một Switch/Path Trong `topology_service.py`
* **Vị trí**: `backend_ai/services/topology_service.py` (hàm `get_active_path_metrics` và `get_active_path_link_keys`).
* **Mã vi phạm**:
  ```python
  # Trong TelemetryService (khi mạng chưa có lưu lượng):
  self._state["active_path_id"] = "IDLE"

  # Trong TopologyService:
  req_path_id = active_path_id ...
  # Hàm cố gắng tìm switch hoặc path mang tên "IDLE" trong đồ thị topology:
  err_msg = (
      f"[TopologyService ERROR] Không tìm thấy tuyến đường '{target_p_id}' "
      f"khả dụng giữa source='{src}' và target='{tgt}' trong đồ thị topology: {list(paths.keys())}."
  )
  logger.error(err_msg)
  ```
* **Bản chất sai phạm**: Nhầm lẫn giữa **trạng thái vận hành mạng** (`"IDLE"`) và **định danh thực thể đồ thị** (`path_id` / `dpid`). Khi mạng rảnh rỗi, `active_path_id` được gán nhãn trạng thái `"IDLE"`. Khi `TelemetryService` gọi `get_active_path_metrics`, `TopologyService` lại coi chuỗi `"IDLE"` là một `path_id` thực tế cần truy vấn trong đồ thị và ghi log `ERROR` spam liên tục mỗi chu kỳ 0.5s.
* **Hậu quả**:
  - Gây báo động đỏ giả mạo (`[ERROR]` liên tục trong console Backend) dù hệ thống đang hoạt động hoàn toàn bình thường ở trạng thái chờ.
  - Vi phạm Principle IX (Holistic Cross-Component Impact): Không xử lý nhất quán hợp đồng dữ liệu giữa `TelemetryService` (nơi sinh nhãn `"IDLE"`) và `TopologyService` (nơi tiêu thụ tham số).
* **Bài học & Khắc phục**:
  - Tại tầng tiêu thụ `TopologyService`: Nhận diện rõ ràng ngữ cảnh `if req_path_id == "IDLE": req_path_id = None`, tự động truy xuất thông số danh định của đường mặc định (`default_path_id`) thay vì cố tìm node tên `"IDLE"`.
  - Triệt tiêu hoàn toàn log spam giả mạo, giữ vững tính trung thực của trạng thái mạng mà không tạo mock data.

### Case 5 (2026-11-25): Lỗi Thiếu Bộ Đếm Trễ Hysteresis Gây Route Flapping Trong `policy.py` (Bẻ Tuyến Rồi Xóa Trong 0.75s)
* **Vị trí**: `backend_ai/decision/policy.py` (hàm `evaluate`, dòng 269-278).
* **Mã vi phạm**:
  ```python
  # Trong policy.py:
  if default_path_id and curr_path != str(default_path_id) and max_bw < restore_trigger_bw:
      return "RESTORE", {
          "action": "RESTORE",
          "target_path_id": str(default_path_id),
          "reason": f"Lưu lượng mạng đã hạ nhiệt an toàn ({max_bw:.1f} Mbps < {restore_trigger_bw:.1f} Mbps)..."
      }
  ```
* **Bản chất sai phạm**: Kích hoạt hành động `RESTORE` ngay lập tức tại chu kỳ đo đầu tiên khi băng thông tức thời $max\_bw < restore\_trigger\_bw$ mà **hoàn toàn không có bộ đếm chu kỳ trễ (Consecutive Normal Cycles Counter)**. Trong môi trường mạng thực tế, lưu lượng có dao động vi mô tự nhiên (bursts & dips). Khi luồng voi đang chạy, chỉ cần một khe thời gian 0.5s băng thông đo được tụt nhẹ xuống dưới ngưỡng, hệ thống lập tức ra lệnh RESTORE (chỉ 0.75s sau khi REROUTE), xóa sạch FlowMod vừa cài đặt, đẩy mạng trở lại tuyến cũ và gây ra dao động tuyến liên tục (**Route Flapping**).
* **Hậu quả**:
  - Vi phạm trực diện **Principle VII (Quantitative Benchmarking - Route Flapping Prevention)** và **Principle VIII**.
  - Kết nối TCP bị xáo trộn, rớt gói, đảo lộn thứ tự gói tin (Out-of-order packets) do đường truyền bị chuyển qua chuyển lại liên tục.
* **Bài học & Khắc phục**:
  - Bổ sung bộ đếm `_consecutive_normal_count` (hoặc cấu hình từ metadata `consecutive_normal_count = 3`).
  - Chỉ khi băng thông duy trì liên tục dưới ngưỡng phục hồi trong **ít nhất 3 chu kỳ đo liên tiếp** ($\ge 3$ consecutive cycles), Policy Engine mới được phép phát lệnh `RESTORE`. Nếu có bất kỳ chu kỳ nào vượt ngưỡng, bộ đếm lập tức reset về 0.

### Case 6 (2026-11-25): Lỗi Silent Fallback `match: {}` Gây Bẻ Thô Bạo Toàn Bộ Cổng Thay Vì Nắn Riêng Luồng Voi (Vi Phạm Selective Elephant Flow Steering)
* **Vị trí**: `backend_ai/api/routes.py` (dòng 227-228, 328-329, 391-392).
* **Mã vi phạm**:
  ```python
  # Trong routes.py:
  elephant_match = extract_elephant_flow_match(system_state.get("top_flows", []))
  match_to_use = elephant_match if elephant_match is not None else {}
  ok = await asyncio.to_thread(apply_path_steering, target_p, match_fields=match_to_use)
  ```
  Dẫn đến log thực thi trên switch:
  `[FlowManager] Đẩy FlowMod thành công: Switch dpid=12 (cổng đích 2, priority 200, match={})`
* **Bản chất sai phạm**: Tự ý dùng fallback ngầm sang dictionary rỗng `match_to_use = {}` khi `extract_elephant_flow_match` chưa trích xuất được 5-tuple của luồng voi (do bộ đếm flow stats của Ryu chưa kịp tổng hợp mảng `top_flows`). Trong giao thức OpenFlow, một FlowMod có `match: {}` và `priority=200` sẽ **khớp với 100% tất cả các gói tin** đi qua switch.
* **Hậu quả**:
  - Vi phạm trực diện **Principle XI.3 (Selective Granularity)** và **Principle VIII (Absolute Prohibition of Silent Fallbacks)**.
  - Toàn bộ lưu lượng của doanh nghiệp (web, database query, dns, voice, email bình thường) bị bẻ thô bạo sang đường dự phòng công suất thấp, gây tắc nghẽn dây chuyền trên tuyến dự phòng thay vì chỉ nắn riêng luồng voi (Elephant Flow).
* **Bài học & Khắc phục**:
  - Tuyệt đối cấm fallback sang `match = {}` khi mục tiêu là selective steering.
  - Nếu chưa có 5-tuple của luồng voi (`elephant_match is None`), hệ thống phải ghi log `WARNING: Chưa xác định được 5-tuple của Elephant Flow, tạm hoãn nắn tuyến chờ chu kỳ sau`, giữ nguyên trạng thái chuyển tiếp bình thường thay vì cài đặt wildcard rule bẻ thô cả switch.

---

> **Cam kết của Agent:** Bất kỳ phản hồi nào của Agent sau khi chạm vào mã nguồn đều phải kèm theo phần **Self-Restraint & Risk Report** minh bạch, trung thực, không giấu lỗi và không đối phó.
