"""
NHÓM E2E-02: TOPOLOGY NORMALIZATION & PATH DISCOVERY
Kiểm chứng dữ liệu topology đi từ Controller Adapter qua Topology Service đến các thành phần sử dụng đồ thị.
Các ca test:
- TC-05: Arbitrary Topology Processing (Không phụ thuộc chữ 's', không nhãn WAN).
- TC-06: Metric Assignment (Phân bổ chính xác capacity, delay trên từng link).
- TC-07: Invalid Topology Metadata Fail-Fast.
- TC-08: Path Discovery Consistency (Khám phá Simple Paths không cycle).
"""

import json
import os
import tempfile
from fastapi.testclient import TestClient

from backend_ai.main import app
from backend_ai.services.topology_service import TopologyService
from tests.e2e_layer2.fixtures.arbitrary_topologies import ARBITRARY_MULTI_PATH_MESH
from tests.e2e_layer2.infrastructure.test_environment import BaseE2ELayer2TestCase


class TestE2E02_TopologyPipeline(BaseE2ELayer2TestCase):
    """Nghiệm thu toàn bộ luồng xử lý đồ thị mạng từ biên Controller tới TopologyService."""

    def test_TC_05_arbitrary_topology_processing(self):
        """TC-05: Xây dựng đồ thị 5-node mesh với tên node sw_src, sw_p1, sw_p2, sw_p3, sw_dst."""
        with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf:
            json.dump(ARBITRARY_MULTI_PATH_MESH, tf)
            tf_path = tf.name

        try:
            topo_svc = TopologyService(metadata_path=tf_path)
            ok = topo_svc.load_metadata()
            self.assertTrue(ok)

            # Cấu hình ControllerTestServer trả về switches tương ứng
            self.server.switches = ["17", "18", "19", "20", "21"]  # 0x11..0x15

            # Kiểm tra các switch không có chữ 's'
            self.assertIn("sw_src", topo_svc.devices_by_id)
            self.assertIn("sw_dst", topo_svc.devices_by_id)
            self.assertIn("10.0.1.10", topo_svc.devices_by_ip)
        finally:
            if os.path.exists(tf_path):
                os.remove(tf_path)

    def test_TC_06_metric_assignment(self):
        """TC-06: Từng liên kết trong đồ thị được gán chính xác capacity và delay độc lập."""
        with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf:
            json.dump(ARBITRARY_MULTI_PATH_MESH, tf)
            tf_path = tf.name

        try:
            topo_svc = TopologyService(metadata_path=tf_path)
            topo_svc.load_metadata()

            # Path 1 link có capacity 50M
            lk1 = topo_svc.links_by_pair.get("sw_src-sw_p1") or topo_svc.links_by_pair.get("17-18")
            self.assertIsNotNone(lk1)
            self.assertEqual(lk1.get("capacity_mbps"), 50.0)

            # Path 2 link có capacity 100M
            lk2 = topo_svc.links_by_pair.get("sw_src-sw_p2") or topo_svc.links_by_pair.get("17-19")
            self.assertIsNotNone(lk2)
            self.assertEqual(lk2.get("capacity_mbps"), 100.0)

            # Path 3 link có capacity 20M
            lk3 = topo_svc.links_by_pair.get("sw_src-sw_p3") or topo_svc.links_by_pair.get("17-20")
            self.assertIsNotNone(lk3)
            self.assertEqual(lk3.get("capacity_mbps"), 20.0)
        finally:
            if os.path.exists(tf_path):
                os.remove(tf_path)

    def test_TC_07_invalid_topology_metadata(self):
        """TC-07: Metadata thiếu policy_thresholds hoặc link config phải bị từ chối rõ ràng."""
        bad_meta = dict(ARBITRARY_MULTI_PATH_MESH)
        bad_meta = json.loads(json.dumps(bad_meta))
        del bad_meta["policy_thresholds"]

        with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf:
            json.dump(bad_meta, tf)
            tf_path = tf.name

        try:
            topo_svc = TopologyService(metadata_path=tf_path)
            ok = topo_svc.load_metadata()
            self.assertFalse(ok, "Phải trả về False khi metadata thiếu policy_thresholds bắt buộc")
        finally:
            if os.path.exists(tf_path):
                os.remove(tf_path)

    def test_TC_08_path_discovery_consistency(self):
        """TC-08: Đồ thị Mesh có 3 đường đi giữa sw_src và sw_dst -> Khám phá đủ 3 paths độc lập."""
        with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf:
            json.dump(ARBITRARY_MULTI_PATH_MESH, tf)
            tf_path = tf.name

        try:
            topo_svc = TopologyService(metadata_path=tf_path)
            topo_svc.load_metadata()

            # Khám phá đường đi transit paths giữa sw_src và sw_dst
            res = topo_svc.discover_transit_paths(source_id="sw_src", target_id="sw_dst")
            paths = res.get("sorted_paths", [])

            # Kỳ vọng độc lập: Có 3 đường đi không chu trình
            self.assertEqual(len(paths), 3, "Phải tìm thấy đủ 3 disjoint paths trong đồ thị mesh")
        finally:
            if os.path.exists(tf_path):
                os.remove(tf_path)
