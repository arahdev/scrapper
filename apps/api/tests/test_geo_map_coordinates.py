from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from app.features.geo_normalizer.models import GeoStatus, GeoType, NormalizedGeoResult
from app.geo.map_backfill import process_map_coordinate_candidates, run_map_backfill
from app.geo.map_coordinates import (
    GeoNormalizationMapRecord,
    MapCoordinate,
    resolve_payload_map_coordinate,
    should_update_coordinate,
    should_update_record_coordinate,
)
from app.geo.normalization import GeoNormalizationCandidate, payload_from_result


class FakeCoordinateResolver:
    def __init__(
        self,
        *,
        osm_points: dict[tuple[int, str | None], MapCoordinate] | None = None,
        admin_points: dict[str, MapCoordinate] | None = None,
        country_points: dict[str, MapCoordinate] | None = None,
    ) -> None:
        self.osm_points = osm_points or {}
        self.admin_points = admin_points or {}
        self.country_points = country_points or {}
        self.osm_calls: list[tuple[int, str | None]] = []
        self.admin_calls: list[list[tuple[str, str]]] = []
        self.country_calls: list[str | None] = []

    def resolve_osm_coordinate(self, osm_id: int, geo_type: str | None) -> MapCoordinate | None:
        self.osm_calls.append((osm_id, geo_type))
        return self.osm_points.get((osm_id, geo_type)) or self.osm_points.get((osm_id, None))

    def resolve_admin_coordinate(self, region_codes: list[tuple[str, str]]) -> MapCoordinate | None:
        self.admin_calls.append(region_codes)
        for code, _resolution in region_codes:
            if code in self.admin_points:
                return self.admin_points[code]
        return None

    def resolve_country_coordinate(self, country: str | None) -> MapCoordinate | None:
        self.country_calls.append(country)
        return self.country_points.get(country or "")


