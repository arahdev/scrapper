from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "analytics-api"
    app_env: str = "development"
    instagram_worker_url: str = "http://localhost:8010"
    twitter_worker_url: str = "http://localhost:8020"
    threads_worker_url: str = "http://localhost:8030"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/analytics"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="",
        extra="ignore",
    )


settings = Settings()
