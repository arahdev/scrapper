from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status

from app.features.analytics import engagement_service, repository
from app.features.analytics.schemas import AnalyticsFilters, AnalyticsQuery

DEFAULT_RANGE_DAYS = 7
MAX_RANGE_DAYS = 90
MAX_PAGE_SIZE = 100


def resolve_filters(query: AnalyticsQuery) -> AnalyticsFilters:
    today = datetime.now(UTC).date()
    date_to = query.date_to or today
    date_from = query.date_from or (date_to - timedelta(days=DEFAULT_RANGE_DAYS - 1))
    if date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="date_from tidak boleh lebih besar dari date_to.",
        )
    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Rentang tanggal maksimum {MAX_RANGE_DAYS} hari.",
        )
    return repository.build_filters(
        date_from=date_from,
        date_to=date_to,
        platform=query.platform,
        topic=query.topic,
        entity=query.entity,
        location=query.location,
        search=query.search,
    )


def get_overview(query: AnalyticsQuery) -> dict[str, Any]:
    return repository.get_overview(resolve_filters(query))


def get_public_landing_summary(query: AnalyticsQuery) -> dict[str, Any]:
    return repository.get_public_landing_summary(resolve_filters(query))


def get_topics(query: AnalyticsQuery, *, page: int, page_size: int) -> dict[str, Any]:
    return _paginated(repository.get_breakdown, resolve_filters(query), "topics", page=page, page_size=page_size)


def get_entities(query: AnalyticsQuery, *, page: int, page_size: int) -> dict[str, Any]:
    return _paginated(repository.get_breakdown, resolve_filters(query), "entities", page=page, page_size=page_size)


def get_locations(query: AnalyticsQuery, *, page: int, page_size: int) -> dict[str, Any]:
    return _paginated(repository.get_breakdown, resolve_filters(query), "locations", page=page, page_size=page_size)


def get_sources(query: AnalyticsQuery, *, page: int, page_size: int) -> dict[str, Any]:
    filters = resolve_filters(query)
    normalized_page, normalized_page_size, offset = _pagination(page, page_size)
    response = repository.get_sources(filters, limit=normalized_page_size, offset=offset)
    return {**response, "page": normalized_page, "page_size": normalized_page_size}


def get_engagement(query: AnalyticsQuery) -> dict[str, Any]:
    return engagement_service.get_time_series(resolve_filters(query))


def get_top_topics(query: AnalyticsQuery, *, limit: int) -> dict[str, Any]:
    safe_limit = max(1, min(limit, MAX_PAGE_SIZE))
    return repository.get_top_topics(resolve_filters(query), limit=safe_limit)


def get_topic_detail(query: AnalyticsQuery, *, topic: str, subtopic_limit: int) -> dict[str, Any]:
    safe_limit = max(1, min(subtopic_limit, MAX_PAGE_SIZE))
    return repository.get_topic_detail(resolve_filters(query), topic=topic, subtopic_limit=safe_limit)


def _paginated(fetcher: Any, filters: AnalyticsFilters, dimension: str, *, page: int, page_size: int) -> dict[str, Any]:
    normalized_page, normalized_page_size, offset = _pagination(page, page_size)
    response = fetcher(filters, dimension, limit=normalized_page_size, offset=offset)
    return {**response, "page": normalized_page, "page_size": normalized_page_size}


def _pagination(page: int, page_size: int) -> tuple[int, int, int]:
    normalized_page = max(page, 1)
    normalized_page_size = min(max(page_size, 1), MAX_PAGE_SIZE)
    offset = (normalized_page - 1) * normalized_page_size
    return normalized_page, normalized_page_size, offset
