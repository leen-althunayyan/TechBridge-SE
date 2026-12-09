"""AnalyticsRepository: read-only queries for the dashboards (M6). Every query is filtered by
the logged-in account's ID, so two accounts of the same person never share data (FR-M1-28)."""

from __future__ import annotations

import sqlite3


class AnalyticsRepository:
    """Aggregates for the Producer and Consumer dashboards."""

    @staticmethod
    def producer_totals(conn: sqlite3.Connection, producer_id: int) -> dict:
        """The nine Producer metrics (FR-M6-01)."""
        row = conn.execute(
            """SELECT
                 (SELECT COUNT(*) FROM resources WHERE uploader_id = :p) AS resources,
                 (SELECT COUNT(*) FROM videos WHERE producer_id = :p) AS videos,
                 (SELECT COUNT(*) FROM events WHERE creator_id = :p) AS events,
                 (SELECT COUNT(*) FROM trainings WHERE creator_id = :p) AS trainings,
                 (SELECT COALESCE(SUM(view_count), 0) FROM resources WHERE uploader_id = :p)
                   + (SELECT COALESCE(SUM(view_count), 0) FROM videos WHERE producer_id = :p)
                   + (SELECT COALESCE(SUM(view_count), 0) FROM events WHERE creator_id = :p)
                   + (SELECT COALESCE(SUM(view_count), 0) FROM trainings WHERE creator_id = :p) AS views,
                 (SELECT COALESCE(SUM(download_count), 0) FROM resources WHERE uploader_id = :p) AS downloads,
                 (SELECT COUNT(*) FROM video_reactions x JOIN videos v ON v.video_id = x.video_id
                    WHERE v.producer_id = :p AND x.reaction_type = 'like') AS likes,
                 (SELECT ROUND(AVG(r.stars), 1) FROM video_ratings r JOIN videos v ON v.video_id = r.video_id
                    WHERE v.producer_id = :p) AS avg_rating,
                 (SELECT COUNT(*) FROM follows WHERE producer_id = :p) AS followers""",
            {"p": producer_id},
        ).fetchone()
        return dict(row)

    @staticmethod
    def producer_items(conn: sqlite3.Connection, producer_id: int) -> list[dict]:
        """Every content item of a Producer with its engagement figures (FR-M6-05)."""
        rows = conn.execute(
            """SELECT 'resource' AS item_type, resource_id AS item_id, title, uploaded_at AS published_at,
                      view_count AS views, download_count AS downloads, 0 AS likes, 0 AS dislikes,
                      NULL AS avg_rating, NULL AS expires_at, NULL AS deadline
               FROM resources WHERE uploader_id = :p
               UNION ALL
               SELECT 'video', v.video_id, v.title, v.added_at, v.view_count, 0,
                      (SELECT COUNT(*) FROM video_reactions x WHERE x.video_id = v.video_id
                         AND x.reaction_type = 'like'),
                      (SELECT COUNT(*) FROM video_reactions x WHERE x.video_id = v.video_id
                         AND x.reaction_type = 'dislike'),
                      (SELECT ROUND(AVG(stars), 1) FROM video_ratings r WHERE r.video_id = v.video_id),
                      NULL, NULL
               FROM videos v WHERE v.producer_id = :p
               UNION ALL
               SELECT 'event', event_id, title, created_at, view_count, 0, 0, 0, NULL, expires_at, NULL
               FROM events WHERE creator_id = :p
               UNION ALL
               SELECT 'training', training_id, title, created_at, view_count, 0, 0, 0, NULL, NULL,
                      application_deadline
               FROM trainings WHERE creator_id = :p
               ORDER BY published_at DESC""",
            {"p": producer_id},
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def producer_reports(conn: sqlite3.Connection, producer_id: int) -> list[dict]:
        """Broken-link reports on a Producer's videos (FR-M6-06)."""
        rows = conn.execute(
            """SELECT v.video_id, v.title AS video_title, r.reported_at, r.reason
               FROM video_reports r JOIN videos v ON v.video_id = r.video_id
               WHERE v.producer_id = ? ORDER BY r.reported_at DESC""",
            (producer_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def followed_producers(conn: sqlite3.Connection, consumer_id: int) -> list[dict]:
        """Producers a Consumer follows (FR-M6-11)."""
        rows = conn.execute(
            """SELECT u.user_id, u.username, u.full_name, f.followed_at
               FROM follows f JOIN users u ON u.user_id = f.producer_id
               WHERE f.consumer_id = ? ORDER BY f.followed_at DESC""",
            (consumer_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def table_counts(conn: sqlite3.Connection) -> dict[str, int]:
        """Row count of every application table (used by backups)."""
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for t in tables}
