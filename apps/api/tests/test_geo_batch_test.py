from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from app.features.geo_normalizer.models import GeoStatus, GeoType, NormalizedGeoResult
from app.geo.batch_test import print_summary, run_batch


class FakeBatchNormalizer:
    def __init__(self, results: dict[str, NormalizedGeoResult | Exception]) -> None:
        self.results = results

    def normalize_location(self, raw_location: str) -> NormalizedGeoResult:
        result = self.results[raw_location]
        if isinstance(result, Exception):
            raise result
        return result


def geo_result(
    raw: str,
    *,
    status: GeoStatus = GeoStatus.MATCHED,
    geo_type: GeoType = GeoType.ADMIN,
    confidence: float = 0.95,
) -> NormalizedGeoResult:
    return NormalizedGeoResult(
        raw_location=raw,
        geo_type=geo_type,
        country="Indonesia",
        province="Daerah Istimewa Yogyakarta",
        regency="Kabupaten Sleman",
        matched_name="Kabupaten Sleman",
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


if __name__ == "__main__":
    unittest.main()
