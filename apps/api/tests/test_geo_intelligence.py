from __future__ import annotations

import sys
import types
import unittest
from contextlib import contextmanager
from datetime import date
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
    def _patch_connection(self, results: list[list[tuple[object, ...]]]):
        cursor = CapturingCursor(results)
        connection = CapturingConnection(cursor)
        patcher = patch("app.features.geo_intelligence.repository.db_connection", return_value=connection)
        self.addCleanup(patcher.stop)
        patcher.start()
        return cursor

    def test_province_aggregation_uses_region_code_and_excludes_non_indonesia_statuses(self) -> None:
        cursor = self._patch_connection(
            [[("32", "Jawa Barat", None, 2, 1, -6.9, 107.6)]]
        )
        filters = repository.build_filters(platform="instagram")

        items = repository.list_regions(filters, level="province", limit=10)

        self.assertEqual(items[0]["region_code"], "32")
        query = cursor.queries[0]
        self.assertIn("g.status in ('MATCHED', 'PARTIAL_MATCH')", query)
        self.assertIn("coalesce(g.country, 'Indonesia') = 'Indonesia'", query)
        self.assertIn("province_code as region_code", query)
        self.assertIn("where province_code is not null", query)
        self.assertIn("group by province_code, null::varchar", query)
        self.assertNotIn("location_raw", query)
        self.assertNotIn("canonical_name as region_code", query)
        self.assertNotIn("group by province_code, province", query)

    def test_regency_aggregation_uses_parent_region_filters_and_partial_match_clause(self) -> None:
        cursor = self._patch_connection(
            [[("32.04", "Kabupaten Bandung", "32", 3, 2, -7.0, 107.6)]]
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
        self.assertIn("g.status in ('MATCHED', 'PARTIAL_MATCH')", query)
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
                [(7, 5, 2)],
                [("31", "DKI Jakarta", None, 6, 3, -6.2, 106.8)],
                [("31.71", "Kota Administrasi Jakarta Pusat", "31", 4, 2, -6.18, 106.83)],
            ]
        )
        filters = repository.build_filters()

        summary = repository.get_summary(filters)

        self.assertEqual(summary["total_geocoded_content"], 7)
        self.assertEqual(summary["matched"], 5)
        self.assertEqual(summary["partial_match"], 2)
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
        self.assertIn("g.status in ('MATCHED', 'PARTIAL_MATCH')", query)
        self.assertIn("coalesce(g.country, 'Indonesia') = 'Indonesia'", query)
        self.assertIn("map_resolution in ('POI', 'STREET', 'VILLAGE', 'DISTRICT', 'REGENCY_CITY', 'PROVINCE')", query)
        self.assertIn("latitude <= %s", query)
        self.assertIn("latitude >= %s", query)
        self.assertEqual(cursor.params[0], ["instagram", -6.0, -6.4, 107.0, 106.6, 100])

    def test_aggregation_groups_by_region_code_not_region_name(self) -> None:
        cursor = self._patch_connection(
            [[("32.04", "Kabupaten Bandung", "32", 5, 2, -7.0, 107.6)]]
        )
        filters = repository.build_filters()

        repository.list_regions(filters, level="regency", limit=10)

        query = cursor.queries[0]
        self.assertIn("coalesce(min(nullif(btrim(regency), '')), regency_code) as region_name", query)
        self.assertIn("group by regency_code, province_code", query)
        self.assertNotIn("group by regency_code, regency, province_code", query)


if __name__ == "__main__":
    unittest.main()
