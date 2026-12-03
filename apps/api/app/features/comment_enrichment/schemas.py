from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.features.shared.platforms import PlatformName

CommentEnrichmentStep = Literal["sentiment", "emotion", "embedding"]
CommentEnrichmentStepStatus = Literal["PENDING", "PROCESSING", "DONE", "FAILED", "SKIPPED"]
CommentEnrichmentRunMode = Literal["AUTO", "MANUAL"]
CommentEnrichmentJobState = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED"]
CommentSentimentLabel = Literal["POSITIVE", "NEUTRAL", "NEGATIVE"]

ALL_COMMENT_ENRICHMENT_STEPS: tuple[CommentEnrichmentStep, ...] = (
    "sentiment",
    "emotion",
    "embedding",
)


class CommentEnrichmentRunRequest(BaseModel):
    platform: PlatformName = "instagram"
    max_items: int = Field(default=300, ge=1, le=10000)
    steps: list[CommentEnrichmentStep] = Field(
        default_factory=lambda: list(ALL_COMMENT_ENRICHMENT_STEPS)
    )
    force_reprocess: bool = False

    @model_validator(mode="after")
    def validate_steps(self) -> "CommentEnrichmentRunRequest":
        deduped = list(dict.fromkeys(self.steps))
        if not deduped:
            raise ValueError("Minimal satu step comment enrichment harus dipilih.")
        self.steps = deduped
        return self


class CommentEnrichmentStepBreakdown(BaseModel):
    pending: int = 0
    done: int = 0
    failed: int = 0
    skipped: int = 0


class CommentEnrichmentSummary(BaseModel):
    total_comments: int = 0
    pending_enrichment: int = 0
    processed: int = 0
    failed: int = 0
    skipped: int = 0
    sentiment: CommentEnrichmentStepBreakdown = Field(default_factory=CommentEnrichmentStepBreakdown)
    emotion: CommentEnrichmentStepBreakdown = Field(default_factory=CommentEnrichmentStepBreakdown)
    embedding: CommentEnrichmentStepBreakdown = Field(default_factory=CommentEnrichmentStepBreakdown)


class CommentEnrichmentJobStatus(BaseModel):
    job_id: UUID
    celery_task_id: str | None = None
    platform: PlatformName
    run_mode: CommentEnrichmentRunMode
    status: CommentEnrichmentJobState
    current_step: str | None = None
    processed: int = 0
    selected: int = 0
    failed: int = 0
    progress_percentage: float = 0.0
    requested_steps: list[CommentEnrichmentStep] = Field(default_factory=list)
    max_items: int
    force_reprocess: bool = False
    retry_failed: bool = False
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration: str | None = None
    error_message: str | None = None


class CommentEnrichmentItem(BaseModel):
    comment_id: int
    content_id: int
    username: str | None = None
    comment_text: str | None = None
    sentiment: CommentSentimentLabel | None = None
    sentiment_score: float | None = None
    sentiment_model: str | None = None
    sentiment_status: CommentEnrichmentStepStatus
    sentiment_error_message: str | None = None
    emotion: str | None = None
    emotion_score: float | None = None
    emotion_model: str | None = None
    emotion_status: CommentEnrichmentStepStatus
    emotion_error_message: str | None = None
    embedding_model: str | None = None
    embedding_status: CommentEnrichmentStepStatus
    embedding_error_message: str | None = None
    enrichment_version: str | None = None
    processed_at: datetime | None = None
    updated_at: datetime | None = None


class CommentEnrichmentStepResult(BaseModel):
    step: CommentEnrichmentStep
    selected: int = 0
    processed: int = 0
    failed: int = 0
    model: str | None = None
    duration: str | None = None


class CommentEnrichmentRunResult(BaseModel):
    platform: PlatformName
    run_mode: CommentEnrichmentRunMode
    selected: int = 0
    processed: int = 0
    failed: int = 0
    pending: int = 0
    progress_percentage: float = 0.0
    current_step: str = "completed"
    steps: list[CommentEnrichmentStep]
    force_reprocess: bool = False
    retry_failed: bool = False
    step_results: list[CommentEnrichmentStepResult] = Field(default_factory=list)
    summary: CommentEnrichmentSummary
    recent_items: list[CommentEnrichmentItem] = Field(default_factory=list)


class CommentEnrichmentDispatchResponse(BaseModel):
    task_id: str
    job_id: UUID
    queued: bool = True
    run_mode: CommentEnrichmentRunMode = "MANUAL"
    requested_max_items: int
    requested_steps: list[CommentEnrichmentStep]
    force_reprocess: bool = False
    retry_failed: bool = False
    summary: CommentEnrichmentSummary
    current_job: CommentEnrichmentJobStatus | None = None


class CommentEnrichmentStatusResponse(BaseModel):
    platform: PlatformName
    summary: CommentEnrichmentSummary
    current_job: CommentEnrichmentJobStatus | None = None
    recent_items: list[CommentEnrichmentItem] = Field(default_factory=list)


class CommentEnrichmentStatisticsResponse(BaseModel):
    platform: PlatformName
    summary: CommentEnrichmentSummary
