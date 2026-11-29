from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_id: str = "buyer-agent"  # our own Dapr app-id, where negotiation-service sends turns
    catalog_app_id: str = "catalog-service"
    negotiation_app_id: str = "negotiation-service"
    llm_component: str = "llm"  # Dapr Conversation component used by the Dapr Agents agent
    llm_enabled: bool = True
    llm_timeout_seconds: int = 8
