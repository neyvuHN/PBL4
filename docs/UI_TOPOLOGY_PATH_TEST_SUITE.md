# Sổ tay kịch bản kiểm thử hiển thị đường truyền trên UI (2 chiều & đa vùng)

> **Trạng thái tài liệu:** Đã sắp xếp lại các test case hiện có, loại bỏ các nhóm bị chèn lặp rải rác trong file và ghi nhận các khoảng trống kiểm thử. **Chưa thể xem là bộ kiểm thử bao phủ 100%** vì chưa có mã topology Mininet, cấu hình controller và chính sách định tuyến/ACL để xác nhận mọi đường đi.

## Mục tiêu và phạm vi

Kiểm thử trực quan hệ thống hiển thị đường truyền trên **Topology Canvas** và **Traffic View** của Next.js Web NOC, gồm:

1. Kiểm thử lưu lượng nội vùng của từng vùng mạng, theo cả hai chiều.
2. Kiểm thử lưu lượng liên vùng giữa các cặp vùng, theo cả hai chiều.
3. Kiểm thử nghẽn, chuyển tuyến chọn lọc và chuyển sang tuyến WAN dự phòng.
4. Đối chiếu đường đi thực tế với đường được vẽ trên UI; xác nhận các liên kết không thuộc đường đi không bị hiển thị tải giả.

**Quy ước:** Mỗi cặp endpoint A–B phải được kiểm tra riêng hai chiều: A → B và B → A. Không gọi hai luồng khác endpoint là “chiều đi/chiều về” của cùng một cặp.

## 1. Bản đồ phân vùng mạng và danh mục thiết bị

Mạng có **17 switch** và **17 host/server**. Có **5 vùng mạng đầu cuối**; hạ tầng SDN Multipath WAN được xem là **vùng trung chuyển**, không tính là vùng đầu cuối thứ sáu.

| Vùng | Switch | Host/Server |
|---|---|---|
| DMZ / Internet Edge | `s1` (ISP), `s2` (Gateway), `s3` (Firewall), `s4`, `s5` (Load Balancer) | `ext_usr` (`10.0.1.10`), `ext_traf` (`10.0.1.20`) |
| Remote Branch A | `s11` (Access), `s12` (WAN Edge A) | `h_a1` (`10.0.5.10`), `h_a2` (`10.0.5.20`), `h_traf_a` (`10.0.5.30`) |
| Remote Branch B | `s13` (Access), `s14` (WAN Edge B) | `h_b1` (`10.0.6.10`), `h_b2` (`10.0.6.20`), `h_traf_b` (`10.0.6.30`) |
| Main Office / Core LAN | `s6` (Access), `s7` (Core 1), `s8` (Core 2) | `h_hr` (`10.0.3.10`), `h_sales` (`10.0.3.20`), `h_it` (`10.0.3.30`) |
| Enterprise Data Center | `s9` (DC SW1/Public), `s10` (DC SW2/Private) | `h_web1` (`10.0.4.11`), `h_web2` (`10.0.4.12`), `h_app` (`10.0.4.13`), `h_db` (`10.0.4.21`), `h_erp` (`10.0.4.22`), `h_fileser` (`10.0.4.23`) |
| Hạ tầng SDN Multipath WAN (trung chuyển) | `s15` (WAN1 – 20 Mbps), `s16` (WAN2 – 50 Mbps, Primary), `s17` (WAN3 – 10 Mbps, Backup) | Không có endpoint trong danh mục hiện tại |

### 1.1. Quy ước định danh và lưu ý dữ liệu

- Dùng thống nhất tên host trong Mininet theo danh mục trên: `h_traf_a`, `h_traf_b`. Không dùng xen kẽ `traf_A`, `traf_B` trừ khi mã topology thực tế khai báo đúng các alias đó.
- Trong kịch bản Main Office, endpoint thực tế là `h_it`; tên `h_admin` trong tiêu đề cũ không có trong danh mục host nên đã được chuẩn hóa thành `h_it`.
- Địa chỉ IP trong lệnh phải khớp với danh mục thiết bị. Hai lệnh Traffic Generator A/B → host trong bản cũ bị trỏ nhầm đến IP của chính Traffic Generator; bản này đã sửa đích đến.
- Đường đi qua switch, cổng và WAN trong phần kỳ vọng được kế thừa từ tài liệu đầu vào. Cần đối chiếu lại topology/controller trước khi coi đó là ground truth.

# PHẦN 1. KIỂM THỬ NỘI VÙNG (INTRA-ZONE)

**Mục tiêu UI:** Chỉ các liên kết thuộc đường đi nội vùng được hiển thị lưu lượng. Các switch thuộc vùng khác và các tuyến WAN không được sáng nếu topology thực tế không định tuyến lưu lượng qua đó.

Mỗi test case dưới đây có đủ hai chiều. Chạy từng chiều độc lập để tránh nhầm lưu lượng nền với lưu lượng đang kiểm thử.

## 1.1. Nội vùng DMZ / Internet Edge (`s1`)

### TC-INTRA-DMZ-01: `ext_usr` ↔ `ext_traf`

**Chiều A → B: `ext_usr` → `ext_traf`**

```bash
mininet> ext_traf iperf3 -s -p 5201 -D
mininet> ext_usr iperf3 -c 10.0.1.20 -p 5201 -b 10M -t 20
```

**Chiều B → A: `ext_traf` → `ext_usr`**

```bash
mininet> ext_usr iperf3 -s -p 5201 -D
mininet> ext_traf iperf3 -c 10.0.1.10 -p 5201 -b 10M -t 20
```

**Kỳ vọng UI:** Luồng lần lượt hiển thị `ext_usr → s1 → ext_traf` và `ext_traf → s1 → ext_usr`. Không sáng các switch `s2`–`s5`, WAN hoặc Data Center nếu chúng không nằm trên đường đi nội vùng thực tế.

## 1.2. Nội vùng Remote Branch A (`REMOTE_A`, Access `s11`)

### TC-INTRA-A-01: `h_a1` ↔ `h_a2`

**Chiều A → B: `h_a1` → `h_a2`**

```bash
mininet> h_a2 iperf3 -s -p 5201 -D
mininet> h_a1 iperf3 -c 10.0.5.20 -p 5201 -b 15M -t 20
```

**Chiều B → A: `h_a2` → `h_a1`**

```bash
mininet> h_a1 iperf3 -s -p 5201 -D
mininet> h_a2 iperf3 -c 10.0.5.10 -p 5201 -b 15M -t 20
```

**Kỳ vọng UI:** Chỉ đường nội vùng `h_a1 → s11 → h_a2` hoặc chiều ngược lại được sáng. `s12`, `s15`, `s16`, `s17`, `s7`–`s10` không được hiển thị lưu lượng của test này.

### TC-INTRA-A-02: `h_traf_a` ↔ `h_a2`

