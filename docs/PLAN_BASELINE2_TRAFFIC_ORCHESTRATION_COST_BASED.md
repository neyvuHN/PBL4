# Tài liệu Kiến trúc & Triển khai: Thuật toán Điều phối Lưu lượng theo Hàm Chi phí (Baseline 2 / Proposed Method)

> **Tài liệu tham chiếu:** Mục 3.2 Đề cương Dự án PBL4 & Hiến chương [`.specify/memory/constitution.md`](../.specify/memory/constitution.md)  
> **Nguyên tắc cốt lõi (Principle VIII, X, XI):** Tuyệt đối không hardcode link/switch/DPID/port, không nuốt ngoại lệ (no silent fallbacks — Fail-Fast), không sinh metric giả (no mock data). Toàn bộ tham số và topo được nạp động từ `topology_metadata.json` (SSOT) và telemetry OpenFlow thực tế.

---

## 1. Mục tiêu và Kiến trúc Tổng quan

Thuật toán Điều phối Lưu lượng (Traffic Orchestration — Baseline 2 / Proposed Method) được triển khai trên nền tảng **Strategy Pattern** tại tầng SDN Controller (`controller/routing/cost_based.py` và `controller/baseline_cost_based_controller.py`), kết hợp với cơ chế bẻ luồng/khôi phục (`REROUTE` / `RESTORE`) tại tầng AI Orchestrator (`backend_ai/`).

1. **Hàm Chi phí Tuyến đường Đa mục tiêu (Cost-based Dynamic Routing):**
   $$Cost(p) = \alpha U_p + \beta D'_p + \gamma L_p$$
   - $U_p$: Mức sử dụng băng thông chuẩn hóa tại nút thắt cổ chai lớn nhất trên tuyến:
     $$U_p = \max_{(u,v) \in p} \frac{\text{BW}_{(u,v)}}{\text{Cap}_{(u,v)}}$$
   - $D'_p$: Độ trễ tích lũy toàn tuyến chuẩn hóa theo ngưỡng SLA (`sla_max_delay_ms` trong `policy_thresholds` của `topology_metadata.json`, theo chuẩn ITU-T G.114):
     $$D'_p = \min\left(1.0, \ \frac{\sum_{(u,v) \in p} \text{Delay}_{(u,v)}}{D_{\text{SLA}}}\right)$$
   - $L_p$: Xác suất mất gói tích lũy trên tuyến (từ OpenFlow Port Stats):
     $$L_p = 1 - \prod_{(u,v) \in p} (1 - \text{Loss}_{(u,v)})$$
   - $\alpha, \beta, \gamma$: Hệ số trọng số chuẩn hóa ($\alpha + \beta + \gamma = 1.0$, mặc định $\alpha=0.5, \beta=0.3, \gamma=0.2$), cấu hình linh hoạt theo profile dịch vụ.

2. **Kiến trúc Tách lớp (Decoupled Architecture):**
   - **Tầng Controller (`controller/baseline_cost_based_controller.py`):** Kế thừa `AutonomousSdnController`, ủy quyền việc tìm kiếm tuyến ứng viên (`get_candidate_paths`) và chấm điểm (`evaluate_path`) cho `CostBasedRoutingStrategy`.
   - **Tầng AI Decision & Orchestration (`backend_ai/`):** Đảm nhiệm vòng lặp giám sát định kỳ, dự báo lưu lượng, ra quyết định `REROUTE` / `RESTORE` trong `PolicyEngine` (`backend_ai/decision/policy.py`), và thực thi cài đặt/gỡ bỏ FlowMod đối xứng qua `FlowManager` (`backend_ai/adapters/sdn/flow_manager.py`). *(Xem chi tiết cơ chế này tại [`docs/REROUTE_RESTORE_MECHANISM.md`](./REROUTE_RESTORE_MECHANISM.md)).*

---

## 2. Sơ đồ Thuật toán Định tuyến theo Hàm Chi phí (`CostBasedRoutingStrategy`)

