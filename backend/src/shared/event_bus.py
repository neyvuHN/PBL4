"""
Infrastructure: EventBus
Cơ chế truyền tin bất đồng bộ theo mô hình Pub/Sub (Event-Driven).
Giúp 3 khối Telemetry, AI Prediction và Orchestration chạy không bị block lẫn nhau.
"""

import asyncio
from typing import Dict, List, Callable, Any


class EventBus:
    """Bus thông điệp nội bộ bất đồng bộ."""

    def __init__(self):
        self._subscribers: Dict[str, List[Callable]] = {}

    def subscribe(self, event_name: str, handler: Callable) -> None:
        """Đăng ký hàm xử lý khi có event xảy ra."""
        if event_name not in self._subscribers:
            self._subscribers[event_name] = []
        self._subscribers[event_name].append(handler)

    async def publish(self, event_name: str, payload: Any) -> None:
        """Phát sự kiện tới tất cả các subscriber đã đăng ký."""
        if event_name in self._subscribers:
            for handler in self._subscribers[event_name]:
                if asyncio.iscoroutinefunction(handler):
                    await handler(payload)
                else:
                    handler(payload)
