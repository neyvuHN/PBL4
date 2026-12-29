# Hướng dẫn & Ý nghĩa Demo Truyền Dữ Liệu Thật giữa 3 Máy (Huyền – Như – Trinh)

> *(Tài liệu này dành riêng cho phần **demo mở rộng trên nhiều laptop qua Wi-Fi/Hotspot** bằng `socat` + `nsenter`. Nếu giảng viên hoặc người đánh giá chỉ kiểm thử toàn bộ chức năng trên **1 máy ảo Ubuntu duy nhất**, có thể thực hiện trực tiếp theo hướng dẫn ở [`README.md`](../README.md) mà không cần cấu hình thêm `ens33` Bridged.)*

Tài liệu này tổng hợp **mục tiêu thuyết minh trước hội đồng** (4 điểm chứng minh cốt lõi) và **quy trình tổng quát theo IP động**, giúp cả nhóm cắm vào **bất kỳ Wi-Fi nào** (ở nhà, lên trường, hay phát Hotspot điện thoại) cũng nối thông được trong 1–2 phút.

---

## 1. Phần demo giữa 3 máy thật chứng minh được điều gì?

### 1.1. Chứng minh truyền dữ liệu người dùng thật, không phải "diễn" dữ liệu ảo
- Thay vì chỉ chạy script sinh gói tin giả lập (`iperf3`), dữ liệu ứng dụng thật (HTTP tải file `500MB` / phát video từ máy **Như** sang trình duyệt máy **Trinh**) **chạy xuyên qua các switch Open vSwitch và đường WAN của đồ án**.
- Tải xong bên máy Trinh file vẫn nguyên vẹn, mở xem bình thường → chứng minh mạng SDN chuyển tiếp gói tin thật chính xác.

### 1.2. Giám sát & đo lường theo thời gian thực khớp giữa trình duyệt và Dashboard
- Tốc độ tải file hiển thị trên trình duyệt Chrome/Edge của **Trinh** (ví dụ `~5–6 MB/s ≈ 40–50 Mbps` khi đi `WAN2`) khớp trực tiếp với lưu lượng đo được trên các link, bảng `Top Flows` và biểu đồ `Actual Bandwidth` trên Dashboard của **Huyền**.

### 1.3. Bảo toàn kết nối ứng dụng thật khi đứt cáp hoặc chuyển tuyến (*Session Continuity*)
- Khi **Huyền** bấm **ngắt link `s12 <-> s16`** ngay lúc **Trinh** đang tải dở file từ **Như**:
  - Trên Dashboard thấy luồng chuyển từ `WAN2` sang `WAN1`.
  - Trên màn hình **Trinh**, thanh tải file **không bị đứt / không lỗi `Network Error`**, chỉ giảm tốc độ tương ứng xuống `~2.4 MB/s` (`20 Mbps` của `WAN1`) rồi chạy tiếp đến khi tải xong (và khi nối lại link, tốc độ lại tăng lên).
- Đây là minh chứng trực quan nhất cho giá trị **Failover & Steering không gián đoạn dịch vụ**.

### 1.4. Kiểm chứng giới hạn băng thông (*QoS / tc Shaping*) có tác dụng thật
- Cho thấy rõ ràng chính sách băng thông trong đồ án (`50M` trên `WAN2`, `20M` trên `WAN1`) thực sự chi phối tốc độ truyền của thiết bị thật ở bên ngoài, không phải con số chỉ vẽ trên giao diện.

> **Gợi ý trả lời hội đồng khi hỏi về kiến trúc nối 3 máy:**
> *"Do điều kiện demo không mang switch OpenFlow rời nên nhóm dùng cầu nối socket đưa lưu lượng HTTP thật từ máy Client vào switch biên Chi nhánh A (`s11`) và đẩy ra từ switch biên Data Center (`s9`) tới máy Server; toàn bộ quá trình chuyển mạch, định tuyến đa đường `WAN1/WAN2` và giám sát OpenFlow ở lõi mạng đều xử lý trên gói tin thật của người dùng."*

---

## 2. Vai trò máy Huyền (VMware) & Nguyên lý kết nối máy thật ↔ máy ảo

