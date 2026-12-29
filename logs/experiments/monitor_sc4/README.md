# Evaluation Pointer — `monitor_sc4`

Xem báo cáo phân tích & số liệu đã trích xuất sẵn tại [`docs/MONITORING_SC4_EVALUATION.md`](../../../docs/MONITORING_SC4_EVALUATION.md) (tránh quét lại toàn bộ log thô).

Tóm tắt nhanh:
- **Metric 3 (`T_detect`):** `67.2 ms` từ lúc tiêm ngắt `s12 <-> s16` (`38.4 ms` từ lúc Mininet hoàn tất cắt link) `< 100 ms`.
- **`ping.log` failover:** `52.4 ms` (trước đứt) $\to$ `90.9 ms` (khi đứt `30–70s`) $\to$ `50.7 ms` (khi nối lại `70–100s`); `201/202` replies.
- **VoIP UDP (`iperf`):** jitter `0.979 ms`, loss `97/42,731` (`0.23%`).
- **Lưu ý kỹ thuật:** xem mục 3 trong `docs/MONITORING_SC4_EVALUATION.md` về `latency_ms` (`3,666 ms` probe vs `90.9 ms` ping), `SCALE_UP` tuyến `15`, và `active_path_id` chưa sync lại `16` sau `t=70s`.
