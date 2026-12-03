from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.dapr import DaprInvoker
from fastapi import FastAPI

from app.adapters.events import ViolationPublisher
from app.adapters.keys import WalletKeys
from app.api.routes import router
from app.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()  # values come from env

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        dapr = DaprInvoker()
        app.state.settings = cfg
        app.state.publisher = ViolationPublisher(dapr, cfg.pubsub_name)
        app.state.keys = WalletKeys(dapr, cfg.wallet_app_id)
        yield
        await dapr.aclose()

    app = FastAPI(title="guardrail-service", lifespan=lifespan)
    app.include_router(router)
    return app
