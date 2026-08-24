from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable, Protocol

from app.features.geo_normalizer.models import GeoStatus, NormalizedGeoResult
from app.geo.map_coordinates import CoordinateResolver, apply_map_coordinate, resolve_payload_map_coordinate

NORMALIZER_VERSION = "geo-normalizer-v1"
ERROR_STATUS = "ERROR"

logger = logging.getLogger(__name__)


class LocationNormalizer(Protocol):
    def normalize_location(
        self,
        raw_location: str,
        *,
        location_context: str | None = None,
        account_geo_context: object | None = None,
    ) -> NormalizedGeoResult:
        ...


@dataclass(frozen=True)
class GeoNormalizationCandidate:
    social_content_id: int
    content_enrichment_id: int
    location_raw: str
    location_context: str | None = None
    account_geo_context: object | None = None


@dataclass(frozen=True)
class GeoNormalizationSummary:
    selected: int
    processed: int
    saved: int
    skipped: int
    failed: int
    dry_run: bool = False


SavePayload = Callable[[dict[str, Any]], None]


def normalize_candidate(
    candidate: GeoNormalizationCandidate,
    normalizer: LocationNormalizer,
) -> NormalizedGeoResult:
    return normalizer.normalize_location(
        candidate.location_raw,
        location_context=candidate.location_context,
        account_geo_context=candidate.account_geo_context,
    )


def payload_from_result(
    candidate: GeoNormalizationCandidate,
    result: NormalizedGeoResult,
    *,
    normalizer_version: str = NORMALIZER_VERSION,
    processed_at: datetime | None = None,
    coordinate_resolver: CoordinateResolver | None = None,
) -> dict[str, Any]:
    status = _status_value(result.status)
    is_primary_matched = status == GeoStatus.MATCHED.value
    payload = {
        "social_content_id": candidate.social_content_id,
        "content_enrichment_id": candidate.content_enrichment_id,
        "location_raw": candidate.location_raw,
        "location_context": candidate.location_context,
        "account_geo_context": candidate.account_geo_context,
        "geo_type": _status_value(result.geo_type),
        "status": status,
        "canonical_name": _canonical_name(result) if is_primary_matched else None,
        "geo_reference_id": _geo_reference_id(result) if is_primary_matched else None,
        "country": result.country,
        "province_code": result.province_code,
        "province": result.province,
        "regency_code": result.regency_code,
        "regency": result.regency,
        "district_code": result.district_code,
        "district": result.district,
        "village_code": result.village_code,
        "village": result.village,
        "latitude": result.latitude if is_primary_matched else None,
        "longitude": result.longitude if is_primary_matched else None,
        "match_method": result.match_method,
        "match_score": result.confidence,
        "normalizer_version": normalizer_version,
        "error_message": None,
        "processed_at": processed_at or datetime.now(UTC),
        "map_resolution": None,
        "coordinate_source": None,
        "coordinate_accuracy": None,
    }
    return apply_map_coordinate(
        payload,
        resolve_payload_map_coordinate(payload, coordinate_resolver),
    )


def error_payload(
    candidate: GeoNormalizationCandidate,
    exc: Exception,
    *,
    normalizer_version: str = NORMALIZER_VERSION,
    processed_at: datetime | None = None,
) -> dict[str, Any]:
    return {
        "social_content_id": candidate.social_content_id,
        "content_enrichment_id": candidate.content_enrichment_id,
        "location_raw": candidate.location_raw,
        "location_context": candidate.location_context,
        "account_geo_context": candidate.account_geo_context,
        "geo_type": None,
        "status": ERROR_STATUS,
        "canonical_name": None,
        "geo_reference_id": None,
        "country": None,
        "province_code": None,
        "province": None,
        "regency_code": None,
        "regency": None,
        "district_code": None,
        "district": None,
        "village_code": None,
        "village": None,
        "latitude": None,
        "longitude": None,
        "match_method": None,
        "match_score": 0.0,
        "normalizer_version": normalizer_version,
        "error_message": _compact_error(exc),
        "processed_at": processed_at or datetime.now(UTC),
        "map_resolution": None,
        "coordinate_source": None,
        "coordinate_accuracy": None,
    }


