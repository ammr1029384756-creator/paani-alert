"""Dual-mode database adapter supporting SQLite (local) and PostgreSQL (production)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from config.settings import DATABASE_URL

_ENGINE: Engine | None = None


def is_sqlite() -> bool:
    return DATABASE_URL.startswith("sqlite")


def get_engine() -> Engine:
    global _ENGINE
    if _ENGINE is None:
        connect_args = {"check_same_thread": False} if is_sqlite() else {}
        _ENGINE = create_engine(
            DATABASE_URL,
            future=True,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
        if is_sqlite():
            with _ENGINE.connect() as conn:
                conn.execute(text("PRAGMA foreign_keys = ON;"))
                conn.commit()
    return _ENGINE


@contextmanager
def get_conn() -> Iterator[Connection]:
    engine = get_engine()
    with engine.begin() as conn:
        if is_sqlite():
            conn.execute(text("PRAGMA foreign_keys = ON;"))
        yield conn


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        result = conn.execute(text(sql), params or {})
        return [dict(row) for row in result.mappings().all()]


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    with get_conn() as conn:
        result = conn.execute(text(sql), params or {})
        row = result.mappings().first()
        return dict(row) if row else None


def execute(sql: str, params: dict[str, Any] | None = None) -> int:
    with get_conn() as conn:
        result = conn.execute(text(sql), params or {})
        return result.rowcount


def execute_insert(sql: str, params: dict[str, Any] | None = None) -> int | None:
    """Insert a row and return generated primary key for SQLite or PostgreSQL."""
    with get_conn() as conn:
        if not is_sqlite() and "returning" not in sql.lower():
            result = conn.execute(text(sql + " RETURNING id"), params or {})
            row = result.first()
            return int(row[0]) if row else None
        result = conn.execute(text(sql), params or {})
        if result.lastrowid is not None:
            return int(result.lastrowid)
        return None
