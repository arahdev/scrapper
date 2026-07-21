from fastapi import APIRouter, HTTPException

from app.clients.llm import LlmClientError
from app.features.content_enrichment.schemas import (
    ContentEnrichmentRunRequest,
    ContentEnrichmentRunResponse,
    ContentEnrichmentStatusResponse,
)
from app.features.content_enrichment.service import (
    ContentEnrichmentError,
    get_content_enrichment_status as get_content_enrichment_status_service,
    run_content_enrichment as run_content_enrichment_service,
)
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


@router.post("/run", response_model=ApiSuccessResponse[ContentEnrichmentRunResponse])
def run_content_enrichment(payload: ContentEnrichmentRunRequest):
    try:
        return success_response(
            run_content_enrichment_service(payload),
            message="Content enrichment batch berhasil diproses.",
        )
    except LlmClientError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ContentEnrichmentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