### 2.1. Vai trò của máy Huyền (VMware Ubuntu)
Máy ảo Ubuntu của Huyền đóng vai **toàn bộ "lõi mạng SDN + Bộ não AI + Trạm trung chuyển"** nằm giữa 2 máy thật (**Trinh** và **Như**):
- **Giả lập hạ tầng mạng (`make topo`):** Chứa 17 switch Open vSwitch, 3 tuyến `WAN1 (20M)`, `WAN2 (50M)`, `WAN3 (10M)` và 2 host biên `h_a1` (Chi nhánh A), `h_web1` (Data Center).
- **Điều khiển & Giám sát (`make ryu` + `make backend` + `make frontend`):** Đo lưu lượng từng `0.5s`, chạy mô hình AI dự đoán, bẻ tuyến khi nghẽn/đứt cáp, mở rộng băng thông (`SCALE_UP`/`SCALE_DOWN`) và vẽ lên Dashboard.
- **Bắc cầu dữ liệu (`socat`):** Hứng dữ liệu thật từ máy **Trinh**, ép đi xuyên qua các switch/WAN bên trong máy ảo rồi đẩy ra máy **Như** (và ngược lại).

### 2.2. Vì sao máy thật (Trinh, Như) kết nối được vào bên trong máy ảo (Huyền)?
Quá trình nối thông dựa trên **2 lớp cầu nối**:

#### Lớp 1: Máy thật ↔ Máy ảo qua Wi-Fi (nhờ **VMware Bridged**)
- Ở chế độ mặc định **NAT** (`192.168.36.128`), máy ảo nằm sau lớp mạng riêng của laptop Huyền nên máy Trinh và Như ở ngoài Wi-Fi **không nhìn thấy**.
- Khi gắn card **`ens33` ở chế độ `Bridged`**, VMware nối thẳng card mạng ảo ra card Wi-Fi vật lý. Router Wi-Fi (hoặc Hotspot) **coi máy ảo Ubuntu như một laptop thứ 4 độc lập** và cấp cho nó 1 IP cùng dải (`<IP_VM_HUYEN>`, vd `192.168.1.14`) ngang hàng với máy Như (`192.168.1.7`) và máy Trinh (`192.168.1.11`).
- Nhờ đó, **Trinh gọi `http://<IP_VM_HUYEN>:9001`** và **Ubuntu gọi `http://<IP_NHU>:9000`** được trực tiếp qua Wi-Fi.

#### Lớp 2: Máy ảo Ubuntu ↔ Bên trong mạng Mininet/OVS (nhờ **UNIX Socket + `nsenter`**)
- Các host Mininet (`h_a1 = 10.0.5.10`, `h_web1 = 10.0.4.11`) bị tách riêng trong **Linux Network Namespace**, nên bình thường không thấy mạng Wi-Fi bên ngoài (`ens33`).
- Nhưng toàn bộ hệ thống vẫn **dùng chung thư mục `/tmp`**, nên **`socat` + `nsenter`** dùng 2 file socket trung gian trong `/tmp` để xuyên qua ranh giới namespace đó:
  1. `socat` bên ngoài Ubuntu hứng kết nối từ **Trinh (`<IP_VM_HUYEN>:9001`)** → đẩy byte vào file `/tmp/pbl4_in.sock`.
  2. `nsenter` đưa `socat` vào trong namespace **`h_a1`** đọc socket đó, rồi gửi gói TCP thật (`10.0.5.10 -> 10.0.4.11:9002`) **chạy xuyên qua các switch OVS (`s11 → s12 → WAN2/WAN1 → s7 → s9`)**.
  3. `nsenter` trong namespace **`h_web1`** nhận ở cổng `9002` → đẩy ra file `/tmp/pbl4_out.sock`.
  4. `socat` bên ngoài đọc socket đó và chuyển tiếp qua Wi-Fi `ens33` sang **máy Như (`<IP_NHU>:9000`)**.
- Dữ liệu file/video trả về từ **Như → Trinh** chạy ngược lại **đúng đường OVS đó**, nên mọi cơ chế đo băng thông, ngắt link, bẻ tuyến của đồ án đều tác động trực tiếp lên luồng dữ liệu giữa 2 máy thật.

