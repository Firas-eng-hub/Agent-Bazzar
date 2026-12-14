"""Demo reset: top the demo buyers back up to their welcome balance.

The ledger is append-only (BR-19): nothing is deleted. The missing amount is a new transfer
from system:mint, so the history of every past purchase stays readable and balanced.

    kubectl -n agentbazaar exec deploy/wallet-service -c app -- python -m app.adapters.topup
    (wrapped by scripts/wallet-reset.sh)
"""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import Database
from app.adapters.repo import WalletRepo
from app.adapters.seed import DEMO_USERS, MINT
from app.config import Settings
from app.domain.ledger import user_account


async def top_up(session: AsyncSession, run_id: str) -> list[tuple[str, Decimal, Decimal]]:
    """Returns (user, balance before, amount added). Idempotent per run_id."""
    repo = WalletRepo(session)
    report = []
    for user_id, _, _, target in DEMO_USERS:
        before = await repo.balance(user_account(user_id))
        missing = target - before
        if missing > 0:
            await repo.post_transfer(
                f"topup:{user_id}:{run_id}",
                MINT,
                user_account(user_id),
                missing,
                f"demo top-up to {target} TND",
            )
        report.append((user_id, before, max(missing, Decimal(0))))
    return report


async def main() -> None:
    db = Database(Settings().database_url)  # same env as the service (DATABASE_URL)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    async with db.sessions() as session:
        for user_id, before, added in await top_up(session, run_id):
            print(f"{user_id}: {before} TND + {added} -> {before + added} TND")
    await db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
