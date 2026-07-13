from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.features.shared.platforms import PlatformName

PipelineStatusMode = Literal["manual", "auto_running", "stopped", "error"]
PipelineTargetScope = Literal["all_active_targets", "specific_target"]
PipelineExecutionType = Literal["manual_once", "scheduled"]


class PipelineCrawlSettings(BaseModel):
    max_scroll: int
    stop_after_no_new_items: int
    min_delay: float
    max_delay: float


class PipelineLimits(BaseModel):
    max_posts: int


class PipelineStageConfigSelection(BaseModel):
    discover_config_id: UUID
    caption_config_id: UUID | None = None
    comments_config_id: UUID | None = None
    comments_enabled: bool = True


class PipelineActionRequest(BaseModel):
    platform: PlatformName = "instagram"
    account_id: UUID
    target_scope: PipelineTargetScope
    target_account_id: int | None = None
    crawl_settings: PipelineCrawlSettings
    initial_limits: PipelineLimits
    incremental_limits: PipelineLimits
    stage_configs: PipelineStageConfigSelection


class PipelineStatusResponse(BaseModel):
    mode: PipelineStatusMode
    started_at: datetime | None = None
    last_scheduled_run_at: datetime | None = None
    next_scheduled_run_at: datetime | None = None
    interval_label: str | None = None
    message: str | None = None


class PipelineStage1Progress(BaseModel):
    found: int | None = None
    new: int | None = None
    existing: int | None = None
    duration: str | None = None


class PipelineStage2Progress(BaseModel):
    processed: int | None = None
    succeeded: int | None = None
    failed: int | None = None
    duration: str | None = None


class PipelineStage3Progress(BaseModel):
    processed: int | None = None
    collected_comments: int | None = None
    failed: int | None = None
    duration: str | None = None
    last_stop_reason: str | None = None
    last_performed_scrolls: int | None = None
    last_max_scroll: int | None = None
    last_target_comment_count: int | None = None


class PipelineStageProgress(BaseModel):
    job_1: PipelineStage1Progress | None = None
    job_2: PipelineStage2Progress | None = None
    job_3: PipelineStage3Progress | None = None


class PipelineExecutionSummary(BaseModel):
    job_id: UUID
    execution_type: PipelineExecutionType
    job_type: str
    target_account: str | None = None
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration: str | None = None
    error_message: str | None = None
    stage_progress: PipelineStageProgress | None = None
    found: int | None = None
    new: int | None = None
    processed: int | None = None
    failed: int | None = None


class PipelineExecutionListResponse(BaseModel):
    items: list[PipelineExecutionSummary]