---

## 3. Khi đổi địa điểm (từ nhà lên trường) — Cái gì đổi, cái gì giữ nguyên?

| Thành phần | Khi lên trường / đổi Wi-Fi |
| :--- | :--- |
| Code đồ án, lệnh `make ryu/topo/backend/frontend`, IP bên trong Mininet (`10.0.5.10`, `10.0.4.11`), Firewall port `9000` máy Như, thư mục `C:\demo_dc` | **Giữ nguyên 100%, không cần chỉnh gì** |
| **`<IP_NHU>`** (IP Wi-Fi máy Như) | **Thay đổi** theo Wi-Fi mới (vd ở nhà `192.168.1.7`, qua Hotspot thành `172.20.10.x` hoặc `192.168.43.x`) |
| **`<IP_VM_HUYEN>`** (IP card `ens33` Bridged trên Ubuntu của Huyền) | **Thay đổi** cùng dải với `<IP_NHU>` — cần chạy `dhclient` để xin IP mới |

### Lưu ý cực quan trọng về Wi-Fi trường hôm bảo vệ
- **Wi-Fi trường rất hay bật `Client Isolation` hoặc tường lửa nội bộ**, khiến máy Huyền/Trinh/Như cùng vào Wi-Fi trường nhưng **không gọi được port `9000` / `9001` của nhau** (chạy `curl` sẽ bị timeout) hoặc không cấp IP thứ 2 cho card `Bridged` VMware.
- **Cách xử lý chắc ăn nhất khi bảo vệ:** Dùng **1 điện thoại phát Wi-Fi Hotspot** (hoặc mang 1 cục phát Wi-Fi riêng), cho cả 3 máy **Huyền, Như, Trinh** cùng bắt vào Hotspot đó.
  *(Truyền file/video giữa 3 máy đi hoàn toàn nội bộ qua sóng Wi-Fi Hotspot, **không tốn dung lượng 4G/5G**.)*

---

## 4. Sơ đồ đường đi dữ liệu (dùng biến IP tổng quát)

```text
Trinh (Trình duyệt mở: http://<IP_VM_HUYEN>:9001)
   │  (Wi-Fi / Hotspot chung)
   ▼
Huyền (VMware Ubuntu ens33 <IP_VM_HUYEN>:9001) ──► /tmp/pbl4_in.sock
   ▼
h_a1 (10.0.5.10) ─► s11 ─► s12 ─► WAN2 (50M) / WAN1 (20M) ─► s7 ─► s9 ─► h_web1 (10.0.4.11:9002)
   │                                                                               │
   └────────────────── Gói tin thật chạy qua OVS & hiển thị lên Dashboard ─────────┘
                                                                                   │
                                                         /tmp/pbl4_out.sock ◄──────┘
                                                                  │
                                                                  ▼
                                             Như (HTTP Server <IP_NHU>:9000 — C:\demo_dc)
```

---

## 5. Quy trình thao tác chuẩn tại bất kỳ địa điểm nào

### Bước 1 — Máy **Như** (Lấy `<IP_NHU>` & Bật Server `C:\demo_dc`)
1. *(Chỉ làm 1 lần trên máy Như, không cần làm lại nếu đã mở trước đó)* Mở PowerShell **Run as Administrator**:
   ```powershell
   netsh advfirewall firewall add rule name="PBL4_Demo_9000" dir=in action=allow protocol=TCP localport=9000
   ```
2. **Xem `<IP_NHU>` hiện tại của mạng đang bắt:**
   Gõ `ipconfig` trong CMD/PowerShell → cuộn tìm đúng tiêu đề **`Wireless LAN adapter Wi-Fi:`** → đọc dòng **`IPv4 Address`** (ví dụ `192.168.1.7`, hoặc `172.20.10.4` nếu bắt Hotspot) → gửi số này cho Huyền.
   *(Tránh đọc nhầm IP ở mục `VMware Network Adapter`, `vEthernet` hay `Local Area Connection*`.)*
