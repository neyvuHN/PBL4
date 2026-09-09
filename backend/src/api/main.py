"""
Backend Entry Point: FastAPI Application
Khởi chạy hệ thống điều phối mạng tự trị và cung cấp REST API/WebSocket cho Frontend.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes_telemetry import router as telemetry_router
from .websocket_feed import router as ws_router

app = FastAPI(
    title="PBL4 - SDN AI Network Orchestrator",
    description="Hệ thống giám sát lưu lượng và tự động điều phối tài nguyên mạng dựa trên dự đoán bằng AI",
    version="1.0.0"
)

# Cho phép Next.js Frontend truy cập qua CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gắn các route
app.include_router(telemetry_router)
app.include_router(ws_router)


@app.get("/")
def root():
    return {
        "message": "PBL4 Autonomous SDN Orchestration Backend is Running.",
        "architecture": "Clean Architecture + MAPE-K Loop",
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.src.api.main:app", host="0.0.0.0", port=8000, reload=True)
