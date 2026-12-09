"""Shared helpers for the business-logic layer: pagination, keyword patterns and the unit of work."""

from __future__ import annotations

import logging
import math
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

import config
from core.errors import AccessDenied, Conflict, DomainError, StorageError
from core.validators import clean, escape_like

log = logging.getLogger("techbridge.services")


@dataclass
class Page:
    """One page of a list (10 items per page, UI-09)."""

    items: list[dict]
    total: int
    page: int
    page_size: int = config.PAGE_SIZE
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def pages(self) -> int:
        return max(1, math.ceil(self.total / self.page_size))


def page_bounds(page: int, page_size: int = config.PAGE_SIZE) -> tuple[int, int, int]:
    """Return (page, limit, offset) with ``page`` clamped to at least 1."""
    page = max(1, int(page or 1))
    return page, page_size, (page - 1) * page_size


def like_pattern(keyword: str | None) -> str | None:
    """Lower-case ``%keyword%`` pattern with ``%``/``_`` escaped, or None when empty (NFR-SEC-12)."""
    cleaned = clean(keyword).lower()
    return f"%{escape_like(cleaned)}%" if cleaned else None


@contextmanager
def unit_of_work(gateway, failure_message: str | None = None) -> Iterator[sqlite3.Connection]:
    """Run a write in one transaction and translate database errors into domain errors."""
    try:
        with gateway.transaction() as conn:
            yield conn
    except DomainError:
        raise
    except sqlite3.IntegrityError as exc:
        text = str(exc)
        if "Only Content" in text or "Activity history" in text or "cannot be changed" in text:
            raise AccessDenied("Access denied") from exc
        if "UNIQUE" in text:
            raise Conflict() from exc
        log.error("Integrity error: %s", text)
        raise StorageError(failure_message) from exc
    except sqlite3.Error as exc:
        log.error("Database error: %s", exc)
        raise StorageError(failure_message) from exc


def read(gateway, fn, *args, **kwargs):
    """Run a read-only repository call on a fresh connection, translating database errors."""
    try:
        with gateway.connection() as conn:
            return fn(conn, *args, **kwargs)
    except sqlite3.Error as exc:
        log.error("Database read error: %s", exc)
        raise StorageError("Data could not be loaded. Please refresh.") from exc
