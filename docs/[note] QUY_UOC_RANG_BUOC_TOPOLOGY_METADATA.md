# Quy Ước & Ràng Buộc Kỹ Thuật Định Dạng `topology_metadata.json`

> **Tài liệu Đặc tả Chuẩn (Specification & Data Contract - SSOT)**  
> **Áp dụng cho:** Tất cả các thành phần nạp, đọc, thẩm định và khởi tạo sơ đồ mạng (`network/topo_v1.py`, `backend_ai`, `controller`, `frontend`).  
> **Mục tiêu cốt lõi:**  
> 1. Triệt tiêu hoàn toàn mã giả lập (Mock Data), giá trị mặc định phỏng đoán (Default Fallbacks) và Hardcoding ở cả tầng Backend, Controller lẫn Frontend.  
> 2. Đảm bảo file cấu hình sơ đồ mạng `topology_metadata.json` luôn tuyệt đối chính xác, không gây lỗi va chạm DPID, không gây xung đột cổng và tương thích 100% với OpenFlow 1.3 trên mọi quy mô mạng ($N$ switches).

---

## 1. Triết Lý Thiết Kế: Zero Mock, Zero Silent Fallback & UI Completeness

1. **Nguyên tắc Chân lý Duy nhất (Principle X - Single Source of Truth)**:
   * Toàn bộ thuộc tính của mạng (kể cả thuộc tính vật lý Mininet lẫn thuộc tính hiển thị Dashboard) **BẮT BUỘC PHẢI ĐƯỢC KHAI BÁO TƯỜNG MINH TRONG METADATA**.
   * **Tuyệt đối cấm gán giá trị mặc định ngầm định (No Silent Fallback to Defaults)**: Không được phép có khái niệm *"nếu thiếu thì ngầm định 100M"* hay *"ngầm định queue=100 cho WAN"*. Mỗi thiết bị, mỗi cổng, mỗi sợi cáp phải được cấu hình chính xác theo hồ sơ kỹ thuật.
2. **Nguyên tắc Đầy đủ cho Giao diện (UI Completeness Mandate - Chống Hardcode Frontend)**:
   * Các thuộc tính như `label`, `sublabel`, `type/role`, `zone`, `tier`, `color_hex` **BẮT BUỘC PHẢI CÓ (MANDATORY)**.
   * Nếu để các trường này là "Không bắt buộc", lập trình viên Frontend khi làm giao diện sẽ rơi vào cái bẫy tự chế (mock) dữ liệu fallback (`node.zone || 'DEFAULT'`, `node.color || '#3b82f6'`), dẫn đến việc hardcode tái diễn trên Web NOC. Khi metadata có đủ 100% thông tin, tầng giao diện chỉ việc đọc và render động hoàn toàn.

---

## 2. Quy Ước Chi Tiết Cho Từng Khối Thực Thể

---

### 2.1. Thiết Bị Chuyển Mạch (OpenFlow Switch)

Thiết bị chuyển mạch là các nút chuyển tiếp gói tin Data Plane trong mạng OpenFlow.

* **Dấu hiệu nhận diện kỹ thuật**: **BẮT BUỘC CÓ TRƯỜNG `dpid`**.
* **Bảng quy ước bắt buộc cho Switch**:

