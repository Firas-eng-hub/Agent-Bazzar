from decimal import Decimal

from agentbazaar_common.negotiation import MessageType
from app.domain.strategy import Decision
from app.domain.text import clean, profile, task
from helpers import FLOOR, view


def test_floor_is_redacted() -> None:
    out = clean("Okay, my floor is 1250 TND (or 1250.000), final price 1300.", FLOOR)
    assert "1250" not in out and "1300" in out


def test_floor_with_thousands_separator_is_redacted() -> None:
    nnbsp = chr(0x202F)
    out = clean(f"I can't go under 1{nnbsp}250 TND or 1,250.000 TND.", FLOOR)
    assert "250" not in out


def test_long_text_is_cut() -> None:
    assert len(clean("x" * 1000, Decimal("1"))) == 300


def test_prompts_never_contain_floor() -> None:
    v = view(("buyer", MessageType.OFFER, "900"))
    role, goal, rules = profile("TechZone", "fast")
    prompt = role + goal + "".join(rules) + task(v, Decision(MessageType.COUNTER, Decimal("1340")))
    assert "1250" not in prompt and "1340" in prompt
