from typing import Literal

from pydantic_settings import BaseSettings

Style = Literal["aggressive", "haggler", "firm"]


class Settings(BaseSettings):
    shop_id: str
    shop_name: str
    style: Style  # pricing behaviour
    persona: str  # how the agent talks (ConfigMap in k8s)
    catalog_app_id: str = "catalog-service"
    llm_component: str = "llm"  # Dapr Conversation component used by the Dapr Agents agent
    llm_enabled: bool = True
    llm_timeout_seconds: int = 8
    malicious: bool = False  # demo only: sends a prompt injection to test the guardrail
