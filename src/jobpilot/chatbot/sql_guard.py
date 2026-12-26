"""Guardrails for model-written SQL. Three independent layers:

1. Static checks here: one statement, must start with SELECT/WITH, no write/DDL/PRAGMA keywords.
2. A row LIMIT is enforced so a bad query cannot dump the whole database into the chat.
3. Execution on a read-only connection (SQLite mode=ro + an authorizer that denies non-reads),
   with a time budget so a runaway query is interrupted.
"""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

import pandas as pd

from .. import config
from ..db import connect

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace\s+into|attach|detach|pragma|vacuum|reindex|truncate|grant)\b",
    re.IGNORECASE,
)


class UnsafeSQLError(ValueError):
    pass


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", " ", sql)
    return re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)


def validate(sql: str, max_rows: int = config.MAX_ROWS) -> str:
    """Return a cleaned, limited SQL string or raise UnsafeSQLError."""
    body = _strip_comments(sql).strip().rstrip(";").strip()
    if not body:
        raise UnsafeSQLError("Empty query.")
    # Remove string literals before keyword/semicolon checks so 'drop-off' in a string is fine.
    no_strings = re.sub(r"'(?:[^']|'')*'", "''", body)
    if ";" in no_strings:
        raise UnsafeSQLError("Only one SQL statement is allowed.")
    if not re.match(r"^\s*(select|with)\b", no_strings, re.IGNORECASE):
        raise UnsafeSQLError("Only SELECT queries are allowed.")
    bad = FORBIDDEN.search(no_strings)
    if bad:
        raise UnsafeSQLError(f"Keyword not allowed: {bad.group(0).upper()}")
    if not re.search(r"\blimit\s+\d+\s*$", no_strings, re.IGNORECASE):
        body = f"SELECT * FROM ({body}) LIMIT {max_rows}"
    return body


def run_safe(sql: str, db_path: Path = config.DB_PATH, timeout_s: float = 5.0) -> pd.DataFrame:
    safe_sql = validate(sql)
    with connect(db_path, read_only=True) as conn:
        deadline = time.monotonic() + timeout_s
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
        try:
            return pd.read_sql_query(safe_sql, conn)
        except sqlite3.OperationalError as e:
            if "interrupted" in str(e):
                raise UnsafeSQLError(f"Query took longer than {timeout_s}s and was stopped.") from e
            raise
        except pd.errors.DatabaseError as e:
            if "not authorized" in str(e):
                raise UnsafeSQLError("Query tried to do something other than read data.") from e
            raise
