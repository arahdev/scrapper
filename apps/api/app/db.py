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
        connection.commit()
