from __future__ import annotations

from app.config import settings
from app.features.analytics import repository
from app.features.analytics.schemas import CommentAnalyticsSummary
from app.features.content_management.comment_word_cloud import build_comment_word_cloud_svg

DEFAULT_REPRESENTATIVE_LIMIT = 5


def get_issue_comments(
    *,
    issue_id: int,
    platform: str,
    assignment_version: str | None = None,
    representative_limit: int = DEFAULT_REPRESENTATIVE_LIMIT,
) -> CommentAnalyticsSummary:
    payload = repository.get_issue_comment_analytics(
        issue_id=issue_id,
        platform=platform,
        assignment_version=assignment_version or settings.issue_detection_assignment_version,
        representative_limit=_safe_limit(representative_limit),
    )
    return CommentAnalyticsSummary(
        available=True,
        status="available",
        issue_id=issue_id,
        **payload,
    )


def get_issue_comment_word_cloud_svg(
    *,
    issue_id: int,
    platform: str,
    assignment_version: str | None = None,
) -> str | None:
    frequencies = repository.get_issue_comment_word_cloud(
        issue_id=issue_id,
        platform=platform,
        assignment_version=assignment_version or settings.issue_detection_assignment_version,
        limit=40,
    )
    return build_comment_word_cloud_svg(frequencies)


def get_content_comments(
    *,
    content_id: int,
    platform: str,
    representative_limit: int = DEFAULT_REPRESENTATIVE_LIMIT,
) -> CommentAnalyticsSummary:
    payload = repository.get_content_comment_analytics(
        content_id=content_id,
        platform=platform,
        representative_limit=_safe_limit(representative_limit),
    )
    return CommentAnalyticsSummary(
        available=True,
        status="available",
        content_id=content_id,
        **payload,
    )


def _safe_limit(value: int) -> int:
    return min(max(int(value), 1), 20)