| Tên trường | Phân loại | Kiểu dữ liệu | Bắt buộc | Quy chuẩn kỹ thuật & Định dạng |
| :--- | :--- | :--- | :---: | :--- |
| `dpid` | **Technical** | `string` | **BẮT BUỘC** | Chuỗi **16 ký tự Hexadecimal viết thường** đại diện cho Datapath ID 64-bit trong OpenFlow (`^[0-9a-f]{16}$`). Phải là **DUY NHẤT** trên toàn mạng. |
| `label` | **UI Display**| `string` | **BẮT BUỘC** | Tên hiển thị chính trên node (ví dụ: `"Core SDN SW1"`). Cấm để trống. |
| `sublabel` | **UI Display**| `string` | **BẮT BUỘC** | Nhãn phụ hiển thị chi tiết (ví dụ: `"Master Core S7"`). Cấm để trống. |
| `type` / `role`| **UI/Semantic**| `string` | **BẮT BUỘC** | Vai trò ngữ nghĩa để Frontend render Icon tương ứng (`"switch"`, `"core"`, `"firewall"`, `"lb"`, `"wan"`, `"leaf"`, `"spine"`, `"gateway"`). |
| `zone` | **UI/Topology**| `string` | **BẮT BUỘC** | Mã định danh vùng mạng trực thuộc, **bắt buộc phải tồn tại trong khối `zones`** (`"DMZ"`, `"MAIN_OFFICE"`, `"DATA_CENTER"`, `"REMOTE_A"`, `"REMOTE_B"`, `"WAN"`). |
| `tier` | **UI Layout** | `integer` | **BẮT BUỘC** | Thứ bậc phân tầng trên sơ đồ topology để tính tọa độ tự động (1: Access/Host, 2: Distribution/Edge, 3: Core, 4: Border/DMZ). Giá trị $\ge 1$. |
| `is_critical` | **UI/SLA** | `boolean` | **BẮT BUỘC** | Đánh dấu thiết bị trọng yếu (`true` hoặc `false`). Dùng cho cảnh báo SLA và trạng thái High Availability trên Dashboard. |
| `gateway_ip` | **Technical** | `string` | *Tùy chọn* | **Chỉ dùng khi Switch đóng vai trò Gateway L3**. Đặt tên rõ là `gateway_ip` hoặc `mgmt_ip`. **TUYỆT ĐỐI CẤM ĐẶT TÊN LÀ `ip`** (xem Mục 4). |

---

#### ⚠️ QUY TẮC ĐỊNH DẠNG DPID TỔNG QUÁT CHO MỌI SỐ LƯỢNG SWITCH ($N$)

> [!CAUTION]
> **TỬ HUYỆT VA CHẠM HEXADECIMAL (HEX TRAP)**:  
> OpenFlow quy định DPID là một số nguyên không dấu 64-bit và biểu diễn dưới dạng **chuỗi Hexadecimal 16 ký tự**.  
> * Số `10` trong hệ thập phân khi đổi sang Hex là `0x0a` $\rightarrow$ DPID là `"000000000000000a"`.  
> * Nếu người dùng viết nhầm theo kiểu thập phân có số 0 đệm đầu: `"0000000000000010"` $\rightarrow$ Ryu Controller sẽ parse thành `0x10 = 16`!  
> * Hậu quả: Switch 10 bị controller nhận diện thành Switch 16. Khi hệ thống có switch 16 thật, cả hai switch sẽ xung đột trên controller, gây crash toàn bộ hệ thống định tuyến!

##### Công Thức Toán Học Chuẩn Cho Bất Kỳ Switch ID $N$ Nào:
$$\text{DPID} = \texttt{f"\{int(switch\_id):016x\}"}$$
* Trong Python: `f"{int_id:016x}"`
* Trong JavaScript/TypeScript: `Number(id).toString(16).padStart(16, '0')`
* **Quy chuẩn ký tự**: Bắt buộc dùng chữ cái **thường** (`a-f`), tuyệt đối không viết hoa (`A-F`).

##### Bảng Đối Chiếu Dải Số Mở Rộng Cho Mọi Quy Mô Mạng:

| Dải Switch ID ($10$) | Dải Hexadecimal | Định dạng DPID chuẩn 16 ký tự | Ví dụ điển hình |
| :--- | :--- | :--- | :--- |
| **$1 \dots 9$** | `0x01` $\dots$ `0x09` | `0000000000000001` $\dots$ `0000000000000009` | Switch 1 $\rightarrow$ `0000000000000001` |
| **$10 \dots 15$** | `0x0a` $\dots$ `0x0f` | `000000000000000a` $\dots$ `000000000000000f` | **Switch 10 $\rightarrow$ `000000000000000a`**<br>**Switch 15 $\rightarrow$ `000000000000000f`** |
| **$16 \dots 255$** | `0x10` $\dots$ `0xff` | `0000000000000010` $\dots$ `00000000000000ff` | **Switch 16 $\rightarrow$ `0000000000000010`**<br>Switch 100 $\rightarrow$ `0000000000000064` |
| **$256 \dots 4095$** | `0x100` $\dots$ `0xfff` | `0000000000000100` $\dots$ `0000000000000fff` | Switch 256 $\rightarrow$ `0000000000000100`<br>Switch 1000 $\rightarrow$ `00000000000003e8` |
| **$4096 \dots 65535$** | `0x1000` $\dots$ `0xffff` | `0000000000001000` $\dots$ `000000000000ffff` | Switch 5000 $\rightarrow$ `0000000000001388` |

---

