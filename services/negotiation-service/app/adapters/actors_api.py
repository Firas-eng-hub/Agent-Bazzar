"""Calls the NegotiationSession actor through the Dapr sidecar's actor API."""

from typing import Any

import httpx
from agentbazaar_common import tracing
from agentbazaar_common.dapr import sidecar_url

ACTOR_TYPE = "NegotiationSession"


class ActorUnavailable(Exception):
    pass


class SessionActors:
    def __init__(self, base_url: str | None = None, timeout: float = 10.0) -> None:
        self._client = httpx.AsyncClient(base_url=base_url or sidecar_url(), timeout=timeout)

    async def call(self, session_id: str, method: str, body: Any = None) -> Any:
        path = f"/v1.0/actors/{ACTOR_TYPE}/{session_id}/method/{method}"
        try:
            resp = await self._client.put(path, json=body, headers=tracing.headers())
        except httpx.HTTPError as e:
            raise ActorUnavailable(type(e).__name__) from e
        if resp.status_code >= 400:
            raise ActorUnavailable(f"{resp.status_code}")
        return resp.json() if resp.content else None

    async def aclose(self) -> None:
        await self._client.aclose()
