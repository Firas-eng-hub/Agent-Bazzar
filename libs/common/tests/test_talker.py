import json

import pytest
from agentbazaar_common.llm import LLMError
from agentbazaar_common.talker import parse_output


def test_parses_final_assistant_message() -> None:
    out = json.dumps({"content": " 1340 TND, deal? ", "role": "assistant"})
    assert parse_output(out) == "1340 TND, deal?"


def test_double_encoded_output() -> None:
    assert parse_output(json.dumps(json.dumps({"content": "hi"}))) == "hi"


@pytest.mark.parametrize("bad", [None, "", "not json", json.dumps({"content": ""}), "[]"])
def test_bad_output_is_an_llm_error(bad: str | None) -> None:
    with pytest.raises(LLMError):
        parse_output(bad)
