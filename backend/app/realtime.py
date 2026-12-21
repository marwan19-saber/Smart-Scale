import asyncio
import logging
from typing import Optional, Set
from fastapi import WebSocket

logger = logging.getLogger("smart_scale.realtime")


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)
        logger.info("WebSocket client connected (total=%d)", len(self._connections))

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)
        logger.info("WebSocket client disconnected (total=%d)", len(self._connections))

    async def broadcast(self, payload: dict) -> None:
        if not self._connections:
            return

        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.disconnect(ws)

    def broadcast_threadsafe(self, payload: dict) -> None:
        if (
            self._loop is None
            or self._loop.is_closed()
            or not self._loop.is_running()
            or not self._connections
        ):
            return
        asyncio.run_coroutine_threadsafe(self.broadcast(payload), self._loop)