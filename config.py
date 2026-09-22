from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    database_url: Optional[str] = "sqlite:///./data/relevamiento.db"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()