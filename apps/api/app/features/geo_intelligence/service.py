from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException, status

from app.features.geo_intelligence import repository

MAX_REGION_LIMIT = 100
MAX_POINT_LIMIT = 2000
MAX_CONTENT_PAGE_SIZE = 100


def build_filters(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    platform: str | None = None,
    primary_topic: str | None = None,
    subtopic: str | None = None,
    issue_id: int | None = None,
) -> repository.GeoIntelligenceFilterParams:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date tidak boleh lebih besar dari end_date.",
        )
    return repository.build_filters(
        start_date=start_date,
        end_date=end_date,
        platform=platform,
        primary_topic=primary_topic,
        subtopic=subtopic,
        issue_id=issue_id,
    )


def get_summary(filters: repository.GeoIntelligenceFilterParams) -> dict[str, Any]:
    summary = repository.get_summary(filters)
    return {**summary, "filters": _filters_payload(filters)}


def list_regions(
    filters: repository.GeoIntelligenceFilterParams,
    *,
    level: str,
    limit: int,
) -> dict[str, Any]:
    safe_limit = min(max(limit, 1), MAX_REGION_LIMIT)
    return {
        "filters": _filters_payload(filters),
        "level": level,
        "items": repository.list_regions(filters, level=level, limit=safe_limit),
    }


def list_points(
    filters: repository.GeoIntelligenceFilterParams,
    *,
    limit: int,
    north: float | None = None,
    south: float | None = None,
    east: float | None = None,
    west: float | None = None,
) -> dict[str, Any]:
    _validate_bbox(north=north, south=south, east=east, west=west)
    safe_limit = min(max(limit, 1), MAX_POINT_LIMIT)
    return {
        "filters": _filters_payload(filters),
        "items": repository.list_points(
            filters,
            limit=safe_limit,
            north=north,
            south=south,
            east=east,
            west=west,
        ),
        "limit": safe_limit,
    }


def list_contents(
    filters: repository.GeoIntelligenceFilterParams,
    *,
    level: str,
    region_code: str,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    safe_page = max(page, 1)
    safe_page_size = min(max(page_size, 1), MAX_CONTENT_PAGE_SIZE)
    clean_region_code = region_code.strip()
    if not clean_region_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="region_code wajib diisi.",
        )
    return {
        "filters": _filters_payload(filters),
        "level": level,
        "region_code": clean_region_code,
        **repository.list_contents(
            filters,
            level=level,
            region_code=clean_region_code,
            page=safe_page,
            page_size=safe_page_size,
        ),
    }


def list_region_issues(
    filters: repository.GeoIntelligenceFilterParams,
    *,
    level: str,
    region_code: str,
    page_size: int,
) -> dict[str, Any]:
    payload = list_contents(
        filters,
        level=level,
        region_code=region_code,
        page=1,
        page_size=page_size,
    )
    items = _aggregate_region_issues(payload.get("items", []))
    return {
        "filters": payload["filters"],
        "level": payload["level"],
        "region_code": payload["region_code"],
        "items": items,
        "total_items": len(items),
    }


def _filters_payload(filters: repository.GeoIntelligenceFilterParams) -> dict[str, object]:
    return {
        "start_date": filters.start_date,
        "end_date": filters.end_date,
        "platform": filters.platform,
        "primary_topic": filters.primary_topic,
        "subtopic": filters.subtopic,
        "issue_id": filters.issue_id,
    }


def _aggregate_region_issues(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    aggregated: dict[int, dict[str, Any]] = {}
    for item in items:
        issue_id = item.get("issue_id")
        if issue_id is None:
            continue
        published_at = item.get("published_at") or _now()
        current = aggregated.setdefault(
            int(issue_id),
            {
                "id": int(issue_id),
                "issue_name": item.get("issue_name") or f"Issue #{issue_id}",
                "issue_scope": item.get("issue_scope") or "REGIONAL",
                "primary_topic": item.get("primary_topic") or "Uncategorized",
                "subtopic": item.get("subtopic"),
                "status": item.get("issue_status") or "ACTIVE",
                "content_count": 0,
                "first_seen_at": published_at,
                "last_seen_at": published_at,
                "event_type": None,
                "main_entity": item.get("main_entity"),
                "related_entities": [],
                "location": item.get("location"),
                "primary_location": item.get("location"),
                "locations": [item["location"]] if item.get("location") else [],
                "event_date": item.get("event_date"),
                "event_start_date": None,
                "event_end_date": None,
                "canonical_event_summary": item.get("main_event"),
                "member_count": 0,
                "merged_into_issue_id": None,
            },
        )
        current["content_count"] += 1
        current["member_count"] += 1
        if published_at < current["first_seen_at"]:
            current["first_seen_at"] = published_at
        if published_at > current["last_seen_at"]:
            current["last_seen_at"] = published_at
    return sorted(aggregated.values(), key=lambda issue: issue["content_count"], reverse=True)


def _now() -> datetime:
    return datetime.now(UTC)


def _validate_bbox(
    *,
    north: float | None,
    south: float | None,
    east: float | None,
    west: float | None,
) -> None:
    bbox_values = [north, south, east, west]
    if all(value is None for value in bbox_values):
        return
    if any(value is None for value in bbox_values):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="north, south, east, dan west harus dikirim bersama.",
        )
    assert north is not None and south is not None and east is not None and west is not None
    if north < south:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="north tidak boleh lebih kecil dari south.",
        )
    if east < west:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="east tidak boleh lebih kecil dari west.",
        )
