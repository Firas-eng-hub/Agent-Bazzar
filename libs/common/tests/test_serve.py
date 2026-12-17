import signal

import pytest
import uvicorn
from agentbazaar_common.serve import GracefulServer


async def app(scope: object, receive: object, send: object) -> None:  # unused ASGI app
    return None


def _shutdown_by_sigterm(server: uvicorn.Server) -> None:
    """Enter uvicorn's signal handling and receive SIGTERM, as in a pod being stopped."""
    with server.capture_signals():
        server.handle_exit(signal.SIGTERM, None)
        assert server.should_exit


@pytest.fixture
def raised(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    monkeypatch.setattr(signal, "raise_signal", calls.append)
    return calls


def test_plain_uvicorn_re_raises_sigterm(raised: list[int]) -> None:
    """The behaviour we work around (fails with PermissionError inside our pods)."""
    _shutdown_by_sigterm(uvicorn.Server(uvicorn.Config(app)))
    assert raised == [signal.SIGTERM]


def test_graceful_server_does_not_re_raise(raised: list[int]) -> None:
    before = signal.getsignal(signal.SIGTERM)
    _shutdown_by_sigterm(GracefulServer(uvicorn.Config(app)))
    assert raised == []
    assert signal.getsignal(signal.SIGTERM) == before  # original handler restored
