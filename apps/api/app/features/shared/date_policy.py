from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException, status


PORTAL_DEFAULT_DATE_RANGE_DAYS = 7
PORTAL_MAX_DATE_RANGE_DAYS = 90


@dataclass(frozen=True)
class EffectiveDateRange:
    date_from: date
    date_to: date
    range_days: int


def resolve_effective_date_range(
    *,
    date_from: date | None,
    date_to: date | None,
    default_days: int = PORTAL_DEFAULT_DATE_RANGE_DAYS,
    max_days: int = PORTAL_MAX_DATE_RANGE_DAYS,
    current_date: date | datetime | None = None,
) -> EffectiveDateRange:
    if default_days < 1:
        raise ValueError("default_days must be at least 1.")
    if max_days < 1:
        raise ValueError("max_days must be at least 1.")

    today = _as_date(current_date) if current_date is not None else datetime.now(UTC).date()
    effective_to = date_to or today
    effective_from = date_from or (effective_to - timedelta(days=default_days - 1))

    if effective_from > effective_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="date_from tidak boleh lebih besar dari date_to.",
        )

    range_days = (effective_to - effective_from).days + 1
    if range_days > max_days:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Rentang tanggal maksimum {max_days} hari.",
        )

    return EffectiveDateRange(
        date_from=effective_from,
        date_to=effective_to,
        range_days=range_days,
    )


def _as_date(value: date | datetime) -> date:
    if isinstance(value, datetime):
        return value.date()
    return value
