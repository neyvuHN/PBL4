# HƯỚNG DẪN BẮN GÓI TIN TRỰC TIẾP TỪ TERMINAL
## KỊCH BẢN ĐA DẠNG & PHỨC TẠP CHO MÔ PHỎNG MININET (TOPO V1)

> **Môi trường:** Mininet CLI (`mininet>`) hoặc Terminal Linux thông qua `m <host> <cmd>`.  
> **Topology:** 17 Switches, 14 Hosts (Site A, Site B, Main Office LAN, DMZ, Data Center Server).  
> **Mục tiêu:** Cung cấp các lệnh bắn gói tin thực tế, đa giao thức (TCP, UDP, ICMP, Mixed Flows), đa cấp tải (Normal, Surge, Elephant Flow, Micro-burst, Flapping stress-test).

---

## 📌 BẢNG TRA CỨU ĐỊA CHỈ IP HOST TRONG MẠNG (TOPO V1)

| Tên Host | Địa chỉ IP | Vị trí / Vùng mạng | Vai trò trong thử nghiệm |
| :--- | :--- | :--- | :--- |
| **`h_web1`** | `10.0.4.11` | Data Center (s4) | Máy chủ Web đích chính (Primary Target Server) |
| **`h_app`** | `10.0.4.13` | Data Center (s4) | Máy chủ Ứng dụng Backend (App Server) |
| **`h_db`** | `10.0.4.21` | Data Center (s6) | Máy chủ Cơ sở dữ liệu (Database Server) |
| **`h_file`** | `10.0.4.23` | Data Center (s6) | Máy chủ Lưu trữ nội bộ (Central File Server) |
| **`h_a1`** | `10.0.5.10` | Remote Site A (s11) | Nhân viên Site A (Lưu lượng nền TCP bình thường) |
| **`h_a2`** | `10.0.5.20` | Remote Site A (s11) | Nhân viên Site A (Truy vấn Web/App) |
| **`h_traf_a`**| `10.0.5.30` | Remote Site A (s11) | Máy phát tải chuyên dụng Site A (Surge / Congestion) |
| **`h_b1`** | `10.0.6.10` | Remote Site B (s13) | Nhân viên Site B |
| **`h_traf_b`**| `10.0.6.30` | Remote Site B (s13) | Máy phát tải chuyên dụng Site B |
| **`h_hr`** | `10.0.3.10` | Main Site LAN (s9) | Khối nhân sự (Truy cập File nội bộ Core 1 Gbps) |

---

## 🚀 BƯỚC 0: KHỞI TẠO CÁC SERVER ĐÍCH (CHẠY 1 LẦN TRÊN MININET CLI)

Để tránh lỗi `"server is busy"` hoặc `"connection refused"` khi bắn nhiều kịch bản phức tạp đồng thời (tuân thủ **Principle V**):

```bash
# Mở nhiều port iPerf3 trên h_web1 cho các client khác nhau
mininet> h_web1 iperf3 -s -p 5201 &
mininet> h_web1 iperf3 -s -p 5202 &
mininet> h_web1 iperf3 -s -p 5203 &

# Mở server trên h_file phục vụ kịch bản sao lưu nội bộ (File Transfer)
mininet> h_file iperf3 -s -p 5204 &

# Mở server trên h_db phục vụ kịch bản Database query
mininet> h_db iperf3 -s -p 5205 &
```

*(Lệnh dọn dẹp khi cần reset: `mininet> sh killall -9 iperf3 ping`)*

---

## 🔥 BỘ 6 KỊCH BẢN BẮN GÓI TIN PHỨC TẠP TỪ TERMINAL

---

### 🎯 KỊCH BẢN 1: Tải Nền Bình Thường Đa Luồng (Normal Workday Multi-flow)
* **Ý nghĩa:** Mô phỏng giờ làm việc bình thường của doanh nghiệp, nhiều chi nhánh cùng truy cập dịch vụ, không gây nghẽn (Tổng tải ~20 Mbps trên tuyến WAN2 50 Mbps).
* **Thực thi trên Mininet CLI:**
```bash
# 1. Nhân viên Site A lướt Web (TCP 8 Mbps)
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 8M -t 60 &

# 2. Nhân viên Site B truy cập ứng dụng (TCP 7 Mbps)
mininet> h_b1 iperf3 -c 10.0.4.11 -p 5202 -b 7M -t 60 &

# 3. Đo kiểm ping liên tục quan sát RTT cơ sở ổn định (10ms)
mininet> h_a2 ping -c 30 -i 1 10.0.4.11
```

---

### 🎯 KỊCH BẢN 2: Xung Đột Biến (Surge Traffic) Gây Nghẽn Tuyến Chính & Bẻ Luồng
* **Ý nghĩa:** Tuyến chính WAN2 ($50\text{M}$) đang có tải nền, bất ngờ máy phát tải Site A kích hoạt luồng dữ liệu nặng $45\text{ Mbps}$ UDP (tổng tải $> 50\text{M}$ $\implies$ vượt ngưỡng 85% tải $42.5\text{ Mbps}$).
* **Quan sát:** Ryu Controller hoặc AI phát hiện quá tải và **tự động bẻ luồng sang WAN1 (20M) hoặc WAN3 Backup (10M)**.
* **Thực thi trên Mininet CLI:**
```bash
# Bước 1: Duy trì tải nền 10M từ h_a1
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 10M -t 120 &

# Bước 2: Bắn gói UDP 45 Mbps gây nghẽn tức thì (Surge Burst)
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5202 -u -b 45M -t 30

# Bước 3: Quan sát độ trễ RTT tăng vọt trong lúc nghẽn rồi giảm sau khi bẻ luồng
mininet> h_a2 ping -c 20 -i 0.5 10.0.4.11
```