### 2.2. Điểm Cuối Mạng (Terminal Endpoints: Host / Server / Client / Cloud)

Host là các node đầu cuối phát hoặc nhận lưu lượng mạng.

* **Dấu hiệu nhận diện kỹ thuật**: **BẮT BUỘC CÓ `ip` VÀ `mac`, TUYỆT ĐỐI KHÔNG CÓ TRƯỜNG `dpid`**.
* **Bảng quy ước bắt buộc cho Host**:

| Tên trường | Phân loại | Kiểu dữ liệu | Bắt buộc | Quy chuẩn kỹ thuật & Định dạng |
| :--- | :--- | :--- | :---: | :--- |
| `ip` | **Technical** | `string` | **BẮT BUỘC** | Địa chỉ IPv4 kèm mặt nạ mạng **bắt buộc định dạng CIDR** (ví dụ: `"10.0.1.10/24"`). Regex: `^(\d{1,3}\.){3}\d{1,3}/(8\|16\|24\|28\|30\|32)$`. **TUYỆT ĐỐI CẤM IP TRẦN KHÔNG CÓ SUBNET MASK** (xem Mục 3.8). Phải là **DUY NHẤT** trên toàn mạng. |
| `mac` | **Technical** | `string` | **BẮT BUỘC** | Chuỗi 6 cặp Hex định dạng chuẩn `xx:xx:xx:xx:xx:xx` viết thường (ví dụ: `"00:00:00:00:01:10"`). **BẮT BUỘC LÀ ĐỊA CHỈ UNICAST** (octet đầu phải là số chẵn). CẤM ĐỂ TRỐNG. Phải là **DUY NHẤT**. |
| `attached_switch` | **Technical** | `string` | **BẮT BUỘC** | Tên switch vật lý mà host cắm trực tiếp vào (ví dụ: `"s1"` hoặc `"1"`). Thiết bị đích phải tồn tại trong `devices` và có `dpid`. |
| `attached_port` | **Technical** | `integer` | **BẮT BUỘC** | Số hiệu cổng vật lý trên switch mà host kết nối tới ($\ge 1$). |
| `bandwidth` | **Technical** | `string/num` | **BẮT BUỘC** | **Năng lực card mạng thực tế của host**. CẤM DÙNG MẶC ĐỊNH. Máy trạm nhân viên khai báo `"100M"`, Cloud Gateway khai báo `"1000M"` (1G), Server DC khai báo `"10G"` (10000M). |
| `default_route` | **Technical** | `string` | *Tùy chọn* | Địa chỉ IP của Gateway định tuyến (ví dụ: `"10.0.1.1"`). Mininet sẽ tự động gán lệnh `defaultRoute="via 10.0.1.1"`. |
| `label` | **UI Display**| `string` | **BẮT BUỘC** | Tên hiển thị chính (ví dụ: `"HR Workstation"`, `"Web Server 1"`). |
| `sublabel` | **UI Display**| `string` | **BẮT BUỘC** | Nhãn phụ hiển thị chức năng (ví dụ: `"Public HTTP"`, `"Employee LAN"`). |
| `type` / `role`| **UI/Semantic**| `string` | **BẮT BUỘC** | Phân loại Endpoint để Frontend hiển thị Icon phù hợp (`"host"`, `"server"`, `"client"`, `"cloud"`, `"traffic_gen"`). |
| `zone` | **UI/Topology**| `string` | **BẮT BUỘC** | Vùng mạng trực thuộc (bắt buộc phải tồn tại trong `zones`). |

---

### 2.3. Đường Liên Kết Vật Lý (Network Physical Links)

Mỗi liên kết đại diện cho một sợi cáp vật lý hai chiều kết nối giữa 2 cổng thiết bị.

* **Bảng quy ước bắt buộc cho Link**:

