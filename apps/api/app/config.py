from __future__ import annotations

from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.services.pipeline.schedule import parse_fixed_execution_times


class Settings(BaseSettings):
    app_name: str = "analytics-api"
    app_env: str = "development"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/analytics"
    geo_reference_database_url: str = "postgresql://postgres:postgres@localhost:5432/geo_reference"
    redis_url: str = "redis://localhost:6379/0"
    redis_key_prefix: str = "scraping_data:"
    celery_timezone: str = "Asia/Jakarta"
    auth_jwt_secret: str = ""
    auth_access_token_ttl_minutes: int = 60
    auth_access_cookie_name: str = "analytics_access_token"
    auth_access_cookie_secure: bool = True
    auth_access_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_refresh_token_ttl_days: int = 30
    auth_refresh_cookie_name: str = "analytics_refresh_token"
    auth_refresh_cookie_secure: bool = True
    auth_refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_login_max_failures: int = 5
    auth_login_window_minutes: int = 15
    auth_login_lockout_minutes: int = 15
    auth_totp_issuer: str = "Analytics Console"
    auth_totp_pending_token_ttl_minutes: int = 10
    auth_totp_valid_window_steps: int = 1
    auth_totp_max_failures: int = 5
    auth_totp_window_minutes: int = 5
    auth_totp_lockout_minutes: int = 10
    totp_encryption_key: str = ""
    auth_totp_secret_encryption_key: str = ""
    api_cors_allowed_origins: str = ""
    google_oauth_client_id: str = ""
    google_tokeninfo_timeout_seconds: float = 5.0
    worker_request_timeout_seconds: int = 1500
    content_crawl_job_stale_after_hours: int = 6
    content_mature_hours: int = 2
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
    media_proxy_max_bytes: int = 10 * 1024 * 1024
    media_image_max_dimension: int = 1600
    media_image_quality: int = 85
    schedule_mode: Literal["interval", "fixed_time"] = "interval"
    schedule_fixed_times: str = ""
    pipeline_auto_interval_hours: int = 6
    pipeline_scheduler_poll_seconds: int = 60
    pipeline_max_comment_crawl_target: int = 1000
    pipeline_issue_detection_enabled: bool = True
    pipeline_issue_detection_batch_size: int = 100
    pipeline_issue_detection_force_reprocess: bool = False
    pipeline_issue_detection_backfill_mode: bool = False
    pipeline_comment_enrichment_enabled: bool = True
    llm_provider: str = "sumopod"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_request_timeout_seconds: float = 60.0
    llm_read_timeout_seconds: float = 180.0
    llm_max_retries: int = 2
    llm_default_max_tokens: int = 512
    llm_default_temperature: float = 0.7
    llm_log_payloads: bool = False
    content_enrichment_max_items_per_batch: int = 30
    content_enrichment_max_input_tokens: int = 12000
    content_enrichment_max_text_tokens_per_item: int = 600
    content_enrichment_output_base_tokens: int = 1000
    content_enrichment_output_tokens_per_item: int = 300
    content_enrichment_max_output_tokens: int = 10000
    content_enrichment_token_safety_margin: int = 1000
    content_enrichment_max_retries: int = 2
    content_enrichment_timeout_max_attempts: int = 1
    content_enrichment_llm_model: str = "MiniMax-M2.7-highspeed"
    content_enrichment_log_llm_payloads: bool = False
    content_enrichment_reasoning_enabled: bool = True
    content_enrichment_reasoning_disable_mode: Literal["none", "qwen_enable_thinking"] = "none"
    issue_detection_llm_model: str = "MiniMax-M2.7-highspeed"
    issue_detection_reasoning_enabled: bool = True
    issue_detection_reasoning_disable_mode: Literal["none", "qwen_enable_thinking"] = "none"
    issue_detection_embedding_model: str = "intfloat/multilingual-e5-small"
    issue_detection_embedding_version: str = "issue-embedding-v1"
    issue_detection_embedding_batch_size: int = 8
    issue_detection_faiss_path: str = "storage/faiss"
    issue_detection_assignment_version: str = "issue-assignment-v1"
    issue_detection_prompt_version: str = "issue-generation-v1"
    issue_detection_candidate_window_days: int = 7
    issue_detection_merge_window_days: int = 90
    issue_detection_reopen_window_days: int = 14
    issue_detection_backfill_days: int = 365
    issue_detection_cluster_window_days: int = 7
    issue_detection_cluster_step_days: int = 7
    issue_detection_assignment_threshold: float = 0.82
    issue_detection_existing_issue_threshold: float = 0.88
    issue_detection_new_issue_member_threshold: float = 0.88
    issue_detection_member_borderline_threshold: float = 0.72
    issue_detection_centroid_update_threshold: float = 0.88
    issue_detection_cluster_min_contents: int = 3
    issue_detection_hdbscan_min_samples: int = 2
    issue_detection_membership_probability_threshold: float = 0.45
    issue_detection_cluster_cohesion_threshold: float = 0.78
    issue_detection_cluster_p10_similarity_threshold: float = 0.78
    issue_detection_cluster_dominant_subtopic_ratio_threshold: float = 0.6
    issue_detection_low_confidence_cluster_retry_limit: int = 3
    issue_detection_subcluster_distance_threshold: float = 0.16
    issue_detection_subcluster_min_contents: int = 2
    issue_refinement_similarity_high: float = 0.88
    issue_refinement_similarity_low: float = 0.72
    issue_refinement_member_min_similarity: float = 0.70
    issue_refinement_min_group_size: int = 3
    issue_detection_duplicate_similarity_threshold: float = 0.96
    issue_detection_duplicate_dominance_threshold: float = 0.6
    issue_detection_llm_max_text_tokens_per_caption: int = 220
    issue_generation_max_tokens: int = 512
    issue_detection_representative_max: int = 7
    issue_detection_caption_max_chars: int = 800
    issue_detection_total_caption_max_tokens: int = 1200
    issue_detection_cluster_profile_max_tokens: int = 250
    issue_detection_llm_max_output_tokens: int = 1000
    issue_detection_llm_recovery_max_output_tokens: int = 1800
    issue_detection_max_embeddings_per_run: int = 200
    issue_detection_max_assignments_per_run: int = 500
    issue_detection_max_cluster_contents_per_topic: int = 500
    issue_detection_max_clusters_per_run: int = 40
    issue_detection_max_retries: int = 2
    issue_detection_cooling_down_after_hours: int = 24
    issue_detection_close_after_hours: int = 72
    issue_growth_window_hours: int = 6
    issue_growth_baseline_floor: int = 5
    issue_rapid_min_current_count: int = 30
    issue_rapid_min_absolute_growth: int = 20
    issue_rapid_min_growth_rate: float = 1.0
    issue_rising_min_current_count: int = 15
    issue_rising_min_growth_rate: float = 0.30
    issue_declining_max_growth_rate: float = -0.30
    issue_priority_volume_soft_cap: int = 100
    issue_priority_engagement_soft_cap: int = 10_000
    issue_priority_recency_half_life_hours: float = 24.0
    issue_merge_backfill_lookback_days: int = 14
    issue_merge_backfill_include_recent_closed: bool = False
    issue_merge_backfill_top_k: int = 10
    comment_enrich_max_items_per_cycle: int = 300
    comment_enrich_sentiment_enabled: bool = True
    comment_enrich_emotion_enabled: bool = True
    comment_enrich_embedding_enabled: bool = True
    comment_sentiment_batch_size: int = 16
    comment_emotion_batch_size: int = 16
    comment_embedding_batch_size: int = 16
    comment_enrich_concurrency: int = 1
    comment_enrich_job_stale_after_minutes: int = 120
    comment_enrichment_version: str = "comment-enrichment-v2"
    comment_sentiment_provider: Literal["onnx"] = "onnx"
    comment_sentiment_model: str = "tyqiangz/indobert-lite-large-p2-smsa"
    comment_sentiment_model_revision: str = "f6ce5bf41dddc95b653551dae711fbc1ddf7eee2"
    comment_sentiment_onnx_model_path: str = "/models/comment-sentiment/model-int8.onnx"
    comment_sentiment_tokenizer_name: str = "/models/comment-sentiment"
    comment_sentiment_max_length: int = 128
    comment_emotion_provider: Literal["onnx"] = "onnx"
    comment_emotion_model: str = "celine/emotion-detection_indobenchmark-indobert-lite-base-p1"
    comment_emotion_model_revision: str = "bf6185ac0d280b90af6d6eac20881a554bed55e4"
    comment_emotion_onnx_model_path: str = "/models/comment-emotion/model-int8.onnx"
    comment_emotion_tokenizer_name: str = "/models/comment-emotion"
    comment_emotion_max_length: int = 128
    comment_emotion_neutral_threshold: float = 0.60
    comment_embedding_model: str = "intfloat/multilingual-e5-small"
    comment_embedding_version: str = "comment-embedding-v1"
    portal_audit_enabled: bool = True
    portal_audit_pagination_threshold: int = 50
    portal_audit_window_minutes: int = 10
    portal_audit_resource_enumeration_threshold: int = 50
    portal_audit_expensive_request_threshold: int = 20
    portal_audit_expensive_distinct_resource_threshold: int = 15
    portal_audit_history_threshold_ratio: float = 0.9
    portal_audit_history_request_threshold: int = 10
    portal_audit_max_history_range_days: int = 90
    portal_audit_retention_days: int = 30
    portal_rate_limit_enabled: bool = True
    portal_rate_limit_default_per_minute: int = 120
    portal_rate_limit_comments_per_minute: int = 60
    portal_rate_limit_audience_per_minute: int = 30
    portal_rate_limit_geographic_summary_per_minute: int = 60
    portal_rate_limit_geo_points_per_minute: int = 30
    portal_rate_limit_wordcloud_per_minute: int = 20
    portal_rate_limit_comment_analysis_per_minute: int = 10
    portal_rate_limit_global_ip_per_minute: int = 1000
    portal_max_page_size: int = 100
    portal_max_limit: int = 100
    portal_default_date_range_days: int = 7
    portal_max_date_range_days: int = 90
    portal_max_geographic_points: int = 2000
    portal_max_comments_per_page: int = 100
    portal_max_comment_analysis_items: int = 1000
    portal_max_offset: int = 10000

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

    @property
    def effective_totp_encryption_key(self) -> str:
        return self.totp_encryption_key.strip() or self.auth_totp_secret_encryption_key.strip()

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        invalid_secrets = {
            "",
            "change-me-in-production",
            "replace-with-a-long-random-secret",
            "replace-with-a-separate-long-random-secret",
            "set-this-to-a-stable-random-secret-before-starting",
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
        if self.auth_access_cookie_samesite == "none" and not self.auth_access_cookie_secure:
            raise ValueError("AUTH_ACCESS_COOKIE_SECURE wajib true saat SameSite=None dipakai.")

        if self.auth_login_max_failures < 1:
            raise ValueError("AUTH_LOGIN_MAX_FAILURES minimal 1.")
        if self.auth_login_window_minutes < 1:
            raise ValueError("AUTH_LOGIN_WINDOW_MINUTES minimal 1.")
        if self.auth_login_lockout_minutes < 1:
            raise ValueError("AUTH_LOGIN_LOCKOUT_MINUTES minimal 1.")
        if not self.auth_totp_issuer.strip():
            raise ValueError("AUTH_TOTP_ISSUER wajib diisi.")
        if self.auth_totp_pending_token_ttl_minutes < 1:
            raise ValueError("AUTH_TOTP_PENDING_TOKEN_TTL_MINUTES minimal 1.")
        if not 0 <= self.auth_totp_valid_window_steps <= 2:
            raise ValueError("AUTH_TOTP_VALID_WINDOW_STEPS harus berada di rentang 0 sampai 2.")
        if self.auth_totp_max_failures < 1:
            raise ValueError("AUTH_TOTP_MAX_FAILURES minimal 1.")
        if self.auth_totp_window_minutes < 1:
            raise ValueError("AUTH_TOTP_WINDOW_MINUTES minimal 1.")
        if self.auth_totp_lockout_minutes < 1:
            raise ValueError("AUTH_TOTP_LOCKOUT_MINUTES minimal 1.")
        if self.effective_totp_encryption_key in invalid_secrets:
            raise ValueError(
                "TOTP_ENCRYPTION_KEY wajib di-set ke secret acak yang stabil sebelum API dijalankan."
            )
        if len(self.effective_totp_encryption_key) < 32:
            raise ValueError("TOTP_ENCRYPTION_KEY minimal 32 karakter jika diisi.")
        if self.google_tokeninfo_timeout_seconds <= 0:
            raise ValueError("GOOGLE_TOKENINFO_TIMEOUT_SECONDS harus lebih besar dari 0.")
        try:
            ZoneInfo(self.celery_timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("CELERY_TIMEZONE harus berisi nama timezone IANA yang valid.") from exc
        if self.schedule_mode == "fixed_time":
            if not self.schedule_fixed_times.strip():
                raise ValueError("SCHEDULE_FIXED_TIMES wajib diisi saat SCHEDULE_MODE=fixed_time.")
            parse_fixed_execution_times(self.schedule_fixed_times)
        if self.pipeline_auto_interval_hours < 1:
            raise ValueError("PIPELINE_AUTO_INTERVAL_HOURS minimal 1.")
        if self.pipeline_scheduler_poll_seconds < 1:
            raise ValueError("PIPELINE_SCHEDULER_POLL_SECONDS minimal 1.")
        if self.pipeline_max_comment_crawl_target < 1:
            raise ValueError("PIPELINE_MAX_COMMENT_CRAWL_TARGET minimal 1.")
        if self.pipeline_issue_detection_batch_size < 1:
            raise ValueError("PIPELINE_ISSUE_DETECTION_BATCH_SIZE minimal 1.")
        if self.comment_enrich_max_items_per_cycle < 1:
            raise ValueError("COMMENT_ENRICH_MAX_ITEMS_PER_CYCLE minimal 1.")
        if self.comment_sentiment_batch_size < 1:
            raise ValueError("COMMENT_SENTIMENT_BATCH_SIZE minimal 1.")
        if self.comment_emotion_batch_size < 1:
            raise ValueError("COMMENT_EMOTION_BATCH_SIZE minimal 1.")
        if self.comment_embedding_batch_size < 1:
            raise ValueError("COMMENT_EMBEDDING_BATCH_SIZE minimal 1.")
        if self.comment_enrich_concurrency != 1:
            raise ValueError("COMMENT_ENRICH_CONCURRENCY harus 1 untuk mencegah overlap inference berat.")
        if self.comment_enrich_job_stale_after_minutes < 1:
            raise ValueError("COMMENT_ENRICH_JOB_STALE_AFTER_MINUTES minimal 1.")
        if not self.comment_enrichment_version.strip():
            raise ValueError("COMMENT_ENRICHMENT_VERSION wajib diisi.")
        if not self.comment_sentiment_model.strip():
            raise ValueError("COMMENT_SENTIMENT_MODEL wajib diisi.")
        if not self.comment_sentiment_model_revision.strip():
            raise ValueError("COMMENT_SENTIMENT_MODEL_REVISION wajib diisi.")
        if not self.comment_sentiment_onnx_model_path.strip():
            raise ValueError("COMMENT_SENTIMENT_ONNX_MODEL_PATH wajib diisi.")
        if not self.comment_sentiment_tokenizer_name.strip():
            raise ValueError("COMMENT_SENTIMENT_TOKENIZER_NAME wajib diisi.")
        if self.comment_sentiment_max_length < 1:
            raise ValueError("COMMENT_SENTIMENT_MAX_LENGTH minimal 1.")
        if not self.comment_emotion_model.strip():
            raise ValueError("COMMENT_EMOTION_MODEL wajib diisi.")
        if not self.comment_emotion_model_revision.strip():
            raise ValueError("COMMENT_EMOTION_MODEL_REVISION wajib diisi.")
        if not self.comment_emotion_onnx_model_path.strip():
            raise ValueError("COMMENT_EMOTION_ONNX_MODEL_PATH wajib diisi.")
        if not self.comment_emotion_tokenizer_name.strip():
            raise ValueError("COMMENT_EMOTION_TOKENIZER_NAME wajib diisi.")
        if self.comment_emotion_max_length < 1:
            raise ValueError("COMMENT_EMOTION_MAX_LENGTH minimal 1.")
        if not 0 <= self.comment_emotion_neutral_threshold <= 1:
            raise ValueError("COMMENT_EMOTION_NEUTRAL_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not self.comment_embedding_model.strip():
            raise ValueError("COMMENT_EMBEDDING_MODEL wajib diisi.")
        if not self.comment_embedding_version.strip():
            raise ValueError("COMMENT_EMBEDDING_VERSION wajib diisi.")
        if self.portal_audit_pagination_threshold < 1:
            raise ValueError("PORTAL_AUDIT_PAGINATION_THRESHOLD minimal 1.")
        if self.portal_audit_window_minutes < 1:
            raise ValueError("PORTAL_AUDIT_WINDOW_MINUTES minimal 1.")
        if self.portal_audit_resource_enumeration_threshold < 1:
            raise ValueError("PORTAL_AUDIT_RESOURCE_ENUMERATION_THRESHOLD minimal 1.")
        if self.portal_audit_expensive_request_threshold < 1:
            raise ValueError("PORTAL_AUDIT_EXPENSIVE_REQUEST_THRESHOLD minimal 1.")
        if self.portal_audit_expensive_distinct_resource_threshold < 1:
            raise ValueError("PORTAL_AUDIT_EXPENSIVE_DISTINCT_RESOURCE_THRESHOLD minimal 1.")
        if not 0 < self.portal_audit_history_threshold_ratio <= 1:
            raise ValueError("PORTAL_AUDIT_HISTORY_THRESHOLD_RATIO harus berada di rentang 0 sampai 1.")
        if self.portal_audit_history_request_threshold < 1:
            raise ValueError("PORTAL_AUDIT_HISTORY_REQUEST_THRESHOLD minimal 1.")
        if self.portal_audit_max_history_range_days < 1:
            raise ValueError("PORTAL_AUDIT_MAX_HISTORY_RANGE_DAYS minimal 1.")
        if self.portal_audit_retention_days < 1:
            raise ValueError("PORTAL_AUDIT_RETENTION_DAYS minimal 1.")
        if self.portal_rate_limit_default_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_DEFAULT_PER_MINUTE minimal 1.")
        if self.portal_rate_limit_comments_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_COMMENTS_PER_MINUTE minimal 1.")
        if self.portal_rate_limit_audience_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_AUDIENCE_PER_MINUTE minimal 1.")
        if self.portal_rate_limit_geographic_summary_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_GEOGRAPHIC_SUMMARY_PER_MINUTE minimal 1.")
        if self.portal_rate_limit_geo_points_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_GEO_POINTS_PER_MINUTE minimal 1.")
        if self.portal_rate_limit_wordcloud_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_WORDCLOUD_PER_MINUTE minimal 1.")
        if self.portal_rate_limit_comment_analysis_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_COMMENT_ANALYSIS_PER_MINUTE minimal 1.")
        if self.portal_rate_limit_global_ip_per_minute < 1:
            raise ValueError("PORTAL_RATE_LIMIT_GLOBAL_IP_PER_MINUTE minimal 1.")
        if self.portal_max_page_size < 1:
            raise ValueError("PORTAL_MAX_PAGE_SIZE minimal 1.")
        if self.portal_max_limit < 1:
            raise ValueError("PORTAL_MAX_LIMIT minimal 1.")
        if self.portal_default_date_range_days < 1:
            raise ValueError("PORTAL_DEFAULT_DATE_RANGE_DAYS minimal 1.")
        if self.portal_max_date_range_days < 1:
            raise ValueError("PORTAL_MAX_DATE_RANGE_DAYS minimal 1.")
        if self.portal_default_date_range_days > self.portal_max_date_range_days:
            raise ValueError("PORTAL_DEFAULT_DATE_RANGE_DAYS tidak boleh lebih besar dari PORTAL_MAX_DATE_RANGE_DAYS.")
        if self.portal_max_geographic_points < 1:
            raise ValueError("PORTAL_MAX_GEOGRAPHIC_POINTS minimal 1.")
        if self.portal_max_comments_per_page < 1:
            raise ValueError("PORTAL_MAX_COMMENTS_PER_PAGE minimal 1.")
        if self.portal_max_comment_analysis_items < 1:
            raise ValueError("PORTAL_MAX_COMMENT_ANALYSIS_ITEMS minimal 1.")
        if self.portal_max_offset < 0:
            raise ValueError("PORTAL_MAX_OFFSET minimal 0.")
        if self.content_crawl_job_stale_after_hours < 1:
            raise ValueError("CONTENT_CRAWL_JOB_STALE_AFTER_HOURS minimal 1.")
        if not 1 <= self.content_mature_hours <= 24:
            raise ValueError("CONTENT_MATURE_HOURS harus berada di rentang 1 sampai 24.")
        if not self.redis_key_prefix.strip():
            raise ValueError("REDIS_KEY_PREFIX wajib diisi.")
        if self.llm_request_timeout_seconds <= 0:
            raise ValueError("LLM_REQUEST_TIMEOUT_SECONDS harus lebih besar dari 0.")
        if self.llm_read_timeout_seconds <= 0:
            raise ValueError("LLM_READ_TIMEOUT_SECONDS harus lebih besar dari 0.")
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
        if self.content_enrichment_timeout_max_attempts < 1:
            raise ValueError("CONTENT_ENRICHMENT_TIMEOUT_MAX_ATTEMPTS minimal 1.")
        if not self.issue_detection_embedding_model.strip():
            raise ValueError("ISSUE_DETECTION_EMBEDDING_MODEL wajib diisi.")
        if not self.issue_detection_embedding_version.strip():
            raise ValueError("ISSUE_DETECTION_EMBEDDING_VERSION wajib diisi.")
        if self.issue_detection_embedding_batch_size != 8:
            raise ValueError("ISSUE_DETECTION_EMBEDDING_BATCH_SIZE harus 8 untuk tahap awal.")
        if not self.issue_detection_faiss_path.strip():
            raise ValueError("ISSUE_DETECTION_FAISS_PATH wajib diisi.")
        if not self.issue_detection_assignment_version.strip():
            raise ValueError("ISSUE_DETECTION_ASSIGNMENT_VERSION wajib diisi.")
        if not self.issue_detection_prompt_version.strip():
            raise ValueError("ISSUE_DETECTION_PROMPT_VERSION wajib diisi.")
        if self.issue_detection_candidate_window_days < 1:
            raise ValueError("ISSUE_DETECTION_CANDIDATE_WINDOW_DAYS minimal 1.")
        if self.issue_detection_backfill_days < 1:
            raise ValueError("ISSUE_DETECTION_BACKFILL_DAYS minimal 1.")
        if self.issue_detection_cluster_window_days < 1:
            raise ValueError("ISSUE_DETECTION_CLUSTER_WINDOW_DAYS minimal 1.")
        if self.issue_detection_cluster_step_days < 1:
            raise ValueError("ISSUE_DETECTION_CLUSTER_STEP_DAYS minimal 1.")
        if not 0 <= self.issue_detection_assignment_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_ASSIGNMENT_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_detection_existing_issue_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_EXISTING_ISSUE_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_detection_new_issue_member_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_NEW_ISSUE_MEMBER_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_detection_member_borderline_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD harus berada di rentang 0 sampai 1.")
        if self.issue_detection_member_borderline_threshold > self.issue_detection_new_issue_member_threshold:
            raise ValueError("ISSUE_DETECTION_MEMBER_BORDERLINE_THRESHOLD harus <= ISSUE_DETECTION_NEW_ISSUE_MEMBER_THRESHOLD.")
        if not 0 <= self.issue_detection_centroid_update_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_CENTROID_UPDATE_THRESHOLD harus berada di rentang 0 sampai 1.")
        if self.issue_detection_merge_window_days < self.issue_detection_candidate_window_days:
            raise ValueError("ISSUE_DETECTION_MERGE_WINDOW_DAYS harus >= ISSUE_DETECTION_CANDIDATE_WINDOW_DAYS.")
        if self.issue_detection_reopen_window_days < 1:
            raise ValueError("ISSUE_DETECTION_REOPEN_WINDOW_DAYS minimal 1.")
        if self.issue_detection_cluster_min_contents < 3:
            raise ValueError("ISSUE_DETECTION_CLUSTER_MIN_CONTENTS minimal 3.")
        if self.issue_detection_hdbscan_min_samples < 1:
            raise ValueError("ISSUE_DETECTION_HDBSCAN_MIN_SAMPLES minimal 1.")
        if not 0 <= self.issue_detection_membership_probability_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_MEMBERSHIP_PROBABILITY_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_detection_cluster_cohesion_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_CLUSTER_COHESION_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_detection_cluster_p10_similarity_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_CLUSTER_P10_SIMILARITY_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_detection_cluster_dominant_subtopic_ratio_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_CLUSTER_DOMINANT_SUBTOPIC_RATIO_THRESHOLD harus berada di rentang 0 sampai 1.")
        if self.issue_detection_low_confidence_cluster_retry_limit < 0:
            raise ValueError("ISSUE_DETECTION_LOW_CONFIDENCE_CLUSTER_RETRY_LIMIT minimal 0.")
        if not 0 <= self.issue_detection_subcluster_distance_threshold <= 2:
            raise ValueError("ISSUE_DETECTION_SUBCLUSTER_DISTANCE_THRESHOLD harus berada di rentang 0 sampai 2.")
        if self.issue_detection_subcluster_min_contents < 2:
            raise ValueError("ISSUE_DETECTION_SUBCLUSTER_MIN_CONTENTS minimal 2.")
        if not 0 <= self.issue_refinement_similarity_low <= 1:
            raise ValueError("ISSUE_REFINEMENT_SIMILARITY_LOW harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_refinement_similarity_high <= 1:
            raise ValueError("ISSUE_REFINEMENT_SIMILARITY_HIGH harus berada di rentang 0 sampai 1.")
        if self.issue_refinement_similarity_low > self.issue_refinement_similarity_high:
            raise ValueError("ISSUE_REFINEMENT_SIMILARITY_LOW harus <= ISSUE_REFINEMENT_SIMILARITY_HIGH.")
        if not 0 <= self.issue_refinement_member_min_similarity <= 1:
            raise ValueError("ISSUE_REFINEMENT_MEMBER_MIN_SIMILARITY harus berada di rentang 0 sampai 1.")
        if self.issue_refinement_min_group_size < 2:
            raise ValueError("ISSUE_REFINEMENT_MIN_GROUP_SIZE minimal 2.")
        if not 0 <= self.issue_detection_duplicate_similarity_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_DUPLICATE_SIMILARITY_THRESHOLD harus berada di rentang 0 sampai 1.")
        if not 0 <= self.issue_detection_duplicate_dominance_threshold <= 1:
            raise ValueError("ISSUE_DETECTION_DUPLICATE_DOMINANCE_THRESHOLD harus berada di rentang 0 sampai 1.")
        if self.issue_detection_llm_max_text_tokens_per_caption < 1:
            raise ValueError("ISSUE_DETECTION_LLM_MAX_TEXT_TOKENS_PER_CAPTION minimal 1.")
        if self.issue_generation_max_tokens < 1:
            raise ValueError("ISSUE_GENERATION_MAX_TOKENS minimal 1.")
        if self.issue_detection_representative_max < 1:
            raise ValueError("ISSUE_DETECTION_REPRESENTATIVE_MAX minimal 1.")
        if self.issue_detection_caption_max_chars < 1:
            raise ValueError("ISSUE_DETECTION_CAPTION_MAX_CHARS minimal 1.")
        if self.issue_detection_total_caption_max_tokens < 1:
            raise ValueError("ISSUE_DETECTION_TOTAL_CAPTION_MAX_TOKENS minimal 1.")
        if self.issue_detection_cluster_profile_max_tokens < 1:
            raise ValueError("ISSUE_DETECTION_CLUSTER_PROFILE_MAX_TOKENS minimal 1.")
        if self.issue_detection_llm_max_output_tokens < 1:
            raise ValueError("ISSUE_DETECTION_LLM_MAX_OUTPUT_TOKENS minimal 1.")
        if self.issue_detection_llm_recovery_max_output_tokens <= self.issue_detection_llm_max_output_tokens:
            raise ValueError(
                "ISSUE_DETECTION_LLM_RECOVERY_MAX_OUTPUT_TOKENS harus lebih besar dari "
                "ISSUE_DETECTION_LLM_MAX_OUTPUT_TOKENS."
            )
        if self.issue_detection_max_embeddings_per_run < 1:
            raise ValueError("ISSUE_DETECTION_MAX_EMBEDDINGS_PER_RUN minimal 1.")
        if self.issue_detection_max_assignments_per_run < 1:
            raise ValueError("ISSUE_DETECTION_MAX_ASSIGNMENTS_PER_RUN minimal 1.")
        if self.issue_detection_max_cluster_contents_per_topic < self.issue_detection_cluster_min_contents:
            raise ValueError("ISSUE_DETECTION_MAX_CLUSTER_CONTENTS_PER_TOPIC harus >= ISSUE_DETECTION_CLUSTER_MIN_CONTENTS.")
        if self.issue_detection_max_clusters_per_run < 1:
            raise ValueError("ISSUE_DETECTION_MAX_CLUSTERS_PER_RUN minimal 1.")
        if self.issue_detection_max_retries < 0:
            raise ValueError("ISSUE_DETECTION_MAX_RETRIES minimal 0.")
        if self.issue_detection_cooling_down_after_hours < 1:
            raise ValueError("ISSUE_DETECTION_COOLING_DOWN_AFTER_HOURS minimal 1.")
        if self.issue_detection_close_after_hours <= self.issue_detection_cooling_down_after_hours:
            raise ValueError("ISSUE_DETECTION_CLOSE_AFTER_HOURS harus lebih besar dari ISSUE_DETECTION_COOLING_DOWN_AFTER_HOURS.")
        if self.issue_growth_window_hours < 1:
            raise ValueError("ISSUE_GROWTH_WINDOW_HOURS minimal 1.")
        if self.issue_growth_baseline_floor < 1:
            raise ValueError("ISSUE_GROWTH_BASELINE_FLOOR minimal 1.")
        if self.issue_rapid_min_current_count < 0:
            raise ValueError("ISSUE_RAPID_MIN_CURRENT_COUNT minimal 0.")
        if self.issue_rapid_min_absolute_growth < 0:
            raise ValueError("ISSUE_RAPID_MIN_ABSOLUTE_GROWTH minimal 0.")
        if self.issue_rapid_min_growth_rate < 0:
            raise ValueError("ISSUE_RAPID_MIN_GROWTH_RATE minimal 0.")
        if self.issue_rising_min_current_count < 0:
            raise ValueError("ISSUE_RISING_MIN_CURRENT_COUNT minimal 0.")
        if self.issue_rising_min_growth_rate < 0:
            raise ValueError("ISSUE_RISING_MIN_GROWTH_RATE minimal 0.")
        if self.issue_declining_max_growth_rate > 0:
            raise ValueError("ISSUE_DECLINING_MAX_GROWTH_RATE harus <= 0.")
        if self.issue_priority_volume_soft_cap < 1:
            raise ValueError("ISSUE_PRIORITY_VOLUME_SOFT_CAP minimal 1.")
        if self.issue_priority_engagement_soft_cap < 1:
            raise ValueError("ISSUE_PRIORITY_ENGAGEMENT_SOFT_CAP minimal 1.")
        if self.issue_priority_recency_half_life_hours <= 0:
            raise ValueError("ISSUE_PRIORITY_RECENCY_HALF_LIFE_HOURS harus lebih besar dari 0.")
        if self.issue_merge_backfill_lookback_days < 1:
            raise ValueError("ISSUE_MERGE_BACKFILL_LOOKBACK_DAYS minimal 1.")
        if self.issue_merge_backfill_top_k < 1:
            raise ValueError("ISSUE_MERGE_BACKFILL_TOP_K minimal 1.")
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
        if self.media_proxy_max_bytes < 1:
            raise ValueError("MEDIA_PROXY_MAX_BYTES minimal 1.")
        if self.media_image_max_dimension < 1:
            raise ValueError("MEDIA_IMAGE_MAX_DIMENSION minimal 1.")
        if not 1 <= self.media_image_quality <= 95:
            raise ValueError("MEDIA_IMAGE_QUALITY harus berada di rentang 1 sampai 95.")
        return self


settings = Settings()
