from __future__ import annotations

from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "analytics-api"
    app_env: str = "development"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/analytics"
    redis_url: str = "redis://localhost:6379/0"
    redis_key_prefix: str = "scraping_data:"
    auth_jwt_secret: str = ""
    auth_access_token_ttl_minutes: int = 60
    auth_refresh_token_ttl_days: int = 30
    auth_refresh_cookie_name: str = "analytics_refresh_token"
    auth_refresh_cookie_secure: bool = True
    auth_refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_login_max_failures: int = 5
    auth_login_window_minutes: int = 15
    auth_login_lockout_minutes: int = 15
    api_cors_allowed_origins: str = ""
    worker_request_timeout_seconds: int = 1500
    instagram_worker_url: str = "http://localhost:8010"
    instagram_worker_urls: str = ""
    media_use_minio: bool = True
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "scraping-data"
    minio_secure: bool = False
    media_download_timeout_seconds: float = 15.0
    media_download_max_retries: int = 2
    media_image_max_dimension: int = 1600
    media_image_quality: int = 85
    pipeline_auto_interval_hours: int = 6
    pipeline_scheduler_poll_seconds: int = 60
    llm_provider: str = "sumopod"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_request_timeout_seconds: float = 60.0
    llm_max_retries: int = 2
    llm_default_max_tokens: int = 512
    llm_default_temperature: float = 0.7
    content_enrichment_max_items_per_batch: int = 20
    content_enrichment_max_input_tokens: int = 12000
    content_enrichment_max_text_tokens_per_item: int = 600
    content_enrichment_output_base_tokens: int = 1000
    content_enrichment_output_tokens_per_item: int = 300
    content_enrichment_max_output_tokens: int = 5000
    content_enrichment_token_safety_margin: int = 1000
    content_enrichment_max_retries: int = 2

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="",
        extra="ignore",
    )

    @property
    def cors_allowed_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.api_cors_allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @property
    def celery_result_backend(self) -> str:
        return self.redis_url

    @property
    def celery_queue_name(self) -> str:
        queue_prefix = self.redis_key_prefix.rstrip(":").replace(":", ".")
        return f"{queue_prefix}.pipeline"

    @property
    def instagram_worker_url_list(self) -> list[str]:
        urls = [
            item.strip()
            for item in self.instagram_worker_urls.split(",")
            if item.strip()
        ]
        return urls or [self.instagram_worker_url]

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        invalid_secrets = {
            "",
            "change-me-in-production",
            "replace-with-a-long-random-secret",
            "set-me",
        }
        if self.auth_jwt_secret.strip() in invalid_secrets:
            raise ValueError(
                "AUTH_JWT_SECRET wajib di-set ke secret acak yang kuat sebelum API dijalankan."
            )

        origins = self.cors_allowed_origins
        if not origins:
            raise ValueError(
                "API_CORS_ALLOWED_ORIGINS wajib di-set ke origin frontend yang diizinkan."
            )
        if "*" in origins:
            raise ValueError("API_CORS_ALLOWED_ORIGINS tidak boleh memakai wildcard '*'.")

        if self.auth_refresh_cookie_samesite == "none" and not self.auth_refresh_cookie_secure:
            raise ValueError("AUTH_REFRESH_COOKIE_SECURE wajib true saat SameSite=None dipakai.")

        if self.auth_login_max_failures < 1:
            raise ValueError("AUTH_LOGIN_MAX_FAILURES minimal 1.")
        if self.auth_login_window_minutes < 1:
            raise ValueError("AUTH_LOGIN_WINDOW_MINUTES minimal 1.")
        if self.auth_login_lockout_minutes < 1:
            raise ValueError("AUTH_LOGIN_LOCKOUT_MINUTES minimal 1.")
        if self.pipeline_auto_interval_hours < 1:
            raise ValueError("PIPELINE_AUTO_INTERVAL_HOURS minimal 1.")
        if self.pipeline_scheduler_poll_seconds < 1:
            raise ValueError("PIPELINE_SCHEDULER_POLL_SECONDS minimal 1.")
        if not self.redis_key_prefix.strip():
            raise ValueError("REDIS_KEY_PREFIX wajib diisi.")
        if self.llm_request_timeout_seconds <= 0:
            raise ValueError("LLM_REQUEST_TIMEOUT_SECONDS harus lebih besar dari 0.")
        if self.llm_max_retries < 0:
            raise ValueError("LLM_MAX_RETRIES minimal 0.")
        if self.llm_default_max_tokens < 1:
            raise ValueError("LLM_DEFAULT_MAX_TOKENS minimal 1.")
        if not 0 <= self.llm_default_temperature <= 2:
            raise ValueError("LLM_DEFAULT_TEMPERATURE harus berada di rentang 0 sampai 2.")
        if self.content_enrichment_max_items_per_batch < 1:
            raise ValueError("CONTENT_ENRICHMENT_MAX_ITEMS_PER_BATCH minimal 1.")
        if self.content_enrichment_max_input_tokens < 1:
            raise ValueError("CONTENT_ENRICHMENT_MAX_INPUT_TOKENS minimal 1.")
        if self.content_enrichment_max_text_tokens_per_item < 1:
            raise ValueError("CONTENT_ENRICHMENT_MAX_TEXT_TOKENS_PER_ITEM minimal 1.")
        if self.content_enrichment_output_base_tokens < 1:
            raise ValueError("CONTENT_ENRICHMENT_OUTPUT_BASE_TOKENS minimal 1.")
        if self.content_enrichment_output_tokens_per_item < 1:
            raise ValueError("CONTENT_ENRICHMENT_OUTPUT_TOKENS_PER_ITEM minimal 1.")
        if self.content_enrichment_max_output_tokens < 1:
            raise ValueError("CONTENT_ENRICHMENT_MAX_OUTPUT_TOKENS minimal 1.")
        if self.content_enrichment_token_safety_margin < 0:
            raise ValueError("CONTENT_ENRICHMENT_TOKEN_SAFETY_MARGIN minimal 0.")
        if self.content_enrichment_max_retries < 0:
            raise ValueError("CONTENT_ENRICHMENT_MAX_RETRIES minimal 0.")
        if self.media_use_minio:
            if not self.minio_endpoint.strip():
                raise ValueError("MINIO_ENDPOINT wajib diisi saat MEDIA_USE_MINIO=true.")
            if not self.minio_access_key.strip():
                raise ValueError("MINIO_ACCESS_KEY wajib diisi saat MEDIA_USE_MINIO=true.")
            if not self.minio_secret_key.strip():
                raise ValueError("MINIO_SECRET_KEY wajib diisi saat MEDIA_USE_MINIO=true.")
            if not self.minio_bucket.strip():
                raise ValueError("MINIO_BUCKET wajib diisi saat MEDIA_USE_MINIO=true.")
        if self.media_download_timeout_seconds <= 0:
            raise ValueError("MEDIA_DOWNLOAD_TIMEOUT_SECONDS harus lebih besar dari 0.")
        if self.media_download_max_retries < 0:
            raise ValueError("MEDIA_DOWNLOAD_MAX_RETRIES minimal 0.")
        if self.media_image_max_dimension < 1:
            raise ValueError("MEDIA_IMAGE_MAX_DIMENSION minimal 1.")
        if not 1 <= self.media_image_quality <= 95:
            raise ValueError("MEDIA_IMAGE_QUALITY harus berada di rentang 1 sampai 95.")
        return self


settings = Settings()
