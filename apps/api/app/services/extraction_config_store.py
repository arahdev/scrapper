import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.schemas.extraction_configs import (
    ExtractionConfigColumn,
    ExtractionConfigResponse,
    ExtractionMode,
)


def _row_to_extraction_config(row: tuple[Any, ...]) -> ExtractionConfigResponse:
    raw_columns = row[4]
    column_items = json.loads(raw_columns) if isinstance(raw_columns, str) else list(raw_columns)
    return ExtractionConfigResponse(
        id=row[0],
        name=row[1],
        extraction_mode=row[2],
        candidate_selector=row[3],
        columns=[ExtractionConfigColumn(**item) for item in column_items],
        next_button_selector=row[5],
        created_at=row[6],
        updated_at=row[7],
    )


def list_extraction_configs() -> list[ExtractionConfigResponse]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, name, extraction_mode, candidate_selector, columns_json,
                       next_button_selector, created_at, updated_at
                from instagram_extraction_configs
                order by created_at asc
                """
            )
            return [_row_to_extraction_config(row) for row in cursor.fetchall()]


def get_extraction_config(config_id: UUID) -> ExtractionConfigResponse | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, name, extraction_mode, candidate_selector, columns_json,
                       next_button_selector, created_at, updated_at
                from instagram_extraction_configs
                where id = %s
                """,
                (config_id,),
            )
            row = cursor.fetchone()
    return _row_to_extraction_config(row) if row else None


def create_extraction_config(
    *,
    name: str,
    extraction_mode: ExtractionMode,
    candidate_selector: str,
    columns: list[dict[str, str]],
    next_button_selector: str | None,
) -> ExtractionConfigResponse:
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
                insert into instagram_extraction_configs (
                    id, name, extraction_mode, candidate_selector, columns_json,
                    next_button_selector, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, %s, %s, %s)
                returning id, name, extraction_mode, candidate_selector, columns_json,
                          next_button_selector, created_at, updated_at
                """,
                (
                    uuid4(),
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


def delete_extraction_config(config_id: UUID) -> bool:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "delete from instagram_extraction_configs where id = %s",
                (config_id,),
            )
            deleted = cursor.rowcount > 0
        connection.commit()
    return deleted
