from __future__ import annotations

import unittest
from unittest.mock import patch

from app.features.geo_normalizer.models import GeoStatus, GeoType, NormalizedGeoResult
from app.geo.backfill import run_geo_backfill
from app.geo.normalization import (
    ERROR_STATUS,
    GeoNormalizationCandidate,
    error_payload,
    payload_from_result,
    process_geo_normalization_candidates,
)


class FakeNormalizer:
    def __init__(self, result: NormalizedGeoResult | Exception) -> None:
        self.result = result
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
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class GeoNormalizationTests(unittest.TestCase):
    def setUp(self) -> None:
        logger_patcher = patch("app.geo.normalization.logger")
        self.addCleanup(logger_patcher.stop)
        logger_patcher.start()

    def test_matched_result_payload_keeps_primary_coordinate(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Monas", "Jakarta", {"city": "Jakarta"})
        result = NormalizedGeoResult(
            raw_location="Monas",
            geo_type=GeoType.POI,
            country="Indonesia",
            province="Daerah Khusus Ibukota Jakarta",
            matched_name="Monas",
            osm_id=2001,
            latitude=-6.175,
            longitude=106.827,
            match_method="OSM_EXACT",
            confidence=0.99,
            status=GeoStatus.MATCHED,
        )

        payload = payload_from_result(candidate, result)

        self.assertEqual(payload["status"], "MATCHED")
        self.assertEqual(payload["canonical_name"], "Monas")
        self.assertEqual(payload["geo_reference_id"], "2001")
        self.assertEqual(payload["latitude"], -6.175)
        self.assertEqual(payload["longitude"], 106.827)

    def test_partial_match_payload_does_not_create_primary_coordinate(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Gedung Tidak Ada", "Jakarta Pusat")
        result = NormalizedGeoResult(
            raw_location="Gedung Tidak Ada",
            geo_type=GeoType.POI,
            country="Indonesia",
            province="Daerah Khusus Ibukota Jakarta",
            regency="Kota Administrasi Jakarta Pusat",
            latitude=-6.18,
            longitude=106.82,
            match_method="ADMIN_CONTEXT_PARTIAL",
            confidence=0.72,
            status=GeoStatus.PARTIAL_MATCH,
        )

        payload = payload_from_result(candidate, result)

        self.assertEqual(payload["status"], "PARTIAL_MATCH")
        self.assertIsNone(payload["canonical_name"])
        self.assertIsNone(payload["geo_reference_id"])
        self.assertIsNone(payload["latitude"])
        self.assertIsNone(payload["longitude"])
        self.assertEqual(payload["regency"], "Kota Administrasi Jakarta Pusat")

    def test_foreign_result_payload_is_stored_as_foreign(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Guilin", "China")
        result = NormalizedGeoResult(
            raw_location="Guilin",
            geo_type=GeoType.FOREIGN,
            status=GeoStatus.FOREIGN,
        )

        payload = payload_from_result(candidate, result)

        self.assertEqual(payload["status"], "FOREIGN")
        self.assertIsNone(payload["country"])
        self.assertIsNone(payload["canonical_name"])

    def test_process_passes_location_context_and_account_geo_context(self) -> None:
        candidate = GeoNormalizationCandidate(
            101,
            501,
            "Jalan Sudirman",
            "Jakarta Pusat",
            {"city": "Jakarta", "province": "DKI Jakarta", "country": "Indonesia"},
        )
        normalizer = FakeNormalizer(
            NormalizedGeoResult(
                raw_location="Jalan Sudirman",
                geo_type=GeoType.STREET,
                status=GeoStatus.UNRESOLVED,
            )
        )
        saved: list[dict[str, object]] = []

        summary = process_geo_normalization_candidates(
            [candidate],
            normalizer=normalizer,
            save_payload=saved.append,
        )

        self.assertEqual(summary.processed, 1)
        self.assertEqual(
            normalizer.calls[0],
            {
                "raw_location": "Jalan Sudirman",
                "location_context": "Jakarta Pusat",
                "account_geo_context": {
                    "city": "Jakarta",
                    "province": "DKI Jakarta",
                    "country": "Indonesia",
                },
            },
        )
        self.assertEqual(saved[0]["status"], "UNRESOLVED")

    def test_process_saves_error_without_raising(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Desa Riung", "Manggarai")
        normalizer = FakeNormalizer(RuntimeError("SQL type mismatch"))
        saved: list[dict[str, object]] = []

        summary = process_geo_normalization_candidates(
            [candidate],
            normalizer=normalizer,
            save_payload=saved.append,
        )

        self.assertEqual(summary.failed, 1)
        self.assertEqual(summary.saved, 1)
        self.assertEqual(saved[0]["status"], ERROR_STATUS)
        self.assertIn("SQL type mismatch", saved[0]["error_message"])

    def test_blank_location_skips_normalizer(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "   ", None)
        normalizer = FakeNormalizer(RuntimeError("should not run"))
        saved: list[dict[str, object]] = []

        summary = process_geo_normalization_candidates(
            [candidate],
            normalizer=normalizer,
            save_payload=saved.append,
        )

        self.assertEqual(summary.skipped, 1)
        self.assertEqual(normalizer.calls, [])
        self.assertEqual(saved, [])

    def test_backfill_dry_run_does_not_normalize_or_write(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Jakarta", None)
        normalizer = FakeNormalizer(RuntimeError("should not run"))
        saved: list[dict[str, object]] = []

        summary = run_geo_backfill(
            candidates=[candidate],
            normalizer=normalizer,
            save_payload=saved.append,
            dry_run=True,
        )

        self.assertEqual(summary.selected, 1)
        self.assertTrue(summary.dry_run)
        self.assertEqual(normalizer.calls, [])
        self.assertEqual(saved, [])

    def test_backfill_processes_old_rows_with_null_location_context(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Jakarta", None)
        normalizer = FakeNormalizer(
            NormalizedGeoResult(
                raw_location="Jakarta",
                geo_type=GeoType.ADMIN,
                status=GeoStatus.AMBIGUOUS,
                ambiguity_count=2,
            )
        )
        saved: list[dict[str, object]] = []

        summary = run_geo_backfill(
            candidates=[candidate],
            normalizer=normalizer,
            save_payload=saved.append,
        )

        self.assertEqual(summary.processed, 1)
        self.assertIsNone(normalizer.calls[0]["location_context"])
        self.assertEqual(saved[0]["status"], "AMBIGUOUS")

    def test_upsert_style_save_prevents_duplicate_normalization_records(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Jakarta", None)
        payload = payload_from_result(
            candidate,
            NormalizedGeoResult(
                raw_location="Jakarta",
                geo_type=GeoType.ADMIN,
                matched_name="Daerah Khusus Ibukota Jakarta",
                matched_code="31",
                status=GeoStatus.MATCHED,
                confidence=1.0,
            ),
        )
        saved_by_key: dict[tuple[int, str], dict[str, object]] = {}

        def upsert(payload: dict[str, object]) -> None:
            key = (int(payload["content_enrichment_id"]), str(payload["normalizer_version"]))
            saved_by_key[key] = payload

        upsert(payload)
        upsert({**payload, "canonical_name": "Jakarta"})

        self.assertEqual(len(saved_by_key), 1)
        self.assertEqual(next(iter(saved_by_key.values()))["canonical_name"], "Jakarta")

    def test_error_payload_uses_error_status(self) -> None:
        candidate = GeoNormalizationCandidate(101, 501, "Jakarta", None)

        payload = error_payload(candidate, RuntimeError("boom"))

        self.assertEqual(payload["status"], ERROR_STATUS)
        self.assertEqual(payload["error_message"], "boom")


if __name__ == "__main__":
    unittest.main()