| Tên trường | Phân loại | Kiểu dữ liệu | Bắt buộc | Quy chuẩn kỹ thuật & Định dạng |
| :--- | :--- | :--- | :---: | :--- |
| `src` | **Technical** | `string` | **BẮT BUỘC** | ID thiết bị nguồn. **BẮT BUỘC LÀ CHUỖI** (`"1"`, `"s12"`). CẤM KIỂU SỐ NGUYÊN (xem Mục 3.11). Phải tồn tại trong `devices`. |
| `src_port` | **Technical** | `integer` | **BẮT BUỘC** | Số hiệu cổng xuất trên thiết bị nguồn ($1 \le \text{port} \le 65279$). Cấm cổng $\ge 65280$ (OpenFlow Reserved). |
| `dst` | **Technical** | `string` | **BẮT BUỘC** | ID thiết bị đích. **BẮT BUỘC LÀ CHUỖI** (`"2"`, `"ext_usr"`). CẤM KIỂU SỐ NGUYÊN. Phải tồn tại trong `devices`. |
| `dst_port` | **Technical** | `integer` | **BẮT BUỘC** | Số hiệu cổng nhập trên thiết bị đích ($1 \le \text{port} \le 65279$). Cấm cổng $\ge 65280$ (OpenFlow Reserved). |
| `capacity` / `bandwidth`| **Technical** | `string/num` | **BẮT BUỘC** | Băng thông tối đa của liên kết vật lý (được nạp vào Linux `tc`). Giá trị $> 0$. Xem Mục 5 để biết chuẩn đơn vị. |
| `delay` | **Technical** | `string/num` | **BẮT BUỘC** | Độ trễ truyền dẫn danh định của sợi cáp (được nạp vào Linux `netem`). Giá trị $\ge 0$. |
| `max_queue_size` | **Technical** | `integer` | **BẮT BUỘC** | **Kích thước hàng đợi gói FIFO trên cổng để đo Tail Drop Packet Loss**. CẤM DÙNG MẶC ĐỊNH. Phải khai báo tường minh cho từng sợi cáp (ví dụ: WAN bottleneck = `100`, Core LAN = `1000`). |

---

### 2.4. Bản Chất & Khác Biệt Giữa `links` Và `link_profiles`

Rất nhiều kỹ sư nhầm lẫn hoặc không rõ tại sao file metadata lại có cả 2 khối `links` và `link_profiles`. Dưới đây là phân định bản chất kiến trúc:

1. **Khối `links` (Sơ đồ đấu nối vật lý - Physical Topology / Graph Wiring)**:
   * **Bản chất**: Trả lời câu hỏi **"Sợi cáp này đang cắm ở đâu?"** ($G = (V, E)$).
   * Định nghĩa điểm đầu (`src`, `src_port`) và điểm cuối (`dst`, `dst_port`). Mininet dùng thông tin này để gọi lệnh `self.addLink(node1, node2, port1=p1, port2=p2)`.
2. **Khối `link_profiles` (Hồ sơ chính sách QoS / SLA / Routing Policy)**:
   * **Bản chất**: Trả lời câu hỏi **"Sợi cáp này có đặc tính truyền dẫn và vai trò chiến lược gì?"**.
   * Lưu trữ các tham số QoS (`bandwidth`, `delay`) và vai trò logic (`role`: `"WAN_TRANSIT_16"`, `"CORE"`, `"ACCESS"`).
3. **Lỗ Hổng Lịch Sử & Kiến Trúc Tương Lai (SSOT Mandate)**:
   * **Lỗ hổng cũ**: Trong file cũ, mảng `links` chỉ có thông tin cổng mà thiếu băng thông/độ trễ, buộc `topo_v1.py` phải hardcode `bw=100, delay='1ms'`, trong khi `link_profiles` lại lưu dạng key `"12-16"` (gây mất dấu khi có 2 sợi cáp song song giữa 12 và 16) và chứa các mục fallback ma như `"default_core"`, `"default_access"`.
   * **Định hướng Chuẩn hóa SSOT**:
     * **Mô hình Tối ưu nhất**: Gộp toàn bộ thuộc tính (`capacity`, `delay`, `max_queue_size`, `role`) trực tiếp vào từng đối tượng trong mảng `links`. Khi đó khối `link_profiles` trở nên dư thừa và có thể loại bỏ hoàn toàn.
     * **Mô hình Tương thích Ngược (Nếu vẫn giữ `link_profiles`)**: Tuân thủ thứ tự ưu tiên phân giải nghiêm ngặt:
       1. `link_profiles["{u}:{u_port}-{v}:{v_port}"]` (Ưu tiên cao nhất: Dành riêng cho liên kết song song cấp độ cổng).
       2. `link_profiles["{min(u,v)}-{max(u,v)}"]` (Hồ sơ cặp switch đối xứng).
       3. Thuộc tính trực tiếp `capacity` và `delay` trong `links[i]`.
     * **Tuyệt đối cấm các key fallback**: Cấm hoàn toàn `"default_access"`, `"default_core"`, `"default"` trong `link_profiles`. Mọi liên kết không có profile phải bị Gatekeeper từ chối (Fail-Fast).

