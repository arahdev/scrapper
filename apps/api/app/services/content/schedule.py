from datetime import UTC, datetime, timedelta

MIN_CONTENT_MATURITY_HOURS = 6
MaturityStatus = str


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def maturity_deadline(now: datetime) -> datetime:
    return now + timedelta(hours=MIN_CONTENT_MATURITY_HOURS)


def calculate_mature_at(
    published_at: datetime | None,
    maturity_hours: int = MIN_CONTENT_MATURITY_HOURS,
) -> datetime | None:
    published_at_utc = _as_utc(published_at)
    if published_at_utc is None:
        return None
    return published_at_utc + timedelta(hours=maturity_hours)


def calculate_maturity_status(
    published_at: datetime | None,
    now: datetime,
    maturity_hours: int = MIN_CONTENT_MATURITY_HOURS,
) -> MaturityStatus:
    mature_at = calculate_mature_at(published_at, maturity_hours)
    if mature_at is None:
        return "UNKNOWN"
    return "MATURE" if mature_at <= now else "IMMATURE"


def calculate_next_comment_crawl_at(
    published_at: datetime | None,
    first_discovered_at: datetime | None,
    now: datetime,
    maturity_hours: int = MIN_CONTENT_MATURITY_HOURS,
) -> datetime:
    mature_at = calculate_mature_at(published_at, maturity_hours)
    if mature_at is not None:
        return now if mature_at <= now else mature_at
    fallback_due_at = (_as_utc(first_discovered_at) or now) + timedelta(hours=maturity_hours)
    return now if fallback_due_at <= now else fallback_due_at


def initial_maturity_due_at(
    *,
    published_at: datetime | None,
    first_discovered_at: datetime | None,
    now: datetime,
) -> datetime:
    return calculate_next_comment_crawl_at(
        published_at,
        first_discovered_at,
        now,
    )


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
