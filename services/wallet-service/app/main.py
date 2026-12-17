from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.tracing import TraceContextMiddleware
from fastapi import FastAPI

from app.adapters.db import Database
from app.adapters.events import DaprPublisher, Publisher
from app.adapters.seed import seed
from app.api.escrow import router as escrow_router
from app.api.mandates import router as mandates_router
from app.api.routes import router
from app.config import Settings
from app.domain.mandates import load_key


def create_app(settings: Settings | None = None, publisher: Publisher | None = None) -> FastAPI:
    """publisher: inject a fake in tests; by default events go to Dapr pub/sub."""
    cfg = settings or Settings()  # values come from env

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(cfg.database_url)
        await db.create_schema()
        async with db.sessions() as session:
            await seed(session, cfg.seed_user_password)
        dapr: DaprInvoker | None = None
        if publisher is None:
            dapr = DaprInvoker()
            pub: Publisher = DaprPublisher(dapr, cfg.pubsub_name)
        else:
            pub = publisher
        app.state.settings = cfg
        app.state.db = db
        app.state.signing_key = load_key(cfg.mandate_signing_key)
        app.state.publisher = pub
        yield
        if dapr is not None:
            await dapr.aclose()
        await db.dispose()

    app = FastAPI(title="wallet-service", lifespan=lifespan)
    app.add_middleware(TraceContextMiddleware)  # forward traceparent (M5 step 11.4)
    app.include_router(router)
    app.include_router(mandates_router)
    app.include_router(escrow_router)
    return app
