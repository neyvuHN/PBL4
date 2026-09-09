# PBL4: Hệ Thống Giám Sát Lưu Lượng và Tự Động Điều Phối Tài Nguyên Mạng Dựa Trên Dự Đoán Bằng AI

> **Đồ án PBL4 - Khoa Công Nghệ Thông Tin / Điện Tử Viễn Thông**  
> *AI-Driven Network Traffic Monitoring & Dynamic Resource Orchestration System (SDN + AI)*

---

## 📌 Giới Thiệu Đề Tài

Hệ thống được thiết kế để giải quyết bài toán nghẽn mạng trong môi trường **Software-Defined Networking (SDN)**. Thay vì **chờ đợi nghẽn mạng xảy ra mới xử lý (Reactive)**, hệ thống áp dụng mô hình **AI Dự đoán chuỗi thời gian (Time-Series Forecasting - LSTM/GRU)** để "nhìn thấy trước tương lai 5 giây ($T+5\text{s}$)". Từ đó, hệ thống thực hiện **Điều phối tài nguyên mạng chủ động (Proactive Auto-Orchestration)** giúp duy trì chất lượng dịch vụ (QoS), giảm độ trễ và hạn chế tỷ lệ rơi gói (Packet Loss).

![Dashboard Preview](https://img.shields.io/badge/Status-Prototype%20Ready-brightgreen)
![Next.js](https://img.shields.io/badge/Framework-Next.js%2014-blue)
![TailwindCSS](https://img.shields.io/badge/Style-TailwindCSS-06B6D4)
![TypeScript](https://img.shields.io/badge/Language-TypeScript-3178C6)

---

## 🔥 Các Tính Năng Nổi Bật

1. 🖥️ **Giao Diện Quản Trị Trung Tâm (NOC Control Center Dashboard)**:
   - Phong cách thiết kế Dark Glassmorphism hiện đại, chuyên nghiệp.
   - 4 Thẻ chỉ số KPI thời gian thực: Băng thông hiện tại, AI Dự báo ($T+5\text{s}$), Độ trễ (ms) và Tỷ lệ mất gói (%).

2. 🌐 **Sơ Đồ Mạng Tương Tác Trực Quan (Dynamic SDN Topology Canvas)**:
   - Vẽ trực tiếp Topo mạng gồm các nút: `Host H1, H2 -> Ingress S1 -> Primary S2 / Backup S3 -> Server H3`.
   - Hiệu ứng dòng hạt dữ liệu chuyển động (Flow Particles) linh hoạt theo đường truyền đang hoạt động.

3. 🧠 **Phân Hệ AI Dự Báo Băng Thông ($T+5\text{s}$)**:
   - Phân tích cửa sổ trượt (Sliding Window) để tính toán lưu lượng ở mốc 5 giây tiếp theo.
   - Tự động phát nhấp nháy cảnh báo `SURGE PREDICTED` khi AI phát hiện tải dự báo vượt ngưỡng an toàn ($> 75\text{ Mbps}$).

4. ⚡ **Phân Hệ Tự Động Điều Phối Tài Nguyên (Auto-Orchestration Engine)**:
   - **Auto-Reroute**: Tự động chuyển hướng dòng dữ liệu từ **Primary Path (S1->S2)** sang **Backup Path (S1->S3)** khi AI dự báo nghẽn mạng.
   - **QoS Scaling**: Tự động mở rộng hạn ngạch băng thông đường truyền lên 150 Mbps.
   - **Auto-Normalization**: Tự động khôi phục về tuyến ban đầu sau khi tải hạ nhiệt.

5. 🎛️ **Bảng Giả Lập Kịch Bản Demo**:
   - Nút kích hoạt **Sinh tải đột biến (Traffic Surge ~100 Mbps)** để thử nghiệm tính năng AI.
   - Công tắc chuyển đổi chế độ **AUTO AI** và **MANUAL**.
   - Cửa sổ **Log Console** chuẩn Terminal theo dõi thời gian thực.

---

## 🛠️ Công Nghệ Sử Dụng

- **Frontend & Backend API**: [Next.js 14](https://nextjs.org/) (App Router), React 18, TypeScript.
- **Styling**: TailwindCSS, Glassmorphism Custom Utilities.
- **Data Visualization**: Chart.js, React-Chartjs-2, HTML5 Canvas API.
- **Icons**: Lucide React.
- **Integration Specs**: Mininet, Ryu SDN Controller (OpenFlow 1.3), PyTorch LSTM Model.

---

## 🚀 Hướng Dẫn Cài Đặt & Chạy Demo

### 1. Yêu cầu môi trường
- [Node.js](https://nodejs.org/) v18.0.0 trở lên.
- Git.

### 2. Cài đặt và khởi chạy

```bash
# 1. Clone repository về máy
git clone https://github.com/neyvuHN/PBL4.git

# 2. Truy cập vào thư mục dự án
cd PBL4

# 3. Cài đặt các gói thư viện
npm install

# 4. Khởi chạy server phát triển
npm run dev
```

Mở trình duyệt và truy cập: `http://localhost:3000`

---

## 📘 Hướng Dẫn Đấu Nối Mạng Thật (Mininet + Ryu Controller)

Chi tiết sơ đồ kiến trúc, kịch bản Mininet Python (`topology.py`), mô hình PyTorch LSTM và hướng dẫn đấu nối REST API được trình bày đầy đủ tại tài liệu:

👉 **[REAL_SYSTEM_INTEGRATION_GUIDE.md](./REAL_SYSTEM_INTEGRATION_GUIDE.md)**

---

## 📝 Kịch Bản Trình Chiếu Demo (Dành cho Báo cáo)

1. **Trạng thái ban đầu**: Mở trang web, hệ thống chạy lưu lượng bình thường (~25 Mbps), tuyến đường hiển thị `PRIMARY PATH (S1->S2)`.
2. **Kích hoạt sự cố**: Nhấn nút **"BẬT TẢI ĐỘT BIẾN (TRAFFIC SURGE)"** trên Bảng điều khiển.
3. **Quan sát AI**: Đường nét đứt màu tím (AI Dự báo $T+5\text{s}$) vọt lên trước và cảnh báo nghẽn tải.
4. **Quan sát Điều phối**:
   - Hệ thống tự động chuyển sang `POLICY: REROUTE`.
   - Trên sơ đồ mạng Canvas, dòng hạt chuyển động bẻ hướng chảy qua **Switch S3 (Nhánh màu vàng)**.
   - Tỷ lệ rơi gói (Packet Loss) giữ ở mức tối ưu $0.1\%$.
   - Nhật ký Log Console xuất hiện dòng thông báo màu vàng: `[ORCHESTRATE] Auto-Rerouted Flow S1->S3`.