3. **Bật Server trong `C:\demo_dc`** *(đảm bảo đã có `trekkingg.mp4`, `test_500MB.bin`, và tùy chọn `index.html`)*:
   - **Nếu máy có Node.js** *(khuyên dùng: tua video mượt)*:
     ```powershell
     cd C:\demo_dc
     npx http-server -p 9000 --cors
     ```
   - **Hoặc dùng Python** *(nếu chưa cài Node.js)*:
     ```powershell
     cd C:\demo_dc
     python -m http.server 9000 --bind 0.0.0.0
     ```

*(Mẫu `C:\demo_dc\index.html` tạo 1 lần có sẵn 2 lựa chọn Xem Video hoặc Tải File:)*
```html
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>PBL4 Data Center Stream</title></head>
<body style="font-family:sans-serif; background:#0f172a; color:#f8fafc; text-align:center; padding:24px;">
  <h2>PBL4 Data Center Media &amp; File Server (h_web1 → h_a1)</h2>
  <p style="color:#94a3b8;">Chọn xem/tua Video hoặc tải file nặng qua mạng SDN</p>
  <div style="margin:16px 0;">
    <video id="vid" src="/trekkingg.mp4" controls style="width:82%; max-width:900px; border-radius:12px; background:#000;"></video>
  </div>
  <div style="display:flex; justify-content:center; gap:16px; margin-top:16px;">
    <button onclick="document.getElementById('vid').play()" style="padding:10px 20px; border-radius:8px; border:0; background:#2563eb; color:#fff; cursor:pointer; font-weight:600;">
      ▶ Phát / Tua Video
    </button>
    <a href="/test_500MB.bin" download style="padding:10px 20px; border-radius:8px; background:#059669; color:#fff; text-decoration:none; font-weight:600;">
      ⬇ Tải File test_500MB.bin
    </a>
  </div>
</body>
</html>
```

---

### Bước 2 — Máy **Huyền** (Làm mới IP Bridged, kiểm tra thông & bật cầu nối)

1. **Xin lại IP mới cho card Bridged (`ens33`) khi vừa đổi Wi-Fi:**
   > ⚠️ **Lưu ý cực quan trọng:** **KHÔNG chạy `dhclient` trên `ens34`** (`ens34` là card NAT `VMnet8` dùng để VS Code SSH vào máy ảo; đổi IP `ens34` sẽ làm VS Code mất SSH `Connection timed out`). Chỉ thao tác trên `ens33` và nhớ bật `up` lại trước khi xin IP:
   ```bash
   sudo dhclient -r ens33
   sudo ip link set ens33 up
   sudo dhclient -v ens33
   ip -br addr show ens33 ens34
   ```
   - Nhìn dòng **`ens33 UP`**, lấy IPv4 đầu tiên → đây là **`<IP_VM_HUYEN>`** (cùng dải với `<IP_NHU>`, ví dụ cùng `192.168.1.x` hoặc `172.20.10.x`).
   - **Nếu lỡ chạy `dhclient` vào `ens34` làm VS Code mất SSH:** vào màn hình console VMware gõ `ip -br addr show ens34` (hoặc `hostname -I`) để xem IP NAT mới (vd `192.168.172.129`), mở file `C:\Users\HP\.ssh\config` trên Windows sửa lại dòng `HostName` theo IP mới đó rồi bấm **Retry** trong VS Code.
   - **Nếu `sudo dhclient -v ens33` bị treo ở `DHCPDISCOVER` không nhận được IP:**
     1. **Kiểm tra dây mạng ảo `ens33`:** nhìn góc dưới bên phải cửa sổ VMware Workstation — nếu icon **Network Adapter đầu tiên** bị xám (không có chấm xanh) thì chuột phải → **Connect** (hoặc vào **VM → Settings → Network Adapter** đầu tiên → tick **Connected** và chọn **Bridged**).
     2. **Trỏ `VMnet0` đúng card Wi-Fi vật lý (tránh bị `Automatic` bridge nhầm sang card ảo):**
        - Trên VMware vào **Edit → Virtual Network Editor**.
        - Bấm nút **Change Settings** (biểu tượng cái khiên Admin ở góc dưới phải) → chọn **Yes** *(nếu không bấm nút này thì `VMnet0` sẽ bị ẩn, chỉ thấy `VMnet1`, `VMnet2`, `VMnet8`)*.
        - Chọn **`VMnet0` (`Type: Bridged`)** → ở mục **Bridged to:** chọn đúng card Wi-Fi thật (ví dụ **`MediaTek MT7921 Wi-Fi 6 802.11ax PCIe Adapter`**; **tránh** chọn các card ảo như `Microsoft Wi-Fi Direct Virtual Adapter` / `#2`) → bấm **Apply → OK**.
        - Quay lại terminal Ubuntu nhấn `Ctrl + C` (nếu `dhclient` đang treo) rồi chạy lại `sudo ip link set ens33 up && sudo dhclient -v ens33` cho đến khi thấy dòng `bound to ...`.
     3. *(Phương án dự phòng khẩn cấp nếu Wi-Fi trường chặn MAC Bridged)*: vẫn giữ cầu nối đi ra qua `ens34` (NAT), còn chiều nhóm bạn gọi vào cổng `9001` thì mở **PowerShell (Run as Administrator)** trên Windows chạy:
        ```powershell
        netsh interface portproxy add v4tov4 listenport=9001 listenaddress=0.0.0.0 connectport=9001 connectaddress=<IP_ENS34_HIEN_TAI>
        ```
        và cho nhóm bạn kết nối vào **IP Wi-Fi của máy Windows** (`:9001`). *(Sau khi demo xong nhớ gỡ bằng `netsh interface portproxy delete v4tov4 listenport=9001 listenaddress=0.0.0.0`.)*

