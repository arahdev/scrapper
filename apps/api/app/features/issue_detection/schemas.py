"""Pydantic request and response schemas for issue detection APIs and tasks."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.shared.platforms import PlatformName


IssuePipelineStep = Literal[
    "generate_pending_embeddings",
    "assign_existing_issues",
    "cluster_pending_contents",
    "generate_issues",
    "generate_cluster_preview_issues",
    "merge_issue_backfill",
    "run_cluster_preview_pipeline",
    "run_issue_detection_pipeline",
    "update_issue_lifecycle",
    "issue_metrics_refresh",
]
IssueGrowthLevel = Literal["RAPID", "RISING", "STABLE", "DECLINING"]
IssueSort = Literal["recommended", "fastest_growth", "most_discussed", "most_engaged", "newest"]


class IssueDetectionRunRequest(BaseModel):
    platform: PlatformName = "instagram"
    batch_size: int = Field(default=100, ge=1, le=1000)
    force_reprocess: bool = False
    backfill_mode: bool = False


class IssueClusterGenerateRequest(IssueDetectionRunRequest):
    cluster_run_id: UUID | None = None
    cluster_ids: list[str] | None = None


class RejectedClusterSummary(BaseModel):
    cluster_id: str
    members: int
    reason: str | None = None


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
    processed_issues: int = 0
    skipped: int = 0
    candidate_pairs: int = 0
    auto_merged: int = 0
    do_not_merge: int = 0
    rejected_clusters: list[RejectedClusterSummary] = Field(default_factory=list)
    metrics_calculated_at: datetime | None = None


class IssueDetectionDispatchResponse(BaseModel):
    task_id: str
    queued: bool = True
    step: IssuePipelineStep
    requested_batch_size: int
    force_reprocess: bool
    backfill_mode: bool = False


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


class IssueMergeHistoryItem(BaseModel):
    id: int
    survivor_issue_id: int
    survivor_issue_name: str
    survivor_issue_status: str
    source_issue_id: int
    source_issue_name: str
    source_issue_status: str
    decision: str
    merge_score: float | None = None
    shared_case_anchors: list[str] = Field(default_factory=list)
    conflict_reasons: list[str] = Field(default_factory=list)
    reason: str | None = None
    created_at: datetime


class IssueMergeHistoryResponse(BaseModel):
    items: list[IssueMergeHistoryItem]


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


class SocialIssueListItem(BaseModel):
    id: int
    issue_name: str
    issue_scope: str
    primary_topic: str
    subtopic: str | None = None
    status: str
    content_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    prompt_version: str
    event_type: str | None = None
    main_entity: str | None = None
    related_entities: list[str] = Field(default_factory=list)
    location: str | None = None
    primary_location: str | None = None
    locations: list[str] = Field(default_factory=list)
    event_date: date | None = None
    event_start_date: date | None = None
    event_end_date: date | None = None
    canonical_event_summary: str | None = None
    member_count: int = 0
    merged_into_issue_id: int | None = None
    growth_level: IssueGrowthLevel = "STABLE"
    growth_rate: float = 0.0
    absolute_growth: int = 0
    current_window_count: int = 0
    previous_window_count: int = 0
    priority_score: float = 0.0
    metrics_calculated_at: datetime | None = None
    growth_score: float | None = None
    volume_score: float | None = None
    engagement_score: float | None = None
    recency_score: float | None = None


class SocialIssueListResponse(BaseModel):
    items: list[SocialIssueListItem]


class SocialIssueDeleteResponse(BaseModel):
    issue_id: int
    status: str
    released_content_count: int


class SocialIssueContentItem(BaseModel):
    content_id: int
    author_username: str | None = None
    caption: str | None = None
    published_at: datetime | None = None
    content_url: str
    issue_assignment_status: str
    assigned_at: datetime | None = None
    similarity: float | None = None
    similarity_source: str | None = None
    event_consistency_status: str | None = None
    event_consistency_reasons: list[str] = Field(default_factory=list)
    cluster_id: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    cluster_probability: float | None = None
    cluster_outlier_score: float | None = None
    main_entity: str | None = None
    main_event: str | None = None
    location: str | None = None
    event_date: date | None = None


class SocialIssueClusterPoint(BaseModel):
    content_id: int
    x: float
    y: float
    issue_assignment_status: str
    similarity: float | None = None
    similarity_source: str | None = None
    event_consistency_status: str | None = None
    cluster_probability: float | None = None
    cluster_outlier_score: float | None = None
    author_username: str | None = None
    caption: str | None = None


class SocialIssueClusterView(BaseModel):
    method: str = "pca"
    centroid_x: float
    centroid_y: float
    points: list[SocialIssueClusterPoint]


class PendingClusterPreviewItem(BaseModel):
    cluster_run_id: UUID | None = None
    cluster_id: str
    primary_topic: str
    subtopic: str | None = None
    status: str = "PREVIEW"
    generated_issue_id: int | None = None
    rejection_reason: str | None = None
    member_count: int
    mean_similarity: float | None = None
    min_similarity: float | None = None
    p10_similarity: float | None = None
    mean_cluster_probability: float | None = None
    max_cluster_outlier_score: float | None = None
    representative_captions: list[str] = Field(default_factory=list)
    cluster_view: SocialIssueClusterView | None = None


class PendingClusterPreviewMember(BaseModel):
    content_id: int
    author_username: str | None = None
    caption: str | None = None
    published_at: datetime | None = None
    cluster_probability: float | None = None
    cluster_outlier_score: float | None = None
    issue_assignment_status: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    main_entity: str | None = None
    main_event: str | None = None
    location: str | None = None
    event_date: date | None = None


class PendingClusterPreviewDetailResponse(PendingClusterPreviewItem):
    members: list[PendingClusterPreviewMember]


class PendingClusterPreviewResponse(BaseModel):
    cluster_run_id: UUID | None = None
    created_at: datetime | None = None
    range_start: datetime | None = None
    range_end: datetime | None = None
    backfill_mode: bool | None = None
    cluster_count: int
    content_count: int
    overall_view: SocialIssueClusterView | None = None
    items: list[PendingClusterPreviewItem]


class SocialIssueClusterDiagnostics(BaseModel):
    assigned_count: int
    low_confidence_count: int
    pending_count: int
    failed_count: int
    mean_similarity: float | None = None
    min_similarity: float | None = None
    p10_similarity: float | None = None
    max_similarity: float | None = None
    mean_cluster_probability: float | None = None
    max_cluster_outlier_score: float | None = None
    consistency_counts: dict[str, int] = Field(default_factory=dict)
    similarity_source_counts: dict[str, int] = Field(default_factory=dict)


class SocialIssueDetailResponse(BaseModel):
    id: int
    issue_name: str
    issue_scope: str
    primary_topic: str
    subtopic: str | None = None
    status: str
    content_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    prompt_version: str
    event_type: str | None = None
    main_entity: str | None = None
    related_entities: list[str] = Field(default_factory=list)
    location: str | None = None
    primary_location: str | None = None
    locations: list[str] = Field(default_factory=list)
    event_date: date | None = None
    event_start_date: date | None = None
    event_end_date: date | None = None
    canonical_event_summary: str | None = None
    member_count: int = 0
    merged_into_issue_id: int | None = None
    growth_level: IssueGrowthLevel = "STABLE"
    growth_rate: float = 0.0
    absolute_growth: int = 0
    current_window_count: int = 0
    previous_window_count: int = 0
    priority_score: float = 0.0
    metrics_calculated_at: datetime | None = None
    growth_score: float | None = None
    volume_score: float | None = None
    engagement_score: float | None = None
    recency_score: float | None = None
    contents: list[SocialIssueContentItem]
    cluster_view: SocialIssueClusterView | None = None
    cluster_diagnostics: SocialIssueClusterDiagnostics | None = None
