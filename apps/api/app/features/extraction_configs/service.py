from __future__ import annotations

from uuid import UUID

from app.features.extraction_configs.schemas import ExtractionConfigCreateRequest, ExtractionConfigResponse
from app.features.extraction_configs.repository import (
    create_extraction_config,
    delete_extraction_config,
    get_extraction_config,
    list_extraction_configs,
    list_extraction_fields,
    update_extraction_config,
)
from app.features.shared.extraction_fields import ExtractionFieldOptionListResponse
from app.features.shared.platforms import PlatformName
from app.repositories.platform_repository import require_social_platform


def list_configs(platform: PlatformName = "instagram"):
    return list_extraction_configs(platform)


def list_field_options(platform: PlatformName = "instagram") -> ExtractionFieldOptionListResponse:
    require_social_platform(platform)
    return ExtractionFieldOptionListResponse(items=list_extraction_fields())


def create_config(payload: ExtractionConfigCreateRequest) -> ExtractionConfigResponse:
    return create_extraction_config(
        platform=payload.platform,
        name=payload.name,
        extraction_mode=payload.extraction_mode,
        candidate_selector=payload.candidate_selector,
        columns=[item.model_dump() for item in payload.columns],
        next_button_selector=payload.next_button_selector,
    )


def update_config(config_id: UUID, payload: ExtractionConfigCreateRequest) -> ExtractionConfigResponse | None:
    return update_extraction_config(
        config_id,
        platform=payload.platform,
        name=payload.name,
        extraction_mode=payload.extraction_mode,
        candidate_selector=payload.candidate_selector,
        columns=[item.model_dump() for item in payload.columns],
        next_button_selector=payload.next_button_selector,
    )


def remove_config(config_id: UUID, platform: PlatformName = "instagram") -> bool:
    return delete_extraction_config(config_id, platform)