def process_geo_normalization_candidates(
    candidates: list[GeoNormalizationCandidate],
    *,
    normalizer: LocationNormalizer,
    save_payload: SavePayload,
    normalizer_version: str = NORMALIZER_VERSION,
    on_normalizer_error: Callable[[], None] | None = None,
    coordinate_resolver: CoordinateResolver | None = None,
) -> GeoNormalizationSummary:
    processed = 0
    saved = 0
    skipped = 0
    failed = 0

    for candidate in candidates:
        location = candidate.location_raw.strip()
        if not location:
            skipped += 1
            continue

        started_at = time.monotonic()
        try:
            result = normalize_candidate(candidate, normalizer)
        except Exception as exc:
            failed += 1
            if on_normalizer_error is not None:
                on_normalizer_error()
            payload = error_payload(
                candidate,
                exc,
                normalizer_version=normalizer_version,
            )
            try:
                save_payload(payload)
                saved += 1
            except Exception:
                logger.exception(
                    "Geo normalization error persistence failed: social_content_id=%s enrichment_id=%s",
                    candidate.social_content_id,
                    candidate.content_enrichment_id,
                )
            logger.exception(
                "Geo normalization failed: social_content_id=%s enrichment_id=%s location=%s "
                "location_context=%s processing_time_seconds=%.3f error=%s",
                candidate.social_content_id,
                candidate.content_enrichment_id,
                candidate.location_raw,
                candidate.location_context,
                time.monotonic() - started_at,
                exc,
            )
            continue

        payload = payload_from_result(
            candidate,
            result,
            normalizer_version=normalizer_version,
            coordinate_resolver=coordinate_resolver,
        )
        save_payload(payload)
        processed += 1
        saved += 1
        _log_success(candidate, payload, time.monotonic() - started_at)

    return GeoNormalizationSummary(
        selected=len(candidates),
        processed=processed,
        saved=saved,
        skipped=skipped,
        failed=failed,
    )


def run_geo_normalization_for_content_ids(
    content_ids: list[int],
    *,
    normalizer_version: str = NORMALIZER_VERSION,
) -> GeoNormalizationSummary:
    if not content_ids:
        return GeoNormalizationSummary(selected=0, processed=0, saved=0, skipped=0, failed=0)

    from app.db import geo_reference_connection
    from app.features.geo_normalizer import GeoNormalizer
    from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository
    from app.geo.map_coordinates import PostgisCoordinateResolver
    from app.repositories.geo_normalization_repository import (
        list_geo_normalization_candidates,
        save_geo_normalization_payload,
    )

    candidates = list_geo_normalization_candidates(
        limit=len(content_ids),
        normalizer_version=normalizer_version,
        content_ids=content_ids,
        force=True,
    )
    with geo_reference_connection() as geo_connection:
        repository = PsycopgGeoReferenceRepository(connection=geo_connection)
        normalizer = GeoNormalizer(repository)
        coordinate_resolver = PostgisCoordinateResolver(geo_connection)
        return process_geo_normalization_candidates(
            candidates,
            normalizer=normalizer,
            save_payload=save_geo_normalization_payload,
            normalizer_version=normalizer_version,
            on_normalizer_error=geo_connection.rollback,
            coordinate_resolver=coordinate_resolver,
        )


def _canonical_name(result: NormalizedGeoResult) -> str | None:
    return result.matched_name or result.street or result.village or result.district or result.regency or result.province


def _geo_reference_id(result: NormalizedGeoResult) -> str | None:
    if result.matched_code:
        return result.matched_code
    if result.osm_id is not None:
        return str(result.osm_id)
    return None


def _status_value(status: object) -> str:
    value = getattr(status, "value", status)
    return str(value)


def _compact_error(exc: Exception, *, max_length: int = 2_000) -> str:
    message = " ".join(str(exc).split()) or exc.__class__.__name__
    if len(message) <= max_length:
        return message
    return f"{message[: max_length - 3]}..."


def _log_success(
    candidate: GeoNormalizationCandidate,
    payload: dict[str, Any],
    duration_seconds: float,
) -> None:
    logger.warning(
        "Geo normalization saved: social_content_id=%s enrichment_id=%s location=%s "
        "location_context=%s status=%s canonical_name=%s match_method=%s match_score=%s "
        "processing_time_seconds=%.3f",
        candidate.social_content_id,
        candidate.content_enrichment_id,
        candidate.location_raw,
        candidate.location_context,
        payload.get("status"),
        payload.get("canonical_name"),
        payload.get("match_method"),
        payload.get("match_score"),
        duration_seconds,
    )
