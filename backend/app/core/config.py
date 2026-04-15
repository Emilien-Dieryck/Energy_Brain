from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str
    database_url: str
    redis_url: str
    secret_key: str = Field(..., min_length=32)
    algorithm: str
    access_token_expire_minutes: int
    refresh_token_expire_days: int
    login_max_attempts: int
    login_lockout_minutes: int
    shelly_timeout_seconds: int
    shelly_retry_attempts: int
    shelly_circuit_failure_threshold: int
    shelly_circuit_recovery_seconds: int

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()