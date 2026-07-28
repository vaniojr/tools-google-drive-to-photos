from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application configuration, loaded once from environment variables.

    Only settings actually consumed by the current roadmap phase are declared
    here. Later phases add their own fields instead of reading os.environ
    directly (10-coding-standards.md SS31).
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "Google Drive to Photos Migrator"

    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"

    database_url: str = "sqlite:////data/app.db"

    temp_dir: str = "/var/app/temp"
    export_dir: str = "/var/app/exports"
    log_dir: str = "/var/app/logs"

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "text"] = "json"

    worker_heartbeat_seconds: int = 15
    worker_health_timeout_seconds: int = 60
    job_poll_interval_seconds: int = 2
    job_lease_seconds: int = 120
    max_retries: int = 5
    upload_concurrency: int = 2
    photos_rate_limit_cooldown_seconds: float = 300.0

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"
    google_drive_scope_mode: Literal["drive_file", "full_drive"] = "full_drive"

    google_retry_base_seconds: float = 1.0
    google_retry_max_seconds: float = 120.0
    google_max_retries: int = 5
    google_connect_timeout_seconds: float = 15.0
    google_read_timeout_seconds: float = 120.0
    google_upload_timeout_seconds: float = 900.0

    photos_resumable_upload_threshold_mb: int = 50
    photos_media_create_batch_size: int = 1

    max_temp_storage_gb: int = 20
    export_ttl_hours: int = 24

    token_encryption_key: str = ""
    session_ttl_hours: int = 720


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide Settings singleton."""
    return Settings()