**Chiều A → B: `h_traf_a` → `h_a2`**

```bash
mininet> h_a2 iperf3 -s -p 5201 -D
mininet> h_traf_a iperf3 -c 10.0.5.20 -p 5201 -b 10M -t 20
```

**Chiều B → A: `h_a2` → `h_traf_a`**

```bash
mininet> h_traf_a iperf3 -s -p 5201 -D
mininet> h_a2 iperf3 -c 10.0.5.30 -p 5201 -b 10M -t 20
```

**Kỳ vọng UI:** Đường sáng lần lượt là `h_traf_a → s11 → h_a2` và `h_a2 → s11 → h_traf_a`.

### TC-INTRA-A-03: `h_traf_a` ↔ `h_a1`

**Chiều A → B: `h_traf_a` → `h_a1`**

```bash
mininet> h_a1 iperf3 -s -p 5201 -D
mininet> h_traf_a iperf3 -c 10.0.5.10 -p 5201 -b 10M -t 20
```

**Chiều B → A: `h_a1` → `h_traf_a`**

```bash
mininet> h_traf_a iperf3 -s -p 5201 -D
mininet> h_a1 iperf3 -c 10.0.5.30 -p 5201 -b 10M -t 20
```

**Kỳ vọng UI:** Đường sáng lần lượt là `h_traf_a → s11 → h_a1` và `h_a1 → s11 → h_traf_a`.

## 1.3. Nội vùng Remote Branch B (`REMOTE_B`, Access `s13`)

### TC-INTRA-B-01: `h_b1` ↔ `h_b2`

**Chiều A → B: `h_b1` → `h_b2`**

```bash
mininet> h_b2 iperf3 -s -p 5201 -D
mininet> h_b1 iperf3 -c 10.0.6.20 -p 5201 -b 12M -t 20
```

**Chiều B → A: `h_b2` → `h_b1`**

```bash
mininet> h_b1 iperf3 -s -p 5201 -D
mininet> h_b2 iperf3 -c 10.0.6.10 -p 5201 -b 12M -t 20
```

**Kỳ vọng UI:** Chỉ đường `h_b1 → s13 → h_b2` hoặc chiều ngược lại được sáng; Branch A và WAN không phát sinh lưu lượng từ test này.

### TC-INTRA-B-02: `h_traf_b` ↔ `h_b2`

**Chiều A → B: `h_traf_b` → `h_b2`**

```bash
mininet> h_b2 iperf3 -s -p 5201 -D
mininet> h_traf_b iperf3 -c 10.0.6.20 -p 5201 -b 10M -t 20
```

**Chiều B → A: `h_b2` → `h_traf_b`**

```bash
mininet> h_traf_b iperf3 -s -p 5201 -D
mininet> h_b2 iperf3 -c 10.0.6.30 -p 5201 -b 10M -t 20
```

**Kỳ vọng UI:** Đường sáng lần lượt là `h_traf_b → s13 → h_b2` và `h_b2 → s13 → h_traf_b`.

### TC-INTRA-B-03: `h_traf_b` ↔ `h_b1`

**Chiều A → B: `h_traf_b` → `h_b1`**

```bash
mininet> h_b1 iperf3 -s -p 5201 -D
mininet> h_traf_b iperf3 -c 10.0.6.10 -p 5201 -b 10M -t 20
```

**Chiều B → A: `h_b1` → `h_traf_b`**

```bash
mininet> h_traf_b iperf3 -s -p 5201 -D
mininet> h_b1 iperf3 -c 10.0.6.30 -p 5201 -b 10M -t 20
```

**Kỳ vọng UI:** Đường sáng lần lượt là `h_traf_b → s13 → h_b1` và `h_b1 → s13 → h_traf_b`.

## 1.4. Nội vùng Main Office (`MAIN_OFFICE`, Access `s6`)

Ba host trong vùng tạo thành **3 cặp endpoint không trùng lặp**. Các kịch bản được đưa về cùng một cụm; phần bị chèn sau checklist ở file cũ đã được chuyển về đây và bỏ bản trùng.

### TC-INTRA-HQ-01: `h_hr` ↔ `h_sales`

**Chiều A → B: `h_hr` → `h_sales`**

```bash
mininet> h_sales iperf3 -s -p 5201 -D
mininet> h_hr iperf3 -c 10.0.3.20 -p 5201 -b 20M -t 20
```

**Chiều B → A: `h_sales` → `h_hr`**

```bash
mininet> h_hr iperf3 -s -p 5201 -D
mininet> h_sales iperf3 -c 10.0.3.10 -p 5201 -b 20M -t 20
```

**Kỳ vọng UI:** Đường `h_hr → s6 → h_sales` và chiều ngược lại. Không sáng `s7`, `s8` nếu hai host thực sự cùng kết nối vào `s6`.

### TC-INTRA-HQ-02: `h_hr` ↔ `h_it`

**Chiều A → B: `h_hr` → `h_it`**

```bash
mininet> h_it iperf3 -s -p 5201 -D
mininet> h_hr iperf3 -c 10.0.3.30 -p 5201 -b 25M -t 20
```

**Chiều B → A: `h_it` → `h_hr`**

```bash
mininet> h_hr iperf3 -s -p 5201 -D
mininet> h_it iperf3 -c 10.0.3.10 -p 5201 -b 25M -t 20
```

**Kỳ vọng UI:** Đường `h_hr → s6 → h_it` và chiều ngược lại.

### TC-INTRA-HQ-03: `h_sales` ↔ `h_it`

**Chiều A → B: `h_sales` → `h_it`**

```bash
mininet> h_it iperf3 -s -p 5201 -D
mininet> h_sales iperf3 -c 10.0.3.30 -p 5201 -b 22M -t 20
```

**Chiều B → A: `h_it` → `h_sales`**

```bash
mininet> h_sales iperf3 -s -p 5201 -D
mininet> h_it iperf3 -c 10.0.3.20 -p 5201 -b 22M -t 20
```

**Kỳ vọng UI:** Đường `h_sales → s6 → h_it` và chiều ngược lại.

## 1.5. Nội vùng Enterprise Data Center (`DATA_CENTER`, giữa `s9` và `s10`)

Danh mục Data Center có 6 server, tương ứng 15 cặp endpoint không trùng lặp. Sau khi hợp nhất các cặp duy nhất tìm thấy trong những đoạn bị dán lặp, tài liệu có 11/15 cặp; 4 cặp còn thiếu được liệt kê ở Phần 5.1. Các đường đi bổ sung dưới đây được suy ra từ cách gắn host–switch thể hiện trong những test case hiện có và **phải xác minh lại với file topology Mininet trước khi nghiệm thu**.


### TC-INTRA-DC-01: `h_web1` ↔ `h_db`

**Chiều A → B: `h_web1` → `h_db`**

