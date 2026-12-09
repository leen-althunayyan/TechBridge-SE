"""ActivityRepository: the Consumer activity history (FR-M6-07, FR-M6-10)."""

from __future__ import annotations

import sqlite3

_SUBJECT_COLUMNS = {
    "resource": "resource_id", "video": "video_id", "event": "event_id",
    "training": "training_id", "producer": "producer_id",
}


class ActivityRepository:
    """Data access for the activities table."""

    @staticmethod
    def insert(conn: sqlite3.Connection, consumer_id: int, action: str, subject_type: str,
               subject_id: int, detail: str | None, now: str) -> None:
        """Record one action; exactly one subject column is set (CHECK constraint)."""
        if subject_type not in _SUBJECT_COLUMNS:
            raise ValueError(f"Unknown activity subject {subject_type!r}")
        column = _SUBJECT_COLUMNS[subject_type]
        conn.execute(
            f"INSERT INTO activities (consumer_id, action, detail, {column}, occurred_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (consumer_id, action, detail, subject_id, now),
        )

    @staticmethod
    def recent(conn: sqlite3.Connection, consumer_id: int, limit: int) -> list[dict]:
        """The latest activities, newest first, with the subject's title."""
        rows = conn.execute(
            """SELECT a.activity_id, a.action, a.detail, a.occurred_at,
                      CASE WHEN a.resource_id IS NOT NULL THEN 'resource'
                           WHEN a.video_id IS NOT NULL THEN 'video'
                           WHEN a.event_id IS NOT NULL THEN 'event'
                           WHEN a.training_id IS NOT NULL THEN 'training'
                           ELSE 'producer' END AS subject_type,
                      COALESCE(a.resource_id, a.video_id, a.event_id, a.training_id, a.producer_id)
                          AS subject_id,
                      COALESCE(r.title, v.title, e.title, t.title, p.username) AS subject_title
               FROM activities a
               LEFT JOIN resources r ON r.resource_id = a.resource_id
               LEFT JOIN videos v ON v.video_id = a.video_id
               LEFT JOIN events e ON e.event_id = a.event_id
               LEFT JOIN trainings t ON t.training_id = a.training_id
               LEFT JOIN users p ON p.user_id = a.producer_id
               WHERE a.consumer_id = ?
               ORDER BY a.occurred_at DESC, a.activity_id DESC
               LIMIT ?""",
            (consumer_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def count(conn: sqlite3.Connection, consumer_id: int) -> int:
        return int(conn.execute("SELECT COUNT(*) FROM activities WHERE consumer_id = ?",
                                (consumer_id,)).fetchone()[0])
