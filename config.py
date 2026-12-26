import os
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

_ALLOWED_SQLITE_JOURNAL_MODES = {"DELETE", "TRUNCATE", "PERSIST", "MEMORY", "WAL", "OFF"}


class Settings(BaseSettings):
    app_env: str = "local"  # Valores: "local", "staging", "production"
    port: int = 8080
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    database_url: Optional[str] = None
    db_path: Optional[str] = None
    sqlite_journal_mode: Optional[str] = None
    sqlite_busy_timeout_ms: int = 30000
    cookie_secure: Optional[bool] = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def is_cloud_run(self) -> bool:
        # Cloud Run inyecta automáticamente K_SERVICE en todos los servicios
        return bool(os.environ.get("K_SERVICE"))

    @property
    def effective_database_url(self) -> str:
        # Permite configurar la ruta de SQLite de forma simple con DB_PATH (ideal para volúmenes montados en Cloud Run)
        # o mediante DATABASE_URL completa (SQLite, PostgreSQL, etc.).
        if self.db_path and self.db_path.strip():
            raw_path = self.db_path.strip()
            if raw_path.startswith("sqlite:"):
                return raw_path
            abs_path = os.path.abspath(raw_path)
            return f"sqlite:///{abs_path}"
        if self.database_url and self.database_url.strip():
            return self.database_url.strip()
        return "sqlite:///./data/relevamiento.db"

    @property
    def effective_sqlite_journal_mode(self) -> str:
        if self.sqlite_journal_mode and self.sqlite_journal_mode.strip():
            mode = self.sqlite_journal_mode.strip().upper()
            if mode not in _ALLOWED_SQLITE_JOURNAL_MODES:
                raise ValueError(
                    f"SQLITE_JOURNAL_MODE inválido: {mode!r}. "
                    f"Valores permitidos: {sorted(_ALLOWED_SQLITE_JOURNAL_MODES)}"
                )
            return mode
        # En Cloud Run con volumen montado de Cloud Storage (GCS FUSE), WAL falla porque
        # requiere mmap/bloqueos POSIX (-shm). DELETE es el modo compatible y seguro.
        return "DELETE" if self.is_cloud_run else "WAL"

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