2. **Test nối sang máy Như bằng `<IP_NHU>` mới:**
   ```bash
   curl -I http://<IP_NHU>:9000
   ```
   - Phải hiện **`HTTP/1.1 200 OK`** (hoặc `HTTP/1.0 200 OK`).
   - Nếu chạy bị đứng lâu rồi timeout dù đã đúng IP & đúng mạng → khả năng cao Wi-Fi trường đang chặn giao tiếp giữa các máy, **chuyển cả 3 máy sang bắt Hotspot điện thoại** rồi làm lại từ Bước 1.

3. **Khởi động hệ thống PBL4 (nếu chưa bật):**
   `make clean-mn` (nếu cần dọn bridge cũ) → bật 4 terminal: `make ryu`, `make topo`, `make backend`, `make frontend`.

4. **Làm ấm ARP (cho đủ cả 4 cổng client) & mở server tải cạnh tranh trong `mininet>`:**
   ```text
   mininet> h_a1 ping -c 1 10.0.4.11
   mininet> h_a2 ping -c 1 10.0.4.11
   mininet> h_b1 ping -c 1 10.0.4.11
   mininet> ext_usr ping -c 1 10.0.4.11
   mininet> h_erp iperf3 -s -p 5201 &
   ```

5. **Bật cầu nối đa Client `socat` tại Terminal 5 (`9001: h_a1`, `9003: ext_usr`, `9004: h_b1`, `9005: h_a2`) — CHỈ SỬA ĐÚNG DÒNG `IP_NHU="..."`:**
   ```bash
   sudo -v
   IP_NHU="<DIEN_IP_NHU_VAO_DAY>"   # <-- vd: 192.168.1.7

   # 1. Dọn sạch cầu nối cũ (nếu đang chạy) để tránh trùng cổng 9001/9002
   sudo pkill -f "socat.*900[1-5]|socat.*pbl4_" 2>/dev/null || true

   # 2. Mở ĐẦU RA từ h_web1 (10.0.4.11:9002) -> máy Như (:9000)
   PID_W=$(pgrep -f "mininet:h_web1$" | head -n 1)
   sudo rm -f /tmp/pbl4_out.sock
   sudo nsenter -t "$PID_W" -n socat TCP-LISTEN:9002,fork,reuseaddr UNIX-CONNECT:/tmp/pbl4_out.sock &
   socat UNIX-LISTEN:/tmp/pbl4_out.sock,fork,mode=666 TCP:${IP_NHU}:9000 &

   # 3. Mở 4 CỔNG NHẬN CLIENT (h_a1, ext_usr, h_b1, h_a2) -> h_web1 (10.0.4.11:9002)
   for pair in "9001:h_a1" "9003:ext_usr" "9004:h_b1" "9005:h_a2"; do
     PORT="${pair%%:*}"
     HOST="${pair##*:}"
     HPID=$(pgrep -f "mininet:${HOST}$" | head -n 1)
     SOCK="/tmp/pbl4_${HOST}.sock"
     sudo rm -f "$SOCK"
     socat "TCP-LISTEN:${PORT},fork,reuseaddr" "UNIX-CONNECT:${SOCK}" &
     sudo nsenter -t "$HPID" -n socat "UNIX-LISTEN:${SOCK},fork,mode=666" TCP:10.0.4.11:9002 &
   done
   ```
   Kiểm tra lại cầu nối bằng `<IP_VM_HUYEN>` (vd `9001`, `9003`, `9004`, `9005`):
   ```bash
   curl -I http://<IP_VM_HUYEN>:9001
   ```
   → Thấy `200 OK` là cầu nối sẵn sàng! Huyền mở Dashboard **`http://localhost:3000`** và đọc các cổng tương ứng của `<IP_VM_HUYEN>` cho Trinh / điện thoại.

   *(Hoặc dùng bản rút gọn 1 Client `9001: h_a1` nếu chỉ demo trên 1 máy Trinh:)*
   ```bash
   sudo -v
   IP_NHU="<DIEN_IP_NHU_VAO_DAY>"   # <-- vd: 192.168.1.11
   sudo killall -9 socat 2>/dev/null || true

   PID_W=$(pgrep -f "mininet:h_web1$" | head -n 1)
   HPID=$(pgrep -f "mininet:h_a1$" | head -n 1)
   echo "h_web1=$PID_W | h_a1=$HPID"

   sudo rm -f /tmp/pbl4_out.sock /tmp/pbl4_h_a1.sock
   sudo nsenter -t "$PID_W" -n socat TCP-LISTEN:9002,fork,reuseaddr UNIX-CONNECT:/tmp/pbl4_out.sock &
   socat UNIX-LISTEN:/tmp/pbl4_out.sock,fork,mode=666 TCP:${IP_NHU}:9000 &
   sleep 0.3
   socat TCP-LISTEN:9001,fork,reuseaddr UNIX-CONNECT:/tmp/pbl4_h_a1.sock &
   sudo nsenter -t "$HPID" -n socat UNIX-LISTEN:/tmp/pbl4_h_a1.sock,fork,mode=666 TCP:10.0.4.11:9002 &
   ```

