from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.features.content_management.repository import SocialContentNotFoundError
from app.features.content_management.schemas import (
    SkipReason,
    SocialContentManagementDetail,
    SocialContentManagementFilters,
    SocialContentManagementListResponse,
)
from app.features.content_management.service import get_social_content_detail, list_social_contents
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(prefix="/content-management", tags=["content-management"], responses=STANDARD_ERROR_RESPONSES)


@router.get("/contents", response_model=ApiSuccessResponse[SocialContentManagementListResponse])
def list_contents(
    platform: PlatformName = "instagram",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    published_from: date | None = None,
    published_to: date | None = None,
    should_enrich: bool | None = None,
    skip_reason: SkipReason | None = None,
    primary_topic: str | None = Query(default=None, max_length=60),
    subtopic: str | None = Query(default=None, max_length=60),
    keyword: str | None = Query(default=None, max_length=200),
):
    filters = SocialContentManagementFilters(
        platform=platform,
        published_from=published_from,
        published_to=published_to,
        should_enrich=should_enrich,
        skip_reason=skip_reason,
        primary_topic=primary_topic,
        subtopic=subtopic,
        keyword=keyword,
    )
    return success_response(
        list_social_contents(filters, page=page, page_size=page_size),
        message="Daftar konten berhasil diambil.",
    )


@router.get("/contents/{content_id}", response_model=ApiSuccessResponse[SocialContentManagementDetail])
def get_content(
    content_id: int,
    platform: PlatformName = "instagram",
):
    try:
        return success_response(
            get_social_content_detail(content_id, SocialContentManagementFilters(platform=platform)),
            message="Detail konten berhasil diambil.",
        )
    except SocialContentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
