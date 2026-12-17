"""Full actor state of one session. Only SessionView ever leaves the service."""

from agentbazaar_common.mandate import SignedMandate
from agentbazaar_common.session import TERMINAL, OpenSession, Party, SessionStatus, SessionView


class SessionState(SessionView):
    mandate: SignedMandate  # claims + JWS; the guardrail verifies the signature
    buyer_app_id: str
    seller_app_id: str
    turn_started_at: float
    # traceparent of the open call: turns run from reminders, which carry no trace (step 11.4)
    trace: str | None = None

    @classmethod
    def opened(cls, req: OpenSession, now: float, trace: str | None = None) -> "SessionState":
        return cls(
            **req.model_dump(exclude={"mandate"}),
            mandate=req.mandate,
            status=SessionStatus.BUYER_TURN,
            round=1,
            turn_started_at=now,
            trace=trace,
        )

    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL

    @property
    def turn(self) -> Party | None:
        if self.status is SessionStatus.BUYER_TURN:
            return Party.BUYER
        if self.status is SessionStatus.SELLER_TURN:
            return Party.SELLER
        return None

    def view(self) -> SessionView:
        return SessionView.model_validate(self.model_dump(include=set(SessionView.model_fields)))

    def app_id(self, party: Party) -> str:
        return self.buyer_app_id if party is Party.BUYER else self.seller_app_id

    def sender(self, party: Party) -> str:
        return f"buyer:{self.buyer_id}" if party is Party.BUYER else f"seller:{self.shop_id}"
