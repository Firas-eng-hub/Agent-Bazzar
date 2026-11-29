from typing import Annotated, Protocol, cast

from agentbazaar_common.session import OpenSession, SessionView
from fastapi import APIRouter, Depends, HTTPException, Request, status

router = APIRouter()


class Sessions(Protocol):
    async def call(self, session_id: str, method: str, body: object = None) -> object: ...


class Views(Protocol):
    async def get(self, session_id: str) -> SessionView | None: ...


def get_sessions(request: Request) -> Sessions:
    return cast(Sessions, request.app.state.sessions)


def get_views(request: Request) -> Views:
    return cast(Views, request.app.state.views)


SessionsDep = Annotated[Sessions, Depends(get_sessions)]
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
