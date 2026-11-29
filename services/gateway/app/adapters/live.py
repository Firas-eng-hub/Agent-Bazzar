"""In-memory fan-out of live events to each user's WebSockets.

One gateway replica for now: Redis Streams delivers each event to one replica of the
consumer group, so multiple replicas would need a broadcast channel (M5).
"""

import asyncio
import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

log = logging.getLogger(__name__)


class LiveHub:
    def __init__(self) -> None:
        self._sockets: dict[str, set[WebSocket]] = defaultdict(set)

    def add(self, user_id: str, ws: WebSocket) -> None:
        self._sockets[user_id].add(ws)

    def remove(self, user_id: str, ws: WebSocket) -> None:
        self._sockets[user_id].discard(ws)
        if not self._sockets[user_id]:
            del self._sockets[user_id]

    def count(self, user_id: str) -> int:
        return len(self._sockets.get(user_id, ()))

    async def send(self, user_id: str, payload: dict[str, Any]) -> None:
        sockets = list(self._sockets.get(user_id, ()))
        results = await asyncio.gather(
            *(ws.send_json(payload) for ws in sockets), return_exceptions=True
        )
        for ws, res in zip(sockets, results, strict=True):
            if isinstance(res, Exception):
                log.info("dropping dead websocket: %s", type(res).__name__)
                self.remove(user_id, ws)
