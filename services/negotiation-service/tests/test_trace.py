from app.domain.state import SessionState
from tests.conftest import NOW, open_req

TP = "00-5b8efff798038103d269b633813fc60c-eee19b7ec3c1b174-01"


def test_session_keeps_the_trace_it_was_opened_in_for_its_reminder_turns() -> None:
    state = SessionState.opened(open_req(), NOW, trace=TP)
    restored = SessionState.model_validate(state.model_dump(mode="json"))  # actor state round-trip
    assert restored.trace == TP


def test_trace_is_internal_not_in_the_public_view() -> None:
    state = SessionState.opened(open_req(), NOW, trace=TP)
    assert "trace" not in state.view().model_dump(mode="json")


def test_old_sessions_without_a_trace_still_load() -> None:
    raw = SessionState.opened(open_req(), NOW).model_dump(mode="json")
    raw.pop("trace")
    assert SessionState.model_validate(raw).trace is None
