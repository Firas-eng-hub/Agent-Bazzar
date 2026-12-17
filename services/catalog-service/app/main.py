from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agentbazaar_common.tracing import TraceContextMiddleware
from fastapi import FastAPI

from app.adapters.db import Database
from app.adapters.seed import seed
from app.api.reservations import router as reservations_router
from app.api.routes import router
from app.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()  # values come from env

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(cfg.database_url)
        await db.create_schema()
        async with db.sessions() as session:
            await seed(session)
        app.state.db = db
        yield
        await db.dispose()

    app = FastAPI(title="catalog-service", lifespan=lifespan)
    app.add_middleware(TraceContextMiddleware)  # forward traceparent (M5 step 11.4)
    app.include_router(router)
    app.include_router(reservations_router)
    return app
