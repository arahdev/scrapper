from __future__ import annotations

from collections.abc import Iterable

from app.db import db_connection

EXTRACTION_FIELD_TABLES = ("social_contents", "social_comments", "social_target_accounts")
EXTRACTION_FIELD_EXCLUDED_COLUMNS = {
    "id",
    "target_account_id",
    "content_id",
    "platform",
    "detail_status",
    "comment_status",
    "status",
    "started_at",
    "finished_at",
    "retry_count",
    "error_message",
    "config_id",
    "raw_data",
    "first_discovered_at",
    "last_seen_at",
    "created_at",
    "updated_at",
}


def _build_label(column_name: str) -> str:
    return column_name


def list_extraction_fields() -> list[dict[str, str]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select table_name, column_name
                from information_schema.columns
                where table_schema = 'public'
                  and table_name = any(%s)
                order by table_name asc, ordinal_position asc
                """,
                (list(EXTRACTION_FIELD_TABLES),),
            )
            rows: Iterable[tuple[str, str]] = cursor.fetchall()

    items: list[dict[str, str]] = []
    for table_name, column_name in rows:
        if column_name in EXTRACTION_FIELD_EXCLUDED_COLUMNS:
            continue
        items.append(
            {
                "table": table_name,
                "column": column_name,
                "label": _build_label(column_name),
            }
        )
    return items