```bash
mininet> h_db iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -c 10.0.4.21 -p 5201 -b 40M -t 20
```

**Chiều B → A: `h_db` → `h_web1`**

```bash
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_db iperf3 -c 10.0.4.11 -p 5201 -b 40M -t 20
```

**Kỳ vọng UI:** Theo sơ đồ được mô tả trong file đầu vào: `h_web1 → s9 → s10 → h_db` và chiều ngược lại; liên kết liên switch được ghi là `s9-eth4 ↔ s10-eth4`. Cần xác minh lại cổng từ topology.

### TC-INTRA-DC-02: `h_db` ↔ `h_app`

**Chiều A → B: `h_db` → `h_app`**

```bash
mininet> h_app iperf3 -s -p 5201 -D
mininet> h_db iperf3 -c 10.0.4.13 -p 5201 -b 40M -t 20
```

**Chiều B → A: `h_app` → `h_db`**

```bash
mininet> h_db iperf3 -s -p 5201 -D
mininet> h_app iperf3 -c 10.0.4.21 -p 5201 -b 40M -t 20
```

**Kỳ vọng UI:** Theo sơ đồ được mô tả: `h_db → s10 → s9 → h_app` và chiều ngược lại.

### TC-INTRA-DC-03: `h_app` ↔ `h_erp`

**Chiều A → B: `h_app` → `h_erp`**

```bash
mininet> h_erp iperf3 -s -p 5201 -D
mininet> h_app iperf3 -c 10.0.4.22 -p 5201 -b 30M -t 20
```

**Chiều B → A: `h_erp` → `h_app`**

```bash
mininet> h_app iperf3 -s -p 5201 -D
mininet> h_erp iperf3 -c 10.0.4.13 -p 5201 -b 30M -t 20
```

**Kỳ vọng UI:** Theo sơ đồ được mô tả: `h_app → s9 → s10 → h_erp` và chiều ngược lại.

### TC-INTRA-DC-04: `h_erp` ↔ `h_fileser`

**Chiều A → B: `h_erp` → `h_fileser`**

```bash
mininet> h_fileser iperf3 -s -p 5201 -D
mininet> h_erp iperf3 -c 10.0.4.23 -p 5201 -b 25M -t 20
```

**Chiều B → A: `h_fileser` → `h_erp`**

```bash
mininet> h_erp iperf3 -s -p 5201 -D
mininet> h_fileser iperf3 -c 10.0.4.22 -p 5201 -b 25M -t 20
```

**Kỳ vọng UI:** Theo sơ đồ được mô tả, hai host cùng kết nối phía `s10`, nên đường đi dự kiến không qua `s9`; cần xác nhận host attachment trong topology.

### TC-INTRA-DC-05: `h_fileser` ↔ `h_web2`

**Chiều A → B: `h_fileser` → `h_web2`**

```bash
mininet> h_web2 iperf3 -s -p 5201 -D
mininet> h_fileser iperf3 -c 10.0.4.12 -p 5201 -b 35M -t 20
```

**Chiều B → A: `h_web2` → `h_fileser`**

```bash
mininet> h_fileser iperf3 -s -p 5201 -D
mininet> h_web2 iperf3 -c 10.0.4.23 -p 5201 -b 35M -t 20
```

**Kỳ vọng UI:** Theo sơ đồ được mô tả: `h_fileser → s10 → s9 → h_web2` và chiều ngược lại.

### TC-INTRA-DC-06: `h_web1` ↔ `h_web2`

**Chiều A → B: `h_web1` → `h_web2`**
```bash
mininet> h_web2 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -c 10.0.4.12 -p 5201 -b 35M -t 20
```

**Chiều B → A: `h_web2` → `h_web1`**
```bash
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_web2 iperf3 -c 10.0.4.11 -p 5201 -b 35M -t 20
```

**Kỳ vọng UI (theo attachment được suy ra từ tài liệu):** `h_web1 → s9 → h_web2` và chiều ngược lại. Không đi qua `s10` nếu cả hai host cùng gắn vào `s9`.

### TC-INTRA-DC-07: `h_web1` ↔ `h_app`

**Chiều A → B: `h_web1` → `h_app`**
```bash
mininet> h_app iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -c 10.0.4.13 -p 5201 -b 30M -t 20
```

**Chiều B → A: `h_app` → `h_web1`**
```bash
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_app iperf3 -c 10.0.4.11 -p 5201 -b 30M -t 20
```

**Kỳ vọng UI (theo attachment được suy ra từ tài liệu):** `h_web1 → s9 → h_app` và chiều ngược lại. Không đi qua `s10` nếu cả hai host cùng gắn vào `s9`.

### TC-INTRA-DC-08: `h_web1` ↔ `h_erp`

**Chiều A → B: `h_web1` → `h_erp`**
```bash
mininet> h_erp iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -c 10.0.4.22 -p 5201 -b 30M -t 20
```

**Chiều B → A: `h_erp` → `h_web1`**
```bash
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_erp iperf3 -c 10.0.4.11 -p 5201 -b 30M -t 20
```

**Kỳ vọng UI (theo attachment được suy ra từ tài liệu):** `h_web1 → s9 → s10 → h_erp` và chiều ngược lại.

### TC-INTRA-DC-09: `h_web2` ↔ `h_app`

**Chiều A → B: `h_web2` → `h_app`**
```bash
mininet> h_app iperf3 -s -p 5201 -D
mininet> h_web2 iperf3 -c 10.0.4.13 -p 5201 -b 30M -t 20
```

**Chiều B → A: `h_app` → `h_web2`**
```bash
mininet> h_web2 iperf3 -s -p 5201 -D
mininet> h_app iperf3 -c 10.0.4.12 -p 5201 -b 30M -t 20
```

**Kỳ vọng UI (theo attachment được suy ra từ tài liệu):** `h_web2 → s9 → h_app` và chiều ngược lại. Không đi qua `s10` nếu cả hai host cùng gắn vào `s9`.

### TC-INTRA-DC-10: `h_web2` ↔ `h_erp`

**Chiều A → B: `h_web2` → `h_erp`**
```bash
mininet> h_erp iperf3 -s -p 5201 -D
mininet> h_web2 iperf3 -c 10.0.4.22 -p 5201 -b 30M -t 20
```

**Chiều B → A: `h_erp` → `h_web2`**
```bash
mininet> h_web2 iperf3 -s -p 5201 -D
mininet> h_erp iperf3 -c 10.0.4.12 -p 5201 -b 30M -t 20
```

**Kỳ vọng UI (theo attachment được suy ra từ tài liệu):** `h_web2 → s9 → s10 → h_erp` và chiều ngược lại.

### TC-INTRA-DC-11: `h_db` ↔ `h_erp`

**Chiều A → B: `h_db` → `h_erp`**
```bash
mininet> h_erp iperf3 -s -p 5201 -D
mininet> h_db iperf3 -c 10.0.4.22 -p 5201 -b 25M -t 20
```

