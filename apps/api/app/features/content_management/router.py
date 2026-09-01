from __future__ import annotations

from datetime import date
from urllib import error, request
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.features.content_management.repository import SocialContentNotFoundError
from app.features.content_management.schemas import (
    SkipReason,
    SocialContentCommentAnalysisResponse,
    SocialContentCommentListResponse,
    SocialContentManagementDetail,
    SocialContentManagementFilters,
    SocialContentManagementListResponse,
)
from app.features.content_management.service import (
    get_social_content_comment_analysis,
    get_social_content_comment_word_cloud_svg,
    get_social_content_detail,
    list_social_content_comments,
    list_social_contents,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response
from app.services.media_storage import read_public_media_object

router = APIRouter(prefix="/content-management", tags=["content-management"], responses=STANDARD_ERROR_RESPONSES)
public_router = APIRouter(
    prefix="/public/content-management",
    tags=["public-content-management"],
    responses=STANDARD_ERROR_RESPONSES,
)


def _fetch_remote_media(source_url: str) -> Response:
    parsed = urlparse(source_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="URL media tidak valid.")

    req = request.Request(
        source_url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://www.instagram.com/",
        },
    )
    try:
        with request.urlopen(req, timeout=20) as remote_response:
            content = remote_response.read()
            content_type = remote_response.headers.get("Content-Type", "image/jpeg")
            return Response(
                content=content,
                media_type=content_type,
                headers={"Cache-Control": "public, max-age=3600"},
            )
    except error.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Gagal mengambil media: HTTP {exc.code}") from exc
    except error.URLError as exc:
        raise HTTPException(status_code=502, detail=f"Gagal mengambil media: {exc.reason}") from exc


def _fetch_stored_media(object_path: str) -> Response:
    try:
        content, content_type = read_public_media_object(object_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Media tidak ditemukan.") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gagal mengambil media dari storage: {exc}") from exc

    return Response(
        content=content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@public_router.get("/media")
def proxy_content_media(url: str):
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return _fetch_stored_media(url)
    return _fetch_remote_media(url)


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
    comment_crawl_enabled: bool | None = None,
    main_entity: str | None = Query(default=None, max_length=180),
    location: str | None = Query(default=None, max_length=180),
    keyword: str | None = Query(default=None, max_length=200),
    author_username: str | None = Query(default=None, max_length=255),
):
    filters = SocialContentManagementFilters(
        platform=platform,
        published_from=published_from,
        published_to=published_to,
        should_enrich=should_enrich,
        skip_reason=skip_reason,
        primary_topic=primary_topic,
        subtopic=subtopic,
        comment_crawl_enabled=comment_crawl_enabled,
        main_entity=main_entity,
        location=location,
        keyword=keyword,
        author_username=author_username,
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


@router.get("/contents/{content_id}/comments", response_model=ApiSuccessResponse[SocialContentCommentListResponse])
def list_content_comments(
    content_id: int,
    platform: PlatformName = "instagram",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    cluster_label: int | None = None,
):
    try:
        return success_response(
            list_social_content_comments(
                content_id,
                SocialContentManagementFilters(platform=platform),
                page=page,
                page_size=page_size,
                cluster_label=cluster_label,
            ),
            message="Daftar komentar konten berhasil diambil.",
        )
    except SocialContentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/contents/{content_id}/comment-analysis",
    response_model=ApiSuccessResponse[SocialContentCommentAnalysisResponse],
)
def get_content_comment_analysis(
    content_id: int,
    platform: PlatformName = "instagram",
):
    try:
        return success_response(
            get_social_content_comment_analysis(
                content_id,
                SocialContentManagementFilters(platform=platform),
            ),
            message="Analisis komentar konten berhasil diambil.",
        )
    except SocialContentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/contents/{content_id}/comment-wordcloud.svg", response_class=Response)
def get_content_comment_word_cloud_svg(
    content_id: int,
    platform: PlatformName = "instagram",
):
    try:
        svg = get_social_content_comment_word_cloud_svg(
            content_id,
            SocialContentManagementFilters(platform=platform),
        )
    except SocialContentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if svg is None:
        return Response(status_code=204)
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, max-age=300"},
    )
