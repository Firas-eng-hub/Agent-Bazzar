"""LLM token metering (M5 step 15): Prometheus counters for every LLM call of an agent.

The sidecar's Conversation API answer carries the provider's token counts, but Dapr exports
no token metric, so the agents count them here and serve them on /metrics. Prometheus adds
the app and pod labels when it scrapes; the USD cost is a Prometheus recording rule (prices
in the Helm values), so no price lives in the code.
Install with the `agents` extra (prometheus-client).
"""

import logging
from collections.abc import Mapping
from typing import Any

from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

log = logging.getLogger(__name__)

LLM_TOKENS = Counter(
    "agentbazaar_llm_tokens",
    "LLM tokens used by this agent. kind: prompt | completion | reasoning (part of completion)",
    ["model", "kind"],
)


def token_counts(usage: Mapping[str, Any] | None) -> dict[str, int]:
    """OpenAI-style usage dict -> {kind: tokens}; unknown or zero counts are left out."""
    if not usage:
        return {}
    details = usage.get("completion_tokens_details")
    raw = {
        "prompt": usage.get("prompt_tokens"),
        "completion": usage.get("completion_tokens"),
        "reasoning": details.get("reasoning_tokens") if isinstance(details, Mapping) else None,
    }
    counts: dict[str, int] = {}
    for kind, value in raw.items():
        try:
            n = int(value or 0)
        except (TypeError, ValueError):
            continue
        if n > 0:
            counts[kind] = n
    return counts


def answer_model(response: Mapping[str, Any]) -> str | None:
    """The model that answered, from a raw Conversation API (alpha2) response."""
    outputs = response.get("outputs") or []
    first = outputs[0] if isinstance(outputs, list) and outputs else None
    model = first.get("model") if isinstance(first, Mapping) else None
    return model if isinstance(model, str) and model else None


def record_usage(model: str, usage: Mapping[str, Any] | None) -> None:
    """Count one answer's tokens. Never raises: metering must not break an LLM call."""
    try:
        for kind, n in token_counts(usage).items():
            LLM_TOKENS.labels(model=model, kind=kind).inc(n)
    except Exception as e:  # a metrics bug is logged, the agent keeps talking
        log.warning("LLM usage not recorded: %s", type(e).__name__)


def exposition() -> tuple[bytes, str]:
    """Body and content type of the /metrics answer (Prometheus text format)."""
    return generate_latest(), CONTENT_TYPE_LATEST
