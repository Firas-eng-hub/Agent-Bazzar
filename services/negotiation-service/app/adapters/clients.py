"""Dapr-backed implementations of the engine's ports."""

import logging

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.guardrail import CheckRequest, Verdict
from agentbazaar_common.session import AgentMove, TurnRequest
from httpx import HTTPError
from pydantic import BaseModel, ValidationError

from app.domain.engine import Unavailable

log = logging.getLogger(__name__)


class AgentClient:
    def __init__(self, dapr: DaprInvoker) -> None:
        self.dapr = dapr

    async def turn(self, app_id: str, req: TurnRequest) -> AgentMove:
        try:
            body = await self.dapr.invoke(
                app_id, "turn", http_method="POST", json=req.model_dump(mode="json")
            )
            return AgentMove.model_validate(body)
        except (DaprInvokeError, HTTPError, ValidationError) as e:
            log.warning("agent %s unavailable: %s", app_id, type(e).__name__)
            raise Unavailable(app_id) from e


class GuardrailClient:
    def __init__(self, dapr: DaprInvoker, app_id: str) -> None:
        self.dapr, self.app_id = dapr, app_id

    async def check(self, req: CheckRequest) -> Verdict:
        try:
            body = await self.dapr.invoke(
                self.app_id, "check", http_method="POST", json=req.model_dump(mode="json")
            )
            return Verdict.model_validate(body)
        except (DaprInvokeError, HTTPError, ValidationError) as e:
            log.warning("guardrail unavailable: %s", type(e).__name__)
            raise Unavailable(self.app_id) from e


class EventPublisher:
    def __init__(self, dapr: DaprInvoker, pubsub: str) -> None:
        self.dapr, self.pubsub = dapr, pubsub

    async def publish(self, topic: str, event: BaseModel) -> None:
        """Best effort: the session state is already saved; a lost UI event is not fatal."""
        try:
            await self.dapr.publish(self.pubsub, topic, event.model_dump(mode="json"))
        except (DaprInvokeError, HTTPError) as e:
            log.error("publish to %s failed: %s", topic, type(e).__name__)
