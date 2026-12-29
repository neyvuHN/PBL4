# Ghi chú Đánh giá Tầng Giám sát & Failover (`monitor_sc4`)

> **Mục đích file:** Tóm tắt sẵn toàn bộ số liệu và phát hiện kỹ thuật từ phiên đo [`logs/experiments/monitor_sc4/`](../logs/experiments/monitor_sc4/) (chạy `scenario_4_link_failure.yaml`, `seed=100`, chế độ `AUTO_AI_SCALE`) để thành viên nhóm và AI sử dụng trực tiếp khi tổng hợp báo cáo/notebook mà **không cần quét lại toàn bộ file log thô**.

---

## 1. Dữ liệu đã thu thập trong `logs/experiments/monitor_sc4/`

- `telemetry.csv`: `490` dòng (`140` mẫu active, chu kỳ `0.5s`)
- `port_events.json`: `6` sự kiện `OFPT_PORT_STATUS` từ Ryu
- `link_events.json`: `2` sự kiện tiêm ngắt/nối liên kết từ Mininet (`t=30s` DOWN, `t=70s` UP)
- `ping.log`: `203` dòng (`201` reply hợp lệ, `h_a1 -> 10.0.4.11`, chu kỳ `0.5s`)
- `iperf/`: `001_branch_a_critical_web.log` (`10.9 Mbps` TCP), `002_branch_a_voip_stream.log` (`4.95 Mbps` UDP), `003_branch_b_erp_session.log` (`10.8 Mbps` TCP)
- `backend.log`, `ryu.log`, `sdn-telemetry-history-2026-12-26T18-31-53.csv` (UI Export)

---

## 2. Kết quả định lượng đạt chuẩn (Giám sát & Chất lượng đầu cuối)

### 2.1. Metric 3 — Thời gian phát hiện sự cố đứt cáp ($T_\text{detect} < 100\text{ ms}$)

| Sự kiện | Nguồn | Mốc thời gian (epoch) | Độ trễ phát hiện ($T_\text{detect}$) |
|---|---|---:|---|
| Ngắt `s12 <-> s16` (`t=30s`) | `link_events.json` (`injected` / `completed`) | `1798309817.760884` / `.789706` | — |
| `s12-eth3` báo `DOWN` | `port_events.json` (`OFPT_PORT_STATUS`) | `1798309817.8280725` | **`67.2 ms`** *(từ completed: **`38.4 ms`**)* |
| `s16-eth1` báo `DOWN` | `port_events.json` (`OFPT_PORT_STATUS`) | `1798309817.8744497` | `113.6 ms` *(từ completed: `84.7 ms`)* |
| Nối lại `s12 <-> s16` (`t=70s`) | `link_events.json` (`injected` / `completed`) | `1798309857.831003` / `.863925` | — |
| `s12-eth3` báo `UP` | `port_events.json` (`OFPT_PORT_STATUS`) | `1798309857.9362855` | `105.3 ms` *(từ completed: **`72.4 ms`**)* |

**Kết luận:** Phản ứng phát hiện đứt cáp tại cổng `s12-eth3` đạt **`67.2 ms`** (tính từ khi Mininet thực thi xong `net.configLinkStatus` là **`38.4 ms`**), đạt chuẩn `< 100 ms`.

### 2.2. Đối chứng RTT & Mất gói đầu cuối (`ping.log` & `iperf/*.log`)

| Giai đoạn | Path thực tế (`ping`) | `ping.log` RTT (median / min–max) | `telemetry.csv` `latency_ms` (median / min–max) |
|---|---|---|---|
| Trước đứt cáp (`0–30s`, `59` mẫu) | Path `16` (WAN2) | **`52.4 ms`** (`49.1 – 153.0 ms`) | `87.0 ms` (`77.8 – 117.9 ms`) |
| Đứt cáp `s12-s16` (`30–70s`, `46` mẫu) | Path `15` (WAN1) | **`90.9 ms`** (`88.6 – 137.0 ms`) | `3,666.4 ms` (`56.1 – 3,667.8 ms`) *(xem mục 3)* |
| Nối lại cáp (`70–100s`, `35` mẫu) | Quay về `16` (`ping`) | **`50.7 ms`** (`48.9 – 127.0 ms`) | `1,114.8 ms` (`748.0 – 7,325.3 ms`) *(xem mục 3)* |

- **Luồng VoIP UDP (`002_branch_a_voip_stream.log`):** `4.95 Mbps`, jitter **`0.979 ms`**, mất **`97 / 42,731` gói (`0.23%`)** suốt `100s` (kể cả lúc đứt cáp).
- **Hai luồng TCP (`001_branch_a_critical_web.log`, `003_branch_b_erp_session.log`):** hoàn tất trọn `100.6s`, không rớt phiên.

---

## 3. Ba điểm bất thường kỹ thuật cần lưu ý khi phân tích

1. **Độ trễ `latency_ms` của Ryu Active Probe (`3,666 – 7,325 ms`) lệch lớn so với `ping.log` (`50.7 – 90.9 ms`) sau `t=30s`:**
   - Trong [`backend.log`](../logs/experiments/monitor_sc4/backend.log), có nhiều chu kỳ `poll_once()` kéo dài **`1.24s – 2.54s`** (`> 0.50s`), kèm spike counter `74.11 Mbps` ngay sau chuyển port (`18:30:27`), làm Active Probe trên link bị kéo vọt trong cửa sổ trung bình trượt (`60s`), trong khi `ping.log` đầu cuối chứng minh lưu lượng thực tế chỉ ở mức `50.7 – 90.9 ms`.
2. **Kích hoạt `SCALE_UP` tuyến `15` (`20 -> 100 Mbps`) ngoài dự kiến sau đứt cáp:**
   - Lúc `dt=+1.50s` sau khi ngắt `s12-s16`, băng thông đọc được (`25.65 Mbps`, và đỉnh `74.11 Mbps`) vượt `20 Mbps` của Path `15` nên `AUTO_AI_SCALE` tự nâng Path `15` lên `100 Mbps` (sau đó ở `18:31:59` tự `SCALE_DOWN` về `20.0 Mbps` đúng cooldown).
3. **Sau `t=70s` nối lại `s12-s16`, dữ liệu thực đã về Path `16` nhưng Backend vẫn hiển thị `active_path_id = 15`:**
   - Bằng chứng: `ping.log` hạ ngay từ `90.9 ms` về `50.7 ms` sau `t=70s`, cho thấy OpenFlow/Ryu đã chuyển tiếp lại qua tuyến nhanh `16`; tuy nhiên `telemetry.csv` giai đoạn `70–100s` vẫn giữ `active_path_id = 15` (cần lưu ý hoặc kiểm tra đồng bộ `active_path_id` sau link-up nếu muốn hoàn thiện thêm).
