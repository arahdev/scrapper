from __future__ import annotations

from urllib import error, request
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from psycopg.errors import UniqueViolation

from app.features.targets.schemas import (
    SocialTargetAccountCreateRequest,
    SocialTargetAccountListResponse,
    SocialTargetAccountProfileSyncRequest,
    SocialTargetAccountProfileSyncResponse,
    SocialTargetAccountResponse,
    SocialTargetAccountUpdateRequest,
)
from app.features.targets.service import (
    create_target_account,
    delete_target_account,
    list_target_accounts,
    sync_target_profiles,
    update_target_account as update_target_account_service,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import created_response, success_response
from app.services.media_storage import read_public_media_object

router = APIRouter(
    prefix="/social-target-accounts",
    tags=["social-target-accounts"],
    responses=STANDARD_ERROR_RESPONSES,
)
public_router = APIRouter(
    prefix="/public/social-target-accounts",
    tags=["public-social-target-accounts"],
    responses=STANDARD_ERROR_RESPONSES,
)


def _fetch_remote_profile_image(source_url: str) -> Response:
    parsed = urlparse(source_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="URL gambar tidak valid.")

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
        raise HTTPException(status_code=502, detail=f"Gagal mengambil gambar profile: HTTP {exc.code}") from exc
    except error.URLError as exc:
        raise HTTPException(status_code=502, detail=f"Gagal mengambil gambar profile: {exc.reason}") from exc


def _fetch_stored_profile_image(object_path: str) -> Response:
    try:
        content, content_type = read_public_media_object(object_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Gambar profile tidak ditemukan.") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gagal mengambil gambar profile dari storage: {exc}") from exc

    return Response(
        content=content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("", response_model=ApiSuccessResponse[SocialTargetAccountListResponse])
def list_target_accounts_route(
    platform: PlatformName = "instagram",
    include_inactive: bool = False,
):
    try:
        return success_response(
            SocialTargetAccountListResponse(
                items=list_target_accounts(platform, include_inactive=include_inactive)
            ),
            message="Daftar target account berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@public_router.get("/profile-image")
def proxy_target_profile_image(url: str):
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return _fetch_stored_profile_image(url)
    return _fetch_remote_profile_image(url)


@router.post("", response_model=ApiSuccessResponse[SocialTargetAccountResponse], status_code=201)
def create_target_account_route(
    payload: SocialTargetAccountCreateRequest,
):
    try:
        return created_response(
            create_target_account(payload),
            message="Target account berhasil dibuat.",
        )
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Target account sudah terdaftar") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{target_account_id}", response_model=ApiSuccessResponse[dict[str, bool]])
def remove_target_account(
    target_account_id: int,
    platform: PlatformName = "instagram",
) -> object:
    try:
        deleted = delete_target_account(target_account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social target account not found")
    return success_response({"deleted": True}, message="Target account berhasil dihapus.")


@router.patch("/{target_account_id}", response_model=ApiSuccessResponse[SocialTargetAccountResponse])
def update_target_account(
    target_account_id: int,
    payload: SocialTargetAccountUpdateRequest,
    platform: PlatformName = "instagram",
):
    try:
        updated = update_target_account_service(target_account_id, payload, platform=platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Target account sudah terdaftar") from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Social target account not found")
    return success_response(updated, message="Target account berhasil diperbarui.")


@router.post("/sync-profile", response_model=ApiSuccessResponse[SocialTargetAccountProfileSyncResponse])
def sync_target_profiles_route(payload: SocialTargetAccountProfileSyncRequest):
    try:
        result = sync_target_profiles(payload)
    except ValueError as exc:
        detail = str(exc)
        if detail in {"Social extraction config not found"}:
            raise HTTPException(status_code=404, detail=detail) from exc
        if detail.startswith("Session untuk social account ini tidak valid:"):
            raise HTTPException(status_code=409, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    return success_response(result, message="Sinkronisasi profile target selesai.")
