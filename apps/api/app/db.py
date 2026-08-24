from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import Connection

from app.config import settings


def get_db_connection() -> Connection:
    return psycopg.connect(settings.database_url)


def get_geo_reference_connection() -> Connection:
    return psycopg.connect(settings.geo_reference_database_url)


@contextmanager
def db_connection() -> Iterator[Connection]:
    connection = get_db_connection()
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def geo_reference_connection() -> Iterator[Connection]:
    connection = get_geo_reference_connection()
    try:
        yield connection
    finally:
        connection.close()
