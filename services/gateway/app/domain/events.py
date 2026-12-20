"""Which user a live event belongs to. Pure."""

NESTED = ("session", "intent", "escrow", "market")  # SessionEvent, IntentEvent, EscrowEvent, ...


def event_owner(data: dict[str, object]) -> str | None:
    """Events either carry buyerId at the top or nest a view that does."""
    owner = data.get("buyerId")
    for key in NESTED:
        inner = data.get(key)
        if owner is None and isinstance(inner, dict):
            owner = inner.get("buyerId")
    return owner if isinstance(owner, str) else None
