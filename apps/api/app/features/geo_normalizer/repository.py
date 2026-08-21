from __future__ import annotations

from contextlib import contextmanager
from collections.abc import Sequence
from typing import Any, Iterator

from psycopg import Connection
from psycopg.rows import dict_row

from app.db import geo_reference_connection
from app.features.geo_normalizer.models import AdminRegion, GeoType, OsmFeature


OSM_TABLES: dict[GeoType, tuple[str, str, str]] = {
    GeoType.STREET: ("osm_streets", "highway_type", "NULL::text"),
    GeoType.PLACE: ("osm_places", "place_type", "NULL::text"),
    GeoType.POI: ("osm_pois", "category", "subcategory"),
    GeoType.NATURAL: ("osm_natural_features", "category", "subcategory"),
}


class PsycopgGeoReferenceRepository:
    def __init__(self, connection: Connection | None = None) -> None:
        self.connection = connection

    def find_admin_by_normalized(
        self,
        normalized_names: Sequence[str],
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 20,
    ) -> list[AdminRegion]:
        names = [name for name in normalized_names if name]
        if not names:
            return []

        conditions = ["name_normalized = ANY(%s)"]
        params: list[Any] = [names]
        self._append_admin_filters(
            conditions,
            params,
            parent_code=parent_code,
            levels=levels,
            qualified=False,
        )
        sql = f"""
            SELECT code, name, name_normalized, level, region_type, parent_code
            FROM admin_regions
            WHERE {" AND ".join(conditions)}
            ORDER BY level, code
            LIMIT %s
        """
        params.append(limit)
        return self._fetch_admin(sql, params)

    def find_admin_alias(
        self,
        alias_normalized: str,
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 20,
    ) -> list[AdminRegion]:
        if not alias_normalized:
            return []

        conditions = ["alias.alias_normalized = %s"]
        params: list[Any] = [alias_normalized]
        self._append_admin_filters(
            conditions,
            params,
            parent_code=parent_code,
            levels=levels,
            qualified=True,
        )
        sql = f"""
            SELECT region.code,
                   region.name,
                   region.name_normalized,
                   region.level,
                   region.region_type,
                   region.parent_code
            FROM admin_region_aliases alias
            INNER JOIN admin_regions region
              ON region.code = alias.region_code
            WHERE {" AND ".join(conditions)}
            ORDER BY region.level, region.code
            LIMIT %s
        """
        params.append(limit)
        return self._fetch_admin(sql, params)

    def find_admin_fuzzy(
        self,
        query_normalized: str,
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 10,
    ) -> list[tuple[AdminRegion, float]]:
        if not query_normalized:
            return []

        conditions = ["name_normalized %% %s"]
        params: list[Any] = [query_normalized]
        self._append_admin_filters(
            conditions,
            params,
            parent_code=parent_code,
            levels=levels,
            qualified=False,
        )
        sql = f"""
            SELECT code,
                   name,
                   name_normalized,
                   level,
                   region_type,
                   parent_code,
                   similarity(name_normalized, %s) AS score
            FROM admin_regions
            WHERE {" AND ".join(conditions)}
            ORDER BY score DESC, level, code
            LIMIT %s
        """
        params.extend([query_normalized, limit])
        with self._cursor() as cursor:
            cursor.execute(sql, params)
            return [
                (self._admin_from_row(row), float(row["score"] or 0.0))
                for row in cursor.fetchall()
            ]

    def get_admin_hierarchy(self, region_code: str) -> list[AdminRegion]:
        sql = """
            WITH RECURSIVE hierarchy AS (
              SELECT code, name, name_normalized, level, region_type, parent_code
              FROM admin_regions
              WHERE code = %s
              UNION ALL
              SELECT parent.code,
                     parent.name,
                     parent.name_normalized,
                     parent.level,
                     parent.region_type,
                     parent.parent_code
              FROM admin_regions parent
              INNER JOIN hierarchy child
                ON child.parent_code = parent.code
            )
            SELECT code, name, name_normalized, level, region_type, parent_code
            FROM hierarchy
            ORDER BY level
        """
        return self._fetch_admin(sql, [region_code])

    def find_osm_by_normalized(
        self,
        feature_kind: GeoType,
        normalized_names: Sequence[str],
        *,
        context_region_code: str | None = None,
        limit: int = 20,
    ) -> list[OsmFeature]:
        names = [name for name in normalized_names if name]
        if not names:
            return []

        table, category_column, subcategory_column = self._osm_table(feature_kind)
        select_columns = self._osm_select(feature_kind, category_column, subcategory_column)
        if context_region_code:
            sql = f"""
                WITH candidates AS (
                  SELECT {select_columns}, geometry
                  FROM {table}
                  WHERE name_normalized = ANY(%s)
                  ORDER BY id
                  LIMIT %s
                ),
                context AS (
                  SELECT geometry
                  FROM admin_region_boundaries
                  WHERE region_code = %s
                    AND geometry IS NOT NULL
                  LIMIT 1
                )
                SELECT {self._candidate_select_without_geometry()}
                FROM candidates
                WHERE NOT EXISTS (SELECT 1 FROM context)
                   OR EXISTS (
                     SELECT 1
                     FROM context
                     WHERE ST_Intersects(context.geometry, candidates.geometry)
                   )
                LIMIT %s
            """
            params: list[Any] = [names, max(limit * 5, 50), context_region_code, limit]
        else:
            sql = f"""
                SELECT {select_columns}
                FROM {table}
                WHERE name_normalized = ANY(%s)
                ORDER BY id
                LIMIT %s
            """
            params = [names, limit]
        return self._fetch_osm(sql, params, feature_kind)

    def find_osm_fuzzy(
        self,
        feature_kind: GeoType,
        query_normalized: str,
        *,
        context_region_code: str | None = None,
        limit: int = 10,
    ) -> list[tuple[OsmFeature, float]]:
        if not query_normalized:
            return []

        table, category_column, subcategory_column = self._osm_table(feature_kind)
        select_columns = self._osm_select(feature_kind, category_column, subcategory_column)
        if context_region_code:
            sql = f"""
                WITH candidates AS (
                  SELECT {select_columns},
                         geometry,
                         similarity(name_normalized, %s) AS score
                  FROM {table}
                  WHERE name_normalized %% %s
                  ORDER BY score DESC, id
                  LIMIT %s
                ),
                context AS (
                  SELECT geometry
                  FROM admin_region_boundaries
                  WHERE region_code = %s
                    AND geometry IS NOT NULL
                  LIMIT 1
                )
                SELECT {self._candidate_select_without_geometry()}, score
                FROM candidates
                WHERE NOT EXISTS (SELECT 1 FROM context)
                   OR EXISTS (
                     SELECT 1
                     FROM context
                     WHERE ST_Intersects(context.geometry, candidates.geometry)
                   )
                ORDER BY score DESC, id
                LIMIT %s
            """
            params: list[Any] = [
                query_normalized,
                query_normalized,
                max(limit * 5, 50),
                context_region_code,
                limit,
            ]
        else:
            sql = f"""
                SELECT {select_columns},
                       similarity(name_normalized, %s) AS score
                FROM {table}
                WHERE name_normalized %% %s
                ORDER BY score DESC, id
                LIMIT %s
            """
            params = [query_normalized, query_normalized, limit]

        with self._cursor() as cursor:
            cursor.execute(sql, params)
            return [
                (self._osm_from_row(row, feature_kind), float(row["score"] or 0.0))
                for row in cursor.fetchall()
            ]

    def _append_admin_filters(
        self,
        conditions: list[str],
        params: list[Any],
        *,
        parent_code: str | None,
        levels: Sequence[int] | None,
        qualified: bool,
    ) -> None:
        prefix = "region." if qualified else ""
        if parent_code:
            conditions.append(f"{prefix}parent_code = %s")
            params.append(parent_code)
        if levels:
            conditions.append(f"{prefix}level = ANY(%s)")
            params.append([int(level) for level in levels])

    def _fetch_admin(self, sql: str, params: Sequence[Any]) -> list[AdminRegion]:
        with self._cursor() as cursor:
            cursor.execute(sql, params)
            return [self._admin_from_row(row) for row in cursor.fetchall()]

    def _fetch_osm(self, sql: str, params: Sequence[Any], feature_kind: GeoType) -> list[OsmFeature]:
        with self._cursor() as cursor:
            cursor.execute(sql, params)
            return [self._osm_from_row(row, feature_kind) for row in cursor.fetchall()]

    @contextmanager
    def _cursor(self) -> Iterator[Any]:
        if self.connection is not None:
            with self.connection.cursor(row_factory=dict_row) as cursor:
                yield cursor
            return
        with geo_reference_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                yield cursor

    def _admin_from_row(self, row: dict[str, Any]) -> AdminRegion:
        return AdminRegion(
            code=str(row["code"]),
            name=str(row["name"]),
            name_normalized=str(row["name_normalized"]),
            level=int(row["level"]),
            region_type=str(row["region_type"]),
            parent_code=str(row["parent_code"]) if row["parent_code"] is not None else None,
        )

    def _osm_from_row(self, row: dict[str, Any], feature_kind: GeoType) -> OsmFeature:
        return OsmFeature(
            feature_kind=feature_kind,
            osm_id=int(row["osm_id"]),
            osm_type=str(row["osm_type"]) if row.get("osm_type") is not None else None,
            name=str(row["name"]),
            name_normalized=str(row["name_normalized"]),
            category=str(row["category"]) if row.get("category") is not None else None,
            subcategory=str(row["subcategory"]) if row.get("subcategory") is not None else None,
            latitude=float(row["centroid_lat"]) if row.get("centroid_lat") is not None else None,
            longitude=float(row["centroid_lon"]) if row.get("centroid_lon") is not None else None,
            geometry_geojson=str(row["geometry_geojson"]) if row.get("geometry_geojson") is not None else None,
        )

    def _osm_table(self, feature_kind: GeoType) -> tuple[str, str, str]:
        if feature_kind not in OSM_TABLES:
            raise ValueError(f"unsupported OSM feature kind: {feature_kind}")
        return OSM_TABLES[feature_kind]

    def _osm_select(self, feature_kind: GeoType, category_column: str, subcategory_column: str) -> str:
        return f"""
            id,
            osm_id,
            {'NULL::text' if feature_kind == GeoType.STREET else 'osm_type'} AS osm_type,
            name,
            name_normalized,
            {category_column} AS category,
            {subcategory_column} AS subcategory,
            centroid_lat,
            centroid_lon,
            ST_AsGeoJSON(geometry, 6)::text AS geometry_geojson
        """

    def _candidate_select_without_geometry(self) -> str:
        return """
            id,
            osm_id,
            osm_type,
            name,
            name_normalized,
            category,
            subcategory,
            centroid_lat,
            centroid_lon,
            geometry_geojson
        """
