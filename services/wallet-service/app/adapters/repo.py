from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.orm import Account, LedgerEntry, User
from app.domain import ledger


class WalletRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def user_by_email(self, email: str) -> User | None:
        result = await self.session.scalars(select(User).where(User.email == email))
        return result.first()

    async def user(self, user_id: str) -> User | None:
        return await self.session.get(User, user_id)

    async def balance(self, account_id: str) -> Decimal:
        total = await self.session.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(
                LedgerEntry.account_id == account_id
            )
        )
        return Decimal(str(total)).quantize(ledger.MILLIME)

    async def entries(self, account_id: str, limit: int = 50) -> list[LedgerEntry]:
        result = await self.session.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.account_id == account_id)
            .order_by(LedgerEntry.id.desc())
            .limit(limit)
        )
        return list(result)

    async def tx_exists(self, tx_id: str) -> bool:
        found = await self.session.scalar(
            select(LedgerEntry.id).where(LedgerEntry.tx_id == tx_id).limit(1)
        )
        return found is not None

    async def post_transfer(
        self, tx_id: str, source: str, target: str, amount: Decimal, memo: str
    ) -> bool:
        """Idempotent by tx_id: posting the same tx twice is a no-op (returns False)."""
        if await self.tx_exists(tx_id):
            return False
        postings = ledger.transfer(source, target, amount)
        ledger.check_balanced(postings)
        # Lock the source account row so concurrent debits serialize (Postgres).
        await self.session.scalar(select(Account).where(Account.id == source).with_for_update())
        ledger.check_can_debit(source, await self.balance(source), amount)
        self.session.add_all(
            LedgerEntry(tx_id=tx_id, account_id=p.account_id, amount=p.amount, memo=memo)
            for p in postings
        )
        await self.session.commit()
        return True
