# models/base.py
from __future__ import annotations
import sqlite3
from typing import Iterable, Any

class DBModel:
    """Base class for SQLite access with sane defaults."""
    def __init__(self, db_file: str):
        self.db_file = db_file

    def connect(self) -> sqlite3.Connection:
        cn = sqlite3.connect(self.db_file)
        cn.row_factory = sqlite3.Row
        return cn

    # helpers
    def _scalar(self, sql: str, params: Iterable[Any] = ()):
        with self.connect() as c:
            r = c.execute(sql, params).fetchone()
            return 0 if (r is None or r[0] is None) else r[0]

    def _rows(self, sql: str, params: Iterable[Any] = ()):
        with self.connect() as c:
            return c.execute(sql, params).fetchall()
