"""
Test Environment & Lifespan Isolation Manager
Quản lý khởi động ControllerTestServer, gán URL biên cho các Adapter Tầng 2,
và dọn dẹp state sạch sẽ sau mỗi ca kiểm thử.
"""

import copy
import json
import os
import tempfile
import unittest

from backend_ai.api.routes import system_state
from backend_ai.services.telemetry_service import telemetry_service
from backend_ai.services.topology_service import topology_service
from tests.e2e_layer2.infrastructure.controller_test_server import ControllerTestServer


class BaseE2ELayer2TestCase(unittest.TestCase):
    """Lớp nền cho toàn bộ 29 ca test E2E Tầng 2."""

    server: ControllerTestServer = None
    server_port: int = 18080

    @classmethod
    def setUpClass(cls):
        cls.server = ControllerTestServer(host="127.0.0.1", port=cls.server_port)
        cls.server.start()

    @classmethod
    def tearDownClass(cls):
        if cls.server:
            cls.server.stop()

    def setUp(self):
        # 1. Reset Controller Test Server
        self.server.reset()

        # 2. Cấu hình Adapter Tầng 2 trỏ sang ControllerTestServer biên
        telemetry_service.monitor.base_url = self.server.base_url
        telemetry_service.flow_manager.base_url = self.server.base_url
        topology_service.monitor.base_url = self.server.base_url

        # 3. Sao lưu trạng thái gốc để cô lập hoàn toàn
        self._orig_system_state = copy.deepcopy(system_state)
        self._orig_telemetry_state = copy.deepcopy(telemetry_service.get_state())
        self._orig_topo_metadata = copy.deepcopy(topology_service.metadata)
        self._orig_topo_meta_path = topology_service.metadata_path

    def tearDown(self):
        # Khôi phục nguyên trạng bộ nhớ đệm
        system_state.clear()
        system_state.update(self._orig_system_state)

        with telemetry_service._state_lock:
            telemetry_service._state.clear()
            telemetry_service._state.update(self._orig_telemetry_state)
            telemetry_service._history.clear()
            telemetry_service._build_atomic_snapshot_locked()

        topology_service.metadata_path = self._orig_topo_meta_path
        topology_service.metadata = self._orig_topo_metadata
        topology_service.load_metadata()
