from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_id: str = "buyer-agent"  # our own Dapr app-id, where negotiation-service sends turns
    catalog_app_id: str = "catalog-service"
    negotiation_app_id: str = "negotiation-service"
    escrow_app_id: str = "escrow-service"
    pubsub_name: str = "pubsub"
    statestore_name: str = "statestore"  # intent read model
    llm_component: str = "llm"  # Dapr Conversation component used by the Dapr Agents agent
    llm_enabled: bool = True
    llm_timeout_seconds: int = 8
    negotiation_deadline_minutes: int = 10  # the intent gives up waiting after this
