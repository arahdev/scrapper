from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import Connection

from app.config import settings


def get_db_connection() -> Connection:
    return psycopg.connect(settings.database_url)


@contextmanager
def db_connection() -> Iterator[Connection]:
    connection = get_db_connection()
    try:
        yield connection
    finally:
        connection.close()


def initialize_database() -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                create table if not exists instagram_accounts (
                    id uuid primary key,
                    platform text not null default 'instagram',
                    account_key text not null unique,
                    label text not null,
                    username text,
                    storage_state_path text not null unique,
                    session_status text not null default 'SESSION_NOT_FOUND',
                    last_checked_at timestamptz,
                    created_at timestamptz not null,
                    updated_at timestamptz not null
                )
                """
            )
            cursor.execute(
                "alter table instagram_accounts add column if not exists platform text not null default 'instagram'"
            )
            cursor.execute(
                "update instagram_accounts set platform = 'instagram' where coalesce(platform, '') = ''"
            )
            cursor.execute(
                """
                create table if not exists instagram_target_accounts (
                    id uuid primary key,
                    platform text not null default 'instagram',
                    label text not null,
                    username text not null unique,
                    target_url text not null unique,
                    created_at timestamptz not null,
                    updated_at timestamptz not null
                )
                """
            )
            cursor.execute(
                "alter table instagram_target_accounts add column if not exists platform text not null default 'instagram'"
            )
            cursor.execute(
                "update instagram_target_accounts set platform = 'instagram' where coalesce(platform, '') = ''"
            )
            cursor.execute(
                """
                create table if not exists instagram_extraction_configs (
                    id uuid primary key,
                    platform text not null default 'instagram',
                    name text not null,
                    extraction_mode text not null,
                    candidate_selector text not null,
                    columns_json text not null,
                    next_button_selector text,
                    created_at timestamptz not null,
                    updated_at timestamptz not null
                )
                """
            )
            cursor.execute(
                "alter table instagram_extraction_configs add column if not exists platform text not null default 'instagram'"
            )
            cursor.execute(
                "update instagram_extraction_configs set platform = 'instagram' where coalesce(platform, '') = ''"
            )
        connection.commit()
