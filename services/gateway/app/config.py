from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    jwt_secret: str = Field(min_length=32)
    jwt_ttl_minutes: int = 60
    wallet_app_id: str = "wallet-service"
    catalog_app_id: str = "catalog-service"
    buyer_app_id: str = "buyer-agent"
    negotiation_app_id: str = "negotiation-service"
    escrow_app_id: str = "escrow-service"
    pubsub_name: str = "pubsub"
    mandate_ttl_hours: int = 24
