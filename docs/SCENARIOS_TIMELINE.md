# Timeline 5 Kịch Bản (Giây nào truyền bao nhiêu, từ đâu tới đâu)

> Tất cả các luồng nền (`normal_workload`) đều chạy liên tục từ `t = 0s` đến hết kịch bản (`total_duration_sec`), mức `± jitter` được lấy ngẫu nhiên 1 lần lúc bắt đầu theo `seed`.

---

## Kịch bản 1: `scenario_1_normal_traffic` (Tổng: 75s)

| Giây | Nguồn | Đích | Giao thức : Port | Lưu lượng |
| :--- | :--- | :--- | :--- | :--- |
| `0s -> 75s` | `h_a1` (Employee A1, `10.0.5.10`) | `h_web1` (Web Server 1, `10.0.4.11`) | TCP : 5201 | **10.0 Mbps** (`±1.5`) |
| `0s -> 75s` | `h_b1` (Employee B1, `10.0.6.10`) | `h_erp` (ERP Server, `10.0.4.22`) | TCP : 5201 | **10.0 Mbps** (`±1.5`) |
| `0s -> 75s` | `ext_usr` (External User, `10.0.1.10`) | `h_web1` (Web Server 1, `10.0.4.11`) | TCP : 5202 | **12.0 Mbps** (`±2.0`) |
| `0s -> 75s` | `h_it` (IT Workstation, `10.0.3.30`) | `h_cloud` (Cloud Service, `10.0.1.30`) | TCP : 5201 | **12.0 Mbps** (`±2.0`) |

**Tóm tắt theo mốc giây:**
- **`0s -> 75s`**: Chạy đều 4 luồng trên suốt 75s (qua WAN ~20 Mbps, DMZ/Cloud ~24 Mbps). Kết thúc ở `75s`.

---

## Kịch bản 2: `scenario_2_peak_hours` (Tổng: 100s)

| Giây | Nguồn | Đích | Giao thức : Port | Lưu lượng |
| :--- | :--- | :--- | :--- | :--- |
| `0s -> 100s` | `h_a1` (Employee A1) | `h_web1` (`10.0.4.11`) | TCP : 5201 | **10.0 Mbps** (`±1.0`) |
| `0s -> 100s` | `h_b1` (Employee B1) | `h_erp` (`10.0.4.22`) | TCP : 5201 | **12.0 Mbps** (`±1.0`) |
| `25s -> 70s` | `h_a2` (Employee A2) | `h_app` (`10.0.4.13`) | UDP : 5201 | **11.0 Mbps** |
| `30s -> 70s` | `h_web1` (Web Server 1) | `h_a1` (`10.0.5.10`) | TCP : 5201 | **12.0 Mbps** |
| `35s -> 70s` | `h_it` (IT Workstation) | `h_cloud` (`10.0.1.30`) | UDP : 5201 | **12.0 Mbps** |
| `35s -> 70s` | `h_b2` (Employee B2) | `h_app` (`10.0.4.13`) | UDP : 5202 | **14.0 Mbps** |

**Tóm tắt theo mốc giây:**
- **`0s -> 25s`**: 2 luồng nền `h_a1 -> h_web1` (10M) + `h_b1 -> h_erp` (12M) → Tổng WAN **~22 Mbps**.
- **`25s -> 30s`**: Bật thêm `h_a2 -> h_app` (11M) → Tổng WAN **~33 Mbps**.
- **`30s -> 35s`**: Bật thêm chiều về `h_web1 -> h_a1` (12M) → Chiều đi WAN **~33 Mbps**, chiều về **~12 Mbps**.
- **`35s -> 70s`**: Bật thêm `h_it -> h_cloud` (12M, DMZ) và `h_b2 -> h_app` (14M, WAN) → Tổng chiều đi WAN **~47 Mbps** (vượt ngưỡng 42.5M của `WAN2`).
- **`70s -> 100s`**: Dừng cả 4 luồng burst, chỉ còn 2 luồng nền **~22 Mbps** đến hết `100s`.

---

## Kịch bản 3: `scenario_3_network_congestion` (Tổng: 165s)

