import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.adapters.backends import Backends
from app.api.routes import Talker, router
from app.config import Settings
from app.domain.text import GOAL, INSTRUCTIONS, ROLE


async def _upstream_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DaprInvokeError)
    code = exc.status_code if exc.status_code in {404, 409, 422} else 502
    return JSONResponse({"detail": "upstream error"}, status_code=code)


def create_app(settings: Settings | None = None, talker: Talker | None = None) -> FastAPI:
    """talker: inject a fake in tests; by default a Dapr Agents agent is built when the LLM
    is enabled."""
    cfg = settings or Settings()  # values come from env
    logging.basicConfig(level=logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        dapr = DaprInvoker()
        app.state.settings = cfg
        app.state.backends = Backends(dapr, cfg.catalog_app_id, cfg.negotiation_app_id)
        agent = None
        if talker is None and cfg.llm_enabled:
            from agentbazaar_common.talker import AgentTalker  # heavy import: only when used

            agent = AgentTalker(
                name="buyer",
                role=ROLE,
                goal=GOAL,
                instructions=INSTRUCTIONS,
                llm_component=cfg.llm_component,
                timeout_seconds=cfg.llm_timeout_seconds,
            )
            agent.start()
        app.state.talker = talker or agent
        yield
        if agent is not None:
            agent.stop()
        await dapr.aclose()

    app = FastAPI(title="buyer-agent", lifespan=lifespan)
    app.add_exception_handler(DaprInvokeError, _upstream_error)
    app.include_router(router)
    return app
