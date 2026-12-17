import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.tracing import TraceContextMiddleware, instrument_grpc
from fastapi import FastAPI

from app.adapters.clients import EscrowBackends
from app.api.routes import Workflows, router
from app.config import Settings


def create_app(settings: Settings | None = None, workflows: Workflows | None = None) -> FastAPI:
    """workflows: inject a fake in tests; by default the saga runs on a Dapr WorkflowRuntime."""
    cfg = settings or Settings()  # values come from env
    logging.basicConfig(level=logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        dapr = DaprInvoker()
        app.state.views = EscrowBackends(dapr, cfg)
        runtime = None
        if workflows is None:
            import dapr.ext.workflow as wf

            from app.adapters.workflows import DaprWorkflows
            from app.workflows.escrow import register

            runtime = wf.WorkflowRuntime()
            register(runtime, cfg)
            runtime.start()  # type: ignore[no-untyped-call]
            instrument_grpc()  # the saga joins the caller's trace (step 11.4)
            app.state.workflows = DaprWorkflows()
        else:
            app.state.workflows = workflows
        yield
        if runtime is not None:
            runtime.shutdown()  # type: ignore[no-untyped-call]
        await dapr.aclose()

    app = FastAPI(title="escrow-service", lifespan=lifespan)
    app.add_middleware(TraceContextMiddleware)  # forward traceparent (M5 step 11.4)
    app.include_router(router)
    return app
