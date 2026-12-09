"""VideoRepository: SQL for the videos table (M3). Parameterised queries only."""

from __future__ import annotations

import sqlite3

_SELECT = """
    SELECT v.*, u.username AS producer_username, u.full_name AS producer_name,
           (SELECT ROUND(AVG(stars), 1) FROM video_ratings r WHERE r.video_id = v.video_id) AS avg_rating,
           (SELECT COUNT(*) FROM video_ratings r WHERE r.video_id = v.video_id) AS rating_count
    FROM videos v
    JOIN users u ON u.user_id = v.producer_id
"""


class VideoRepository:
    """Data access for educational video links (no video files are ever stored, C-09)."""

    @staticmethod
    def insert(conn: sqlite3.Connection, data: dict) -> int:
        """Insert a video link and return its ID."""
        cur = conn.execute(
            """INSERT INTO videos (producer_id, title, course_code, topic, description, original_url,
                                   platform, external_id, embed_url, added_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (data["producer_id"], data["title"], data["course_code"], data["topic"],
             data["description"], data["original_url"], data["platform"], data["external_id"],
             data["embed_url"], data["added_at"]),
        )
        return int(cur.lastrowid)

    @staticmethod
    def get(conn: sqlite3.Connection, video_id: int) -> dict | None:
        """A video with its author and rating summary."""
        row = conn.execute(_SELECT + " WHERE v.video_id = ?", (video_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def find_by_external(conn: sqlite3.Connection, platform: str, external_id: str) -> dict | None:
        """Existing video with the same platform and ID (duplicate check, FR-M3-04)."""
        row = conn.execute("SELECT video_id, title FROM videos WHERE platform = ? AND external_id = ?",
                           (platform, external_id)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def search(conn: sqlite3.Connection, *, keyword: str | None, course_code: str | None,
               topic: str | None, limit: int, offset: int) -> tuple[list[dict], int]:
        """Keyword in title/topic/description plus course and topic filters, newest first."""
        clauses, params = [], []
        if keyword:
            clauses.append("(lower(v.title) LIKE ? ESCAPE '\\' OR lower(v.topic) LIKE ? ESCAPE '\\'"
                           " OR lower(COALESCE(v.description, '')) LIKE ? ESCAPE '\\')")
            params += [keyword] * 3
        if course_code:
            clauses.append("v.course_code = ?")
            params.append(course_code)
        if topic:
            clauses.append("lower(v.topic) = lower(?)")
            params.append(topic)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        total = conn.execute("SELECT COUNT(*) FROM videos v" + where, params).fetchone()[0]
        rows = conn.execute(
            _SELECT + where + " ORDER BY v.added_at DESC, v.video_id DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        return [dict(r) for r in rows], int(total)

    @staticmethod
    def filter_options(conn: sqlite3.Connection) -> dict[str, list]:
        """Distinct course codes and topics for the hub filters."""
        codes = [r[0] for r in conn.execute("SELECT DISTINCT course_code FROM videos ORDER BY 1")]
        topics = [r[0] for r in conn.execute(
            "SELECT MIN(topic) FROM videos GROUP BY lower(topic) ORDER BY lower(topic)")]
        return {"course_codes": codes, "topics": topics}

    @staticmethod
    def increment_view(conn: sqlite3.Connection, video_id: int) -> None:
        """Add one page view (FR-M3-10)."""
        conn.execute("UPDATE videos SET view_count = view_count + 1 WHERE video_id = ?", (video_id,))

    @staticmethod
    def update(conn: sqlite3.Connection, video_id: int, data: dict) -> None:
        """Update metadata and link fields."""
        conn.execute(
            """UPDATE videos SET title = ?, course_code = ?, topic = ?, description = ?,
                   original_url = ?, platform = ?, external_id = ?, embed_url = ?, updated_at = ?
               WHERE video_id = ?""",
            (data["title"], data["course_code"], data["topic"], data["description"],
             data["original_url"], data["platform"], data["external_id"], data["embed_url"],
             data["updated_at"], video_id),
        )

    @staticmethod
    def delete(conn: sqlite3.Connection, video_id: int) -> None:
        """Delete the video; ratings, reactions, comments, reports, bookmarks and activities cascade."""
        conn.execute("DELETE FROM videos WHERE video_id = ?", (video_id,))

    @staticmethod
    def by_producer(conn: sqlite3.Connection, producer_id: int, limit: int | None = None) -> list[dict]:
        """A Producer's videos, newest first."""
        sql = _SELECT + " WHERE v.producer_id = ? ORDER BY v.added_at DESC, v.video_id DESC"
        params: list = [producer_id]
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
