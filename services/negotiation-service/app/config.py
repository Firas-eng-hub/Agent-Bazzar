from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    guardrail_app_id: str = "guardrail-service"
    pubsub_name: str = "pubsub"
    statestore_name: str = "statestore"  # also holds the session read model
    turn_timeout_seconds: float = 30.0  # BR-8: a party that stays silent this long loses
    offer_validity_seconds: float = 30.0  # strategic mode: how long a firm offer stands (ADR 0009)
    retry_period_seconds: float = 3.0  # reminder period while an agent is unreachable
