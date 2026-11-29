from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    jwt_secret: str = Field(min_length=32)
    jwt_ttl_minutes: int = 60
    wallet_app_id: str = "wallet-service"
    catalog_app_id: str = "catalog-service"
