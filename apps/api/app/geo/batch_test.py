from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date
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
    "PARTIAL_MATCH",
    "AMBIGUOUS",
    "UNRESOLVED",
    "FOREIGN",
    "NOT_GEOGRAPHIC",
    "MULTI_LOCATION",
    "ERROR",
)
CONTEXT_AB_SUMMARY_STATUSES = (
    "MATCHED",
    "PARTIAL_MATCH",
    "AMBIGUOUS",
    "UNRESOLVED",
    "FOREIGN",
    "MULTI_LOCATION",
    "ERROR",
)
CONTEXT_AB_TRANSITIONS = (
    "AMBIGUOUS -> MATCHED",
    "UNRESOLVED -> MATCHED",
    "UNRESOLVED -> PARTIAL_MATCH",
    "PARTIAL_MATCH -> MATCHED",
    "MATCHED -> different MATCHED",
    "MATCHED -> worse result",
    "UNCHANGED",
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
CONTEXT_AB_CSV_COLUMNS = [
    "social_content_id",
    "location",
    "location_context",
    "account_geo_context",
    "status_without_context",
    "status_with_context",
    "canonical_without_context",
    "canonical_with_context",
    "score_without_context",
    "score_with_context",
    "match_method_without_context",
    "match_method_with_context",
    "context_changed_result",
    "context_improved_result",
    "error_without_context",
    "error_with_context",
]


class LocationNormalizer(Protocol):
    def normalize_location(
        self,
        raw_location: str,
        *,
        location_context: str | None = None,
        account_geo_context: object | None = None,
    ) -> NormalizedGeoResult:
        ...


@dataclass(frozen=True)
class GeoBatchRecord:
    social_content_id: int
    location: str
    location_context: str | None = None
    account_geo_context: object | None = None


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


@dataclass(frozen=True)
class ContextABBatchReport:
    total: int
    counts_without: Counter[str]
    counts_with: Counter[str]
    transition_counts: Counter[str]
    output_path: Path
    ambiguous_path: Path
    unresolved_path: Path
    low_confidence_path: Path
    errors_path: Path
    context_improved_path: Path
    context_changed_path: Path
    rows: list[dict[str, str]]


@dataclass(frozen=True)
class NormalizationAttempt:
    result: NormalizedGeoResult | None
    status: str
    error: str = ""


def fetch_location_records(
    connection: Any,
    *,
    limit: int = DEFAULT_LIMIT,
    seed: int | None = None,
    with_location_context: bool = False,
    since: date | None = None,
) -> list[GeoBatchRecord]:
    if limit < 1:
        return []

    where_clauses = [
        "e.location is not null",
        "btrim(e.location) <> ''",
    ]
    params: list[object] = []
    if with_location_context:
        where_clauses.extend(
            [
                "e.location_context is not null",
                "btrim(e.location_context) <> ''",
            ]
        )
    if since is not None:
        where_clauses.append("e.processed_at >= %s::date")
        params.append(since)

    order_sql = (
        "order by random()"
        if seed is not None
        else "order by e.processed_at desc nulls last, e.updated_at desc nulls last, e.social_content_id desc"
    )
    params.append(limit)

    with connection.cursor() as cursor:
        if seed is not None:
            cursor.execute("select setseed(%s)", (_postgres_seed(seed),))
        cursor.execute(
            f"""
            select e.social_content_id,
                   btrim(e.location) as location,
                   nullif(btrim(e.location_context), '') as location_context,
                   to_jsonb(ta) -> 'geo_context' as account_geo_context
            from social_content_enrichments e
            join social_contents c
              on c.id = e.social_content_id
            left join social_target_accounts ta
              on ta.id = c.target_account_id
             and ta.platform = c.platform
            where {" and ".join(where_clauses)}
            {order_sql}
            limit %s
            """,
            tuple(params),
        )
        rows = cursor.fetchall()

    return [
        GeoBatchRecord(
            social_content_id=int(row[0]),
            location=str(row[1]).strip(),
            location_context=str(row[2]).strip() if row[2] is not None and str(row[2]).strip() else None,
            account_geo_context=row[3],
        )
        for row in rows
        if row and row[1] is not None and str(row[1]).strip()
    ]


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
        order_sql = (
            "order by random()"
            if seed is not None
            else "order by processed_at desc nulls last, updated_at desc nulls last, content_id desc"
        )
        cursor.execute(
            f"""
            select location
            from (
              select btrim(location) as location,
                     max(processed_at) as processed_at,
                     max(updated_at) as updated_at,
                     max(social_content_id) as content_id
              from social_content_enrichments
              where location is not null
                and btrim(location) <> ''
              group by btrim(location)
            ) sampled_locations
            {order_sql}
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


def run_context_ab_batch(
    *,
    records: Sequence[GeoBatchRecord],
    normalizer: LocationNormalizer,
    output_path: str | Path,
    low_confidence_threshold: float = DEFAULT_LOW_CONFIDENCE_THRESHOLD,
    on_error: Any | None = None,
) -> ContextABBatchReport:
    rows: list[dict[str, str]] = []
    counts_without: Counter[str] = Counter()
    counts_with: Counter[str] = Counter()
    transition_counts: Counter[str] = Counter()

    for record in records:
        location = (record.location or "").strip()
        if not location:
            continue

        without_context = _normalize_for_batch(
            normalizer,
            location,
            on_error=on_error,
        )
        with_context = _normalize_for_batch(
            normalizer,
            location,
            location_context=record.location_context,
            account_geo_context=record.account_geo_context,
            on_error=on_error,
        )
        row = context_ab_row(record, without_context, with_context)

        counts_without[row["status_without_context"] or "UNRESOLVED"] += 1
        counts_with[row["status_with_context"] or "UNRESOLVED"] += 1
        transition_counts[comparison_bucket(row)] += 1
        rows.append(row)

    output = Path(output_path)
    audit_paths = write_context_ab_reports(
        output,
        rows,
        low_confidence_threshold=low_confidence_threshold,
    )
    return ContextABBatchReport(
        total=len(rows),
        counts_without=counts_without,
        counts_with=counts_with,
        transition_counts=transition_counts,
        output_path=output,
        ambiguous_path=audit_paths["ambiguous"],
        unresolved_path=audit_paths["unresolved"],
        low_confidence_path=audit_paths["low_confidence"],
        errors_path=audit_paths["errors"],
        context_improved_path=audit_paths["context_improved"],
        context_changed_path=audit_paths["context_changed"],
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


def context_ab_row(
    record: GeoBatchRecord,
    without_context: NormalizationAttempt,
    with_context: NormalizationAttempt,
) -> dict[str, str]:
    canonical_without = _canonical_value(without_context.result)
    canonical_with = _canonical_value(with_context.result)
    context_changed = _context_changed(
        without_context.status,
        canonical_without,
        with_context.status,
        canonical_with,
    )
    context_improved = _context_improved(without_context.status, with_context.status)
    return {
        "social_content_id": str(record.social_content_id),
        "location": record.location,
        "location_context": _csv_value(record.location_context),
        "account_geo_context": _context_csv_value(record.account_geo_context),
        "status_without_context": without_context.status,
        "status_with_context": with_context.status,
        "canonical_without_context": canonical_without,
        "canonical_with_context": canonical_with,
        "score_without_context": _confidence_value(
            without_context.result.confidence if without_context.result is not None else None
        ),
        "score_with_context": _confidence_value(
            with_context.result.confidence if with_context.result is not None else None
        ),
        "match_method_without_context": _csv_value(
            without_context.result.match_method if without_context.result is not None else None
        ),
        "match_method_with_context": _csv_value(
            with_context.result.match_method if with_context.result is not None else None
        ),
        "context_changed_result": _bool_csv_value(context_changed),
        "context_improved_result": _bool_csv_value(context_improved),
        "error_without_context": without_context.error,
        "error_with_context": with_context.error,
    }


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


def write_context_ab_reports(
    output_path: Path,
    rows: list[dict[str, str]],
    *,
    low_confidence_threshold: float,
) -> dict[str, Path]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_csv(output_path, rows, fieldnames=CONTEXT_AB_CSV_COLUMNS)

    audit_paths = {
        "ambiguous": output_path.parent / "geo_batch_ambiguous.csv",
        "unresolved": output_path.parent / "geo_batch_unresolved.csv",
        "low_confidence": output_path.parent / "geo_batch_low_confidence.csv",
        "errors": output_path.parent / "geo_batch_errors.csv",
        "context_improved": output_path.parent / "geo_batch_context_improved.csv",
        "context_changed": output_path.parent / "geo_batch_context_changed.csv",
    }
    write_csv(
        audit_paths["ambiguous"],
        [
            row
            for row in rows
            if "AMBIGUOUS" in {row["status_without_context"], row["status_with_context"]}
        ],
        fieldnames=CONTEXT_AB_CSV_COLUMNS,
    )
    write_csv(
        audit_paths["unresolved"],
        [
            row
            for row in rows
            if "UNRESOLVED" in {row["status_without_context"], row["status_with_context"]}
        ],
        fieldnames=CONTEXT_AB_CSV_COLUMNS,
    )
    write_csv(
        audit_paths["errors"],
        [
            row
            for row in rows
            if "ERROR" in {row["status_without_context"], row["status_with_context"]}
        ],
        fieldnames=CONTEXT_AB_CSV_COLUMNS,
    )
    write_csv(
        audit_paths["context_improved"],
        [row for row in rows if row["context_improved_result"] == "true"],
        fieldnames=CONTEXT_AB_CSV_COLUMNS,
    )
    write_csv(
        audit_paths["context_changed"],
        [row for row in rows if row["context_changed_result"] == "true"],
        fieldnames=CONTEXT_AB_CSV_COLUMNS,
    )
    write_csv(
        audit_paths["low_confidence"],
        [
            row
            for row in rows
            if _has_low_confidence_context_score(row, low_confidence_threshold)
        ],
        fieldnames=CONTEXT_AB_CSV_COLUMNS,
    )
    return audit_paths


def write_csv(path: Path, rows: list[dict[str, str]], *, fieldnames: Sequence[str] = CSV_COLUMNS) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def print_summary(report: BatchReport, stream: TextIO = sys.stdout) -> None:
    print(f"Total           : {report.total}", file=stream)
    for status in SUMMARY_STATUSES:
        count = report.counts.get(status, 0)
        print(f"{status:<15}: {count:<4} ({percentage(count, report.total):.1f}%)", file=stream)
    for error, count in top_errors(report.rows):
        print(f"ERROR sample    : {count}x {error}", file=stream)


def print_context_ab_summary(report: ContextABBatchReport, stream: TextIO = sys.stdout) -> None:
    print(f"Total tested    : {report.total}", file=stream)
    print("", file=stream)
    print("WITHOUT CONTEXT:", file=stream)
    for status in CONTEXT_AB_SUMMARY_STATUSES:
        count = report.counts_without.get(status, 0)
        print(f"{status:<15}: {count:<4} ({percentage(count, report.total):.1f}%)", file=stream)
    print("", file=stream)
    print("WITH CONTEXT:", file=stream)
    for status in CONTEXT_AB_SUMMARY_STATUSES:
        count = report.counts_with.get(status, 0)
        print(f"{status:<15}: {count:<4} ({percentage(count, report.total):.1f}%)", file=stream)
    print("", file=stream)
    for transition in CONTEXT_AB_TRANSITIONS:
        print(f"{transition:<28}: {report.transition_counts.get(transition, 0)}", file=stream)
    for row in report.rows:
        for error in (row.get("error_without_context"), row.get("error_with_context")):
            if error:
                print(f"ERROR sample    : {error}", file=stream)
                return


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
    parser.add_argument(
        "--with-location-context",
        action="store_true",
        help="Only read enrichments where both location and location_context are available.",
    )
    parser.add_argument(
        "--since",
        type=parse_since_date,
        help="Only read enrichments with processed_at on or after YYYY-MM-DD.",
    )
    parser.add_argument(
        "--ab-context",
        action="store_true",
        help="Compare normalization without context against location_context/account_geo_context.",
    )
    parser.add_argument("--low-confidence-threshold", type=float, default=DEFAULT_LOW_CONFIDENCE_THRESHOLD)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    from app.db import db_connection, geo_reference_connection
    from app.features.geo_normalizer import GeoNormalizer
    from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository

    with db_connection() as app_connection:
        records = fetch_location_records(
            app_connection,
            limit=args.limit,
            seed=args.seed,
            with_location_context=args.with_location_context,
            since=args.since,
        )

    with geo_reference_connection() as geo_connection:
        repository = PsycopgGeoReferenceRepository(connection=geo_connection)
        normalizer = GeoNormalizer(repository)
        if args.ab_context:
            context_report = run_context_ab_batch(
                records=records,
                normalizer=normalizer,
                output_path=args.output,
                low_confidence_threshold=args.low_confidence_threshold,
                on_error=geo_connection.rollback,
            )
        else:
            report = run_batch(
                locations=[record.location for record in records],
                normalizer=normalizer,
                output_path=args.output,
                low_confidence_threshold=args.low_confidence_threshold,
                on_error=geo_connection.rollback,
            )

    if args.ab_context:
        print_context_ab_summary(context_report)
        print(f"CSV             : {context_report.output_path}")
        print(f"Ambiguous       : {context_report.ambiguous_path}")
        print(f"Unresolved      : {context_report.unresolved_path}")
        print(f"Low confidence  : {context_report.low_confidence_path}")
        print(f"Errors          : {context_report.errors_path}")
        print(f"Context improved: {context_report.context_improved_path}")
        print(f"Context changed : {context_report.context_changed_path}")
    else:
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


def comparison_bucket(row: dict[str, str]) -> str:
    status_without = row["status_without_context"]
    status_with = row["status_with_context"]
    if row["context_changed_result"] != "true":
        return "UNCHANGED"
    if status_without == "AMBIGUOUS" and status_with == "MATCHED":
        return "AMBIGUOUS -> MATCHED"
    if status_without == "UNRESOLVED" and status_with == "MATCHED":
        return "UNRESOLVED -> MATCHED"
    if status_without == "UNRESOLVED" and status_with == "PARTIAL_MATCH":
        return "UNRESOLVED -> PARTIAL_MATCH"
    if status_without == "PARTIAL_MATCH" and status_with == "MATCHED":
        return "PARTIAL_MATCH -> MATCHED"
    if (
        status_without == "MATCHED"
        and status_with == "MATCHED"
        and row["canonical_without_context"] != row["canonical_with_context"]
    ):
        return "MATCHED -> different MATCHED"
    if status_without == "MATCHED" and status_with != "MATCHED":
        return "MATCHED -> worse result"
    return "OTHER_CHANGED"


def parse_since_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--since must use YYYY-MM-DD") from exc


def _csv_value(value: object) -> str:
    if value is None:
        return ""
    return _value(value)


def _context_csv_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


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


def _normalize_for_batch(
    normalizer: LocationNormalizer,
    raw_location: str,
    *,
    location_context: str | None = None,
    account_geo_context: object | None = None,
    on_error: Any | None = None,
) -> NormalizationAttempt:
    try:
        result = normalizer.normalize_location(
            raw_location,
            location_context=location_context,
            account_geo_context=account_geo_context,
        )
        return NormalizationAttempt(result=result, status=_value(result.status))
    except Exception as exc:
        if on_error is not None:
            on_error()
        return NormalizationAttempt(result=None, status="ERROR", error=compact_error(exc))


def _canonical_value(result: NormalizedGeoResult | None) -> str:
    if result is None:
        return ""
    if result.status == GeoStatus.PARTIAL_MATCH:
        return ""
    for value in (
        result.matched_name,
        result.street,
        result.village,
        result.district,
        result.regency,
        result.province,
        result.country,
    ):
        if value:
            return str(value)
    return ""


def _context_changed(
    status_without: str,
    canonical_without: str,
    status_with: str,
    canonical_with: str,
) -> bool:
    return (status_without, canonical_without) != (status_with, canonical_with)


def _context_improved(status_without: str, status_with: str) -> bool:
    return status_without in {"AMBIGUOUS", "UNRESOLVED", "PARTIAL_MATCH"} and status_with == "MATCHED"


def _bool_csv_value(value: bool) -> str:
    return "true" if value else "false"


def _has_low_confidence_context_score(row: dict[str, str], threshold: float) -> bool:
    for key in ("score_without_context", "score_with_context"):
        score = _float_or_none(row.get(key, ""))
        if score is not None and score < threshold:
            return True
    return False


if __name__ == "__main__":
    raise SystemExit(main())
