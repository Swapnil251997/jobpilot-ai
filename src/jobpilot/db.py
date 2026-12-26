"""Database helpers: build the schema, run queries, open read-only connections for the chatbot."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pandas as pd

from . import config


def init_db(db_path: Path = config.DB_PATH) -> None:
    """Create (or recreate) all tables and views from sql/schema.sql."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema = (config.SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema)


@contextmanager
def connect(db_path: Path = config.DB_PATH, read_only: bool = False) -> Iterator[sqlite3.Connection]:
    """Open a connection. read_only=True uses SQLite's URI mode=ro, so writes fail at the engine level."""
    if read_only:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.set_authorizer(_read_only_authorizer)
    else:
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


_ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}


def _read_only_authorizer(action: int, *_args) -> int:
    """Second safety layer: deny anything that is not a read (PRAGMA, ATTACH, INSERT, ...)."""
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def query_df(sql: str, params: tuple | dict = (), db_path: Path = config.DB_PATH, read_only: bool = True) -> pd.DataFrame:
    with connect(db_path, read_only=read_only) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def table_schema_text(db_path: Path = config.DB_PATH) -> str:
    """Compact schema description fed to the LLM for text-to-SQL."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT name, type, sql FROM sqlite_master WHERE type IN ('table','view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY type, name"
        ).fetchall()
        parts = []
        for name, kind, _sql in rows:
            cols = conn.execute(f"PRAGMA table_info('{name}')").fetchall()
            col_txt = ", ".join(f"{c[1]} {c[2] or ''}".strip() for c in cols)
            parts.append(f"{kind.upper()} {name}({col_txt})")
    return "\n".join(parts)
