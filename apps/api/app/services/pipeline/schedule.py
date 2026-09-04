from __future__ import annotations

import re
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo


_FIXED_TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")


def parse_fixed_execution_times(value: str) -> tuple[time, ...]:
    return normalize_fixed_execution_times(value.split(","))


def normalize_fixed_execution_times(values: list[str]) -> tuple[time, ...]:
    items = [item.strip() for item in values if item.strip()]
    parsed: set[time] = set()
    for item in items:
        if not _FIXED_TIME_PATTERN.match(item):
            raise ValueError("SCHEDULE_FIXED_TIMES harus berisi jam format HH:MM, dipisah koma.")
        hour_text, minute_text = item.split(":", maxsplit=1)
        hour = int(hour_text)
        minute = int(minute_text)
        if hour > 23 or minute > 59:
            raise ValueError("SCHEDULE_FIXED_TIMES harus berada dalam rentang 00:00 sampai 23:59.")
        parsed.add(time(hour=hour, minute=minute))
    return tuple(sorted(parsed))


def fixed_time_schedule_label(times: tuple[time, ...], timezone_name: str) -> str:
    formatted = ", ".join(item.strftime("%H:%M") for item in times)
    return f"at {formatted} {timezone_name}"


def next_fixed_time_run_at(
    reference: datetime,
    times: tuple[time, ...],
    timezone_name: str,
) -> datetime:
    if not times:
        raise ValueError("Fixed time schedule membutuhkan minimal satu jam eksekusi.")

    timezone = ZoneInfo(timezone_name)
    reference_local = reference.astimezone(timezone)
    today = reference_local.date()

    for day_offset in (0, 1):
        run_date = today + timedelta(days=day_offset)
        for run_time in times:
            candidate_local = datetime.combine(run_date, run_time, tzinfo=timezone)
            if candidate_local > reference_local:
                return candidate_local.astimezone(UTC)

    first_tomorrow = datetime.combine(today + timedelta(days=1), times[0], tzinfo=timezone)
    return first_tomorrow.astimezone(UTC)
