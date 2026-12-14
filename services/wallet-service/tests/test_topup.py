import asyncio
from decimal import Decimal
from pathlib import Path

from app.adapters.db import Database
from app.adapters.orm import Account, LedgerEntry
from app.adapters.repo import WalletRepo
from app.adapters.seed import seed
from app.adapters.topup import top_up
from sqlalchemy import func, select


def test_top_up_restores_welcome_balance_without_deleting(tmp_path: Path) -> None:
    asyncio.run(_scenario(tmp_path))


async def _scenario(tmp_path: Path) -> None:
    db = Database(f"sqlite+aiosqlite:///{tmp_path}/w.db")
    await db.create_schema()
    async with db.sessions() as s:
        await seed(s, "pw")
        s.add(Account(id="shop:techzone", kind="shop"))
        await s.commit()
        repo = WalletRepo(s)
        await repo.post_transfer(
            "buy-1", "user:u42", "shop:techzone", Decimal("3842"), "a purchase"
        )
        rows_before = await s.scalar(select(func.count(LedgerEntry.id)))

        report = await top_up(s, "run-1")
        assert report == [
            ("u42", Decimal("1158.000"), Decimal("3842.000")),
            ("u7", Decimal("2000.000"), Decimal(0)),
        ]
        assert await repo.balance("user:u42") == Decimal("5000.000")
        assert await repo.balance("shop:techzone") == Decimal("3842.000")  # the sale stays
        assert await s.scalar(select(func.count(LedgerEntry.id))) == rows_before + 2  # appended
        assert await s.scalar(select(func.sum(LedgerEntry.amount))) == 0  # still balanced

        await top_up(s, "run-1")  # same run id: no-op
        await top_up(s, "run-2")  # already full: no-op
        assert await s.scalar(select(func.count(LedgerEntry.id))) == rows_before + 2
    await db.dispose()
