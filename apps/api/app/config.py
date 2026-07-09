from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "analytics-api"
    app_env: str = "development"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/analytics"
    auth_jwt_secret: str = "change-me-in-production"
    auth_access_token_ttl_minutes: int = 60
    auth_refresh_token_ttl_days: int = 30
    worker_request_timeout_seconds: int = 900

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="",
        extra="ignore",
    )


settings = Settings()
