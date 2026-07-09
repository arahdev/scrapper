from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.response import created_response, success_response
from app.schemas.platforms import PlatformName
from app.schemas.extraction_configs import (
    ExtractionConfigCreateRequest,
    ExtractionConfigListResponse,
    ExtractionConfigResponse,
)
from app.schemas.extraction_fields import ExtractionFieldOptionListResponse
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.repositories.extraction_config_repository import (
    create_extraction_config,
    delete_extraction_config,
    update_extraction_config,
    list_extraction_configs,
)
from app.repositories.extraction_field_repository import list_extraction_fields
from app.repositories.platform_repository import require_social_platform

router = APIRouter(
    prefix="/social-extraction-configs",
    tags=["social-extraction-configs"],
    responses=STANDARD_ERROR_RESPONSES,
)


@router.get("", response_model=ApiSuccessResponse[ExtractionConfigListResponse])
def list_configs(platform: PlatformName = "instagram"):
    try:
        return success_response(
            ExtractionConfigListResponse(items=list_extraction_configs(platform)),
            message="Daftar extraction config berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/field-options", response_model=ApiSuccessResponse[ExtractionFieldOptionListResponse])
def list_field_options(platform: PlatformName = "instagram"):
    try:
        require_social_platform(platform)
        return success_response(
            ExtractionFieldOptionListResponse(items=list_extraction_fields()),
            message="Opsi field extraction berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=ApiSuccessResponse[ExtractionConfigResponse], status_code=201)
def create_config(payload: ExtractionConfigCreateRequest):
    try:
        return created_response(
            create_extraction_config(
                platform=payload.platform,
                name=payload.name,
                extraction_mode=payload.extraction_mode,
                candidate_selector=payload.candidate_selector,
                columns=[item.model_dump() for item in payload.columns],
                next_button_selector=payload.next_button_selector,
            ),
            message="Extraction config berhasil dibuat.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{config_id}", response_model=ApiSuccessResponse[ExtractionConfigResponse])
def update_config(
    config_id: UUID,
    payload: ExtractionConfigCreateRequest,
) -> ExtractionConfigResponse:
    try:
        updated = update_extraction_config(
            config_id,
            platform=payload.platform,
            name=payload.name,
            extraction_mode=payload.extraction_mode,
            candidate_selector=payload.candidate_selector,
            columns=[item.model_dump() for item in payload.columns],
            next_button_selector=payload.next_button_selector,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Social extraction config not found")
    return success_response(updated, message="Extraction config berhasil diperbarui.")


@router.delete("/{config_id}", response_model=ApiSuccessResponse[dict[str, bool]])
def remove_config(config_id: UUID, platform: PlatformName = "instagram"):
    try:
        deleted = delete_extraction_config(config_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social extraction config not found")
    return success_response({"deleted": True}, message="Extraction config berhasil dihapus.")