**Chiều B → A: `h_erp` → `h_db`**
```bash
mininet> h_db iperf3 -s -p 5201 -D
mininet> h_erp iperf3 -c 10.0.4.21 -p 5201 -b 25M -t 20
```

**Kỳ vọng UI (theo attachment được suy ra từ tài liệu):** `h_db → s10 → h_erp` và chiều ngược lại. Không đi qua `s9` nếu cả hai host cùng gắn vào `s10`.

---

# PHẦN 2. KIỂM THỬ GIAO TIẾP LIÊN VÙNG (INTER-ZONE)

**Nguyên tắc:** Phần này hiện mô tả các cặp vùng đã có kịch bản trong file gốc. Mỗi kịch bản là **một cặp host đại diện**, không phải kiểm thử toàn bộ tổ hợp host giữa hai vùng. Bốn cặp vùng chưa có kịch bản được ghi ở mục **5.2**.

## 2.1. Remote Branch A ↔ Data Center (qua SDN WAN)

### TC-INTER-01: `h_a1` ↔ `h_web1`

**Chiều A → B: `h_a1` → `h_web1`**

```bash
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 15M -t 25
```

**Chiều B → A: `h_web1` → `h_a1`**

```bash
mininet> h_a1 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -c 10.0.5.10 -p 5201 -b 15M -t 25
```

**Kỳ vọng UI theo file đầu vào:**

- A → B: `h_a1 → s11 → s12 → s16 (WAN2 Primary) → s7 → s9 → h_web1`.
- B → A: `h_web1 → s9 → s7 → s16 → s12 → s11 → h_a1`.
- Hiển thị trạng thái `PRIMARY PATH (WAN2)`; lưu lượng mục tiêu khoảng 15 Mbps. RTT 10–12 ms chỉ được dùng làm kỳ vọng khi đã có số liệu đo thực tế, không mặc định là giá trị đúng.

## 2.2. Remote Branch B ↔ Data Center (qua SDN WAN)

### TC-INTER-02: `h_b1` ↔ `h_db`

**Chiều A → B: `h_b1` → `h_db`**

```bash
mininet> h_db iperf3 -s -p 5201 -D
mininet> h_b1 iperf3 -c 10.0.4.21 -p 5201 -b 12M -t 25
```

**Chiều B → A: `h_db` → `h_b1`**

```bash
mininet> h_b1 iperf3 -s -p 5201 -D
mininet> h_db iperf3 -c 10.0.6.10 -p 5201 -b 12M -t 25
```

**Kỳ vọng UI theo file đầu vào:**

- A → B: `h_b1 → s13 → s14 → s16 (WAN2) → s8 hoặc s7 → s10 → h_db`.
- B → A: `h_db → s10 → s8 → s16 → s14 → s13 → h_b1`.
- Cần xác minh controller chọn `s7` hay `s8`; không nên ghi cả hai như một đường đi duy nhất nếu UI chỉ hiển thị một path.

## 2.3. Remote Branch A ↔ Remote Branch B (Inter-Branch via WAN)

### TC-INTER-03: `h_a1` ↔ `h_b1`

**Chiều A → B: `h_a1` → `h_b1`**

```bash
mininet> h_b1 iperf3 -s -p 5201 -D
mininet> h_a1 iperf3 -c 10.0.6.10 -p 5201 -b 10M -t 25
```

**Chiều B → A: `h_b1` → `h_a1`**

```bash
mininet> h_a1 iperf3 -s -p 5201 -D
mininet> h_b1 iperf3 -c 10.0.5.10 -p 5201 -b 10M -t 25
```

**Kỳ vọng UI theo file đầu vào:**

- A → B: `h_a1 → s11 → s12 → s16 (WAN2) → s14 → s13 → h_b1`.
- B → A: đường ngược lại.
- Lưu lượng đi qua WAN switch `s16`, không đi vào Core LAN hoặc Data Center theo đường được mô tả.

## 2.4. DMZ / Internet Edge ↔ Data Center (chuỗi an ninh)

### TC-INTER-04: `ext_usr` ↔ `h_web1`

**Chiều A → B: `ext_usr` → `h_web1`**

```bash
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> ext_usr iperf3 -c 10.0.4.11 -p 5201 -b 20M -t 25
```

**Chiều B → A: `h_web1` → `ext_usr`**

```bash
mininet> ext_usr iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -c 10.0.1.10 -p 5201 -b 20M -t 25
```

**Kỳ vọng UI theo file đầu vào:**

- A → B: `ext_usr → s1 (ISP) → s2 (Edge GW) → s3 (Firewall) → s4 (DMZ SW) → s5 (Load Balancer) → s9 (DC Public) → h_web1`.
- B → A: đường phản hồi theo chiều ngược lại.
- Không đi qua WAN hoặc Main Office theo đường được mô tả. Phải xác minh đường này khớp với flow/rule thực tế.

## 2.5. Main Office ↔ Data Center

### TC-INTER-05: `h_it` ↔ `h_fileser`

**Chiều A → B: `h_it` → `h_fileser`**

```bash
mininet> h_fileser iperf3 -s -p 5201 -D
mininet> h_it iperf3 -c 10.0.4.23 -p 5201 -b 50M -t 25
```

**Chiều B → A: `h_fileser` → `h_it`**

```bash
mininet> h_it iperf3 -s -p 5201 -D
mininet> h_fileser iperf3 -c 10.0.3.30 -p 5201 -b 50M -t 25
```

**Kỳ vọng UI theo file đầu vào:**

- A → B: `h_it → s6 → s7 hoặc s8 → s10 → h_fileser`.
- B → A: đường ngược lại.
- File gốc nêu tải khoảng 50 Mbps trên liên kết 1000 Mbps (khoảng 5%). Chỉ hiển thị tỷ lệ này nếu đúng capacity của liên kết đang được đo.

## 2.6. Main Office ↔ Remote Branch A

### TC-INTER-06: `h_it` ↔ `h_a1`

**Chiều A → B: `h_it` → `h_a1`**

```bash
mininet> h_a1 iperf3 -s -p 5201 -D
mininet> h_it iperf3 -c 10.0.5.10 -p 5201 -b 10M -t 25
```

**Chiều B → A: `h_a1` → `h_it`**

```bash
mininet> h_it iperf3 -s -p 5201 -D
mininet> h_a1 iperf3 -c 10.0.3.30 -p 5201 -b 10M -t 25
```

**Kỳ vọng UI theo file đầu vào:**

- A → B: `h_it → s6 → s7/s8 → s16 (WAN2) → s12 → s11 → h_a1`.
- B → A: đường ngược lại.
- Tiêu đề cũ ghi `h_admin` nhưng lệnh sử dụng `h_it`; bản này dùng thống nhất `h_it`.

