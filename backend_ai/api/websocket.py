"""
API Feed: WebSocket Server Realtime Engine
Đẩy dữ liệu telemetry thời gian thực lên Dashboard Frontend Next.js theo chu kỳ TELEMETRY_POLL_INTERVAL_SEC.
Triệt tiêu rò rỉ Half-Open Connection bằng cơ chế lắng nghe song công & Heartbeat (Principle VII).
Tách bạch Producer - Consumer qua Atomic Snapshot chống nghẽn CPU (Principle IX.1 & Performance).
Triệt tiêu mã chết & Zombie class ConnectionManager (Principle XII).
Tuân thủ tuyệt đối quy tắc No 'pass' in Catch Blocks (Principle VIII.7).
Kiểm tra toàn vẹn schema tối ưu không re-parse cây dữ liệu lặp lại cho từng client (Principle VIII.1 & IX.1).
Bảo vệ tài nguyên Event Loop chống Ping Flood DoS qua Rate Limiter & Auto Close (Principle VII & Performance).
Đảm bảo an toàn luồng với send_lock cho ASGI WebSocket (Principle IX.1 & Concurrency Safety).
Thu dọn 100% Coroutine con trong finally bảo vệ Clean Lifecycle khi Server Shutdown (Principle VII & IX.4).
Quy tụ hằng số mạng về SSOT network/config.py (Principle X & VIII.1).
"""

