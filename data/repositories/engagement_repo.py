"""EngagementRepository: ratings, reactions, comments, reports and follows (M3)."""

from __future__ import annotations

import sqlite3


class EngagementRepository:
    """Data access for Consumer engagement with videos and Producers."""

    # ------------------------------------------------------------------ ratings (BR-04)
    @staticmethod
    def upsert_rating(conn: sqlite3.Connection, video_id: int, consumer_id: int, stars: int,
                      now: str) -> None:
        """One active rating per Consumer per video; rating again replaces it."""
        conn.execute(
            """INSERT INTO video_ratings (video_id, consumer_id, stars, rated_at) VALUES (?, ?, ?, ?)
               ON CONFLICT (video_id, consumer_id) DO UPDATE SET stars = excluded.stars,
                                                                 rated_at = excluded.rated_at""",
            (video_id, consumer_id, stars, now),
        )

    @staticmethod
    def my_rating(conn: sqlite3.Connection, video_id: int, consumer_id: int) -> int | None:
        row = conn.execute("SELECT stars FROM video_ratings WHERE video_id = ? AND consumer_id = ?",
                           (video_id, consumer_id)).fetchone()
        return int(row[0]) if row else None

    # ------------------------------------------------------------------ reactions (BR-05)
    @staticmethod
    def my_reaction(conn: sqlite3.Connection, video_id: int, consumer_id: int) -> str | None:
        row = conn.execute(
            "SELECT reaction_type FROM video_reactions WHERE video_id = ? AND consumer_id = ?",
            (video_id, consumer_id)).fetchone()
        return row[0] if row else None

    @staticmethod
    def set_reaction(conn: sqlite3.Connection, video_id: int, consumer_id: int, kind: str,
                     now: str) -> None:
        conn.execute(
            """INSERT INTO video_reactions (video_id, consumer_id, reaction_type, reacted_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (video_id, consumer_id) DO UPDATE SET reaction_type = excluded.reaction_type,
                                                                 reacted_at = excluded.reacted_at""",
            (video_id, consumer_id, kind, now),
        )

    @staticmethod
    def clear_reaction(conn: sqlite3.Connection, video_id: int, consumer_id: int) -> None:
        conn.execute("DELETE FROM video_reactions WHERE video_id = ? AND consumer_id = ?",
                     (video_id, consumer_id))

    @staticmethod
    def reactions_of(conn: sqlite3.Connection, consumer_id: int) -> list[dict]:
        """A Consumer's current likes and dislikes with the video titles, newest first."""
        rows = conn.execute(
            """SELECT x.video_id, v.title, v.course_code, x.reaction_type, x.reacted_at
               FROM video_reactions x JOIN videos v ON v.video_id = x.video_id
               WHERE x.consumer_id = ? ORDER BY x.reacted_at DESC, x.video_id DESC""",
            (consumer_id,)).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def summary(conn: sqlite3.Connection, video_id: int) -> dict:
        """Average rating (1 decimal), rating count, likes, dislikes, reports."""
        row = conn.execute(
            """SELECT
                 (SELECT ROUND(AVG(stars), 1) FROM video_ratings WHERE video_id = ?) AS avg_rating,
                 (SELECT COUNT(*) FROM video_ratings WHERE video_id = ?) AS rating_count,
                 (SELECT COUNT(*) FROM video_reactions WHERE video_id = ? AND reaction_type = 'like') AS likes,
                 (SELECT COUNT(*) FROM video_reactions WHERE video_id = ? AND reaction_type = 'dislike')
                     AS dislikes,
                 (SELECT COUNT(*) FROM video_reports WHERE video_id = ?) AS reports""",
            (video_id,) * 5,
        ).fetchone()
        return dict(row)

    # ------------------------------------------------------------------ comments
    @staticmethod
    def add_comment(conn: sqlite3.Connection, video_id: int, consumer_id: int, body: str,
                    now: str) -> int:
        cur = conn.execute(
            "INSERT INTO video_comments (video_id, consumer_id, body, created_at) VALUES (?, ?, ?, ?)",
            (video_id, consumer_id, body, now))
        return int(cur.lastrowid)

    @staticmethod
    def get_comment(conn: sqlite3.Connection, comment_id: int) -> dict | None:
        row = conn.execute("SELECT * FROM video_comments WHERE comment_id = ?", (comment_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def delete_comment(conn: sqlite3.Connection, comment_id: int) -> None:
        conn.execute("DELETE FROM video_comments WHERE comment_id = ?", (comment_id,))

    @staticmethod
    def comments(conn: sqlite3.Connection, video_id: int) -> list[dict]:
        """Comments newest first with the commenter's name (FR-M3-16)."""
        rows = conn.execute(
            """SELECT c.comment_id, c.consumer_id, c.body, c.created_at, u.full_name, u.username
               FROM video_comments c JOIN users u ON u.user_id = c.consumer_id
               WHERE c.video_id = ? ORDER BY c.created_at DESC, c.comment_id DESC""",
            (video_id,)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ reports
    @staticmethod
    def has_reported(conn: sqlite3.Connection, video_id: int, consumer_id: int) -> bool:
        return conn.execute("SELECT 1 FROM video_reports WHERE video_id = ? AND consumer_id = ?",
                            (video_id, consumer_id)).fetchone() is not None

    @staticmethod
    def add_report(conn: sqlite3.Connection, video_id: int, consumer_id: int, reason: str | None,
                   now: str) -> None:
        conn.execute(
            "INSERT INTO video_reports (video_id, consumer_id, reason, reported_at) VALUES (?, ?, ?, ?)",
            (video_id, consumer_id, reason, now))

    @staticmethod
    def clear_reports(conn: sqlite3.Connection, video_id: int) -> None:
        """Reports are cleared when the owner changes the link (SDD 5.2.4)."""
        conn.execute("DELETE FROM video_reports WHERE video_id = ?", (video_id,))

    # ------------------------------------------------------------------ follows
    @staticmethod
    def is_following(conn: sqlite3.Connection, consumer_id: int, producer_id: int) -> bool:
        return conn.execute("SELECT 1 FROM follows WHERE consumer_id = ? AND producer_id = ?",
                            (consumer_id, producer_id)).fetchone() is not None

    @staticmethod
    def follow(conn: sqlite3.Connection, consumer_id: int, producer_id: int, now: str) -> None:
        conn.execute(
            "INSERT OR IGNORE INTO follows (consumer_id, producer_id, followed_at) VALUES (?, ?, ?)",
            (consumer_id, producer_id, now))

    @staticmethod
    def unfollow(conn: sqlite3.Connection, consumer_id: int, producer_id: int) -> None:
        conn.execute("DELETE FROM follows WHERE consumer_id = ? AND producer_id = ?",
                     (consumer_id, producer_id))

    @staticmethod
    def follower_count(conn: sqlite3.Connection, producer_id: int) -> int:
        return int(conn.execute("SELECT COUNT(*) FROM follows WHERE producer_id = ?",
                                (producer_id,)).fetchone()[0])
