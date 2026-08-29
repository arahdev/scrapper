from __future__ import annotations

import sys
import types
import unittest
from contextlib import contextmanager
from datetime import date, datetime
from unittest.mock import patch

try:
    import app.db as _app_db
except ModuleNotFoundError as exc:
    if exc.name not in {"pydantic", "pydantic_settings", "psycopg"}:
        raise

    db_module = types.ModuleType("app.db")
    sys.modules["app.db"] = db_module
    _app_db = db_module


@contextmanager
def db_connection() -> object:
    raise AssertionError("geo intelligence repository tests must use the injected fake connection")
    yield


@contextmanager
def geo_reference_connection() -> object:
    raise AssertionError("geo intelligence repository tests should not open geo reference database")
    yield


if not hasattr(_app_db, "db_connection"):
    _app_db.db_connection = db_connection
if not hasattr(_app_db, "geo_reference_connection"):
    _app_db.geo_reference_connection = geo_reference_connection

from app.features.geo_intelligence import repository


class CapturingCursor:
    def __init__(self, results: list[list[tuple[object, ...]]]) -> None:
        self.results = results
        self.queries: list[str] = []
        self.params: list[list[object]] = []

    def __enter__(self) -> "CapturingCursor":
        return self

    def __exit__(self, *_exc_info: object) -> None:
        return None

    def execute(self, query: str, params: list[object]) -> None:
        self.queries.append(query)
        self.params.append(list(params))

    def fetchone(self) -> tuple[object, ...] | None:
        rows = self.results.pop(0)
        return rows[0] if rows else None

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.results.pop(0)


class CapturingConnection:
    def __init__(self, cursor: CapturingCursor) -> None:
        self.cursor_instance = cursor

    def __enter__(self) -> "CapturingConnection":
        return self

    def __exit__(self, *_exc_info: object) -> None:
        return None

    def cursor(self) -> CapturingCursor:
        return self.cursor_instance


