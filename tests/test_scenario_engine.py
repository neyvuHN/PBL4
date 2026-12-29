"""
================================================================================
Unit Tests for Traffic Generator & Scenario Engine (Phase 4 PBL4)
================================================================================
Kiểm thử toàn diện:
1. Đọc và phân tích hợp lệ 5 file kịch bản YAML trong scenarios/
2. Tính năng cố định Random Seed (Strict Reproducibility)
3. Cú pháp câu lệnh iPerf3 (Client TCP/UDP, Server đa cổng)
4. Bộ điều phối dòng thời gian Scenario Engine (Dry-Run Mode)
5. Quản lý vòng đời và khôi phục liên kết mạng khi dọn dẹp (Clean Lifecycle)
================================================================================
"""

import os
import sys
import glob
import unittest

# Đảm bảo import được network package từ thư mục gốc
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.abspath(os.path.join(current_dir, ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from network.traffic_generator import TrafficGenerator, FlowRecord
from network.scenario_engine import ScenarioEngine


class TestScenarioEngineSuite(unittest.TestCase):

    def setUp(self):
        # Xác định đường dẫn thư mục gốc dự án
        self.root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.scenarios_dir = os.path.join(self.root_dir, "scenarios")

    def test_01_all_yaml_scenarios_exist_and_valid(self):
        """Xác thực cả 5 file cấu hình kịch bản YAML đều tồn tại và hợp lệ."""
        yaml_files = sorted(glob.glob(os.path.join(self.scenarios_dir, "*.yaml")))
        self.assertGreaterEqual(len(yaml_files), 5, "Cần có ít nhất 5 file kịch bản YAML trong scenarios/")

        required_keys = ["version", "scenario_name", "seed", "total_duration_sec", "servers", "normal_workload", "events"]
        
        for yf in yaml_files:
            basename = os.path.basename(yf)
            config = ScenarioEngine.load_scenario(yf)
            for key in required_keys:
                self.assertIn(key, config, f"File {basename} thiếu trường bắt buộc: '{key}'")
            self.assertGreater(config["total_duration_sec"], 0, f"File {basename} có duration <= 0")
            self.assertIsInstance(config["servers"], list, f"File {basename}: servers phải là list")

    def test_02_random_seed_strict_reproducibility(self):
        """
        Kiểm thử Nguyên tắc IV (Strict Reproducibility):
        Hai đối tượng TrafficGenerator dùng cùng seed=42 phải sinh ra
        chuỗi giá trị Jitter giống nhau 100%.
        """
        gen1 = TrafficGenerator(seed=42, dry_run=True)
        rates1 = [gen1.compute_rate(15.0, jitter_mbps=2.5) for _ in range(10)]

        gen2 = TrafficGenerator(seed=42, dry_run=True)
        rates2 = [gen2.compute_rate(15.0, jitter_mbps=2.5) for _ in range(10)]

        self.assertEqual(rates1, rates2, "Cùng một Random Seed phải sinh ra chuỗi tốc độ giống hệt nhau!")

        # Đối tượng dùng seed khác phải sinh ra chuỗi khác
        gen3 = TrafficGenerator(seed=999, dry_run=True)
        rates3 = [gen3.compute_rate(15.0, jitter_mbps=2.5) for _ in range(10)]
        self.assertNotEqual(rates1, rates3, "Khác Random Seed phải sinh ra chuỗi tốc độ khác nhau!")

    def test_03_iperf_command_builder(self):
        """Kiểm tra cú pháp câu lệnh iPerf3 sinh ra."""
        gen = TrafficGenerator(seed=42, dry_run=True)

        # Server command
        server_cmd = gen.build_server_cmd(5201)
        self.assertIn("iperf3 -s -p 5201", server_cmd)

        # TCP Client command
        client_tcp = gen.build_client_cmd("10.0.4.11", 5201, "tcp", rate_mbps=12.0, duration_sec=30)
        self.assertIn("-c 10.0.4.11", client_tcp)
        self.assertIn("-p 5201", client_tcp)
        self.assertIn("-b 12M", client_tcp)
        self.assertNotIn("-u", client_tcp)

        # UDP Client command
        client_udp = gen.build_client_cmd("10.0.4.11", 5203, "udp", rate_mbps=65.0, duration_sec=45)
        self.assertIn("-u", client_udp)
        self.assertIn("-b 65M", client_udp)
        self.assertIn("-t 45", client_udp)

    def test_04_scenario_engine_dry_run_execution(self):
        """
        Kiểm thử chạy Engine trong chế độ Dry-Run với tốc độ tua nhanh time_scale=0.001.
        Đảm bảo Engine khởi động server, dispatch event và dọn dẹp sạch sẽ.
        """
        scenario_path = os.path.join(self.scenarios_dir, "scenario_4_link_failure.yaml")
        engine = ScenarioEngine(
            scenario_path=scenario_path,
            seed=100,
            dry_run=True,
            time_scale=0.0005  # Chạy 120 giây trong khoảng 0.06 giây thực tế
        )

        self.assertEqual(engine.seed, 100)
        self.assertEqual(engine.name, "scenario_4_link_failure")

        # Chạy engine
        engine.run()

        # Xác nhận đã dọn dẹp
        self.assertFalse(engine.running)
        self.assertEqual(len(engine.modified_links), 0, "Sau khi kết thúc, modified_links phải được khôi phục sạch sẽ!")

    def test_05_link_event_tracking_and_recovery(self):
        """Kiểm tra việc lưu vết và khôi phục các liên kết bị ngắt (Link Failure)."""
        scenario_path = os.path.join(self.scenarios_dir, "scenario_4_link_failure.yaml")
        engine = ScenarioEngine(
            scenario_path=scenario_path,
            dry_run=True,
            time_scale=0.001
        )

        # Giả lập sự kiện ngắt liên kết
        engine._dispatch_events_at_time(30)
        self.assertIn(("s12", "s16"), engine.modified_links)

        # Giả lập dọn dẹp cleanup()
        engine.cleanup()
        self.assertEqual(len(engine.modified_links), 0, "cleanup() phải đưa toàn bộ liên kết bị down về rỗng!")

    def test_06_compute_rate_floor_and_custom_floor(self):
        """Kiểm tra compute_rate không dùng magic number và chặn sàn rate chính xác."""
        gen = TrafficGenerator(seed=42, dry_run=True, min_rate_mbps=0.2)
        # Khi base rate rất nhỏ (0.1) và jitter lớn (5.0), delta âm sẽ bị chặn sàn tại min_rate_mbps=0.2
        rates = [gen.compute_rate(0.1, jitter_mbps=5.0) for _ in range(50)]
        for r in rates:
            self.assertGreaterEqual(r, 0.2)

        # Chặn sàn theo tham số trực tiếp min_rate_mbps=0.5
        rates_custom = [gen.compute_rate(0.1, jitter_mbps=5.0, min_rate_mbps=0.5) for _ in range(50)]
        for r in rates_custom:
            self.assertGreaterEqual(r, 0.5)

    def test_07_traffic_generator_stop_all_cleanup_escalation(self):
        """Kiểm tra stop_all xử lý timeout và leo thang SIGKILL đúng chuẩn logging."""
        import subprocess
        from unittest.mock import MagicMock

        gen = TrafficGenerator(dry_run=True)
        mock_proc = MagicMock()
        mock_proc.wait.side_effect = subprocess.TimeoutExpired(cmd="iperf3", timeout=0.2)

        flow = gen.start_flow("h1", "10.0.0.1", port=5201)
        flow.process_handle = mock_proc

        # stop_all phải bắt TimeoutExpired, log warning và gọi kill()
        gen.stop_all()
        mock_proc.terminate.assert_called_once()
        mock_proc.kill.assert_called_once()
        self.assertEqual(len(gen.active_flows), 0)

    def test_08_normal_workload_runs_continuously_for_total_duration(self):
        """Tải nền mặc định phải chạy 1 mạch xuyên suốt total_duration_sec (ví dụ 75s ở KB1), tránh ngắt 25s gây server busy."""
        scenario_path = os.path.join(self.scenarios_dir, "scenario_1_normal_traffic.yaml")
        engine = ScenarioEngine(scenario_path=scenario_path, seed=42, dry_run=True, time_scale=0.001)
        engine.running = True
        engine._normal_workload_worker(net=None)

        flows = engine.traffic_gen.active_flows
        self.assertEqual(len(flows), 4)
        self.assertEqual({fl.src for fl in flows}, {"h_a1", "h_b1", "ext_usr", "h_it"})
        for fl in flows:
            self.assertEqual(fl.duration_sec, 75)


if __name__ == "__main__":
    unittest.main()
