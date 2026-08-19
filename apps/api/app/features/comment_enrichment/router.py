from fastapi import APIRouter, HTTPException

from app.features.comment_enrichment.schemas import (
    CommentEnrichmentDispatchResponse,
    CommentEnrichmentRunRequest,
    CommentEnrichmentStatisticsResponse,
    CommentEnrichmentStatusResponse,
)
from app.features.comment_enrichment.service import (
    get_comment_enrichment_statistics as get_comment_enrichment_statistics_service,
    get_comment_enrichment_status as get_comment_enrichment_status_service,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.repositories.comment_enrichment_repository import CommentEnrichmentAlreadyRunningError
from app.response import success_response
from app.tasks.comment_enrichment import enqueue_comment_enrichment

router = APIRouter(
    prefix="/comment-enrichment",
    tags=["comment-enrichment"],
    responses=STANDARD_ERROR_RESPONSES,
)


@router.get("/status", response_model=ApiSuccessResponse[CommentEnrichmentStatusResponse])
def get_comment_enrichment_status(platform: PlatformName = "instagram"):
    return success_response(
        get_comment_enrichment_status_service(platform),
        message="Status comment enrichment berhasil diambil.",
    )


@router.get("/statistics", response_model=ApiSuccessResponse[CommentEnrichmentStatisticsResponse])
def get_comment_enrichment_statistics(platform: PlatformName = "instagram"):
    return success_response(
        get_comment_enrichment_statistics_service(platform),
        message="Statistik comment enrichment berhasil diambil.",
    )


@router.post("/run", response_model=ApiSuccessResponse[CommentEnrichmentDispatchResponse])
def run_comment_enrichment(payload: CommentEnrichmentRunRequest):
    return _enqueue(payload, retry_failed=False, message="Comment enrichment berhasil masuk queue.")


@router.post("/force-reprocess", response_model=ApiSuccessResponse[CommentEnrichmentDispatchResponse])
def force_reprocess_comment_enrichment(payload: CommentEnrichmentRunRequest):
    force_payload = payload.model_copy(update={"force_reprocess": True})
    return _enqueue(
        force_payload,
        retry_failed=False,
        message="Force reprocess comment enrichment berhasil masuk queue.",
    )


@router.post("/retry-failed", response_model=ApiSuccessResponse[CommentEnrichmentDispatchResponse])
def retry_failed_comment_enrichment(payload: CommentEnrichmentRunRequest):
    retry_payload = payload.model_copy(update={"force_reprocess": False})
    return _enqueue(
        retry_payload,
        retry_failed=True,
        message="Retry failed comment enrichment berhasil masuk queue.",
    )


def _enqueue(payload: CommentEnrichmentRunRequest, *, retry_failed: bool, message: str):
    try:
        task_id, job_id = enqueue_comment_enrichment(payload, retry_failed=retry_failed)
    except CommentEnrichmentAlreadyRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    status = get_comment_enrichment_status_service(payload.platform)
    return success_response(
        CommentEnrichmentDispatchResponse(
            task_id=task_id,
            job_id=job_id,
            requested_max_items=payload.max_items,
            requested_steps=payload.steps,
            force_reprocess=payload.force_reprocess,
            retry_failed=retry_failed,
            summary=status.summary,
            current_job=status.current_job,
        ),
        message=message,
    )