# PHẦN 3. KIỂM THỬ NGHẼN VÀ BẺ LUỒNG ĐỘNG TRÊN UI CANVAS

> Các kịch bản dưới đây được giữ lại từ file đầu vào, nhưng có các điều kiện cần xác minh trước khi chạy. Không dùng kết quả kỳ vọng để kết luận controller hoạt động đúng nếu chưa chứng minh được lưu lượng thực sự đi qua WAN tương ứng.

## 3.1. TC-DYN-01: Gây nghẽn WAN2 và chuyển một luồng sang WAN1 (`s15`)

### Thao tác Mininet

```bash
# Server nhận hai luồng trên Web Server 1
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -s -p 5202 -D

# Luồng nền (Mice Flow)
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 8M -t 60 &

# Luồng lớn (Elephant Flow)
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5202 -u -b 45M -t 35
```

### Kỳ vọng UI cần kiểm chứng

1. Trước khi chuyển tuyến: liên kết `s12–s16` thể hiện mức tải/ngưỡng nghẽn theo cấu hình thực tế của controller.
2. Sau khi controller chuyển tuyến: luồng được chọn chuyển qua `s12 → s15 (WAN1) → s7 → s9`; luồng nền còn lại tiếp tục qua WAN2 nếu chính sách điều phối cho phép.
3. Event Console hiển thị sự kiện chuyển tuyến, ví dụ `[Selective Reroute] Bẻ luồng voi sang s15`.

### Điểm chưa nhất quán phải xử lý

- WAN1 có capacity 20 Mbps nhưng luồng voi được đặt 45 Mbps. Nếu chuyển nguyên luồng 45 Mbps sang WAN1 thì WAN1 vẫn bị quá tải; kịch bản không chứng minh được việc giảm nghẽn sau reroute. Cần điều chỉnh tải hoặc mục tiêu kiểm thử theo capacity thực tế.
- File gốc mô tả 45 Mbps là vượt 80% của WAN2 50 Mbps; thực tế 45/50 = 90% trước khi tính thêm overhead/luồng nền. Phải thống nhất ngưỡng kích hoạt trong controller và cách tính utilization.
- Cần xác nhận tham số `-b` và giao thức TCP/UDP được dùng đúng theo phiên bản `iperf3` trên Mininet; không suy ra tốc độ thực đạt chỉ từ giá trị cấu hình.

## 3.2. TC-DYN-02: Quá tải WAN2 và WAN1, kích hoạt WAN3 Backup (`s17`)

### Thao tác Mininet

```bash
# Bổ sung server cho cả ba port mà client sử dụng
mininet> h_web1 iperf3 -s -p 5201 -D
mininet> h_web1 iperf3 -s -p 5202 -D
mininet> h_web1 iperf3 -s -p 5203 -D

# Hai luồng tạo tải
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5201 -u -b 46M -t 45 &
mininet> h_traf_b iperf3 -c 10.0.4.11 -p 5202 -u -b 18M -t 45 &

# Luồng thứ ba dự kiến được chuyển sang WAN3
mininet> h_a2 iperf3 -c 10.0.4.11 -p 5203 -b 8M -t 30
```

### Kỳ vọng UI cần kiểm chứng

- Liên kết thuộc tuyến WAN3 (`s17`) hiển thị lưu lượng khi controller thực sự chọn WAN3.
- Active Path trên Header/Dashboard chuyển sang trạng thái `BACKUP (WAN 3)`.
- Event Console ghi nhận nguyên nhân và luồng được chuyển tuyến.

### Điểm chưa nhất quán phải xử lý

- File gốc thiếu server listener trên port `5203`; bản này đã bổ sung để lệnh client thứ ba có nơi nhận.
- Hai lệnh tạo tải không tự đảm bảo một luồng đi WAN2 và luồng còn lại đi WAN1. Phải kiểm tra policy/flow rule hoặc cơ chế pin path trong controller; nếu không, không thể kết luận cả WAN2 lẫn WAN1 đã bị quá tải.
- Cần xác nhận hướng đi của `h_traf_a`, `h_traf_b`, `h_a2` từ host đến `h_web1` theo topology thực tế. Không mặc định WAN3 sẽ được chọn chỉ vì đã phát ba luồng.

# PHẦN 4. CHECKLIST NGHIỆM THU CÁC KỊCH BẢN ĐÃ ĐƯỢC ĐƯA VÀO TÀI LIỆU

Đánh dấu PASS chỉ sau khi đối chiếu được cả traffic thực tế và UI. `N/A` chỉ dùng khi topology/chính sách xác nhận cặp đó không được phép kết nối; khi đó phải có test âm tính riêng.

| ID | Phân loại | Cặp endpoint / tình huống | Hai chiều đã có trong tài liệu? | Kết quả |
|---|---|---|---|---|
| TC-INTRA-DMZ-01 | Nội vùng | `ext_usr` ↔ `ext_traf` | Có | ☐ |
| TC-INTRA-A-01 | Nội vùng | `h_a1` ↔ `h_a2` | Có | ☐ |
| TC-INTRA-A-02 | Nội vùng | `h_traf_a` ↔ `h_a2` | Có | ☐ |
| TC-INTRA-A-03 | Nội vùng | `h_traf_a` ↔ `h_a1` | Có | ☐ |
| TC-INTRA-B-01 | Nội vùng | `h_b1` ↔ `h_b2` | Có | ☐ |
| TC-INTRA-B-02 | Nội vùng | `h_traf_b` ↔ `h_b2` | Có | ☐ |
| TC-INTRA-B-03 | Nội vùng | `h_traf_b` ↔ `h_b1` | Có | ☐ |
| TC-INTRA-HQ-01 | Nội vùng | `h_hr` ↔ `h_sales` | Có | ☐ |
| TC-INTRA-HQ-02 | Nội vùng | `h_hr` ↔ `h_it` | Có | ☐ |
| TC-INTRA-HQ-03 | Nội vùng | `h_sales` ↔ `h_it` | Có | ☐ |
| TC-INTRA-DC-01 | Nội vùng | `h_web1` ↔ `h_db` | Có | ☐ |
| TC-INTRA-DC-02 | Nội vùng | `h_db` ↔ `h_app` | Có | ☐ |
| TC-INTRA-DC-03 | Nội vùng | `h_app` ↔ `h_erp` | Có | ☐ |
| TC-INTRA-DC-04 | Nội vùng | `h_erp` ↔ `h_fileser` | Có | ☐ |
| TC-INTRA-DC-05 | Nội vùng | `h_fileser` ↔ `h_web2` | Có | ☐ |
| TC-INTRA-DC-06 | Nội vùng | `h_web1` ↔ `h_web2` | Có (đã hợp nhất từ đoạn lặp) | ☐ |
| TC-INTRA-DC-07 | Nội vùng | `h_web1` ↔ `h_app` | Có (đã hợp nhất từ đoạn lặp) | ☐ |
| TC-INTRA-DC-08 | Nội vùng | `h_web1` ↔ `h_erp` | Có (đã hợp nhất từ đoạn lặp) | ☐ |
| TC-INTRA-DC-09 | Nội vùng | `h_web2` ↔ `h_app` | Có (đã hợp nhất từ đoạn lặp) | ☐ |
| TC-INTRA-DC-10 | Nội vùng | `h_web2` ↔ `h_erp` | Có (đã hợp nhất từ đoạn lặp) | ☐ |
| TC-INTRA-DC-11 | Nội vùng | `h_db` ↔ `h_erp` | Có (đã hợp nhất từ đoạn lặp) | ☐ |
| TC-INTER-01 | Liên vùng | Branch A `h_a1` ↔ DC `h_web1` | Có | ☐ |
| TC-INTER-02 | Liên vùng | Branch B `h_b1` ↔ DC `h_db` | Có | ☐ |
| TC-INTER-03 | Liên vùng | Branch A `h_a1` ↔ Branch B `h_b1` | Có | ☐ |
| TC-INTER-04 | Liên vùng | DMZ `ext_usr` ↔ DC `h_web1` | Có | ☐ |
| TC-INTER-05 | Liên vùng | Main Office `h_it` ↔ DC `h_fileser` | Có | ☐ |
| TC-INTER-06 | Liên vùng | Main Office `h_it` ↔ Branch A `h_a1` | Có | ☐ |
| TC-DYN-01 | Động/nghẽn | Chuyển luồng từ WAN2 sang WAN1 | Cần xác minh tải và capacity | ☐ |
| TC-DYN-02 | Động/nghẽn | Kích hoạt WAN3 Backup | Cần xác minh phân luồng và server port 5203 | ☐ |

