import os
import re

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


def connect():
    load_dotenv(".env", override=True)
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is missing from .env")

    return psycopg.connect(
        url,
        cursor_factory=CompatCursor,
        row_factory=hybrid_row,
        connect_timeout=15,
    )
