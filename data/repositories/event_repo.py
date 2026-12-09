"""EventRepository: SQL for the events table (M4). Parameterised queries only."""

from __future__ import annotations

import sqlite3

_SELECT = """
    SELECT e.*, u.username AS creator_username, u.full_name AS creator_name
    FROM events e JOIN users u ON u.user_id = e.creator_id
"""
_COLUMNS = ("title", "event_type", "start_at", "expires_at", "venue", "online_url", "organiser",
            "description", "registration_url")


class EventRepository:
    """Data access for academic events. Every public query filters ``expires_at >= now`` (BR-06)."""

    @staticmethod
    def insert(conn: sqlite3.Connection, data: dict) -> int:
        cur = conn.execute(
            f"INSERT INTO events (creator_id, {', '.join(_COLUMNS)}, created_at)"
            f" VALUES (?, {', '.join('?' for _ in _COLUMNS)}, ?)",
            (data["creator_id"], *(data[c] for c in _COLUMNS), data["created_at"]),
        )
        return int(cur.lastrowid)

    @staticmethod
    def get(conn: sqlite3.Connection, event_id: int) -> dict | None:
        row = conn.execute(_SELECT + " WHERE e.event_id = ?", (event_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def upcoming(conn: sqlite3.Connection, *, now: str, types: list[str] | None,
                 date_from: str | None, date_to: str | None, limit: int | None,
                 offset: int = 0) -> tuple[list[dict], int]:
        """Non-expired events in ascending start order, with type and date-range filters."""
        clauses, params = ["e.expires_at >= ?"], [now]
        if types:
            clauses.append(f"e.event_type IN ({', '.join('?' for _ in types)})")
            params += list(types)
        if date_from:
            clauses.append("substr(e.start_at, 1, 10) >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("substr(e.start_at, 1, 10) <= ?")
            params.append(date_to)
        where = " WHERE " + " AND ".join(clauses)
        total = conn.execute("SELECT COUNT(*) FROM events e" + where, params).fetchone()[0]
        sql = _SELECT + where + " ORDER BY e.start_at ASC, e.event_id ASC"
        query_params = list(params)
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            query_params += [limit, offset]
        rows = conn.execute(sql, query_params).fetchall()
        return [dict(r) for r in rows], int(total)

    @staticmethod
    def in_month(conn: sqlite3.Connection, *, now: str, month_prefix: str,
                 types: list[str] | None) -> list[dict]:
        """Non-expired events starting in a month (``YYYY-MM``) for the calendar view."""
        clauses, params = ["e.expires_at >= ?", "substr(e.start_at, 1, 7) = ?"], [now, month_prefix]
        if types:
            clauses.append(f"e.event_type IN ({', '.join('?' for _ in types)})")
            params += list(types)
        rows = conn.execute(_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY e.start_at",
                            params).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def increment_view(conn: sqlite3.Connection, event_id: int) -> None:
        conn.execute("UPDATE events SET view_count = view_count + 1 WHERE event_id = ?", (event_id,))

    @staticmethod
    def update(conn: sqlite3.Connection, event_id: int, data: dict) -> None:
        conn.execute(
            f"UPDATE events SET {', '.join(c + ' = ?' for c in _COLUMNS)}, updated_at = ?"
            " WHERE event_id = ?",
            (*(data[c] for c in _COLUMNS), data["updated_at"], event_id),
        )

    @staticmethod
    def delete(conn: sqlite3.Connection, event_id: int) -> None:
        """Delete the event; bookmarks and activities cascade."""
        conn.execute("DELETE FROM events WHERE event_id = ?", (event_id,))

    @staticmethod
    def by_creator(conn: sqlite3.Connection, creator_id: int, *, now: str | None = None,
                   limit: int | None = None) -> list[dict]:
        """A Producer's events; ``now`` limits the list to non-expired events."""
        sql = _SELECT + " WHERE e.creator_id = ?"
        params: list = [creator_id]
        if now:
            sql += " AND e.expires_at >= ?"
            params.append(now)
        sql += " ORDER BY e.created_at DESC, e.event_id DESC"
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
