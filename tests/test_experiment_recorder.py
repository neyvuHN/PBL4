"""
Unit tests for toggleable experiment recording:
- ExperimentRecorder (telemetry.csv + backend.log, OFF by default, ON via RECORD_RUN)
- TrafficGenerator & ScenarioEngine optional iPerf3 per-flow log capture
"""

import csv
import logging
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

from backend_ai.services.experiment_recorder import ExperimentRecorder
from backend_ai.services.telemetry_service import TelemetryService
from network.config import resolve_experiment_run_dir
from network.scenario_engine import ScenarioEngine
from network.traffic_generator import TrafficGenerator


class TestExperimentRecorder(unittest.IsolatedAsyncioTestCase):
    """Kiểm thử cơ chế bật/tắt ghi log và CSV thực nghiệm."""

    def test_01_off_by_default_and_path_safety(self):
        """Mặc định RECORD_RUN rỗng -> tắt hoàn toàn; tên chỉ gồm ký tự đặc biệt phải fail-fast."""
        old_val = os.environ.pop("RECORD_RUN", None)
        try:
            self.assertIsNone(resolve_experiment_run_dir())
            rec = ExperimentRecorder()
            self.assertFalse(rec.start())
            self.assertFalse(rec.is_enabled)
            with self.assertRaises(ValueError):
                resolve_experiment_run_dir("...")
        finally:
            if old_val is not None:
                os.environ["RECORD_RUN"] = old_val

    def test_02_records_csv_and_backend_log_and_cleans_up(self):
        """Khi bật RECORD_RUN, ghi đủ telemetry.csv + backend.log và dọn handler sạch khi stop()."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            rec = ExperimentRecorder()
            started = rec.start(run_name="case3 test", base_dir=base_dir)
            self.assertTrue(started)
            self.assertTrue(rec.is_enabled)
            self.assertIsNotNone(rec.run_dir)

            test_logger = logging.getLogger("test.experiment_recorder")
            test_logger.setLevel(logging.INFO)
            test_logger.info("Sample backend event during experiment")

            rec.record_snapshot(
                {
                    "measured_at": 1700000000.5,
                    "telemetry_seq": 7,
                    "status": "online",
                    "is_controller_connected": True,
                    "mode": "AUTO_AI_SCALE",
                    "active_path_id": "16",
                    "routing_state": "DEFAULT",
                    "current_bandwidth": 115.0,
                    "predicted_bandwidth": 118.4,
                    "surge_threshold_mbps": 127.5,
                    "active_path_capacity_mbps": 150.0,
                    "latency_ms": 22.3,
                    "packet_loss": 0.4,
                    "scaling_state": {
                        "is_scaled": True,
                        "scaled_path_id": "16",
                        "baseline_capacity_mbps": 50.0,
                        "effective_capacity_mbps": 150.0,
                        "last_scaling_action": "SCALE_UP",
                        "last_scaling_reason": "Aggregate demand exceeded 68.0 Mbps",
                    },
                }
            )
            rec.stop()
            self.assertFalse(rec.is_enabled)

            run_dir = base_dir / "case3_test"
            csv_path = run_dir / "telemetry.csv"
            log_path = run_dir / "backend.log"
            self.assertTrue(csv_path.is_file())
            self.assertTrue(log_path.is_file())

            with open(csv_path, "r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["telemetry_seq"], "7")
            self.assertEqual(rows[0]["mode"], "AUTO_AI_SCALE")
            self.assertEqual(rows[0]["latency_ms"], "22.3")
            self.assertEqual(rows[0]["packet_loss_pct"], "0.4")
            self.assertEqual(rows[0]["is_scaled"], "True")
            self.assertEqual(rows[0]["effective_capacity_mbps"], "150.0")
            self.assertEqual(rows[0]["last_scaling_action"], "SCALE_UP")

            log_text = log_path.read_text(encoding="utf-8")
            self.assertIn("Sample backend event during experiment", log_text)

    async def test_03_telemetry_service_poll_once_writes_when_recorder_enabled(self):
        """TelemetryService.poll_once() ghi CSV khi experiment_recorder đang bật."""
        from backend_ai.services.experiment_recorder import experiment_recorder

        with tempfile.TemporaryDirectory() as tmpdir:
            mock_monitor = MagicMock()
            mock_monitor.get_network_telemetry.return_value = {
                "is_connected": True,
                "active_switches": 4,
                "packet_loss": 0.15,
                "top_heavy_flows": [],
            }
            mock_monitor.calculate_path_bandwidth.return_value = 32.0
            mock_monitor.get_bottleneck_switch.return_value = "16"
            mock_monitor.calculate_latency_ms.return_value = 21.8
            mock_monitor.get_active_probe_metrics.return_value = {"links": {}}
            mock_monitor.get_port_events.return_value = []
            mock_flow_mgr = MagicMock()

            svc = TelemetryService(monitor=mock_monitor, flow_manager=mock_flow_mgr)
            experiment_recorder.start(run_name="poll_verify", base_dir=Path(tmpdir))
            try:
                await svc.poll_once()
            finally:
                experiment_recorder.stop()

            csv_path = Path(tmpdir) / "poll_verify" / "telemetry.csv"
            with open(csv_path, "r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["current_bandwidth_mbps"], "32.0")
            self.assertEqual(rows[0]["latency_ms"], "21.8")
            self.assertEqual(rows[0]["packet_loss_pct"], "0.15")

    def test_04_traffic_generator_and_scenario_engine_log_dir_toggle(self):
        """TrafficGenerator chỉ mở file log iPerf3 khi log_dir được bật và đóng sạch khi stop_all()."""
        mock_host = MagicMock()
        mock_host.name = "h_traf_a"
        mock_proc = MagicMock()
        mock_host.popen.return_value = mock_proc
        mock_net = MagicMock()
        mock_net.get.return_value = mock_host
        mock_net.hosts = [mock_host]

        # 1. Tắt mặc định -> popen không truyền stdout/stderr
        gen_off = TrafficGenerator(seed=42, dry_run=False)
        rec_off = gen_off.start_flow("h_traf_a", "10.0.4.11", port=5203, protocol="udp", rate_mbps=45.0, duration_sec=10, net=mock_net)
        self.assertIsNone(rec_off.log_path)
        _, kwargs_off = mock_host.popen.call_args
        self.assertNotIn("stdout", kwargs_off)
        gen_off.stop_all(net=mock_net)

        # 2. Bật log_dir -> popen truyền stdout file handle và đóng sạch trong stop_all()
        mock_host.popen.reset_mock()
        with tempfile.TemporaryDirectory() as tmpdir:
            gen_on = TrafficGenerator(seed=42, dry_run=False, log_dir=tmpdir)
            rec_on = gen_on.start_flow("h_traf_a", "10.0.4.11", port=5203, protocol="udp", rate_mbps=45.0, duration_sec=10, flow_name="burst_a", net=mock_net)
            self.assertIsNotNone(rec_on.log_path)
            self.assertTrue(os.path.isfile(rec_on.log_path))
            _, kwargs_on = mock_host.popen.call_args
            log_fh = kwargs_on["stdout"]
            self.assertFalse(log_fh.closed)
            gen_on.stop_all(net=mock_net)
            self.assertTrue(log_fh.closed)

            # 3. ScenarioEngine tự nhận RECORD_RUN -> đặt log_dir=<run_dir>/iperf
            old_run = os.environ.get("RECORD_RUN")
            old_exp_dir = os.environ.get("EXPERIMENT_LOG_DIR")
            try:
                os.environ["RECORD_RUN"] = "case2_run"
                os.environ["EXPERIMENT_LOG_DIR"] = tmpdir
                scenario_path = Path(__file__).resolve().parent.parent / "scenarios" / "scenario_1_normal_traffic.yaml"
                engine = ScenarioEngine(scenario_path=str(scenario_path), dry_run=True)
                self.assertEqual(engine.log_dir, str((Path(tmpdir) / "case2_run" / "iperf").resolve()))
            finally:
                if old_run is None:
                    os.environ.pop("RECORD_RUN", None)
                else:
                    os.environ["RECORD_RUN"] = old_run
                if old_exp_dir is None:
                    os.environ.pop("EXPERIMENT_LOG_DIR", None)
                else:
                    os.environ["EXPERIMENT_LOG_DIR"] = old_exp_dir

    def test_05_controller_monitor_no_retry_probe_cache_and_timeout_failfast(self):
        """ControllerMonitor tắt retry polling, cache probe 0.4s và fail-fast khi summary timeout."""
        import requests
        from backend_ai.adapters.sdn.controller_monitor import ControllerMonitor

        mon = ControllerMonitor(ryu_base_url="http://127.0.0.1:18080")
        adapter = mon.session.get_adapter("http://")
        self.assertEqual(adapter.max_retries.total, 0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"timestamp": 1.0, "total_probed_links": 1, "links": {"12-16": {"avg_rtt_ms": 10.5}}}
        mon.session.get = MagicMock(return_value=mock_resp)

        # Hai lần đọc liên tiếp trong < 0.4s chỉ gọi HTTP 1 lần
        p1 = mon.get_active_probe_metrics()
        p2 = mon.get_active_probe_metrics()
        self.assertEqual(p1["links"]["12-16"]["avg_rtt_ms"], 10.5)
        self.assertEqual(p2["links"]["12-16"]["avg_rtt_ms"], 10.5)
        self.assertEqual(mon.session.get.call_count, 1)

        # invalidate_topology_cache xóa luôn cache probe
        mon.invalidate_topology_cache()
        mon.get_active_probe_metrics()
        self.assertEqual(mon.session.get.call_count, 2)

        # Khi _has_summary_api=True và /summary timeout, không gọi thêm get_switches()
        mon._has_summary_api = True
        mon.is_connected = True
        mon.session.get = MagicMock(side_effect=requests.Timeout("read timed out"))
        mon.get_switches = MagicMock(return_value=["12"])
        res = mon.get_network_telemetry()
        self.assertFalse(res["is_connected"])
        mon.get_switches.assert_not_called()


if __name__ == "__main__":
    unittest.main()
