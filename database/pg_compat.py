import os
import re
import atexit
import threading
from psycopg_pool import ConnectionPool

import psycopg
from psycopg import Cursor
from psycopg.rows import dict_row
from dotenv import load_dotenv


def _placeholders(sql):
    return re.sub(r"\?", "%s", sql)


class HybridRow(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def hybrid_row(cursor):
    description = cursor.description

    # INSERT/UPDATE/DELETE without RETURNING have no result columns.
    if description is None:
        return lambda values: HybridRow()

    names = [column.name for column in description]

    def make_row(values):
        return HybridRow(zip(names, values))

    return make_row


class CompatCursor(Cursor):
    def execute(self, query, params=None, *, prepare=None, binary=None):
        if isinstance(query, str):
            query = _placeholders(query)
        return super().execute(
            query, params, prepare=prepare, binary=binary
        )


class CompatConnection(psycopg.Connection):
    def execute(self, query, params=None, *, prepare=None, binary=None):
        return self.cursor().execute(
            query, params, prepare=prepare, binary=binary
        )



_pool = None
_pool_lock = threading.Lock()


def _get_pool():
    global _pool

    with _pool_lock:
        if _pool is not None:
            return _pool

        load_dotenv(".env", override=True)
        url = os.getenv("DATABASE_URL")

        if not url:
            raise RuntimeError("DATABASE_URL is missing")

        pool = ConnectionPool(
            conninfo=url,
            min_size=1,
            max_size=5,
            timeout=12,
            max_idle=300,
            max_lifetime=1800,
            reconnect_timeout=60,
            kwargs={
                "cursor_factory": CompatCursor,
                "row_factory": hybrid_row,
                "connect_timeout": 5,
            },
            check=ConnectionPool.check_connection,
            open=False,
            name="exdells_crm_pool",
        )

        pool.open()
        _pool = pool
        return _pool


class PooledConnection:
    def __init__(self, pool):
        self._pool = pool
        self._connection = pool.getconn(timeout=12)
        self._released = False

    def __getattr__(self, name):
        if self._released:
            raise RuntimeError("Connection already released")
        return getattr(self._connection, name)

    def __enter__(self):
        if self._released:
            raise RuntimeError("Connection already released")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self._connection.commit()
            else:
                self._connection.rollback()
        finally:
            self.close()

        return False

    def close(self):
        if not self._released:
            self._released = True
            self._pool.putconn(self._connection)


def connect():
    return PooledConnection(_get_pool())


def close_pool():
    global _pool

    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


atexit.register(close_pool)
