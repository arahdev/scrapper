from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import Connection

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER


def get_db_connection() -> Connection:
    return psycopg.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )


@contextmanager
def db_connection() -> Iterator[Connection]:
    connection = get_db_connection()
    try:
        yield connection
    finally:
        connection.close()


def test_db_connection() -> dict[str, str | int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select current_database(), current_user")
            database_name, user_name = cursor.fetchone()
    return {
        "database": database_name,
        "user": user_name,
        "host": DB_HOST,
        "port": DB_PORT,
    }


if __name__ == "__main__":
    result = test_db_connection()
    print(
        f"POSTGRES_CONNECTED database={result['database']} "
        f"user={result['user']} host={result['host']} port={result['port']}"
    )
