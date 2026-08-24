from __future__ import annotations

import argparse
import logging
from datetime import date
from typing import Callable, Sequence

from app.geo.map_coordinates import (
    CoordinateResolver,
    GeoNormalizationMapRecord,
    MapBackfillSummary,
    MapCoordinate,
    resolve_record_map_coordinate,
    should_update_record_coordinate,
)

logger = logging.getLogger(__name__)


def process_map_coordinate_candidates(
    records: list[GeoNormalizationMapRecord],
    *,
    resolver: CoordinateResolver,
    update_coordinate: Callable[[int, MapCoordinate, bool], bool],
    dry_run: bool = False,
    force: bool = False,
) -> MapBackfillSummary:
    resolved = 0
    updated = 0
    skipped = 0
    failed = 0

    for record in records:
        try:
            coordinate = resolve_record_map_coordinate(record, resolver)
        except Exception:
            failed += 1
            logger.exception("Geo map coordinate resolution failed: normalization_id=%s", record.id)
            continue

        if coordinate is None:
            skipped += 1
            continue
        resolved += 1

        if not should_update_record_coordinate(record, coordinate, force=force):
            skipped += 1
            continue
        if dry_run:
            continue
        if update_coordinate(record.id, coordinate, force):
            updated += 1
        else:
            skipped += 1

    return MapBackfillSummary(
        selected=len(records),
        resolved=resolved,
        updated=updated,
        skipped=skipped,
        failed=failed,
        dry_run=dry_run,
    )


def run_map_backfill(
    *,
    limit: int = 500,
    since: date | None = None,
    status: str | None = None,
    dry_run: bool = False,
    force: bool = False,
    records: list[GeoNormalizationMapRecord] | None = None,
    resolver: CoordinateResolver | None = None,
    update_coordinate: Callable[[int, MapCoordinate, bool], bool] | None = None,
) -> MapBackfillSummary:
    if limit <= 0:
        return MapBackfillSummary(selected=0, resolved=0, updated=0, skipped=0, failed=0, dry_run=dry_run)

    selected_records = records
    if selected_records is None:
        from app.repositories.geo_normalization_repository import list_geo_map_candidates

        selected_records = list_geo_map_candidates(
            limit=limit,
            since=since,
            status=status,
            force=force,
        )

    if resolver is not None and update_coordinate is not None:
        return process_map_coordinate_candidates(
            selected_records,
            resolver=resolver,
            update_coordinate=update_coordinate,
            dry_run=dry_run,
            force=force,
        )

    from app.db import geo_reference_connection
    from app.geo.map_coordinates import PostgisCoordinateResolver
    from app.repositories.geo_normalization_repository import update_geo_map_coordinate

    with geo_reference_connection() as geo_connection:
        return process_map_coordinate_candidates(
            selected_records,
            resolver=PostgisCoordinateResolver(geo_connection),
            update_coordinate=update_geo_map_coordinate,
            dry_run=dry_run,
            force=force,
        )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backfill map-ready coordinates for GeoNormalizer rows.")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--since", type=_parse_since_date)
    parser.add_argument("--status", help="Optional social_content_geo_normalizations.status filter.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Overwrite existing more specific coordinates.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    summary = run_map_backfill(
        limit=args.limit,
        since=args.since,
        status=args.status,
        dry_run=args.dry_run,
        force=args.force,
    )
    print("Geo map coordinate backfill complete:")
    print(f"selected  : {summary.selected}")
    print(f"resolved  : {summary.resolved}")
    print(f"updated   : {summary.updated}")
    print(f"skipped   : {summary.skipped}")
    print(f"failed    : {summary.failed}")
    print(f"dry_run   : {summary.dry_run}")
    return 0 if summary.failed == 0 else 1


def _parse_since_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--since must use YYYY-MM-DD") from exc


if __name__ == "__main__":
    raise SystemExit(main())
