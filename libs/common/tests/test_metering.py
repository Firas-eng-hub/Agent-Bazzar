from agentbazaar_common.metering import KINDS, exposition, record_usage, token_counts
from agentbazaar_common.talker import MeteredChatClient
from prometheus_client import REGISTRY

# a real answer of the sidecar (Groq, gpt-oss-20b), as dapr-agents normalizes it
USAGE = {
    "prompt_tokens": 74,
    "completion_tokens": 36,
    "total_tokens": 110,
    "completion_tokens_details": {"reasoning_tokens": 25},
}


def sample(kind: str) -> float:
    return REGISTRY.get_sample_value("agentbazaar_llm_tokens_total", {"kind": kind}) or 0.0


def test_every_kind_is_exported_from_the_start() -> None:
    body, _ = exposition()  # 0 before the first call, so increase() sees the first jump
    for kind in KINDS:
        assert f'agentbazaar_llm_tokens_total{{kind="{kind}"}}'.encode() in body


def test_token_counts_with_reasoning() -> None:
    assert token_counts(USAGE) == {"prompt": 74, "completion": 36, "reasoning": 25}


def test_token_counts_without_usage_or_with_junk() -> None:
    assert token_counts(None) == {}
    assert token_counts({}) == {}
    assert token_counts({"prompt_tokens": "x", "completion_tokens": "12"}) == {"completion": 12}


def test_record_usage_adds_up() -> None:
    before = {k: sample(k) for k in KINDS}
    record_usage(USAGE)
    record_usage({"prompt_tokens": 6, "completion_tokens": 4})
    assert sample("prompt") - before["prompt"] == 80
    assert sample("completion") - before["completion"] == 40
    assert sample("reasoning") - before["reasoning"] == 25


def test_record_usage_never_raises() -> None:
    before = sample("prompt")
    record_usage({"completion_tokens_details": "not a dict", "prompt_tokens": object()})
    assert sample("prompt") == before


def test_metered_client_counts_a_sidecar_answer() -> None:
    raw = {
        "outputs": [
            {
                "choices": [{"finishReason": "stop", "message": {"content": "OK."}}],
                "model": "openai/gpt-oss-20b",
                "usage": {"prompt_tokens": "74", "completion_tokens": "36", "total_tokens": "110"},
            }
        ]
    }
    before = sample("prompt"), sample("completion")
    client = MeteredChatClient.model_construct()  # no Dapr connection needed for this method
    envelope = client.translate_response(raw, "llm")
    assert envelope["choices"][0]["message"]["content"] == "OK."
    assert (sample("prompt") - before[0], sample("completion") - before[1]) == (74, 36)
