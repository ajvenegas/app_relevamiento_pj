from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "local"  # Valores: "local", "staging", "production"
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    database_url: Optional[str] = "sqlite:///./data/relevamiento.db"
    cookie_secure: Optional[bool] = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in ("production", "prod")

    @property
    def is_staging(self) -> bool:
        return self.app_env.lower() in ("staging", "stage")

    @property
    def is_local(self) -> bool:
        return not (self.is_production or self.is_staging)

    @property
    def use_secure_cookie(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        # En staging y production obligamos cookie segura (HTTPS); en local permite HTTP/HTTPS
        return not self.is_local

settings = Settings()
