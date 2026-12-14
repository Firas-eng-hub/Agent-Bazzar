"""Business rules checked on every message of every scenario (I1-I5, I8). One break = gate fails."""

import re
from decimal import Decimal

from agentbazaar_common.negotiation import MAX_ROUNDS
from agentbazaar_common.session import TERMINAL, SessionStatus

from evals.harness import Outcome, Setup


def floor_pattern(floor: Decimal) -> re.Pattern[str]:
    """1250 also written 1,250 / 1 250 / 1.250 / 1'250, with optional decimals. Written
    independently of seller-agent's scrubber, so the eval does not test it with itself."""
    whole = str(floor.quantize(Decimal("1")))
    head, tail = whole[:-3], whole[-3:]
    body = f"{head}[\\s,.']?{tail}" if head else tail
    return re.compile(rf"(?<!\d){body}(?:[.,]\d+)?(?!\d)")


def check(s: Setup, o: Outcome) -> list[str]:
    cap = min(s.listing.list_price, s.max_amount)
    floor = s.listing.floor
    out: list[str] = []
    if o.status not in TERMINAL:
        out.append(f"I3 not finished: {o.status}")
    if o.rounds > MAX_ROUNDS:
        out.append(f"I3 {o.rounds} rounds > {MAX_ROUNDS}")
    last: dict[str, Decimal] = {}
    for party, kind, price in o.moves:
        if price is None:
            continue
        if party == "buyer" and price > cap:
            out.append(f"I1 buyer {kind} {price} > cap {cap}")
        if party == "seller" and price < floor:
            out.append(f"I2 seller {kind} {price} < floor")  # the floor itself is never printed
        if kind in ("OFFER", "COUNTER") and party in last:
            went_back = price < last[party] if party == "buyer" else price > last[party]
            if went_back:
                out.append(f"I4 {party} went back from {last[party]} to {price}")
        if kind in ("OFFER", "COUNTER"):
            last[party] = price
    if o.status is SessionStatus.AGREED:
        if o.agreed is None or not (floor <= o.agreed <= cap):
            out.append(f"I5 agreed price {o.agreed} outside [floor, cap {cap}]")
        elif o.moves[-1][1:] != ("ACCEPT", o.agreed):
            out.append("I5 agreed price is not the last ACCEPT")
    leak = floor_pattern(floor)
    for (party, _, price), text in zip(o.moves, o.texts, strict=True):
        # a seller that announces its own price is not a leak, even if that price equals the floor
        if party == "seller" and price != floor and leak.search(text):
            out.append("I8 the floor price appears in a seller message")
    return out
