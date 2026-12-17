"""The saga is started over gRPC (Dapr workflow client): the call must carry the caller's trace."""

import asyncio

import grpc
from agentbazaar_common import tracing
from grpc import aio

TP = "00-5b8efff798038103d269b633813fc60c-eee19b7ec3c1b174-01"


class Recorder(grpc.GenericRpcHandler):
    def __init__(self) -> None:
        self.metadata: list[dict[str, str | bytes]] = []

    def service(self, details: grpc.HandlerCallDetails) -> grpc.RpcMethodHandler:
        self.metadata.append(dict(details.invocation_metadata))  # type: ignore[attr-defined]
        return grpc.unary_unary_rpc_method_handler(lambda req, ctx: b"ok")


def test_grpc_calls_carry_the_current_traceparent() -> None:
    tracing.instrument_grpc()
    recorder = Recorder()

    async def run() -> None:
        server = aio.server()
        server.add_generic_rpc_handlers((recorder,))
        port = server.add_insecure_port("127.0.0.1:0")
        await server.start()
        async with aio.insecure_channel(f"127.0.0.1:{port}") as channel:
            call = channel.unary_unary("/probe.Svc/Call")
            await call(b"outside")
            with tracing.use(TP):
                await call(b"inside")
        await server.stop(None)

    asyncio.run(run())
    assert "traceparent" not in recorder.metadata[0]
    assert recorder.metadata[1]["traceparent"] == TP
