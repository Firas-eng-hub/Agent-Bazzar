"""Builds the mandate claims for an intent. M3 moves issuing and Ed25519 signing to wallet."""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from agentbazaar_common.mandate import Mandate


def draft_mandate(
    user_id: str, category: str, max_amount: Decimal, now: datetime, ttl: timedelta
) -> Mandate:
    return Mandate(
        sub=user_id,
        intent_id=f"int-{uuid.uuid4().hex[:12]}",
        max_amount=max_amount,
        category=category,
        exp=int((now + ttl).timestamp()),
        nonce=uuid.uuid4().hex,
    )


def event_owner(data: dict[str, object]) -> str | None:
    """The user a live event belongs to: SessionEvent nests it, the others carry buyerId."""
    session = data.get("session")
    owner = session.get("buyerId") if isinstance(session, dict) else data.get("buyerId")
    return owner if isinstance(owner, str) else None
