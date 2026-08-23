from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.features.geo_normalizer.models import GeoStatus, GeoType, NormalizedGeoResult
from app.geo.batch_test import (
    GeoBatchRecord,
    build_arg_parser,
    comparison_bucket,
    fetch_location_records,
    print_context_ab_summary,
    print_summary,
    run_batch,
    run_context_ab_batch,
)


class FakeBatchNormalizer:
    def __init__(self, results: dict[str, NormalizedGeoResult | Exception]) -> None:
        self.results = results

    def normalize_location(self, raw_location: str) -> NormalizedGeoResult:
        result = self.results[raw_location]
        if isinstance(result, Exception):
            raise result
        return result


class ContextAwareBatchNormalizer:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def normalize_location(
        self,
        raw_location: str,
        *,
        location_context: str | None = None,
        account_geo_context: object | None = None,
    ) -> NormalizedGeoResult:
        self.calls.append(
            {
                "raw_location": raw_location,
                "location_context": location_context,
                "account_geo_context": account_geo_context,
            }
        )
        if location_context:
            return geo_result(raw_location, status=GeoStatus.MATCHED, confidence=0.92)
        return geo_result(raw_location, status=GeoStatus.AMBIGUOUS, confidence=0.74)


class DifferentMatchedBatchNormalizer:
    def normalize_location(
        self,
        raw_location: str,
        *,
        location_context: str | None = None,
        account_geo_context: object | None = None,
    ) -> NormalizedGeoResult:
        if location_context:
            return geo_result(raw_location, matched_name="Kabupaten Sleman", confidence=0.92)
        return geo_result(raw_location, matched_name="Kota Depok", confidence=0.91)


class PartialContextBatchNormalizer:
    def normalize_location(
        self,
        raw_location: str,
        *,
        location_context: str | None = None,
        account_geo_context: object | None = None,
    ) -> NormalizedGeoResult:
        if location_context:
            return NormalizedGeoResult(
                raw_location=raw_location,
                geo_type=GeoType.PLACE,
                country="Indonesia",
                regency="Kota Administrasi Jakarta Pusat",
                confidence=0.72,
                status=GeoStatus.PARTIAL_MATCH,
                match_method="ADMIN_CONTEXT_PARTIAL",
            )
        return geo_result(
            raw_location,
            status=GeoStatus.UNRESOLVED,
            geo_type=GeoType.PLACE,
            confidence=0.0,
            matched_name=None,
        )


class FakeCursor:
    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self.rows = rows
        self.statements: list[tuple[str, tuple[object, ...]]] = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def execute(self, sql: str, params: tuple[object, ...] = ()) -> None:
        self.statements.append((sql, params))

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.rows


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self._cursor = cursor

    def cursor(self) -> FakeCursor:
        return self._cursor


def geo_result(
    raw: str,
    *,
    status: GeoStatus = GeoStatus.MATCHED,
    geo_type: GeoType = GeoType.ADMIN,
    confidence: float = 0.95,
    matched_name: str | None = "Kabupaten Sleman",
) -> NormalizedGeoResult:
    return NormalizedGeoResult(
        raw_location=raw,
        geo_type=geo_type,
        country="Indonesia",
        province="Daerah Istimewa Yogyakarta",
        regency="Kabupaten Sleman",
        matched_name=matched_name,
        match_method="EXACT",
        confidence=confidence,
        status=status,
    )


