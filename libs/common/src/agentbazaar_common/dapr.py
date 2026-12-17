"""Thin async client for the Dapr sidecar's HTTP API (service invocation)."""

import os
from typing import Any

import httpx

from agentbazaar_common import tracing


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
    """Every call forwards the current trace context (agentbazaar_common.tracing)."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,  # tests
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url or sidecar_url(), timeout=timeout, transport=transport
        )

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
        try:
            resp = await self._client.request(
                http_method, path, json=json, params=params, headers=tracing.headers()
            )
        except httpx.TimeoutException as e:
            raise DaprInvokeError(504, type(e).__name__) from e
        except httpx.HTTPError as e:
            raise DaprInvokeError(503, type(e).__name__) from e
        if resp.status_code >= 400:
            raise DaprInvokeError(resp.status_code, resp.text)
        return resp.json()

    async def publish(self, pubsub: str, topic: str, data: Any) -> None:
        """Publish a CloudEvent (Dapr wraps the JSON body) on a pub/sub topic."""
        resp = await self._client.post(
            f"/v1.0/publish/{pubsub}/{topic}", json=data, headers=tracing.headers()
        )
        if resp.status_code >= 400:
            raise DaprInvokeError(resp.status_code, resp.text)

    async def get_state(self, store: str, key: str) -> Any:
        """Value of a plain (non-actor) state key, or None."""
        resp = await self._client.get(f"/v1.0/state/{store}/{key}", headers=tracing.headers())
        if resp.status_code == 204 or not resp.content:
            return None
        if resp.status_code >= 400:
            raise DaprInvokeError(resp.status_code, resp.text)
        return resp.json()

    async def save_state(self, store: str, key: str, value: Any) -> None:
        resp = await self._client.post(
            f"/v1.0/state/{store}", json=[{"key": key, "value": value}], headers=tracing.headers()
        )
        if resp.status_code >= 400:
            raise DaprInvokeError(resp.status_code, resp.text)

    async def invoke_binding(
        self, name: str, operation: str, data: Any, metadata: dict[str, str] | None = None
    ) -> None:
        """Call an output binding (e.g. smtp)."""
        body = {"operation": operation, "data": data, "metadata": metadata or {}}
        resp = await self._client.post(
            f"/v1.0/bindings/{name}", json=body, headers=tracing.headers()
        )
        if resp.status_code >= 400:
            raise DaprInvokeError(resp.status_code, resp.text)

    async def start_workflow(self, name: str, instance_id: str, data: Any) -> None:
        """Start a workflow through the sidecar's HTTP API. Unlike the Python workflow client,
        this request carries the caller's traceparent, so the workflow joins the caller's trace."""
        resp = await self._client.post(
            f"/v1.0/workflows/dapr/{name}/start",
            params={"instanceID": instance_id},
            json=data,
            headers=tracing.headers(),
        )
        if resp.status_code >= 400:
            raise DaprInvokeError(resp.status_code, resp.text)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "DaprInvoker":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()