---

### 2.5. Khối Phân Vùng Mạng (`zones`)

Khối `zones` định nghĩa ranh giới địa lý/chức năng mạng, cung cấp dữ liệu cho Frontend vẽ khung phân vùng, tô màu nền và nhóm thiết bị.

* **Bắt buộc phải có khối `"zones"` ở cấp cao nhất của file JSON**.
* Mỗi Zone bắt buộc phải có đầy đủ các trường sau:

```json
"zones": {
  "DMZ": {
    "display_name": "DMZ / Internet Edge",
    "order": 1,
    "color_theme": "blue",
    "color_hex": "#06b6d4",
    "description": "Vùng biên tiếp nhận lưu lượng từ người dùng Internet và Firewall"
  }
}
```

| Tên trường | Kiểu | Bắt buộc | Mục đích & Ràng buộc |
| :--- | :--- | :---: | :--- |
| `display_name` | `string` | **BẮT BUỘC** | Tên đầy đủ hiển thị trên tiêu đề vùng (ví dụ: `"Enterprise Data Center"`). |
| `order` | `integer`| **BẮT BUỘC** | Thứ tự sắp xếp các vùng từ trái sang phải hoặc từ trên xuống dưới trên canvas UI ($\ge 1$). |
| `color_theme` | `string` | **BẮT BUỘC** | Tên theme màu Tailwind CSS (`"blue"`, `"emerald"`, `"purple"`, `"amber"`, `"cyan"`, `"indigo"`, `"gray"`). |
| `color_hex` | `string` | **BẮT BUỘC** | Mã màu Hex chuẩn 7 ký tự (`^#[0-9a-fA-F]{6}$`) để Frontend vẽ nền vùng và viền badge. |
| `description` | `string` | **BẮT BUỘC** | Chú thích thuyết minh vai trò của phân vùng mạng. |

---

### 2.6. Khối Ngưỡng Điều Phối AI (`policy_thresholds`)

Cung cấp các thông số ngưỡng kích hoạt chuyển tuyến tự động cho AI Policy Engine.

```json
"policy_thresholds": {
  "congestion_ratio": 0.85,
  "restore_ratio": 0.60
}
```

* **Ràng buộc toán học nghiêm ngặt**:
  $$0.0 < \text{restore\_ratio} < \text{congestion\_ratio} \le 1.0$$
* Cấm hoàn toàn việc đặt `congestion_ratio <= restore_ratio` (sẽ gây vòng lặp chuyển tuyến vô tận - Infinite Steering Loop).

---

## 3. Ràng Buộc Toàn Vẹn Đồ Thị Mạng (Graph Topological Invariants)

Một file `topology_metadata.json` hợp lệ bắt buộc phải thỏa mãn **14 định luật đồ thị và bảo mật giao thức**:

1. **Ràng buộc Tham chiếu Hợp lệ (Referential Integrity)**:
   * Mọi `src` và `dst` trong `links` **BẮT BUỘC PHẢI TỒN TẠI** trong từ điển `devices`. Cấm link trỏ tới node ma.
2. **Ràng buộc Độc quyền Cổng Switch (Port Exclusivity Rule - KHẮC PHỤC XUNG ĐỘT CỔNG)**:
   * Trong thế giới vật lý, **MỘT CỔNG RJ45/SFP TRÊN SWITCH CHỈ CẮM ĐƯỢC DUY NHẤT 1 ĐẦU CÁP**.
   * Cặp khóa `(switch_id, port_number)` phải là **DUY NHẤT** trên toàn bộ mảng `links`.
   * *Nghiêm cấm tuyệt đối:* Cùng một switch `s1` cổng `1` lại xuất hiện ở 2 dòng link khác nhau!
3. **Ràng buộc Độc quyền Card Mạng Host (Host NIC Port Exclusivity)**:
   * Một Host đầu cuối chỉ có số lượng card mạng giới hạn (`port: 1` cho `eth0`, `port: 2` cho `eth1`).
   * Cặp khóa `(host_id, port_number)` phải là **DUY NHẤT**. Tuyệt đối cấm cắm 2 liên kết vật lý vào cùng 1 cổng của Host.
