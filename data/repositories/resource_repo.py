"""ResourceRepository: SQL for resources and courses (M2). Parameterised queries only."""

from __future__ import annotations

import sqlite3

_SELECT = """
    SELECT r.*, c.course_name, u.username AS uploader_username, u.full_name AS uploader_name
    FROM resources r
    JOIN courses c ON c.course_code = r.course_code
    JOIN users u ON u.user_id = r.uploader_id
"""


class ResourceRepository:
    """Data access for study summaries and free resources."""

    @staticmethod
    def ensure_course(conn: sqlite3.Connection, course_code: str, course_name: str) -> None:
        """Insert the course if new; the first upload of a code defines its name (SDD 5.2.3).

        A course first created by a video link only has its code as a placeholder name; the
        first resource upload replaces that placeholder with the real course name.
        """
        conn.execute(
            """INSERT INTO courses (course_code, course_name) VALUES (?, ?)
               ON CONFLICT (course_code) DO UPDATE SET course_name = excluded.course_name
               WHERE courses.course_name = courses.course_code""",
            (course_code, course_name),
        )

    @staticmethod
    def course_name(conn: sqlite3.Connection, course_code: str) -> str | None:
        """Stored name of a course code, if any."""
        row = conn.execute("SELECT course_name FROM courses WHERE course_code = ?",
                           (course_code,)).fetchone()
        return row[0] if row else None

    @staticmethod
    def insert(conn: sqlite3.Connection, data: dict) -> int:
        """Insert a resource row and return its ID."""
        cur = conn.execute(
            """INSERT INTO resources (uploader_id, course_code, title, instructor_name, category,
                   description, original_name, stored_name, file_type, file_size_bytes, uploaded_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (data["uploader_id"], data["course_code"], data["title"], data["instructor_name"],
             data["category"], data["description"], data["original_name"], data["stored_name"],
             data["file_type"], data["file_size_bytes"], data["uploaded_at"]),
        )
        return int(cur.lastrowid)

    @staticmethod
    def get(conn: sqlite3.Connection, resource_id: int) -> dict | None:
        """A resource with its course name and uploader."""
        row = conn.execute(_SELECT + " WHERE r.resource_id = ?", (resource_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def search(conn: sqlite3.Connection, *, keyword: str | None, course_code: str | None,
               instructor: str | None, uploader_id: int | None, category: str | None,
               limit: int, offset: int) -> tuple[list[dict], int]:
        """Keyword + combined filters, newest first (FR-M2-08 to FR-M2-10)."""
        clauses, params = [], []
        if keyword:
            clauses.append("(lower(r.title) LIKE ? ESCAPE '\\' OR lower(c.course_name) LIKE ? ESCAPE '\\'"
                           " OR lower(COALESCE(r.description, '')) LIKE ? ESCAPE '\\')")
            params += [keyword] * 3
        if course_code:
            clauses.append("r.course_code = ?")
            params.append(course_code)
        if instructor:
            clauses.append("lower(r.instructor_name) = lower(?)")
            params.append(instructor)
        if uploader_id:
            clauses.append("r.uploader_id = ?")
            params.append(uploader_id)
        if category:
            clauses.append("r.category = ?")
            params.append(category)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        total = conn.execute(
            "SELECT COUNT(*) FROM resources r JOIN courses c ON c.course_code = r.course_code" + where,
            params,
        ).fetchone()[0]
        rows = conn.execute(
            _SELECT + where + " ORDER BY r.uploaded_at DESC, r.resource_id DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        return [dict(r) for r in rows], int(total)

    @staticmethod
    def filter_options(conn: sqlite3.Connection) -> dict[str, list]:
        """Distinct values for the hub's filter selectors."""
        codes = [r[0] for r in conn.execute(
            "SELECT DISTINCT course_code FROM resources ORDER BY course_code")]
        instructors = [r[0] for r in conn.execute(
            "SELECT MIN(instructor_name) FROM resources GROUP BY lower(instructor_name)"
            " ORDER BY lower(instructor_name)")]
        uploaders = [dict(r) for r in conn.execute(
            """SELECT DISTINCT u.user_id, u.username FROM resources r
               JOIN users u ON u.user_id = r.uploader_id ORDER BY u.username""")]
        return {"course_codes": codes, "instructors": instructors, "uploaders": uploaders}

    @staticmethod
    def increment_view(conn: sqlite3.Connection, resource_id: int) -> None:
        """Add one detail view (FR-M2-15)."""
        conn.execute("UPDATE resources SET view_count = view_count + 1 WHERE resource_id = ?",
                     (resource_id,))

    @staticmethod
    def increment_download(conn: sqlite3.Connection, resource_id: int) -> None:
        """Add one download (FR-M2-15)."""
        conn.execute("UPDATE resources SET download_count = download_count + 1 WHERE resource_id = ?",
                     (resource_id,))

    @staticmethod
    def update(conn: sqlite3.Connection, resource_id: int, data: dict) -> None:
        """Update metadata and, when given, the file columns."""
        conn.execute(
            """UPDATE resources SET course_code = ?, title = ?, instructor_name = ?, category = ?,
                   description = ?, original_name = ?, stored_name = ?, file_type = ?,
                   file_size_bytes = ?, updated_at = ?
               WHERE resource_id = ?""",
            (data["course_code"], data["title"], data["instructor_name"], data["category"],
             data["description"], data["original_name"], data["stored_name"], data["file_type"],
             data["file_size_bytes"], data["updated_at"], resource_id),
        )

    @staticmethod
    def delete(conn: sqlite3.Connection, resource_id: int) -> None:
        """Delete the row; bookmarks and activities cascade (SDD Table 40)."""
        conn.execute("DELETE FROM resources WHERE resource_id = ?", (resource_id,))

    @staticmethod
    def by_uploader(conn: sqlite3.Connection, uploader_id: int, limit: int | None = None) -> list[dict]:
        """A Producer's resources, newest first."""
        sql = _SELECT + " WHERE r.uploader_id = ? ORDER BY r.uploaded_at DESC, r.resource_id DESC"
        params: list = [uploader_id]
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    @staticmethod
    def stored_names(conn: sqlite3.Connection) -> set[str]:
        """All file names referenced by the database (for reconciliation)."""
        return {r[0] for r in conn.execute("SELECT stored_name FROM resources")}