| Giây | Nguồn | Đích | Giao thức : Port | Lưu lượng |
| :--- | :--- | :--- | :--- | :--- |
| `0s -> 165s` | `h_a1` (Employee A1) | `h_web1` (`10.0.4.11`) | TCP : 5201 | **10.0 Mbps** (`±1.0`) |
| `0s -> 165s` | `h_b1` (Employee B1) | `h_erp` (`10.0.4.22`) | TCP : 5201 | **10.0 Mbps** (`±1.0`) |
| `25s -> 75s` | `h_traf_a` (TrafGen A) | `h_app` (`10.0.4.13`) | UDP : 5201 | **50.0 Mbps** |
| `28s -> 115s` | `h_traf_b` (TrafGen B) | `h_fileser` (`10.0.4.23`) | UDP : 5201 | **45.0 Mbps** |
| `45s -> 75s` | `h_a2` (Employee A2) | `h_app` (`10.0.4.13`) | UDP : 5202 | **15.0 Mbps** |
| `45s -> 75s` | `h_b2` (Employee B2) | `h_fileser` (`10.0.4.23`) | UDP : 5202 | **15.0 Mbps** |

**Tóm tắt theo mốc giây:**
- **`0s -> 25s`**: 2 luồng nền `h_a1 -> h_web1` (10M) + `h_b1 -> h_erp` (10M) → Tổng WAN **~20 Mbps**.
- **`25s -> 28s`**: Bật `h_traf_a -> h_app` (50M) → Tổng cầu WAN **~70 Mbps**.
- **`28s -> 45s`**: Bật thêm `h_traf_b -> h_fileser` (45M) → Tổng cầu WAN **~115 Mbps** (`WAN2` scale lên `150M` và xanh ở ~76.7%).
- **`45s -> 75s`**: Bật thêm `h_a2 -> h_app` (15M) + `h_b2 -> h_fileser` (15M) → Tổng cầu WAN **~145 Mbps** (Branch A `75M`, Branch B `70M` dưới ngưỡng `85M` của access `100M`; `WAN2 150M` nghẽn lại → bẻ `50M` sang `WAN1 20M` → `WAN1` nghẽn → scale tiếp `WAN1` lên `100M`).
- **`75s -> 115s`**: Tắt 3 luồng (`50M, 15M, 15M`), chỉ giữ `45M + nền 20M` = **~65 Mbps** trên `WAN2`; `WAN1` về `0M` → `RESTORE` về `WAN2` (~76s) → đủ 30s giữ tải thấp (`t ≈ 106s`): **`SCALE_DOWN` riêng `WAN1` (`100M -> 20M`)**, còn `WAN2` vẫn giữ `150M`.
- **`115s -> 165s`**: Tắt nốt `45M`, còn nền **~20 Mbps** (`< 30M`) → đủ 30s (`t ≈ 146s-150s`): **`SCALE_DOWN` tiếp `WAN2` (`150M -> 50M`)**, giữ ổn định tới hết `165s`.

---

## Kịch bản 4: `scenario_4_link_failure` (Tổng: 100s)

| Giây | Loại / Nguồn | Đích / Đối tượng | Giao thức : Port | Lưu lượng / Hành động |
| :--- | :--- | :--- | :--- | :--- |
| `0s -> 100s` | `h_a1` (Employee A1) | `h_web1` (`10.0.4.11`) | TCP : 5201 | **12.0 Mbps** (`±1.5`) |
| `0s -> 100s` | `h_a2` (Employee A2) | `h_app` (`10.0.4.13`) | UDP : 5201 | **5.0 Mbps** (`±0.5`) |
| `0s -> 100s` | `h_b1` (Employee B1) | `h_erp` (`10.0.4.22`) | TCP : 5201 | **10.0 Mbps** (`±1.5`) |
| `t = 30s` | Sự kiện đứt link | `s12 <-> s16` (`Edge SW A` ↔ `WAN2`) | — | **DOWN** (ngắt link vật lý) |
| `t = 70s` | Sự kiện nối link | `s12 <-> s16` (`Edge SW A` ↔ `WAN2`) | — | **UP** (khôi phục link vật lý) |

