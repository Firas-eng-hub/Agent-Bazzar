from agentbazaar_common.escrow import ReservationOut, ReservationState
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.orm import Listing, Reservation
from app.domain.stock import Step, StockConflict, transition


class UnknownListing(Exception):
    pass


class ReservationsRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def apply(
        self, escrow_id: str, step: Step, listing_id: str | None = None
    ) -> ReservationOut:
        res = await self.session.get(Reservation, escrow_id, with_for_update=True)
        current = ReservationState(res.state) if res else ReservationState.NONE
        target_id = res.listing_id if res else listing_id
        if target_id is None:  # release/confirm of an unknown escrow
            t = transition(current, step, 0)
            return ReservationOut(escrow_id=escrow_id, state=t.state)
        # Lock the listing row so two escrows can't take the last unit (Postgres).
        listing = await self.session.scalar(
            select(Listing).where(Listing.id == target_id).with_for_update()
        )
        if listing is None:
            raise UnknownListing(target_id)
        if res is not None and listing_id is not None and listing_id != res.listing_id:
            raise StockConflict("escrow already holds another listing")
        t = transition(current, step, listing.stock)
        listing.stock += t.stock_delta
        if res is None:
            res = Reservation(escrow_id=escrow_id, listing_id=listing.id, state=t.state.value)
            self.session.add(res)
        else:
            res.state = t.state.value
        await self.session.commit()
        return ReservationOut(escrow_id=escrow_id, listing_id=listing.id, state=t.state)
