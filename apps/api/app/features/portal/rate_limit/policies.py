from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from app.config import Settings, settings


@dataclass(frozen=True)
class PortalRateLimitPolicy:
    tier: str
    limit: int
    window_seconds: int


PORTAL_RATE_LIMIT_WINDOW_SECONDS = 60

PORTAL_RATE_LIMIT_ENDPOINT_TIERS: dict[str, str] = {
    "/portal/contents/{content_id}/comment-analysis": "comment_analysis",
    "/portal/issues/{issue_id}/comment-wordcloud.svg": "wordcloud",
    "/portal/contents/{content_id}/comment-wordcloud.svg": "wordcloud",
    "/portal/issues/{issue_id}/comments": "comments",
    "/portal/contents/{content_id}/comments": "comments",
    "/portal/comment-coverage": "comments",
    "/portal/issues/{issue_id}/audience": "audience",
    "/portal/issues/{issue_id}/conversation": "audience",
    "/portal/issues/{issue_id}/geographic": "geographic_summary",
    "/portal/geo/summary": "geographic_summary",
    "/portal/geo/regions": "geographic_summary",
    "/portal/geo/regions/{region_code}": "geographic_summary",
    "/portal/geo/regions/{region_code}/contents": "geographic_summary",
    "/portal/geo/regions/{region_code}/issues": "geographic_summary",
    "/portal/geo/growth": "geographic_summary",
    "/portal/geo/points": "geo_points",
}


def normalized_endpoint_from_request(request: Request) -> str:
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    return str(route_path or request.url.path)


def tier_for_endpoint(normalized_endpoint: str) -> str:
    return PORTAL_RATE_LIMIT_ENDPOINT_TIERS.get(normalized_endpoint, "default")


def policy_for_endpoint(
    normalized_endpoint: str,
    *,
    app_settings: Settings = settings,
) -> PortalRateLimitPolicy:
    tier = tier_for_endpoint(normalized_endpoint)
    return PortalRateLimitPolicy(
        tier=tier,
        limit=_limit_for_tier(tier, app_settings=app_settings),
        window_seconds=PORTAL_RATE_LIMIT_WINDOW_SECONDS,
    )


def _limit_for_tier(tier: str, *, app_settings: Settings) -> int:
    limits = {
        "comments": app_settings.portal_rate_limit_comments_per_minute,
        "audience": app_settings.portal_rate_limit_audience_per_minute,
        "geographic_summary": app_settings.portal_rate_limit_geographic_summary_per_minute,
        "geo_points": app_settings.portal_rate_limit_geo_points_per_minute,
        "wordcloud": app_settings.portal_rate_limit_wordcloud_per_minute,
        "comment_analysis": app_settings.portal_rate_limit_comment_analysis_per_minute,
    }
    return limits.get(tier, app_settings.portal_rate_limit_default_per_minute)