4. **Ràng buộc Cấm Khai Báo Trùng Lặp Hai Chiều (No Duplicated Reversed Links)**:
   * Mininet `self.addLink(u, v)` tự động tạo sợi cáp mạng **Song công Toàn phần (Full-Duplex)** phục vụ lưu lượng cả hai chiều.
   * Do đó, **MỖI SỢI CÁP VẬT LÝ CHỈ ĐƯỢC KHAI BÁO DUY NHẤT 1 LẦN TRONG `links`**.
   * *Nghiêm cấm:* Khai báo cả `{"src": "s1", "dst": "s2"}` và `{"src": "s2", "dst": "s1"}` cho cùng 1 cặp cổng, vì Mininet sẽ cắm thành 2 sợi cáp riêng biệt gây tạo vòng lặp mạng (Switching Loop / Broadcast Storm)!
5. **Ràng buộc Cấm Vòng Lặp Tự Thân (No Self-Loop)**:
   * `src` và `dst` của một liên kết không được trùng nhau (`src != dst`).
6. **Ràng buộc Tính Liên Thông Đồ Thị (Graph Connectivity & Partition Guard)**:
   * Không được phép có bất kỳ node nào bị cô lập hoàn toàn (bậc của đỉnh $\ge 1$).
   * Mọi Host bắt buộc phải được kết nối tới ít nhất 1 Switch.
7. **Ràng buộc Đồng bộ Cổng Host (Host Attached Port Consistency)**:
   * Nếu Host `h1` khai báo `"attached_switch": "s1", "attached_port": 2`, thì trong mảng `links` **BẮT BUỘC PHẢI CÓ DÒNG LINK TƯƠNG ỨNG**:
     `{"src": "s1", "src_port": 2, "dst": "h1", "dst_port": 1}` (hoặc ngược lại). Nếu có mâu thuẫn giữa 2 trường, Gatekeeper lập tức báo lỗi.
8. **Ràng buộc Bắt Buộc Chuỗi Cho ID Node (Strict String Datatype for Node IDs)**:
   * Trong JSON, key của từ điển `devices` luôn là chuỗi (`"1"`, `"2"`).
   * Trong mảng `links`, các trường `src` và `dst` **BẮT BUỘC PHẢI LÀ CHUỖI (`string`)**, ví dụ: `{"src": "1", "dst": "2"}`.
   * **Nghiêm cấm kiểu số nguyên**: Khai báo `{"src": 1, "dst": 2}` là bất hợp lệ vì Python `devices.get(1)` sẽ trả về `None` (`"1" != 1`), dẫn tới crash toàn bộ trình nạp mạng.
9. **Ràng buộc Bảo Lưu Cổng Giao Thức OpenFlow (OpenFlow Reserved Port Violation Guard)**:
   * Trong OpenFlow 1.3, cổng vật lý của switch chỉ được nằm trong dải: $1 \le \text{port} \le 65279$ (`0x0001` - `0xfeff`).
   * Các cổng từ $65280$ (`0xff00`) trở lên là các cổng đặc biệt được OpenFlow bảo lưu (`OFPP_MAX` = 65280, `OFPP_CONTROLLER` = 65533, `OFPP_LOCAL` = 65534 / `0xfffffffe`).
   * **Quy tắc**: Cấm tuyệt đối cấu hình `src_port` hoặc `dst_port` là số âm, số 0 hoặc $\ge 65280$.
10. **Ràng buộc Địa Chỉ MAC Unicast (Unicast MAC Address Mandate)**:
    * Địa chỉ MAC của Host phải là Unicast: Octet đầu tiên phải là số chẵn (bit LSB = 0).
    * Nghiêm cấm địa chỉ Broadcast (`ff:ff:ff:ff:ff:ff`) hoặc Multicast (`01:00:5e:...`) vì sẽ làm phá hủy bảng MAC Learning Table của Ryu Controller.
11. **Ràng buộc Bắt Buộc Subnet Mask Trong Input (Strict CIDR Mandate - ZERO SILENT FALLBACK)**:
    * **TUYỆT ĐỐI CẤM IP TRẦN KHÔNG CÓ MẶT NẠ MẠNG** (như `"10.0.1.10"`).
    * Trình nạp **TUYỆT ĐỐI KHÔNG ĐƯỢC PHÉP TỰ ĐỘNG THÊM MẶT NẠ NGẦM ĐỊNH `/8`**: Việc tự gán `/8` sẽ biến toàn bộ dải mạng `10.x.x.x` thành một mạng LAN phẳng (L2 Broadcast Domain), làm tê liệt và vô hiệu hóa định tuyến L3 của Gateway/SDN Controller.
    * **Ràng buộc bắt buộc**: Trường `ip` của Host bắt buộc phải chứa ký tự `/` kèm độ dài tiền tố hợp lệ ngay trong file JSON: `"10.0.1.10/24"`, `"10.0.5.10/24"`. Thiếu `/` $\rightarrow$ Gatekeeper ném lỗi `ValidationError` ngay lập tức!
