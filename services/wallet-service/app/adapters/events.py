import logging
from typing import Protocol

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from httpx import HTTPError
from pydantic import BaseModel

log = logging.getLogger(__name__)


class Publisher(Protocol):
    async def publish(self, topic: str, event: BaseModel) -> None: ...


class DaprPublisher:
    def __init__(self, dapr: DaprInvoker, pubsub: str) -> None:
        self.dapr, self.pubsub = dapr, pubsub

    async def publish(self, topic: str, event: BaseModel) -> None:
        """Best effort: the database is the source of truth, events only inform."""
        try:
            await self.dapr.publish(self.pubsub, topic, event.model_dump(mode="json"))
        except (DaprInvokeError, HTTPError) as e:
            log.error("publish to %s failed: %s", topic, type(e).__name__)
