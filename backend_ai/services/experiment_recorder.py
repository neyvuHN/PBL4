"""
Experiment Recorder: Toggleable Telemetry CSV & Backend Log Recorder
Mặc định TẮT (zero overhead). Chỉ kích hoạt khi đặt biến môi trường RECORD_RUN=<tên_phiên>
hoặc gọi start(run_name) tường minh.
"""

import csv
import datetime
import json
import logging
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Set, Tuple

from network.config import resolve_experiment_run_dir

logger = logging.getLogger("backend_ai.services.experiment_recorder")

CSV_COLUMNS = [
    "epoch_sec",
    "iso_time",
    "telemetry_seq",
    "status",
    "is_controller_connected",
    "mode",
    "active_path_id",
    "routing_state",
    "current_bandwidth_mbps",
    "predicted_bandwidth_mbps",
    "is_ai_warmup",
    "ai_history_len",
    "ai_lookback",
    "surge_threshold_mbps",
    "active_path_capacity_mbps",
    "latency_ms",
    "packet_loss_pct",
    "is_scaled",
    "scaled_path_id",
    "baseline_capacity_mbps",
    "effective_capacity_mbps",
    "last_scaling_action",
    "last_scaling_reason",
]


class ExperimentRecorder:
    """Bộ ghi telemetry CSV và log Backend theo phiên thực nghiệm (bật/tắt qua RECORD_RUN)."""

    DEFAULT_FLUSH_INTERVAL_ROWS: int = 10

    def __init__(self, flush_interval_rows: int = DEFAULT_FLUSH_INTERVAL_ROWS) -> None:
        self._lock = threading.Lock()
        self._enabled = False
        self._run_dir: Optional[Path] = None
        self._csv_path: Optional[Path] = None
        self._log_path: Optional[Path] = None
        self._port_events_path: Optional[Path] = None
        self._csv_file: Any = None
        self._csv_writer: Any = None
        self._log_handler: Optional[logging.FileHandler] = None
        self._flush_interval_rows = max(1, int(flush_interval_rows))
        self._pending_flush_rows: int = 0
        self._port_events_seen: Set[Tuple[Any, ...]] = set()
        self._port_events_history: List[Dict[str, Any]] = []
        self._link_fault_injections: List[Dict[str, Any]] = []

    @staticmethod
    def _format_iso_from_epoch(epoch_sec: float) -> str:
        return datetime.datetime.fromtimestamp(float(epoch_sec)).isoformat(timespec="milliseconds")

    def _write_port_events_locked(self) -> None:
        if self._port_events_path is None:
            return
        payload = {
            "total_events": len(self._port_events_history),
            "port_events": self._port_events_history,
            "total_link_fault_injections": len(self._link_fault_injections),
            "link_fault_injections": self._link_fault_injections,
        }
        with open(self._port_events_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    @property
    def is_enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def run_dir(self) -> Optional[Path]:
        with self._lock:
            return self._run_dir

    def start(self, run_name: Optional[str] = None, base_dir: Optional[Path] = None) -> bool:
        """
        Bật ghi log nếu run_name (hoặc env RECORD_RUN) khác rỗng.
        Trả về True nếu đã kích hoạt ghi log, False nếu đang tắt.
        """
        target_dir = resolve_experiment_run_dir(run_name=run_name, base_dir=base_dir)
        if target_dir is None:
            return False

        with self._lock:
            if self._enabled:
                self._stop_locked()

            target_dir.mkdir(parents=True, exist_ok=True)
            csv_path = target_dir / "telemetry.csv"
            log_path = target_dir / "backend.log"
            port_events_path = target_dir / "port_events.json"

            csv_file = open(csv_path, "w", encoding="utf-8", newline="")
            csv_writer = csv.writer(csv_file)
            csv_writer.writerow(CSV_COLUMNS)
            csv_file.flush()

            handler = logging.FileHandler(log_path, mode="w", encoding="utf-8")
            handler.setLevel(logging.INFO)
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
            logging.getLogger().addHandler(handler)

            self._enabled = True
            self._run_dir = target_dir
            self._csv_path = csv_path
            self._log_path = log_path
            self._port_events_path = port_events_path
            self._csv_file = csv_file
            self._csv_writer = csv_writer
            self._log_handler = handler
            self._pending_flush_rows = 0
            self._port_events_seen.clear()
            self._port_events_history.clear()
            self._link_fault_injections.clear()
            self._write_port_events_locked()

        logger.info(f"[ExperimentRecorder] Đã BẬT ghi thực nghiệm tại: {target_dir}")
        return True

    def record_snapshot(self, snapshot: Dict[str, Any]) -> None:
        """Ghi một dòng snapshot telemetry vào telemetry.csv nếu recorder đang bật."""
        with self._lock:
            if not self._enabled or self._csv_writer is None or self._csv_file is None:
                return
            try:
                measured_at = snapshot.get("measured_at")
                epoch_sec = float(measured_at) if measured_at is not None else datetime.datetime.now(datetime.timezone.utc).timestamp()
                iso_time = datetime.datetime.fromtimestamp(epoch_sec).isoformat(timespec="milliseconds")
                scaling = snapshot.get("scaling_state") or {}
                row = [
                    f"{epoch_sec:.3f}",
                    iso_time,
                    snapshot.get("telemetry_seq", ""),
                    snapshot.get("status", ""),
                    snapshot.get("is_controller_connected", ""),
                    snapshot.get("mode", ""),
                    snapshot.get("active_path_id", ""),
                    snapshot.get("routing_state", ""),
                    snapshot.get("current_bandwidth", ""),
                    "" if snapshot.get("predicted_bandwidth") is None else snapshot.get("predicted_bandwidth"),
                    "" if snapshot.get("is_ai_warmup") is None else snapshot.get("is_ai_warmup"),
                    "" if snapshot.get("ai_history_len") is None else snapshot.get("ai_history_len"),
                    "" if snapshot.get("ai_lookback") is None else snapshot.get("ai_lookback"),
                    snapshot.get("surge_threshold_mbps", ""),
                    snapshot.get("active_path_capacity_mbps", ""),
                    "" if snapshot.get("latency_ms") is None else snapshot.get("latency_ms"),
                    "" if snapshot.get("packet_loss") is None else snapshot.get("packet_loss"),
                    "" if scaling.get("is_scaled") is None else scaling.get("is_scaled"),
                    "" if scaling.get("scaled_path_id") is None else scaling.get("scaled_path_id"),
                    "" if scaling.get("baseline_capacity_mbps") is None else scaling.get("baseline_capacity_mbps"),
                    "" if scaling.get("effective_capacity_mbps") is None else scaling.get("effective_capacity_mbps"),
                    scaling.get("last_scaling_action", ""),
                    scaling.get("last_scaling_reason", ""),
                ]
                self._csv_writer.writerow(row)
                self._pending_flush_rows += 1
                if self._pending_flush_rows >= self._flush_interval_rows:
                    self._csv_file.flush()
                    self._pending_flush_rows = 0

                port_events_dirty = False
                for ev in (snapshot.get("port_events") or []):
                    if not isinstance(ev, dict):
                        continue
                    dedupe_key = (
                        ev.get("timestamp"),
                        ev.get("dpid"),
                        ev.get("port_no"),
                        ev.get("reason"),
                        ev.get("status"),
                    )
                    if dedupe_key in self._port_events_seen:
                        continue
                    self._port_events_seen.add(dedupe_key)
                    entry = dict(ev)
                    if ev.get("timestamp") is not None:
                        entry["iso_time"] = self._format_iso_from_epoch(float(ev["timestamp"]))
                    entry["recorded_at_epoch"] = round(epoch_sec, 3)
                    self._port_events_history.append(entry)
                    port_events_dirty = True
                if port_events_dirty:
                    self._write_port_events_locked()
            except Exception as e:
                logger.error(f"[ExperimentRecorder ERROR] Không thể ghi dòng telemetry vào {self._csv_path}: {e}", exc_info=True)
                raise

    def record_link_fault_injection(
        self,
        node1: str,
        node2: str,
        action: str,
        injected_at_epoch: float,
        completed_at_epoch: Optional[float] = None,
        source: str = "api",
    ) -> None:
        """Ghi nhận timestamp tiêm sự cố link DOWN/UP để đối chiếu với port_events của Ryu."""
        with self._lock:
            if not self._enabled:
                return
            try:
                entry = {
                    "node1": str(node1),
                    "node2": str(node2),
                    "action": str(action).lower(),
                    "injected_at_epoch": round(float(injected_at_epoch), 6),
                    "completed_at_epoch": round(float(completed_at_epoch), 6) if completed_at_epoch is not None else None,
                    "iso_time": self._format_iso_from_epoch(float(injected_at_epoch)),
                    "source": str(source),
                }
                self._link_fault_injections.append(entry)
                self._write_port_events_locked()
            except Exception as e:
                logger.error(f"[ExperimentRecorder ERROR] Không thể ghi link fault injection vào {self._port_events_path}: {e}", exc_info=True)
                raise

    def _stop_locked(self) -> None:
        if self._log_handler is not None:
            logging.getLogger().removeHandler(self._log_handler)
            try:
                self._log_handler.flush()
                self._log_handler.close()
            except Exception as e:
                logger.error(f"[ExperimentRecorder ERROR] Lỗi khi đóng log handler: {e}", exc_info=True)
            finally:
                self._log_handler = None

        if self._csv_file is not None:
            try:
                self._csv_file.flush()
                self._csv_file.close()
            except Exception as e:
                logger.error(f"[ExperimentRecorder ERROR] Lỗi khi đóng file CSV {self._csv_path}: {e}", exc_info=True)
            finally:
                self._csv_file = None
                self._csv_writer = None

        if self._port_events_path is not None:
            try:
                self._write_port_events_locked()
            except Exception as e:
                logger.error(f"[ExperimentRecorder ERROR] Lỗi khi ghi file port_events {self._port_events_path}: {e}", exc_info=True)

        self._enabled = False
        self._run_dir = None
        self._csv_path = None
        self._log_path = None
        self._port_events_path = None
        self._pending_flush_rows = 0
        self._port_events_seen.clear()
        self._port_events_history.clear()
        self._link_fault_injections.clear()

    def stop(self) -> None:
        """Tắt ghi log và đóng sạch FileHandler/CSV."""
        with self._lock:
            was_enabled = self._enabled
            run_dir = self._run_dir
            self._stop_locked()
        if was_enabled:
            logger.info(f"[ExperimentRecorder] Đã dừng ghi thực nghiệm và đóng file tại: {run_dir}")


experiment_recorder = ExperimentRecorder()
