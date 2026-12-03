"""Escrow money moves on top of the ledger. Only escrow-service may call these (TR-3)."""

from decimal import Decimal
from typing import Literal

from agentbazaar_common.base import Money
from agentbazaar_common.escrow import FundsOut, FundsState
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.orm import Account, LedgerEntry
from app.adapters.repo import WalletRepo
from app.domain import ledger


class FundsConflict(Exception):
    pass


class FundsRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.ledger = WalletRepo(session)

    async def _ensure_account(self, account_id: str, kind: str) -> None:
        if await self.session.get(Account, account_id) is None:
            self.session.add(Account(id=account_id, kind=kind))
            await self.session.flush()

    async def _locked_amount(self, escrow_id: str) -> Decimal:
        amount = await self.session.scalar(
            select(LedgerEntry.amount).where(
                LedgerEntry.tx_id == ledger.escrow_tx(escrow_id, "lock"),
                LedgerEntry.account_id == ledger.escrow_account(escrow_id),
            )
        )
        return Decimal(str(amount or 0)).quantize(ledger.MILLIME)

    async def state(self, escrow_id: str) -> FundsOut:
        tx_ids = await self.session.scalars(
            select(LedgerEntry.tx_id).where(
                LedgerEntry.account_id == ledger.escrow_account(escrow_id)
            )
        )
        return FundsOut(
            escrow_id=escrow_id,
            state=ledger.funds_state(escrow_id, tx_ids),
            amount=Money(amount=await self._locked_amount(escrow_id)),
        )

    async def lock(self, escrow_id: str, user_id: str, amount: Decimal) -> FundsOut:
        """Idempotent: a repeated lock returns the current state and moves nothing."""
        current = await self.state(escrow_id)
        if current.state is not FundsState.NONE:
            return current
        await self._ensure_account(ledger.escrow_account(escrow_id), "escrow")
        await self.ledger.post_transfer(
            ledger.escrow_tx(escrow_id, "lock"),
            ledger.user_account(user_id),
            ledger.escrow_account(escrow_id),
            amount,
            f"escrow {escrow_id}: funds locked",
        )
        return await self.state(escrow_id)

    async def settle(self, escrow_id: str, user_id: str, shop_id: str, release: bool) -> FundsOut:
        """release: escrow -> shop. refund: escrow -> buyer. They exclude each other."""
        account = ledger.escrow_account(escrow_id)
        # Serialize settlements of the same escrow (Postgres row lock).
        await self.session.scalar(select(Account).where(Account.id == account).with_for_update())
        current = await self.state(escrow_id)
        action = ledger.settle_action(current.state, "release" if release else "refund")
        if action == "conflict":
            raise FundsConflict(f"escrow {escrow_id} is {current.state}")
        if action == "noop":
            return current
        if release:
            target = ledger.shop_account(shop_id)
            await self._ensure_account(target, "shop")
        else:
            target = ledger.user_account(user_id)
        step: Literal["release", "refund"] = "release" if release else "refund"
        await self.ledger.post_transfer(
            ledger.escrow_tx(escrow_id, step),
            account,
            target,
            current.amount.amount,
            f"escrow {escrow_id}: {'paid to ' + shop_id if release else 'refunded'}",
        )
        return await self.state(escrow_id)
