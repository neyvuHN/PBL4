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
from dataclasses import dataclass, field
from typing import Dict, Any, Tuple, List, Optional

# Đảm bảo nhận diện thư mục gốc của project PBL4
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend_ai.services.topology_service import topology_service
from backend_ai.decision.cost_math import compute_multi_objective_cost

logger = logging.getLogger("backend_ai.decision.policy")


@dataclass(frozen=True)
class ScalingPolicyConfig:
    """Cấu hình ngưỡng Dynamic Bandwidth Scaling nạp từ metadata SSOT (FR-001)."""

    safety_margin_ratio: float
    scale_down_ratio: float
    scale_down_hold_sec: float

    @classmethod
    def from_metadata(cls, policy_cfg: Dict[str, Any], congestion_ratio: float) -> "ScalingPolicyConfig":
        """Phân tích và kiểm tra fail-fast bộ tham số scaling từ policy_thresholds."""
        required = ("safety_margin_ratio", "scale_down_ratio", "scale_down_hold_sec")
        for key in required:
            if key not in policy_cfg or policy_cfg[key] is None:
                raise KeyError(
                    f"[PolicyEngine ERROR] Thiếu '{key}' trong 'policy_thresholds' của metadata! (FR-001 & Principle X)"
                )
            if isinstance(policy_cfg[key], bool):
                raise ValueError(
                    f"[PolicyEngine ERROR] '{key}' trong 'policy_thresholds' không thể là kiểu boolean."
                )

        safety_margin = float(policy_cfg["safety_margin_ratio"])
        scale_down_ratio = float(policy_cfg["scale_down_ratio"])
        hold_sec = float(policy_cfg["scale_down_hold_sec"])

        if not (0.0 <= safety_margin <= 1.0):
            raise ValueError(
                f"[PolicyEngine ERROR] safety_margin_ratio phải nằm trong [0.0, 1.0], nhận: {safety_margin}"
            )
        if not (0.05 <= scale_down_ratio < congestion_ratio):
            raise ValueError(
                f"[PolicyEngine ERROR] scale_down_ratio ({scale_down_ratio}) phải nằm trong [0.05, congestion_ratio={congestion_ratio})."
            )
        if hold_sec <= 0.0:
            raise ValueError(
                f"[PolicyEngine ERROR] scale_down_hold_sec phải > 0.0, nhận: {hold_sec}"
            )

        return cls(
            safety_margin_ratio=safety_margin,
            scale_down_ratio=scale_down_ratio,
            scale_down_hold_sec=hold_sec,
        )


@dataclass
class ScalingTargetLink:
    """Thông tin một liên kết thành phần trên tuyến được nâng/hạ băng thông."""

    pair_key: str
    src: str
    src_port: int
    dst: str
    dst_port: int
    baseline_capacity_mbps: float
    target_capacity_mbps: float
    scaling_cost_per_mbps: float

    def to_executor_payload(self, rate_mbps: Optional[float] = None) -> Dict[str, Any]:
        """Xuất payload gửi tới MininetScalingAgent / TopologyService."""
        return {
            "pair_key": self.pair_key,
            "src": self.src,
            "src_port": int(self.src_port),
            "dst": self.dst,
            "dst_port": int(self.dst_port),
            "baseline_capacity_mbps": float(self.baseline_capacity_mbps),
            "rate_mbps": float(self.target_capacity_mbps if rate_mbps is None else rate_mbps),
        }


@dataclass
class PathScalingEntry:
    """Trạng thái mở rộng băng thông độc lập của từng tuyến WAN (Multi-WAN Scaling)."""

    path_id: str
    baseline_capacity_mbps: float
    effective_capacity_mbps: float
    scaled_links: List[ScalingTargetLink] = field(default_factory=list)
    scale_down_since_monotonic: Optional[float] = None
    scaling_cost_per_mbps: float = 0.0

    def to_public_dict(self, now_monotonic: Optional[float] = None) -> Dict[str, Any]:
        elapsed = 0.0
        if self.scale_down_since_monotonic is not None:
            now_val = time.monotonic() if now_monotonic is None else float(now_monotonic)
            elapsed = round(max(0.0, now_val - self.scale_down_since_monotonic), 2)
        return {
            "path_id": self.path_id,
            "baseline_capacity_mbps": float(self.baseline_capacity_mbps),
            "effective_capacity_mbps": float(self.effective_capacity_mbps),
            "scale_down_elapsed_sec": elapsed,
        }


@dataclass
class ScalingState:
    """Trạng thái runtime của Dynamic Bandwidth Scaling (hỗ trợ đồng thời nhiều WAN - FR-008, FR-009)."""

    is_scaled: bool = False
    scaled_path_id: Optional[str] = None
    baseline_capacity_mbps: Optional[float] = None
    effective_capacity_mbps: Optional[float] = None
    scaled_links: List[ScalingTargetLink] = field(default_factory=list)
    scaled_paths: Dict[str, PathScalingEntry] = field(default_factory=dict)
    scale_down_hold_sec: float = 0.0
    scale_down_since_monotonic: Optional[float] = None
    last_scaling_action: str = "NONE"
    last_scaling_path_id: Optional[str] = None
    last_scaling_reason: str = ""
    last_scaling_error: Optional[str] = None

    def sync_primary_fields(self, preferred_path_id: Optional[str] = None) -> None:
        """Đồng bộ các trường tóm tắt top-level từ danh sách scaled_paths để tương thích ngược API/UI."""
        if not self.scaled_paths:
            self.is_scaled = False
            self.scaled_path_id = None
            self.baseline_capacity_mbps = None
            self.effective_capacity_mbps = None
            self.scaled_links = []
            self.scale_down_since_monotonic = None
            return

        self.is_scaled = True
        chosen_pid: Optional[str] = None
        if preferred_path_id is not None and str(preferred_path_id) in self.scaled_paths:
            chosen_pid = str(preferred_path_id)
        elif self.scaled_path_id is not None and str(self.scaled_path_id) in self.scaled_paths:
            chosen_pid = str(self.scaled_path_id)
        else:
            chosen_pid = sorted(self.scaled_paths.keys())[0]

        entry = self.scaled_paths[chosen_pid]
        self.scaled_path_id = entry.path_id
        self.baseline_capacity_mbps = float(entry.baseline_capacity_mbps)
        self.effective_capacity_mbps = float(entry.effective_capacity_mbps)
        self.scaled_links = list(entry.scaled_links)
        self.scale_down_since_monotonic = entry.scale_down_since_monotonic

    def to_public_dict(self, now_monotonic: Optional[float] = None) -> Dict[str, Any]:
        """Xuất bản sao read-only phục vụ TelemetryService và NetworkStatusResponse."""
        elapsed = 0.0
        if self.is_scaled and self.scaled_path_id and str(self.scaled_path_id) in self.scaled_paths:
            entry = self.scaled_paths[str(self.scaled_path_id)]
            if entry.scale_down_since_monotonic is not None:
                now_val = time.monotonic() if now_monotonic is None else float(now_monotonic)
                elapsed = round(max(0.0, now_val - entry.scale_down_since_monotonic), 2)
        elif self.is_scaled and self.scale_down_since_monotonic is not None:
            now_val = time.monotonic() if now_monotonic is None else float(now_monotonic)
            elapsed = round(max(0.0, now_val - self.scale_down_since_monotonic), 2)

        ordered_paths = [
            self.scaled_paths[k].to_public_dict(now_monotonic=now_monotonic)
            for k in sorted(self.scaled_paths.keys())
        ]
        return {
            "is_scaled": bool(self.is_scaled),
            "scaled_path_id": self.scaled_path_id,
            "baseline_capacity_mbps": self.baseline_capacity_mbps,
            "effective_capacity_mbps": self.effective_capacity_mbps,
            "scale_down_hold_sec": float(self.scale_down_hold_sec),
            "scale_down_elapsed_sec": elapsed,
            "scaled_paths": ordered_paths,
            "last_scaling_action": self.last_scaling_action,
            "last_scaling_path_id": self.last_scaling_path_id,
            "last_scaling_reason": self.last_scaling_reason,
            "last_scaling_error": self.last_scaling_error,
        }


