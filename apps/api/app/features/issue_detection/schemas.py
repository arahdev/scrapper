from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.shared.platforms import PlatformName


IssuePipelineStep = Literal[
    "generate_pending_embeddings",
    "assign_existing_issues",
    "cluster_pending_contents",
    "generate_issues",
    "run_issue_detection_pipeline",
    "update_issue_lifecycle",
]


class IssueDetectionRunRequest(BaseModel):
    platform: PlatformName = "instagram"
    batch_size: int = Field(default=100, ge=1, le=1000)
    force_reprocess: bool = False


class IssueDetectionRunResponse(BaseModel):
    step: IssuePipelineStep
    processed: int = 0
    assigned: int = 0
    pending: int = 0
    low_confidence: int = 0
    failed: int = 0
    clusters: int = 0
    issues_created: int = 0
    issues_updated: int = 0


class IssueDetectionDispatchResponse(BaseModel):
    task_id: str
    queued: bool = True
    step: IssuePipelineStep
    requested_batch_size: int
    force_reprocess: bool


class IssueDetectionJob(BaseModel):
    job_id: UUID
    celery_task_id: str | None = None
    platform: PlatformName
    step: str
    status: str
    payload: dict[str, object]
    result: dict[str, object] | None = None
    error: str | None = None
    retry_count: int
    input_token_count: int | None = None
    output_token_count: int | None = None
    started_at: datetime
    finished_at: datetime | None = None
    updated_at: datetime


class IssueDetectionJobsResponse(BaseModel):
    items: list[IssueDetectionJob]


class IssueDetectionSummary(BaseModel):
    eligible_content_count: int
    assigned_count: int
    pending_count: int
    processing_count: int
    low_confidence_count: int
    failed_count: int
    embedding_completed_count: int


class IssueDetectionStatusResponse(BaseModel):
    platform: PlatformName
    embedding_model: str
    embedding_version: str
    assignment_version: str
    summary: IssueDetectionSummary
