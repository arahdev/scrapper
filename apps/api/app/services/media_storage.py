from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from io import BytesIO
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, UnidentifiedImageError
from urllib3 import PoolManager, Timeout

from app.config import settings
from app.features.shared.platforms import PlatformName

logger = logging.getLogger(__name__)

_client: Any | None = None
_bucket_ready = False

ALLOWED_PUBLIC_MEDIA_PREFIXES = (
    "social_contents/",
    "social_target_accounts/",
)


@dataclass(frozen=True)
class StoredMedia:
    object_path: str
    content_type: str
    width: int
    height: int
    size_bytes: int


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _media_url_is_downloadable(url: str) -> bool:
    return url.startswith(("http://", "https://"))


def _minio_dependencies() -> tuple[Any, type[Exception]]:
    try:
        from minio import Minio
        from minio.error import S3Error
    except ImportError as exc:
        raise RuntimeError(
            "Package 'minio' belum terpasang. Install dependency API atau set MEDIA_USE_MINIO=false "
            "untuk flow yang tidak membutuhkan MinIO."
        ) from exc
    return Minio, S3Error


def is_allowed_public_media_object_path(object_path: str) -> bool:
    normalized = _clean(object_path).lstrip("/")
    if not normalized or ".." in normalized.split("/"):
        return False
    return normalized.startswith(ALLOWED_PUBLIC_MEDIA_PREFIXES)


def _object_path(
    *,
    platform: PlatformName,
    target_account_id: int | None,
    shortcode: str,
) -> str:
    account_part = str(target_account_id) if target_account_id is not None else "unknown-target"
    return f"social_contents/{platform}/{account_part}/{shortcode}.jpg"


def _target_profile_picture_object_path(
    *,
    platform: PlatformName,
    target_account_id: int,
) -> str:
    return f"social_target_accounts/{platform}/{target_account_id}/profile_picture.jpg"


def _minio_client() -> Any:
    global _client
    if _client is None:
        Minio, _S3Error = _minio_dependencies()
        _client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
            http_client=PoolManager(
                timeout=Timeout(
                    connect=settings.media_download_timeout_seconds,
                    read=settings.media_download_timeout_seconds,
                )
            ),
        )
    return _client


def _ensure_bucket() -> None:
    global _bucket_ready
    if _bucket_ready:
        return
    _Minio, S3Error = _minio_dependencies()
    client = _minio_client()
    if not client.bucket_exists(settings.minio_bucket):
        try:
            client.make_bucket(settings.minio_bucket)
            logger.info("Created MinIO bucket for social content media: %s", settings.minio_bucket)
        except S3Error as exc:
            if exc.code not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
                raise
    _bucket_ready = True


def _existing_object_path(object_path: str) -> str | None:
    _Minio, S3Error = _minio_dependencies()
    try:
        _ensure_bucket()
        _minio_client().stat_object(settings.minio_bucket, object_path)
        return object_path
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchObject", "NotFound"}:
            return None
        logger.warning("Failed checking MinIO object %s: %s", object_path, exc)
        return None
    except Exception as exc:
        logger.warning("Failed checking MinIO object %s: %s", object_path, exc)
        return None


def _download(url: str) -> bytes | None:
    request = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0 Safari/537.36"
            ),
            "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
            "Referer": "https://www.instagram.com/",
        },
    )
    attempts = settings.media_download_max_retries + 1
    for attempt in range(1, attempts + 1):
        try:
            with urlopen(request, timeout=settings.media_download_timeout_seconds) as response:
                status = getattr(response, "status", 200)
                if status == 403:
                    logger.warning("Instagram CDN media URL returned 403, likely expired.")
                    return None
                if status >= 400:
                    logger.warning("Instagram CDN media URL returned HTTP %s.", status)
                    return None
                return response.read()
        except HTTPError as exc:
            if exc.code == 403:
                logger.warning("Instagram CDN media URL returned 403, likely expired.")
                return None
            if 400 <= exc.code < 500:
                logger.warning("Instagram CDN media URL returned HTTP %s.", exc.code)
                return None
            logger.warning(
                "Media download attempt %s/%s failed with HTTP %s.",
                attempt,
                attempts,
                exc.code,
            )
        except (TimeoutError, URLError) as exc:
            logger.warning("Media download attempt %s/%s failed: %s", attempt, attempts, exc)
        if attempt < attempts:
            time.sleep(min(2 ** (attempt - 1), 5))
    return None


