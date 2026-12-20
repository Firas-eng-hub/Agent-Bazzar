from typing import Annotated, Protocol, cast

from agentbazaar_common.market import MarketView, OpenMarket
from agentbazaar_common.session import OpenSession, SessionView
from fastapi import APIRouter, Depends, HTTPException, Request, status

router = APIRouter()


class Actors(Protocol):
    async def call(self, actor_id: str, method: str, body: object = None) -> object: ...


class Views(Protocol):
    async def get(self, session_id: str) -> SessionView | None: ...


class MarketReader(Protocol):
    async def get(self, market_id: str) -> MarketView | None: ...


def get_sessions(request: Request) -> Actors:
    return cast(Actors, request.app.state.sessions)


def get_views(request: Request) -> Views:
    return cast(Views, request.app.state.views)


def get_markets(request: Request) -> Actors:
    return cast(Actors, request.app.state.markets)


def get_market_views(request: Request) -> MarketReader:
    return cast(MarketReader, request.app.state.market_views)


SessionsDep = Annotated[Actors, Depends(get_sessions)]
MarketsDep = Annotated[Actors, Depends(get_markets)]
MarketViewsDep = Annotated[MarketReader, Depends(get_market_views)]
ViewsDep = Annotated[Views, Depends(get_views)]


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def open_session(req: OpenSession, sessions: SessionsDep) -> SessionView:
    body = await sessions.call(req.session_id, "open", req.model_dump(mode="json"))
    return SessionView.model_validate(body)


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, views: ViewsDep) -> SessionView:
    """From the read model: never waits behind the actor's current turn."""
    view = await views.get(session_id)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown session")
    return view


@router.post("/markets", status_code=status.HTTP_201_CREATED)
async def open_market(req: OpenMarket, markets: MarketsDep) -> MarketView:
    """Strategic mode: opened by the buyer workflow before its sessions. Idempotent."""
    body = await markets.call(req.market_id, "open", req.model_dump(mode="json"))
    return MarketView.model_validate(body)


@router.get("/markets/{market_id}")
async def get_market(market_id: str, views: MarketViewsDep) -> MarketView:
    view = await views.get(market_id)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown market")
    return view
