from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    seed_user_password: str  # password of the seeded demo users (dev/demo only)
