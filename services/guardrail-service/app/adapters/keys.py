"""wallet-service's mandate public key, fetched through Dapr and cached."""

from agentbazaar_common.dapr import DaprInvoker
from agentbazaar_common.mandate import MandatePublicKey
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.domain.signature import load_public_key


class WalletKeys:
    def __init__(self, dapr: DaprInvoker, wallet_app_id: str) -> None:
        self.dapr, self.wallet = dapr, wallet_app_id
        self._key: Ed25519PublicKey | None = None

    async def get(self, refresh: bool = False) -> Ed25519PublicKey:
        """Raises DaprInvokeError when the wallet can't be reached (the caller fails closed)."""
        if self._key is None or refresh:
            body = await self.dapr.invoke(self.wallet, "mandates/public-key")
            self._key = load_public_key(MandatePublicKey.model_validate(body).public_key_pem)
        return self._key