**Tổng hiện có:** 21 cặp nội vùng, 6 cặp host liên vùng đại diện và 2 kịch bản động/nghẽn. Checklist này không đại diện cho toàn bộ 111 cặp host liên vùng.

# PHẦN 5. ĐÁNH GIÁ ĐỘ BAO PHỦ VÀ CÁC TRƯỜNG HỢP CÒN THIẾU

## 5.1. Độ bao phủ nội vùng

Nếu coi toàn bộ host/server trong một vùng là endpoint có thể kiểm thử hai chiều với nhau, số cặp không trùng lặp cần có là:

| Vùng | Số host | Số cặp host cần có `n(n−1)/2` | Cặp đã có trong tài liệu sau khi loại trùng | Cặp còn thiếu |
|---|---:|---:|---:|---:|
| DMZ | 2 | 1 | 1 | 0 |
| Branch A | 3 | 3 | 3 | 0 |
| Branch B | 3 | 3 | 3 | 0 |
| Main Office | 3 | 3 | 3 | 0 |
| Data Center | 6 | 15 | 11 | 4 |
| **Tổng** | **17** | **25** | **21** | **4** |

**4 cặp Data Center còn thiếu (chưa tính hai chiều):**

1. `h_web1` ↔ `h_fileser`
2. `h_web2` ↔ `h_db`
3. `h_app` ↔ `h_fileser`
4. `h_db` ↔ `h_fileser`

Các cặp trên là tổ hợp toán học từ danh sách 6 server. Trước khi viết lệnh/kỳ vọng đường đi, phải xác nhận server nào nối vào `s9`, server nào nối vào `s10`, và chính sách có cho phép từng cặp giao tiếp hay không.

## 5.2. Độ bao phủ liên vùng theo cặp vùng

Với 5 vùng đầu cuối, có `C(5,2) = 10` cặp vùng. Tài liệu hiện có test đại diện cho 6 cặp vùng, còn thiếu 4 cặp:

| Cặp vùng | Trạng thái trong tài liệu | Ghi chú |
|---|---|---|
| DMZ ↔ Branch A | **Thiếu** | Cần xác định có route/policy cho phép hay phải kiểm thử bị chặn |
| DMZ ↔ Branch B | **Thiếu** | Cần xác định có route/policy cho phép hay phải kiểm thử bị chặn |
| DMZ ↔ Main Office | **Thiếu** | Cần xác định có route/policy cho phép hay phải kiểm thử bị chặn |
| DMZ ↔ Data Center | Đã có | Mới có ví dụ `ext_usr` ↔ `h_web1` |
| Branch A ↔ Branch B | Đã có | Mới có ví dụ `h_a1` ↔ `h_b1` |
| Branch A ↔ Main Office | Đã có | Mới có ví dụ `h_a1` ↔ `h_it` |
| Branch A ↔ Data Center | Đã có | Mới có ví dụ `h_a1` ↔ `h_web1` |
| Branch B ↔ Main Office | **Thiếu** | Cần xác định có route/policy cho phép hay phải kiểm thử bị chặn |
| Branch B ↔ Data Center | Đã có | Mới có ví dụ `h_b1` ↔ `h_db` |
| Main Office ↔ Data Center | Đã có | Mới có ví dụ `h_it` ↔ `h_fileser` |

**Lưu ý:** Có một test case đại diện cho một cặp vùng không đồng nghĩa đã kiểm thử mọi host giữa hai vùng đó.

## 5.3. Độ bao phủ nếu yêu cầu tất cả cặp host trên toàn mạng

Với 17 endpoint, tổng số cặp host không trùng lặp trên toàn mạng là:

- Tổng số cặp: `C(17,2) = 136`.
- Cặp nội vùng: `25`.
- Cặp liên vùng: `136 − 25 = 111`.
- Nếu kiểm thử cả hai chiều: `136 × 2 = 272` lượt truyền dữ liệu có hướng.

Sau khi loại trùng và hợp nhất các cặp Data Center duy nhất, tài liệu liệt kê **21 cặp nội vùng** và **6 cặp host liên vùng đại diện**. Do đó, theo tiêu chí mọi cặp host, còn thiếu **4 cặp nội vùng Data Center** và **105 cặp liên vùng**, tổng cộng **109 cặp không trùng lặp** (tối đa **218 lượt kiểm thử có hướng**) cần được phân loại/bổ sung. Không được mặc định tất cả cặp đều phải kết nối thành công: topology, routing, firewall/ACL và chính sách phân vùng có thể chủ đích chặn một số cặp. Các cặp bị chặn phải được bổ sung dưới dạng **negative test** với kỳ vọng UI tương ứng.

## 5.4. Các lỗi/điểm cần xác minh trước nghiệm thu

