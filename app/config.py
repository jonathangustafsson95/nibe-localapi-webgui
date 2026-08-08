from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # NIBE local REST API
    nibe_base_url: str = "https://192.168.1.100:8443"
    nibe_username: str
    nibe_password: str
    nibe_device_id: str
    nibe_verify_tls: bool = False
    nibe_request_timeout_seconds: float = 10.0

    # Polling / alerting behaviour — deliberately gentle on the device
    poll_interval_seconds: int = 1800
    failure_threshold: int = 2

    # Outgoing email (SMTP)
    smtp_host: str
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_starttls: bool = True
    mail_from: str
    mail_to: str

    # Web GUI basic auth
    webui_username: str = "admin"
    webui_password: str

    # Monitoring-only by default — set to false to allow mode changes from the dashboard
    read_only_mode: bool = True

    db_path: str = "data/nibe.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
