"""WebSocket connection manager + event broadcasting."""
import asyncio
import logging
from datetime import datetime, timezone

from fastapi import WebSocket

logger = logging.getLogger("skynet.ws")


class ConnectionManager:
    def __init__(self) -> None:
        self.connections: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self.connections.append(ws)
        logger.info("WS client connected (%d total)", len(self.connections))

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            if ws in self.connections:
                self.connections.remove(ws)
        logger.info("WS client disconnected (%d total)", len(self.connections))

    async def broadcast(self, event_type: str, payload: dict) -> None:
        if not self.connections:
            return
        msg = {"type": event_type, "ts": datetime.now(timezone.utc).isoformat(), "data": payload}
        dead = []
        for ws in list(self.connections):
            try:
                await ws.send_json(msg)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    if ws in self.connections:
                        self.connections.remove(ws)


manager = ConnectionManager()


async def emit(event_type: str, payload: dict) -> None:
    """Fire-and-forget broadcast (safe to call from sync code via run_coroutine_threadsafe
    is NOT needed: all our code runs in the same event loop)."""
    try:
        await manager.broadcast(event_type, payload)
    except Exception:  # noqa: BLE001
        logger.exception("WS broadcast failed: %s", event_type)
