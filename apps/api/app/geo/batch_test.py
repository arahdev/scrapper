from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Protocol, Sequence, TextIO

from app.features.geo_normalizer.models import GeoStatus, NormalizedGeoResult


DEFAULT_LIMIT = 500
DEFAULT_OUTPUT = "storage/geo_batch_test.csv"
DEFAULT_LOW_CONFIDENCE_THRESHOLD = 0.80
SOURCE_TABLE = "social_content_enrichments"
SOURCE_COLUMN = "location"
SUMMARY_STATUSES = (
    "MATCHED",
    "AMBIGUOUS",
    "UNRESOLVED",
    "FOREIGN",
    "NOT_GEOGRAPHIC",
    "MULTI_LOCATION",
    "ERROR",
)
CSV_COLUMNS = [
    "raw_location",
    "geo_type",
    "status",
    "matched_name",
    "match_method",
    "confidence",
    "country",
    "province",
    "regency",
    "district",
    "village",
    "street",
    "osm_id",
    "locations_json",
    "error",
]


class LocationNormalizer(Protocol):
    def normalize_location(self, raw_location: str) -> NormalizedGeoResult:
        ...


@dataclass(frozen=True)
class BatchReport:
    total: int
    counts: Counter[str]
    output_path: Path
    ambiguous_path: Path
    unresolved_path: Path
    low_confidence_path: Path
    errors_path: Path
    rows: list[dict[str, str]]


def fetch_distinct_locations(
    connection: Any,
    *,
    limit: int = DEFAULT_LIMIT,
    seed: int | None = None,
) -> list[str]:
    if limit < 1:
        return []

    with connection.cursor() as cursor:
        if seed is not None:
            cursor.execute("select setseed(%s)", (_postgres_seed(seed),))
        cursor.execute(
            """
            select location
            from (
              select distinct btrim(location) as location
              from social_content_enrichments
              where location is not null
                and btrim(location) <> ''
            ) sampled_locations
            order by random()
            limit %s
            """,
            (limit,),
        )
        return [str(row[0]).strip() for row in cursor.fetchall() if row and str(row[0]).strip()]


def run_batch(
    *,
    locations: Sequence[str | None],
    normalizer: LocationNormalizer,
    output_path: str | Path,
    low_confidence_threshold: float = DEFAULT_LOW_CONFIDENCE_THRESHOLD,
    on_error: Any | None = None,
) -> BatchReport:
    rows: list[dict[str, str]] = []
    counts: Counter[str] = Counter()

    for raw_location in locations:
        raw = (raw_location or "").strip()
        if not raw:
            continue

        try:
            result = normalizer.normalize_location(raw)
            row = row_from_result(raw, result)
            status = row["status"] or "UNRESOLVED"
        except Exception as exc:
            if on_error is not None:
                on_error()
            row = error_row(raw, exc)
            status = "ERROR"

        counts[status] += 1
        rows.append(row)

    output = Path(output_path)
    audit_paths = write_reports(
        output,
        rows,
        low_confidence_threshold=low_confidence_threshold,
    )
    return BatchReport(
        total=len(rows),
        counts=counts,
        output_path=output,
        ambiguous_path=audit_paths["ambiguous"],
        unresolved_path=audit_paths["unresolved"],
        low_confidence_path=audit_paths["low_confidence"],
        errors_path=audit_paths["errors"],
        rows=rows,
    )


def row_from_result(raw_location: str, result: NormalizedGeoResult) -> dict[str, str]:
    status = _value(result.status)
    row = {
        "raw_location": raw_location,
        "geo_type": _value(result.geo_type),
        "status": status,
        "matched_name": _csv_value(result.matched_name),
        "match_method": _csv_value(result.match_method),
        "confidence": _confidence_value(result.confidence),
        "country": _csv_value(result.country),
        "province": _csv_value(result.province),
        "regency": _csv_value(result.regency),
        "district": _csv_value(result.district),
        "village": _csv_value(result.village),
        "street": _csv_value(result.street),
        "osm_id": _csv_value(result.osm_id),
        "locations_json": "",
        "error": "",
    }
    if status == GeoStatus.MULTI_LOCATION.value:
        row["locations_json"] = json.dumps(split_multi_location(raw_location), ensure_ascii=False)
    return row


def error_row(raw_location: str, exc: Exception) -> dict[str, str]:
    row = {column: "" for column in CSV_COLUMNS}
    row["raw_location"] = raw_location
    row["status"] = "ERROR"
    row["error"] = compact_error(exc)
    return row


