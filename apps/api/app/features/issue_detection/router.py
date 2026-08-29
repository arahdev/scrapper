"""HTTP endpoints for issue detection jobs, issues, and cluster previews."""

from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.features.issue_detection.schemas import (
    IssueClusterGenerateRequest,
    IssueDetectionDispatchResponse,
    IssueDetectionJob,
    IssueDetectionJobsResponse,
    IssueMergeHistoryItem,
    IssueMergeHistoryResponse,
    PendingClusterPreviewDetailResponse,
    PendingClusterPreviewResponse,
    IssueDetectionRunRequest,
    IssueDetectionStatusResponse,
    IssueDetectionSummary,
    IssueSort,
    IssuePipelineStep,
    SocialIssueDeleteResponse,
    SocialIssueDetailResponse,
    SocialIssueListItem,
    SocialIssueListResponse,
)
from app.features.issue_detection.service import (
    get_issue_detail_with_cluster_view,
    get_pending_cluster_preview,
    get_pending_cluster_preview_detail,
    list_issue_summaries,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.repositories.issue_detection_repository import (
    delete_social_issue,
    get_issue_detection_status_summary,
    list_issue_detection_jobs,
    list_issue_merge_history,
    SocialIssueNotFoundError,
)
from app.response import success_response
from app.tasks.issue_detection import enqueue_issue_detection

router = APIRouter(
    prefix="/issue-detection",
    tags=["issue-detection"],
    responses=STANDARD_ERROR_RESPONSES,
)


@router.post("/{step}/run", response_model=ApiSuccessResponse[IssueDetectionDispatchResponse])
def run_issue_detection_step(step: IssuePipelineStep, payload: IssueDetectionRunRequest):
    task_id = enqueue_issue_detection(step, payload)
    return success_response(
        IssueDetectionDispatchResponse(
            task_id=task_id,
            step=step,
            requested_batch_size=payload.batch_size,
            force_reprocess=payload.force_reprocess,
            backfill_mode=payload.backfill_mode,
        ),
        message="Issue detection task berhasil masuk queue.",
    )


@router.post("/merge-backfill", response_model=ApiSuccessResponse[IssueDetectionDispatchResponse])
def run_issue_merge_backfill(payload: IssueDetectionRunRequest):
    step: IssuePipelineStep = "merge_issue_backfill"
    task_id = enqueue_issue_detection(step, payload)
    return success_response(
        IssueDetectionDispatchResponse(
            task_id=task_id,
            step=step,
            requested_batch_size=payload.batch_size,
            force_reprocess=payload.force_reprocess,
            backfill_mode=payload.backfill_mode,
        ),
        message="Merge issue backfill berhasil masuk queue.",
    )


@router.get("/jobs", response_model=ApiSuccessResponse[IssueDetectionJobsResponse])
def get_issue_detection_jobs(platform: PlatformName = "instagram", limit: int = 20):
    safe_limit = max(1, min(limit, 100))
    return success_response(
        IssueDetectionJobsResponse(
            items=[
                IssueDetectionJob(**item)
                for item in list_issue_detection_jobs(platform=platform, limit=safe_limit)
            ]
        )
    )


@router.get("/merge-history", response_model=ApiSuccessResponse[IssueMergeHistoryResponse])
def get_issue_detection_merge_history(platform: PlatformName = "instagram", limit: int = 50):
    safe_limit = max(1, min(limit, 200))
    return success_response(
        IssueMergeHistoryResponse(
            items=[
                IssueMergeHistoryItem(**item)
                for item in list_issue_merge_history(
                    platform=platform,
                    assignment_version=settings.issue_detection_assignment_version,
                    limit=safe_limit,
                )
            ]
        )
    )


@router.get("/status", response_model=ApiSuccessResponse[IssueDetectionStatusResponse])
def get_issue_detection_status(platform: PlatformName = "instagram"):
    summary = get_issue_detection_status_summary(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
    )
    return success_response(
        IssueDetectionStatusResponse(
            platform=platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            summary=IssueDetectionSummary(**summary),
        )
    )


@router.get("/issues", response_model=ApiSuccessResponse[SocialIssueListResponse])
def get_issue_detection_issues(
    platform: PlatformName = "instagram",
    limit: int = 100,
    sort: IssueSort = "recommended",
    include_history: bool = True,
    search: str | None = Query(default=None, max_length=120),
):
    safe_limit = max(1, min(limit, 500))
    return success_response(
        SocialIssueListResponse(
            items=[
                SocialIssueListItem(**item)
                for item in list_issue_summaries(
                    platform=platform,
                    assignment_version=settings.issue_detection_assignment_version,
                    limit=safe_limit,
                    sort=sort,
                    include_history=include_history,
                    include_debug_scores=True,
                    search=search,
                )
            ]
        )
    )


@router.get("/issues/{issue_id}", response_model=ApiSuccessResponse[SocialIssueDetailResponse])
def get_issue_detection_issue_detail(issue_id: int, platform: PlatformName = "instagram"):
    try:
        return success_response(
            SocialIssueDetailResponse(
                **get_issue_detail_with_cluster_view(
                    issue_id=issue_id,
                    platform=platform,
                    assignment_version=settings.issue_detection_assignment_version,
                )
            )
        )
    except SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/issues/{issue_id}", response_model=ApiSuccessResponse[SocialIssueDeleteResponse])
def delete_issue_detection_issue(issue_id: int, platform: PlatformName = "instagram"):
    try:
        return success_response(
            SocialIssueDeleteResponse(
                **delete_social_issue(
                    issue_id=issue_id,
                    platform=platform,
                    assignment_version=settings.issue_detection_assignment_version,
                )
            ),
            message="Issue berhasil dihapus.",
        )
    except SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/clusters/preview", response_model=ApiSuccessResponse[PendingClusterPreviewResponse])
def get_issue_detection_cluster_preview(platform: PlatformName = "instagram", limit: int = 40):
    safe_limit = max(1, min(limit, 100))
    return success_response(
        PendingClusterPreviewResponse(
            **get_pending_cluster_preview(
                platform=platform,
                limit=safe_limit,
            )
        )
    )


@router.post("/clusters/preview/generate", response_model=ApiSuccessResponse[IssueDetectionDispatchResponse])
def generate_issue_detection_cluster_preview_issues(payload: IssueClusterGenerateRequest):
    task_id = enqueue_issue_detection("generate_cluster_preview_issues", payload)
    return success_response(
        IssueDetectionDispatchResponse(
            task_id=task_id,
            step="generate_cluster_preview_issues",
            requested_batch_size=payload.batch_size,
            force_reprocess=payload.force_reprocess,
            backfill_mode=payload.backfill_mode,
        ),
        message="Generate issue dari cluster preview berhasil masuk queue.",
    )


@router.get("/clusters/preview/{cluster_id}", response_model=ApiSuccessResponse[PendingClusterPreviewDetailResponse])
def get_issue_detection_cluster_preview_detail(cluster_id: str, platform: PlatformName = "instagram"):
    try:
        return success_response(
            PendingClusterPreviewDetailResponse(
                **get_pending_cluster_preview_detail(
                    platform=platform,
                    cluster_id=cluster_id,
                )
            )
        )
    except SocialIssueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
