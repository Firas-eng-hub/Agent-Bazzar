"""wallet, catalog, guardrail, the smtp binding and the read model, via Dapr.

A 404/409/422 answer is a business refusal (Refused): the saga compensates instead of
retrying. Anything else raises DaprInvokeError and the workflow retries the activity.
"""

from decimal import Decimal
from typing import Any

from agentbazaar_common.dapr import DaprInvokeError, DaprInvoker
from agentbazaar_common.escrow import (
    EscrowView,
    FundsOut,
    FundsState,
    MandateCheck,
    StartEscrow,
)
from agentbazaar_common.guardrail import Verdict
from agentbazaar_common.wallet import UserOut

from app.config import Settings

REFUSALS = {404, 409, 422}


class Refused(Exception):
    pass


def view_key(escrow_id: str) -> str:
    return f"escrow-view-{escrow_id}"


class EscrowBackends:
    def __init__(self, dapr: DaprInvoker, cfg: Settings) -> None:
        self.dapr, self.cfg = dapr, cfg

    async def _post(self, app_id: str, method: str, body: Any = None) -> Any:
        try:
            return await self.dapr.invoke(app_id, method, http_method="POST", json=body)
        except DaprInvokeError as e:
            if e.status_code in REFUSALS:
                raise Refused(f"{app_id} refused {method} ({e.status_code})") from e
            raise

    async def verify(self, req: StartEscrow) -> Verdict:
        check = MandateCheck(
            signed=req.signed,
            buyer_id=req.buyer_id,
            category=req.signed.mandate.category,
            amount=req.deal.price.amount,
        )
        body = await self._post(
            self.cfg.guardrail_app_id, "mandates/verify", check.model_dump(mode="json")
        )
        return Verdict.model_validate(body)

    async def lock(self, escrow_id: str, user_id: str, amount: Decimal) -> None:
        body = {"escrowId": escrow_id, "userId": user_id, "amount": str(amount)}
        await self._post(self.cfg.wallet_app_id, "escrow/lock", body)

    async def settle(self, view: EscrowView, release: bool) -> FundsState:
        body = {"escrowId": view.escrow_id, "userId": view.buyer_id, "shopId": view.shop_id}
        method = f"escrow/{'release' if release else 'refund'}"
        return FundsOut.model_validate(await self._post(self.cfg.wallet_app_id, method, body)).state

    async def reservation(self, escrow_id: str, step: str, listing_id: str | None = None) -> None:
        catalog = self.cfg.catalog_app_id
        if step == "reserve":
            body = {"escrowId": escrow_id, "listingId": listing_id}
            await self._post(catalog, "internal/reservations", body)
        else:
            await self._post(catalog, f"internal/reservations/{escrow_id}/{step}")

    async def email(self, user_id: str, subject: str, html: str) -> None:
        user = UserOut.model_validate(
            await self.dapr.invoke(self.cfg.wallet_app_id, f"users/{user_id}")
        )
        meta = {"emailTo": user.email, "subject": subject}
        await self.dapr.invoke_binding(self.cfg.smtp_binding, "create", html, meta)

    async def save_view(self, view: EscrowView) -> None:
        await self.dapr.save_state(
            self.cfg.statestore_name, view_key(view.escrow_id), view.model_dump(mode="json")
        )

    async def view(self, escrow_id: str) -> EscrowView | None:
        body = await self.dapr.get_state(self.cfg.statestore_name, view_key(escrow_id))
        return EscrowView.model_validate(body) if body else None

    async def publish(self, topic: str, data: dict[str, Any]) -> None:
        await self.dapr.publish(self.cfg.pubsub_name, topic, data)