12. **Ràng buộc Đồng Bộ Băng Thông Host - Cáp (Host NIC vs Link Bandwidth Consistency)**:
    * Sợi cáp nối trực tiếp giữa Host và Access Switch phải có `capacity` tương thích với `bandwidth` của card mạng Host (`link.capacity >= host.bandwidth`). Không được phép cắm card mạng 10G vào sợi cáp cấu hình 10M mà không có cảnh báo.
13. **Ràng buộc Chuẩn Hóa Tên Node Mininet (Node Naming & Prefix Convention)**:
    * Mininet và Linux cấm tên switch là số nguyên thuần túy trong OVS CLI.
    * **Quy ước**:
      * Nếu ID thiết bị trong `devices` là chuỗi số (`"1"`, `"2"`, `"10"`) $\rightarrow$ Tên switch trong Mininet tự động thêm tiền tố: `f"s{id}"` (`s1`, `s2`, `s10`).
      * Nếu ID thiết bị đã có chữ cái (`"leaf1"`, `"spineA"`, `"wan_1"`) $\rightarrow$ Giữ nguyên tên gốc, không thêm tiền tố `s` tránh lỗi tên dị dạng (`sleaf1`).
14. **Ràng buộc Độ Dài Tên Card Mạng Linux (`IFNAMSIZ <= 15` ký tự — Chống lỗi Mininet `"name" not a valid ifname`)**:
    * Nhân Linux giới hạn tên mỗi card mạng (`ifname` trong `ip link`) tối đa **15 ký tự** (`IFNAMSIZ = 16` byte tính cả byte `\0` kết thúc chuỗi).
    * Khi tạo liên kết, Mininet đặt tên card mạng ở hai đầu dây theo dạng `<node_name>-eth<port>` (ví dụ `s1-eth3`, `lg_cloud-eth1`). Nếu vượt quá 15 ký tự (vd `lg_cloud_gw-eth1` dài 16 ký tự), Linux từ chối tạo giao diện mạng và làm Mininet dừng ngay lập tức.
    * **Quy ước bắt buộc**: Tổng độ dài `len(f"{mininet_node_name}-eth{port}") <= 15` cho mọi liên kết trong `links` (nên đặt ID/name thiết bị `<= 9` ký tự).

> **Lệnh kiểm tra nhanh toàn bộ 14 định luật ở terminal (chạy trước khi bật Mininet/Backend):**
> ```bash
> make validate-topo TOPOLOGY_METADATA_PATH=backend_ai/config/<ten_file>.json
> ```

---

## 4. Xử Lý Thiết Bị Lai & Phân Định Rạch Ròi Trường `ip` (Lỗ hổng 3)

Trong mạng nâng cao, một thiết bị có thể là **Switch OpenFlow đóng vai trò Gateway L3 hoặc Middlebox** (Firewall, Load Balancer) và có IP quản trị:

* **QUY TẮC BẤT DI BẤT DỊCH**:
  1. Thiết bị nào có thuộc tính **`dpid`** $\rightarrow$ **100% ĐƯỢC XỬ LÝ LÀ SWITCH OPENFLOW** trong Mininet và Controller.
  2. **TUYỆT ĐỐI CẤM SỬ DỤNG TRƯỜNG TÊN `ip` TRÊN SWITCH**:
     * Nếu Switch có IP quản trị hoặc IP làm Gateway cho VLAN, trường đó **BẮT BUỘC PHẢI ĐẶT TÊN LÀ `gateway_ip` HOẶC `mgmt_ip`**.
     * Trường có tên là **`ip` ĐƯỢC BẢO LƯU ĐỘC QUYỀN CHO ENDPOINT HOSTS**.
* **Lý do**: Nếu đặt `"ip": "10.0.1.1"` trên Switch, trình nạp hoặc các hàm kiểm tra duck-typing sẽ dễ bị nhầm lẫn giữa Switch và Host, dẫn tới việc Mininet khởi tạo sai kiểu đối tượng.

