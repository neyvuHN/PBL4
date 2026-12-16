"""
Decision Engine: Autonomous Policy Evaluator
Logic ra quyết định điều phối tự trị dựa trên luật (ngưỡng tỷ lệ băng thông động nạp từ metadata) và kết quả dự đoán AI.
Đồng bộ động với cấu hình ngưỡng trong metadata mạng và đồ thị cấu trúc liên kết tổng quát.
Bộ ra quyết định điều phối đa mục tiêu (Multi-Objective AI Decision Engine) hoàn toàn động:
- Triệt tiêu 100% định kiến nhị phân PRIMARY / BACKUP theo Nguyên tắc XI.
- Tự động đánh giá chất lượng đường truyền đa ứng viên (Candidate Paths) theo hàm chi phí đa mục tiêu:
    Cost(p) = alpha * U_p + beta * D'_p + gamma * L_p
  Trong đó:
    U_p: Tải thắt cổ chai dự kiến (Throughput Utilization)
    D'_p: Độ trễ chuẩn hóa danh định (Normalized Delay)
    L_p: Tỷ lệ rơi gói (Packet Loss Rate)
- Tự động bẻ tuyến (REROUTE) sang tuyến có Cost nhỏ nhất khi tải vượt ngưỡng.
- Tự động phục hồi (RESTORE) về tuyến mặc định Dijkstra (default_path_id) khi tải hạ nhiệt an toàn.
"""

import sys
import os
import time
import logging
import threading
from typing import Dict, Any, Tuple, List, Optional

# Đảm bảo nhận diện thư mục gốc của project PBL4
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend_ai.services.topology_service import topology_service
from backend_ai.decision.cost_math import compute_multi_objective_cost

logger = logging.getLogger("backend_ai.decision.policy")