def write_reports(
    output_path: Path,
    rows: list[dict[str, str]],
    *,
    low_confidence_threshold: float,
) -> dict[str, Path]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_csv(output_path, rows)

    audit_paths = {
        "ambiguous": output_path.parent / "geo_batch_ambiguous.csv",
        "unresolved": output_path.parent / "geo_batch_unresolved.csv",
        "low_confidence": output_path.parent / "geo_batch_low_confidence.csv",
        "errors": output_path.parent / "geo_batch_errors.csv",
    }
    write_csv(audit_paths["ambiguous"], [row for row in rows if row["status"] == "AMBIGUOUS"])
    write_csv(audit_paths["unresolved"], [row for row in rows if row["status"] == "UNRESOLVED"])
    write_csv(audit_paths["errors"], [row for row in rows if row["status"] == "ERROR"])
    write_csv(
        audit_paths["low_confidence"],
        [
            row
            for row in rows
            if row["status"] != "ERROR" and _float_or_none(row["confidence"]) is not None
            and (_float_or_none(row["confidence"]) or 0.0) < low_confidence_threshold
        ],
    )
    return audit_paths


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def print_summary(report: BatchReport, stream: TextIO = sys.stdout) -> None:
    print(f"Total           : {report.total}", file=stream)
    for status in SUMMARY_STATUSES:
        count = report.counts.get(status, 0)
        print(f"{status:<15}: {count:<4} ({percentage(count, report.total):.1f}%)", file=stream)
    for error, count in top_errors(report.rows):
        print(f"ERROR sample    : {count}x {error}", file=stream)


def split_multi_location(raw_location: str) -> list[str]:
    comma_parts = [part.strip() for part in raw_location.split(",") if part.strip()]
    if len(comma_parts) > 1:
        return comma_parts
    if " dan " in f" {raw_location.casefold()} ":
        return [part.strip() for part in re.split(r"\s+dan\s+", raw_location, flags=re.IGNORECASE) if part.strip()]
    return [raw_location.strip()] if raw_location.strip() else []


def percentage(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return (count / total) * 100


def compact_error(exc: Exception, *, max_length: int = 240) -> str:
    message = " ".join(str(exc).split())
    if not message:
        message = exc.__class__.__name__
    if len(message) <= max_length:
        return message
    return f"{message[: max_length - 3]}..."


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a read-only GeoNormalizer batch evaluation.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--low-confidence-threshold", type=float, default=DEFAULT_LOW_CONFIDENCE_THRESHOLD)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    from app.db import db_connection, geo_reference_connection
    from app.features.geo_normalizer import GeoNormalizer
    from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository

    with db_connection() as app_connection:
        locations = fetch_distinct_locations(
            app_connection,
            limit=args.limit,
            seed=args.seed,
        )

    with geo_reference_connection() as geo_connection:
        repository = PsycopgGeoReferenceRepository(connection=geo_connection)
        normalizer = GeoNormalizer(repository)
        report = run_batch(
            locations=locations,
            normalizer=normalizer,
            output_path=args.output,
            low_confidence_threshold=args.low_confidence_threshold,
            on_error=geo_connection.rollback,
        )

    print_summary(report)
    print(f"CSV             : {report.output_path}")
    print(f"Ambiguous       : {report.ambiguous_path}")
    print(f"Unresolved      : {report.unresolved_path}")
    print(f"Low confidence  : {report.low_confidence_path}")
    print(f"Errors          : {report.errors_path}")
    print(f"Source          : {SOURCE_TABLE}.{SOURCE_COLUMN}")
    return 0


def top_errors(rows: Sequence[dict[str, str]], *, limit: int = 3) -> list[tuple[str, int]]:
    counts = Counter(row["error"] for row in rows if row.get("status") == "ERROR" and row.get("error"))
    return counts.most_common(limit)


def _csv_value(value: object) -> str:
    if value is None:
        return ""
    return _value(value)


def _value(value: object) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    return str(value)


def _confidence_value(value: object) -> str:
    if value is None:
        return ""
    try:
        return f"{float(value):.3f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return str(value)


def _float_or_none(value: str) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _postgres_seed(seed: int) -> float:
    seeded_random = random.Random(seed)
    return seeded_random.uniform(-1.0, 1.0)


if __name__ == "__main__":
    raise SystemExit(main())
