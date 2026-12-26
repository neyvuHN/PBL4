"""
Backend Entry Point: FastAPI Application
Khởi chạy hệ thống điều phối mạng tự trị và cung cấp REST API/WebSocket cho Frontend Web NOC.
"""

import sys
import asyncio
import os
import logging
from typing import Dict, Any
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from backend_ai.api.routes import router as telemetry_router, ryu_polling_loop
from backend_ai.api.websocket import router as ws_router
from backend_ai.services.topology_service import topology_service
from backend_ai.services.telemetry_service import telemetry_service
from backend_ai.services.experiment_recorder import experiment_recorder
from backend_ai.ai.predictor import predictor_instance
from backend_ai.decision.policy import policy_engine
from backend_ai.utils.topology_validator import validate_topology_metadata
from network.dpid_utils import load_dpid_metadata
from network.config import (
    BACKEND_HOST,
    BACKEND_PORT,
    UVICORN_RELOAD,
    CORS_ORIGINS,
    CORS_ALLOW_METHODS,
    CORS_ALLOW_HEADERS,
    APP_TITLE,
    APP_DESCRIPTION,
    APP_VERSION,
    APP_ARCHITECTURE,
    TOPOLOGY_METADATA_PATH as DEFAULT_TOPOLOGY_METADATA_PATH,
)


def setup_logging() -> None:
    """Khởi tạo cấu hình logging tập trung nếu chưa có handler nào được thiết lập (Principle IX.1)."""
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )


setup_logging()
logger = logging.getLogger("backend_ai.main")

# Ensure UTF-8 output on Windows console (Principle VIII.7 dòng 112: logged at DEBUG level)
for stream_name, stream_obj in (("stdout", sys.stdout), ("stderr", sys.stderr)):
    if hasattr(stream_obj, "reconfigure"):
        # WARNING: SILENT_EXCEPTION_ALLOWED - Soft platform dependency; terminal reconfigure failure in non-interactive/redirected environments must not block system startup
        try:
            stream_obj.reconfigure(encoding="utf-8")
        except Exception as e:
            logger.debug(f"[Terminal Init Debug] Không thể cấu hình {stream_name} UTF-8: {e}")


def _on_polling_task_done(task: asyncio.Task) -> None:
    """Callback giám sát vòng đời polling_task: ghi nhận và cảnh báo nếu task sập bất thường."""
    try:
        if task.cancelled():
            # WARNING: SILENT_EXCEPTION_ALLOWED - Task was intentionally cancelled during shutdown
            logger.debug(f"[Lifespan] ryu_polling_loop task đã được hủy theo điều phối shutdown: {task}")
            return
        exc = task.exception()
        if exc is not None:
            logger.error(
                f"[Lifespan Error] ryu_polling_loop gặp sự cố nghiêm trọng không xử lý được: {exc}",
                exc_info=exc
            )
        else:
            logger.warning("[Lifespan Warning] ryu_polling_loop đã dừng đột ngột mà không có ngoại lệ!")
    except asyncio.CancelledError as cancel_err:
        # WARNING: SILENT_EXCEPTION_ALLOWED - Task was intentionally cancelled during shutdown
        logger.debug(f"[Lifespan] ryu_polling_loop task ném CancelledError khi kiểm tra trạng thái: {cancel_err}")
    except Exception as e:
        logger.error(f"[Lifespan Error] Ngoại lệ trong callback giám sát ryu_polling_loop: {e}", exc_info=e)


