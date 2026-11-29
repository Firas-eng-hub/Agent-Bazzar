from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    injection_detector: bool = True  # demo toggle; moves to the guardrail-config component later
    pubsub_name: str = "pubsub"
