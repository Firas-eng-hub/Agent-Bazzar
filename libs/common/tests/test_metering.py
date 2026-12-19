from agentbazaar_common.metering import (
    LLM_TOKENS,
    answer_model,
    exposition,
    record_usage,
    token_counts,
)
from agentbazaar_common.talker import MeteredChatClient
from prometheus_client import REGISTRY

# a real answer of the sidecar (Groq, gpt-oss-20b), as dapr-agents normalizes it
USAGE = {
    "prompt_tokens": 74,
    "completion_tokens": 36,
    "total_tokens": 110,
    "completion_tokens_details": {"reasoning_tokens": 25},
}


def sample(model: str, kind: str) -> float:
    v = REGISTRY.get_sample_value("agentbazaar_llm_tokens_total", {"model": model, "kind": kind})
    return v or 0.0


def test_token_counts_with_reasoning() -> None:
    assert token_counts(USAGE) == {"prompt": 74, "completion": 36, "reasoning": 25}


def test_token_counts_without_usage_or_with_junk() -> None:
    assert token_counts(None) == {}
    assert token_counts({}) == {}
    assert token_counts({"prompt_tokens": "x", "completion_tokens": "12"}) == {"completion": 12}


def test_record_usage_adds_up() -> None:
    record_usage("m-test", USAGE)
    record_usage("m-test", {"prompt_tokens": 6, "completion_tokens": 4})
    assert sample("m-test", "prompt") == 80
    assert sample("m-test", "completion") == 40
    assert sample("m-test", "reasoning") == 25


def test_record_usage_never_raises() -> None:
    record_usage("m-junk", {"completion_tokens_details": "not a dict", "prompt_tokens": object()})
    assert sample("m-junk", "prompt") == 0


def test_answer_model() -> None:
    assert answer_model({"outputs": [{"model": "openai/gpt-oss-20b"}]}) == "openai/gpt-oss-20b"
    assert answer_model({"outputs": []}) is None
    assert answer_model({}) is None


def test_metered_client_counts_a_sidecar_answer() -> None:
    raw = {
        "outputs": [
            {
                "choices": [{"finishReason": "stop", "message": {"content": "OK."}}],
                "model": "m-client",
                "usage": {"prompt_tokens": "74", "completion_tokens": "36", "total_tokens": "110"},
            }
        ]
    }
    client = MeteredChatClient.model_construct()  # no Dapr connection needed for this method
    envelope = client.translate_response(raw, "llm")
    assert envelope["choices"][0]["message"]["content"] == "OK."
    assert sample("m-client", "prompt") == 74
    assert sample("m-client", "completion") == 36


def test_exposition_lists_the_counter() -> None:
    LLM_TOKENS.labels(model="m-expo", kind="prompt").inc(1)
    body, ctype = exposition()
    assert b'agentbazaar_llm_tokens_total{kind="prompt",model="m-expo"} 1.0' in body
    assert ctype.startswith("text/plain")
