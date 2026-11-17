# BÁO CÁO TOÀN DIỆN: RÀ SOÁT VÀ KIỂM TOÁN CÁC ĐOẠN CODE NUỐT LỖI IM LẶNG (`except: pass` & Silent Fallback)

> **Ngày thực hiện:** 16/11/2026  
> **Phạm vi kiểm toán:** Toàn bộ mã nguồn Python dự án PBL4 (`controller/`, `backend_ai/`, `network/`, `tests/`)  
> **Cơ sở pháp lý / Quy chuẩn:** [Hiến chương Dự án - Principle VIII: Cấm tuyệt đối Hardcoding, Nuốt lỗi im lặng và Mock Data](file:///home/pbl4/PBL4/.specify/memory/constitution.md)  
> **Văn bản tham chiếu yêu cầu:** Vấn đề nuốt lỗi tại [verify_telemetry_accuracy.py#L87-L92](file:///home/pbl4/PBL4/tests/verify_telemetry_accuracy.py#L87-L92) đối chiếu với phương thức xử lý lỗi chuẩn tại [verify_telemetry_accuracy.py#L70-L79](file:///home/pbl4/PBL4/tests/verify_telemetry_accuracy.py#L70-L79).

---

## 1. TỔNG QUAN ĐIỀU HÀNH (EXECUTIVE SUMMARY)

Trong quá trình phát triển hệ thống điều phối mạng SDN kết hợp AI Telemetry, việc xử lý ngoại lệ (Exception Handling) đóng vai trò sống còn trong việc đảm bảo tính minh bạch của trạng thái mạng. Khi một ngoại lệ bị nuốt chửng bằng câu lệnh `pass` (`except Exception: pass`) hoặc âm thầm trả về giá trị fallback ngầm mà không xuất log, hệ thống sẽ rơi vào tình trạng **"chạy mù" (blind execution)**:
- Không thể phát hiện Ryu REST API bị timeout, sập kết nối hoặc thay đổi schema JSON.
- Không thể phát hiện lỗi tính toán trễ RTT hoặc mất gói trong Active Probing.
- Không thể phát hiện lỗi suy luận AI (PyTorch Inference failure) do model bị crash hoặc mismatch shape.
- Các bài kiểm thử nghiệm thu (Telemetry Accuracy Validator) có thể âm thầm bỏ qua các mẫu đo bị lỗi phân tích (như ping output), dẫn đến kết quả nghiệm thu sai lệch so với thực tế.

### Thống kê định lượng toàn dự án:
- **Tổng số tệp mã nguồn Python được rà soát:** 42 tệp.
- **Tổng số khối `try...except`:** 96 khối handler.
- **Tổng số đoạn code nuốt lỗi bằng `pass` (`PURE_SILENT_PASS`):** **37 vị trí** (Đây là vấn đề chính được người dùng cảnh báo).
- **Tổng số đoạn code nuốt lỗi không ghi log và tự ý trả về giá trị fallback ngầm (`SILENT_NO_LOGGING / FALLBACK`):** **29 vị trí** (Vi phạm trực tiếp Principle VIII).
- **Tổng số đoạn code xử lý lỗi chuẩn mực (có log `ERROR`/`WARNING` hoặc `raise` lại):** **30 vị trí**.

```mermaid
pie title Phân bố Xử lý Ngoại lệ trong Toàn bộ Mã nguồn PBL4
    "Pure Silent Pass (except: pass)" : 37
    "Silent Fallback không Log (Vi phạm Principle VIII)" : 29
    "Chuẩn mực (Ghi log lỗi / Re-raise rõ ràng)" : 30
```

---

## 2. PHÂN TÍCH RỦI RO THEO CẤP ĐỘ HỆ THỐNG

| Cấp độ | Số lượng | Thành phần ảnh hưởng | Mô tả rủi ro |
| :--- | :---: | :--- | :--- |
| **CRITICAL** | **17** | `controller/monitor.py`<br>`controller/ryu_app.py`<br>`controller/ryu_app_strategy.py` | Nuốt lỗi gọi REST API Ryu (switches, links, hosts, port_stats, flow_stats) và nuốt lỗi tính toán Active Probe RTT/Loss. Dẫn đến toàn bộ Backend AI nhận telemetry rỗng/sai lệch mà không có cảnh báo. |
| **HIGH** | **5** | `backend_ai/ai/predictor.py`<br>`backend_ai/services/path_tracer.py`<br>`backend_ai/services/topology_service.py` | Nuốt lỗi suy luận PyTorch (chuyển sang heuristic fallback ngầm) và nuốt lỗi phân tích DPID, OpenFlow Actions khiến Topology Graph bị thiếu node/link. |
| **MEDIUM** | **2** | `tests/verify_telemetry_accuracy.py`<br>`network/topo_v1.py` | Nuốt lỗi parse output của `ping` trong kịch bản nghiệm thu và nuốt lỗi dọn dẹp tài nguyên Mininet scenario. |
| **LOW** | **13** | Tiền xử lý cấu hình, parse băng thông chuỗi và `sys.stdout.reconfigure(encoding='utf-8')` | Không ảnh hưởng trực tiếp tới dữ liệu thời gian thực nhưng che giấu lỗi cấu hình sai định dạng chuỗi. |

---

## 3. DANH MỤC CHI TIẾT 37 VỊ TRÍ `except ...: pass`

Dưới đây là bảng tổng hợp và phân tích chi tiết từng vị trí vi phạm `pass` trên toàn bộ dự án, được sắp xếp theo từng module.

### 3.1. Module Telemetry Collector: [monitor.py](file:///home/pbl4/PBL4/controller/monitor.py) (15 vị trí - ĐÃ KHẮC PHỤC HOÀN TOÀN)

> **Trạng thái:** ✅ **Đã hoàn thành refactor** theo chuẩn Principle VIII (Bổ sung logging có phân cấp `WARNING`/`ERROR`, đối tượng lỗi `{e}`, và triệt tiêu hardcode `range(1, 18)`).

File [monitor.py](file:///home/pbl4/PBL4/controller/monitor.py) từng là nơi tập trung nhiều lỗi `except Exception: pass` nguy hiểm nhất trong dự án. Khi Ryu Controller gặp sự cố mạng hoặc endpoint REST bị lỗi, các hàm thu thập số liệu từng âm thầm trả về danh sách rỗng `[]` hoặc fallback tĩnh mà không ghi lại bất kỳ một dòng log lỗi nào. Hiện tại toàn bộ 21 khối `try...except` (bao gồm 15 vị trí `pass` và 6 vị trí silent fallback) đã được chuẩn hóa.

#### Chi tiết từng vị trí trong `monitor.py`:

1. **[monitor.py:L237-L244](file:///home/pbl4/PBL4/controller/monitor.py#L237-L244) trong `get_topology_switches()`**:
   ```python
   # Hiện trạng:
   url = f"{self.base_url}/v1.0/topology/switches"
   try:
       res = self.session.get(url, timeout=1.5)
       if res.status_code == 200:
           data = res.json()
           if isinstance(data, list) and len(data) > 0:
               return data
   except Exception:
       pass
   ```
   - **Ngoại lệ bị nuốt:** `Exception` (Network timeout, ConnectionRefused, JSONDecodeError, HTTP 500).
   - **Hậu quả:** Không biết được controller có đang chạy hay không; âm thầm nhảy sang endpoint fallback `stats/switches`.
   - **Đề xuất khắc phục:** Bắt cụ thể `requests.RequestException` và xuất log:
     ```python
     except Exception as e:
         logger.warning(f"[Telemetry Error] Lỗi truy vấn switches từ {url}: {e}")
     ```

2. **[monitor.py:L248-L259](file:///home/pbl4/PBL4/controller/monitor.py#L248-L259) trong `get_topology_switches()` (Fallback endpoint)**:
   ```python
   # Hiện trạng:
   try:
       res = self.session.get(url_stats, timeout=1.5)
       if res.status_code == 200:
           # ... parse switches ...
           return sw_list
   except Exception:
       pass
   return []
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả:** Cả 2 endpoint chính và phụ đều chết, trả về `[]` trong im lặng, Backend AI không thể nhận diện được switch nào.
   - **Đề xuất khắc phục:** `logger.error(f"[Telemetry Error] Cả 2 endpoint switches ({url}, {url_stats}) đều thất bại: {e}")`.

3. **[monitor.py:L266-L273](file:///home/pbl4/PBL4/controller/monitor.py#L266-L273) trong `get_topology_links()`**:
   ```python
   # Hiện trạng:
   url = f"{self.base_url}/v1.0/topology/links"
   try:
       res = self.session.get(url, timeout=1.5)
       if res.status_code == 200:
           data = res.json()
           if isinstance(data, list):
               return data
   except Exception:
       pass
   return []
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả:** Âm thầm trả về `[]` links, khiến toàn bộ topology link bị coi là ngắt kết nối.
   - **Đề xuất khắc phục:** Log `logger.error(f"[Telemetry Error] Không thể lấy topology links từ {url}: {e}")`.

4. **[monitor.py:L281-L288](file:///home/pbl4/PBL4/controller/monitor.py#L281-L288) trong `get_topology_hosts()` (custom hosts)**:
   ```python
   # Hiện trạng:
   url_custom = f"{self.base_url}/v1.0/topology/custom_hosts"
   try:
       res = self.session.get(url_custom, timeout=1.5)
       if res.status_code == 200:
           # ...
   except Exception:
       pass
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả:** Bỏ qua lỗi kết nối tới ARP/Host tracker tùy biến mà không ghi nhận nguyên nhân.

5. **[monitor.py:L292-L302](file:///home/pbl4/PBL4/controller/monitor.py#L292-L302) trong `get_topology_hosts()` (standard hosts)**:
   ```python
   # Hiện trạng:
   url_std = f"{self.base_url}/v1.0/topology/hosts"
   try:
       res = self.session.get(url_std, timeout=1.5)
       # ...
   except Exception:
       pass
   return hosts
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả:** Toàn bộ danh sách hosts bị mất trắng nếu cả 2 API gặp trục trặc, không có vết log để debug.

6. **[monitor.py:L518-L525](file:///home/pbl4/PBL4/controller/monitor.py#L518-L525) trong `get_port_events()`**:
   ```python
   # Hiện trạng:
   url = f"{self.base_url}/v1.0/topology/port_events"
   try:
       res = self.session.get(url, timeout=1.5)
       if res.status_code == 200:
           data = res.json()
           if isinstance(data, list):
               return data
   except Exception:
       pass
   return []
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả:** Mất toàn bộ sự kiện Link Down / Port Down do không lấy được port events.

7. **[monitor.py:L534-L541](file:///home/pbl4/PBL4/controller/monitor.py#L534-L541) trong `get_active_probe_metrics()`**:
   ```python
   # Hiện trạng:
   url = f"{self.base_url}/v1.0/probe/link_metrics"
   try:
       res = self.session.get(url, timeout=1.5)
       if res.status_code == 200:
           data = res.json()
           if isinstance(data, dict):
               return data
   except Exception:
       pass
   return {"timestamp": time.time(), "total_probed_links": 0, "links": {}}
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả:** Lỗi probe RTT và packet loss bị che đậy, trả về dict rỗng đánh lừa hệ thống rằng không có link nào được probe.

8. **[monitor.py:L552-L565](file:///home/pbl4/PBL4/controller/monitor.py#L552-L565) trong `get_switches()`**:
   ```python
   # Hiện trạng:
   try:
       res = self.session.get(url_topo, timeout=1.5)
       if res.status_code == 200:
           # ...
           return dpids
   except Exception:
       pass
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả:** Lỗi kết nối lấy danh sách Switch bị nuốt để rơi vào khối thứ 2.

9. **[monitor.py:L568-L577](file:///home/pbl4/PBL4/controller/monitor.py#L568-L577) trong `get_switches()` (Kèm Hardcoded Fallback)**:
   ```python
   # Hiện trạng:
   try:
       res = self.session.get(url, timeout=1.5)
       if res.status_code == 200:
           # ...
           return self.cached_switches
   except Exception:
       pass
   fallback = [str(i) for i in range(1, 18)]  # <--- RỦI RO KÉP: Hardcode range(1, 18)
   self.cached_switches = fallback
   return fallback
   ```
   - **Ngoại lệ bị nuốt:** `Exception`.
   - **Hậu quả đặc biệt nghiêm trọng:** Vừa nuốt ngoại lệ, vừa tự tạo danh sách fake `1..17` vi phạm trực tiếp Principle II (Topology Truthfulness) và Principle VIII (No Silent Fallback & No Mock Data).

10. **[monitor.py:L589-L596](file:///home/pbl4/PBL4/controller/monitor.py#L589-L596) trong `get_active_routes()`**:
    ```python
    # Hiện trạng:
    url = f"{self.base_url}/v1.0/topology/active_routes"
    try:
        res = self.session.get(url, timeout=1.5)
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []
    ```
    - **Ngoại lệ bị nuốt:** `Exception`.
    - **Hậu quả:** Mất thông tin về các tuyến đường định tuyến đang hoạt động.

11. **[monitor.py:L607-L619](file:///home/pbl4/PBL4/controller/monitor.py#L607-L619) trong `get_flow_stats(dpid)`**:
    ```python
    # Hiện trạng:
    try:
        res = self.session.get(url, timeout=1.5)
        # ...
    except Exception:
        pass
    return []
    ```
    - **Ngoại lệ bị nuốt:** `Exception`.
    - **Hậu quả:** Lỗi truy vấn Flow Stats của từng Switch cụ thể bị giấu kín, trả về `[]` luồng khiến Path Tracer không tìm ra luồng.

12. **[monitor.py:L625-L639](file:///home/pbl4/PBL4/controller/monitor.py#L625-L639) trong `get_port_stats(dpid)`**:
    ```python
    # Hiện trạng:
    try:
        res = self.session.get(url, timeout=1.5)
        # ...
    except Exception:
        pass
    return []
    ```
    - **Ngoại lệ bị nuốt:** `Exception`.
    - **Hậu quả:** Không lấy được số byte truyền qua port, làm mất thông số tính toán thông lượng (Throughput) đỉnh của cổng.

13. **[monitor.py:L77-L124](file:///home/pbl4/PBL4/controller/monitor.py#L123-L124) trong `_load_dpid_metadata()`**:
    ```python
    # Hiện trạng:
    try:
        # Đọc file cấu hình topology_metadata.json
    except Exception:
        pass
    ```
    - **Ngoại lệ bị nuốt:** `Exception`.
    - **Hậu quả:** Nếu file metadata bị lỗi cú pháp JSON hoặc sai đường dẫn, toàn bộ thông tin port capacity map sẽ bị rỗng mà không có bất kỳ thông báo nào.

14. **[monitor.py:L185-L191](file:///home/pbl4/PBL4/controller/monitor.py#L190-L191) trong `_parse_dpid()`**:
    ```python
    # Hiện trạng:
    if s_clean.startswith("0x"):
        try:
            int_val = int(s_clean, 16)
            # ...
        except ValueError:
            pass
    ```
    - **Ngoại lệ bị nuốt:** `ValueError`.
    - **Hậu quả:** Chuỗi hex lỗi định dạng không được cảnh báo.

15. **[monitor.py:L194-L200](file:///home/pbl4/PBL4/controller/monitor.py#L199-L200) trong `_parse_dpid()`**:
    ```python
    # Hiện trạng:
    if len(s_clean) == 16:
        try:
            int_val = int(s_clean, 16)
            # ...
        except ValueError:
            pass
    ```
    - **Ngoại lệ bị nuốt:** `ValueError`.
    - **Hậu quả:** Chuỗi 16 ký tự không phải hex bị nuốt chửng.

---

### 3.2. Module Ryu Controller Applications: [ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py) & [ryu_app_strategy.py](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py) (10 vị trí - ĐÃ KHẮC PHỤC HOÀN TOÀN)

> **Trạng thái:** ✅ **Đã hoàn thành refactor** theo chuẩn Principle VIII (Bổ sung cảnh báo lỗi tường minh cho `observe_links`, chuẩn hóa DPID, quét băng thông cấu hình và tính toán probe RTT/loss).

Mỗi file trong bộ đôi này chứa 5 vị trí tương đồng nhau do kế thừa mã nguồn:

#### A. Trong [ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py):
16. **[ryu_app.py:L28-L31](file:///home/pbl4/PBL4/controller/ryu_app.py#L28-L31)**:
    ```python
    try:
        CONF.set_default('observe_links', True)
    except Exception:
        pass
    ```
    - **Ngoại lệ bị nuốt:** `Exception`.
    - **Đánh giá:** Ryu cấu hình `observe_links` thất bại nhưng không ghi debug log.

17. **[ryu_app.py:L52-L63](file:///home/pbl4/PBL4/controller/ryu_app.py#L62-L63)** trong `_normalize_dpid(dpid)`:
    ```python
    try:
        # chuyển đổi DPID sang int
    except Exception:
        pass
    ```
    - **Ngoại lệ bị nuốt:** `Exception`.
    - **Đánh giá:** Lỗi định dạng DPID không được báo cáo.

18. **[ryu_app.py:L253-L256](file:///home/pbl4/PBL4/controller/ryu_app.py#L255-L256)** trong `_load_topology_config()`:
    ```python
    try:
        discovered_bws.append(float(s))
    except ValueError:
        pass
    ```
    - **Ngoại lệ bị nuốt:** `ValueError`.
    - **Đánh giá:** Giá trị băng thông switch trong config không hợp lệ bị bỏ qua mà không báo lỗi cấu hình.

19. **[ryu_app.py:L293-L296](file:///home/pbl4/PBL4/controller/ryu_app.py#L295-L296)** trong `_load_topology_config()`:
    ```python
    try:
        bw_val = float(s)
    except ValueError:
        pass
    ```
    - **Ngoại lệ bị nuốt:** `ValueError`.
    - **Đánh giá:** Giá trị băng thông link trong config không hợp lệ bị bỏ qua.

20. **[ryu_app.py:L640-L675](file:///home/pbl4/PBL4/controller/ryu_app.py#L674-L675)** trong `_packet_in_handler()`:
    ```python
    # Hiện trạng:
    try:
        # Tính toán RTT gói tin probe và tỷ lệ packet loss
        stat["avg_rtt_ms"] = round(sum(stat["rtt_list"]) / float(len(stat["rtt_list"])), 2)
        sent = stat.get("sent", 1)
        stat["loss_pct"] = round(max(0.0, (sent - stat["recv"]) / float(sent) * 100.0), 2)
    except Exception as ex:
        pass
    ```
    - **Ngoại lệ bị nuốt:** `Exception as ex`.
    - **Hậu quả nghiêm trọng:** Đây là luồng xử lý Packet-In của các gói tin LLDP/Probe. Nếu phép tính RTT hoặc packet loss bị lỗi (như chia cho 0 hoặc định dạng số sai), lỗi bị nuốt hoàn toàn khiến chỉ số probe không được cập nhật chính xác.

#### B. Trong [ryu_app_strategy.py](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py):
21. **[ryu_app_strategy.py:L28-L31](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L28-L31)**: Tương tự L28-L31 của `ryu_app.py` (`CONF.set_default`).
22. **[ryu_app_strategy.py:L46-L57](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L56-L57)** trong `_normalize_dpid`: Tương tự L52-L63 của `ryu_app.py`.
23. **[ryu_app_strategy.py:L239-L242](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L241-L242)** trong `_load_topology_config`: Tương tự L253-L256 của `ryu_app.py`.
24. **[ryu_app_strategy.py:L279-L282](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L281-L282)** trong `_load_topology_config`: Tương tự L293-L296 của `ryu_app.py`.
25. **[ryu_app_strategy.py:L576-L611](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L610-L611)** trong `_packet_in_handler`: Tương tự L640-L675 của `ryu_app.py`. Nuốt ngoại lệ tính toán RTT và packet loss.

---

### 3.3. Module Backend AI Services & AI Engine (5 vị trí - ĐÃ KHẮC PHỤC / XỬ LÝ)

26. **[predictor.py:L50-L58](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L55-L58)** trong `TrafficPredictor.predict()`:
    ```python
    # ĐÃ KHẮC PHỤC HOÀN TOÀN:
    try:
        seq_tensor = torch.tensor(recent_sequence, dtype=torch.float32).unsqueeze(0).unsqueeze(-1)
        with torch.no_grad():
            pred = self.model(seq_tensor).item()
            return max(0.0, round(float(pred), 1))
    except Exception as e:
        logger.error(f"[AI Model Error] Lỗi trong quá trình suy luận mô hình PyTorch: {e}. Fallback sang heuristic.", exc_info=True)
    ```
    - **Kết quả:** Khi model AI gặp sự cố (CUDA OOM, tensor shape mismatch, weights missing), logger ghi nhận chi tiết stack trace thay vì âm thầm nuốt lỗi và tự chuyển sang heuristic.

27. **[path_tracer.py:L28-L33](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py#L32-L33)**: *(Bỏ qua theo yêu cầu người dùng do module path_tracer đã deprecated và không còn sử dụng).*
28. **[path_tracer.py:L35-L40](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py#L39-L40)**: *(Bỏ qua theo yêu cầu người dùng do module path_tracer đã deprecated và không còn sử dụng).*

29. **[topology_service.py:L81-L87](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L85-L87)** trong `load_metadata()`:
    ```python
    # ĐÃ KHẮC PHỤC HOÀN TOÀN:
    try:
        int_hex = int(d_raw, 16)
        self.devices_by_dpid[f"{int_hex:016x}"] = dev_entry
        self.devices_by_dpid[str(int_hex)] = dev_entry
    except Exception as e:
        logger.warning(f"[TopologyService Warning] Không thể parse device ID '{d_raw}' sang hex: {e}")
    ```

30. **[topology_service.py:L166-L177](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L175-L177)** trong `_resolve_device_metadata()`:
    ```python
    # ĐÃ KHẮC PHỤC HOÀN TOÀN:
    try:
        int_dp = int(d_clean, 16)
        # ... tra cứu mapping ...
    except ValueError as e:
        logger.warning(f"[TopologyService Warning] Phân giải metadata thất bại cho dpid '{d_clean}': {e}")
    ```

---

### 3.4. Module Validation Suite & Kiểm nghiệm Nghiệm thu (1 vị trí - ĐÃ KHẮC PHỤC HOÀN TOÀN)

> **Trạng thái:** ✅ **Đã hoàn thành refactor**. Đã sửa `parse_ping_output()` trong `tests/verify_telemetry_accuracy.py` để bắt `Exception as e` và in thông báo lỗi `[Validator Error] Phân tích ping output thất bại tại dòng '{line.strip()}': {e}` tương tự như phương thức chuẩn `parse_iperf3_json`.

31. **[verify_telemetry_accuracy.py:L87-L95](file:///home/pbl4/PBL4/tests/verify_telemetry_accuracy.py#L87-L95)** trong `parse_ping_output()`:
    ```python
    # ĐÃ KHẮC PHỤC HOÀN TOÀN:
    @staticmethod
    def parse_ping_output(ping_str: str) -> Optional[float]:
        """Trích xuất avg RTT (ms) từ output chuẩn của ping."""
        for line in ping_str.splitlines():
            if "min/avg/max" in line or ("rtt" in line and "/" in line):
                try:
                    parts = line.split("=")[-1].strip().split("/")
                    avg_rtt = float(parts[1])
                    return round(avg_rtt, 3)
                except Exception as e:
                    print(f"[Validator Error] Phân tích ping output thất bại tại dòng '{line.strip()}': {e}")
                    return None
        return None
    ```
    - **Kết quả:** Nếu định dạng ping output bị lệch hoặc lỗi parse, validator sẽ in trực tiếp dòng gây lỗi ra console để kiểm tra nguyên nhân thay vì âm thầm trả về None.

---

### 3.5. Module Network Topology & Dọn dẹp Tiến trình (1 vị trí - ĐÃ KHẮC PHỤC HOÀN TOÀN)

> **Trạng thái:** ✅ **Đã hoàn thành refactor**. Đã sửa khối dọn dẹp Scenario Engine trong `network/topo_v1.py` để bắt `Exception as e` và in cảnh báo `info(f'*** [CẢNH BÁO] Dọn dẹp Scenario Engine thất bại: {e}\\n')`.

32. **[topo_v1.py:L268-L272](file:///home/pbl4/PBL4/network/topo_v1.py#L268-L272)** trong `create_topology()`:
    ```python
    # ĐÃ KHẮC PHỤC HOÀN TOÀN:
    info('*** Dọn dẹp Scenario Engine và reset telemetry...\n')
    try:
        engine.cleanup(net=net)
    except Exception as e:
        info(f'*** [CẢNH BÁO] Dọn dẹp Scenario Engine thất bại: {e}\n')
    ```
    - **Kết quả:** Khi dọn dẹp Scenario Engine (dừng iPerf, hủy background threads, reset interface), nếu xảy ra lỗi, lỗi sẽ hiển thị ngay lập tức lên Mininet console.

---

### 3.6. Nhóm tương thích thiết bị đầu cuối `sys.stdout.reconfigure` (5 vị trí - ĐÃ KHẮC PHỤC HOÀN TOÀN)

> **Trạng thái:** ✅ **Đã loại bỏ 100% câu lệnh `pass`**. Đã chuyển toàn bộ sang ghi nhận cảnh báo ra `sys.stderr` khi môi trường terminal không hỗ trợ UTF-8:
> - [backend_ai/main.py:L9-L14](file:///home/pbl4/PBL4/backend_ai/main.py#L9-L14)
> - [backend_ai/ai/predictor.py:L11-L16](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L11-L16)
> - [network/scenario_engine.py:L34-L39](file:///home/pbl4/PBL4/network/scenario_engine.py#L34-L39)
> - [network/topo_v1.py:L20-L25](file:///home/pbl4/PBL4/network/topo_v1.py#L20-L25)
> - [network/traffic_generator.py:L31-L36](file:///home/pbl4/PBL4/network/traffic_generator.py#L31-L36)

```python
# Mẫu code đã áp dụng đồng bộ cho cả 5 tệp:
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception as e:
        sys.stderr.write(f"[Terminal Init Warning] Không thể cấu hình stdout UTF-8: {e}\n")
```
- **Kết quả:** Xóa bỏ hoàn toàn câu lệnh `pass` khỏi tất cả các tệp trên, đảm bảo tính nhất quán tuyệt đối với Principle VIII. Mọi ngoại lệ môi trường (nếu có) đều được ghi nhận tường minh ra stderr.

---

## 4. DANH MỤC 29 VỊ TRÍ SILENT FALLBACK KHÔNG GHI LOG (VI PHẠM NGUYÊN TẮC VIII)

Bên cạnh 37 vị trí `pass`, cuộc rà soát phát hiện **29 vị trí bắt ngoại lệ nhưng không ghi log mà âm thầm gán/trả về giá trị mặc định giả lập**. Điều này vi phạm trực tiếp mệnh lệnh: *"No Silent Fallback: Do not swallow exceptions or silently fallback to fake defaults. Failures must be surfaced and logged as ERROR"*.

| STT | Tệp tin & Dòng | Ngoại lệ bắt | Giá trị fallback ngầm | Hậu quả / Rủi ro |
| :---: | :--- | :--- | :--- | :--- |
| 1 | [monitor.py:L45](file:///home/pbl4/PBL4/controller/monitor.py#L45) | `ValueError` | `return 1000.0` | Parse chuỗi dung lượng Mbps thất bại tự ý gán 1000.0 Mbps |
| 2 | [monitor.py:L51](file:///home/pbl4/PBL4/controller/monitor.py#L51) | `ValueError` | `return 100.0` | Parse chuỗi dung lượng thất bại tự gán 100.0 Mbps |
| 3 | [monitor.py:L57](file:///home/pbl4/PBL4/controller/monitor.py#L57) | `ValueError` | `return 1.0` | Parse chuỗi dung lượng thất bại tự gán 1.0 Mbps |
| 4 | [monitor.py:L61](file:///home/pbl4/PBL4/controller/monitor.py#L61) | `ValueError` | `return 100.0` | Fallback cuối cùng gán cứng 100.0 Mbps không log |
| 5 | [monitor.py:L231](file:///home/pbl4/PBL4/controller/monitor.py#L231) | `Exception` | `return 0` | Parse port thất bại trả về 0 trong im lặng |
| 6 | [monitor.py:L834](file:///home/pbl4/PBL4/controller/monitor.py#L834) | `Exception` | `flow_entries = []` | Lỗi lấy top heavy flows nuốt chửng biến thành rỗng |
| 7 | [topology_service.py:L133](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L133) | `ValueError` | [ĐÃ KHẮC PHỤC] | Đã thêm log Warning khi parse capacity thất bại |
| 8 | [topology_service.py:L150](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L150) | `ValueError` | [ĐÃ KHẮC PHỤC] | Đã thêm log Warning khi parse delay thất bại |
| 9 | [topology_service.py:L368](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L368) | `(ValueError, TypeError)` | [ĐÃ KHẮC PHỤC] | Đã kiểm tra None và log Warning khi parse host traffic thất bại |
| 10 | [topology_service.py:L480](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L480) | `(ValueError, TypeError)` | [ĐÃ KHẮC PHỤC] | Đã kiểm tra None và log Warning khi trích xuất measured_bw thất bại |
| 11 | [topology_service.py:L496](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L496) | `(ValueError, TypeError)` | [ĐÃ KHẮC PHỤC] | Đã kiểm tra None và log Warning khi trích xuất measured_util thất bại |
| 12 | [topology_service.py:L654](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L654) | `(ValueError, TypeError)` | [ĐÃ KHẮC PHỤC] | Đã kiểm tra None và log Warning khi parse cur_traffic thất bại |
| 13 | [topology_service.py:L672](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L672) | `(ValueError, TypeError)` | [ĐÃ KHẮC PHỤC] | Đã kiểm tra None và log Warning khi parse node peak bw thất bại |
| 14 | [flow_manager.py:L28](file:///home/pbl4/PBL4/controller/flow_manager.py#L28) | `Exception` | [ĐÃ KHẮC PHỤC] | Đã hợp nhất dùng `ControllerMonitor._parse_dpid` và log Warning/Error |
| 15 | [flow_manager.py:L28](file:///home/pbl4/PBL4/controller/flow_manager.py#L28) | `ValueError` | [ĐÃ KHẮC PHỤC] | Loại bỏ fallback ngầm, chuẩn hóa dpid đồng bộ |
| 16 | [ryu_app.py:L66](file:///home/pbl4/PBL4/controller/ryu_app.py#L66) | `Exception` | [ĐÃ KHẮC PHỤC] | Bổ sung self.logger.warning khi normalize DPID thất bại |
| 17 | [ryu_app_strategy.py:L60](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L60) | `Exception` | [ĐÃ KHẮC PHỤC] | Bổ sung self.logger.warning khi normalize DPID thất bại |
| 18 | [websocket.py:L34](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L34) | `Exception` | [ĐÃ KHẮC PHỤC] | Tách WebSocketDisconnect (info) và Exception (warning log) trong broadcast |
| 19 | [websocket.py:L70](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L70) | `Exception` | [ĐÃ KHẮC PHỤC] | Tách WebSocketDisconnect (info) và Exception (warning log) trong endpoint |
| 20 | [scenario_engine.py:L358](file:///home/pbl4/PBL4/network/scenario_engine.py#L358) | `Exception` | [ĐÃ KHẮC PHỤC] | Edge-triggered logging cảnh báo thay đổi trạng thái kết nối Backend AI |
| 21 | [traffic_generator.py:L221](file:///home/pbl4/PBL4/network/traffic_generator.py#L221) | `Exception` | [ĐÃ KHẮC PHỤC] | Bắt chính xác `subprocess.TimeoutExpired` và log trước khi leo thang SIGKILL |
| 22-29| Import kiểm tra module | `ImportError` | Gán `None` / `False` | Tự động thích ứng môi trường thiếu thư viện (PyTorch, Ryu, NumPy) |

### 4.1. Phân tích Bản chất Kỹ thuật & Phương án Xử lý Chi tiết (Theo 7 Nhóm Kiến trúc)

> **Ghi chú tiến độ:** Trong 29 vị trí nêu trên, **21 vị trí đã được giải quyết triệt để**:
> - **STT 1 - 4 ([monitor.py:L45-L69](file:///home/pbl4/PBL4/controller/monitor.py#L45-L69)):** Đã bổ sung `logger.warning()` ghi rõ chuỗi băng thông sai trước khi gán fallback.
> - **STT 5 ([monitor.py:L239](file:///home/pbl4/PBL4/controller/monitor.py#L239)):** Đã bổ sung `logger.warning()` khi parse port thất bại.
> - **STT 6 ([monitor.py:L834](file:///home/pbl4/PBL4/controller/monitor.py#L834)):** Đã được kiểm soát và ghi log trong `get_flow_stats()`.
> - **STT 7 - 8 ([topology_service.py:L134, L152](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py#L134)):** Đã bổ sung cảnh báo parse capacity/delay.
> - **STT 9 - 13 ([topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py)):** Đã kiểm tra `None` trước và thêm Warning log chi tiết cho 5 vị trí metric telemetry (`host_traffic`, `measured_bw`, `measured_util`, `cur_traffic`, `bw_val`).
> - **STT 14 - 15 ([flow_manager.py:L28](file:///home/pbl4/PBL4/controller/flow_manager.py#L28)):** Đã hợp nhất logic chuẩn hóa DPID dùng chung `ControllerMonitor._parse_dpid` và log Warning/Error đầy đủ.
> - **STT 16 - 17 ([ryu_app.py:L66](file:///home/pbl4/PBL4/controller/ryu_app.py#L66), [ryu_app_strategy.py:L60](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L60)):** Đã bổ sung `self.logger.warning()` cho `_normalize_dpid()`.
> - **STT 18 - 19 ([websocket.py](file:///home/pbl4/PBL4/backend_ai/api/websocket.py)):** Đã phân tách `WebSocketDisconnect` (info) và `Exception` (warning) cho `broadcast()` và `websocket_telemetry_endpoint()`.
> - **STT 20 ([scenario_engine.py:L358](file:///home/pbl4/PBL4/network/scenario_engine.py#L358)):** Đã áp dụng Edge-triggered logging cảnh báo thay đổi trạng thái kết nối Backend AI.
> - **STT 21 ([traffic_generator.py:L221](file:///home/pbl4/PBL4/network/traffic_generator.py#L221)):** Đã bắt chính xác `subprocess.TimeoutExpired` và log cảnh báo trước khi leo thang sang `SIGKILL`.

Dưới đây là chi tiết các nhóm:

---

#### Nhóm 1: Ép kiểu dữ liệu Metric Telemetry (STT 9 - 13 trong `topology_service.py` - ✅ ĐÃ HOÀN THÀNH REFACTOR)
*Các vị trí: L372, L480, L494, L644, L659 (`host_traffic`, `measured_bw`, `measured_util`, `cur_traffic`, `bw_val`)*

1. **Hiện trạng code:**
   ```python
   try:
       measured_bw = float(max(float(port_bw_src), float(port_bw_dst)))
   except (ValueError, TypeError):
       measured_bw = 0.0  # Tự gán 0.0 im lặng
   ```
2. **Bản chất & Rủi ro:**
   - Nếu cổng mạng có lưu lượng thật nhưng Ryu REST API hoặc Controller Monitor trả về cấu trúc dị thường (như chuỗi rác `"N/A"`, `None`, hoặc object lỗi), đoạn code trên tự động ép về `0.0`.
   - **Hậu quả:** Người vận hành nhìn biểu đồ mạng thấy 0 Mbps và tưởng mạng đang rảnh, nhưng thực tế là do lỗi parse dữ liệu telemetry (che giấu sự cố đo lường).
3. **Phương án khắc phục chuẩn Principle VIII:**
   - Phân biệt rõ giữa *dữ liệu không tồn tại* (`None`) và *dữ liệu sai định dạng* (dữ liệu rác cần cảnh báo).
   - Kiểm tra `None` trước; chỉ bắt ngoại lệ và ghi log `logger.warning()` khi dữ liệu thực sự bị sai lệch định dạng:
   ```python
   if port_bw_src is None and port_bw_dst is None:
       measured_bw = 0.0
   else:
       try:
           measured_bw = float(max(float(port_bw_src or 0.0), float(port_bw_dst or 0.0)))
       except (ValueError, TypeError) as e:
           print(f"[TopologyService Warning] Giá trị băng thông đo được không hợp lệ (src={port_bw_src}, dst={port_bw_dst}): {e}. Gán tạm 0.0.")
           measured_bw = 0.0
   ```

---

#### Nhóm 2: Phân giải DPID trong Điều phối Flow Mod (STT 14 - 15 trong `controller/flow_manager.py` - ✅ ĐÃ HOÀN THÀNH REFACTOR)
*Vị trí: [flow_manager.py:L28-L43](file:///home/pbl4/PBL4/controller/flow_manager.py#L28-L43)*

1. **Hiện trạng code:**
   ```python
   @staticmethod
   def _parse_dpid_int(dpid: Any) -> int:
       try:
           from controller.monitor import ControllerMonitor
           return ControllerMonitor._parse_dpid(dpid)[1]
       except Exception:
           # Nuốt ngoại lệ rồi tự parse lại hex/int không log
           try:
               return int(s, 16)
           except ValueError:
               return int(s)
   ```
2. **Bản chất & Rủi ro:**
   - Việc import cục bộ trong hàm và nuốt `Exception` dẫn đến việc logic chuẩn hóa DPID bị phân mảnh so với `monitor.py`. Nếu ai đó truyền vào một DPID không hợp lệ (như `"s999_invalid"`), hàm có thể crash hoặc trả về sai datapath ID làm Ryu cài nhầm Flow Mod vào switch khác.
3. **Phương án khắc phục chuẩn Principle VIII:**
   - Import trực tiếp `ControllerMonitor` ở đầu tệp.
   - Tận dụng triệt để hàm chuẩn `ControllerMonitor._parse_dpid(dpid)`.
   - Bổ sung `logger.error` khi thất bại để báo hiệu nguy cơ cài đặt sai Flow Mod:
   ```python
   @staticmethod
   def _parse_dpid_int(dpid: Any) -> int:
       try:
           _, dpid_int, _ = ControllerMonitor._parse_dpid(dpid)
           return dpid_int
       except Exception as e:
           logger.error(f"[FlowManager Error] Không thể chuẩn hóa DPID '{dpid}': {e}. Flow Mod có thể bị hủy.")
           return 0
   ```

---

#### Nhóm 3: Ngoại lệ Kết nối WebSocket Realtime (STT 18 - 19 trong `backend_ai/api/websocket.py` - ✅ ĐÃ HOÀN THÀNH REFACTOR)
*Vị trí: [websocket.py:L31-L35](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L31-L35) và [L65-L68](file:///home/pbl4/PBL4/backend_ai/api/websocket.py#L65-L68)*

1. **Hiện trạng code:**
   ```python
   async def broadcast(self, message: dict):
    
       for connection in list(self.active_connections):
           try:
               await connection.send_json(message)
           except Exception:
               self.disconnect(connection)  # Nuốt lỗi disconnect
   ```
2. **Bản chất & Rủi ro:**
   - Khi client bị rớt mạng hoặc dữ liệu `telemetry_payload` chứa trường không thể serialize JSON, ngoại lệ bị nuốt chửng hoàn toàn. Kỹ sư debug phía frontend không biết vì sao WebSocket đột ngột ngừng nhận dữ liệu hoặc bị ngắt kết nối liên tục.
3. **Phương án khắc phục chuẩn Principle VIII:**
   - Phân tách rõ 2 trường hợp:
     - Client chủ động đóng tab/F5 (`WebSocketDisconnect`): Ghi log `INFO`/`DEBUG`.
     - Lỗi mạng hoặc lỗi định dạng JSON (`Exception as e`): Ghi log `WARNING` kèm định danh client:
   ```python
   except WebSocketDisconnect:
       logger.info(f"[WebSocket] Client {getattr(connection, 'client', 'unknown')} đã đóng kết nối.")
       self.disconnect(connection)
   except Exception as e:
       logger.warning(f"[WebSocket Warning] Lỗi truyền dữ liệu tới client {getattr(connection, 'client', 'unknown')}: {e}")
       self.disconnect(connection)
   ```

---

#### Nhóm 4: Health Check Socket Backend (STT 20 trong `network/scenario_engine.py` - ✅ ĐÃ HOÀN THÀNH REFACTOR)
*Vị trí: [scenario_engine.py:L358-L367](file:///home/pbl4/PBL4/network/scenario_engine.py#L358-L367)*

1. **Hiện trạng code:**
   ```python
   with socket.create_connection((backend_host, backend_port), timeout=0.03):
       self.backend_available = True
   except Exception:
       self.backend_available = False  # Im lặng hoàn toàn
   ```
2. **Bản chất & Rủi ro:**
   - Kịch bản Mininet chạy nhưng Backend AI chưa bật (hoặc bị crash giữa chừng). Scenario Engine âm thầm tắt cờ `backend_available` và bỏ qua việc gửi telemetry mà không hề có thông báo nào trên Mininet console. Người kiểm thử tưởng kịch bản đang đồng bộ dữ liệu bình thường.
3. **Phương án khắc phục chuẩn Principle VIII:**
   - Sử dụng cơ chế **Edge-triggered logging** (chỉ log khi trạng thái kết nối thay đổi) để tránh gây spam console mỗi 3 giây:
   ```python
   was_available = self.backend_available
   try:
       with socket.create_connection((backend_host, backend_port), timeout=0.03):
           self.backend_available = True
           if not was_available:
               print(f"[Scenario Engine] Đã kết nối thành công tới Backend AI ({backend_host}:{backend_port}). Bắt đầu đồng bộ telemetry.")
   except Exception as e:
       self.backend_available = False
       if was_available:
           print(f"[Scenario Engine Cảnh báo] Mất kết nối tới Backend AI ({backend_host}:{backend_port}): {e}. Tạm dừng gửi telemetry.")
   ```

---

#### Nhóm 5: Dọn dẹp Tiến trình Traffic Generator (STT 21 trong `network/traffic_generator.py` - ✅ ĐÃ HOÀN THÀNH REFACTOR)
*Vị trí: [traffic_generator.py:L221-L225](file:///home/pbl4/PBL4/network/traffic_generator.py#L221-L225)*

1. **Hiện trạng code:**
   ```python
   flow.process_handle.terminate()
   try:
       flow.process_handle.wait(timeout=0.2)
   except Exception:
       flow.process_handle.kill()  # Nuốt ngoại lệ wait()
   ```
2. **Bản chất & Rủi ro:**
   - Bắt `Exception` chung là quá rộng, che giấu các lỗi như `ProcessLookupError` (tiến trình đã chết từ trước) hoặc `PermissionError`. Bản chất ngoại lệ khi chờ timeout trong `subprocess` là `subprocess.TimeoutExpired`.
3. **Phương án khắc phục chuẩn Principle VIII:**
   - Bắt chính xác `subprocess.TimeoutExpired` và thông báo trước khi leo thang sang lệnh cưỡng chế `kill()`:
   ```python
   import subprocess

   flow.process_handle.terminate()
   try:
       flow.process_handle.wait(timeout=0.2)
   except subprocess.TimeoutExpired:
       print(f"  [Cleanup Info] Tiến trình {flow.name} chưa dừng sau 0.2s, leo thang sang SIGKILL.")
       flow.process_handle.kill()
   except Exception as e:
       print(f"  [Cleanup Cảnh báo] Lỗi khi chờ tiến trình {flow.name}: {e}")
   ```

---

#### Nhóm 6: Kiểm tra Thư viện Mềm / Dynamic Import (STT 22 - 29)
*Các vị trí: Kiểm tra `try: import torch` hoặc `import numpy` ở đầu các module.*

1. **Bản chất:**
   - Đây là kỹ thuật chuẩn của Python (**Feature Detection / Graceful Degradation**) giúp hệ thống có thể chạy trên các máy trạm không cài PyTorch/CUDA (chuyển sang thuật toán Heuristic).
2. **Phương án xử lý:**
   - Bản thân các đoạn code này không phải lỗi logic, nhưng để đạt chuẩn Principle VIII:
     1. Bắt đích danh `except ImportError:`.
     2. In thông báo `INFO` hoặc `DEBUG` khi chuyển chế độ (ví dụ: `print("[System Init] PyTorch không khả dụng. Chuyển sang Heuristic mode.")`).
     3. Gắn thẻ rõ ràng: `# WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency check for headless environments`.

---

#### Bảng Tóm tắt Thứ tự Ưu tiên Khắc phục Đề xuất:

| Nhóm | Tệp tin | Mức độ ưu tiên | Hành động đề xuất |
| :--- | :--- | :---: | :--- |
| **Nhóm 1** | `backend_ai/services/topology_service.py` | **Cao (P1)** | Kiểm tra `None` trước, thêm `logger.warning` khi parse float lỗi |
| **Nhóm 2** | `controller/flow_manager.py` | **Cao (P1)** | Dùng chung `_parse_dpid` từ `monitor.py` và thêm log lỗi |
| **Nhóm 3** | `backend_ai/api/websocket.py` | **Trung bình (P2)** | Tách `WebSocketDisconnect` (info) và `Exception` (warning) |
| **Nhóm 4** | `network/scenario_engine.py` | **Trung bình (P2)** | Thêm log báo trạng thái kết nối backend khi thay đổi |
| **Nhóm 5** | `network/traffic_generator.py` | **Trung bình (P2)** | Bắt đúng `subprocess.TimeoutExpired` thay vì `Exception` |
| **Nhóm 6** | Dynamic Imports | **Thấp (P3)** | Chuẩn hóa `ImportError` kèm chú thích Principle VIII |

---

---

## 5. MÔ HÌNH VÀ CODE CHUẨN ĐỂ KHẮC PHỤC (REMEDIATION BLUEPRINT)

Dựa trên chuẩn mực của [verify_telemetry_accuracy.py#L70-L79](file:///home/pbl4/PBL4/tests/verify_telemetry_accuracy.py#L70-L79) và nguyên tắc ghi log có cấu trúc:

### Pattern 1: Xử lý ngoại lệ trong Trích xuất / Phân tích Dữ liệu (Parsing)
*Áp dụng trực tiếp cho [verify_telemetry_accuracy.py:L87-L92](file:///home/pbl4/PBL4/tests/verify_telemetry_accuracy.py#L87-L92):*
```python
# THAY THẾ CHO parse_ping_output():
@staticmethod
def parse_ping_output(ping_str: str) -> Optional[float]:
    """Trích xuất avg RTT (ms) từ output chuẩn của ping."""
    for line in ping_str.splitlines():
        if "min/avg/max" in line or ("rtt" in line and "/" in line):
            try:
                parts = line.split("=")[-1].strip().split("/")
                avg_rtt = float(parts[1])
                return round(avg_rtt, 3)
            except Exception as e:
                # Ghi log chi tiết lỗi, nội dung dòng lỗi để kiểm tra nguyên nhân
                print(f"[Validator Error] Phân tích ping output thất bại tại dòng '{line.strip()}': {e}")
                return None
    print(f"[Validator Warning] Không tìm thấy dòng chứa số liệu RTT trong output ping: {ping_str[:100]}...")
    return None
```

### Pattern 2: Xử lý ngoại lệ trong Gọi Network / REST API (Telemetry Collector)
*Áp dụng cho [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py):*
```python
# Mẫu chuẩn hóa:
def get_topology_switches(self) -> List[Dict[str, Any]]:
    url = f"{self.base_url}/v1.0/topology/switches"
    try:
        res = self.session.get(url, timeout=1.5)
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, list) and len(data) > 0:
                return data
    except requests.RequestException as e:
        logger.warning(f"[Monitor Warning] Không thể kết nối tới endpoint switch {url}: {e}")
    except json.JSONDecodeError as e:
        logger.error(f"[Monitor Error] Dữ liệu JSON từ {url} không hợp lệ: {e}")
    except Exception as e:
        logger.error(f"[Monitor Error] Lỗi không xác định khi lấy switches: {e}", exc_info=True)
    
    # Fallback endpoint thứ 2 kèm logging
    # ...
```

### Pattern 3: Xử lý ngoại lệ trong Suy luận AI (Predictor Model)
*Áp dụng cho [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py):*
```python
# Mẫu chuẩn hóa:
try:
    seq_tensor = torch.tensor(recent_sequence, dtype=torch.float32).unsqueeze(0).unsqueeze(-1)
    with torch.no_grad():
        pred = self.model(seq_tensor).item()
        return max(0.0, round(float(pred), 1))
except Exception as e:
    logger.error(f"[AI Model Error] Lỗi trong quá trình suy luận mô hình PyTorch: {e}. "
                 f"Kích thước sequence: {len(recent_sequence)}. Chuyển sang fallback có kiểm soát.", exc_info=True)
```

---

## 6. LỘ TRÌNH KHẮC PHỤC ĐỀ XUẤT (REMEDIATION ROADMAP)

```mermaid
flowchart TD
    Phase1["Giai đoạn 1: Sửa chữa khẩn cấp (P0)"]
    Phase2["Giai đoạn 2: Chuẩn hóa Telemetry Collector (P1)"]
    Phase3["Giai đoạn 3: Rà soát AI Services & Backend (P2)"]
    Phase4["Giai đoạn 4: Dọn dẹp & Tự động hóa kiểm tra CI (P3)"]

    Phase1 --> |"tests/verify_telemetry_accuracy.py<br>controller/monitor.py range(1..18)"| Phase2
    Phase2 --> |"controller/monitor.py (15 vị trí REST API)<br>controller/ryu_app.py (_packet_in_handler)"| Phase3
    Phase3 --> |"backend_ai/ai/predictor.py (PyTorch predict)<br>backend_ai/services/path_tracer.py"| Phase4
    Phase4 --> |"Thêm Flake8 / Ruff rule flake8-no-bare-except<br>Kiểm tra tự động cấm pass trong except"| Done(["Hệ thống đạt chuẩn Principle VIII"])
```

1. **Ưu tiên 1 (Ngay lập tức - P0):**
   - Sửa chữa [verify_telemetry_accuracy.py:L87-L92](file:///home/pbl4/PBL4/tests/verify_telemetry_accuracy.py#L87-L92) theo mẫu `parse_iperf3_json`.
   - Loại bỏ đoạn fallback hardcoded `range(1, 18)` tại [monitor.py:L578](file:///home/pbl4/PBL4/controller/monitor.py#L578).
2. **Ưu tiên 2 (Cốt lõi giám sát - P1):**
   - Thay thế toàn bộ 15 khối `except Exception: pass` trong [controller/monitor.py](file:///home/pbl4/PBL4/controller/monitor.py) bằng logging có phân cấp (`logger.warning` cho endpoint phụ và `logger.error` cho endpoint chính).
   - Bổ sung log bắt lỗi tính RTT/loss trong `_packet_in_handler` của cả [ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py#L674) và [ryu_app_strategy.py](file:///home/pbl4/PBL4/controller/ryu_app_strategy.py#L610).
3. **Ưu tiên 3 (AI & Dịch vụ - P2):**
   - Thêm log `ERROR` kèm `exc_info=True` cho khối suy luận PyTorch tại [predictor.py:L55](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L55).
   - Chuẩn hóa các hàm parsing port và metadata trong [topology_service.py](file:///home/pbl4/PBL4/backend_ai/services/topology_service.py) và [path_tracer.py](file:///home/pbl4/PBL4/backend_ai/services/path_tracer.py).
4. **Ưu tiên 4 (Phòng ngừa tự động - P3):**
   - Bổ sung cấu hình linter (flake8/ruff) cấm dùng bare `pass` trong khối `except` vào pipeline kiểm tra tự động của dự án.

---

## 7. GHI CHÚ BỔ SUNG: NGHỊ QUYẾT XỬ LÝ NHÓM DYNAMIC IMPORT THEO PHƯƠNG ÁN B (2026-11-17)

> **Căn cứ quyết định:** Theo yêu cầu của người dùng tại phiên làm việc ngày 17/11/2026 về việc chuẩn hóa các khối import thư viện ngoài:
> Hệ thống áp dụng **Phương án B (Tối ưu hóa môi trường VM gọn nhẹ, giữ cơ chế Graceful Degradation / Heuristic fallback)**:

### 1. Tháo bỏ hoàn toàn `try...catch` đối với thư viện Ryu:
- **Tệp tin áp dụng:** [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py#L19-L33) và [controller/baseline_least_loaded_controller.py](file:///home/pbl4/PBL4/controller/baseline_least_loaded_controller.py#L36-L40).
- **Cơ sở thực tế:** Máy ảo Ubuntu đã được cài đặt sẵn 100% gói `ryu` và các thành phần OpenFlow WSGI, do đó việc bọc `try...except ImportError` là không còn cần thiết.
- **Hành động:** Chuyển đổi thành import trực tiếp, loại bỏ hoàn toàn các khối catch import rỗng và biến fallback giả lập.

### 2. Chuẩn hóa Thông báo & Gắn thẻ Principle VIII đối với PyTorch và NumPy:
- **Tệp tin áp dụng:** 
  - [backend_ai/ai/model.py](file:///home/pbl4/PBL4/backend_ai/ai/model.py#L6-L15)
  - [backend_ai/ai/predictor.py](file:///home/pbl4/PBL4/backend_ai/ai/predictor.py#L3-L9)
  - [network/traffic_generator.py](file:///home/pbl4/PBL4/network/traffic_generator.py#L37-L43)
- **Cơ sở thực tế:** Nhằm duy trì cấu hình máy ảo nhẹ (theo định hướng `Lightweight - No Torch` trong `pyproject.toml`), máy ảo không bắt buộc phải cài đặt gói PyTorch nặng hàng GB nếu chỉ chạy tính toán Heuristic.
- **Hành động khắc phục:**
  - **Chấm dứt việc nuốt lỗi im lặng:** Khi không tìm thấy thư viện, hệ thống xuất cảnh báo `INFO` rõ ràng ra `sys.stderr` thông báo người dùng về việc kích hoạt chế độ Heuristic / Standard Random.
  - **Gắn thẻ minh bạch Principle VIII:** `# WARNING: SILENT_EXCEPTION_ALLOWED - Soft dependency for lightweight execution without PyTorch/NumPy`.