async def supervised_ryu_polling_loop(shutdown_event: asyncio.Event) -> None:
    """
    Supervisor Watchdog cho telemetry_service.start (Principle VIII.2 & IX.4 - Self-Healing).
    Tự động khởi động lại polling loop nếu bị crash ngoài ý muốn khi hệ thống vẫn đang hoạt động.
    """
    restart_delay = 1.0
    while not shutdown_event.is_set():
        try:
            try:
                await ryu_polling_loop(shutdown_event=shutdown_event)
            except TypeError:
                await ryu_polling_loop()
        except asyncio.CancelledError as cancel_err:
            # WARNING: SILENT_EXCEPTION_ALLOWED - Supervised loop cancelled due to server shutdown
            logger.debug(f"[Lifespan Supervisor] Supervised polling loop nhận tín hiệu dừng: {cancel_err}")
            raise
        except Exception as exc:
            if shutdown_event.is_set():
                break
            logger.error(
                f"[Lifespan Supervisor] telemetry_service polling loop sập bất thường: {exc}. "
                f"Tự động tái sinh (Self-Healing) sau {restart_delay:.1f}s...",
                exc_info=exc
            )
            try:
                await asyncio.wait_for(shutdown_event.wait(), timeout=restart_delay)
            except asyncio.TimeoutError as timeout_err:
                # WARNING: SILENT_EXCEPTION_ALLOWED - Backoff timer expired, proceed to restart loop
                logger.debug(f"[Lifespan Supervisor] Hết thời gian chờ backoff ({restart_delay:.1f}s), tiếp tục khởi động lại loop: {timeout_err}")
            restart_delay = min(restart_delay * 2, 10.0)
        else:
            if shutdown_event.is_set():
                break
            logger.warning(
                f"[Lifespan Supervisor] telemetry_service kết thúc đột ngột không ném ngoại lệ. "
                f"Tự động kích hoạt lại sau {restart_delay:.1f}s..."
            )
            try:
                await asyncio.wait_for(shutdown_event.wait(), timeout=restart_delay)
            except asyncio.TimeoutError as timeout_err:
                # WARNING: SILENT_EXCEPTION_ALLOWED - Backoff timer expired, proceed to restart loop
                logger.debug(f"[Lifespan Supervisor] Hết thời gian chờ backoff ({restart_delay:.1f}s), tiếp tục khởi động lại loop: {timeout_err}")
            restart_delay = min(restart_delay * 2, 10.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Thẩm định tính toàn vẹn của đồ thị mạng theo 13 định luật (Principle VIII, X - Fail-Fast Gatekeeper)
    metadata_path = os.getenv(
        "TOPOLOGY_METADATA_PATH",
        str(DEFAULT_TOPOLOGY_METADATA_PATH)
    )
    is_valid, validation_errors = validate_topology_metadata(metadata_path)
    if not is_valid:
        error_msg = (
            f"[FATAL] Thẩm định topology_metadata.json THẤT BẠI ({len(validation_errors)} lỗi vi phạm):\n"
            + "\n".join(f"  - {err}" for err in validation_errors)
        )
        logger.error(error_msg)
        raise RuntimeError(error_msg)

    # Đồng bộ cấu hình metadata đã thẩm định sang topology_service & dpid_utils (Principle IX & X - SSOT)
    load_dpid_metadata(metadata_path=metadata_path, force_reload=True)
    topology_service.metadata_path = metadata_path
    if not topology_service.load_metadata():
        error_msg = f"[FATAL] Không thể tải dữ liệu topology_metadata vào TopologyService từ {metadata_path}"
        logger.error(error_msg)
        raise RuntimeError(error_msg)

    # Khởi tạo App State container (Bước 9: Dependency Injection & State Management)
    app.state.topology_service = topology_service
    app.state.telemetry_service = telemetry_service
    app.state.policy_engine = policy_engine
    app.state.predictor_instance = predictor_instance

    # Khởi tạo ghi log/CSV thực nghiệm nếu RECORD_RUN được bật (mặc định tắt)
    experiment_recorder.start()

    # Tái thiết lập Policy Engine để đảm bảo nạp đúng metadata vừa được thẩm định (Principle IX.1 & X)
    policy_engine.reload()

    logger.info(f"Topology metadata đã được thẩm định và đồng bộ thành công vào TopologyService & PolicyEngine từ {metadata_path}")

    # Khởi chạy vòng lặp tự động đọc chỉ số Ryu REST API ở background qua Supervisor Watchdog (Principle VIII.2 & IX.4)
    shutdown_event = asyncio.Event()
    polling_task = asyncio.create_task(supervised_ryu_polling_loop(shutdown_event))
    polling_task.add_done_callback(_on_polling_task_done)
    yield
    # Graceful shutdown: Báo hiệu dừng và chờ task kết thúc với timeout bảo vệ (Principle VII & IX.4)
    shutdown_event.set()
    polling_task.cancel()
    try:
        await asyncio.wait_for(polling_task, timeout=3.0)
    except asyncio.CancelledError as cancel_err:
        # WARNING: SILENT_EXCEPTION_ALLOWED - Coordinated cancellation of background polling task during shutdown
        logger.debug(f"[Lifespan Shutdown] ryu_polling_loop task hoàn tất hủy an toàn: {cancel_err}")
    except asyncio.TimeoutError as timeout_err:
        logger.warning(
            f"[Lifespan Shutdown Warning] ryu_polling_loop không kết thúc trong vòng 3.0s sau khi cancel: {timeout_err}. "
            "Tiến trình tiếp tục tắt để tránh zombie process."
        )
    finally:
        await telemetry_service.stop()
        experiment_recorder.stop()


app = FastAPI(
    title=APP_TITLE,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    lifespan=lifespan
)

# Cho phép Next.js Frontend kết nối qua CORS với danh sách origin, method, header tường minh (Principle VII & W3C CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=CORS_ALLOW_METHODS,
    allow_headers=CORS_ALLOW_HEADERS,
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Global Exception Handler (Principle VIII.7 - Mandatory Error Context & Structured Logging).
    Bắt giữ mọi ngoại lệ chưa được xử lý ở tầng route, ghi log ERROR kèm context và traceback,
    bảo toàn HTTPException ban đầu (Principle IX.2) và trả về payload JSON có cấu trúc.
    """
    if isinstance(exc, HTTPException):
        logger.warning(
            f"[Global REST Warning] HTTPException {exc.status_code} tại {request.method} {request.url.path}: {exc.detail}"
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": "HTTP Exception",
                "detail": exc.detail,
                "path": request.url.path,
                "method": request.method,
            },
            headers=getattr(exc, "headers", None)
        )

    logger.error(
        f"[Global REST Error] Ngoại lệ chưa xử lý tại {request.method} {request.url.path}: {exc}",
        exc_info=exc
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "detail": str(exc),
            "path": request.url.path,
            "method": request.method,
        }
    )


# Đăng ký REST & WebSocket Routers
app.include_router(telemetry_router)
app.include_router(ws_router)


@app.get("/")
def root() -> Dict[str, Any]:
    return {
        "message": f"{APP_TITLE} Backend AI Module is Running.",
        "architecture": APP_ARCHITECTURE,
        "version": APP_VERSION,
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend_ai.main:app", host=BACKEND_HOST, port=BACKEND_PORT, reload=UVICORN_RELOAD)