---

### 🎯 KỊCH BẢN 3: Luồng Dữ Liệu Khổng Lồ (Elephant Flow vs Mice Flows)
* **Ý nghĩa:** Mô phỏng hiện tượng sao lưu dữ liệu dung lượng lớn (Elephant Flow) cạnh tranh băng thông với các gói tin Web/DNS nhỏ (Mice Flows).
* **Thực thi trên Mininet CLI:**
```bash
# Luồng 1: Elephant Flow (Backup 40 Mbps TCP không giới hạn tốc độ socket)
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5201 -b 40M -t 60 &

# Luồng 2: Mice Flows (Gói tin nhỏ tần số cao, mô phỏng VoIP / Sensor ping)
mininet> h_a1 ping -c 100 -i 0.2 10.0.4.11 &

# Luồng 3: Web request gián đoạn (Burst 10 requests liên tiếp)
mininet> h_a2 python3 -c "import urllib.request, time; [urllib.request.urlopen('http://10.0.4.11:8000', timeout=2) for _ in range(5)]" 2>/dev/null &
```

---

### 🎯 KỊCH BẢN 4: Quá Tải Toàn Diện Cả 2 Tuyến WAN (Dual WAN Bottleneck)
* **Ý nghĩa:** Kiểm chứng giải thuật Least-Loaded: Khi cả WAN2 ($50\text{M}$) và WAN1 ($20\text{M}$) đều bị ngập lụt tải $>90\%$, hệ thống phải chuyển luồng mới sang **WAN3 Backup (10M)**.
* **Thực thi trên Mininet CLI:**
```bash
# Bơm 45 Mbps làm ngập tuyến WAN2 (50M)
mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5201 -u -b 45M -t 60 &

# Bơm tiếp 18 Mbps từ Site B làm ngập tuyến WAN1 (20M)
mininet> h_traf_b iperf3 -c 10.0.4.11 -p 5202 -u -b 18M -t 60 &

# Bắn luồng mới kiểm tra: Controller buộc phải đẩy luồng này vào WAN3 (10M)
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5203 -b 5M -t 30
```

---

### 🎯 KỊCH BẢN 5: Tải Hỗn Hợp Đồng Thời LAN Core 1 Gbps & WAN (Scoped Bottleneck)
* **Ý nghĩa:** Tuân thủ **Principle VI**: Lưu lượng nội bộ LAN (`h_hr` $\to$ `h_file`) chạy trên link 1 Gbps không được kích hoạt bẻ nhầm tuyến WAN.
* **Thực thi trên Mininet CLI:**
```bash
# 1. Bơm tải nặng 200 Mbps trong mạng Core LAN (h_hr -> h_file)
mininet> h_hr iperf3 -c 10.0.4.23 -p 5204 -b 200M -t 60 &

# 2. Đồng thời duy trì lưu lượng xuyên WAN bình thường 15 Mbps
mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 15M -t 60 &

# Kiểm tra RTT nội bộ LAN (cực thấp < 2ms)
mininet> h_hr ping -c 10 10.0.4.23
```

---

### 🎯 KỊCH BẢN 6: Thử Thách Micro-Burst & Chống Đảo Tuyến (Route Flapping Stress Test)
* **Ý nghĩa:** Bơm các xung nhịp ngắt quãng (5 giây tải cao, 5 giây nghỉ) để kiểm tra xem hệ thống điều phối có bị dao động bẻ tuyến liên tục (Route Flapping) hay không.
* **Thực thi trên Mininet CLI:**
```bash
# Bắn chuỗi 4 đợt xung 50 Mbps cách nhau 5 giây
mininet> h_traf_a bash -c "for i in {1..4}; do echo '--- Burst $i ---'; iperf3 -c 10.0.4.11 -p 5201 -u -b 50M -t 5; sleep 5; done"
```

---

## 🛠️ CÁCH BẮN TRỰC TIẾP TỪ BASH TERMINAL (NGOÀI MININET CLI)

Nếu bạn không muốn gõ vào con trỏ `mininet>`, bạn có thể mở một **Terminal Linux thông thường** và dùng tiện ích `m` (Mininet exec) hoặc `ip netns exec`:

```bash
# Ví dụ từ Bash Terminal bên ngoài:
# 1. Bắn iPerf3 từ host h_a1
sudo ip netns exec h_a1 iperf3 -c 10.0.4.11 -b 20M -t 30

# 2. Bắn UDP tải nặng từ host h_traf_a
sudo ip netns exec h_traf_a iperf3 -c 10.0.4.11 -u -b 55M -t 20

# 3. Bắn ping đo RTT liên tục
sudo ip netns exec h_a1 ping 10.0.4.11
```