---

## 5. Chuẩn Hóa Đơn Vị Đo Lường (Unit Normalization - Lỗ hổng 4)

Để triệt tiêu tình trạng lúc ghi `"100M"`, lúc ghi số `20`, lúc ghi `"10ms"`, tài liệu quy ước định dạng chuẩn như sau:

### 5.1. Băng thông (`bandwidth`, `capacity`)
* **Định dạng chuỗi hợp lệ (Regex)**: `^[0-9]+(\.[0-9]+)?(M|G|Mbps|Gbps)?$`
* **Quy ước quy đổi**:
  * Đơn vị cơ sở để tính toán và truyền vào Mininet `bw` là **Mbps** (kiểu số thực `float`).
  * `"10M"` hoặc `"10Mbps"` hoặc số `10` $\rightarrow$ `10.0`
  * `"100M"` hoặc `"100Mbps"` hoặc số `100` $\rightarrow$ `100.0`
  * `"1G"` hoặc `"1Gbps"` hoặc `"1000M"` $\rightarrow$ `1000.0`
  * `"10G"` hoặc `"10Gbps"` $\rightarrow$ `10000.0`

### 5.2. Độ trễ (`delay`)
* **Định dạng chuỗi hợp lệ (Regex)**: `^[0-9]+(\.[0-9]+)?(ms|s)?$`
* **Quy ước quy đổi**:
  * Đơn vị cơ sở để nạp vào Mininet `delay` là **chuỗi kèm đơn vị `ms`**.
  * `"1ms"` hoặc số `1` $\rightarrow$ `'1ms'`
  * `"20ms"` hoặc số `20` $\rightarrow$ `'20ms'`
  * `"0.5s"` $\rightarrow$ `'500ms'`

---

## 6. Mẫu Cấu Hình Chuẩn Hoàn Hảo (The Gold Standard Template)

Dưới đây là đoạn trích mẫu chuẩn 100% tuân thủ toàn bộ các quy ước trên:

```json
{
  "version": "1.0.0",
  "description": "Enterprise Network Topology Metadata Specification for PBL4 SDN Orchestrator",
  "policy_thresholds": {
    "congestion_ratio": 0.85,
    "restore_ratio": 0.60
  },
  "zones": {
    "DMZ": {
      "display_name": "DMZ / Internet Edge",
      "order": 1,
      "color_theme": "blue",
      "color_hex": "#06b6d4",
      "description": "Vùng biên tiếp nhận lưu lượng từ người dùng Internet và Firewall"
    }
  },
  "devices": {
    "1": {
      "dpid": "0000000000000001",
      "label": "ISP / Internet GW",
      "sublabel": "Edge S1",
      "type": "switch",
      "zone": "DMZ",
      "tier": 1,
      "is_critical": false
    },
    "10": {
      "dpid": "000000000000000a",
      "label": "DC SDN SW2",
      "sublabel": "Internal Services",
      "type": "core",
      "zone": "DATA_CENTER",
      "tier": 2,
      "is_critical": true,
      "gateway_ip": "10.0.4.1"
    },
    "ext_usr": {
      "ip": "10.0.1.10/24",
      "mac": "00:00:00:00:01:10",
      "attached_switch": "1",
      "attached_port": 1,
      "bandwidth": "100M",
      "label": "External User",
      "sublabel": "Internet Client",
      "type": "host",
      "zone": "DMZ"
    }
  },
  "links": [
    {
      "src": "1",
      "src_port": 1,
      "dst": "ext_usr",
      "dst_port": 1,
      "capacity": "100M",
      "delay": "1ms",
      "max_queue_size": 100
    },
    {
      "src": "12",
      "src_port": 1,
      "dst": "16",
      "dst_port": 1,
      "capacity": "50M",
      "delay": "10ms",
      "max_queue_size": 100
    },
    {
      "src": "12",
      "src_port": 2,
      "dst": "16",
      "dst_port": 2,
      "capacity": "10M",
      "delay": "30ms",
      "max_queue_size": 100
    }
  ],
  "link_profiles": {
    "12:1-16:1": {
      "bandwidth": "50M",
      "delay": "10ms",
      "role": "PRIMARY_HIGH_SPEED"
    },
    "12:2-16:2": {
      "bandwidth": "10M",
      "delay": "30ms",
      "role": "SECONDARY_BACKUP"
    }
  }
}
```
