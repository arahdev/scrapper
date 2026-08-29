# ruff: noqa: F403,F405
"""Scope-aware temporal identity rules for event and merge decisions."""

from __future__ import annotations

from ._runtime import *
from .domain import IssueCluster, IssueDetectionError
def _specific_event_merge_guard_reason(left: dict[str, Any], right: dict[str, Any]) -> str | None:
    if _issue_scope_pair(left, right) != {_SPECIFIC_EVENT_SCOPE}:
        return None
    if _specific_event_temporal_relation(left, right) == "SEPARATED":
        return "specific_event_temporal_mismatch"
    left_action_tokens = _primary_event_action_tokens(left)
    right_action_tokens = _primary_event_action_tokens(right)
    if not left_action_tokens or not right_action_tokens:
        return None
    overlap_count, overlap_ratio = _event_token_overlap(left_action_tokens, right_action_tokens)
    if overlap_count == 0 or overlap_ratio < 0.34:
        return "specific_event_primary_action_mismatch"
    return None

def _specific_event_temporal_relation(left: dict[str, Any], right: dict[str, Any]) -> str:
    if _issue_scope_pair(left, right) != {_SPECIFIC_EVENT_SCOPE}:
        return "NOT_APPLICABLE"
    left_range = _issue_temporal_range(left)
    right_range = _issue_temporal_range(right)
    if left_range is None or right_range is None:
        return "UNKNOWN"
    left_start, left_end = left_range
    right_start, right_end = right_range
    if left_start <= right_end and right_start <= left_end:
        return "STRONG"
    distance_days = min(abs((left_start - right_end).days), abs((right_start - left_end).days))
    if distance_days <= 1:
        return "NEAR"
    return "SEPARATED"

def _issue_temporal_range(issue: dict[str, Any]) -> tuple[date, date] | None:
    event_date_value = _normalize_event_date(issue.get("event_date"))
    start_value = _normalize_event_date(issue.get("event_start_date")) or event_date_value
    end_value = _normalize_event_date(issue.get("event_end_date")) or event_date_value
    if not start_value or not end_value:
        return None
    try:
        start_date = datetime.fromisoformat(start_value).date()
        end_date = datetime.fromisoformat(end_value).date()
    except ValueError:
        return None
    if end_date < start_date:
        start_date, end_date = end_date, start_date
    return start_date, end_date

def _normalize_event_date(value: Any) -> str | None:
    if value in {None, ""}:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    raw = str(value).strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw).date().isoformat()
    except ValueError:
        return raw if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw) else None

def _event_date_relation(left: Any, right: Any) -> str:
    left_date = _normalize_event_date(left)
    right_date = _normalize_event_date(right)
    if not left_date or not right_date:
        return "UNKNOWN"
    try:
        left_dt = datetime.fromisoformat(left_date).date()
        right_dt = datetime.fromisoformat(right_date).date()
    except ValueError:
        return "UNKNOWN"
    delta_days = abs((left_dt - right_dt).days)
    if delta_days <= 14:
        return "CONSISTENT"
    if delta_days > 45:
        return "FAR"
    return "LOOSE"

def _event_date_range_relation(value: Any, start: Any, end: Any) -> str:
    event_date = _normalize_event_date(value)
    start_date = _normalize_event_date(start)
    end_date = _normalize_event_date(end)
    if not event_date or not start_date or not end_date:
        return "UNKNOWN"
    try:
        current = datetime.fromisoformat(event_date).date()
        start_dt = datetime.fromisoformat(start_date).date()
        end_dt = datetime.fromisoformat(end_date).date()
    except ValueError:
        return "UNKNOWN"
    if start_dt <= current <= end_dt:
        return "CONSISTENT"
    distance = min(abs((current - start_dt).days), abs((current - end_dt).days))
    if distance <= 30:
        return "LOOSE"
    if distance > 90:
        return "FAR"
    return "UNKNOWN"

__all__ = [name for name in globals() if not name.startswith("__")]