1. Xác minh danh sách host và alias Mininet thực tế; tài liệu hiện chuẩn hóa theo danh mục host được cung cấp.
2. Xác minh attachment host–switch, đặc biệt các server Data Center trên `s9`/`s10`. Sáu test DC được khôi phục từ đoạn lặp có path dự kiến dựa trên attachment suy ra, chưa phải ground truth.
3. Xác minh đường đi liên vùng trong controller/flow table; các mô tả như `s7 hoặc s8` cần được xác định thành path cụ thể tại từng lần chạy.
4. Xác minh chính sách cho 4 cặp vùng còn thiếu: được phép kết nối hay phải bị chặn.
5. Sửa mâu thuẫn capacity trong TC-DYN-01: luồng 45 Mbps không thể được xem là đã giảm tải khi chuyển nguyên vẹn sang WAN1 20 Mbps.
6. Xác minh cách phân luồng trong TC-DYN-02; các lệnh tạo tải chưa chứng minh được WAN2 và WAN1 cùng bị quá tải.
7. Xác minh listener ở port 5203; tài liệu hiện có lệnh khởi chạy server tương ứng.
8. Kiểm soát tiến trình `iperf3 -s -D` cũ giữa các lần chạy để tránh xung đột port hoặc hiểu nhầm traffic còn tồn tại.
9. Chạy từng test riêng, ghi nhận source/destination, protocol, offered load, achieved throughput, path thực tế, path UI và kết quả PASS/FAIL.

# PHẦN 6. PROMPT ĐỂ BỔ SUNG ĐẦY ĐỦ TEST CASE CÒN THIẾU

Sử dụng prompt dưới đây với AI Agent có quyền đọc repository chứa mã topology Mininet, controller SDN, cấu hình routing/ACL và mã UI. Không yêu cầu agent tự suy đoán đường đi chỉ từ tài liệu này.

```text
Bạn là kỹ sư kiểm thử mạng SDN/Mininet và kiểm thử giao diện NOC. Hãy đọc toàn bộ repository của dự án trước khi bổ sung test case. Mục tiêu là hoàn thiện tài liệu “Sổ tay kịch bản kiểm thử hiển thị đường truyền trên UI (2 chiều & đa vùng)” theo topology, địa chỉ IP, kết nối host-switch, controller, flow rule, routing và firewall/ACL THỰC TẾ trong source code.

A. NGUỒN SỰ THẬT BẮT BUỘC
1. Tìm và đọc file định nghĩa topology Mininet: danh sách switch, host, IP, subnet, link, port, bandwidth, delay, host attachment.
2. Tìm và đọc controller SDN: thuật toán chọn path, flow installation, multipath, primary/backup, congestion detection, threshold, reroute, elephant/mice flow handling.
3. Đọc cấu hình routing, gateway, firewall/ACL, NAT/load balancer (nếu có) để xác định cặp endpoint nào được phép giao tiếp, cặp nào bị chặn.
4. Đọc phần backend/API và UI liên quan đến topology, traffic telemetry, path state, utilization, event console để biết UI lấy dữ liệu nào và trạng thái nào có thể kiểm thử.
5. Không coi nội dung trong tài liệu kiểm thử là đúng nếu mâu thuẫn với source code. Khi có mâu thuẫn, chỉ rõ file và đoạn cấu hình làm căn cứ.

B. DANH SÁCH ENDPOINT CẦN ĐỐI CHIẾU
- DMZ: ext_usr (10.0.1.10), ext_traf (10.0.1.20).
- Branch A: h_a1 (10.0.5.10), h_a2 (10.0.5.20), h_traf_a (10.0.5.30).
- Branch B: h_b1 (10.0.6.10), h_b2 (10.0.6.20), h_traf_b (10.0.6.30).
- Main Office: h_hr (10.0.3.10), h_sales (10.0.3.20), h_it (10.0.3.30).
- Data Center: h_web1 (10.0.4.11), h_web2 (10.0.4.12), h_app (10.0.4.13), h_db (10.0.4.21), h_erp (10.0.4.22), h_fileser (10.0.4.23).
- WAN transit switches: s15 (WAN1 20 Mbps), s16 (WAN2 50 Mbps Primary), s17 (WAN3 10 Mbps Backup), nếu đúng với topology hiện tại.

Trước khi sinh test, hãy xác nhận từng endpoint, IP, alias Mininet và switch/port kết nối trong source. Nếu danh mục trên sai so với source, tạo bảng đối chiếu và dùng giá trị trong source; không âm thầm đổi tên hoặc IP.

C. YÊU CẦU BAO PHỦ NỘI VÙNG
1. Với từng vùng, liệt kê tất cả cặp host không trùng lặp. Với n host trong một vùng, số cặp phải là n(n−1)/2.
2. Với từng cặp A-B, tạo đủ hai test có hướng A→B và B→A. Không được gọi hai cặp endpoint khác nhau là hai chiều của cùng một test.
3. Theo danh sách endpoint dự kiến ở mục B, số cặp nội vùng là: DMZ 1; Branch A 3; Branch B 3; Main Office 3; Data Center 15; tổng 25 cặp (50 hướng). Nếu source có thêm/bớt host, tính lại và giải thích.
4. Đối chiếu các cặp đã có trong tài liệu; chỉ tạo mới các cặp/chiều còn thiếu, đồng thời sửa test sai IP, sai alias, sai server/client hoặc sai nhãn hướng.
5. Với Data Center, bắt buộc xét đủ 15 cặp giữa 6 server. Không chỉ chọn một số cặp đại diện. Ghi đúng đường nội switch hoặc liên switch căn cứ vào host attachment thực tế.

D. YÊU CẦU BAO PHỦ LIÊN VÙNG
1. Liệt kê tất cả cặp vùng không trùng lặp. Với 5 vùng đầu cuối dự kiến, phải rà soát đủ 10 cặp: DMZ-A, DMZ-B, DMZ-Main, DMZ-DC, A-B, A-Main, A-DC, B-Main, B-DC, Main-DC.
2. Với mỗi cặp vùng, rà soát tất cả tổ hợp host nguồn ở vùng thứ nhất với host đích ở vùng thứ hai. Tổng dự kiến là 111 cặp host liên vùng (222 hướng) theo danh sách 17 endpoint; hãy tính lại từ source nếu topology khác.
3. Không tự giả định mọi cặp đều được phép kết nối. Phân loại từng cặp thành: ALLOWED, BLOCKED_BY_POLICY, NO_ROUTE/UNSUPPORTED hoặc NEEDS_CONFIRMATION.
4. ALLOWED: tạo đủ hai chiều với lệnh thực thi và đường đi dự kiến.
5. BLOCKED_BY_POLICY: tạo negative test theo đúng giao thức/port/policy; kỳ vọng kết nối thất bại hoặc bị drop và UI không được vẽ traffic path thành công/không được tô sáng link không có traffic. Nêu event/drop counter nếu hệ thống có hỗ trợ.
6. NO_ROUTE/UNSUPPORTED: tạo test xác nhận không có đường đi, không mô tả một path giả.
7. NEEDS_CONFIRMATION: liệt kê rõ dữ kiện còn thiếu; không tự bịa lệnh hoặc expected path.
8. Với mỗi path được phép, liệt kê đầy đủ host → switch → link/port → switch → host; xác định rõ WAN1/WAN2/WAN3 và core/DC path nếu đi qua đó. Không ghi “s7 hoặc s8” nếu chưa có tiêu chí hoặc kết quả chọn path cụ thể.

E. CHUẨN HÓA LỆNH KIỂM THỬ
1. Mỗi test phải có ID duy nhất, mục tiêu, tiền điều kiện, source, destination, IP, protocol, port, offered load, duration, lệnh server, lệnh client, cách dừng tiến trình và expected result.
2. Với iperf3, server phải chạy ở đúng host đích và đúng port mà client sử dụng. Kiểm tra không trùng port gây xung đột; mọi lệnh phải dùng alias/IP đã xác nhận từ source.
3. Mỗi cặp phải có lệnh riêng cho A→B và B→A. Không suy ra chiều ngược chỉ từ TCP ACK.
4. Không dùng `-b` hoặc UDP/TCP tùy tiện. Chọn tham số theo giao thức và phiên bản iperf3 đang cài; ghi rõ nếu offered load không đồng nghĩa achieved throughput.
5. Mỗi test chạy độc lập hoặc mô tả rõ tải nền; nêu cách dọn server/process cũ trước khi chạy lại.
6. Không tự đặt RTT, throughput thực tế, utilization hoặc màu UI như một kết quả đo được. Giá trị kỳ vọng phải dựa trên cấu hình; giá trị đo phải ghi là kết quả thực nghiệm.

F. KIỂM THỬ ĐỘNG / CONGESTION / REROUTE
1. Đọc đúng threshold và thuật toán trong controller. Thiết kế tải nền và luồng kiểm thử sao cho tổng offered load, capacity, hướng đi và thời điểm trigger nhất quán với cấu hình.
2. Với WAN1 20 Mbps, WAN2 50 Mbps, WAN3 10 Mbps (nếu xác nhận đúng), không mô tả reroute một luồng 45 Mbps sang WAN1 là “giảm nghẽn” mà không giải thích giới hạn capacity, shaping hoặc splitting.
3. Phải chứng minh cách từng luồng bị pin/định tuyến qua WAN nào trước khi tạo tải; không chỉ gửi nhiều client đến cùng một server rồi kết luận hai WAN khác nhau đã quá tải.
4. Kiểm tra ít nhất: primary bình thường; một tuyến vượt ngưỡng; selective reroute; tải giảm và phục hồi primary (nếu controller hỗ trợ); WAN1 không khả dụng; WAN2 không khả dụng; WAN1+WAN2 không khả dụng; chuyển sang WAN3; WAN3 không khả dụng; phục hồi sau sự cố; nhiều luồng đồng thời và tránh route flapping. Chỉ tạo case cho behavior thực sự được controller hỗ trợ; các behavior không hỗ trợ phải ghi rõ OUT OF SCOPE.
5. Với từng case, ghi trước/sau: path từng flow, link utilization, trạng thái active path, event log, thời gian phát hiện, thời gian reroute, packet loss/throughput nếu có phép đo.

G. ĐẦU RA BẮT BUỘC
1. Sửa trực tiếp tài liệu Markdown hiện tại, không thêm tất cả test case vào cuối file.
2. Chèn từng test mới vào đúng nhóm: Phần 1 (Intra-Zone), Phần 2 (Inter-Zone), Phần 3 (Dynamic/Congestion), Phần 4 (Checklist). Giữ ID nhất quán giữa nội dung và checklist.
3. Xóa bản trùng, sửa nhãn chiều đi/chiều về, chuẩn hóa tên host/IP/port, sửa các command sai.
4. Tạo Coverage Matrix có đủ mọi vùng, mọi cặp host, mọi cặp vùng; cột trạng thái: COVERED-BIDIRECTIONAL, COVERED-ONE-WAY, BLOCKED-TESTED, MISSING, NEEDS-CONFIRMATION.
5. Tạo Traceability Matrix trỏ từng test case về file topology/controller/policy làm căn cứ cho host, path, threshold và expected result.
6. Báo cáo số lượng: số endpoint; số cặp nội vùng; số hướng nội vùng; số cặp liên vùng; số hướng liên vùng; số ALLOWED; số BLOCKED; số NO_ROUTE; số MISSING; số NEEDS_CONFIRMATION. Tính lại bằng code hoặc phép đếm có thể kiểm tra, không ước lượng.
7. Cuối cùng tự kiểm tra: không test nào thiếu server; không trùng ID; không sai IP/alias; không thiếu chiều; không có path không tồn tại; mọi test đều có checklist; các test bị policy chặn không bị đánh dấu là test truyền dữ liệu thành công.

H. NGUYÊN TẮC KHÔNG ĐƯỢC VI PHẠM
- Không bịa topology, port, route, policy, threshold, số liệu hoặc behavior UI.
- Không bỏ qua endpoint chỉ vì nó là traffic generator; nếu nó nằm trong danh sách host thì phải được xét trong coverage matrix.
- Không chỉ kiểm thử một host đại diện rồi kết luận cả cặp vùng đã được bao phủ đầy đủ.
- Không ghi “100% coverage” nếu Coverage Matrix còn MISSING hoặc NEEDS_CONFIRMATION.
- Nêu rõ mọi giả định và mọi điểm không thể xác minh từ repository.
```

