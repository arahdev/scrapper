from __future__ import annotations

import sys
import types
import unittest
from contextlib import contextmanager

# This file only inspects SQL generation, so keep it runnable without DB deps.
try:
    import psycopg as _psycopg  # noqa: F401
except ModuleNotFoundError:
    psycopg_module = types.ModuleType("psycopg")

    class Connection:
        pass

    def connect(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("test SQL repository should not open a real database connection")

    psycopg_module.Connection = Connection
    psycopg_module.connect = connect
    rows_module = types.ModuleType("psycopg.rows")
    rows_module.dict_row = object()
    sys.modules["psycopg"] = psycopg_module
    sys.modules["psycopg.rows"] = rows_module

try:
    import app.db as _app_db  # noqa: F401
except ModuleNotFoundError as exc:
    if exc.name not in {"pydantic", "pydantic_settings"}:
        raise

    db_module = types.ModuleType("app.db")


    @contextmanager
    def geo_reference_connection() -> object:
        raise AssertionError("test SQL repository should use the injected fake connection")
        yield


    db_module.geo_reference_connection = geo_reference_connection
    sys.modules["app.db"] = db_module

from app.features.geo_normalizer.models import GeoType
from app.features.geo_normalizer.repository import PsycopgGeoReferenceRepository


class CapturingCursor:
    def __init__(self) -> None:
        self.queries: list[str] = []
        self.statements: list[tuple[str, object]] = []

    def __enter__(self) -> "CapturingCursor":
        return self

    def __exit__(self, *_exc_info: object) -> None:
        return None

    def execute(self, query: str, params: object) -> None:
        self.queries.append(query)
        self.statements.append((query, params))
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

    def test_admin_fuzzy_keeps_parent_code_param_before_levels_array(self) -> None:
        connection = CapturingConnection()
        repository = PsycopgGeoReferenceRepository(connection=connection)

        repository.find_admin_fuzzy("riung", parent_code="53.15", levels=[4])

        query, params = connection.cursor_instance.statements[-1]
        self.assertIn("parent_code = %s", query)
        self.assertIn("level = ANY(%s)", query)
        self.assertEqual(params, ["riung", "riung", "53.15", [4], 10])
        self.assertIsInstance(params[2], str)
        self.assertIsInstance(params[3], list)

    def test_admin_exact_keeps_parent_code_param_before_levels_array(self) -> None:
        connection = CapturingConnection()
        repository = PsycopgGeoReferenceRepository(connection=connection)

        repository.find_admin_by_normalized(["desa riung"], parent_code="53.15", levels=[4])

        query, params = connection.cursor_instance.statements[-1]
        self.assertIn("parent_code = %s", query)
        self.assertIn("level = ANY(%s)", query)
        self.assertEqual(params, [["desa riung"], "53.15", [4], 20])
        self.assertIsInstance(params[1], str)
        self.assertIsInstance(params[2], list)


if __name__ == "__main__":
    unittest.main()
