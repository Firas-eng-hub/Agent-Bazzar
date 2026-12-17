import asyncio
import json
from typing import Any

import httpx
from agentbazaar_common import tracing
from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.tracing import TraceContextMiddleware

TP = "00-5b8efff798038103d269b633813fc60c-eee19b7ec3c1b174-01"


def _call(app: Any, headers: list[tuple[bytes, bytes]]) -> None:
    async def receive() -> dict[str, Any]:
        return {"type": "http.request"}

    async def send(_: Any) -> None:
        return None

    asyncio.run(app({"type": "http", "headers": headers}, receive, send))


def test_middleware_exposes_the_incoming_trace_to_the_endpoint() -> None:
    seen: list[dict[str, str]] = []

    async def endpoint(scope: Any, receive: Any, send: Any) -> None:
        seen.append(tracing.headers())

    _call(TraceContextMiddleware(endpoint), [(b"traceparent", TP.encode())])
    _call(TraceContextMiddleware(endpoint), [])  # no trace in, none out
    assert seen == [{"traceparent": TP}, {}]
    assert tracing.headers() == {}  # restored after the request


def test_use_restores_a_saved_trace_and_ignores_none() -> None:
    with tracing.use(TP):
        assert tracing.current_traceparent() == TP
    with tracing.use(None):
        assert tracing.current_traceparent() is None
    assert tracing.current_traceparent() is None


def test_invoker_forwards_the_trace_on_calls_and_workflow_starts() -> None:
    sent: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        sent.append(req)
        return httpx.Response(202 if "workflows" in req.url.path else 200, json={})

    async def run() -> None:
        dapr = DaprInvoker(base_url="http://sidecar", transport=httpx.MockTransport(handler))
        async with dapr:
            await dapr.invoke("catalog-service", "shops")  # outside a trace: no header
            with tracing.use(TP):
                await dapr.invoke("catalog-service", "shops")
                await dapr.publish("pubsub", "intent.created", {"a": 1})
                await dapr.start_workflow("intent_workflow", "int-1", {"x": 1})

    asyncio.run(run())
    assert "traceparent" not in sent[0].headers
    assert [r.headers["traceparent"] for r in sent[1:]] == [TP, TP, TP]
    start = sent[3]
    assert start.url.path == "/v1.0/workflows/dapr/intent_workflow/start"
    assert start.url.params["instanceID"] == "int-1"
    assert json.loads(start.content) == {"x": 1}