## Kết luận trạng thái

- Đã loại bỏ các đoạn test case bị chèn lặp rải rác trong file. Tám mẫu cặp endpoint bị lặp 24 lần mỗi mẫu đã được kiểm tra; mỗi mẫu được giữ lại tối đa một lần nếu là cặp duy nhất.
- Hai trong tám mẫu bị lặp trùng với cặp Data Center đã có (`h_db` ↔ `h_app` và `h_app` ↔ `h_erp`); không tạo ID mới cho chúng.
- Sáu cặp Data Center mới được hợp nhất vào đúng mục 1.5 và đánh ID `TC-INTRA-DC-06` đến `TC-INTRA-DC-11`. Tổng nội vùng hiện có 21/25 cặp; còn thiếu 4 cặp Data Center.
- Phần liên vùng có 6/10 cặp vùng và 6 cặp host đại diện; còn thiếu 4 cặp vùng và chưa bao phủ mọi tổ hợp host liên vùng.
- Tổng theo tiêu chí mọi cặp host: 136 cặp; tài liệu có 27 cặp đã được nêu (21 nội vùng + 6 liên vùng đại diện), còn 109 cặp cần phân loại/bổ sung. Không thể kết luận 100% coverage khi còn trường hợp thiếu hoặc chưa xác minh.
- Các đường đi Data Center khôi phục từ đoạn lặp cần đối chiếu với topology Mininet trước khi chạy nghiệm thu; không dùng đường đi suy ra trong tài liệu thay cho source code.
