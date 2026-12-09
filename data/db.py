"""DatabaseGateway: the only place that opens SQLite connections (C-03, NFR-MAIN-03).

Every connection uses ``PRAGMA foreign_keys = ON`` (NFR-SEC-17), WAL journal mode and a
5-second busy timeout, so a few concurrent users can write safely (NFR-PERF-08). Multi-row
writes run in ``transaction()`` (``BEGIN IMMEDIATE ... COMMIT``, rollback on error, NFR-REL-06).
All SQL elsewhere in ``data/`` uses ``?`` placeholders only (NFR-SEC-12).
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

import config

log = logging.getLogger("techbridge.data")


class DatabaseGateway:
    """Opens short-lived connections to one SQLite file and applies the schema."""

    def __init__(self, db_path: str | Path | None = None, schema_path: str | Path | None = None):
        self.db_path = Path(db_path or config.DB_PATH)
        self.schema_path = Path(schema_path or config.SCHEMA_PATH)

    # ------------------------------------------------------------------ connections
    def connect(self) -> sqlite3.Connection:
        """Open a configured connection (autocommit mode; transactions are explicit)."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path, timeout=config.SQLITE_BUSY_TIMEOUT_MS / 1000, isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(f"PRAGMA busy_timeout = {int(config.SQLITE_BUSY_TIMEOUT_MS)}")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Read-only work: a connection that is always closed."""
        conn = self.connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Write work: ``BEGIN IMMEDIATE`` … ``COMMIT``; any exception rolls back."""
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ helpers
    def query_all(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        """Run a SELECT and return rows as dictionaries."""
        with self.connection() as conn:
            return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> dict | None:
        """Run a SELECT and return the first row, or None."""
        with self.connection() as conn:
            row = conn.execute(sql, tuple(params)).fetchone()
            return dict(row) if row else None

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        """Run a SELECT and return the first column of the first row."""
        with self.connection() as conn:
            row = conn.execute(sql, tuple(params)).fetchone()
            return row[0] if row else None

    # ------------------------------------------------------------------ start-up self-check
    def initialise(self) -> None:
        """Create the storage folder, enable WAL and apply the schema when needed (NFR-REL-07)."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self.connect()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.executescript(self.schema_path.read_text(encoding="utf-8"))
                log.info("Database schema created at %s", self.db_path)
            elif version > config.SCHEMA_VERSION:
                log.warning("Database schema version %s is newer than this app (%s)",
                            version, config.SCHEMA_VERSION)
        finally:
            conn.close()

    def pragma(self, name: str) -> Any:
        """Read a PRAGMA value from a fresh connection (used by tests and the self-check)."""
        if not name.replace("_", "").isalpha():
            raise ValueError("Invalid PRAGMA name")
        with self.connection() as conn:
            return conn.execute(f"PRAGMA {name}").fetchone()[0]
