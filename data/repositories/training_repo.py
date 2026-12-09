"""TrainingRepository: SQL for the trainings table (M5). Parameterised queries only."""

from __future__ import annotations

import sqlite3

_SELECT = """
    SELECT t.*, u.username AS creator_username, u.full_name AS creator_name
    FROM trainings t JOIN users u ON u.user_id = t.creator_id
"""
_COLUMNS = ("company_name", "title", "specialisation", "training_type", "city", "duration",
            "application_deadline", "application_url", "eligibility", "description")


class TrainingRepository:
    """Data access for training opportunities. Public queries filter ``deadline >= today`` (BR-07)."""

    @staticmethod
    def insert(conn: sqlite3.Connection, data: dict) -> int:
        cur = conn.execute(
            f"INSERT INTO trainings (creator_id, {', '.join(_COLUMNS)}, created_at)"
            f" VALUES (?, {', '.join('?' for _ in _COLUMNS)}, ?)",
            (data["creator_id"], *(data[c] for c in _COLUMNS), data["created_at"]),
        )
        return int(cur.lastrowid)

    @staticmethod
    def get(conn: sqlite3.Connection, training_id: int) -> dict | None:
        row = conn.execute(_SELECT + " WHERE t.training_id = ?", (training_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def directory(conn: sqlite3.Connection, *, today: str, keyword: str | None,
                  specialisation: str | None, training_type: str | None, limit: int,
                  offset: int) -> tuple[list[dict], int]:
        """Open entries, nearest deadline first, with keyword and filters (FR-M5-05 to 07)."""
        clauses, params = ["t.application_deadline >= ?"], [today]
        if keyword:
            clauses.append("(lower(t.company_name) LIKE ? ESCAPE '\\' OR lower(t.title) LIKE ? ESCAPE '\\'"
                           " OR lower(t.description) LIKE ? ESCAPE '\\')")
            params += [keyword] * 3
        if specialisation:
            clauses.append("t.specialisation = ?")
            params.append(specialisation)
        if training_type:
            clauses.append("t.training_type = ?")
            params.append(training_type)
        where = " WHERE " + " AND ".join(clauses)
        total = conn.execute("SELECT COUNT(*) FROM trainings t" + where, params).fetchone()[0]
        rows = conn.execute(
            _SELECT + where + " ORDER BY t.application_deadline ASC, t.training_id ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        return [dict(r) for r in rows], int(total)

    @staticmethod
    def increment_view(conn: sqlite3.Connection, training_id: int) -> None:
        conn.execute("UPDATE trainings SET view_count = view_count + 1 WHERE training_id = ?",
                     (training_id,))

    @staticmethod
    def update(conn: sqlite3.Connection, training_id: int, data: dict) -> None:
        conn.execute(
            f"UPDATE trainings SET {', '.join(c + ' = ?' for c in _COLUMNS)}, updated_at = ?"
            " WHERE training_id = ?",
            (*(data[c] for c in _COLUMNS), data["updated_at"], training_id),
        )

    @staticmethod
    def delete(conn: sqlite3.Connection, training_id: int) -> None:
        """Delete the entry; bookmarks and activities cascade."""
        conn.execute("DELETE FROM trainings WHERE training_id = ?", (training_id,))

    @staticmethod
    def by_creator(conn: sqlite3.Connection, creator_id: int, *, today: str | None = None,
                   limit: int | None = None) -> list[dict]:
        """A Producer's entries; ``today`` limits the list to open entries."""
        sql = _SELECT + " WHERE t.creator_id = ?"
        params: list = [creator_id]
        if today:
            sql += " AND t.application_deadline >= ?"
            params.append(today)
        sql += " ORDER BY t.created_at DESC, t.training_id DESC"
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
