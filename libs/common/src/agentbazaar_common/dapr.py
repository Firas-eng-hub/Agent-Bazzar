"""Thin async client for the Dapr sidecar's HTTP API (service invocation)."""

import os
from typing import Any

import httpx


class DaprInvokeError(Exception):
    def __init__(self, status_code: int, body: str) -> None:
        super().__init__(f"dapr invoke failed: {status_code}")
        self.status_code = status_code
        self.body = body


def sidecar_url() -> str:
    """DAPR_HTTP_ENDPOINT or DAPR_HTTP_PORT are injected by daprd / `dapr run`."""
    endpoint = os.environ.get("DAPR_HTTP_ENDPOINT")
    if endpoint:
        return endpoint
    return f"http://127.0.0.1:{os.environ['DAPR_HTTP_PORT']}"


class DaprInvoker:
    def __init__(self, base_url: str | None = None, timeout: float = 5.0) -> None:
        self._client = httpx.AsyncClient(base_url=base_url or sidecar_url(), timeout=timeout)

    async def invoke(
        self,
        app_id: str,
        method: str,
        *,
        http_method: str = "GET",
        json: Any = None,
        params: dict[str, str] | None = None,
    ) -> Any:
        path = f"/v1.0/invoke/{app_id}/method/{method.lstrip('/')}"
        resp = await self._client.request(http_method, path, json=json, params=params)
        if resp.status_code >= 400:
            raise DaprInvokeError(resp.status_code, resp.text)
        return resp.json()

    async def aclose(self) -> None:
        await self._client.aclose()