def _resize_image(raw: bytes) -> tuple[bytes, int, int] | None:
    try:
        with Image.open(BytesIO(raw)) as image:
            image.load()
            image = image.convert("RGB")
            image.thumbnail(
                (settings.media_image_max_dimension, settings.media_image_max_dimension),
                Image.Resampling.LANCZOS,
            )
            output = BytesIO()
            image.save(output, format="JPEG", quality=settings.media_image_quality, optimize=True)
            return output.getvalue(), image.width, image.height
    except (UnidentifiedImageError, OSError) as exc:
        logger.warning("Downloaded media is not a supported image: %s", exc)
        return None


def _upload_with_retry(object_path: str, data: bytes) -> bool:
    attempts = settings.media_download_max_retries + 1
    for attempt in range(1, attempts + 1):
        try:
            _ensure_bucket()
            _minio_client().put_object(
                settings.minio_bucket,
                object_path,
                BytesIO(data),
                length=len(data),
                content_type="image/jpeg",
            )
            return True
        except Exception as exc:
            logger.warning(
                "MinIO upload attempt %s/%s failed for %s: %s",
                attempt,
                attempts,
                object_path,
                exc,
            )
            if attempt < attempts:
                time.sleep(min(2 ** (attempt - 1), 5))
    return False


def read_public_media_object(object_path: str) -> tuple[bytes, str]:
    normalized = _clean(object_path).lstrip("/")
    if not is_allowed_public_media_object_path(normalized):
        raise ValueError("Object path media tidak valid.")

    _Minio, S3Error = _minio_dependencies()
    response = None
    try:
        response = _minio_client().get_object(settings.minio_bucket, normalized)
        content = response.read()
        content_type = response.headers.get("content-type") or "image/jpeg"
        return content, content_type
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchObject", "NotFound"}:
            raise FileNotFoundError(normalized) from exc
        raise
    finally:
        if response is not None:
            response.close()
            response.release_conn()


def _store_instagram_image(
    *,
    source_url: str,
    object_path: str,
    log_context: str,
    reuse_existing: bool,
) -> str | None:
    if not settings.media_use_minio:
        logger.info("Skipping Instagram media storage for %s because MEDIA_USE_MINIO=false.", log_context)
        return None
    if not _media_url_is_downloadable(source_url):
        return source_url

    if reuse_existing:
        existing_path = _existing_object_path(object_path)
        if existing_path:
            return existing_path

    raw = _download(source_url)
    if raw is None:
        logger.warning("Skipping %s storage because media download failed.", log_context)
        return None
    resized = _resize_image(raw)
    if resized is None:
        logger.warning("Skipping %s storage because media resize failed.", log_context)
        return None
    resized_data, width, height = resized
    if not _upload_with_retry(object_path, resized_data):
        logger.warning("Skipping %s storage because MinIO upload failed.", log_context)
        return None

    stored = StoredMedia(
        object_path=object_path,
        content_type="image/jpeg",
        width=width,
        height=height,
        size_bytes=len(resized_data),
    )
    logger.info(
        "Stored Instagram media to MinIO: context=%s path=%s width=%s height=%s size=%s",
        log_context,
        stored.object_path,
        stored.width,
        stored.height,
        stored.size_bytes,
    )
    return stored.object_path


def store_instagram_media_for_content(
    *,
    platform: PlatformName,
    target_account_id: int | None,
    shortcode: str | None,
    media_url: str | None,
) -> str | None:
    source_url = _clean(media_url)
    normalized_shortcode = _clean(shortcode)
    if platform != "instagram" or not source_url or not normalized_shortcode:
        return None

    object_path = _object_path(
        platform=platform,
        target_account_id=target_account_id,
        shortcode=normalized_shortcode,
    )
    return _store_instagram_image(
        source_url=source_url,
        object_path=object_path,
        log_context="social_contents.media_url",
        reuse_existing=True,
    )


def store_instagram_profile_picture_for_target(
    *,
    platform: PlatformName,
    target_account_id: int,
    profile_picture_url: str | None,
) -> str | None:
    source_url = _clean(profile_picture_url)
    if platform != "instagram" or not source_url:
        return None
    object_path = _target_profile_picture_object_path(
        platform=platform,
        target_account_id=target_account_id,
    )
    return _store_instagram_image(
        source_url=source_url,
        object_path=object_path,
        log_context="social_target_accounts.profile_picture_url",
        reuse_existing=False,
    )
