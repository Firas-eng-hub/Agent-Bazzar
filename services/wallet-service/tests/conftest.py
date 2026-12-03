from collections.abc import Iterator
from pathlib import Path

import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import BaseModel

PASSWORD = "test-password"


class FakePublisher:
    def __init__(self) -> None:
        self.sent: list[tuple[str, BaseModel]] = []

    async def publish(self, topic: str, event: BaseModel) -> None:
        self.sent.append((topic, event))


@pytest.fixture
def publisher() -> FakePublisher:
    return FakePublisher()


@pytest.fixture
def client(tmp_path: Path, publisher: FakePublisher) -> Iterator[TestClient]:
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/wallet.db", seed_user_password=PASSWORD
    )
    with TestClient(create_app(settings, publisher=publisher)) as c:
        yield c
