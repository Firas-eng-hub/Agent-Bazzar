from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    wallet_app_id: str = "wallet-service"
    catalog_app_id: str = "catalog-service"
    guardrail_app_id: str = "guardrail-service"
    pubsub_name: str = "pubsub"
    statestore_name: str = "statestore"  # escrow read model
    smtp_binding: str = "smtp"  # output binding -> Mailpit in dev
    ship_seconds: int = 3  # simulated shipping time (a durable workflow timer)
    ship_failure_rate: float = 0.0  # demo/chaos: share of shipments that fail -> refund
