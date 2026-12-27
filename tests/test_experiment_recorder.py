"""
Unit tests for toggleable experiment recording:
- ExperimentRecorder (telemetry.csv + backend.log, OFF by default, ON via RECORD_RUN)
- TrafficGenerator & ScenarioEngine optional iPerf3 per-flow log capture
"""

import csv
import json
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
            self.assertIn("is_ai_warmup", rows[0])
            self.assertIn("ai_history_len", rows[0])
            self.assertIn("ai_lookback", rows[0])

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

    def test_06_port_events_json_deduplication_and_fault_injection(self):
        """ExperimentRecorder lưu port_events.json không trùng lặp sự kiện và ghi nhận fault injection."""
        with tempfile.TemporaryDirectory() as tmpdir:
            rec = ExperimentRecorder()
            self.assertTrue(rec.start(run_name="monitor_sc4", base_dir=Path(tmpdir)))

            ev_down = {
                "timestamp": 1700000030.125,
                "dpid": 12,
                "port_no": 3,
                "port_name": "s12-eth3",
                "reason": "MODIFY",
                "status": "DOWN",
                "link_down": True,
            }
            snap = {
                "measured_at": 1700000030.5,
                "telemetry_seq": 10,
                "status": "online",
                "is_controller_connected": True,
                "mode": "AUTO_AI",
                "active_path_id": "15",
                "routing_state": "STEERED",
                "current_bandwidth": 17.0,
                "predicted_bandwidth": 17.0,
                "surge_threshold_mbps": 17.0,
                "active_path_capacity_mbps": 20.0,
                "latency_ms": 12.4,
                "packet_loss": 0.0,
                "port_events": [ev_down],
            }
            rec.record_snapshot(snap)
            # Poll chu kỳ sau vẫn trả cùng ev_down -> không được ghi trùng
            snap2 = dict(snap)
            snap2["measured_at"] = 1700000031.0
            snap2["telemetry_seq"] = 11
            rec.record_snapshot(snap2)

            rec.record_link_fault_injection(
                node1="s12",
                node2="s16",
                action="down",
                injected_at_epoch=1700000030.100,
                completed_at_epoch=1700000030.105,
                source="backend_api",
            )
            rec.stop()

            pe_path = Path(tmpdir) / "monitor_sc4" / "port_events.json"
            self.assertTrue(pe_path.is_file())
            data = json.loads(pe_path.read_text(encoding="utf-8"))
            self.assertEqual(data["total_events"], 1)
            self.assertEqual(data["port_events"][0]["status"], "DOWN")
            self.assertIn("iso_time", data["port_events"][0])
            self.assertEqual(data["total_link_fault_injections"], 1)
            self.assertEqual(data["link_fault_injections"][0]["node1"], "s12")

    def test_07_ping_log_and_link_events_json_recording(self):
        """TrafficGenerator.start_ping ghi ping.log và ScenarioEngine ghi link_events.json theo RECORD_RUN."""
        mock_host = MagicMock()
        mock_host.name = "h_a1"
        mock_proc = MagicMock()
        mock_host.popen.return_value = mock_proc
        mock_net = MagicMock()
        mock_net.get.return_value = mock_host
        mock_net.hosts = [mock_host]

        with tempfile.TemporaryDirectory() as tmpdir:
            old_run = os.environ.get("RECORD_RUN")
            old_exp_dir = os.environ.get("EXPERIMENT_LOG_DIR")
            try:
                os.environ["RECORD_RUN"] = "monitor_sc4"
                os.environ["EXPERIMENT_LOG_DIR"] = tmpdir
                scenario_path = Path(__file__).resolve().parent.parent / "scenarios" / "scenario_4_link_failure.yaml"
                engine = ScenarioEngine(scenario_path=str(scenario_path), dry_run=False, time_scale=0.001)
                self.assertEqual(engine.ping_log_path, str((Path(tmpdir) / "monitor_sc4" / "ping.log").resolve()))
                self.assertEqual(engine.link_events_path, str((Path(tmpdir) / "monitor_sc4" / "link_events.json").resolve()))

                ping_target = engine._select_ping_probe_target()
                self.assertIsNotNone(ping_target)
                self.assertEqual(ping_target, ("h_a1", "10.0.4.11"))

                # Khởi chạy ping và kiểm tra mở/đóng ping.log
                rec = engine.traffic_gen.start_ping(
                    ping_target[0],
                    ping_target[1],
                    interval_sec=0.5,
                    ping_log_path=engine.ping_log_path,
                    net=mock_net,
                )
                self.assertEqual(rec.protocol, "icmp")
                self.assertTrue(Path(engine.ping_log_path).is_file())
                ping_cmd, popen_kwargs = mock_host.popen.call_args[0][0], mock_host.popen.call_args[1]
                self.assertIn("ping -n -D -i 0.5 10.0.4.11", ping_cmd)
                self.assertFalse(popen_kwargs["stdout"].closed)

                # Kích hoạt sự kiện link down tại t=30 và kiểm tra link_events.json
                engine._dispatch_events_at_time(30, net=mock_net)
                mock_net.configLinkStatus.assert_called_with("s12", "s16", "down")
                engine._dispatch_events_at_time(70, net=mock_net)
                mock_net.configLinkStatus.assert_called_with("s12", "s16", "up")

                le_data = json.loads(Path(engine.link_events_path).read_text(encoding="utf-8"))
                self.assertEqual(le_data["total_events"], 2)
                self.assertEqual([e["action"] for e in le_data["link_events"]], ["down", "up"])
                self.assertTrue(all(e["applied"] for e in le_data["link_events"]))
                self.assertIn("injected_at_epoch", le_data["link_events"][0])

                engine.traffic_gen.stop_all(net=mock_net)
                self.assertTrue(popen_kwargs["stdout"].closed)
            finally:
                if old_run is None:
                    os.environ.pop("RECORD_RUN", None)
                else:
                    os.environ["RECORD_RUN"] = old_run
                if old_exp_dir is None:
                    os.environ.pop("EXPERIMENT_LOG_DIR", None)
                else:
                    os.environ["EXPERIMENT_LOG_DIR"] = old_exp_dir


if __name__ == "__main__":
    unittest.main()
