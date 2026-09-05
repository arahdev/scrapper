from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "instagram-worker"
    app_env: str = "development"
    worker_name: str = "instagram-worker"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/analytics"
    storage_state_path: str = "storage/instagram/storage_state.json"
    playwright_timeout_ms: int = 30000
    preview_row_limit: int = 100
    worker_port: int = 8010

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="",
        extra="ignore",
    )

    @property
    def storage_path(self) -> Path:
        return Path(self.storage_state_path)

    @property
    def playwright_launch_args(self) -> list[str]:
        return [
            "--no-sandbox",
            "--disable-dev-shm-usage",
        ]


settings = Settings()
