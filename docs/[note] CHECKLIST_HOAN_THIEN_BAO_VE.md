# [NOTE] Checklist Hoàn Thiện Thực Nghiệm & Chuẩn Bị Bảo Vệ Đồ Án

> File ghi chú nhắc việc trước khi nghiệm thu / bảo vệ đồ án. Mọi phiên AI hỗ trợ sau này khi kiểm tra mức độ hoàn thiện dự án cần đối chiếu và nhắc lại các mục `[ ]` dưới đây.

---

## 1. Ưu tiên số 1 — Chứng minh bằng số liệu đối chứng thực nghiệm live

- [ ] **Chạy thực nghiệm đối chứng cả 4 chế độ (`Case 0`, `Case 1`, `Case 2`, `Case 3`) trên Mininet + Ryu + Backend + UI:**
  - Chạy `scenarios/scenario_5_ai_rerouting_benchmark.yaml` (cùng `seed=42`) qua lần lượt 4 chế độ:
    1. `BASELINE_0` (Case 0 — Static Dijkstra / OSPF)
    2. `BASELINE_1` (Case 1 — Reactive Cost Steering theo tải hiện tại)
    3. `AUTO_AI_STEER` (Case 2 — Proactive AI-SDN Steering theo GRU `T+2s`)
    4. `AUTO_AI_SCALE` / `AUTO_AI` (Case 3 — Proactive AI Steering + Dynamic Bandwidth Scaling)
  - **Bổ sung hoặc chạy thêm 1 kịch bản tải tăng dốc theo dạng ramp** (tăng dần đều thay vì chỉ step-burst tức thời) để chứng minh rõ lợi thế dự báo sớm `T+2s` của mô hình GRU trước khi đường tải thực tế chạm ngưỡng nghẽn so với Reactive (`Case 1`).
  - Dùng nút **Export CSV** trên biểu đồ `TrafficChart` ở Web NOC để xuất dữ liệu thật cho từng Case, tổng hợp thành bảng và biểu đồ so sánh đưa vào báo cáo/slide:
    - Thời gian mạng bị nghẽn (`>= 85%` utilization)
    - Tỷ lệ mất gói (`Packet Loss %`) & Độ trễ (`RTT` trung bình / P95)
    - Thời điểm/độ trễ phản ứng bẻ tuyến & số lần chuyển tuyến (kiểm tra route-flapping)
    - Chi phí mở rộng băng thông ước tính (`VNĐ/Mbps` khi kích hoạt `SCALE_UP` ở Case 3)

---

## 2. Các hạng mục nghiệm thu thực tế & demo kỹ thuật khác

- [ ] **Hoàn tất nghiệm thu live Spec-Kit còn mở:**
  - `specs/001-noc-frontend-rebuild/tasks.md` (`T033`): chạy 4 kịch bản A, B, C, D trong `quickstart.md` với FastAPI + Ryu + Mininet và kiểm tra độ mượt pan/zoom/drag trên topology `>= 35` nodes / `>= 50` links.
  - `specs/002-dynamic-bandwidth-scaling/tasks.md` (`T025`): xác thực live `SCALE_UP` ở Wave 2 và `SCALE_DOWN` tự động sau `30.0s` cooldown dưới `60%` baseline.
- [ ] **Chuẩn bị kịch bản demo tính Topology-Agnostic (điểm cộng lớn khi bảo vệ):**
  - Chuẩn bị sẵn 1 file metadata topology thay thế (ví dụ Leaf-Spine hoặc Mesh) để đổi `TOPOLOGY_METADATA_PATH` và chứng minh hệ thống tự thích nghi từ Mininet, Ryu, AI Policy đến Web NOC mà không sửa 1 dòng code nào.
- [ ] **Kiểm tra trạng thái các lỗi tooling/test phụ (nếu cần chạy full CI):**
  - Cài `httpx` trong `.venv` nếu chạy nhóm `tests/e2e_layer2/` dùng `TestClient` (`test_e2e_01`, `test_e2e_02`, `test_e2e_06`, `test_layer2_independent_acceptance.py`).
  - Cài `eslint` + `eslint-config-next` trong `frontend/` nếu cần chạy `npm run lint` tự động.
