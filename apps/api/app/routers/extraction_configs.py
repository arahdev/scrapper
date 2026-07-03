from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.schemas.platforms import PlatformName
from app.schemas.extraction_configs import (
    ExtractionConfigCreateRequest,
    ExtractionConfigListResponse,
    ExtractionConfigResponse,
)
from app.schemas.extraction_fields import ExtractionFieldOptionListResponse
from app.repositories.extraction_config_repository import (
    create_extraction_config,
    delete_extraction_config,
    update_extraction_config,
    list_extraction_configs,
)
from app.repositories.extraction_field_repository import list_extraction_fields
from app.repositories.platform_repository import require_social_platform

router = APIRouter(prefix="/social-extraction-configs", tags=["social-extraction-configs"])


@router.get("", response_model=ExtractionConfigListResponse)
def list_configs(platform: PlatformName = "instagram") -> ExtractionConfigListResponse:
    try:
        return ExtractionConfigListResponse(items=list_extraction_configs(platform))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/field-options", response_model=ExtractionFieldOptionListResponse)
def list_field_options(platform: PlatformName = "instagram") -> ExtractionFieldOptionListResponse:
    try:
        require_social_platform(platform)
        return ExtractionFieldOptionListResponse(items=list_extraction_fields())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=ExtractionConfigResponse)
def create_config(payload: ExtractionConfigCreateRequest) -> ExtractionConfigResponse:
    try:
        return create_extraction_config(
            platform=payload.platform,
            name=payload.name,
            extraction_mode=payload.extraction_mode,
            candidate_selector=payload.candidate_selector,
            columns=[item.model_dump() for item in payload.columns],
            next_button_selector=payload.next_button_selector,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{config_id}", response_model=ExtractionConfigResponse)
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
    return updated


@router.delete("/{config_id}")
def remove_config(config_id: UUID, platform: PlatformName = "instagram") -> dict[str, bool]:
    try:
        deleted = delete_extraction_config(config_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social extraction config not found")
    return {"deleted": True}
