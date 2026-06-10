from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.schemas.platforms import PlatformName
from app.schemas.extraction_configs import (
    ExtractionConfigCreateRequest,
    ExtractionConfigListResponse,
    ExtractionConfigResponse,
)
from app.services.extraction_config_store import (
    create_extraction_config,
    delete_extraction_config,
    list_extraction_configs,
)

router = APIRouter(prefix="/instagram-extraction-configs", tags=["instagram-extraction-configs"])


@router.get("", response_model=ExtractionConfigListResponse)
def list_configs(platform: PlatformName = "instagram") -> ExtractionConfigListResponse:
    return ExtractionConfigListResponse(items=list_extraction_configs(platform))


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


@router.delete("/{config_id}")
def remove_config(config_id: UUID, platform: PlatformName = "instagram") -> dict[str, bool]:
    deleted = delete_extraction_config(config_id, platform)
    if not deleted:
        raise HTTPException(status_code=404, detail="Instagram extraction config not found")
    return {"deleted": True}
