# Hướng Dẫn Tạo Clients Ảo (10 / 100 / 1000), Kết Nối 2 Bên & Giải Thích Kết Quả

Tài liệu này tổng hợp các bước kết nối giữa **Máy Center/Server (Huyền - `192.168.137.137`)** và **Máy Client (Trinh - Ubuntu)**, 3 kịch bản tạo tải (**10 / 100 / 1000 clients ảo**), và giải thích ý nghĩa các kết quả xuất ra trên terminal.

---

## Phần 1: Cách kết nối 2 bên

### 1.1. Trên Máy Center/Server (Huyền - `192.168.137.137`)
Mở Terminal trên máy đang giữ IP `192.168.137.137` và bật dịch vụ tương ứng với kịch bản test:
* **Nếu test tải file HTTP (cổng `9001`):**
  Đứng tại thư mục chứa file `test_500MB.bin`, mở HTTP server trên cổng `9001`.
* **Nếu test bơm tải bằng `iperf3` (cổng `5201`):**
  ```bash
  iperf3 -s
  ```
* *(Nếu bị firewall chặn kết nối từ máy khác, tắt tạm firewall trên Ubuntu: `sudo ufw disable`).*

### 1.2. Trên Máy Client (Trinh - Ubuntu)
Kiểm tra kết nối tới máy Huyền trước khi chạy các kịch bản:
```bash
# 1. Kiểm tra thông mạng Wi-Fi
ping -c 3 192.168.137.137

# 2. Kiểm tra file trên HTTP server (nếu dùng curl)
curl -I http://192.168.137.137:9001/test_500MB.bin
```

---

## Phần 2: 3 Kịch bản tạo Clients ảo chạy song song

> **Lưu ý trước khi chạy:** Nếu đang có các tiến trình `curl` cũ chạy ngầm, hãy dừng sạch trước khi chuyển kịch bản bằng lệnh: `pkill curl`

### Kịch bản 1: 10 Clients ảo (Tải nhẹ – trung bình)
* **Tải 1 lần:**
  ```bash
  for i in {1..10}; do curl -s -o /dev/null http://192.168.137.137:9001/test_500MB.bin & done
  ```
* **Chạy lặp liên tục (giữ biểu đồ ổn định lúc demo):**
  ```bash
  for i in {1..10}; do (while true; do curl -s -o /dev/null http://192.168.137.137:9001/test_500MB.bin; done) & done
  ```
* **Hoặc dùng `iperf3` (10 luồng TCP):**
  ```bash
  iperf3 -c 192.168.137.137 -t 30 -P 10
  ```

### Kịch bản 2: 100 Clients ảo (Tải cao – bắt đầu ép băng thông)
* **Tải 1 lần:**
  ```bash
  for i in {1..100}; do curl -s -o /dev/null http://192.168.137.137:9001/test_500MB.bin & done
  ```
* **Chạy lặp liên tục:**
  ```bash
  for i in {1..100}; do (while true; do curl -s -o /dev/null http://192.168.137.137:9001/test_500MB.bin; done) & done
  ```
* **Hoặc dùng `iperf3` (100 luồng TCP):**
  ```bash
  iperf3 -c 192.168.137.137 -t 30 -P 100
  ```

### Kịch bản 3: 1000 Clients ảo (Tải cực đại – Stress Test)
* Tăng giới hạn số kết nối đồng thời của hệ điều hành trước khi chạy:
  ```bash
  ulimit -n 4096
  ```
* **Chạy 1000 clients tải 1 lần:**
  ```bash
  for i in {1..1000}; do curl -s -o /dev/null http://192.168.137.137:9001/test_500MB.bin & done
  ```
* **Hoặc xả tải UDP ép nghẽn ngay lập tức (nhẹ CPU hơn 1000 tiến trình `curl`):**
  ```bash
  iperf3 -c 192.168.137.137 -u -b 150M -t 30
  ```

### Lệnh kiểm tra & Dừng tất cả Clients
```bash
ps aux | grep curl | wc -l   # Đếm số tiến trình curl đang chạy
pkill curl                   # Dừng toàn bộ clients curl
```

---

## Phần 3: Giải thích các kết quả xuất ra

### 3.1. Kết quả kiểm tra `curl -I`
```text
HTTP/1.1 200 OK
content-length: 524288000
```
* **`HTTP/1.1 200 OK`**: Kết nối thành công, tìm thấy file. *(Nếu hiện `404 Not Found` là sai tên file/thư mục; nếu hiện `Exit 7` là không kết nối được tới IP/cổng của Huyền)*.
* **`content-length: 524288000`**: Kích thước file đúng 500 MB (524,288,000 bytes).

### 3.2. Kết quả khi chạy nhiều clients `curl`
```text
[61] Running   curl -s -o /dev/null http://192.168.137.137:9001/test_500MB.bin &
...
[70]+ Running  curl -s -o /dev/null http://192.168.137.137:9001/test_500MB.bin &
```
* **`Running`**: Tiến trình đang chạy ngầm và kéo dữ liệu từ máy Huyền.
* **`Done`**: Tiến trình đã tải xong 500 MB.
* **Lưu ý ổ cứng**: Tham số `-o /dev/null` giúp xả bỏ dữ liệu ngay sau khi tải xong, nên **máy bạn không bị tốn dung lượng ổ cứng** dù chạy 10, 100 hay 1000 clients.

### 3.3. Giải thích sự khác nhau giữa 10 / 100 / 1000 Clients
* **Về băng thông & thời gian tải:** `curl` chạy trên **TCP**, nên dù tăng từ 10 lên 100 hay 1000 clients, tổng tốc độ vẫn bị giới hạn bởi trần Wi-Fi. TCP sẽ tự chia đều băng thông cho các clients (ví dụ 100 Mbps chia 1000 clients ≈ `0.1 Mbps`/client), làm thời gian tải kéo dài ra.
* **Về áp lực hệ thống:**
  * **10 clients**: Máy chạy nhẹ, đủ để thấy lưu lượng tăng trên biểu đồ.
  * **100 clients**: Tạo nhiều kết nối TCP song song, dễ đẩy băng thông chạm trần Wi-Fi.
  * **1000 clients**: Gây áp lực lớn lên cả **CPU/RAM của máy Client** lẫn **HTTP server của Huyền** (có thể xuất hiện lỗi từ chối kết nối hoặc timeout nếu server không chịu nổi).
* **Cách tính xem có nghẽn hay không:**
  $$\text{Utilization (\%)} = \frac{\text{Lưu lượng thực tế (Mbps)}}{\text{Băng thông cấu hình (Mbps)}} \times 100\%$$
  Hệ thống chỉ cảnh báo nghẽn khi **Utilization vượt ngưỡng (thường > 75% – 80%)**.
