#!/usr/bin/env bash
# Demo reset: top every listing back up to its seed stock (app/adapters/seed.py), e.g. after chaos runs.
# Runs the catalog service's own code in its pod (same DATABASE_URL, same seed list): no direct SQL, no new image.
# Only raises stock; skips a listing that has a RESERVED unit (an escrow in flight would release it later: +1 twice).
#   scripts/catalog-restock.sh        (k3s; namespace from NAMESPACE, default agentbazaar)
set -euo pipefail
NS=${NAMESPACE:-agentbazaar}
kubectl -n "$NS" exec -i deploy/catalog-service -c app -- python - <<'PY'
import asyncio

from sqlalchemy import select

from app.adapters.db import Database
from app.adapters.orm import Listing, Reservation
from app.adapters.seed import listings
from app.config import Settings


async def main() -> None:
    db = Database(Settings().database_url)
    async with db.sessions() as s:
        held = set(await s.scalars(select(Reservation.listing_id).where(Reservation.state == "RESERVED")))
        for seed in listings():
            row = await s.get(Listing, seed.id)
            if row is None:
                continue
            if seed.id in held:
                print(f"{seed.id:12} {row.stock} (skipped: a unit is RESERVED by an escrow in flight)")
            elif row.stock < seed.stock:
                print(f"{seed.id:12} {row.stock} -> {seed.stock}")
                row.stock = seed.stock
            else:
                print(f"{seed.id:12} {row.stock} (ok)")
        await s.commit()
    await db.dispose()


asyncio.run(main())
PY
