import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.metering import exposition
from agentbazaar_common.tracing import TraceContextMiddleware
from fastapi import FastAPI, Response

from app.adapters.catalog import PricingClient
from app.api.routes import Talker, router
from app.config import Settings
from app.domain.text import profile


def create_app(settings: Settings | None = None, talker: Talker | None = None) -> FastAPI:
    """talker: inject a fake in tests; by default a Dapr Agents agent is built when the LLM
    is enabled."""
    cfg = settings or Settings()  # type: ignore[call-arg]  # values come from env
    logging.basicConfig(level=logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        dapr = DaprInvoker()
        app.state.settings = cfg
        app.state.pricing = PricingClient(dapr, cfg.catalog_app_id, cfg.shop_id)
        agent = None
        if talker is None and cfg.llm_enabled:
            from agentbazaar_common.talker import AgentTalker  # heavy import: only when used

            role, goal, instructions = profile(cfg.shop_name, cfg.persona)
            agent = AgentTalker(
                name=f"seller-{cfg.shop_id}",
                role=role,
                goal=goal,
                instructions=instructions,
                llm_component=cfg.llm_component,
                timeout_seconds=cfg.llm_timeout_seconds,
            )
            agent.start()
        app.state.talker = talker or agent
        yield
        if agent is not None:
            agent.stop()
        await dapr.aclose()

    app = FastAPI(title=f"seller-agent ({cfg.shop_id})", lifespan=lifespan)
    app.add_middleware(TraceContextMiddleware)  # forward traceparent (M5 step 11.4)
    app.include_router(router)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:  # LLM token counters (M5 step 15), scraped by Prometheus
        body, content_type = exposition()
        return Response(body, media_type=content_type)

    return app
