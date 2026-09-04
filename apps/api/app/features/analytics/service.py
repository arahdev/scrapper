from __future__ import annotations

from typing import Any

from app.config import settings
from app.features.analytics import engagement_service, repository
from app.features.analytics.schemas import AnalyticsFilters, AnalyticsQuery, TimeSeriesGranularity
from app.features.shared.date_policy import resolve_effective_date_range

DEFAULT_RANGE_DAYS = settings.portal_default_date_range_days
MAX_RANGE_DAYS = settings.portal_max_date_range_days
MAX_PAGE_SIZE = settings.portal_max_page_size


def resolve_filters(query: AnalyticsQuery) -> AnalyticsFilters:
    effective_range = resolve_effective_date_range(
        date_from=query.date_from,
        date_to=query.date_to,
        default_days=DEFAULT_RANGE_DAYS,
        max_days=MAX_RANGE_DAYS,
    )
    return repository.build_filters(
        date_from=effective_range.date_from,
        date_to=effective_range.date_to,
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


def get_engagement(
    query: AnalyticsQuery,
    *,
    granularity: TimeSeriesGranularity = "day",
) -> dict[str, Any]:
    return engagement_service.get_time_series(resolve_filters(query), granularity=granularity)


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
