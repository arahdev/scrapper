from datetime import UTC, datetime, timedelta

MIN_CONTENT_MATURITY_HOURS = 6


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def maturity_deadline(now: datetime) -> datetime:
    return now + timedelta(hours=MIN_CONTENT_MATURITY_HOURS)


def initial_maturity_due_at(
    *,
    published_at: datetime | None,
    first_discovered_at: datetime | None,
    now: datetime,
) -> datetime:
    base = crawl_age_base(
        published_at=published_at,
        first_discovered_at=first_discovered_at,
        now=now,
    )
    due_at = base + timedelta(hours=MIN_CONTENT_MATURITY_HOURS)
    return now if due_at <= now else due_at


def crawl_age_base(
    *,
    published_at: datetime | None,
    first_discovered_at: datetime | None,
    now: datetime,
) -> datetime:
    return _as_utc(published_at) or _as_utc(first_discovered_at) or now


def schedule_next_detail_crawl(
    *,
    published_at: datetime | None,
    first_discovered_at: datetime | None,
    now: datetime,
) -> tuple[datetime, bool]:
    base = crawl_age_base(
        published_at=published_at,
        first_discovered_at=first_discovered_at,
        now=now,
    )
    age = now - base
    if age <= timedelta(days=1):
        return now + timedelta(hours=6), False
    if age <= timedelta(days=3):
        return now + timedelta(hours=12), False
    if age <= timedelta(days=7):
        return now + timedelta(hours=24), False
    return now + timedelta(days=7), True


def schedule_next_comment_crawl(
    *,
    published_at: datetime | None,
    first_discovered_at: datetime | None,
    now: datetime,
) -> tuple[datetime, bool]:
    base = crawl_age_base(
        published_at=published_at,
        first_discovered_at=first_discovered_at,
        now=now,
    )
    age = now - base
    if age <= timedelta(days=1):
        return now + timedelta(hours=6), False
    if age <= timedelta(days=3):
        return now + timedelta(hours=12), False
    if age <= timedelta(days=7):
        return now + timedelta(hours=24), False
    return now + timedelta(days=7), True
