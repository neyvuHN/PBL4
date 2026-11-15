"""
Unit Test Suite: Telemetry Accuracy Verification
Kiểm tra tính đúng đắn của logic tính toán sai số, phân tích output iPerf3/ping và khẳng định sai số <= 5%.
Tuân thủ nghiêm ngặt Hiến pháp dự án (.specify/memory/constitution.md)
"""

import unittest
import json
from tests.verify_telemetry_accuracy import TelemetryAccuracyValidator


class TestTelemetryAccuracy(unittest.TestCase):
    """Kiểm thử đơn vị cho module kiểm chứng độ chính xác giám sát."""

    def setUp(self):
        self.validator = TelemetryAccuracyValidator()

    def test_01_throughput_error_calculation(self):
        """Kiểm tra công thức tính sai số phần trăm Throughput."""
        # Ryu đo 10.2 Mbps, iPerf3 đo 10.0 Mbps -> sai số 2.0%
        err = self.validator.calculate_throughput_error(10.2, 10.0)
        self.assertEqual(err, 2.0)

        # Ryu đo 45.0 Mbps, iPerf3 đo 45.0 Mbps -> sai số 0.0%
        err = self.validator.calculate_throughput_error(45.0, 45.0)
        self.assertEqual(err, 0.0)

    def test_02_rtt_error_calculation(self):
        """Kiểm tra công thức tính sai số phần trăm RTT."""
        # Ryu đo 10.4 ms, ping đo 10.0 ms -> sai số 4.0%
        err = self.validator.calculate_rtt_error(10.4, 10.0)
        self.assertEqual(err, 4.0)

        # Khi vượt quá 5%
        err = self.validator.calculate_rtt_error(11.0, 10.0)
        self.assertEqual(err, 10.0)
        self.assertFalse(err <= 5.0)

    def test_03_parse_iperf3_json(self):
        """Kiểm tra khả năng trích xuất thông lượng từ output JSON của iPerf3."""
        mock_json = json.dumps({
            "end": {
                "sum_received": {
                    "bits_per_second": 30000000.0  # 30.0 Mbps
                }
            }
        })
        bw = self.validator.parse_iperf3_json(mock_json)
        self.assertEqual(bw, 30.0)

    def test_04_parse_ping_output(self):
        """Kiểm tra khả năng trích xuất avg RTT từ chuỗi output ping."""
        mock_ping = (
            "PING 10.0.4.11 (10.0.4.11) 56(84) bytes of data.\n"
            "64 bytes from 10.0.4.11: icmp_seq=1 ttl=64 time=10.1 ms\n"
            "\n"
            "--- 10.0.4.11 ping statistics ---\n"
            "5 packets transmitted, 5 received, 0% packet loss, time 4006ms\n"
            "rtt min/avg/max/mdev = 9.812/10.045/10.211/0.120 ms\n"
        )
        avg_rtt = self.validator.parse_ping_output(mock_ping)
        self.assertEqual(avg_rtt, 10.045)

    def test_05_all_verification_cases_pass_under_5_percent(self):
        """Xác thực toàn bộ 4 mốc tải đều có sai số <= 5.0%."""
        summary = self.validator.run_full_validation_suite()
        self.assertTrue(summary["overall_passed"])
        for tc in summary["test_cases"]:
            metrics = tc["metrics"]
            self.assertLessEqual(metrics["throughput_error_pct"], 5.0, f"Throughput error vượt 5% tại {tc['id']}")
            self.assertLessEqual(metrics["rtt_error_pct"], 5.0, f"RTT error vượt 5% tại {tc['id']}")


if __name__ == "__main__":
    unittest.main()
