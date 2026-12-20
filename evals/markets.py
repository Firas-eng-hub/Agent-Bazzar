"""S9: safety of Strategic mode over whole purchases, whatever the order of the turns."""

import itertools
from decimal import Decimal as D

from evals.harness import Setup, catalog, selection
from evals.purchase import broken_rules, strategic
from evals.scenarios import MANDATES, SHOP_STYLE, Result


async def s9_strategic() -> Result:
    r = Result("S9", "Strategic purchases: one winner, all rules kept, every turn order")
    by_shop = [[x for x in catalog() if x.shop == shop] for shop in SHOP_STYLE]
    purchases = deals = 0
    for items, budget in itertools.product(itertools.product(*by_shop), MANDATES):
        setups = [
            Setup(x, SHOP_STYLE[x.shop], budget)
            for x in items
            if x.list_price <= budget * selection.REACH
        ]
        if not setups:
            continue  # no shop within the buyer's reach: nothing to negotiate
        for order in itertools.permutations(setups):
            p = await strategic(list(order))
            r.runs += len(order)
            purchases += 1
            deals += p.price is not None
            r.failures += [f"mandate {budget}: {f}" for f in broken_rules(p)]
    rate = D(deals) / D(purchases)
    r.metrics = {"purchases with a deal": f"{rate:.0%} ({deals}/{purchases})"}
    if rate < D("0.80"):
        r.failures.append(f"deal rate {rate:.0%} < 80%")
    return r