class AutonomousPolicyEngine:
    """Khối ra quyết định điều phối lưu lượng mạng đa mục tiêu, độc lập cấu trúc topology."""

    def __init__(
        self,
        capacity_mbps: Optional[float] = None,
        surge_threshold_ratio: Optional[float] = None,
        restore_ratio: Optional[float] = None,
        alpha: float = 0.5,
        beta: float = 0.3,
        gamma: float = 0.2,
        consecutive_normal_count: Optional[int] = None,
        cooldown_sec: Optional[float] = None,
        cost_hysteresis_margin: Optional[float] = None,
        policy_thresholds: Optional[Dict[str, Any]] = None,
    ):
        policy_cfg = (
            policy_thresholds
            if policy_thresholds is not None
            else ((getattr(topology_service, "metadata", None) or {}).get("policy_thresholds", {}))
        )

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
                        if isinstance(ref_bw, bool):
                            raise ValueError(
                                f"[PolicyEngine ERROR] 'reference_bandwidth_mbps' không thể là kiểu boolean: {ref_bw!r}"
                            )
                        # WARNING: FALLBACK - Dùng reference_bandwidth_mbps từ metadata khi chưa có default_path trong sorted_paths
                        logger.warning(
                            f"[PolicyEngine WARNING] Không tìm thấy default_path '{default_pid}' trong sorted_paths; "
                            f"dùng fallback 'reference_bandwidth_mbps'={ref_bw} Mbps từ metadata."
                        )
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
        raw_cooldown = cooldown_sec if cooldown_sec is not None else policy_cfg.get("cooldown_sec", 0.0)
        if isinstance(raw_cooldown, bool):
            raise ValueError(f"[PolicyEngine ERROR] cooldown_sec không thể là kiểu boolean: {raw_cooldown!r}")
        self.cooldown_sec = float(raw_cooldown)
        if self.cooldown_sec < 0.0:
            raise ValueError(f"[PolicyEngine ERROR] cooldown_sec phải >= 0.0, nhận: {self.cooldown_sec}")

        raw_margin = (
            cost_hysteresis_margin
            if cost_hysteresis_margin is not None
            else policy_cfg.get("cost_hysteresis_margin", 0.05)
        )
        if isinstance(raw_margin, bool):
            raise ValueError(f"[PolicyEngine ERROR] cost_hysteresis_margin không thể là kiểu boolean: {raw_margin!r}")
        self.cost_hysteresis_margin = float(raw_margin)
        if self.cost_hysteresis_margin < 0.0:
            raise ValueError(
                f"[PolicyEngine ERROR] cost_hysteresis_margin phải >= 0.0, nhận: {self.cost_hysteresis_margin}"
            )

        self._consecutive_normal_count = 0
        self._last_steer_monotonic: Optional[float] = None
        self._state_lock = threading.Lock()

        # Nạp cấu hình Dynamic Bandwidth Scaling (fail-fast nếu khai báo sai; nếu metadata thiếu key thì fail-fast khi evaluate_scaling)
        self._scaling_config: Optional[ScalingPolicyConfig] = None
        self._scaling_config_error: Optional[Exception] = None
        scaling_keys = ("safety_margin_ratio", "scale_down_ratio", "scale_down_hold_sec")
        if any(k in policy_cfg for k in scaling_keys):
            self._scaling_config = ScalingPolicyConfig.from_metadata(policy_cfg, self.surge_threshold_ratio)
        else:
            self._scaling_config_error = KeyError(
                "[PolicyEngine ERROR] Thiếu tham số scaling ('safety_margin_ratio', 'scale_down_ratio', "
                "'scale_down_hold_sec') trong 'policy_thresholds' của metadata! (FR-001 & Principle X)"
            )

        initial_hold = self._scaling_config.scale_down_hold_sec if self._scaling_config else 0.0
        self.scaling_state = ScalingState(scale_down_hold_sec=initial_hold)

    def get_scaling_config(self) -> ScalingPolicyConfig:
        """Trả về ScalingPolicyConfig đã kiểm tra; ném lỗi fail-fast nếu thiếu trong metadata."""
        if self._scaling_config is not None:
            return self._scaling_config
        if self._scaling_config_error is not None:
            raise self._scaling_config_error
        raise KeyError("[PolicyEngine ERROR] Chưa khởi tạo ScalingPolicyConfig từ metadata.")

    def get_scaling_state_snapshot(self, now_monotonic: Optional[float] = None) -> Dict[str, Any]:
        """Lấy bản sao trạng thái scaling chỉ đọc (Thread-Safe)."""
        with self._state_lock:
            return self.scaling_state.to_public_dict(now_monotonic=now_monotonic)

    def reset_state(self) -> None:
        """Reset bộ đếm trạng thái nội bộ của PolicyEngine (Clean State)."""
        with self._state_lock:
            self._consecutive_normal_count = 0
            self._last_steer_monotonic = None
            hold_sec = self._scaling_config.scale_down_hold_sec if self._scaling_config else 0.0
            self.scaling_state = ScalingState(scale_down_hold_sec=hold_sec)

    def record_steering_transition(self, now_monotonic: Optional[float] = None) -> None:
        """Ghi nhận mốc thời gian chuyển tuyến (REROUTE / RESTORE) để áp dụng cooldown chống Route Flapping."""
        now_val = time.monotonic() if now_monotonic is None else float(now_monotonic)
        with self._state_lock:
            self._last_steer_monotonic = now_val

    def reset_cooldown(self) -> None:
        """Xóa mốc cooldown chuyển tuyến khi chuyển chế độ vận hành hoặc reset phiên."""
        with self._state_lock:
            self._last_steer_monotonic = None

    def is_path_scaled(self, path_id: Optional[str]) -> bool:
        """Kiểm tra một tuyến cụ thể có đang nằm trong danh sách mở rộng hay không."""
        if not path_id:
            return False
        with self._state_lock:
            return str(path_id).strip() in self.scaling_state.scaled_paths

    def pause_scaling_non_auto(self) -> None:
        """Tạm dừng auto scaling khi hệ thống rời chế độ AUTO_AI (giữ nguyên băng thông đang scale)."""
        with self._state_lock:
            self.scaling_state.scale_down_since_monotonic = None
            for entry in self.scaling_state.scaled_paths.values():
                entry.scale_down_since_monotonic = None
            if self.scaling_state.is_scaled:
                summary = ", ".join(
                    f"#{e.path_id}={e.effective_capacity_mbps:.0f}M"
                    for e in self.scaling_state.scaled_paths.values()
                ) or f"#{self.scaling_state.scaled_path_id}={self.scaling_state.effective_capacity_mbps}M"
                self.scaling_state.last_scaling_reason = (
                    f"Tạm dừng auto scaling ngoài chế độ AUTO_AI; giữ nguyên ({summary})."
                )

    def confirm_scale_up(
        self,
        scaled_path_id: str,
        baseline_capacity_mbps: float,
        effective_capacity_mbps: float,
        scaled_links: List[Dict[str, Any]],
        reason: str = "",
    ) -> None:
        """Xác nhận đã nâng cấp tầng dữ liệu thành công và đồng bộ ScalingState (hỗ trợ Multi-WAN)."""
        cfg_hold = self._scaling_config.scale_down_hold_sec if self._scaling_config else 30.0
        target_objs: List[ScalingTargetLink] = []
        for lk in scaled_links:
            if isinstance(lk, ScalingTargetLink):
                target_objs.append(lk)
            else:
                target_objs.append(
                    ScalingTargetLink(
                        pair_key=str(lk["pair_key"]),
                        src=str(lk["src"]),
                        src_port=int(lk["src_port"]),
                        dst=str(lk["dst"]),
                        dst_port=int(lk["dst_port"]),
                        baseline_capacity_mbps=float(lk["baseline_capacity_mbps"]),
                        target_capacity_mbps=float(lk.get("rate_mbps", effective_capacity_mbps)),
                        scaling_cost_per_mbps=float(lk.get("scaling_cost_per_mbps") or 0.0),
                    )
                )

        pid_str = str(scaled_path_id).strip()
        max_link_cost = max((obj.scaling_cost_per_mbps for obj in target_objs), default=0.0)
        with self._state_lock:
            existing = self.scaling_state.scaled_paths.get(pid_str)
            orig_base = float(existing.baseline_capacity_mbps) if existing is not None else float(baseline_capacity_mbps)
            entry_cost = max_link_cost if max_link_cost > 0.0 else (existing.scaling_cost_per_mbps if existing else 0.0)
            self.scaling_state.scaled_paths[pid_str] = PathScalingEntry(
                path_id=pid_str,
                baseline_capacity_mbps=orig_base,
                effective_capacity_mbps=float(effective_capacity_mbps),
                scaled_links=target_objs,
                scale_down_since_monotonic=None,
                scaling_cost_per_mbps=entry_cost,
            )
            self.scaling_state.scale_down_hold_sec = cfg_hold
            self.scaling_state.sync_primary_fields(preferred_path_id=pid_str)
            self.scaling_state.last_scaling_action = "SCALE_UP"
            self.scaling_state.last_scaling_path_id = pid_str
            self.scaling_state.last_scaling_reason = reason
            self.scaling_state.last_scaling_error = None

    def confirm_scale_down(self, reason: str = "", path_id: Optional[str] = None) -> None:
        """Xác nhận đã hạ băng thông tầng dữ liệu về mức gốc thành công (theo từng WAN hoặc toàn bộ)."""
        cfg_hold = self._scaling_config.scale_down_hold_sec if self._scaling_config else 30.0
        with self._state_lock:
            target_pid = str(path_id).strip() if path_id is not None else self.scaling_state.scaled_path_id
            if path_id is not None:
                self.scaling_state.scaled_paths.pop(target_pid, None)
            else:
                self.scaling_state.scaled_paths.clear()
            self.scaling_state.scale_down_hold_sec = cfg_hold
            self.scaling_state.sync_primary_fields()
            self.scaling_state.last_scaling_action = "SCALE_DOWN"
            self.scaling_state.last_scaling_path_id = target_pid
            self.scaling_state.last_scaling_reason = reason
            self.scaling_state.last_scaling_error = None

    def record_scaling_error(self, error_msg: str) -> None:
        """Ghi nhận lỗi thực thi tầng dữ liệu mà không làm sai lệch ScalingState hiện tại (FR-006, FR-010)."""
        with self._state_lock:
            self.scaling_state.last_scaling_action = "ERROR"
            self.scaling_state.last_scaling_error = str(error_msg)
            self.scaling_state.last_scaling_reason = f"Lỗi thực thi scaling tầng dữ liệu: {error_msg}"

    @staticmethod
    def _is_path_down(
        path_obj: Dict[str, Any],
        live_metrics: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Kiểm tra tuyến ứng viên có đang bị sự cố DOWN hay không."""
        p_id = str(path_obj.get("path_id", "")).strip()
        if bool(path_obj.get("is_down")) or str(path_obj.get("discovery_status", "")).upper() == "DOWN":
            return True
        if not live_metrics or not p_id:
            return False
        metric_entry = live_metrics.get(p_id)
        if metric_entry is None and (p_id.isdigit() or (p_id.startswith("-") and p_id[1:].isdigit())):
            metric_entry = live_metrics.get(int(p_id))
        if not isinstance(metric_entry, dict):
            return False
        return bool(metric_entry.get("is_down")) or str(metric_entry.get("status", "")).lower() == "down"

    @classmethod
    def _compute_distinct_aggregate_safe_capacity(
        cls,
        candidate_paths: List[Dict[str, Any]],
        constituent_links_by_path: Dict[str, List[Dict[str, Any]]],
        congestion_ratio: float,
        live_metrics: Optional[Dict[str, Any]] = None,
    ) -> float:
        """Tính tổng năng lực an toàn khử trùng lặp trên các nút thắt cổ chai riêng biệt (I1 & Principle XI)."""
        distinct_bottlenecks: Dict[str, float] = {}
        for p in candidate_paths:
            if cls._is_path_down(p, live_metrics):
                continue
            p_id = str(p.get("path_id", "")).strip()
            p_cap = float(p.get("capacity_mbps", 0.0))
            if not p_id or p_cap <= 0.0:
                continue
            c_links = constituent_links_by_path.get(p_id) or []
            if c_links:
                min_lk = min(c_links, key=lambda lk: float(lk.get("effective_capacity_mbps", lk.get("baseline_capacity_mbps", 0.0))))
                bn_key = str(min_lk.get("pair_key") or f"path:{p_id}")
                eff_cap = float(min_lk.get("effective_capacity_mbps", p_cap))
                distinct_bottlenecks[bn_key] = max(distinct_bottlenecks.get(bn_key, 0.0), eff_cap)
            else:
                distinct_bottlenecks[f"path:{p_id}"] = p_cap
        return sum(cap * congestion_ratio for cap in distinct_bottlenecks.values())

    @staticmethod
    def _compute_distinct_aggregate_measured_bw(
        candidate_paths: List[Dict[str, Any]],
        constituent_links_by_path: Dict[str, List[Dict[str, Any]]],
        path_bws: Optional[Dict[str, float]],
    ) -> float:
        """Tính tổng băng thông thực đo toàn mạng khử trùng lặp theo từng nút thắt cổ chai riêng biệt."""
        if not path_bws:
            return 0.0
        distinct_loads: Dict[str, float] = {}
        for p in candidate_paths:
            p_id = str(p.get("path_id", "")).strip()
            if not p_id:
                continue
            raw_bw = path_bws.get(p_id)
            if raw_bw is None and (p_id.isdigit() or (p_id.startswith("-") and p_id[1:].isdigit())):
                raw_bw = path_bws.get(int(p_id))
            if raw_bw is None:
                continue
            bw_val = float(raw_bw)
            if bw_val < 0.0:
                raise ValueError(f"[PolicyEngine ERROR] path_bws['{p_id}'] không thể âm: {bw_val}")
            c_links = constituent_links_by_path.get(p_id) or []
            if c_links:
                min_lk = min(c_links, key=lambda lk: float(lk.get("effective_capacity_mbps", lk.get("baseline_capacity_mbps", 0.0))))
                bn_key = str(min_lk.get("pair_key") or f"path:{p_id}")
            else:
                bn_key = f"path:{p_id}"
            distinct_loads[bn_key] = max(distinct_loads.get(bn_key, 0.0), bw_val)
        return sum(distinct_loads.values())

    @classmethod
    def _detect_unrouteable_congestion(
        cls,
        candidate_paths: List[Dict[str, Any]],
        path_bws: Optional[Dict[str, float]],
        active_path_id: Optional[str],
        default_path_id: Optional[str],
        steered_flow_bw: Optional[float],
        live_metrics: Optional[Dict[str, Any]],
        congestion_ratio: float,
        restore_ratio: Optional[float] = None,
    ) -> Optional[str]:
        """Phát hiện bế tắc bẻ tuyến: có tuyến đang nghẽn nhưng mọi tuyến thay thế đều quá tải hoặc không đủ chỗ."""
        if not path_bws:
            return None

        def _get_bw(pid: str) -> float:
            val = path_bws.get(pid)
            if val is None and (pid.isdigit() or (pid.startswith("-") and pid[1:].isdigit())):
                val = path_bws.get(int(pid))
            return float(val) if val is not None else 0.0

        active_str = str(active_path_id or default_path_id or "").strip()
        default_str = str(default_path_id or "").strip()
        if not active_str:
            return None

        active_obj = next((p for p in candidate_paths if str(p.get("path_id", "")).strip() == active_str), None)
        if active_obj is None or cls._is_path_down(active_obj, live_metrics):
            return None

        active_cap = float(active_obj.get("capacity_mbps", 0.0))
        if active_cap <= 0.0:
            return None
        active_bw = _get_bw(active_str)
        if active_bw < active_cap * congestion_ratio:
            return None

        if active_str == default_str:
            if steered_flow_bw is None:
                return None
            offload_bw = float(steered_flow_bw)
        else:
            offload_bw = active_bw

        for cand in candidate_paths:
            c_id = str(cand.get("path_id", "")).strip()
            if not c_id or c_id == active_str or cls._is_path_down(cand, live_metrics):
                continue
            c_cap = float(cand.get("capacity_mbps", 0.0))
            if c_cap <= 0.0:
                continue
            c_bw = _get_bw(c_id)
            safe_ratio = (
                float(restore_ratio)
                if (restore_ratio is not None and active_str != default_str and c_id == default_str)
                else congestion_ratio
            )
            if (c_bw + offload_bw) < (c_cap * safe_ratio):
                return None

        return (
            f"Tuyến {active_str} nghẽn ({active_bw:.1f}/{active_cap:.1f} Mbps) "
            f"và không còn tuyến thay thế an toàn nào hấp thụ được {offload_bw:.1f} Mbps"
        )

    @classmethod
    def _select_scalable_path_and_tier(
        cls,
        required_cap: float,
        candidate_paths: List[Dict[str, Any]],
        constituent_links_by_path: Dict[str, List[Dict[str, Any]]],
        default_path_id: Optional[str],
        min_effective_tier: Optional[float] = None,
        min_effective_tier_by_path: Optional[Dict[str, float]] = None,
        live_metrics: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Chọn tuyến mở rộng có tổng chi phí gia tăng thấp nhất trên các liên kết < tier (FR-003, FR-004)."""
        scored: List[Tuple[Tuple[float, float, int, str], Dict[str, Any]]] = []
        for p in candidate_paths:
            if cls._is_path_down(p, live_metrics):
                continue
            p_id = str(p.get("path_id", "")).strip()
            c_links = constituent_links_by_path.get(p_id) or []
            if not c_links:
                continue

            # Các liên kết có băng thông gốc < required_cap cần có tiers & cost hợp lệ; liên kết >= required_cap giữ nguyên
            upgradable = [lk for lk in c_links if float(lk["baseline_capacity_mbps"]) < required_cap]
            if not upgradable:
                continue
            if any(
                not lk.get("scaling_tiers_mbps") or lk.get("scaling_cost_per_mbps") is None or float(lk["scaling_cost_per_mbps"]) <= 0.0
                for lk in upgradable
            ):
                continue

            common_ceiling = min(max(float(t) for t in lk["scaling_tiers_mbps"]) for lk in upgradable)
            tier_sets = [set(float(t) for t in lk["scaling_tiers_mbps"] if float(t) <= common_ceiling) for lk in upgradable]
            common_tiers = sorted(set.intersection(*tier_sets)) if tier_sets else []
            if not common_tiers:
                common_tiers = sorted({float(t) for lk in upgradable for t in lk["scaling_tiers_mbps"] if float(t) <= common_ceiling})
            if not common_tiers:
                continue

            selected_tier = next((t for t in common_tiers if t >= required_cap), common_tiers[-1])
            path_min_tier = (
                min_effective_tier_by_path.get(p_id)
                if min_effective_tier_by_path is not None
                else min_effective_tier
            )
            if path_min_tier is not None and selected_tier <= float(path_min_tier):
                continue

            target_links = [lk for lk in upgradable if float(lk["baseline_capacity_mbps"]) < selected_tier]
            if not target_links:
                continue

            total_cost = sum(
                (selected_tier - float(lk["baseline_capacity_mbps"])) * float(lk["scaling_cost_per_mbps"])
                for lk in target_links
            )
            base_delay = float(p.get("base_delay_ms", 0.0))
            is_default_rank = 0 if (default_path_id is not None and p_id == str(default_path_id)) else 1
            sort_key = (round(total_cost, 6), base_delay, is_default_rank, p_id)

            payload_links = [
                {
                    "pair_key": str(lk["pair_key"]),
                    "src": str(lk["src"]),
                    "src_port": int(lk["src_port"]),
                    "dst": str(lk["dst"]),
                    "dst_port": int(lk["dst_port"]),
                    "baseline_capacity_mbps": float(lk["baseline_capacity_mbps"]),
                    "rate_mbps": float(selected_tier),
                    "scaling_cost_per_mbps": float(lk["scaling_cost_per_mbps"]),
                }
                for lk in target_links
            ]
            baseline_path_cap = min(float(lk["baseline_capacity_mbps"]) for lk in c_links)
            scored.append(
                (
                    sort_key,
                    {
                        "target_path_id": p_id,
                        "target_tier_mbps": float(selected_tier),
                        "baseline_capacity_mbps": float(baseline_path_cap),
                        "total_scaling_cost": round(total_cost, 4),
                        "target_links": payload_links,
                        "capped_at_max_tier": bool(required_cap > selected_tier),
                    },
                )
            )

        if not scored:
            return None
        scored.sort(key=lambda item: item[0])
        return scored[0][1]

    def evaluate_scaling(
        self,
        current_bw: float,
        predicted_bw: float,
        candidate_paths: List[Dict[str, Any]],
        constituent_links_by_path: Dict[str, List[Dict[str, Any]]],
        default_path_id: Optional[str] = None,
        mode: str = "AUTO_AI",
        now_monotonic: Optional[float] = None,
        path_bws: Optional[Dict[str, float]] = None,
        active_path_id: Optional[str] = None,
        steered_flow_bw: Optional[float] = None,
        live_metrics: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Đánh giá điều phối mở rộng/thu hồi băng thông động (SCALE_UP / SCALE_DOWN / NONE).
        Tuân thủ FR-001..FR-008 và Nguyên tắc VIII, X, XI.
        """
        if current_bw < 0 or predicted_bw < 0:
            raise ValueError(
                f"[PolicyEngine ERROR] Băng thông không thể âm! (current_bw={current_bw}, predicted_bw={predicted_bw})"
            )

        cfg = self.get_scaling_config()
        aggregate_measured_bw = self._compute_distinct_aggregate_measured_bw(
            candidate_paths=candidate_paths,
            constituent_links_by_path=constituent_links_by_path,
            path_bws=path_bws,
        )
        effective_current_bw = max(float(current_bw), aggregate_measured_bw)
        demand = max(effective_current_bw, float(predicted_bw))

        if str(mode).strip().upper() != "AUTO_AI":
            self.pause_scaling_non_auto()
            with self._state_lock:
                curr_pid = self.scaling_state.scaled_path_id or default_path_id
            return "NONE", {
                "action": "NONE",
                "target_path_id": curr_pid,
                "reason": f"Chế độ hiện tại là '{mode}' (khác AUTO_AI): tạm dừng auto scaling và giữ nguyên băng thông.",
            }

        if not candidate_paths:
            return "NONE", {
                "action": "NONE",
                "target_path_id": self.scaling_state.scaled_path_id or default_path_id,
                "reason": "Không có tuyến ứng viên khả dụng trên đồ thị để đánh giá Dynamic Bandwidth Scaling.",
            }

        with self._state_lock:
            scaled_entries: Dict[str, PathScalingEntry] = {
                pid: PathScalingEntry(
                    path_id=entry.path_id,
                    baseline_capacity_mbps=entry.baseline_capacity_mbps,
                    effective_capacity_mbps=entry.effective_capacity_mbps,
                    scaled_links=list(entry.scaled_links),
                    scale_down_since_monotonic=entry.scale_down_since_monotonic,
                    scaling_cost_per_mbps=entry.scaling_cost_per_mbps,
                )
                for pid, entry in self.scaling_state.scaled_paths.items()
            }
            primary_scaled_pid = self.scaling_state.scaled_path_id

        active_str = str(active_path_id or default_path_id or "").strip()

        def _get_bw(pid: str) -> float:
            if not path_bws:
                return 0.0
            val = path_bws.get(pid)
            if val is None and (pid.isdigit() or (pid.startswith("-") and pid[1:].isdigit())):
                val = path_bws.get(int(pid))
            return float(val) if val is not None else 0.0

        min_tier_by_path: Dict[str, float] = {
            pid: float(entry.effective_capacity_mbps)
            for pid, entry in scaled_entries.items()
        }

        aggregate_safe_cap = self._compute_distinct_aggregate_safe_capacity(
            candidate_paths=candidate_paths,
            constituent_links_by_path=constituent_links_by_path,
            congestion_ratio=self.surge_threshold_ratio,
            live_metrics=live_metrics,
        )

        # Trường hợp 1: Đang có ít nhất 1 tuyến mở rộng -> kiểm tra nâng bậc / mở rộng thêm WAN khác / hạ bậc sau 30s an toàn
        if scaled_entries:
            # 1a. Kiểm tra nâng bậc tức thì trên các tuyến đã scale (nếu chưa chạm trần cấu hình)
            escalate_candidates: List[Tuple[str, PathScalingEntry, float]] = []
            for pid, entry in scaled_entries.items():
                eff_cap = float(entry.effective_capacity_mbps)
                entry_trigger = eff_cap * self.surge_threshold_ratio
                if path_bws is not None:
                    p_bw = _get_bw(pid)
                    entry_demand = max(p_bw, float(predicted_bw)) if pid == active_str else p_bw
                else:
                    entry_demand = demand
                if entry_demand > entry_trigger:
                    has_safe_alt = False
                    for p in candidate_paths:
                        c_id = str(p.get("path_id", "")).strip()
                        if not c_id or c_id == pid or self._is_path_down(p, live_metrics):
                            continue
                        c_cap = float(p.get("capacity_mbps", 0.0))
                        if path_bws is not None:
                            c_bw = _get_bw(c_id)
                            safe_ratio = (
                                self.restore_ratio
                                if (default_path_id and pid != str(default_path_id) and c_id == str(default_path_id))
                                else self.surge_threshold_ratio
                            )
                            if (c_bw + entry_demand) < (c_cap * safe_ratio):
                                has_safe_alt = True
                                break
                        elif (c_cap * self.surge_threshold_ratio) >= entry_demand:
                            has_safe_alt = True
                            break
                    if not has_safe_alt:
                        escalate_candidates.append((pid, entry, entry_demand))

            for pid, entry, entry_demand in sorted(escalate_candidates, key=lambda x: (x[1].scaling_cost_per_mbps, x[0])):
                with self._state_lock:
                    if pid in self.scaling_state.scaled_paths:
                        self.scaling_state.scaled_paths[pid].scale_down_since_monotonic = None
                        self.scaling_state.sync_primary_fields()

                single_path = [p for p in candidate_paths if str(p.get("path_id", "")).strip() == pid]
                required_cap = entry_demand * (1.0 + cfg.safety_margin_ratio)
                plan = self._select_scalable_path_and_tier(
                    required_cap=required_cap,
                    candidate_paths=single_path,
                    constituent_links_by_path=constituent_links_by_path,
                    default_path_id=default_path_id,
                    min_effective_tier_by_path=min_tier_by_path,
                    live_metrics=live_metrics,
                )
                if plan is not None:
                    if plan["capped_at_max_tier"]:
                        logger.warning(
                            f"[PolicyEngine Scaling] Nhu cầu kèm biên 20% ({required_cap:.1f} Mbps) vượt trần cấu hình; "
                            f"nâng lên bậc tối đa {plan['target_tier_mbps']:.1f} Mbps."
                        )
                    entry_trigger = float(entry.effective_capacity_mbps) * self.surge_threshold_ratio
                    reason = (
                        f"Nâng bậc tức thì tuyến {plan['target_path_id']} lên {plan['target_tier_mbps']:.1f} Mbps "
                        f"(demand={entry_demand:.1f} Mbps > ngưỡng {entry_trigger:.1f} Mbps)."
                    )
                    return "SCALE_UP", {"action": "SCALE_UP", "reason": reason, **plan}

            # 1b. Multi-WAN Scaling: nếu tuyến đang scale đã chạm trần nhưng còn tuyến khác nghẽn/bế tắc (hoặc quá tổng ngưỡng khi không có path_bws)
            dead_end_reason = self._detect_unrouteable_congestion(
                candidate_paths=candidate_paths,
                path_bws=path_bws,
                active_path_id=active_path_id,
                default_path_id=default_path_id,
                steered_flow_bw=steered_flow_bw,
                live_metrics=live_metrics,
                congestion_ratio=self.surge_threshold_ratio,
                restore_ratio=self.restore_ratio,
            )
            multi_trigger_reason: Optional[str] = None
            target_required_cap: Optional[float] = None

            if dead_end_reason is not None and active_str not in scaled_entries:
                active_bw = _get_bw(active_str)
                other_safe_cap = sum(
                    float(p.get("capacity_mbps", 0.0)) * self.surge_threshold_ratio
                    for p in candidate_paths
                    if str(p.get("path_id", "")).strip() != active_str and not self._is_path_down(p, live_metrics)
                )
                overflow_demand = max(active_bw, demand - other_safe_cap)
                target_required_cap = overflow_demand * (1.0 + cfg.safety_margin_ratio)
                multi_trigger_reason = dead_end_reason
            elif demand > aggregate_safe_cap:
                # Nếu đang đo từng tuyến và còn tuyến chưa nghẽn để bẻ luồng từ tuyến chạm trần sang, nhường REROUTE trước khi scale thêm WAN
                can_offload_before_scale = False
                if path_bws is not None and active_str in scaled_entries:
                    can_offload_before_scale = any(
                        str(p.get("path_id", "")).strip() not in ("", active_str)
                        and not self._is_path_down(p, live_metrics)
                        and _get_bw(str(p.get("path_id", "")).strip()) < float(p.get("capacity_mbps", 0.0)) * self.surge_threshold_ratio
                        for p in candidate_paths
                    )
                if not can_offload_before_scale:
                    target_required_cap = demand * (1.0 + cfg.safety_margin_ratio)
                    multi_trigger_reason = (
                        f"Tải {demand:.1f} Mbps vượt tổng năng lực an toàn ({aggregate_safe_cap:.1f} Mbps)"
                    )

            if multi_trigger_reason is not None and target_required_cap is not None:
                extra_candidates = candidate_paths
                if dead_end_reason is not None and active_str and active_str not in scaled_entries:
                    # Ưu tiên mở rộng chính tuyến đang nghẽn nếu nó hỗ trợ scaling
                    congested_only = [p for p in candidate_paths if str(p.get("path_id", "")).strip() == active_str]
                    extra_plan = self._select_scalable_path_and_tier(
                        required_cap=target_required_cap,
                        candidate_paths=congested_only,
                        constituent_links_by_path=constituent_links_by_path,
                        default_path_id=default_path_id,
                        min_effective_tier_by_path=min_tier_by_path,
                        live_metrics=live_metrics,
                    )
                else:
                    extra_plan = None

                if extra_plan is None:
                    extra_plan = self._select_scalable_path_and_tier(
                        required_cap=target_required_cap,
                        candidate_paths=extra_candidates,
                        constituent_links_by_path=constituent_links_by_path,
                        default_path_id=default_path_id,
                        min_effective_tier_by_path=min_tier_by_path,
                        live_metrics=live_metrics,
                    )

                if extra_plan is not None:
                    reason = (
                        f"{multi_trigger_reason}; "
                        f"mở rộng thêm tuyến {extra_plan['target_path_id']} lên {extra_plan['target_tier_mbps']:.1f} Mbps "
                        f"(Cost={extra_plan['total_scaling_cost']:,.0f} VNĐ)."
                    )
                    return "SCALE_UP", {"action": "SCALE_UP", "reason": reason, **extra_plan}

                if escalate_candidates or demand > aggregate_safe_cap:
                    primary_entry = scaled_entries.get(str(primary_scaled_pid or "")) or next(iter(scaled_entries.values()))
                    return "NONE", {
                        "action": "NONE",
                        "target_path_id": primary_entry.path_id,
                        "reason": (
                            f"Đã chạm trần mở rộng khả dụng ({primary_entry.effective_capacity_mbps:.1f} Mbps) "
                            f"cho tải {demand:.1f} Mbps."
                        ),
                    }

            # 1c. Kiểm tra SCALE_DOWN độc lập cho từng tuyến đã mở rộng (thu hồi tuyến đắt trước)
            now_val = time.monotonic() if now_monotonic is None else float(now_monotonic)
            ready_to_revert: List[Tuple[Tuple[float, float, str], PathScalingEntry, float, float]] = []
            holding_statuses: List[str] = []

            with self._state_lock:
                for pid, live_entry in self.scaling_state.scaled_paths.items():
                    base_c = float(live_entry.baseline_capacity_mbps)
                    scale_down_threshold = base_c * cfg.scale_down_ratio
                    if path_bws is not None and pid in path_bws:
                        p_bw = _get_bw(pid)
                        entry_load = max(p_bw, float(predicted_bw)) if pid == active_str else p_bw
                    else:
                        entry_load = demand

                    if entry_load < scale_down_threshold:
                        if live_entry.scale_down_since_monotonic is None:
                            live_entry.scale_down_since_monotonic = now_val
                        elapsed = max(0.0, now_val - live_entry.scale_down_since_monotonic)
                        if elapsed >= cfg.scale_down_hold_sec:
                            sort_key = (-float(live_entry.scaling_cost_per_mbps), base_c, pid)
                            ready_to_revert.append((sort_key, live_entry, elapsed, scale_down_threshold))
                        else:
                            holding_statuses.append(
                                f"#{pid} ({entry_load:.1f} < {scale_down_threshold:.1f}M, {elapsed:.1f}/{cfg.scale_down_hold_sec:.1f}s)"
                            )
                    else:
                        live_entry.scale_down_since_monotonic = None
                self.scaling_state.sync_primary_fields()

            if ready_to_revert:
                ready_to_revert.sort(key=lambda item: item[0])
                _, chosen_entry, elapsed, scale_down_threshold = ready_to_revert[0]
                revert_links = [
                    lk.to_executor_payload(lk.baseline_capacity_mbps) for lk in chosen_entry.scaled_links
                ]
                if path_bws is not None and chosen_entry.path_id in path_bws:
                    p_bw = _get_bw(chosen_entry.path_id)
                    shown_load = max(p_bw, float(predicted_bw)) if chosen_entry.path_id == active_str else p_bw
                else:
                    shown_load = demand
                reason = (
                    f"Lưu lượng thực tế và dự báo ({shown_load:.1f} Mbps) duy trì dưới ngưỡng "
                    f"{int(cfg.scale_down_ratio * 100)}% dung lượng gốc ({scale_down_threshold:.1f} Mbps) "
                    f"liên tục {elapsed:.1f}s >= {cfg.scale_down_hold_sec:.1f}s; "
                    f"thu hồi tuyến {chosen_entry.path_id} về {chosen_entry.baseline_capacity_mbps:.1f} Mbps."
                )
                return "SCALE_DOWN", {
                    "action": "SCALE_DOWN",
                    "target_path_id": chosen_entry.path_id,
                    "target_tier_mbps": float(chosen_entry.baseline_capacity_mbps),
                    "target_links": revert_links,
                    "elapsed_sec": round(elapsed, 2),
                    "reason": reason,
                }

            primary_entry = scaled_entries.get(str(primary_scaled_pid or "")) or next(iter(scaled_entries.values()))
            if holding_statuses:
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": primary_entry.path_id,
                    "reason": f"Lưu lượng dưới ngưỡng thu hồi, đang giữ chờ ổn định: {', '.join(holding_statuses)}.",
                }

            active_summary = ", ".join(
                f"#{e.path_id}={e.effective_capacity_mbps:.1f}M" for _, e in sorted(scaled_entries.items())
            )
            return "NONE", {
                "action": "NONE",
                "target_path_id": primary_entry.path_id,
                "reason": f"Đang duy trì băng thông mở rộng ({active_summary}).",
            }

        # Trường hợp 2: Chưa mở rộng -> SCALE_UP khi vượt tổng năng lực an toàn hoặc bế tắc bẻ tuyến (nhiều nhánh nghẽn/bóp cổ chai)
        dead_end_reason = None
        if demand <= aggregate_safe_cap:
            dead_end_reason = self._detect_unrouteable_congestion(
                candidate_paths=candidate_paths,
                path_bws=path_bws,
                active_path_id=active_path_id,
                default_path_id=default_path_id,
                steered_flow_bw=steered_flow_bw,
                live_metrics=live_metrics,
                congestion_ratio=self.surge_threshold_ratio,
                restore_ratio=self.restore_ratio,
            )
            if dead_end_reason is None:
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": default_path_id,
                    "reason": (
                        f"Lưu lượng ({demand:.1f} Mbps) chưa vượt tổng năng lực an toàn "
                        f"({aggregate_safe_cap:.1f} Mbps); ưu tiên định tuyến miễn phí."
                    ),
                }

        effective_demand = max(demand, aggregate_safe_cap) if dead_end_reason else demand
        required_cap = effective_demand * (1.0 + cfg.safety_margin_ratio)
        plan = self._select_scalable_path_and_tier(
            required_cap=required_cap,
            candidate_paths=candidate_paths,
            constituent_links_by_path=constituent_links_by_path,
            default_path_id=default_path_id,
            min_effective_tier=None,
            live_metrics=live_metrics,
        )
        if plan is None:
            logger.warning(
                f"[PolicyEngine Scaling] Tải {demand:.1f} Mbps vượt tổng năng lực an toàn ({aggregate_safe_cap:.1f} Mbps) "
                f"nhưng không có tuyến nào khai báo scaling_tiers_mbps & scaling_cost_per_mbps hợp lệ."
            )
            return "NONE", {
                "action": "NONE",
                "target_path_id": default_path_id,
                "reason": "Không tìm thấy tuyến khả dụng cho Dynamic Bandwidth Scaling trong metadata.",
            }

        if plan["capped_at_max_tier"]:
            logger.warning(
                f"[PolicyEngine Scaling] Nhu cầu kèm biên 20% ({required_cap:.1f} Mbps) vượt trần tier; "
                f"mở rộng tới bậc tối đa {plan['target_tier_mbps']:.1f} Mbps."
            )

        trigger_prefix = (
            dead_end_reason
            if dead_end_reason
            else f"Tải {demand:.1f} Mbps vượt tổng năng lực an toàn ({aggregate_safe_cap:.1f} Mbps)"
        )
        reason = (
            f"{trigger_prefix}; "
            f"mở rộng tuyến chi phí thấp nhất {plan['target_path_id']} lên {plan['target_tier_mbps']:.1f} Mbps "
            f"(Cost={plan['total_scaling_cost']:,.0f} VNĐ)."
        )
        return "SCALE_UP", {"action": "SCALE_UP", "reason": reason, **plan}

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

    def _resolve_strategy_weights(self, strategy: str) -> Tuple[str, Tuple[float, float, float]]:
        """Chuẩn hóa và trả về (strategy_name, (alpha, beta, gamma)); fail-fast nếu strategy không hợp lệ."""
        normalized_strategy = str(strategy).strip().upper()
        if normalized_strategy == "COST_BASED":
            return normalized_strategy, (self.alpha, self.beta, self.gamma)
        if normalized_strategy == "LEAST_LOADED":
            return normalized_strategy, (1.0, 0.0, 0.0)
        raise ValueError(
            f"[PolicyEngine ERROR] strategy='{strategy}' không hợp lệ! "
            f"Chỉ hỗ trợ 'COST_BASED' hoặc 'LEAST_LOADED'."
        )

    def calculate_path_cost(
        self,
        candidate: Dict[str, Any],
        traffic_demand_mbps: float,
        live_metrics: Optional[Dict[str, Any]] = None,
        strategy: str = "COST_BASED",
    ) -> float:
        """
        Tính toán hàm chi phí tuyến đường:
        - "COST_BASED" (mặc định): Cost(p) = alpha * U_p + beta * D'_p + gamma * L_p
        - "LEAST_LOADED": Thuần tải nghẽn U_p (alpha=1.0, beta=0.0, gamma=0.0; bỏ qua delay và loss).
        """
        _, (alpha, beta, gamma) = self._resolve_strategy_weights(strategy)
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

        if (
            bool(candidate.get("is_down"))
            or str(candidate.get("discovery_status", "")).upper() == "DOWN"
            or (metric_entry and (bool(metric_entry.get("is_down")) or str(metric_entry.get("status", "")).lower() == "down"))
        ):
            return float("inf")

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
            alpha=alpha,
            beta=beta,
            gamma=gamma,
            sla_max_delay_ms=self.sla_max_delay_ms
        )

    def evaluate(
        self,
        current_bw: float,
        predicted_bw: float,
        active_path_id: Optional[str] = None,
        candidate_paths: Optional[List[Dict[str, Any]]] = None,
        default_path_id: Optional[str] = None,
        live_metrics: Optional[Dict[str, Any]] = None,
        default_path_bw: Optional[float] = None,
        candidate_path_bws: Optional[Dict[str, float]] = None,
        steered_flow_bw: Optional[float] = None,
        now_monotonic: Optional[float] = None,
        strategy: str = "COST_BASED",
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Đánh giá ngưỡng tải và chọn tuyến điều khiển tối ưu:
        - "REROUTE": Nếu predicted_bw hoặc current_bw >= ngưỡng kích hoạt của tuyến hiện tại.
          Tự động chấm điểm toàn bộ candidate_paths và chọn tuyến thay thế có Cost(p) nhỏ nhất.
        - "RESTORE": Nếu băng thông giảm an toàn dưới ngưỡng phục hồi và đang không ở tuyến mặc định.
          Tự động đưa luồng trở về tuyến mặc định (default_path_id).
        - "NONE": Giữ nguyên trạng thái hiện tại.
        """
        # Khắc phục Mục 6.31: Kiểm tra fail-fast miền giá trị vật lý của băng thông đầu vào và strategy (Principle II & VIII.2)
        norm_strategy, _ = self._resolve_strategy_weights(strategy)
        if current_bw < 0 or predicted_bw < 0:
            raise ValueError(
                f"[PolicyEngine ERROR] Băng thông không thể âm! (current_bw={current_bw}, predicted_bw={predicted_bw})"
            )
        if default_path_bw is not None and default_path_bw < 0:
            raise ValueError(
                f"[PolicyEngine ERROR] default_path_bw không thể âm! (default_path_bw={default_path_bw})"
            )
        if steered_flow_bw is not None and steered_flow_bw < 0:
            raise ValueError(
                f"[PolicyEngine ERROR] steered_flow_bw không thể âm! (steered_flow_bw={steered_flow_bw})"
            )
        if candidate_path_bws is not None:
            for k_bw, v_bw in candidate_path_bws.items():
                if v_bw is not None and float(v_bw) < 0:
                    raise ValueError(
                        f"[PolicyEngine ERROR] candidate_path_bws['{k_bw}'] không thể âm! (giá trị={v_bw})"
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

        curr_metric_entry = None
        if live_metrics:
            curr_metric_entry = live_metrics.get(curr_path)
            if curr_metric_entry is None and (curr_path.isdigit() or (curr_path.startswith("-") and curr_path[1:].isdigit())):
                curr_metric_entry = live_metrics.get(int(curr_path))

        is_active_path_down = (
            bool(curr_obj.get("is_down"))
            or str(curr_obj.get("discovery_status", "")).upper() == "DOWN"
            or (
                curr_metric_entry is not None
                and (bool(curr_metric_entry.get("is_down")) or str(curr_metric_entry.get("status", "")).lower() == "down")
            )
        )

        # 3b. Bộ bảo vệ Cooldown chống Route Flapping (bỏ qua nếu tuyến đang dùng bị sự cố DOWN để Failover tức thì)
        if not is_active_path_down and self.cooldown_sec > 0.0:
            now_val = time.monotonic() if now_monotonic is None else float(now_monotonic)
            with self._state_lock:
                last_steer = self._last_steer_monotonic
            if last_steer is not None:
                elapsed = max(0.0, now_val - last_steer)
                if elapsed < self.cooldown_sec:
                    with self._state_lock:
                        self._consecutive_normal_count = 0
                    return "NONE", {
                        "action": "NONE",
                        "target_path_id": curr_path,
                        "target_capacity_mbps": active_capacity,
                        "cooldown_remaining_sec": round(self.cooldown_sec - elapsed, 2),
                        "reason": (
                            f"Đang trong thời gian cooldown chống nhảy tuyến "
                            f"({elapsed:.1f}s / {self.cooldown_sec:.1f}s) trên tuyến {curr_path}."
                        ),
                    }

        # 4. KỊCH BẢN RESTORE: Lưu lượng hạ nhiệt an toàn và đang ở tuyến bị bẻ (khác default_path_id)
        # Yêu cầu bộ đếm chu kỳ trễ Hysteresis (ít nhất consecutive_normal_threshold chu kỳ liên tiếp)
        # và tải dự kiến sau khi gộp về tuyến mặc định vẫn < restore_trigger_bw để chống Route Flapping.
        if default_path_id and curr_path != str(default_path_id):
            effective_restore_bw = max_bw if default_path_bw is None else (max_bw + float(default_path_bw))
            if effective_restore_bw < restore_trigger_bw:
                with self._state_lock:
                    self._consecutive_normal_count += 1
                    current_count = self._consecutive_normal_count

                if current_count >= self.consecutive_normal_threshold:
                    with self._state_lock:
                        self._consecutive_normal_count = 0  # Đã kích hoạt RESTORE, reset bộ đếm
                    restore_bw_desc = (
                        f"tải tuyến mặc định + luồng bẻ = {effective_restore_bw:.1f} Mbps"
                        if default_path_bw is not None
                        else f"{max_bw:.1f} Mbps"
                    )
                    return "RESTORE", {
                        "action": "RESTORE",
                        "target_path_id": str(default_path_id),
                        "target_capacity_mbps": default_capacity,
                        "consecutive_normal_cycles": current_count,
                        "reason": (
                            f"Lưu lượng mạng đã hạ nhiệt an toàn liên tục {current_count} chu kỳ "
                            f"({restore_bw_desc} < {restore_trigger_bw:.1f} Mbps của tuyến mặc định {default_path_id}). "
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
                            f"Lưu lượng hạ nhiệt ({effective_restore_bw:.1f} Mbps < {restore_trigger_bw:.1f} Mbps) "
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

        # 5. KỊCH BẢN REROUTE: Tải vượt ngưỡng kích hoạt (hoặc tuyến đang dùng bị sự cố DOWN)
        if is_active_path_down or max_bw >= surge_trigger_bw:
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

            def _lookup_existing_bw(pid: str) -> Optional[float]:
                if candidate_path_bws:
                    val = candidate_path_bws.get(pid)
                    if val is None and (pid.isdigit() or (pid.startswith("-") and pid[1:].isdigit())):
                        val = candidate_path_bws.get(int(pid))
                    if val is not None:
                        return float(val)
                if default_path_id and pid == str(default_path_id) and default_path_bw is not None:
                    return float(default_path_bw)
                return None

            is_steered_on_alt = bool(default_path_id and curr_path != str(default_path_id))
            moved_bw = float(steered_flow_bw) if steered_flow_bw is not None else max_bw
            curr_cost = self.calculate_path_cost(curr_obj, max_bw, live_metrics, strategy=strategy)

            # Chấm điểm toàn bộ các tuyến thay thế trên tải dự kiến (existing_bw + moved_bw)
            scored_candidates = []
            for cand in alt_candidates:
                p_id = str(cand["path_id"]).strip()
                cand_cap = float(cand["capacity_mbps"])
                existing_bw = _lookup_existing_bw(p_id)
                projected_bw = (existing_bw + moved_bw) if existing_bw is not None else moved_bw

                if not is_active_path_down and is_steered_on_alt:
                    # Khóa cửa quay về default_path_id qua Bước 5 nếu chưa thỏa ngưỡng RESTORE
                    if default_path_id and p_id == str(default_path_id) and existing_bw is not None:
                        if projected_bw >= restore_trigger_bw:
                            continue
                    # Chặn nhảy sang tuyến phụ khác nếu tuyến đó cũng sẽ vượt ngưỡng nghẽn
                    if (existing_bw is not None or steered_flow_bw is not None) and cand_cap > 0:
                        if projected_bw >= cand_cap * self.surge_threshold_ratio:
                            continue

                cost_val = self.calculate_path_cost(cand, projected_bw, live_metrics, strategy=strategy)
                scored_candidates.append({
                    "candidate": cand,
                    "cost": cost_val,
                    "capacity_mbps": cand_cap,
                    "path_id": p_id,
                    "projected_bw": projected_bw,
                })

            if not scored_candidates:
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": curr_path,
                    "target_capacity_mbps": active_capacity,
                    "reason": (
                        f"Tải trên tuyến phụ {curr_path} cao ({max_bw:.1f} Mbps >= {surge_trigger_bw:.1f} Mbps) "
                        f"nhưng mọi tuyến thay thế đều vượt ngưỡng an toàn nếu dồn thêm {moved_bw:.1f} Mbps; "
                        f"giữ nguyên tuyến để chống Route Flapping."
                    )
                }

            # Sắp xếp theo: 1. Cost nhỏ nhất -> 2. Capacity lớn nhất -> 3. Path ID tất định
            scored_candidates.sort(key=lambda x: (x["cost"], -x["capacity_mbps"], x["path_id"]))
            best_candidate = scored_candidates[0]["candidate"]
            best_path_id = scored_candidates[0]["path_id"]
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

            # Khi đang ở tuyến phụ và tuyến chưa bị DOWN, chỉ chuyển sang tuyến phụ khác nếu cải thiện Cost rõ rệt
            if not is_active_path_down and is_steered_on_alt and (best_cost + self.cost_hysteresis_margin) >= curr_cost:
                return "NONE", {
                    "action": "NONE",
                    "target_path_id": curr_path,
                    "target_capacity_mbps": active_capacity,
                    "reason": (
                        f"Tuyến ứng viên tốt nhất {best_path_id} (Cost={best_cost:.3f}) không cải thiện đủ "
                        f"biên Hysteresis ({self.cost_hysteresis_margin:.3f}) so với tuyến hiện tại "
                        f"{curr_path} (Cost={curr_cost:.3f}); giữ nguyên tuyến chống Route Flapping."
                    )
                }

            metric_label = "U_p (Least-Loaded)" if norm_strategy == "LEAST_LOADED" else "Cost"
            return "REROUTE", {
                "action": "REROUTE",
                "target_path_id": best_path_id,
                "target_capacity_mbps": float(best_candidate["capacity_mbps"]),
                "cost": best_cost,
                "strategy": norm_strategy,
                "reason": (
                    f"Lưu lượng {'hiện tại' if norm_strategy == 'LEAST_LOADED' else 'dự báo'} ({max_bw:.1f} Mbps) "
                    f"vượt quá ngưỡng an toàn {int(self.surge_threshold_ratio * 100)}% ({surge_trigger_bw:.1f} Mbps của tuyến {curr_path}). "
                    f"Tự động nắn luồng sang tuyến tối ưu {best_path_id} ({metric_label}={best_cost:.3f}, "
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

