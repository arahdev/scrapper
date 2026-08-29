from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from app.config import settings
from app.features.analytics import repository
from app.features.analytics.schemas import IssueGrowthMetric

DEFAULT_RANGE_DAYS = 7
RAPID_GROWTH_MIN_CURRENT = 5
RAPID_GROWTH_PERCENT = 100.0
RAPID_GROWTH_ONE_HOUR_COUNT = 3


def get_issue_growth(
    *,
    issue_id: int,
    platform: str,
    date_from: date | None = None,
    date_to: date | None = None,
    assignment_version: str | None = None,
) -> IssueGrowthMetric:
    return get_issue_growth_map(
        issue_ids=[issue_id],
        platform=platform,
        date_from=date_from,
        date_to=date_to,
        assignment_version=assignment_version,
    )[issue_id]


def get_issue_growth_map(
    *,
    issue_ids: list[int],
    platform: str,
    date_from: date | None = None,
    date_to: date | None = None,
    assignment_version: str | None = None,
) -> dict[int, IssueGrowthMetric]:
    unique_issue_ids = list(dict.fromkeys(int(issue_id) for issue_id in issue_ids))
    period = _resolve_period(date_from=date_from, date_to=date_to)
    counts = repository.get_issue_growth_counts(
        issue_ids=unique_issue_ids,
        platform=platform,
        assignment_version=assignment_version or settings.issue_detection_assignment_version,
        current_start=period["current_start"],
        current_end=period["current_end"],
        previous_start=period["previous_start"],
        previous_end=period["previous_end"],
        now=period["now"],
    )
    return {
        issue_id: _growth_metric(issue_id=issue_id, row=counts.get(issue_id, {}), period=period)
        for issue_id in unique_issue_ids
    }


def _resolve_period(*, date_from: date | None, date_to: date | None) -> dict[str, datetime]:
    now = datetime.now(UTC)
    resolved_to = date_to or now.date()
    resolved_from = date_from or (resolved_to - timedelta(days=DEFAULT_RANGE_DAYS - 1))
    current_start = datetime.combine(resolved_from, time.min, tzinfo=UTC)
    current_end = datetime.combine(resolved_to + timedelta(days=1), time.min, tzinfo=UTC)
    period_days = max(1, (resolved_to - resolved_from).days + 1)
    previous_end = current_start
    previous_start = previous_end - timedelta(days=period_days)
    return {
        "now": now,
        "current_start": current_start,
        "current_end": current_end,
        "previous_start": previous_start,
        "previous_end": previous_end,
    }


def _growth_metric(*, issue_id: int, row: dict[str, int], period: dict[str, datetime]) -> IssueGrowthMetric:
    current_value = int(row.get("current_value") or 0)
    previous_value = int(row.get("previous_value") or 0)
    absolute_growth = current_value - previous_value
    growth_percent = _growth_percent(current_value, previous_value)
    velocity_1h = int(row.get("velocity_1h") or 0)
    velocity_6h = int(row.get("velocity_6h") or 0)
    velocity_24h = int(row.get("velocity_24h") or 0)
    return IssueGrowthMetric(
        available=True,
        status="available",
        issue_id=issue_id,
        current_value=current_value,
        previous_value=previous_value,
        absolute_growth=absolute_growth,
        growth_percent=growth_percent,
        velocity=float(velocity_24h),
        velocity_1h=float(velocity_1h),
        velocity_6h=float(velocity_6h),
        velocity_24h=float(velocity_24h),
        warning_signal=_rapid_growth_signal(
            current_value=current_value,
            previous_value=previous_value,
            growth_percent=growth_percent,
            velocity_1h=velocity_1h,
        ),
        current_period_start=period["current_start"],
        current_period_end=period["current_end"],
        previous_period_start=period["previous_start"],
        previous_period_end=period["previous_end"],
    )


def _growth_percent(current_value: int, previous_value: int) -> float:
    if previous_value == 0:
        return 100.0 if current_value > 0 else 0.0
    return round(((current_value - previous_value) / previous_value) * 100, 1)


def _rapid_growth_signal(
    *,
    current_value: int,
    previous_value: int,
    growth_percent: float,
    velocity_1h: int,
) -> str | None:
    if velocity_1h >= RAPID_GROWTH_ONE_HOUR_COUNT:
        return "RAPID_GROWTH"
    if current_value < RAPID_GROWTH_MIN_CURRENT:
        return None
    if previous_value == 0 and current_value > 0:
        return "RAPID_GROWTH"
    if growth_percent >= RAPID_GROWTH_PERCENT:
        return "RAPID_GROWTH"
    return None