from collections.abc import Mapping
import asyncio
import itertools
import logging
import re
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from backend_ai.api.routes import get_latest_telemetry_snapshot
from backend_ai.services.telemetry_service import telemetry_service
from network.config import (
    TELEMETRY_POLL_INTERVAL_SEC,
    WS_HEARTBEAT_PING,
    WS_HEARTBEAT_PONG,
    MIN_HEARTBEAT_INTERVAL_SEC,
    MAX_HEARTBEAT_VIOLATIONS,
    MAX_WS_MESSAGE_SIZE,
    WS_LISTENER_BACKOFF_SEC,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSocket Realtime Feed"])

MAX_LOG_PAYLOAD_PREVIEW_LEN = 50  # Giới hạn độ dài chuỗi hiển thị log audit (Principle VIII.1)

# Bộ đếm tăng dần đơn điệu sinh định danh phiên duy nhất chống trùng ô nhớ RAM (Principle VIII.2 & VII)
_unidentified_counter = itertools.count(1)


def _format_client_info(websocket: WebSocket) -> str:
    """
    Chuẩn hóa thông tin định danh client WebSocket (IP:Port) duy nhất (DRY & Principle VIII.2, VII).
    Hỗ trợ trích xuất IP thực qua Reverse Proxy (X-Forwarded-For, X-Real-IP) bất kể chữ hoa/thường (Principle IX.2).
    Lọc ký tự điều khiển chống tấn công Log/CRLF Injection (CWE-117).
    Nếu thiếu thông tin transport, sinh định danh phiên duy nhất chống mù kiểm toán và log WARNING.
    """
    # 1. Kiểm tra header chuyển tiếp từ Reverse Proxy (Nginx / Next.js Gateway)
    headers = getattr(websocket, "headers", None)
    if isinstance(headers, Mapping):
        forwarded_for = headers.get("x-forwarded-for") or headers.get("X-Forwarded-For")
        if isinstance(forwarded_for, str) and forwarded_for:
            raw_ip = forwarded_for.split(",")[0].strip()
            clean_ip = re.sub(r"[\r\n\t\x00-\x1f\x7f]", "", raw_ip)[:64]
            if clean_ip:
                return f"{clean_ip}:proxy"
        real_ip = headers.get("x-real-ip") or headers.get("X-Real-IP")
        if isinstance(real_ip, str) and real_ip:
            clean_ip = re.sub(r"[\r\n\t\x00-\x1f\x7f]", "", real_ip.strip())[:64]
            if clean_ip:
                return f"{clean_ip}:proxy"

    # 2. Kiểm tra thông tin socket transport gốc
    client = getattr(websocket, "client", None)
    if client is not None:
        host = getattr(client, "host", None)
        port = getattr(client, "port", None)
        if isinstance(host, str) and isinstance(port, (int, str)):
            return f"{host}:{port}"

    # 3. Định danh phiên duy nhất chống trùng lặp định danh khi cấp phát lại ô nhớ (Principle VIII.2 & VII)
    unidentified_id = f"unidentified_client_{next(_unidentified_counter)}"
    logger.warning(
        f"[WebSocket Security] Kết nối socket thiếu metadata IP/Port transport. "
        f"Gán định danh phiên có thể truy vết: {unidentified_id}"
    )
    return unidentified_id


@router.websocket("/ws/telemetry")
async def websocket_telemetry_endpoint(websocket: WebSocket):
    """
    Endpoint WebSocket cung cấp luồng telemetry thời gian thực liên tục (aligned with TELEMETRY_POLL_INTERVAL_SEC).
    Hỗ trợ cơ chế Heartbeat (Ping/Pong) và hủy tức thì coroutine phát khi socket đóng (Clean Lifecycle).
    """
    # Bảo vệ giai đoạn bắt tay WebSocket (Handshake Protection)
    try:
        await websocket.accept()
    except (WebSocketDisconnect, ConnectionResetError, BrokenPipeError, RuntimeError) as handshake_err:
        logger.info(f"[WebSocket Handshake] Client hủy kết nối trước khi hoàn tất bắt tay: {handshake_err}")
        return

    client_info = _format_client_info(websocket)
    send_lock = asyncio.Lock()

    async def client_listener():
        """
        Lắng nghe tín hiệu ping/pong và phát hiện đóng kết nối Half-Open (Principle VII).
        Ngăn ngừa rò rỉ tài nguyên coroutine treo khi client ngắt kết nối đột ngột.
        Có cơ chế rate limiting và ngắt socket an toàn khi phát hiện DoS Ping Flood.
        """
        last_ping_time = 0.0
        consecutive_violations = 0
        try:
            while True:
                data = await websocket.receive_text()
                # Kiểm tra kiểu an toàn (hỗ trợ test mock và runtime thực tế)
                if not isinstance(data, str):
                    logger.debug(
                        f"[WebSocket Listener] Bỏ qua payload không phải chuỗi từ client {client_info}: {type(data)}"
                    )
                    await asyncio.sleep(WS_LISTENER_BACKOFF_SEC)
                    continue

                # Kiểm soát kích thước gói tin theo số lượng byte UTF-8 thực tế (Principle VII & VIII.1)
                payload_bytes = data.encode("utf-8")
                if len(payload_bytes) > MAX_WS_MESSAGE_SIZE:
                    logger.warning(
                        f"[WebSocket Security] Client {client_info} gửi frame vượt quá kích thước cho phép "
                        f"({len(payload_bytes)} bytes > {MAX_WS_MESSAGE_SIZE} bytes), đóng kết nối."
                    )
                    async with send_lock:
                        await websocket.close(
                            code=status.WS_1009_MESSAGE_TOO_BIG,
                            reason="Message too large"
                        )
                    break

                # Loại bỏ ký tự ngắt dòng/khoảng trắng thừa (Robust Protocol Parsing)
                clean_data = data.strip()
                if clean_data == WS_HEARTBEAT_PING:
                    now = asyncio.get_running_loop().time()
                    if now - last_ping_time >= MIN_HEARTBEAT_INTERVAL_SEC:
                        last_ping_time = now
                        consecutive_violations = 0
                        async with send_lock:
                            await websocket.send_text(WS_HEARTBEAT_PONG)
                    else:
                        consecutive_violations += 1
                        last_ping_time = now
                        if consecutive_violations > MAX_HEARTBEAT_VIOLATIONS:
                            logger.warning(
                                f"[WebSocket RateLimit] Client {client_info} vi phạm giới hạn tần suất ping liên tiếp "
                                f"({consecutive_violations} lần > {MAX_HEARTBEAT_VIOLATIONS}), chủ động ngắt kết nối."
                            )
                            async with send_lock:
                                await websocket.close(
                                    code=status.WS_1008_POLICY_VIOLATION,
                                    reason="Rate limit exceeded"
                                )
                            break
                        logger.warning(
                            f"[WebSocket RateLimit] Client {client_info} gửi ping quá dồn dập "
                            f"(<{MIN_HEARTBEAT_INTERVAL_SEC}s), tạm hoãn phản hồi."
                        )
                        await asyncio.sleep(0)
                else:
                    # Ghi nhận log kiểm toán cho các frame không phải ping (Principle VIII.2 & VIII.7)
                    logger.debug(
                        f"[WebSocket Listener] Nhận tin nhắn không xác định từ client {client_info}: "
                        f"{data[:MAX_LOG_PAYLOAD_PREVIEW_LEN]}"
                    )
        except (WebSocketDisconnect, ConnectionResetError, BrokenPipeError, RuntimeError) as net_err:
            logger.info(f"[WebSocket] Client {client_info} ngắt kết nối socket listener: {net_err}")
        except asyncio.CancelledError as cancel_err:
            # WARNING: SILENT_EXCEPTION_ALLOWED - Coordinated cancellation of pending task
            logger.debug(f"[WebSocket Listener] Task client_listener bị hủy theo chu trình điều phối: {cancel_err}")

    async def telemetry_streamer():
        """
        Phát telemetry đồng bộ theo sự kiện từ Atomic Snapshot (Producer-Consumer, Principle IX.1 & Performance).
        Chỉ gửi frame khi snapshot_version thay đổi (có chu kỳ đo mới hoặc cấu hình đổi),
        tránh nhân bản snapshot cũ khi poll_once() bị chậm.
        Đảm bảo an toàn tuần tự qua send_lock.
        """
        last_sent_version: int | None = None
        try:
            while True:
                if last_sent_version is not None:
                    new_version = await telemetry_service.wait_for_snapshot_update(
                        last_sent_version,
                        timeout=TELEMETRY_POLL_INTERVAL_SEC,
                    )
                    if new_version == last_sent_version:
                        continue

                # 1. Tầng logic ứng dụng & snapshot:
                try:
                    telemetry_payload = get_latest_telemetry_snapshot()
                    if not isinstance(telemetry_payload, dict) or not telemetry_payload:
                        raise ValueError("Telemetry snapshot rỗng hoặc sai định dạng dict")
                    # Fail-Fast kiểm tra tính toàn vẹn các trường cốt lõi mà không re-parse toàn bộ cây Pydantic (Principle IX.1)
                    for req_field in ("status", "is_controller_connected", "active_switches", "mode"):
                        if req_field not in telemetry_payload:
                            raise KeyError(f"Telemetry snapshot thiếu trường bắt buộc: {req_field}")
                except Exception as app_err:
                    logger.error(
                        f"[WebSocket Error] Lỗi nghiêm trọng tại tầng ứng dụng khi chuẩn bị telemetry snapshot: {app_err}"
                    )
                    raise

                raw_ver = telemetry_payload.get("snapshot_version")
                payload_version = raw_ver if isinstance(raw_ver, int) else None
                if (
                    last_sent_version is not None
                    and payload_version is not None
                    and payload_version == last_sent_version
                ):
                    await asyncio.sleep(TELEMETRY_POLL_INTERVAL_SEC)
                    continue

                # 2. Tầng truyền tải mạng (Socket layer): Đồng bộ gửi an toàn qua send_lock (Principle IX.1)
                try:
                    async with send_lock:
                        await websocket.send_json(telemetry_payload)
                except (WebSocketDisconnect, ConnectionResetError, BrokenPipeError, RuntimeError) as net_err:
                    logger.info(f"[WebSocket] Client {client_info} đã đóng kết nối socket streamer: {net_err}")
                    break

                last_sent_version = payload_version
                if last_sent_version is None:
                    await asyncio.sleep(TELEMETRY_POLL_INTERVAL_SEC)
        except asyncio.CancelledError as cancel_err:
            # WARNING: SILENT_EXCEPTION_ALLOWED - Coordinated cancellation of telemetry streamer
            logger.debug(f"[WebSocket Streamer] Task telemetry_streamer bị hủy theo chu trình điều phối: {cancel_err}")

    listener_task = None
    streamer_task = None

    try:
        listener_task = asyncio.create_task(client_listener(), name="ws_client_listener")
        streamer_task = asyncio.create_task(telemetry_streamer(), name="ws_telemetry_streamer")

        done, pending = await asyncio.wait(
            [listener_task, streamer_task],
            return_when=asyncio.FIRST_COMPLETED
        )

        for task in pending:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError as cancel_err:
                # WARNING: SILENT_EXCEPTION_ALLOWED - Coordinated cancellation of pending task
                logger.debug(f"[WebSocket Cleanup] Task {task.get_name()} hoàn tất hủy: {cancel_err}")

        # Re-raise ngoại lệ tầng ứng dụng nếu có trong tasks hoàn tất
        for task in done:
            if not task.cancelled() and task.exception():
                exc = task.exception()
                if not isinstance(exc, (WebSocketDisconnect, ConnectionResetError, BrokenPipeError)):
                    raise exc
    except Exception as e:
        logger.error(
            f"[WebSocket Fatal] Lỗi không mong đợi trong luồng telemetry với client {client_info}: {e}",
            exc_info=True
        )
        # Gửi thông báo đóng chuẩn RFC 6455 1011 (Internal Error) nếu socket chưa đóng (Principle VII)
        try:
            from starlette.websockets import WebSocketState
            is_closed = (
                getattr(websocket, "client_state", None) == WebSocketState.DISCONNECTED
                or getattr(websocket, "application_state", None) == WebSocketState.DISCONNECTED
                or (hasattr(websocket, "close") and getattr(websocket.close, "called", False))
            )
            if not is_closed:
                async with send_lock:
                    await websocket.close(
                        code=status.WS_1011_INTERNAL_ERROR,
                        reason="Internal server error"
                    )
        except Exception as close_err:
            logger.debug(f"[WebSocket] Bỏ qua lỗi gửi close frame 1011 tới client {client_info}: {close_err}")
    finally:
        # Thu dọn tuyệt đối 100% coroutine con trong finally chống Zombie Coroutine (Principle VII & IX.4)
        for task in (listener_task, streamer_task):
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError as cancel_err:
                    # WARNING: SILENT_EXCEPTION_ALLOWED - Coordinated cancellation of pending task during shutdown
                    logger.debug(f"[WebSocket Cleanup] Task {task.get_name()} hoàn tất hủy: {cancel_err}")
                except Exception as cleanup_err:
                    logger.warning(f"[WebSocket Cleanup] Ngoại lệ khi hủy task {task.get_name()}: {cleanup_err}")
        logger.debug(f"[WebSocket Cleanup] Kết thúc vòng đời phiên telemetry cho client {client_info}")

