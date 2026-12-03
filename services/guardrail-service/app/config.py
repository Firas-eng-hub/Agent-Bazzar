from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    injection_detector: bool = True  # demo toggle; moves to the guardrail-config component later
    pubsub_name: str = "pubsub"
    wallet_app_id: str = "wallet-service"  # publishes the mandate public key
