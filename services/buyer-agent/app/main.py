import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.metering import exposition
from agentbazaar_common.tracing import TraceContextMiddleware, instrument_grpc
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.adapters.backends import Backends
from app.api.intents import Workflows
from app.api.intents import router as intents_router
from app.api.routes import Talker, router
from app.config import Settings
from app.domain.text import GOAL, INSTRUCTIONS, ROLE


async def _upstream_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DaprInvokeError)
    code = exc.status_code if exc.status_code in {404, 409, 422} else 502
    return JSONResponse({"detail": "upstream error"}, status_code=code)


def create_app(
    settings: Settings | None = None,
    talker: Talker | None = None,
    workflows: Workflows | None = None,
) -> FastAPI:
    """talker / workflows: inject fakes in tests. By default one Dapr WorkflowRuntime hosts
    both the intent workflow and the Dapr Agents agent that writes the chat text."""
    cfg = settings or Settings()  # values come from env
    logging.basicConfig(level=logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        dapr = DaprInvoker()
        app.state.settings = cfg
        app.state.intents = Backends(dapr, cfg)
        runtime, agent = None, None
        if workflows is None:
            import dapr.ext.workflow as wf

            from app.adapters.workflows import DaprWorkflows
            from app.workflows import intent

            runtime = wf.WorkflowRuntime()
            intent.register(runtime, cfg)
            instrument_grpc()  # the intent workflow joins the caller's trace (step 11.4)
            app.state.workflows = DaprWorkflows()
        else:
            app.state.workflows = workflows
        if talker is None and cfg.llm_enabled:
            from agentbazaar_common.talker import AgentTalker  # heavy import: only when used

            agent = AgentTalker(
                name="buyer",
                role=ROLE,
                goal=GOAL,
                instructions=INSTRUCTIONS,
                llm_component=cfg.llm_component,
                timeout_seconds=cfg.llm_timeout_seconds,
                runtime=runtime,
            )
            agent.start()  # also starts the shared runtime
        elif runtime is not None:
            runtime.start()
        app.state.talker = talker or agent
        yield
        if agent is not None:
            agent.stop()
        if runtime is not None:
            runtime.shutdown()
        await dapr.aclose()

    app = FastAPI(title="buyer-agent", lifespan=lifespan)
    app.add_middleware(TraceContextMiddleware)  # forward traceparent (M5 step 11.4)
    app.add_exception_handler(DaprInvokeError, _upstream_error)
    app.include_router(router)
    app.include_router(intents_router)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:  # LLM token counters (M5 step 15), scraped by Prometheus
        body, content_type = exposition()
        return Response(body, media_type=content_type)

    return app
