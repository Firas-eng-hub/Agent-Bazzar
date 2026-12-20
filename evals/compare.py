"""Standard against Strategic mode on the same purchases (Proof A of strategic-negotiation.md).

uv run python -m evals.compare      (from the repo root; a report, not a CI gate)

Every combination of one laptop per shop, 5 mandates and the 27 ways to give the 3 selling
styles to the shops. Every mode sees the same listings, budgets and styles. Isolated is the
control: the strategic buyer without a shared market, to separate its effect from competition.
"""

import asyncio
import itertools
import sys
from collections.abc import Iterator
from decimal import Decimal as D

from evals import harness as h
from evals.purchase import Purchase, broken_rules, isolated, standard, strategic
from evals.scenarios import MANDATES

DELTAS = [D("0.90"), D("0.95"), D("0.99")]
SHOPS = ("techzone", "medina", "premium")
Case = tuple[list[h.Setup], list[Purchase]]  # the same purchase, once per mode
MODES = ("Standard", "Isolated", "Strategic")


def purchases() -> Iterator[list[h.Setup]]:
    """Distinct purchases. The order of the shops rotates, so no shop always moves first."""
    by_shop = [[x for x in h.catalog() if x.shop == shop] for shop in SHOPS]
    seen: set[tuple[object, ...]] = set()
    for items in itertools.product(*by_shop):
        for budget in MANDATES:
            for styles in itertools.product(h.STYLES, repeat=3):
                setups = [
                    h.Setup(x, style, budget)
                    for x, style in zip(items, styles, strict=True)
                    if x.list_price <= budget * h.selection.REACH  # the buyer's own filter
                ]
                key = (budget, *((s.listing.id, s.style) for s in setups))
                if setups and key not in seen:
                    seen.add(key)
                    turn = len(seen) % len(setups)
                    yield setups[turn:] + setups[:turn]


def limit(s: h.Setup) -> D:
    return min(s.listing.list_price, s.max_amount)


def nash_price(setups: list[h.Setup]) -> D | None:
    """Reference price, computed with the real floors (known only here). The shop with the
    lowest floor sells; the buyer's alternative is the next shop's floor, or its own limit."""
    feasible = sorted(
        (s for s in setups if s.listing.floor <= limit(s)), key=lambda s: s.listing.floor
    )
    if not feasible:
        return None
    first = feasible[0]
    alternative = min([limit(first), *(s.listing.floor for s in feasible[1:])])
    return (alternative + first.listing.floor) / 2


def mean(xs: list[D]) -> D:
    return sum(xs, D(0)) / len(xs) if xs else D(0)


def saving(setups: list[h.Setup], p: Purchase) -> D:
    item = next(s.listing for s in setups if s.listing.id == p.winner)
    return (item.list_price - (p.price or D(0))) / item.list_price


def price(p: Purchase) -> D:
    return p.price or D(0)


def table(title: str, cases: list[Case]) -> str:
    possible = [(s, runs) for s, runs in cases if nash_price(s) is not None]
    shared = [(s, runs) for s, runs in possible if all(p.price is not None for p in runs)]
    rows = []
    for k in range(len(MODES)):
        deals = sum(runs[k].price is not None for _, runs in possible)
        gaps = [price(runs[k]) - (nash_price(s) or D(0)) for s, runs in shared]
        rows.append(
            [
                f"{D(deals) / len(possible):.1%} ({deals}/{len(possible)})",
                f"{mean([price(runs[k]) for _, runs in shared]):.0f} TND",
                f"{mean([saving(s, runs[k]) for s, runs in shared]):.1%}",
                f"{mean([D(runs[k].rounds) for _, runs in shared]):.1f}",
                f"{mean(gaps):+.0f} TND",
                f"{mean([abs(g) for g in gaps]):.0f} TND",
            ]
        )
    names = [
        "deals, of those possible",
        "average price *",
        "average saving vs list *",
        "average rounds until decided *",
        "average gap to the Nash price *",
        "average distance from the Nash price *",
    ]
    lines = [f"### {title}", f"| Metric | {' | '.join(MODES)} |", "|---|---|---|---|"]
    lines += [f"| {' | '.join(r)} |" for r in zip(names, *rows, strict=True)]
    lines += ["", f"\\* over the {len(shared)} purchases where every mode reaches a deal."]
    for a, b in ((0, 1), (1, 2), (0, 2)):
        diffs = [price(runs[b]) - price(runs[a]) for _, runs in shared]
        less, more = sum(d < 0 for d in diffs), sum(d > 0 for d in diffs)
        lines.append(
            f"- {MODES[b]} vs {MODES[a]}: {mean(diffs):+.1f} TND on average "
            f"(cheaper {less}, equal {len(diffs) - less - more}, dearer {more})"
        )
    return "\n".join([*lines, ""])


def waiting_cost(base: list[Purchase], by_delta: dict[D, list[Purchase]]) -> str:
    lines = [
        "### Cost of waiting (delta), Strategic mode",
        "| delta | Deals | Average difference vs Standard | Average rounds |",
        "|---|---|---|---|",
    ]
    for delta, runs in by_delta.items():
        both = [(b, r) for b, r in zip(base, runs, strict=True) if b.price and r.price]
        diff = mean([price(r) - price(b) for b, r in both])
        rounds = mean([D(r.rounds) for _, r in both])
        deals = sum(r.price is not None for r in runs)
        lines.append(f"| {delta} | {deals} | {diff:+.1f} TND | {rounds:.1f} |")
    return "\n".join(lines)


async def main() -> int:
    setups = list(purchases())
    base = [await standard(s) for s in setups]
    alone = [await isolated(s) for s in setups]
    by_delta = {delta: [await strategic(s, delta) for s in setups] for delta in DELTAS}
    default = h.buyer_strategic.DELTA
    runs = by_delta[default]
    cases = [(s, list(p)) for s, p in zip(setups, zip(base, alone, runs, strict=True), strict=True)]
    print(f"## Standard vs Strategic: {len(cases)} purchases, delta {default}\n")
    print(table("All purchases", cases))
    for n in (2, 3):
        print(table(f"{n} shops within the buyer's reach", [x for x in cases if len(x[0]) == n]))
    print(waiting_cost(base, by_delta))
    broken = [f for rs in by_delta.values() for p in rs for f in broken_rules(p)]
    refused = sum(len(p.refusals) for p in runs)
    print(f"\nBroken business rules: {len(broken)}. Claims or offers refused: {refused}.")
    print("\n".join(broken[:10]))
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