**Tóm tắt theo mốc giây:**
- **`0s -> 30s`**: Chạy đều 3 luồng nền (`12M` + `5M` + `10M`) → Tổng WAN **~27 Mbps**.
- **`t = 30s`**: Ngắt link `s12 <-> s16`. Nhánh A (`12M + 5M = 17M`) chuyển đường, nhánh B (`10M`) giữ nguyên.
- **`30s -> 70s`**: Tiếp tục chạy cả 3 luồng (~27 Mbps) trong lúc `s12 <-> s16` đang `DOWN`.
- **`t = 70s`**: Khôi phục link `s12 <-> s16` về `UP`.
- **`70s -> 100s`**: Tiếp tục chạy cả 3 luồng (~27 Mbps) đến hết `100s`.

---

## Kịch bản 5: `scenario_5_ai_rerouting_benchmark` (Tổng: 235s)

| Giây | Loại / Nguồn | Đích / Đối tượng | Giao thức : Port | Lưu lượng / Hành động |
| :--- | :--- | :--- | :--- | :--- |
| `0s -> 235s` | `h_a1` (Employee A1) | `h_web1` (`10.0.4.11`) | TCP : 5201 | **12.0 Mbps** (`±1.5`) |
| `0s -> 235s` | `h_b1` (Employee B1) | `h_erp` (`10.0.4.22`) | TCP : 5201 | **8.0 Mbps** (`±1.0`) |
| `25s -> 65s` | `h_a2` (Employee A2) | `h_app` (`10.0.4.13`) | UDP : 5201 | **15.0 Mbps** |
| `32s -> 65s` | `h_traf_a` (TrafGen A) | `h_fileser` (`10.0.4.23`) | UDP : 5201 | **30.0 Mbps** |
| `95s -> 145s` | `h_traf_a` (TrafGen A) | `h_app` (`10.0.4.13`) | UDP : 5202 | **50.0 Mbps** |
| `98s -> 185s` | `h_traf_b` (TrafGen B) | `h_fileser` (`10.0.4.23`) | UDP : 5202 | **45.0 Mbps** |
| `115s -> 145s` | `h_a2` (Employee A2) | `h_app` (`10.0.4.13`) | UDP : 5203 | **13.0 Mbps** |
| `115s -> 145s` | `h_b2` (Employee B2) | `h_fileser` (`10.0.4.23`) | UDP : 5203 | **17.0 Mbps** |

**Tóm tắt theo mốc giây:**
- **`0s -> 25s`**: 2 luồng nền `h_a1 -> h_web1` (12M) + `h_b1 -> h_erp` (8M) → Tổng WAN **~20 Mbps**.
- **`25s -> 32s`**: Bật `h_a2 -> h_app` (15M) → Tổng WAN **~35 Mbps**.
- **`32s -> 65s`**: Bật thêm `h_traf_a -> h_fileser` (30M) → Tổng WAN **~65 Mbps** (bẻ tuyến sang `WAN1`, không cần scale).
- **`65s -> 95s`**: Dừng 2 burst đợt 1, quay lại nền **~20 Mbps** (`RESTORE` về `WAN2`).
- **`95s -> 98s`**: Bật `h_traf_a -> h_app` (50M) → Tổng cầu WAN **~70 Mbps**.
- **`98s -> 115s`**: Bật thêm `h_traf_b -> h_fileser` (45M) → Tổng cầu WAN **~115 Mbps** (`WAN2` scale lên `150M` và xanh ở ~76.7%).
- **`115s -> 145s`**: Bật thêm `h_a2 -> h_app` (13M) + `h_b2 -> h_fileser` (17M) → Tổng cầu WAN **~145 Mbps** (Branch A `75M`, Branch B `70M` < `85M` trên access `100M`; `WAN2 150M` nghẽn lại → bẻ `50M` sang `WAN1` → scale tiếp `WAN1` lên `100M`).
- **`145s -> 185s`**: Tắt `50M, 13M, 17M`, giữ `45M + nền 20M` = **~65 Mbps** trên `WAN2`, `WAN1` về `0M` → đủ 30s (`t ≈ 176s`): **`SCALE_DOWN` riêng `WAN1` (`100M -> 20M`)**, còn `WAN2` vẫn giữ `150M`.
- **`185s -> 235s`**: Tắt nốt `45M`, còn nền **~20 Mbps** (`< 30M`) → đủ 30s (`t ≈ 216s-220s`): **`SCALE_DOWN` tiếp `WAN2` (`150M -> 50M`)**, giữ ổn định tới hết `235s`.
