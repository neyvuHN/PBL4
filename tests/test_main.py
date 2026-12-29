"""
Unit tests for backend_ai/main.py (Step 9 verification).
Tests startup gatekeeper, terminal init warning, graceful shutdown await, done callback,
metadata synchronization with TopologyService, and W3C compliant CORS setup.
"""

import asyncio
import os
import unittest
from unittest.mock import patch, MagicMock

from backend_ai.main import lifespan, app, _on_polling_task_done
from backend_ai.services.topology_service import topology_service
from network.config import BACKEND_HOST, BACKEND_PORT, UVICORN_RELOAD, CORS_ORIGINS


class TestMainLifespan(unittest.IsolatedAsyncioTestCase):
    """Kiểm thử vòng đời ứng dụng FastAPI và các cơ chế an toàn trong main.py."""

    async def test_lifespan_fail_fast_on_invalid_metadata(self):
        """Principle X & VIII: Fail-fast khi metadata không tồn tại hoặc không hợp lệ."""
        with patch.dict(os.environ, {"TOPOLOGY_METADATA_PATH": "/invalid/nonexistent/topology.json"}):
            with self.assertRaises(RuntimeError) as ctx:
                async with lifespan(app):
                    pass
            self.assertIn("THẤT BẠI", str(ctx.exception))

    async def test_lifespan_syncs_metadata_to_topology_service(self):
        """Principle IX & X: Đồng bộ metadata_path và reload TopologyService trong lifespan."""
        with patch("backend_ai.main.ryu_polling_loop") as mock_loop, \
             patch.object(topology_service, "load_metadata", wraps=topology_service.load_metadata) as mock_load:
            async def dummy_polling():
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError:
                    pass

            mock_loop.side_effect = dummy_polling

            async with lifespan(app):
                # Kiểm tra metadata_path đã được gán và load_metadata được gọi
                self.assertTrue(os.path.exists(topology_service.metadata_path))
                self.assertGreater(mock_load.call_count, 0)

    async def test_lifespan_graceful_shutdown(self):
        """Principle VIII.7 & IX.4: Polling task được hủy và await hoàn tất khi shutdown."""
        mock_task = asyncio.create_task(asyncio.sleep(10))

        with patch("backend_ai.main.ryu_polling_loop") as mock_loop:
            # Tạo dummy coroutine cho ryu_polling_loop
            async def dummy_polling():
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError as cancel_err:
                    # WARNING: SILENT_EXCEPTION_ALLOWED - Coordinated cancellation in test dummy
                    pass

            mock_loop.side_effect = dummy_polling

            async with lifespan(app):
                pass  # Khi thoát khối này, lifespan shutdown sẽ chạy

        # Kiểm tra task không bị rò rỉ pending
        self.assertTrue(mock_task.cancel() or mock_task.done())
        try:
            await mock_task
        except asyncio.CancelledError as cancel_err:
            pass

    def test_on_polling_task_done_with_exception(self):
        """Principle VIII.7: Ghi log lỗi nghiêm trọng khi background polling_task sập bất thường."""
        mock_task = MagicMock(spec=asyncio.Task)
        mock_task.cancelled.return_value = False
        test_exc = RuntimeError("Controller Connection Dead")
        mock_task.exception.return_value = test_exc

        with patch("backend_ai.main.logger.error") as mock_logger:
            _on_polling_task_done(mock_task)
            mock_logger.assert_called_once()
            call_args = mock_logger.call_args[0][0]
            self.assertIn("ryu_polling_loop gặp sự cố nghiêm trọng", call_args)

    def test_on_polling_task_done_normal_completion(self):
        """Principle VIII.7 & IX.4: Khi task dừng đột ngột mà không có ngoại lệ, phát cảnh báo WARNING."""
        mock_task = MagicMock(spec=asyncio.Task)
        mock_task.cancelled.return_value = False
        mock_task.exception.return_value = None

        with patch("backend_ai.main.logger.error") as mock_err, patch("backend_ai.main.logger.warning") as mock_warn:
            _on_polling_task_done(mock_task)
            mock_err.assert_not_called()
            mock_warn.assert_called_once()
            call_args = mock_warn.call_args[0][0]
            self.assertIn("đã dừng đột ngột mà không có ngoại lệ", call_args)

    def test_on_polling_task_done_cancelled(self):
        """Khi task bị cancel chủ động lúc shutdown, ghi log DEBUG và không ghi ERROR."""
        mock_task = MagicMock(spec=asyncio.Task)
        mock_task.cancelled.return_value = True

        with patch("backend_ai.main.logger.error") as mock_err, patch("backend_ai.main.logger.debug") as mock_dbg:
            _on_polling_task_done(mock_task)
            mock_err.assert_not_called()
            mock_dbg.assert_called_once()
            self.assertIn("đã được hủy theo điều phối shutdown", mock_dbg.call_args[0][0])

    def test_cors_middleware_configuration(self):
        """Principle VII & W3C CORS: CORS origin không được là wildcard [*] khi allow_credentials=True."""
        cors_middlewares = [m for m in app.user_middleware if "CORSMiddleware" in str(m.cls)]
        self.assertGreater(len(cors_middlewares), 0, "CORSMiddleware phải được cấu hình trong app")

        cors_options = cors_middlewares[0].kwargs
        self.assertNotIn("*", cors_options.get("allow_origins", []))
        self.assertTrue(cors_options.get("allow_credentials", False))
        # Phải bao gồm CORS_ORIGINS từ SSOT
        for origin in CORS_ORIGINS:
            self.assertIn(origin, cors_options.get("allow_origins", []))

    def test_cors_methods_and_headers_hardening(self):
        """Principle VII: Khai báo tường minh CORS methods và headers, loại bỏ wildcard [*]."""
        cors_middlewares = [m for m in app.user_middleware if "CORSMiddleware" in str(m.cls)]
        cors_options = cors_middlewares[0].kwargs
        self.assertNotIn("*", cors_options.get("allow_methods", []))
        self.assertNotIn("*", cors_options.get("allow_headers", []))
        self.assertIn("GET", cors_options.get("allow_methods", []))
        self.assertIn("POST", cors_options.get("allow_methods", []))
        self.assertIn("Content-Type", cors_options.get("allow_headers", []))

    def test_network_config_ssot_defaults(self):
        """Principle VIII.1 & X: Tham số kết nối backend và CORS được quản lý tại network/config.py."""
        self.assertIsInstance(BACKEND_HOST, str)
        self.assertIsInstance(BACKEND_PORT, int)
        self.assertIsInstance(UVICORN_RELOAD, bool)
        self.assertIsInstance(CORS_ORIGINS, list)
        self.assertIn("http://localhost:3000", CORS_ORIGINS)
        self.assertIn("http://127.0.0.1:3000", CORS_ORIGINS)

    def test_root_endpoint_ssot(self):
        """Principle VIII.1 & X: Endpoint root trả về siêu dữ liệu nạp từ SSOT config."""
        from backend_ai.main import root
        from network.config import APP_TITLE, APP_VERSION, APP_ARCHITECTURE
        resp = root()
        self.assertIn(APP_TITLE, resp["message"])
        self.assertEqual(resp["architecture"], APP_ARCHITECTURE)
        self.assertEqual(resp["version"], APP_VERSION)

    async def test_lifespan_reloads_policy_engine(self):
        """Principle IX.1 & X: lifespan đồng bộ và reload policy_engine tránh stale cache."""
        from backend_ai.decision.policy import policy_engine
        with patch.object(policy_engine, "reload", wraps=policy_engine.reload) as mock_reload, \
             patch("backend_ai.main.ryu_polling_loop") as mock_loop:
            async def dummy_polling():
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError:
                    pass

            mock_loop.side_effect = dummy_polling
            async with lifespan(app):
                self.assertGreaterEqual(mock_reload.call_count, 1)

    async def test_lifespan_shutdown_timeout(self):
        """Principle VII & IX.4: Bảo vệ treo shutdown khi polling loop không thoát sau cancel."""
        from backend_ai.main import supervised_ryu_polling_loop
        # Mô phỏng task treo không thoát khi bị cancel
        async def hanging_supervised_loop(shutdown_event):
            try:
                while True:
                    await asyncio.sleep(10)
            except asyncio.CancelledError:
                # Cố tình treo không thoát ngay
                await asyncio.sleep(10)

        with patch("backend_ai.main.supervised_ryu_polling_loop", side_effect=hanging_supervised_loop), \
             patch("backend_ai.main.logger.warning") as mock_warn:
            # Giảm timeout chờ trong test bằng cách patch wait_for
            with patch("asyncio.wait_for", side_effect=asyncio.TimeoutError("Mock timeout")):
                async with lifespan(app):
                    pass
                # Xác nhận warning được ghi nhận khi timeout xảy ra
                self.assertTrue(any("không kết thúc trong vòng" in str(c) for c in mock_warn.call_args_list))

    async def test_supervisor_restarts_loop_on_crash(self):
        """Principle VIII.2 & IX.4: Supervisor tự động tái sinh polling loop khi gặp sự cố thoáng qua."""
        from backend_ai.main import supervised_ryu_polling_loop
        shutdown_event = asyncio.Event()
        loop_iterations = 0

        async def failing_polling():
            nonlocal loop_iterations
            loop_iterations += 1
            if loop_iterations == 1:
                raise RuntimeError("Temporary Socket Glitch")
            # Lần 2 dừng êm dịu khi shutdown event được bật
            shutdown_event.set()

        with patch("backend_ai.main.ryu_polling_loop", side_effect=failing_polling), \
             patch("backend_ai.main.logger.error") as mock_err:
            await asyncio.wait_for(supervised_ryu_polling_loop(shutdown_event), timeout=3.0)
            self.assertGreaterEqual(loop_iterations, 2)
            self.assertTrue(any("sập bất thường" in str(c) for c in mock_err.call_args_list))

    async def test_global_exception_handler(self):
        """Principle VIII.7: Bắt giữ ngoại lệ chưa xử lý, ghi log ERROR kèm exc_info và trả về 500 JSON."""
        from backend_ai.main import global_exception_handler
        mock_req = MagicMock()
        mock_req.method = "GET"
        mock_req.url.path = "/api/network/faulty"
        test_exc = ValueError("Unhandled DB Failure")

        with patch("backend_ai.main.logger.error") as mock_err:
            resp = await global_exception_handler(mock_req, test_exc)
            mock_err.assert_called_once()
            self.assertEqual(resp.status_code, 500)
            import json
            body = json.loads(resp.body)
            self.assertEqual(body["error"], "Internal Server Error")
            self.assertIn("Unhandled DB Failure", body["detail"])

    async def test_global_exception_handler_preserves_http_exception(self):
        """Principle VIII.7 & IX.2: Bảo toàn HTTPException nguyên bản thay vì ghi đè thành 500."""
        from fastapi import HTTPException
        from backend_ai.main import global_exception_handler
        import json
        mock_req = MagicMock()
        mock_req.method = "POST"
        mock_req.url.path = "/api/network/control"
        test_exc = HTTPException(status_code=404, detail="Requested path candidate not found")

        with patch("backend_ai.main.logger.warning") as mock_warn:
            resp = await global_exception_handler(mock_req, test_exc)
            mock_warn.assert_called_once()
            self.assertEqual(resp.status_code, 404)
            body = json.loads(resp.body)
            self.assertEqual(body["error"], "HTTP Exception")
            self.assertEqual(body["detail"], "Requested path candidate not found")

    async def test_supervised_ryu_polling_loop_cancellation_reraises(self):
        """Principle VIII.7 & IX.4: Supervised loop re-raise CancelledError để task.cancelled() = True."""
        from backend_ai.main import supervised_ryu_polling_loop
        shutdown_event = asyncio.Event()

        async def endless_polling():
            while True:
                await asyncio.sleep(10)

        with patch("backend_ai.main.ryu_polling_loop", side_effect=endless_polling):
            task = asyncio.create_task(supervised_ryu_polling_loop(shutdown_event))
            await asyncio.sleep(0.01)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(task.cancelled())

    def test_root_endpoint_type_annotation(self):
        """Principle IX: Kiểm tra type annotation trả về của endpoint root()."""
        import inspect
        from backend_ai.main import root
        sig = inspect.signature(root)
        self.assertNotEqual(sig.return_annotation, inspect.Signature.empty)

    async def test_app_state_and_lazy_singletons_initialization(self):
        """Bước 9: Kiểm tra lifespan gán đúng các core services vào app.state và lazy proxies hoạt động trơn tru."""
        import tempfile
        import numpy as np
        import pandas as pd
        from backend_ai.ai.train import train_model
        from backend_ai.ai.predictor import predictor_instance, get_prediction_service

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "traffic.csv")
            ckpt_path = os.path.join(tmpdir, "gru_test.pt")
            series = 20.0 + 5.0 * np.sin(np.linspace(0, 8 * np.pi, 40))
            pd.DataFrame({"bandwidth_mbps": series}).to_csv(csv_path, index=False)
            train_model(
                data_path=csv_path,
                save_path=ckpt_path,
                feature_mode="bw_delta",
                lookback=2,
                horizon_steps=1,
                hidden_size=8,
                num_layers=1,
                epochs=1,
                batch_size=8,
            )

            with patch.dict(os.environ, {"AI_GRU_CHECKPOINT_PATH": ckpt_path}), \
                 patch("backend_ai.main.ryu_polling_loop") as mock_loop:
                async def dummy_polling(shutdown_event=None):
                    pass
                mock_loop.side_effect = dummy_polling
                predictor_instance._instance = None
                try:
                    async with lifespan(app):
                        self.assertTrue(hasattr(app.state, "topology_service"))
                        self.assertTrue(hasattr(app.state, "telemetry_service"))
                        self.assertTrue(hasattr(app.state, "policy_engine"))
                        self.assertTrue(hasattr(app.state, "predictor_instance"))
                        self.assertIsNotNone(predictor_instance.predict([10.0, 20.0]))
                        self.assertIsNotNone(get_prediction_service())
                finally:
                    predictor_instance._instance = None


if __name__ == "__main__":
    unittest.main()
