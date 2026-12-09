"""BookmarkRepository: one bookmark table per content type (SDD Table 37)."""

from __future__ import annotations

import sqlite3

# Fixed identifiers only — item types are validated against this map before use.
_TABLES = {
    "resource": ("resource_bookmarks", "resource_id"),
    "video": ("video_bookmarks", "video_id"),
    "event": ("event_bookmarks", "event_id"),
    "training": ("training_bookmarks", "training_id"),
}

_LIST_SQL = {
    "resource": """SELECT b.resource_id AS item_id, r.title, r.course_code AS subtitle,
                          b.created_at, NULL AS expires_at, NULL AS deadline
                   FROM resource_bookmarks b JOIN resources r ON r.resource_id = b.resource_id
                   WHERE b.consumer_id = ? ORDER BY b.created_at DESC""",
    "video": """SELECT b.video_id AS item_id, v.title, v.course_code || ' · ' || v.topic AS subtitle,
                       b.created_at, NULL AS expires_at, NULL AS deadline
                FROM video_bookmarks b JOIN videos v ON v.video_id = b.video_id
                WHERE b.consumer_id = ? ORDER BY b.created_at DESC""",
    "event": """SELECT b.event_id AS item_id, e.title, e.event_type || ' · ' || e.start_at AS subtitle,
                       b.created_at, e.expires_at, NULL AS deadline
                FROM event_bookmarks b JOIN events e ON e.event_id = b.event_id
                WHERE b.consumer_id = ? ORDER BY b.created_at DESC""",
    "training": """SELECT b.training_id AS item_id, t.title, t.company_name AS subtitle,
                          b.created_at, NULL AS expires_at, t.application_deadline AS deadline
                   FROM training_bookmarks b JOIN trainings t ON t.training_id = b.training_id
                   WHERE b.consumer_id = ? ORDER BY b.created_at DESC""",
}


def table_for(item_type: str) -> tuple[str, str]:
    """Return (table, column) for a content type; raise for anything else."""
    if item_type not in _TABLES:
        raise ValueError(f"Unknown item type {item_type!r}")
    return _TABLES[item_type]


class BookmarkRepository:
    """Data access for Consumer bookmarks."""

    @staticmethod
    def exists(conn: sqlite3.Connection, consumer_id: int, item_type: str, item_id: int) -> bool:
        table, column = table_for(item_type)
        row = conn.execute(f"SELECT 1 FROM {table} WHERE consumer_id = ? AND {column} = ?",
                           (consumer_id, item_id)).fetchone()
        return row is not None

    @staticmethod
    def add(conn: sqlite3.Connection, consumer_id: int, item_type: str, item_id: int, now: str) -> None:
        table, column = table_for(item_type)
        conn.execute(f"INSERT OR IGNORE INTO {table} (consumer_id, {column}, created_at) VALUES (?, ?, ?)",
                     (consumer_id, item_id, now))

    @staticmethod
    def remove(conn: sqlite3.Connection, consumer_id: int, item_type: str, item_id: int) -> None:
        table, column = table_for(item_type)
        conn.execute(f"DELETE FROM {table} WHERE consumer_id = ? AND {column} = ?",
                     (consumer_id, item_id))

    @staticmethod
    def list_for(conn: sqlite3.Connection, consumer_id: int, item_type: str) -> list[dict]:
        """A Consumer's bookmarks of one type with the item's title and status fields."""
        table_for(item_type)
        return [dict(r) for r in conn.execute(_LIST_SQL[item_type], (consumer_id,)).fetchall()]

    @staticmethod
    def count_for_item(conn: sqlite3.Connection, item_type: str, item_id: int) -> int:
        table, column = table_for(item_type)
        return int(conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} = ?",
                                (item_id,)).fetchone()[0])
