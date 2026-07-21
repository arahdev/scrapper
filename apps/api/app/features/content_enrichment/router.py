from fastapi import APIRouter, HTTPException

from app.clients.llm import LlmClientError
from app.features.content_enrichment.schemas import (
    ContentEnrichmentDispatchResponse,
    ContentEnrichmentRunRequest,
    ContentEnrichmentStatusResponse,
)
from app.features.content_enrichment.service import (
    get_content_enrichment_status as get_content_enrichment_status_service,
)
from app.tasks.content_enrichment import enqueue_content_enrichment
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(
    prefix="/content-enrichment",
    tags=["content-enrichment"],
    responses=STANDARD_ERROR_RESPONSES,
)


@router.get("/status", response_model=ApiSuccessResponse[ContentEnrichmentStatusResponse])
def get_content_enrichment_status(platform: PlatformName = "instagram"):
    try:
        return success_response(
            get_content_enrichment_status_service(platform),
            message="Status content enrichment berhasil diambil.",
        )
    except LlmClientError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/run", response_model=ApiSuccessResponse[ContentEnrichmentDispatchResponse])
def run_content_enrichment(payload: ContentEnrichmentRunRequest):
    try:
        task_id = enqueue_content_enrichment(payload)
        status = get_content_enrichment_status_service(payload.platform)
        return success_response(
            ContentEnrichmentDispatchResponse(
                **status.model_dump(),
                task_id=task_id,
                requested_batches=payload.batch_count,
                batch_size=payload.batch_size,
            ),
            message="Content enrichment batch berhasil masuk queue.",
        )
    except LlmClientError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
