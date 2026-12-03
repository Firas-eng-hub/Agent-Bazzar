from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    seed_user_password: str  # password of the seeded demo users (dev/demo only)
    mandate_signing_key: str | None = None  # base64 Ed25519 seed; a secret (k8s) in M4
    pubsub_name: str = "pubsub"
    # Who may move escrow money (TR-3). Dapr sets dapr-caller-app-id on invoked requests;
    # in k8s the Dapr ACL enforces the same rule with mTLS identities.
    escrow_caller_app_ids: list[str] = ["escrow-service"]
    enforce_caller: bool = True
