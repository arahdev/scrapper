from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.features.extraction_configs.schemas import (
    ExtractionConfigCreateRequest,
    ExtractionConfigListResponse,
    ExtractionConfigResponse,
)
from app.features.extraction_configs.service import create_config, list_configs, list_field_options, remove_config, update_config
from app.features.shared.extraction_fields import ExtractionFieldOptionListResponse
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import created_response, success_response

router = APIRouter(
    prefix="/social-extraction-configs",
    tags=["social-extraction-configs"],
    responses=STANDARD_ERROR_RESPONSES,
)


@router.get("", response_model=ApiSuccessResponse[ExtractionConfigListResponse])
def list_configs_route(platform: PlatformName = "instagram"):
    try:
        return success_response(
            ExtractionConfigListResponse(items=list_configs(platform)),
            message="Daftar extraction config berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/field-options", response_model=ApiSuccessResponse[ExtractionFieldOptionListResponse])
def list_field_options_route(platform: PlatformName = "instagram"):
    try:
        return success_response(
            list_field_options(platform),
            message="Opsi field extraction berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=ApiSuccessResponse[ExtractionConfigResponse], status_code=201)
def create_config_route(payload: ExtractionConfigCreateRequest):
    try:
        return created_response(
            create_config(payload),
            message="Extraction config berhasil dibuat.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{config_id}", response_model=ApiSuccessResponse[ExtractionConfigResponse])
def update_config_route(
    config_id: UUID,
    payload: ExtractionConfigCreateRequest,
) -> ExtractionConfigResponse:
    try:
        updated = update_config(config_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Social extraction config not found")
    return success_response(updated, message="Extraction config berhasil diperbarui.")


@router.delete("/{config_id}", response_model=ApiSuccessResponse[dict[str, bool]])
def remove_config_route(config_id: UUID, platform: PlatformName = "instagram"):
    try:
        deleted = remove_config(config_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social extraction config not found")
    return success_response({"deleted": True}, message="Extraction config berhasil dihapus.")
