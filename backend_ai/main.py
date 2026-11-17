"""
Backend Entry Point: FastAPI Application
Khởi chạy hệ thống điều phối mạng tự trị và cung cấp REST API/WebSocket cho Frontend Web NOC.
"""

import sys

# Ensure UTF-8 output on Windows console
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception as e:
        sys.stderr.write(f"[Terminal Init Warning] Không thể cấu hình stdout UTF-8: {e}\n")

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend_ai.api.routes import router as telemetry_router, ryu_polling_loop
from backend_ai.api.websocket import router as ws_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Khởi chạy vòng lặp tự động đọc chỉ số Ryu REST API ở background
    polling_task = asyncio.create_task(ryu_polling_loop())
    yield
    polling_task.cancel()


app = FastAPI(
    title="PBL4 - SDN AI Network Orchestrator",
    description="Hệ thống giám sát lưu lượng và tự động điều phối tài nguyên mạng dựa trên dự đoán AI",
    version="2.0.0",
    lifespan=lifespan
)

# Cho phép Next.js Frontend kết nối qua CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Đăng ký REST & WebSocket Routers
app.include_router(telemetry_router)
app.include_router(ws_router)


@app.get("/")
def root():
    return {
        "message": "PBL4 Autonomous SDN Orchestration Backend AI Module is Running.",
        "architecture": "5-Module Design (data, network, controller, backend_ai, frontend)",
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend_ai.main:app", host="0.0.0.0", port=8000, reload=True)

