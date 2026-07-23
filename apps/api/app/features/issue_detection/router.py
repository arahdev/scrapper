from fastapi import APIRouter

from app.config import settings
from app.features.issue_detection.schemas import (
    IssueDetectionDispatchResponse,
    IssueDetectionJob,
    IssueDetectionJobsResponse,
    IssueDetectionRunRequest,
    IssueDetectionStatusResponse,
    IssueDetectionSummary,
    IssuePipelineStep,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.repositories.issue_detection_repository import (
    get_issue_detection_status_summary,
    list_issue_detection_jobs,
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
        ),
        message="Issue detection task berhasil masuk queue.",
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
