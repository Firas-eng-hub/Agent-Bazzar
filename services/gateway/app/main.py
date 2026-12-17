from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.tracing import TraceContextMiddleware
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.adapters.agents import AgentsClient
from app.adapters.backends import CatalogClient, WalletClient
from app.adapters.live import LiveHub
from app.api.intents import router as intents_router
from app.api.live import router as live_router
from app.api.routes import router
from app.config import Settings

PASSTHROUGH = {400, 404, 409, 422}


async def _upstream_error(_: Request, exc: Exception) -> JSONResponse:
    """Forward client errors from backends as-is; anything else is a 502."""
    assert isinstance(exc, DaprInvokeError)
    code = exc.status_code if exc.status_code in PASSTHROUGH else 502
    return JSONResponse({"detail": "upstream error"}, status_code=code)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()  # values come from env

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        dapr = DaprInvoker()
        app.state.settings = cfg
        app.state.wallet = WalletClient(dapr, cfg.wallet_app_id)
        app.state.catalog = CatalogClient(dapr, cfg.catalog_app_id)
        app.state.agents = AgentsClient(
            dapr,
            buyer_app_id=cfg.buyer_app_id,
            negotiation_app_id=cfg.negotiation_app_id,
            escrow_app_id=cfg.escrow_app_id,
            pubsub=cfg.pubsub_name,
        )
        app.state.live = LiveHub()
        yield
        await dapr.aclose()

    app = FastAPI(title="gateway", lifespan=lifespan)
    app.add_middleware(TraceContextMiddleware)  # forward traceparent (M5 step 11.4)
    app.add_exception_handler(DaprInvokeError, _upstream_error)
    app.include_router(router)
    app.include_router(intents_router)
    app.include_router(live_router)
    return app
