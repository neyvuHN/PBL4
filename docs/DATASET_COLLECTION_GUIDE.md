# HƯỚNG DẪN CHI TIẾT THU THẬP TẬP DỮ LIỆU (DATASET COLLECTION GUIDE)
## PBL4: AI-based Network Traffic Monitoring and Resource Orchestration

Tài liệu này hướng dẫn chi tiết từng bước (Step-by-step) để bạn thu thập tập dữ liệu ~5.000 dòng phục vụ huấn luyện mô hình Deep Learning GRU một cách chuyên nghiệp và dễ dàng nhất.

Toàn bộ quy trình chỉ cần sử dụng **2 Terminal song song**.

---

### BƯỚC 0: DỌN DẸP MÔI TRƯỜNG TRƯỚC KHI BẮT ĐẦU
Trước khi chạy, hãy đảm bảo hệ thống không bị kẹt tiến trình mạng cũ nào:
```bash
make clean-all
```

---

### BƯỚC 1: KHỞI ĐỘNG RYU CONTROLLER (TERMINAL 1)
Mở **Terminal 1**, chuyển vào thư mục dự án và chạy:
```bash
make ryu
```
> [!NOTE]
> * Đây là "bộ não" SDN. Hãy **giữ nguyên Terminal 1 này chạy liên tục xuyên suốt buổi làm việc**, không cần tắt hay đụng vào nữa.
> * Khi thấy thông báo `instantiating app...` và lắng nghe cổng 8080/6653 là Ryu đã sẵn sàng!

---

### BƯỚC 2: TIẾN HÀNH THU THẬP DỮ LIỆU CÁC KỊCH BẢN (TERMINAL 2)
Mở **Terminal 2**, chuyển vào thư mục dự án. Nhờ kiến trúc **Master Orchestrator**, mỗi lệnh dưới đây sẽ **tự động bật Mininet, chạy kịch bản, thu thập dữ liệu từng giây vào CSV, và tự tắt dọn dẹp sạch sẽ**.

> [!IMPORTANT]
> **BẮT BUỘC DÙNG `sudo`**: Mininet tạo card mạng ảo và OVS Switches nên cần quyền root. Hãy dùng tiền tố **`sudo make collect-*`** (nhập mật khẩu sudo của máy khi được hỏi ở lần đầu). Nếu không có `sudo`, Mininet sẽ bị chặn ngầm và dữ liệu `tx_bytes`/`rx_bytes` sẽ bị bằng 0!

Để đạt được khoảng **$5.000 \sim 6.000$ dòng**, bạn chỉ cần chạy lần lượt theo các đợt Seed dưới đây:

#### 🟢 Đợt 1: Seed mặc định (Seed 42)
*(Mỗi kịch bản mất khoảng 2 phút)*
```bash
sudo make collect-1
sudo make collect-2
sudo make collect-3
sudo make collect-4
sudo make collect-5
```
*(Sau đợt 1, bạn đã có ~660 dòng dữ liệu)*

---

#### 🔵 Đợt 2: Đổi sang Seed 100
```bash
sudo make collect-1 SEED=100
sudo make collect-2 SEED=100
sudo make collect-3 SEED=100
sudo make collect-4 SEED=100
sudo make collect-5 SEED=100
```
*(Sau đợt 2, bạn tích lũy được ~1.320 dòng)*

---

#### 🟡 Đợt 3: Đổi sang Seed 2024
```bash
sudo make collect-1 SEED=2024
sudo make collect-2 SEED=2024
sudo make collect-3 SEED=2024
sudo make collect-4 SEED=2024
sudo make collect-5 SEED=2024
```
*(Sau đợt 3, bạn tích lũy được ~1.980 dòng)*

---

#### 🟣 Đợt 4: Đổi sang Seed 777
```bash
sudo make collect-1 SEED=777
sudo make collect-2 SEED=777
sudo make collect-3 SEED=777
sudo make collect-4 SEED=777
sudo make collect-5 SEED=777
```

---

#### 🔴 Đợt 5: Đổi sang Seed 999 (Dành riêng làm tập Test độc lập)
```bash
sudo make collect-1 SEED=999
sudo make collect-2 SEED=999
sudo make collect-3 SEED=999
sudo make collect-4 SEED=999
sudo make collect-5 SEED=999
```

> [!TIP]
> Bạn có thể chạy bao nhiêu đợt tùy thích. Nếu có ít thời gian, bạn chạy **3 đợt đầu** là đã có đủ dữ liệu để mô hình GRU học rất tốt rồi!

---

### BƯỚC 3: TIỀN XỬ LÝ & GỘP TẤT CẢ VÀO FILE DATASET CHUẨN (TERMINAL 2)
Sau khi thu thập xong các kịch bản, bạn chỉ cần gõ đúng **1 lệnh duy nhất**:
```bash
make preprocess
```

Hệ thống sẽ tự động:
1. Quét toàn bộ các file `dataset_scenario_*_seed*.csv` trong thư mục `data/raw/`.
2. Tính toán vi phân lưu lượng `throughput_mbps`, `utilization`, `latency_ms`, `packet_loss_pct`, và nhãn `is_congested`.
3. Ghép nối chuẩn xác và lưu vào file duy nhất: **`data/processed/traffic_dataset.csv`**.

---

### BƯỚC 4: KIỂM TRA THÀNH QUẢ
Xem số lượng dòng dữ liệu đã gộp được:
```bash
wc -l data/processed/traffic_dataset.csv
```
Xem 10 dòng đầu tiên của tập dữ liệu đã sẵn sàng cho AI:
```bash
head -n 10 data/processed/traffic_dataset.csv
```

---

### Xử lý sự cố nhanh (Nếu có):
* **Nếu bạn lỡ bấm `Ctrl+C` giữa chừng**: Hệ thống đã được lập trình để tự động dọn dẹp. Nhưng nếu cẩn thận, bạn có thể gõ `make clean-all` rồi chạy lại kịch bản đó.
* **Nếu Terminal báo quyền `sudo`**: Nhập mật khẩu sudo của máy bạn (nếu được hỏi) khi Mininet khởi tạo card mạng ảo.