6. **Tạo tải cạnh tranh từ Branch B khi cần (gõ tại `mininet>`):**
   - Bẻ tuyến sang `WAN1`: `h_traf_b iperf3 -c 10.0.4.22 -p 5201 -u -b 35M -t 45 &`
   - Ép `SCALE_UP` ở `AUTO_AI`: `h_traf_b iperf3 -c 10.0.4.22 -p 5201 -u -b 55M -t 45 &`
   *(Dọn cầu nối sau khi demo xong: `sudo pkill -f "socat.*900[1-5]|socat.*pbl4_"`.)*

---

### Bước 3 — Máy **Trinh** & các thiết bị khác (Mở bằng `<IP_VM_HUYEN>` mới)
1. Kết nối cùng Wi-Fi / Hotspot với Huyền và Như.
2. Mở trình duyệt vào đúng địa chỉ Huyền vừa đọc (tuyệt đối không dùng `127.0.0.1` trên máy Trinh/điện thoại và không gọi thẳng `<IP_NHU>:9000`):
   - `http://<IP_VM_HUYEN>:9001` → vào từ **`h_a1` (Employee A1)** qua `WAN2/WAN1`
   - `http://<IP_VM_HUYEN>:9003` → vào từ **`ext_usr` (External User)** qua vùng DMZ/Firewall
   - `http://<IP_VM_HUYEN>:9004` → vào từ **`h_b1` (Employee B1)** qua `WAN2/WAN1`
   - `http://<IP_VM_HUYEN>:9005` → vào từ **`h_a2` (Employee A2)** qua `WAN2/WAN1`
3. Chọn **Phát/Tua Video** hoặc **Tải File `test_500MB.bin`** trong lúc Huyền ngắt/nối cáp `s12 <-> s16` hoặc bơm tải cạnh tranh Branch B.
