"""Reservation state machine for escrow (BR-14). Pure.

reserve: NONE -> RESERVED (stock -1). release: RESERVED -> RELEASED (stock +1).
confirm: RESERVED -> SOLD. Repeating a step is a no-op, so every call is idempotent.
"""

from dataclasses import dataclass
from typing import Literal

from agentbazaar_common.escrow import ReservationState as S

Step = Literal["reserve", "release", "confirm"]


class StockConflict(Exception):
    pass


@dataclass(frozen=True)
class Transition:
    state: S
    stock_delta: int


_TABLE: dict[tuple[S, Step], Transition] = {
    (S.NONE, "reserve"): Transition(S.RESERVED, -1),
    (S.RESERVED, "reserve"): Transition(S.RESERVED, 0),
    (S.RESERVED, "release"): Transition(S.RELEASED, +1),
    (S.RELEASED, "release"): Transition(S.RELEASED, 0),
    (S.NONE, "release"): Transition(S.NONE, 0),  # compensating a reserve that never happened
    (S.RESERVED, "confirm"): Transition(S.SOLD, 0),
    (S.SOLD, "confirm"): Transition(S.SOLD, 0),
}


def transition(current: S, step: Step, stock: int) -> Transition:
    t = _TABLE.get((current, step))
    if t is None:
        raise StockConflict(f"cannot {step} a {current} reservation")
    if stock + t.stock_delta < 0:
        raise StockConflict("out of stock")
    return t
