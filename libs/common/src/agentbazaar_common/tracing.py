"""W3C trace context through our own code (M5 step 11.4), so one purchase is one trace.

Dapr links a trace across one hop only: when B receives a call from A, B's code must copy the
`traceparent` it received onto its own outgoing calls, or the chain breaks. Here:
- `TraceContextMiddleware` puts the incoming `traceparent` into the OpenTelemetry context
  (a contextvar), for the duration of the request;
- `headers()` gives that context back as headers; `DaprInvoker` adds them to every call;
- `use(traceparent)` restores a saved trace where no request carries one (actor reminders);
- `instrument_grpc()` puts it into gRPC metadata too: workflows are started over gRPC, and Dapr
  links a workflow to its caller's trace only on that path (an HTTP start begins a new trace).
Workflow activities need nothing: when `opentelemetry` is importable, the Dapr workflow worker
runs each activity inside the workflow's trace context already.

Only `opentelemetry-api` is used, no SDK and no exporter: the sidecars export the spans. Without
an SDK the incoming span id is handed on unchanged, so the callee's span hangs directly under
the caller's sidecar span.
"""

from collections.abc import Awaitable, Callable, Iterator, MutableMapping
from contextlib import contextmanager
from typing import Any

from opentelemetry import context as otel_context
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

_propagator = TraceContextTextMapPropagator()
_TRACE_HEADERS = (b"traceparent", b"tracestate")

Scope = MutableMapping[str, Any]
ASGIApp = Callable[
    [Scope, Callable[[], Awaitable[Any]], Callable[[Any], Awaitable[None]]], Awaitable[None]
]


def headers() -> dict[str, str]:
    """The current trace as headers ({} outside any trace)."""
    carrier: dict[str, str] = {}
    _propagator.inject(carrier)
    return carrier


def current_traceparent() -> str | None:
    return headers().get("traceparent")


@contextmanager
def use(traceparent: str | None) -> Iterator[None]:
    """Run a block inside a saved trace; no-op for None."""
    if not traceparent:
        yield
        return
    token = otel_context.attach(_propagator.extract({"traceparent": traceparent}))
    try:
        yield
    finally:
        otel_context.detach(token)


def instrument_grpc() -> None:
    """Add the current traceparent to every grpc.aio call (OpenTelemetry's client instrumentation,
    the same mechanism Dapr Agents uses). Call before the workflow client opens its channel.
    Needs `opentelemetry-instrumentation-grpc` (only the services that start workflows)."""
    from opentelemetry.instrumentation.grpc import GrpcAioInstrumentorClient

    instrumentor = GrpcAioInstrumentorClient()
    if not instrumentor.is_instrumented_by_opentelemetry:
        instrumentor.instrument()


class TraceContextMiddleware:
    """Pure ASGI (not BaseHTTPMiddleware), so the context reaches the endpoint's task."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Callable[[], Awaitable[Any]],
        send: Callable[[Any], Awaitable[None]],
    ) -> None:
        found = {
            k.decode("latin-1"): v.decode("latin-1")
            for k, v in scope.get("headers", [])
            if k in _TRACE_HEADERS
        }
        if scope["type"] != "http" or not found:
            await self.app(scope, receive, send)
            return
        token = otel_context.attach(_propagator.extract(found))
        try:
            await self.app(scope, receive, send)
        finally:
            otel_context.detach(token)