class AutonomousPolicyEngine:
    """Khối ra quyết định điều phối lưu lượng mạng đa mục tiêu, độc lập cấu trúc topology."""

    def __init__(
        self,
        capacity_mbps: Optional[float] = None,
        surge_threshold_ratio: Optional[float] = None,
        restore_ratio: Optional[float] = None,
        cooldown_sec: Optional[float] = None,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2,
        consecutive_normal_count: Optional[int] = None
    ):
        policy_cfg = (getattr(topology_service, "metadata", None) or {}).get("policy_thresholds", {})

        if surge_threshold_ratio is not None:
            self.surge_threshold_ratio = float(surge_threshold_ratio)
        else:
            if "congestion_ratio" not in policy_cfg:
                raise KeyError("[PolicyEngine ERROR] Thiếu 'congestion_ratio' trong 'policy_thresholds' của metadata! (Principle X)")
            self.surge_threshold_ratio = float(policy_cfg["congestion_ratio"])

        if restore_ratio is not None:
            self.restore_ratio = float(restore_ratio)
        else:
            if "restore_ratio" not in policy_cfg:
                raise KeyError("[PolicyEngine ERROR] Thiếu 'restore_ratio' trong 'policy_thresholds' của metadata! (Principle X)")
            self.restore_ratio = float(policy_cfg["restore_ratio"])

        # Kiểm tra tính hợp lệ và khoảng trễ Hysteresis (khắc phục Mục 6.22)
        if not (0.1 <= self.surge_threshold_ratio <= 1.0):
            raise ValueError(f"[PolicyEngine ERROR] surge_threshold_ratio phải nằm trong [0.1, 1.0], nhận: {self.surge_threshold_ratio}")
        if not (0.05 <= self.restore_ratio < self.surge_threshold_ratio):
            raise ValueError(
                f"[PolicyEngine ERROR] restore_ratio ({self.restore_ratio}) phải nằm trong [0.05, 1.0] "
                f"và nhỏ hơn surge_threshold_ratio ({self.surge_threshold_ratio}) để đảm bảo Hysteresis! (Principle VII & VIII.2)"
            )

        # Nạp chuẩn hóa SLA độ trễ từ SSOT metadata (khắc phục Mục 6.3)
        if "sla_max_delay_ms" not in policy_cfg:
            raise KeyError("[PolicyEngine ERROR] Thiếu 'sla_max_delay_ms' trong 'policy_thresholds' của metadata! (Principle X)")
        self.sla_max_delay_ms = float(policy_cfg["sla_max_delay_ms"])
        if self.sla_max_delay_ms <= 0:
            raise ValueError(f"[PolicyEngine ERROR] 'sla_max_delay_ms' phải > 0, nhận được: {self.sla_max_delay_ms}")

        # Nạp thời gian giữ ổn định (Cooldown / Dwell Time) chống Route Flapping từ SSOT metadata (Principle X)
        if cooldown_sec is not None:
            self.cooldown_sec = float(cooldown_sec)
        else:
            if "cooldown_sec" not in policy_cfg:
                raise KeyError("[PolicyEngine ERROR] Thiếu 'cooldown_sec' trong 'policy_thresholds' của metadata! (Principle X)")
            self.cooldown_sec = float(policy_cfg["cooldown_sec"])
        if self.cooldown_sec < 0:
            raise ValueError(f"[PolicyEngine ERROR] 'cooldown_sec' phải >= 0, nhận được: {self.cooldown_sec}")

        self._last_transition_time: Optional[float] = None
        self._last_transition_action: Optional[str] = None

        # Khởi tạo dung lượng đường truyền chuẩn xác từ metadata / topology_service (khắc phục Mục 6.5)
        if capacity_mbps is not None:
            self.capacity_mbps = float(capacity_mbps)
        else:
            try:
                transit_discovery = topology_service.discover_transit_paths()
                default_pid = transit_discovery.get("default_path_id")
                sorted_paths = transit_discovery.get("sorted_paths", [])
                default_obj = next((p for p in sorted_paths if str(p.get("path_id")) == str(default_pid)), None)
                if default_obj and "capacity_mbps" in default_obj:
                    self.capacity_mbps = float(default_obj["capacity_mbps"])
                else:
                    ref_bw = policy_cfg.get("reference_bandwidth_mbps")
                    if ref_bw is not None:
                        self.capacity_mbps = float(ref_bw)
                    else:
                        raise KeyError(
                            f"[PolicyEngine ERROR] Không tìm thấy default_path '{default_pid}' trong sorted_paths "
                            f"và thiếu 'reference_bandwidth_mbps' trong metadata! (Principle VIII.2 & VIII.6: cấm đoán mò sorted_paths[0])"
                        )
            except Exception as e:
                logger.error(f"[PolicyEngine ERROR] Không thể khởi tạo capacity_mbps từ topology_service/metadata: {e}", exc_info=True)
                raise

        # Khắc phục Mục 6.29: Kiểm tra fail-fast capacity_mbps phải > 0 theo Principle VIII.2 & X.3
        if self.capacity_mbps <= 0:
            raise ValueError(f"[PolicyEngine ERROR] capacity_mbps phải > 0, nhận được: {self.capacity_mbps}")

        self.surge_threshold_mbps = round(self.capacity_mbps * self.surge_threshold_ratio, 2)
        self.restore_threshold_mbps = round(self.capacity_mbps * self.restore_ratio, 2)
        
        # Trọng số hàm chi phí đa mục tiêu: Cost(p) = alpha*U + beta*D + gamma*L
        # Tự động chuẩn hóa tổng trọng số về 1.0; ném ValueError nếu trọng số âm hoặc tổng <= 0 (khắc phục Mục 6.16)
        if alpha < 0 or beta < 0 or gamma < 0:
            raise ValueError(f"[PolicyEngine ERROR] Trọng số alpha, beta, gamma phải >= 0! Nhận: alpha={alpha}, beta={beta}, gamma={gamma}")
        total_w = alpha + beta + gamma
        if total_w <= 0:
            raise ValueError(f"[PolicyEngine ERROR] Tổng trọng số (alpha + beta + gamma) phải > 0! Nhận: {total_w}")
        self.alpha = alpha / total_w
        self.beta = beta / total_w
        self.gamma = gamma / total_w

        # Bộ đếm chu kỳ trễ Hysteresis chống Route Flapping (Principle VII & VIII)
        # Nạp từ tham số hoặc metadata nếu có, mặc định là 3 chu kỳ liên tiếp
        if consecutive_normal_count is not None:
            self.consecutive_normal_threshold = int(consecutive_normal_count)
        else:
            self.consecutive_normal_threshold = int(policy_cfg.get("consecutive_normal_count", 3))

        if self.consecutive_normal_threshold < 1:
            raise ValueError(
                f"[PolicyEngine ERROR] consecutive_normal_count phải >= 1, nhận: {self.consecutive_normal_threshold}"
            )
        self._consecutive_normal_count = 0
        self._state_lock = threading.Lock()

    def reset_state(self) -> None:
        """Reset bộ đếm trạng thái nội bộ của PolicyEngine (Clean State)."""
        with self._state_lock:
            self._consecutive_normal_count = 0

    def set_threshold_ratio(self, ratio: float) -> None:
        """Cập nhật tỷ lệ ngưỡng kích hoạt trong runtime (Hot-Reloading)."""
        ratio_f = float(ratio)
        if not (0.1 <= ratio_f <= 1.0):
            raise ValueError(f"[PolicyEngine ERROR] surge_threshold_ratio phải nằm trong khoảng [0.1, 1.0], nhận được: {ratio_f}")
        if ratio_f <= self.restore_ratio:
            raise ValueError(
                f"[PolicyEngine ERROR] surge_threshold_ratio ({ratio_f}) phải lớn hơn restore_ratio ({self.restore_ratio}) "
                f"để đảm bảo Hysteresis chống Route Flapping! (Principle VII & VIII.2)"
            )
        self.surge_threshold_ratio = ratio_f
        self.surge_threshold_mbps = round(self.capacity_mbps * self.surge_threshold_ratio, 2)
        logger.info(f"[PolicyEngine] Đã cập nhật ngưỡng kích hoạt: {self.surge_threshold_ratio * 100:.1f}%")

    def calculate_path_cost(
        self,
        candidate: Dict[str, Any],
        traffic_demand_mbps: float,
        live_metrics: Optional[Dict[str, Any]] = None
    ) -> float:
        """
        Tính toán hàm chi phí tổng hợp đa mục tiêu (Multi-Objective Cost):
        Cost(p) = alpha * U_p + beta * D'_p + gamma * L_p
        """
        if "capacity_mbps" not in candidate:
            raise KeyError(
                f"[PolicyEngine ERROR] Candidate path '{candidate.get('path_id')}' thiếu trường bắt buộc 'capacity_mbps'! (Principle VIII.2 & VIII.8)"
            )
        cap = float(candidate["capacity_mbps"])
        if cap <= 0:
            return float("inf")

        # 1. Thành phần tải U_p (Utilization ước tính khi dồn luồng sang tuyến này)
        raw_util = max(0.0, traffic_demand_mbps / cap)

        # 2. Thành phần trễ (ưu tiên latency_ms từ live_metrics nếu có, ngược lại dùng base_delay_ms)
        if "path_id" not in candidate or not str(candidate["path_id"]).strip():
            raise KeyError(
                "[PolicyEngine ERROR] Candidate path thiếu trường bắt buộc 'path_id' hoặc 'path_id' rỗng! (Principle X.2 & VIII.8)"
            )
        path_id = str(candidate["path_id"]).strip()

        # Chuẩn hóa tra cứu hỗ trợ đa hình kiểu key (str vs int) trong live_metrics (khắc phục Mục 6.23)
        metric_entry = None
        if live_metrics:
            metric_entry = live_metrics.get(path_id)
            if metric_entry is None and (path_id.isdigit() or (path_id.startswith("-") and path_id[1:].isdigit())):
                metric_entry = live_metrics.get(int(path_id))

        if "base_delay_ms" not in candidate:
            raise KeyError(
                f"[PolicyEngine ERROR] Candidate path '{path_id}' thiếu trường bắt buộc 'base_delay_ms'! (Principle VIII.2 & VIII.8)"
            )
        effective_delay = float(candidate["base_delay_ms"])
        if metric_entry:
            live_latency = float(metric_entry.get("latency_ms", 0.0))
            if live_latency > 0:
                effective_delay = live_latency

        # 3. Thành phần mất gói L_p (từ live probe telemetry nếu có, quy đổi về [0.0, 1.0])
        loss_pct = 0.0
        if metric_entry:
            loss_pct = float(metric_entry.get("loss_pct", 0.0))
        loss_ratio = max(0.0, min(1.0, loss_pct / 100.0))

        # Tính toán chi phí liên hợp qua Core Math SSOT (ITU-T G.114 D_SLA)
        return compute_multi_objective_cost(
            utilization=raw_util,
            delay_ms=effective_delay,
            loss_ratio=loss_ratio,
            alpha=self.alpha,
            beta=self.beta,
            gamma=self.gamma,
            sla_max_delay_ms=self.sla_max_delay_ms
        )

    def evaluate(
        self,
        current_bw: float,
        predicted_bw: float,
        active_path_id: Optional[str] = None,
        candidate_paths: Optional[List[Dict[str, Any]]] = None,
        default_path_id: Optional[str] = None,
        live_metrics: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Đánh giá ngưỡng tải và chọn tuyến điều khiển tối ưu:
        - "REROUTE": Nếu predicted_bw hoặc current_bw >= ngưỡng kích hoạt của tuyến hiện tại.
          Tự động chấm điểm toàn bộ candidate_paths và chọn tuyến thay thế có Cost(p) nhỏ nhất.
        - "RESTORE": Nếu băng thông giảm an toàn dưới ngưỡng phục hồi và đang không ở tuyến mặc định.
          Tự động đưa luồng trở về tuyến mặc định (default_path_id).
        - "NONE": Giữ nguyên trạng thái hiện tại.
        """
        # Khắc phục Mục 6.31: Kiểm tra fail-fast miền giá trị vật lý của băng thông đầu vào (Principle II & VIII.2)
        if current_bw < 0 or predicted_bw < 0:
            raise ValueError(
                f"[PolicyEngine ERROR] Băng thông không thể âm! (current_bw={current_bw}, predicted_bw={predicted_bw})"
            )

        # 1. Khám phá danh sách các tuyến khả dụng từ TopologyService nếu chưa được truyền vào
        if candidate_paths is None or default_path_id is None:
            try:
                transit_discovery = topology_service.discover_transit_paths()
                candidate_paths = candidate_paths if candidate_paths is not None else transit_discovery.get("sorted_paths", [])
                default_path_id = default_path_id if default_path_id is not None else str(transit_discovery.get("default_path_id", ""))
                if not candidate_paths or not default_path_id:
                    raise KeyError(
                        "[PolicyEngine ERROR] topology_service.discover_transit_paths() không trả về candidate_paths hoặc default_path_id hợp lệ!"
                    )
            except Exception as e:
                logger.error(f"[PolicyEngine ERROR] Không thể nạp transit paths từ topology_service: {e}", exc_info=True)
                raise

        # 2. Định danh tuyến hiện tại (active_path_id)
        curr_path = str(active_path_id or default_path_id).strip()

        # 3. Xác định dung lượng của tuyến hiện tại để tính ngưỡng động (khắc phục Mục 6.4 & 6.9: Fail-Fast ngay, không fallback self.capacity_mbps)
        curr_obj = next((p for p in candidate_paths if str(p.get("path_id")) == curr_path), None)
        if not curr_obj or "capacity_mbps" not in curr_obj:
            raise KeyError(
                f"[PolicyEngine ERROR] Tuyến '{curr_path}' không tồn tại hoặc thiếu 'capacity_mbps' trong candidate_paths! "
                f"Fail-Fast theo Principle VIII & X."
            )
        active_capacity = float(curr_obj["capacity_mbps"])
        if active_capacity <= 0:
            raise ValueError(
                f"[PolicyEngine ERROR] Tuyến hiện tại '{curr_path}' có dung lượng không hợp lệ (<= 0): {active_capacity} Mbps! (Principle VIII.2 & X.3)"
            )

        # Xác định dung lượng của tuyến mặc định để tính ngưỡng khôi phục (khắc phục Mục 6.10: chống Permanent Starvation & Route Flapping)
        default_obj = next((p for p in candidate_paths if str(p.get("path_id")) == str(default_path_id)), None)
        if not default_obj or "capacity_mbps" not in default_obj:
            raise KeyError(
                f"[PolicyEngine ERROR] default_path_id '{default_path_id}' không hợp lệ hoặc thiếu 'capacity_mbps' trong candidate_paths! "
                f"Fail-Fast theo Principle VIII & X."
            )
        default_capacity = float(default_obj["capacity_mbps"])
        if default_capacity <= 0:
            raise ValueError(
                f"[PolicyEngine ERROR] Tuyến mặc định '{default_path_id}' có dung lượng không hợp lệ (<= 0): {default_capacity} Mbps! (Principle VIII.2 & X.3)"
            )

        surge_trigger_bw = round(active_capacity * self.surge_threshold_ratio, 2)
        restore_trigger_bw = round(default_capacity * self.restore_ratio, 2)

        max_bw = max(current_bw, predicted_bw)

        # Kiểm tra thời gian giữ ổn định (Cooldown / Dwell Time) chống Route Flapping
        if self.cooldown_sec > 0 and self._last_transition_time is not None:
            elapsed = time.monotonic() - self._last_transition_time
            if elapsed < self.cooldown_sec:
                remaining = round(self.cooldown_sec - elapsed, 1)
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": curr_path,
                    "target_capacity_mbps": active_capacity,
                    "reason": (
                        f"Đang trong thời gian ổn định (Cooldown còn {remaining:.1f}s / {self.cooldown_sec:.1f}s "
                        f"sau lệnh {self._last_transition_action}). Giữ nguyên tuyến {curr_path} chống Route Flapping."
                    )
                }

        # 4. KỊCH BẢN RESTORE: Lưu lượng hạ nhiệt an toàn và đang ở tuyến bị bẻ (khác default_path_id)
        # Yêu cầu bộ đếm chu kỳ trễ Hysteresis (ít nhất consecutive_normal_threshold chu kỳ liên tiếp)
        # để chống Route Flapping (khắc phục Case 5, Principle VII & VIII).
        if default_path_id and curr_path != str(default_path_id):
            if max_bw < restore_trigger_bw:
                with self._state_lock:
                    self._consecutive_normal_count += 1
                    current_count = self._consecutive_normal_count

                if current_count >= self.consecutive_normal_threshold:
                    with self._state_lock:
                        self._consecutive_normal_count = 0  # Đã kích hoạt RESTORE, reset bộ đếm
                    return "RESTORE", {
                        "action": "RESTORE",
                        "target_path_id": str(default_path_id),
                        "target_capacity_mbps": default_capacity,
                        "consecutive_normal_cycles": current_count,
                        "reason": (
                            f"Lưu lượng mạng đã hạ nhiệt an toàn liên tục {current_count} chu kỳ "
                            f"({max_bw:.1f} Mbps < {restore_trigger_bw:.1f} Mbps của tuyến mặc định {default_path_id}). "
                            f"Tự động khôi phục về tuyến mặc định {default_path_id} (Dijkstra Shortest Path)."
                        )
                    }
                else:
                    return "NONE", {
                        "action": "NONE",
                        "target_path_id": curr_path,
                        "target_capacity_mbps": active_capacity,
                        "consecutive_normal_cycles": current_count,
                        "reason": (
                            f"Lưu lượng hạ nhiệt ({max_bw:.1f} Mbps < {restore_trigger_bw:.1f} Mbps) "
                            f"nhưng đang trong vùng đệm trễ Hysteresis: {current_count}/{self.consecutive_normal_threshold} "
                            f"chu kỳ liên tiếp. Chưa đủ điều kiện an toàn để RESTORE."
                        )
                    }
            else:
                # Tải không còn dưới ngưỡng restore -> Reset bộ đếm chu kỳ bình thường
                with self._state_lock:
                    self._consecutive_normal_count = 0
        else:
            with self._state_lock:
                self._consecutive_normal_count = 0

        # 5. KỊCH BẢN REROUTE: Tải vượt ngưỡng kích hoạt
        if max_bw >= surge_trigger_bw:
            # Lọc bỏ tuyến đang nghẽn ra khỏi tập ứng viên (khắc phục Mục 6.15: không dùng .get("capacity_mbps", 0))
            alt_candidates = []
            for p in candidate_paths:
                if "path_id" not in p or not str(p["path_id"]).strip():
                    raise KeyError("[PolicyEngine ERROR] Tuyến ứng viên thiếu trường bắt buộc 'path_id'! (Principle X.2 & VIII.8)")
                if "capacity_mbps" not in p:
                    raise KeyError(f"[PolicyEngine ERROR] Tuyến ứng viên '{p['path_id']}' thiếu trường bắt buộc 'capacity_mbps'! (Principle VIII.1 & X.2)")
                p_id = str(p["path_id"]).strip()
                if p_id != curr_path:
                    alt_candidates.append(p)

            if not alt_candidates:
                # Khắc phục Mục 6.18 & 6.28: Chuẩn hóa hợp đồng trả về, có target_path_id và target_capacity_mbps
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": curr_path,
                    "target_capacity_mbps": active_capacity,
                    "reason": (
                        f"Tải cao ({max_bw:.1f} Mbps >= {surge_trigger_bw:.1f} Mbps) nhưng "
                        f"không có tuyến ứng viên thay thế nào khả dụng trên đồ thị."
                    )
                }

            # Chấm điểm toàn bộ các tuyến thay thế theo hàm Cost đa mục tiêu
            scored_candidates = []
            for cand in alt_candidates:
                cost_val = self.calculate_path_cost(cand, max_bw, live_metrics)
                scored_candidates.append({
                    "candidate": cand,
                    "cost": cost_val,
                    "capacity_mbps": float(cand["capacity_mbps"]),
                    "path_id": str(cand["path_id"]).strip()
                })

            # Sắp xếp theo: 1. Cost nhỏ nhất -> 2. Capacity lớn nhất -> 3. Path ID tất định
            scored_candidates.sort(key=lambda x: (x["cost"], -x["capacity_mbps"], x["path_id"]))
            best_candidate = scored_candidates[0]["candidate"]
            best_path_id = str(best_candidate["path_id"]).strip()
            best_cost = scored_candidates[0]["cost"]

            # Nếu mọi tuyến ứng viên thay thế đều hỏng/không khả dụng (best_cost == inf), không REROUTE (khắc phục Mục 6.24 & 6.28)
            if best_cost == float("inf"):
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": curr_path,
                    "target_capacity_mbps": active_capacity,
                    "reason": (
                        f"Tải cao ({max_bw:.1f} Mbps >= {surge_trigger_bw:.1f} Mbps) nhưng "
                        f"mọi tuyến ứng viên thay thế đều không khả dụng (Cost = inf)."
                    )
                }

            self._last_transition_time = time.monotonic()
            self._last_transition_action = "REROUTE"
            return "REROUTE", {
                "action": "REROUTE",
                "target_path_id": best_path_id,
                "target_capacity_mbps": float(best_candidate["capacity_mbps"]),
                "cost": best_cost,
                "reason": (
                    f"Lưu lượng dự báo ({max_bw:.1f} Mbps) vượt quá ngưỡng an toàn "
                    f"{int(self.surge_threshold_ratio * 100)}% ({surge_trigger_bw:.1f} Mbps của tuyến {curr_path}). "
                    f"Tự động nắn luồng sang tuyến tối ưu {best_path_id} (Cost={best_cost:.3f}, "
                    f"Cap={best_candidate['capacity_mbps']}M, Delay={best_candidate['base_delay_ms']}ms)."
                )
            }

        # 6. KỊCH BẢN NONE: Hoạt động bình thường (khắc phục Mục 6.28: bổ sung target_capacity_mbps)
        return "NONE", {
            "action": "NONE",
            "target_path_id": curr_path,
            "target_capacity_mbps": active_capacity,
            "reason": f"Mạng hoạt động bình thường trên tuyến {curr_path} ({max_bw:.1f} Mbps / {active_capacity:.1f} Mbps)."
        }


class _LazyPolicyEngineProxy:
    """Proxy lười (Lazy Singleton Proxy) trì hoãn khởi tạo AutonomousPolicyEngine cho tới khi được truy cập thực tế (khắc phục Mục 6.20 & 6.25)."""

    def __init__(self) -> None:
        self.__dict__["_instance"] = None
        self.__dict__["_lock"] = threading.Lock()

    def _get_instance(self) -> AutonomousPolicyEngine:
        if self.__dict__["_instance"] is None:
            with self.__dict__["_lock"]:
                if self.__dict__["_instance"] is None:
                    self.__dict__["_instance"] = AutonomousPolicyEngine()
        return self.__dict__["_instance"]

    def reload(self) -> AutonomousPolicyEngine:
        """
        Tái thiết lập instance PolicyEngine để nạp lại ngưỡng và dung lượng mới từ metadata SSOT (Principle IX.1 & X).
        Khử triệt để hiện tượng Split-Brain cache khi metadata được nạp lại trong lifespan.
        """
        with self.__dict__["_lock"]:
            self.__dict__["_instance"] = AutonomousPolicyEngine()
            return self.__dict__["_instance"]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get_instance(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in ("_instance", "_lock") or name in dir(self.__class__):
            self.__dict__[name] = value
        else:
            setattr(self._get_instance(), name, value)

    def __delattr__(self, name: str) -> None:
        if name in self.__dict__:
            del self.__dict__[name]
        else:
            delattr(self._get_instance(), name)

    def __repr__(self) -> str:
        return f"<LazyPolicyEngineProxy(initialized={self.__dict__['_instance'] is not None})>"


policy_engine = _LazyPolicyEngineProxy()


def get_policy_engine() -> AutonomousPolicyEngine:
    """Hàm lấy singleton PolicyEngine theo cơ chế Lazy Initialization."""
    return policy_engine._get_instance()


def reload_policy_engine() -> AutonomousPolicyEngine:
    """Hàm nạp lại PolicyEngine theo metadata SSOT mới nhất (Principle IX.1 & X)."""
    return policy_engine.reload()

