import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.features.extraction_configs.schemas import (
    ExtractionConfigColumn,
    ExtractionConfigResponse,
    ExtractionMode,
)
from app.features.shared.platforms import PlatformName
from app.repositories.platform_repository import require_social_platform


def _row_to_extraction_config(row: tuple[Any, ...]) -> ExtractionConfigResponse:
    raw_columns = row[5]
    column_items = json.loads(raw_columns) if isinstance(raw_columns, str) else list(raw_columns)
    return ExtractionConfigResponse(
        id=row[0],
        platform=row[1],
        name=row[2],
        extraction_mode=row[3],
        candidate_selector=row[4],
        columns=[ExtractionConfigColumn(**item) for item in column_items],
        next_button_selector=row[6],
        created_at=row[7],
        updated_at=row[8],
    )


def list_extraction_configs(platform: PlatformName = "instagram") -> list[ExtractionConfigResponse]:
    require_social_platform(platform)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, platform, name, extraction_mode, candidate_selector, columns_json,
                       next_button_selector, created_at, updated_at
                from social_extraction_configs
                where platform = %s
                order by lower(trim(name)) asc, created_at asc
                """,
                (platform,),
            )
            return [_row_to_extraction_config(row) for row in cursor.fetchall()]


def get_extraction_config(
    config_id: UUID,
    platform: PlatformName = "instagram",
) -> ExtractionConfigResponse | None:
    require_social_platform(platform)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, platform, name, extraction_mode, candidate_selector, columns_json,
                       next_button_selector, created_at, updated_at
                from social_extraction_configs
                where id = %s and platform = %s
                """,
                (config_id, platform),
            )
            row = cursor.fetchone()
    return _row_to_extraction_config(row) if row else None


def create_extraction_config(
    *,
    platform: PlatformName = "instagram",
    name: str,
    extraction_mode: ExtractionMode,
    candidate_selector: str,
    columns: list[dict[str, str]],
    next_button_selector: str | None,
) -> ExtractionConfigResponse:
    require_social_platform(platform)
    cleaned_name = name.strip()
    cleaned_selector = candidate_selector.strip()
    cleaned_columns = [
        {
            "source_path": str(item.get("source_path") or "").strip(),
            "label": str(item.get("label") or "").strip(),
        }
        for item in columns
    ]
    cleaned_columns = [
        item for item in cleaned_columns if item["source_path"] and item["label"]
    ]
    if not cleaned_name:
        raise ValueError("Nama config wajib diisi.")
    if not cleaned_selector:
        raise ValueError("Candidate selector wajib diisi.")
    if not cleaned_columns:
        raise ValueError("Pilih minimal satu kolom.")

    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select 1
                from social_extraction_configs
                where platform = %s
                  and extraction_mode = %s
                  and lower(trim(name)) = lower(trim(%s))
                limit 1
                """,
                (platform, extraction_mode, cleaned_name),
            )
            if cursor.fetchone():
                raise ValueError(
                    "Nama extraction config sudah dipakai untuk extraction mode ini."
                )
            cursor.execute(
                """
                insert into social_extraction_configs (
                    id, platform, name, extraction_mode, candidate_selector, columns_json,
                    next_button_selector, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                returning id, platform, name, extraction_mode, candidate_selector, columns_json,
                          next_button_selector, created_at, updated_at
                """,
                (
                    uuid4(),
                    platform,
                    cleaned_name,
                    extraction_mode,
                    cleaned_selector,
                    json.dumps(cleaned_columns),
                    (next_button_selector or "").strip() or None,
                    timestamp,
                    timestamp,
                ),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_extraction_config(row)


def update_extraction_config(
    config_id: UUID,
    *,
    platform: PlatformName = "instagram",
    name: str,
    extraction_mode: ExtractionMode,
    candidate_selector: str,
    columns: list[dict[str, str]],
    next_button_selector: str | None,
) -> ExtractionConfigResponse | None:
    require_social_platform(platform)
    cleaned_name = name.strip()
    cleaned_selector = candidate_selector.strip()
    cleaned_columns = [
        {
            "source_path": str(item.get("source_path") or "").strip(),
            "label": str(item.get("label") or "").strip(),
        }
        for item in columns
    ]
    cleaned_columns = [
        item for item in cleaned_columns if item["source_path"] and item["label"]
    ]
    if not cleaned_name:
        raise ValueError("Nama config wajib diisi.")
    if not cleaned_selector:
        raise ValueError("Candidate selector wajib diisi.")
    if not cleaned_columns:
        raise ValueError("Pilih minimal satu kolom.")

    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select 1
                from social_extraction_configs
                where platform = %s
                  and extraction_mode = %s
                  and lower(trim(name)) = lower(trim(%s))
                  and id <> %s
                limit 1
                """,
                (platform, extraction_mode, cleaned_name, config_id),
            )
            if cursor.fetchone():
                raise ValueError(
                    "Nama extraction config sudah dipakai untuk extraction mode ini."
                )
            cursor.execute(
                """
                update social_extraction_configs
                set name = %s,
                    extraction_mode = %s,
                    candidate_selector = %s,
                    columns_json = %s,
                    next_button_selector = %s,
                    updated_at = %s
                where id = %s and platform = %s
                returning id, platform, name, extraction_mode, candidate_selector, columns_json,
                          next_button_selector, created_at, updated_at
                """,
                (
                    cleaned_name,
                    extraction_mode,
                    cleaned_selector,
                    json.dumps(cleaned_columns),
                    (next_button_selector or "").strip() or None,
                    timestamp,
                    config_id,
                    platform,
                ),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_extraction_config(row) if row else None


def delete_extraction_config(config_id: UUID, platform: PlatformName = "instagram") -> bool:
    require_social_platform(platform)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "delete from social_extraction_configs where id = %s and platform = %s",
                (config_id, platform),
            )
            deleted = cursor.rowcount > 0
        connection.commit()
    return deleted