class GeoMapCoordinateTests(unittest.TestCase):
    def test_poi_coordinate_exact_from_primary_osm_point(self) -> None:
        payload = payload_from_result(
            GeoNormalizationCandidate(101, 501, "Monas", "Jakarta"),
            NormalizedGeoResult(
                raw_location="Monas",
                geo_type=GeoType.POI,
                matched_name="Monas",
                osm_id=2001,
                latitude=-6.175,
                longitude=106.827,
                status=GeoStatus.MATCHED,
            ),
        )

        self.assertEqual(payload["latitude"], -6.175)
        self.assertEqual(payload["longitude"], 106.827)
        self.assertEqual(payload["map_resolution"], "POI")
        self.assertEqual(payload["coordinate_source"], "OSM")
        self.assertEqual(payload["coordinate_accuracy"], "EXACT")

    def test_street_coordinate_uses_representative_osm_geometry(self) -> None:
        resolver = FakeCoordinateResolver(
            osm_points={
                (1006, GeoType.STREET.value): MapCoordinate(
                    -6.19,
                    106.82,
                    "STREET",
                    "OSM",
                    "REPRESENTATIVE",
                )
            }
        )

        payload = payload_from_result(
            GeoNormalizationCandidate(101, 501, "Jalan Sudirman", "Jakarta Pusat"),
            NormalizedGeoResult(
                raw_location="Jalan Sudirman",
                geo_type=GeoType.STREET,
                matched_name="Jalan Sudirman",
                osm_id=1006,
                status=GeoStatus.MATCHED,
            ),
            coordinate_resolver=resolver,
        )

        self.assertEqual(payload["map_resolution"], "STREET")
        self.assertEqual(payload["coordinate_source"], "OSM")
        self.assertEqual(payload["coordinate_accuracy"], "REPRESENTATIVE")
        self.assertEqual(resolver.osm_calls, [(1006, GeoType.STREET.value)])

    def test_village_boundary_coordinate_for_matched_admin(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={
                "32.01.06.2001": MapCoordinate(-6.42, 106.97, "VILLAGE", "ADMIN_BOUNDARY", "REPRESENTATIVE")
            }
        )

        payload = _admin_payload(
            status="MATCHED",
            village_code="32.01.06.2001",
            district_code="32.01.06",
            regency_code="32.01",
            province_code="32",
        )
        coordinate = resolve_payload_map_coordinate(payload, resolver)

        self.assertEqual(coordinate.map_resolution, "VILLAGE")
        self.assertEqual(resolver.admin_calls[0][0], ("32.01.06.2001", "VILLAGE"))

    def test_village_missing_falls_back_to_district(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={
                "32.01.06": MapCoordinate(-6.40, 106.96, "DISTRICT", "ADMIN_BOUNDARY", "REPRESENTATIVE")
            }
        )

        coordinate = resolve_payload_map_coordinate(
            _admin_payload(
                status="MATCHED",
                village_code="32.01.06.2001",
                district_code="32.01.06",
                regency_code="32.01",
                province_code="32",
            ),
            resolver,
        )

        self.assertEqual(coordinate.map_resolution, "DISTRICT")

    def test_district_missing_falls_back_to_regency_city(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={
                "32.01": MapCoordinate(-6.49, 106.85, "REGENCY_CITY", "ADMIN_BOUNDARY", "REPRESENTATIVE")
            }
        )

        coordinate = resolve_payload_map_coordinate(
            _admin_payload(
                status="MATCHED",
                district_code="32.01.06",
                regency_code="32.01",
                province_code="32",
            ),
            resolver,
        )

        self.assertEqual(coordinate.map_resolution, "REGENCY_CITY")

    def test_regency_missing_falls_back_to_province(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={
                "32": MapCoordinate(-6.90, 107.60, "PROVINCE", "ADMIN_BOUNDARY", "REPRESENTATIVE")
            }
        )

        coordinate = resolve_payload_map_coordinate(
            _admin_payload(
                status="MATCHED",
                regency_code="32.01",
                province_code="32",
            ),
            resolver,
        )

        self.assertEqual(coordinate.map_resolution, "PROVINCE")

    def test_partial_match_uses_most_specific_resolved_parent_as_approximate(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={
                "52.02": MapCoordinate(-8.70, 116.28, "REGENCY_CITY", "ADMIN_BOUNDARY", "REPRESENTATIVE")
            }
        )

        payload = _admin_payload(
            status="PARTIAL_MATCH",
            regency_code="52.02",
            province_code="52",
        )
        coordinate = resolve_payload_map_coordinate(payload, resolver)

        self.assertEqual(payload["status"], "PARTIAL_MATCH")
        self.assertEqual(coordinate.map_resolution, "REGENCY_CITY")
        self.assertEqual(coordinate.coordinate_accuracy, "APPROXIMATE")

    def test_ambiguous_and_unresolved_do_not_get_coordinate(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={"32": MapCoordinate(-6.90, 107.60, "PROVINCE", "ADMIN_BOUNDARY", "REPRESENTATIVE")}
        )

        self.assertIsNone(resolve_payload_map_coordinate(_admin_payload(status="AMBIGUOUS", province_code="32"), resolver))
        self.assertIsNone(resolve_payload_map_coordinate(_admin_payload(status="UNRESOLVED", province_code="32"), resolver))

    def test_more_specific_existing_coordinate_is_not_overwritten_by_lower_fallback(self) -> None:
        self.assertFalse(should_update_coordinate("POI", "REGENCY_CITY", force=False))
        self.assertTrue(should_update_coordinate("POI", "REGENCY_CITY", force=True))
        self.assertTrue(should_update_coordinate("PROVINCE", "REGENCY_CITY", force=False))

    def test_existing_same_resolution_with_missing_metadata_can_be_filled(self) -> None:
        record = GeoNormalizationMapRecord(
            id=1,
            status="MATCHED",
            map_resolution="REGENCY_CITY",
            latitude=None,
            longitude=None,
        )
        coordinate = MapCoordinate(-6.49, 106.85, "REGENCY_CITY", "ADMIN_BOUNDARY", "REPRESENTATIVE")

        self.assertTrue(should_update_record_coordinate(record, coordinate))

    def test_map_backfill_idempotent_skips_lower_precision_candidate(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={"32.01": MapCoordinate(-6.49, 106.85, "REGENCY_CITY", "ADMIN_BOUNDARY", "REPRESENTATIVE")}
        )
        update = MagicMock(return_value=True)

        summary = process_map_coordinate_candidates(
            [
                GeoNormalizationMapRecord(
                    id=1,
                    status="MATCHED",
                    geo_type=GeoType.POI.value,
                    geo_reference_id="2001",
                    province_code="32",
                    regency_code="32.01",
                    latitude=-6.175,
                    longitude=106.827,
                    map_resolution="POI",
                    coordinate_source="OSM",
                    coordinate_accuracy="EXACT",
                )
            ],
            resolver=resolver,
            update_coordinate=update,
        )

        self.assertEqual(summary.updated, 0)
        self.assertEqual(summary.skipped, 1)
        update.assert_not_called()

    def test_map_backfill_dry_run_does_not_update_or_call_llm(self) -> None:
        resolver = FakeCoordinateResolver(
            admin_points={"32": MapCoordinate(-6.90, 107.60, "PROVINCE", "ADMIN_BOUNDARY", "REPRESENTATIVE")}
        )
        update = MagicMock(return_value=True)
        normalizer_or_llm = MagicMock()

        summary = run_map_backfill(
            records=[
                GeoNormalizationMapRecord(
                    id=1,
                    status="MATCHED",
                    geo_type=GeoType.ADMIN.value,
                    geo_reference_id="32",
                    province_code="32",
                )
            ],
            resolver=resolver,
            update_coordinate=update,
            dry_run=True,
        )

        self.assertEqual(summary.resolved, 1)
        self.assertEqual(summary.updated, 0)
        update.assert_not_called()
        normalizer_or_llm.assert_not_called()


def _admin_payload(
    *,
    status: str,
    province_code: str | None = None,
    regency_code: str | None = None,
    district_code: str | None = None,
    village_code: str | None = None,
) -> dict[str, object]:
    return {
        "status": status,
        "geo_type": GeoType.ADMIN.value,
        "geo_reference_id": village_code or district_code or regency_code or province_code,
        "country": "Indonesia",
        "province_code": province_code,
        "regency_code": regency_code,
        "district_code": district_code,
        "village_code": village_code,
    }


if __name__ == "__main__":
    unittest.main()
