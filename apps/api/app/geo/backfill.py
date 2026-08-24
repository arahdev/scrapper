from __future__ import annotations

import argparse
from datetime import date
from typing import Callable, Sequence

from app.geo.normalization import (
    NORMALIZER_VERSION,
    GeoNormalizationCandidate,
    GeoNormalizationSummary,
    LocationNormalizer,
    SavePayload,
    process_geo_normalization_candidates,
)


def run_geo_backfill(
    *,
    limit: int = 500,
    since: date | None = None,
    status: str | None = None,
    dry_run: bool = False,
    force: bool = False,
    normalizer_version: str = NORMALIZER_VERSION,
    candidates: list[GeoNormalizationCandidate] | None = None,
    normalizer: LocationNormalizer | None = None,
    save_payload: SavePayload | None = None,
    on_normalizer_error: Callable[[], None] | None = None,
) -> GeoNormalizationSummary:
    if limit <= 0:
        return GeoNormalizationSummary(selected=0, processed=0, saved=0, skipped=0, failed=0, dry_run=dry_run)

    selected_candidates = candidates
    if selected_candidates is None:
        from app.repositories.geo_normalization_repository import list_geo_normalization_candidates

        selected_candidates = list_geo_normalization_candidates(
            limit=limit,
            since=since,
            status=status,
            force=force,
            normalizer_version=normalizer_version,
        )

    if dry_run:
        return GeoNormalizationSummary(
            selected=len(selected_candidates),
            processed=0,
            saved=0,
            skipped=0,
            failed=0,
            dry_run=True,
        )

    if normalizer is not None and save_payload is not None:
        return process_geo_normalization_candidates(
            selected_candidates,
            normalizer=normalizer,
            save_payload=save_payload,
            normalizer_version=normalizer_version,
            on_normalizer_error=on_normalizer_error,
        )

    from app.db import geo_reference_connection
    from app.features.geo_normalizer import GeoNormalizer
    from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository
    from app.geo.map_coordinates import PostgisCoordinateResolver
    from app.repositories.geo_normalization_repository import save_geo_normalization_payload

    with geo_reference_connection() as geo_connection:
        repository = PsycopgGeoReferenceRepository(connection=geo_connection)
        geo_normalizer = GeoNormalizer(repository)
        coordinate_resolver = PostgisCoordinateResolver(geo_connection)
        return process_geo_normalization_candidates(
            selected_candidates,
            normalizer=geo_normalizer,
            save_payload=save_geo_normalization_payload,
            normalizer_version=normalizer_version,
            on_normalizer_error=geo_connection.rollback,
            coordinate_resolver=coordinate_resolver,
        )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backfill GeoNormalizer results without calling LLM.")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--since", type=_parse_since_date)
    parser.add_argument("--status", help="Optional social_content_enrichments.enrichment_status filter, e.g. DONE.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Overwrite existing rows for this normalizer version.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    summary = run_geo_backfill(
        limit=args.limit,
        since=args.since,
        status=args.status,
        dry_run=args.dry_run,
        force=args.force,
    )
    print("Geo normalization backfill complete:")
    print(f"selected   : {summary.selected}")
    print(f"processed  : {summary.processed}")
    print(f"saved      : {summary.saved}")
    print(f"skipped    : {summary.skipped}")
    print(f"failed     : {summary.failed}")
    print(f"dry_run    : {summary.dry_run}")
    print(f"version    : {NORMALIZER_VERSION}")
    return 0 if summary.failed == 0 else 1


def _parse_since_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--since must use YYYY-MM-DD") from exc


if __name__ == "__main__":
    raise SystemExit(main())
