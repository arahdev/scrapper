# ruff: noqa: F403,F405
"""Update lifecycle statuses for stale, cooling down, and closed issues."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

def update_issue_lifecycle(payload: IssueDetectionRunRequest | None = None) -> IssueDetectionRunResponse:
    del payload
    logger.warning(
        "Issue detection lifecycle started: cooling_down_after_hours=%s close_after_hours=%s",
        settings.issue_detection_cooling_down_after_hours,
        settings.issue_detection_close_after_hours,
    )
    result = update_issue_lifecycle_statuses(
        cooling_down_after_hours=settings.issue_detection_cooling_down_after_hours,
        close_after_hours=settings.issue_detection_close_after_hours,
    )
    logger.warning(
        "Issue detection lifecycle finished: cooling_down=%s closed=%s",
        result["cooling_down"],
        result["closed"],
    )
    return IssueDetectionRunResponse(
        step="update_issue_lifecycle",
        issues_updated=result["cooling_down"] + result["closed"],
    )


__all__ = [name for name in globals() if not name.startswith("__")]
