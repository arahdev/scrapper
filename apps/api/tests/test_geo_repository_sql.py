from __future__ import annotations

import unittest

from app.features.geo_normalizer.models import GeoType
from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository


class CapturingCursor:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def __enter__(self) -> "CapturingCursor":
        return self

    def __exit__(self, *_exc_info: object) -> None:
        return None

    def execute(self, query: str, params: object) -> None:
        self.queries.append(query)
        if " % %s" in query:
            raise AssertionError("pg_trgm % operator must be escaped as %% before Psycopg placeholders")

    def fetchall(self) -> list[dict[str, object]]:
        return []


class CapturingConnection:
    def __init__(self) -> None:
        self.cursor_instance = CapturingCursor()

    def cursor(self, **_kwargs: object) -> CapturingCursor:
        return self.cursor_instance


class GeoRepositorySqlTests(unittest.TestCase):
    def test_fuzzy_queries_escape_pg_trgm_percent_operator_for_psycopg(self) -> None:
        connection = CapturingConnection()
        repository = PsycopgGeoReferenceRepository(connection=connection)

        repository.find_admin_fuzzy("sleman")
        for feature_kind in (GeoType.STREET, GeoType.PLACE, GeoType.POI, GeoType.NATURAL):
            repository.find_osm_fuzzy(feature_kind, "sleman")
            repository.find_osm_fuzzy(feature_kind, "sleman", context_region_code="34.04")

        joined_queries = "\n".join(connection.cursor_instance.queries)
        self.assertIn("name_normalized %% %s", joined_queries)
        self.assertNotIn("name_normalized % %s", joined_queries)


if __name__ == "__main__":
    unittest.main()
