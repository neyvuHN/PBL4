"""
API Feed: WebSocket Server Realtime Engine
Đẩy dữ liệu telemetry thời gian thực (1s/lần) lên Dashboard Frontend Next.js.
"""

import asyncio
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import List
from backend_ai.api.routes import system_state
from backend_ai.ai.predictor import predictor_instance

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSocket Realtime Feed"])


class ConnectionManager:
    """Quản lý các kết nối WebSocket client."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except WebSocketDisconnect:
                client_info = getattr(connection, "client", "unknown")
                logger.info(f"[WebSocket] Client {client_info} đã đóng kết nối.")
                self.disconnect(connection)
            except Exception as e:
                client_info = getattr(connection, "client", "unknown")
                logger.warning(f"[WebSocket Warning] Lỗi khi gửi broadcast tới client {client_info}: {e}")
                self.disconnect(connection)


manager = ConnectionManager()


@router.websocket("/ws/telemetry")
async def websocket_telemetry_endpoint(websocket: WebSocket):
    """Endpoint WebSocket cung cấp luồng telemetry 1Hz liên tục."""
    await manager.connect(websocket)
    try:
        while True:
            # Tự động phát sinh dòng telemetry mô phỏng nếu không có controller thật kết nối
            current_bw = system_state["current_bandwidth"]
            predicted_bw = system_state["predicted_bandwidth"]

            telemetry_payload = {
                "status": system_state["status"],
                "current_bandwidth": current_bw,
                "predicted_bandwidth": predicted_bw,
                "latency_ms": system_state["latency_ms"],
                "packet_loss": system_state["packet_loss"],
                "active_path": system_state["active_path"],
                "mode": system_state["mode"],
                "surge_active": system_state["surge_active"],
                "port_events": system_state.get("port_events", []),
                "active_probe_links": system_state.get("active_probe_links", {})
            }

            await websocket.send_json(telemetry_payload)
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        client_info = getattr(websocket, "client", "unknown")
        logger.info(f"[WebSocket] Client {client_info} đã chủ động đóng kết nối telemetry.")
        manager.disconnect(websocket)
    except Exception as e:
        client_info = getattr(websocket, "client", "unknown")
        logger.warning(f"[WebSocket Warning] Lỗi kết nối luồng telemetry với client {client_info}: {e}")
        manager.disconnect(websocket)
