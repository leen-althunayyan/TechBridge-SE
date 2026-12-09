"""ActivityRecorder: writes the Consumer activity history in the caller's transaction (FR-M6-07)."""

from __future__ import annotations

import sqlite3

import config
from core import timeutil
from core.session import UserContext
from data.repositories.activity_repo import ActivityRepository


class ActivityRecorder:
    """Records view, download, rate, react, comment, bookmark, follow and report actions."""

    @staticmethod
    def record(conn: sqlite3.Connection, ctx: UserContext | None, action: str, subject_type: str,
               subject_id: int, detail: str | None = None) -> None:
        """Record an action for a Consumer; Producer actions are never logged (BR-08)."""
        if ctx is None or not ctx.is_consumer:
            return
        if action not in config.ACTIVITY_ACTIONS:
            raise ValueError(f"Unknown activity action {action!r}")
        ActivityRepository.insert(conn, ctx.user_id, action, subject_type, int(subject_id),
                                  (detail or None) and str(detail)[:100], timeutil.now_db())
