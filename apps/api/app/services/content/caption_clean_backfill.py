from __future__ import annotations

import argparse
from dataclasses import dataclass

from app.db import db_connection
from app.services.content.caption_cleaner import clean_caption

DEFAULT_BATCH_SIZE = 500


@dataclass(frozen=True)
class CaptionCleanBackfillResult:
    scanned: int
    updated: int
    changed: int
    emptied: int
    dry_run: bool


def backfill_caption_clean(
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    refresh_all: bool = False,
    dry_run: bool = False,
) -> CaptionCleanBackfillResult:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than 0")

    scanned = 0
    updated = 0
    changed = 0
    emptied = 0
    last_id = 0

    with db_connection() as connection:
        while True:
            rows = _fetch_batch(
                connection,
                last_id=last_id,
                batch_size=batch_size,
                refresh_all=refresh_all,
            )
            if not rows:
                break

            scanned += len(rows)
            last_id = int(rows[-1][0])
            updates = _build_updates(rows)
            changed += len(updates)
            emptied += sum(1 for _content_id, caption_clean, _caption_clean in updates if caption_clean is None)

            if dry_run:
                continue

            if updates:
                _update_batch(connection, updates)
                connection.commit()
                updated += len(updates)

    return CaptionCleanBackfillResult(
        scanned=scanned,
        updated=updated,
        changed=changed,
        emptied=emptied,
        dry_run=dry_run,
    )


def _fetch_batch(
    connection,
    *,
    last_id: int,
    batch_size: int,
    refresh_all: bool,
) -> list[tuple[int, str, str | None]]:
    condition = "caption is not null"
    if not refresh_all:
        condition += " and (caption_clean is null or caption_clean = caption)"

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            select id, caption, caption_clean
            from social_contents
            where id > %s
              and {condition}
            order by id asc
            limit %s
            """,
            (last_id, batch_size),
        )
        return list(cursor.fetchall())


def _build_updates(rows: list[tuple[int, str, str | None]]) -> list[tuple[int, str | None, str | None]]:
    updates: list[tuple[int, str | None, str | None]] = []
    for content_id, caption_raw, current_caption_clean in rows:
        caption_clean = clean_caption(caption_raw)
        if caption_clean == current_caption_clean:
            continue
        updates.append((content_id, caption_clean, current_caption_clean))
    return updates


def _update_batch(
    connection,
    updates: list[tuple[int, str | None, str | None]],
) -> None:
    with connection.cursor() as cursor:
        cursor.executemany(
            """
            update social_contents
            set caption_clean = %s,
                updated_at = now()
            where id = %s
            """,
            [(caption_clean, content_id) for content_id, caption_clean, _current in updates],
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backfill social_contents.caption_clean using the production caption cleaner.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"Rows to scan per batch. Default: {DEFAULT_BATCH_SIZE}.",
    )
    parser.add_argument(
        "--refresh-all",
        action="store_true",
        help="Recompute every row with caption, including rows that already have caption_clean.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan and compute metrics without updating the database.",
    )
    args = parser.parse_args(argv)

    result = backfill_caption_clean(
        batch_size=args.batch_size,
        refresh_all=args.refresh_all,
        dry_run=args.dry_run,
    )
    print(
        "caption_clean backfill complete: "
        f"scanned={result.scanned}, "
        f"changed={result.changed}, "
        f"emptied={result.emptied}, "
        f"updated={result.updated}, "
        f"dry_run={result.dry_run}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
