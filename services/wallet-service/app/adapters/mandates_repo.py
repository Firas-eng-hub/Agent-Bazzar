from agentbazaar_common.mandate import Mandate, MandateOut, MandateStatus
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.orm import MandateRow


def to_out(row: MandateRow) -> MandateOut:
    return MandateOut(
        mandate=Mandate.model_validate(row.claims), status=MandateStatus(row.status), jws=row.jws
    )


class MandatesRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add_draft(self, claims: Mandate) -> MandateRow:
        row = MandateRow(
            intent_id=claims.intent_id,
            user_id=claims.sub,
            claims=claims.model_dump(mode="json"),
            status=MandateStatus.DRAFT.value,
        )
        self.session.add(row)
        await self.session.commit()
        return row

    async def get(self, intent_id: str, user_id: str) -> MandateRow | None:
        """Another user's mandate looks the same as a missing one."""
        row = await self.session.get(MandateRow, intent_id)
        return row if row is not None and row.user_id == user_id else None

    async def approve(self, row: MandateRow, jws: str) -> MandateRow:
        row.status, row.jws = MandateStatus.APPROVED.value, jws
        await self.session.commit()
        return row
