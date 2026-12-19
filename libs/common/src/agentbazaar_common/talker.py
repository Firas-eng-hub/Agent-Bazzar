"""The agents' voice: a Dapr Agents DurableAgent that writes the display text of a move.

Each call is one durable Dapr Workflow run (the LLM call is a retried workflow activity,
its conversation memory is kept in the Dapr state store). The run's instance id is
derived from the negotiation turn, so if the negotiation actor retries a turn after a
crash, the same run is picked up (or its finished result returned) instead of a new one.

Prices are never decided here: the caller passes the move it already chose in code.
Install with the `agents` extra: `agentbazaar-common[agents]`.
"""

import asyncio
import json
import logging
from collections.abc import Iterable
from typing import Any

import dapr.ext.workflow as wf
from dapr_agents import DaprChatClient, DurableAgent
from dapr_agents.agents.configs import AgentExecutionConfig, AgentMemoryConfig, AgentStateConfig
from dapr_agents.agents.utils.text_printer import ColorTextFormatter
from dapr_agents.memory import ConversationDaprStateMemory
from dapr_agents.storage.daprstores.stateservice import StateStoreService
from dapr_agents.workflow.runners import AgentRunner

from agentbazaar_common.llm import LLMError
from agentbazaar_common.metering import answer_model, record_usage

log = logging.getLogger(__name__)


class _Quiet(ColorTextFormatter):
    """The framework prints every chat message to stdout; our logs are enough."""

    def print_message(self, *args: object, **kwargs: object) -> None:
        return None


class MeteredChatClient(DaprChatClient):
    """DaprChatClient that counts the tokens of every answer (M5 step 15). Every call, streamed
    or not, goes through translate_response, which already carries the usage dict."""

    def translate_response(self, response: dict[str, Any], model: str) -> dict[str, Any]:
        envelope: dict[str, Any] = super().translate_response(response, model)
        record_usage(answer_model(response) or model, envelope.get("usage"))
        return envelope


class AgentTalker:
    def __init__(
        self,
        *,
        name: str,
        role: str,
        goal: str,
        instructions: Iterable[str],
        llm_component: str,
        statestore: str = "statestore",
        timeout_seconds: int = 8,
        runtime: wf.WorkflowRuntime | None = None,
    ) -> None:
        self.timeout = timeout_seconds
        self.agent = DurableAgent(
            name=name,
            role=role,
            goal=goal,
            instructions=list(instructions),
            llm=MeteredChatClient(component_name=llm_component),
            state=AgentStateConfig(store=StateStoreService(store_name=statestore)),
            memory=AgentMemoryConfig(
                store=ConversationDaprStateMemory(store_name=statestore),
                summarize_on_completion=False,  # would cost one more LLM call per turn
            ),
            execution=AgentExecutionConfig(max_iterations=1),  # no tools: one LLM call
            runtime=runtime,  # shared with the service's own workflows, if any
        )
        self.agent.text_formatter = _Quiet()
        self.runner = AgentRunner(name=f"{name}-runner")
        self.client = wf.DaprWorkflowClient()

    def start(self) -> None:
        self.agent.start()

    def stop(self) -> None:
        self.agent.stop()

    async def say(self, task: str, instance_id: str) -> str:
        """Run (or resume) the agent workflow for one turn and return its message text."""
        try:
            state = await asyncio.to_thread(
                self.client.get_workflow_state, instance_id, fetch_payloads=True
            )
            if state is None:
                output = await self.runner.run(
                    self.agent,
                    {"task": task},
                    instance_id=instance_id,
                    timeout_in_seconds=self.timeout,
                    log=False,
                )
            else:  # retry of a turn we already started: reuse that durable run
                done = await asyncio.to_thread(
                    self.client.wait_for_workflow_completion,
                    instance_id,
                    fetch_payloads=True,
                    timeout_in_seconds=self.timeout,
                )
                output = done.serialized_output if done else None
        except Exception as e:  # the framework raises many types; all mean "no text"
            raise LLMError(f"agent workflow failed: {type(e).__name__}") from e
        return parse_output(output)


def parse_output(output: str | None) -> str:
    """The workflow returns the final assistant message as JSON: {"content": "...", ...}."""
    if not output:
        raise LLMError("agent workflow timed out or returned nothing")
    try:
        body = json.loads(output)
        if isinstance(body, str):  # some versions double-encode
            body = json.loads(body)
        content = body["content"]
    except (ValueError, KeyError, TypeError) as e:
        raise LLMError("unexpected agent output") from e
    if not isinstance(content, str) or not content.strip():
        raise LLMError("empty agent output")
    return content.strip()
