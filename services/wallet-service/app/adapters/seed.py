"""Demo data: two buyers funded from the system mint account. Runs once."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.orm import Account, User
from app.adapters.repo import WalletRepo
from app.domain.ledger import user_account
from app.domain.passwords import hash_password

MINT = "system:mint"
DEMO_USERS = [
    ("u42", "Demo Buyer", "buyer@agentbazaar.local", Decimal("5000")),
    ("u7", "Second Buyer", "buyer2@agentbazaar.local", Decimal("2000")),
]


async def seed(session: AsyncSession, password: str) -> None:
    if (await session.scalars(select(User).limit(1))).first() is not None:
        return
    session.add(Account(id=MINT, kind="system"))
    for user_id, name, email, _ in DEMO_USERS:
        session.add(User(id=user_id, name=name, email=email, password_hash=hash_password(password)))
        session.add(Account(id=user_account(user_id), kind="user"))
    await session.commit()
    repo = WalletRepo(session)
    for user_id, _, _, amount in DEMO_USERS:
        await repo.post_transfer(f"seed:{user_id}", MINT, user_account(user_id), amount, "welcome")
