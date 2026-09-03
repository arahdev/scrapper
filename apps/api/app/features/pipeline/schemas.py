from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, model_validator

from app.features.shared.platforms import PlatformName
from app.services.pipeline.schedule import normalize_fixed_execution_times

PipelineStatusMode = Literal["manual", "auto_running", "stopped", "error"]
PipelineExecutionType = Literal["manual_once", "scheduled"]
PipelineScheduleMode = Literal["interval", "fixed_time"]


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
    target_scope: Literal["all_active_targets", "specific_target"] | None = None
    target_account_id: int | None = None
    target_account_ids: list[int] = []
    crawl_settings: PipelineCrawlSettings
    initial_limits: PipelineLimits
    incremental_limits: PipelineLimits
    stage_configs: PipelineStageConfigSelection

    @model_validator(mode="before")
    @classmethod
    def normalize_target_fields(cls, data):
        if not isinstance(data, dict):
            return data
        normalized = dict(data)
        target_ids = normalized.get("target_account_ids")
        if target_ids is None:
            target_ids = []
        if not isinstance(target_ids, list):
            target_ids = [target_ids]
        normalized["target_account_ids"] = [int(item) for item in target_ids if item is not None]

        if not normalized["target_account_ids"] and normalized.get("target_account_id") is not None:
            normalized["target_account_ids"] = [int(normalized["target_account_id"])]

        if normalized.get("target_scope") is None:
            normalized["target_scope"] = (
                "specific_target" if normalized["target_account_ids"] else "all_active_targets"
            )
        return normalized


class PipelineStatusResponse(BaseModel):
    mode: PipelineStatusMode
    started_at: datetime | None = None
    last_scheduled_run_at: datetime | None = None
    next_scheduled_run_at: datetime | None = None
    interval_label: str | None = None
    schedule_mode: PipelineScheduleMode = "interval"
    schedule_interval_hours: int = 6
    schedule_fixed_times: list[str] = []
    schedule_timezone: str | None = None
    message: str | None = None


class PipelineScheduleUpdateRequest(BaseModel):
    schedule_mode: PipelineScheduleMode
    schedule_interval_hours: int | None = None
    schedule_fixed_times: list[str] = []

    @model_validator(mode="after")
    def validate_schedule(self) -> "PipelineScheduleUpdateRequest":
        if self.schedule_interval_hours is not None and self.schedule_interval_hours < 1:
            raise ValueError("schedule_interval_hours minimal 1.")
        if self.schedule_mode == "fixed_time":
            times = normalize_fixed_execution_times(self.schedule_fixed_times)
            if not times:
                raise ValueError("schedule_fixed_times wajib diisi saat schedule_mode=fixed_time.")
            self.schedule_fixed_times = [item.strftime("%H:%M") for item in times]
        else:
            self.schedule_fixed_times = []
        return self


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


class PipelineStage4Progress(BaseModel):
    candidates_found: int | None = None
    processable_candidates: int | None = None
    deferred_candidates: int | None = None
    batch_size: int | None = None
    total_batches: int | None = None
    batches_completed: int | None = None
    processed: int | None = None
    enriched: int | None = None
    skipped: int | None = None
    failed: int | None = None


class PipelineStage5Progress(BaseModel):
    batch_size: int | None = None
    processed: int | None = None
    assigned: int | None = None
    pending: int | None = None
    low_confidence: int | None = None
    clusters: int | None = None
    issues_created: int | None = None
    issues_updated: int | None = None
    rejected_clusters: int | None = None
    failed: int | None = None


class PipelineStage6Progress(BaseModel):
    selected: int | None = None
    processed: int | None = None
    failed: int | None = None
    pending: int | None = None
    progress_percentage: float | None = None
    current_step: str | None = None
    run_mode: str | None = None


class PipelineStage7Progress(BaseModel):
    processed_issues: int | None = None
    skipped: int | None = None
    failed: int | None = None
    metrics_calculated_at: datetime | None = None


class PipelineStageProgress(BaseModel):
    job_1: PipelineStage1Progress | None = None
    job_2: PipelineStage2Progress | None = None
    job_3: PipelineStage3Progress | None = None
    job_4: PipelineStage4Progress | None = None
    job_5: PipelineStage5Progress | None = None
    job_6: PipelineStage6Progress | None = None
    job_7: PipelineStage7Progress | None = None


class PipelineExecutionSummary(BaseModel):
    job_id: UUID
    cycle_id: UUID | None = None
    execution_type: PipelineExecutionType
    job_type: str
    target_account_id: int | None = None
    target_account: str | None = None
    assigned_worker: str | None = None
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


class PipelineCycleSummary(BaseModel):
    cycle_id: UUID
    execution_type: PipelineExecutionType
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration: str | None = None
    target_runs: int = 0
    global_jobs: int = 0
    total_executions: int = 0
    found: int = 0
    new: int = 0
    processed: int = 0
    failed: int = 0


class PipelineCycleSummaryListResponse(BaseModel):
    items: list[PipelineCycleSummary]


class PipelineDispatchResponse(BaseModel):
    items: list[PipelineExecutionSummary]
    total_targets: int
    skipped_target_ids: list[int] = []
    skipped_targets: list[str] = []


class WorkerPoolSessionStatus(BaseModel):
    worker_url: str
    worker_name: str | None = None
    available: bool
    error: str | None = None
    has_browser: bool | None = None
    has_context: bool | None = None
    has_page: bool | None = None
    url: str | None = None
    title: str | None = None
    candidate_count: int | None = None
    active_index: int | None = None
    next_button_selector: str | None = None
    session_state_available: bool | None = None
    extraction_mode: str | None = None
    has_extraction_profile: bool | None = None
    storage_state_path: str | None = None
    headless: bool | None = None
    worker_busy: bool | None = None
    worker_queued_tasks: int | None = None
    worker_current_action: str | None = None
    worker_action_started_at: datetime | None = None
    worker_last_completed_at: datetime | None = None
    worker_last_error: str | None = None
    worker_queue_depth: int | None = None


class WorkerPoolSessionListResponse(BaseModel):
    items: list[WorkerPoolSessionStatus]