class GeoBatchTestCliTests(unittest.TestCase):
    def test_csv_output_and_audit_files_are_written(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "geo_batch_test.csv"
            report = run_batch(
                locations=["Sleman"],
                normalizer=FakeBatchNormalizer({"Sleman": geo_result("Sleman")}),
                output_path=output,
            )

            self.assertEqual(report.total, 1)
            self.assertTrue(output.exists())
            self.assertTrue(report.ambiguous_path.exists())
            self.assertTrue(report.unresolved_path.exists())
            self.assertTrue(report.low_confidence_path.exists())
            self.assertTrue(report.errors_path.exists())

            with output.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["raw_location"], "Sleman")
            self.assertEqual(rows[0]["status"], "MATCHED")
            self.assertEqual(rows[0]["matched_name"], "Kabupaten Sleman")

    def test_summary_counter_prints_percentages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report = run_batch(
                locations=["Sleman", "Unknown"],
                normalizer=FakeBatchNormalizer(
                    {
                        "Sleman": geo_result("Sleman"),
                        "Unknown": geo_result(
                            "Unknown",
                            status=GeoStatus.UNRESOLVED,
                            geo_type=GeoType.UNKNOWN,
                            confidence=0.0,
                        ),
                    }
                ),
                output_path=Path(temp_dir) / "geo_batch_test.csv",
            )
            stream = io.StringIO()

            print_summary(report, stream=stream)

            summary = stream.getvalue()
            self.assertIn("Total           : 2", summary)
            self.assertIn("MATCHED        : 1", summary)
            self.assertIn("(50.0%)", summary)
            self.assertIn("UNRESOLVED     : 1", summary)

    def test_normalize_error_does_not_stop_batch(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            rollback_calls = 0

            def rollback() -> None:
                nonlocal rollback_calls
                rollback_calls += 1

            report = run_batch(
                locations=["Sleman", "Broken", "Bantul"],
                normalizer=FakeBatchNormalizer(
                    {
                        "Sleman": geo_result("Sleman"),
                        "Broken": RuntimeError("reference lookup failed with a very short message"),
                        "Bantul": geo_result("Bantul"),
                    }
                ),
                output_path=Path(temp_dir) / "geo_batch_test.csv",
                on_error=rollback,
            )

            self.assertEqual(report.total, 3)
            self.assertEqual(report.counts["MATCHED"], 2)
            self.assertEqual(report.counts["ERROR"], 1)
            self.assertEqual(rollback_calls, 1)
            error_rows = [row for row in report.rows if row["status"] == "ERROR"]
            self.assertEqual(error_rows[0]["raw_location"], "Broken")
            self.assertIn("reference lookup failed", error_rows[0]["error"])

            with report.errors_path.open(newline="", encoding="utf-8") as handle:
                audit_rows = list(csv.DictReader(handle))
            self.assertEqual(len(audit_rows), 1)
            self.assertEqual(audit_rows[0]["status"], "ERROR")

    def test_null_and_empty_locations_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report = run_batch(
                locations=[None, "", "   ", "Sleman"],
                normalizer=FakeBatchNormalizer({"Sleman": geo_result("Sleman")}),
                output_path=Path(temp_dir) / "geo_batch_test.csv",
            )

            self.assertEqual(report.total, 1)
            self.assertEqual(report.rows[0]["raw_location"], "Sleman")

    def test_multi_location_serializes_child_locations(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report = run_batch(
                locations=["Jakarta, Bandung, Semarang"],
                normalizer=FakeBatchNormalizer(
                    {
                        "Jakarta, Bandung, Semarang": geo_result(
                            "Jakarta, Bandung, Semarang",
                            status=GeoStatus.MULTI_LOCATION,
                            geo_type=GeoType.MULTI_LOCATION,
                            confidence=0.0,
                        )
                    }
                ),
                output_path=Path(temp_dir) / "geo_batch_test.csv",
            )

            self.assertEqual(report.counts["MULTI_LOCATION"], 1)
            self.assertEqual(
                json.loads(report.rows[0]["locations_json"]),
                ["Jakarta", "Bandung", "Semarang"],
            )

    def test_cli_parser_supports_context_ab_flags(self) -> None:
        args = build_arg_parser().parse_args(
            [
                "--limit",
                "25",
                "--with-location-context",
                "--ab-context",
                "--since",
                "2026-08-20",
            ]
        )

        self.assertEqual(args.limit, 25)
        self.assertTrue(args.with_location_context)
        self.assertTrue(args.ab_context)
        self.assertEqual(args.since, date(2026, 8, 20))

    def test_fetch_location_records_filters_context_since_and_sorts_by_processed_at(self) -> None:
        cursor = FakeCursor(
            [
                (
                    101,
                    " Depok ",
                    " Sleman, DI Yogyakarta ",
                    {"province": "DI Yogyakarta", "country": "Indonesia"},
                )
            ]
        )
        connection = FakeConnection(cursor)

        records = fetch_location_records(
            connection,
            limit=10,
            with_location_context=True,
            since=date(2026, 8, 20),
        )

        sql, params = cursor.statements[0]
        self.assertIn("from social_content_enrichments e", sql)
        self.assertIn("e.location_context is not null", sql)
        self.assertIn("e.processed_at >= %s::date", sql)
        self.assertIn("order by e.processed_at desc", sql)
        self.assertEqual(params, (date(2026, 8, 20), 10))
        self.assertEqual(
            records,
            [
                GeoBatchRecord(
                    social_content_id=101,
                    location="Depok",
                    location_context="Sleman, DI Yogyakarta",
                    account_geo_context={"province": "DI Yogyakarta", "country": "Indonesia"},
                )
            ],
        )

    def test_context_ab_batch_writes_comparison_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "geo_batch_test.csv"
            normalizer = ContextAwareBatchNormalizer()
            report = run_context_ab_batch(
                records=[
                    GeoBatchRecord(
                        social_content_id=101,
                        location="Depok",
                        location_context="Sleman, DI Yogyakarta",
                        account_geo_context={"province": "DI Yogyakarta", "country": "Indonesia"},
                    )
                ],
                normalizer=normalizer,
                output_path=output,
            )

            self.assertEqual(report.total, 1)
            self.assertEqual(report.counts_without["AMBIGUOUS"], 1)
            self.assertEqual(report.counts_with["MATCHED"], 1)
            self.assertEqual(report.transition_counts["AMBIGUOUS -> MATCHED"], 1)
            self.assertTrue(report.context_improved_path.exists())
            self.assertTrue(report.context_changed_path.exists())
            self.assertEqual(normalizer.calls[0]["location_context"], None)
            self.assertEqual(normalizer.calls[0]["account_geo_context"], None)
            self.assertEqual(normalizer.calls[1]["location_context"], "Sleman, DI Yogyakarta")
            self.assertEqual(
                normalizer.calls[1]["account_geo_context"],
                {"province": "DI Yogyakarta", "country": "Indonesia"},
            )

            with output.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["social_content_id"], "101")
            self.assertEqual(rows[0]["location"], "Depok")
            self.assertEqual(rows[0]["location_context"], "Sleman, DI Yogyakarta")
            self.assertEqual(rows[0]["status_without_context"], "AMBIGUOUS")
            self.assertEqual(rows[0]["status_with_context"], "MATCHED")
            self.assertEqual(rows[0]["context_changed_result"], "true")
            self.assertEqual(rows[0]["context_improved_result"], "true")

            with report.context_improved_path.open(newline="", encoding="utf-8") as handle:
                improved_rows = list(csv.DictReader(handle))
            self.assertEqual(len(improved_rows), 1)

    def test_different_matched_result_is_not_marked_improved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report = run_context_ab_batch(
                records=[
                    GeoBatchRecord(
                        social_content_id=101,
                        location="Depok",
                        location_context="Sleman, DI Yogyakarta",
                    )
                ],
                normalizer=DifferentMatchedBatchNormalizer(),
                output_path=Path(temp_dir) / "geo_batch_test.csv",
            )

            self.assertEqual(report.transition_counts["MATCHED -> different MATCHED"], 1)
            self.assertEqual(report.rows[0]["context_changed_result"], "true")
            self.assertEqual(report.rows[0]["context_improved_result"], "false")

    def test_partial_match_is_counted_without_primary_canonical(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report = run_context_ab_batch(
                records=[
                    GeoBatchRecord(
                        social_content_id=101,
                        location="Sarinah",
                        location_context="Jakarta Pusat",
                    )
                ],
                normalizer=PartialContextBatchNormalizer(),
                output_path=Path(temp_dir) / "geo_batch_test.csv",
            )

            self.assertEqual(report.counts_without["UNRESOLVED"], 1)
            self.assertEqual(report.counts_with["PARTIAL_MATCH"], 1)
            self.assertEqual(report.transition_counts["UNRESOLVED -> PARTIAL_MATCH"], 1)
            self.assertEqual(report.rows[0]["canonical_with_context"], "")
            self.assertEqual(report.rows[0]["context_improved_result"], "false")

    def test_partial_to_matched_transition_is_counted_as_improved(self) -> None:
        row = {
            "status_without_context": "PARTIAL_MATCH",
            "status_with_context": "MATCHED",
            "canonical_without_context": "",
            "canonical_with_context": "Bundaran Hotel Indonesia",
            "context_changed_result": "true",
        }

        self.assertEqual(comparison_bucket(row), "PARTIAL_MATCH -> MATCHED")

    def test_context_ab_summary_prints_required_sections(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report = run_context_ab_batch(
                records=[
                    GeoBatchRecord(
                        social_content_id=101,
                        location="Depok",
                        location_context="Sleman, DI Yogyakarta",
                    )
                ],
                normalizer=ContextAwareBatchNormalizer(),
                output_path=Path(temp_dir) / "geo_batch_test.csv",
            )
            stream = io.StringIO()

            print_context_ab_summary(report, stream=stream)

            summary = stream.getvalue()
            self.assertIn("Total tested    : 1", summary)
            self.assertIn("WITHOUT CONTEXT:", summary)
            self.assertIn("WITH CONTEXT:", summary)
            self.assertIn("AMBIGUOUS -> MATCHED", summary)
            self.assertIn("UNCHANGED", summary)


if __name__ == "__main__":
    unittest.main()
