import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.tracing import TraceContextMiddleware
from dapr.actor.runtime.config import ActorRuntimeConfig
from dapr.actor.runtime.runtime import ActorRuntime
from dapr.ext.fastapi import DaprActor
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.adapters.actor import ActorDeps, NegotiationSession
from app.adapters.actors_api import ActorUnavailable, SessionActors
from app.adapters.clients import AgentClient, EventPublisher, GuardrailClient
from app.adapters.views import SessionViews
from app.api.routes import router
from app.config import Settings
from app.domain.engine import Engine


async def _actor_unavailable(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": "session actor unavailable"}, status_code=503)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()  # values come from env
    logging.basicConfig(level=logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Agent turns include an LLM call: give them most of the turn timeout.
        agents_dapr = DaprInvoker(timeout=cfg.turn_timeout_seconds * 0.8)
        dapr = DaprInvoker()
        engine = Engine(
            AgentClient(agents_dapr),
            GuardrailClient(dapr, cfg.guardrail_app_id),
            cfg.turn_timeout_seconds,
        )
        NegotiationSession.deps = ActorDeps(
            engine,
            EventPublisher(dapr, cfg.pubsub_name),
            SessionViews(dapr, cfg.statestore_name),
            timedelta(seconds=cfg.retry_period_seconds),
        )
        ActorRuntime.set_actor_config(ActorRuntimeConfig(actor_idle_timeout=timedelta(minutes=15)))
        await actor.register_actor(NegotiationSession)
        app.state.sessions = SessionActors()
        app.state.views = NegotiationSession.deps.views
        yield
        await app.state.sessions.aclose()
        await dapr.aclose()
        await agents_dapr.aclose()

    app = FastAPI(title="negotiation-service", lifespan=lifespan)
    app.add_middleware(TraceContextMiddleware)  # forward traceparent (M5 step 11.4)
    actor = DaprActor(app)
    app.add_exception_handler(ActorUnavailable, _actor_unavailable)
    app.include_router(router)
    return app