```mermaid
flowchart TD
    Start([Bắt đầu: BaselineCostBasedController.find_path src, dst]) --> CheckSame{src_dpid == dst_dpid?}
    CheckSame -- CÓ --> ReturnSelf([Trả về src_dpid])
    CheckSame -- KHÔNG --> GetCand[Gọi get_candidate_paths src, dst, links<br/>BFS tìm các tuyến loop-free:<br/>len p <= shortest_len + max_extra_hops]

    GetCand --> HasCand{Có tuyến ứng viên?}
    HasCand -- KHÔNG --> ReturnNone([Trả về None & Log ERROR])
    HasCand -- CÓ --> LoopCand[Duyệt từng tuyến ứng viên p]

    LoopCand --> CheckLink{Kiểm tra từng cạnh u, v:<br/>out_port != None, cap > 0, delay >= 0?}
    CheckLink -- KHÔNG --> InfCost[Gán Cost = inf, loại bỏ tuyến]
    CheckLink -- CÓ --> CalcMetrics[Tính U_p = max BW/Cap<br/>D_p = sum Delay_ms<br/>L_p = 1 - prod 1 - Loss]

    CalcMetrics --> GetSLA[Lấy denom_delay từ ref_max_delay_ms<br/>hoặc context.policy_thresholds 'sla_max_delay_ms'<br/>Thiếu -> Raise KeyError Fail-Fast]
    GetSLA --> ComputeCost[Gọi compute_multi_objective_cost<br/>Cost p = α*U_p + β*D'_p + γ*L_p]

    InfCost --> SortPaths
    ComputeCost --> SortPaths[Sắp xếp ứng viên theo:<br/>1. Cost p nhỏ nhất<br/>2. Số hop len p ngắn hơn]
    SortPaths --> ReturnBest([Trả về tuyến p* tối ưu nhất])
```

---

## 3. Giải thích Chi tiết & Mã nguồn Thực tế

### 3.1. Khởi tạo và Chuẩn hóa Trọng số (`controller/routing/cost_based.py`)
Trọng số $(\alpha, \beta, \gamma)$ được chuẩn hóa tự động về tổng $1.0$. Nếu tổng $\le 0$, hệ thống ném `ValueError` ngay lập tức:

```python
# controller/routing/cost_based.py
class CostBasedRoutingStrategy(BaseRoutingStrategy):
    def __init__(
        self,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2,
        max_extra_hops: int = 1,
        ref_max_delay_ms: Optional[float] = None
    ):
        total = alpha + beta + gamma
        if total <= 0:
            raise ValueError(f"Tổng trọng số alpha + beta + gamma phải > 0, nhận được: {total}")
        self.alpha = float(alpha) / total
        self.beta = float(beta) / total
        self.gamma = float(gamma) / total
        self.max_extra_hops = max_extra_hops
        self.ref_max_delay_ms = float(ref_max_delay_ms) if ref_max_delay_ms is not None else None
```

### 3.2. Chuẩn hóa Độ trễ theo SSOT — Không Hardcode `D_max` (Principle VIII.2 & X)
Thay vì hardcode `D_max = 50.0 ms`, `get_topology_ref_delay()` ưu tiên `self.ref_max_delay_ms`, sau đó đọc `sla_max_delay_ms` từ `context.policy_thresholds` (nạp từ `topology_metadata.json`). Nếu cả hai đều thiếu, hệ thống **Fail-Fast** bằng `KeyError`:

```python
# controller/routing/cost_based.py
    def get_topology_ref_delay(self, context: Any) -> float:
        if self.ref_max_delay_ms is not None and self.ref_max_delay_ms > 0:
            return self.ref_max_delay_ms

        policy_thresholds = getattr(context, "policy_thresholds", None)
        if isinstance(policy_thresholds, dict) and "sla_max_delay_ms" in policy_thresholds:
            sla_delay = policy_thresholds["sla_max_delay_ms"]
            if sla_delay is not None and float(sla_delay) > 0:
                return float(sla_delay)

        err_msg = (
            "[CostBasedRoutingStrategy CRITICAL ERROR] Thiếu thông số bắt buộc 'sla_max_delay_ms' "
            "trong 'policy_thresholds' tại topology_metadata.json hoặc self.ref_max_delay_ms! "
            "Hệ thống TỪ CHỐI silent fallback tự suy đoán để đảm bảo tính minh bạch dữ liệu."
        )
        raise KeyError(err_msg)
```

### 3.3. Đánh giá Tuyến đường & Chuẩn hóa Độ trễ theo SLA (`evaluate_path` & `compute_multi_objective_cost`)
Mỗi cạnh $(u, v)$ trên tuyến được kiểm tra tính toàn vẹn (`out_port`, `cap > 0`, `delay_ms >= 0`). Nếu thiếu thông số, tuyến bị phạt `float('inf')`. Tỷ lệ mất gói được chuẩn hóa về $[0.0, 1.0]$ (hỗ trợ cả thang đo tỷ lệ `0.0-1.0` lẫn phần trăm `0-100%`), sau đó tính toán qua hàm dùng chung `compute_multi_objective_cost` tại `backend_ai/decision/cost_math.py`:

```python
# backend_ai/decision/cost_math.py (Core Math SSOT - Chuẩn ITU-T G.114)
def compute_multi_objective_cost(
    utilization: float,
    delay_ms: float,
    loss_ratio: float,
    alpha: float,
    beta: float,
    gamma: float,
    sla_max_delay_ms: float,
) -> float:
    if sla_max_delay_ms is None or float(sla_max_delay_ms) <= 0:
        raise ValueError(
            f"[CostMath ERROR] sla_max_delay_ms bắt buộc phải > 0 (nạp từ metadata SSOT), nhận được: {sla_max_delay_ms}"
        )

    # 1. Thành phần Tải U_p (Bottleneck Utilization)
    norm_u = max(0.0, float(utilization))

    # 2. Thành phần Trễ D_p (SLA-Normalized Delay) theo chuẩn ITU-T G.114:
    # D_p = min(1.0, Delay_total(p) / D_SLA)
    norm_d = min(1.0, max(0.0, float(delay_ms) / float(sla_max_delay_ms)))

    # 3. Thành phần Mất gói L_p (Accumulated Packet Loss Rate):
    norm_l = min(1.0, max(0.0, float(loss_ratio)))

    cost = (float(alpha) * norm_u) + (float(beta) * norm_d) + (float(gamma) * norm_l)
    return round(cost, 4)
```

```python
# controller/routing/cost_based.py
        total_cost = compute_multi_objective_cost(
            utilization=max_util,
            delay_ms=total_delay_ms,
            loss_ratio=accumulated_loss,
            alpha=self.alpha,
            beta=self.beta,
            gamma=self.gamma,
            sla_max_delay_ms=denom_delay
        )
        return total_cost, max_util, total_delay_ms, accumulated_loss
```

Khi chọn tuyến tối ưu trong `calculate_path()`, các tuyến ứng viên được sắp xếp theo `(cost, len(p))` — ưu tiên `cost` nhỏ nhất, nếu hòa điểm thì chọn tuyến có số hop ngắn hơn.

### 3.4. Tích hợp vào Ryu Controller (`controller/baseline_cost_based_controller.py`)
`BaselineCostBasedController` kế thừa `AutonomousSdnController` (`controller/ryu_app.py`), tiêm `CostBasedRoutingStrategy` vào `routing_strategy`, và duy trì `port_bandwidth_map`, `port_loss_map` từ dữ liệu telemetry thực tế:

```python
# controller/baseline_cost_based_controller.py
class BaselineCostBasedController(AutonomousSdnController):
    def __init__(self, *args, alpha=0.5, beta=0.3, gamma=0.2, max_extra_hops=1, ref_max_delay_ms=None, **kwargs):
        self.strategy_instance = CostBasedRoutingStrategy(
            alpha=alpha, beta=beta, gamma=gamma,
            max_extra_hops=max_extra_hops, ref_max_delay_ms=ref_max_delay_ms
        )
        kwargs['routing_strategy'] = self.strategy_instance
        super(BaselineCostBasedController, self).__init__(*args, **kwargs)
        self.port_bandwidth_map: Dict[Any, float] = {}
        self.port_loss_map: Dict[Any, float] = {}
```

---

## 4. Bộ Kiểm thử & Benchmark Đối chứng 3 Thuật toán

1. **Unit Tests đã triển khai:**
   - [`tests/test_cost_based_routing.py`](../tests/test_cost_based_routing.py): Kiểm thử tính toán hàm $Cost(p)$ với các mức băng thông, độ trễ, mất gói khác nhau.
   - [`tests/test_baseline_cost_based.py`](../tests/test_baseline_cost_based.py): Kiểm thử `BaselineCostBasedController`.
   - [`tests/test_unit_routing_math.py`](../tests/test_unit_routing_math.py): Kiểm thử toán học định tuyến đa mục tiêu.

2. **Benchmark Đối chứng 3 Thuật toán (`tests/run_tri_algorithm_benchmark.py`):**
   - **Baseline 0:** `DijkstraRoutingStrategy` (Định tuyến tĩnh theo OSPF Cost / Shortest Path).
   - **Baseline 1:** `LeastLoadedRoutingStrategy` (Cân bằng tải động theo nút thắt băng thông).
   - **Baseline 2 (Proposed Method):** `BaselineCostBasedController` (`CostBasedRoutingStrategy`).
   - Các chỉ số đo lường: Tuyến được chọn, tải nút thắt nền (%), tỷ lệ mất gói (%), độ trễ RTT (ms), thông lượng hữu ích (Mbps), và giá trị $Cost(p)$.