class GeoIntelligenceRepositoryTests(unittest.TestCase):
    def _patch_connection(
        self,
        results: list[list[tuple[object, ...]]],
        geo_results: list[list[tuple[object, ...]]] | None = None,
    ):
        cursor = CapturingCursor(results)
        connection = CapturingConnection(cursor)
        patcher = patch("app.features.geo_intelligence.repository.db_connection", return_value=connection)
        self.addCleanup(patcher.stop)
        patcher.start()
        self.geo_cursor = CapturingCursor(geo_results or [[]])
        geo_connection = CapturingConnection(self.geo_cursor)
        geo_patcher = patch(
            "app.features.geo_intelligence.repository.geo_reference_connection",
            return_value=geo_connection,
        )
        self.addCleanup(geo_patcher.stop)
        geo_patcher.start()
        return cursor

    def test_province_aggregation_uses_region_code_and_excludes_non_indonesia_statuses(self) -> None:
        cursor = self._patch_connection(
            [[("32", "Jawa Barat", None, 2, 1, 1, 0, 1)]],
            [[("32", "Jawa Barat", -6.9, 107.6, '{"type":"Polygon","coordinates":[]}')]],
        )
        filters = repository.build_filters(platform="instagram")

        items = repository.list_regions(filters, level="province", limit=10)

        self.assertEqual(items[0]["region_code"], "32")
        self.assertEqual(items[0]["latitude"], -6.9)
        self.assertEqual(items[0]["boundary_geojson"], '{"type":"Polygon","coordinates":[]}')
        query = cursor.queries[0]
        self.assertIn("g.status in ('MATCHED', 'PARTIAL_MATCH', 'AMBIGUOUS')", query)
        self.assertIn("coalesce(g.country, 'Indonesia') = 'Indonesia'", query)
        self.assertIn("province_code as region_code", query)
        self.assertIn("where province_code is not null", query)
        self.assertIn("group by province_code, null::varchar", query)
        self.assertIn("count(*) filter (where status = 'AMBIGUOUS')", query)
        self.assertNotIn("location_raw", query)
        self.assertNotIn("canonical_name as region_code", query)
        self.assertNotIn("group by province_code, province", query)
        self.assertIn("ST_PointOnSurface", self.geo_cursor.queries[0])
        self.assertIn("admin_region_boundaries", self.geo_cursor.queries[0])

    def test_regency_aggregation_uses_parent_region_filters_and_partial_match_clause(self) -> None:
        cursor = self._patch_connection(
            [[("32.04", "Kabupaten Bandung", "32", 3, 2, 1, 1, 1)]],
            [[("32.04", "Kabupaten Bandung", -7.0, 107.6, None)]],
        )
        filters = repository.build_filters(
            start_date=date(2026, 8, 1),
            end_date=date(2026, 8, 24),
            platform="instagram",
            primary_topic="Bencana",
            subtopic="Banjir",
            issue_id=42,
        )

        items = repository.list_regions(filters, level="regency", limit=20)

        self.assertEqual(items[0]["parent_code"], "32")
        query = cursor.queries[0]
        self.assertIn("regency_code as region_code", query)
        self.assertIn("province_code as parent_code", query)
        self.assertIn("where regency_code is not null", query)
        self.assertIn("g.status in ('MATCHED', 'PARTIAL_MATCH', 'AMBIGUOUS')", query)
        self.assertIn("e.primary_topic = %s", query)
        self.assertIn("e.subtopic = %s", query)
        self.assertIn("ass.issue_id = %s", query)
        self.assertEqual(
            cursor.params[0],
            [date(2026, 8, 1), date(2026, 8, 24), "instagram", "Bencana", "Banjir", 42, 20],
        )

    def test_summary_returns_top_regions_and_status_counts(self) -> None:
        self._patch_connection(
            [
                [(8, 5, 2, 1, 2, 3)],
                [("31", "DKI Jakarta", None, 6, 3, 4, 1, 1)],
                [("31.71", "Kota Administrasi Jakarta Pusat", "31", 4, 2, 3, 1, 0)],
            ],
            [
                [("31", "DKI Jakarta", -6.2, 106.8, None)],
                [("31.71", "Kota Administrasi Jakarta Pusat", -6.18, 106.83, None)],
            ],
        )
        filters = repository.build_filters()

        summary = repository.get_summary(filters)

        self.assertEqual(summary["total_geocoded_content"], 8)
        self.assertEqual(summary["matched"], 5)
        self.assertEqual(summary["partial_match"], 2)
        self.assertEqual(summary["ambiguous"], 1)
        self.assertEqual(summary["region_count"], 2)
        self.assertEqual(summary["issue_count"], 3)
        self.assertEqual(summary["top_province"]["region_code"], "31")
        self.assertEqual(summary["top_regency"]["region_code"], "31.71")

    def test_points_require_coordinates_status_and_support_bbox(self) -> None:
        cursor = self._patch_connection(
            [[(1001, "Monas", -6.1754, 106.8272, "POI", "EXACT", "MATCHED", "DKI Jakarta", "Jakarta Pusat", "Politik", None)]]
        )
        filters = repository.build_filters(platform="instagram")

        points = repository.list_points(
            filters,
            limit=100,
            north=-6.0,
            south=-6.4,
            east=107.0,
            west=106.6,
        )

        self.assertEqual(points[0]["social_content_id"], 1001)
        query = cursor.queries[0]
        self.assertIn("latitude is not null", query)
        self.assertIn("longitude is not null", query)
        self.assertIn("g.status in ('MATCHED', 'PARTIAL_MATCH', 'AMBIGUOUS')", query)
        self.assertIn("status = 'MATCHED'", query)
        self.assertIn("canonical_name is not null", query)
        self.assertIn("coordinate_source = 'OSM'", query)
        self.assertIn("g.coordinate_source", query)
        self.assertIn("coalesce(g.country, 'Indonesia') = 'Indonesia'", query)
        self.assertIn("map_resolution in ('POI', 'STREET')", query)
        self.assertIn("latitude <= %s", query)
        self.assertIn("latitude >= %s", query)
        self.assertEqual(cursor.params[0], ["instagram", -6.0, -6.4, 107.0, 106.6, 100])

    def test_aggregation_groups_by_region_code_not_region_name(self) -> None:
        cursor = self._patch_connection(
            [[("32.04", "Kabupaten Bandung", "32", 5, 2, 3, 1, 1)]],
            [[("32.04", "Kabupaten Bandung", -7.0, 107.6, None)]],
        )
        filters = repository.build_filters()

        repository.list_regions(filters, level="regency", limit=10)

        query = cursor.queries[0]
        self.assertIn("coalesce(min(nullif(btrim(regency), '')), regency_code) as region_name", query)
        self.assertIn("group by regency_code, province_code", query)
        self.assertNotIn("group by regency_code, regency, province_code", query)

    def test_district_and_village_aggregation_use_canonical_parent_codes(self) -> None:
        cursor = self._patch_connection(
            [
                [("32.01.06", "Kecamatan Cileungsi", "32.01", 4, 1, 2, 1, 1)],
                [("32.01.06.2001", "Desa Situsari", "32.01.06", 2, 1, 1, 1, 0)],
            ],
            [
                [("32.01.06", "Kecamatan Cileungsi", -6.4, 106.96, None)],
                [("32.01.06.2001", "Desa Situsari", -6.42, 106.97, None)],
            ],
        )
        filters = repository.build_filters()

        district_items = repository.list_regions(filters, level="district", limit=10)
        village_items = repository.list_regions(filters, level="village", limit=10)

        self.assertEqual(district_items[0]["parent_code"], "32.01")
        self.assertEqual(village_items[0]["parent_code"], "32.01.06")
        self.assertIn("district_code as region_code", cursor.queries[0])
        self.assertIn("regency_code as parent_code", cursor.queries[0])
        self.assertIn("village_code as region_code", cursor.queries[1])
        self.assertIn("district_code as parent_code", cursor.queries[1])

    def test_region_contents_use_canonical_regency_filter_and_pagination(self) -> None:
        cursor = self._patch_connection(
            [
                [(21,)],
                [
                    (
                        1001,
                        "instagram",
                        "lombok.update",
                        "Banjir menggenangi jalan utama Lombok Tengah.",
                        datetime(2026, 8, 23, 12, 30),
                        "https://instagram.com/p/abc",
                        "image",
                        "photo",
                        "https://cdn.example.test/abc.jpg",
                        120,
                        8,
                        3,
                        500,
                        1,
                        "ENVIRONMENT_DISASTER",
                        "FLOOD",
                        "Sungai",
                        "Banjir",
                        date(2026, 8, 23),
                        "DONE",
                        42,
                        "Banjir Lombok",
                        "REGIONAL",
                        "ACTIVE",
                        "ASSIGNED",
                        "PARTIAL_MATCH",
                    )
                ],
            ]
        )
        filters = repository.build_filters(
            start_date=date(2026, 8, 1),
            end_date=date(2026, 8, 24),
            platform="instagram",
            primary_topic="ENVIRONMENT_DISASTER",
            issue_id=42,
        )

        result = repository.list_contents(
            filters,
            level="regency",
            region_code="52.02",
            page=2,
            page_size=20,
        )

        self.assertEqual(result["total"], 21)
        self.assertEqual(result["total_items"], 21)
        self.assertEqual(result["total_pages"], 2)
        self.assertEqual(result["items"][0]["id"], 1001)
        self.assertEqual(result["items"][0]["geo_status"], "PARTIAL_MATCH")
        self.assertEqual(result["items"][0]["media_url"], "https://cdn.example.test/abc.jpg")
        count_query = cursor.queries[0]
        list_query = cursor.queries[1]
        self.assertIn("where regency_code = %s", count_query)
        self.assertIn("where regency_code = %s", list_query)
        self.assertIn("g.status in ('MATCHED', 'PARTIAL_MATCH', 'AMBIGUOUS')", list_query)
        self.assertIn("c.published_at >= %s::date", list_query)
        self.assertIn("c.platform = %s", list_query)
        self.assertIn("e.primary_topic = %s", list_query)
        self.assertIn("ass.issue_id = %s", list_query)
        self.assertNotIn("location_raw", list_query)
        self.assertNotIn("map_resolution in ('POI', 'STREET')", list_query)
        self.assertEqual(
            cursor.params[0],
            [date(2026, 8, 1), date(2026, 8, 24), "instagram", "ENVIRONMENT_DISASTER", 42, "52.02"],
        )
        self.assertEqual(
            cursor.params[1],
            [date(2026, 8, 1), date(2026, 8, 24), "instagram", "ENVIRONMENT_DISASTER", 42, "52.02", 20, 20],
        )

    def test_region_contents_support_province_district_and_village_codes(self) -> None:
        cursor = self._patch_connection(
            [
                [(0,)],
                [],
                [(0,)],
                [],
                [(0,)],
                [],
            ]
        )
        filters = repository.build_filters()

        repository.list_contents(filters, level="province", region_code="32", page=1, page_size=10)
        repository.list_contents(filters, level="district", region_code="32.01.06", page=1, page_size=10)
        repository.list_contents(filters, level="village", region_code="32.01.06.2001", page=1, page_size=10)

        self.assertIn("where province_code = %s", cursor.queries[0])
        self.assertIn("where district_code = %s", cursor.queries[2])
        self.assertIn("where village_code = %s", cursor.queries[4])


if __name__ == "__main__":
    unittest.main()
