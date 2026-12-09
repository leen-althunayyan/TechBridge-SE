"""UserRepository: SQL for the users table (M1). Parameterised queries only."""

from __future__ import annotations

import sqlite3


class UserRepository:
    """Data access for accounts."""

    @staticmethod
    def exists_username(conn: sqlite3.Connection, username: str) -> bool:
        """True when the username is taken (case-insensitive through COLLATE NOCASE)."""
        return conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone() is not None

    @staticmethod
    def exists_email_role(conn: sqlite3.Connection, email: str, role: str) -> bool:
        """True when the email already has an account of this role (BR-09)."""
        row = conn.execute(
            "SELECT 1 FROM users WHERE email = lower(?) AND role = ?", (email, role)
        ).fetchone()
        return row is not None

    @staticmethod
    def insert(conn: sqlite3.Connection, user: dict) -> int:
        """Insert a new account and return its ID."""
        cur = conn.execute(
            """INSERT INTO users (full_name, email, username, password_hash, password_salt,
                                  password_iterations, major, role, bio, created_at)
               VALUES (?, lower(?), ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user["full_name"], user["email"], user["username"], user["password_hash"],
             user["password_salt"], user["password_iterations"], user["major"], user["role"],
             user.get("bio"), user["created_at"]),
        )
        return int(cur.lastrowid)

    @staticmethod
    def find_for_login(conn: sqlite3.Connection, identifier: str, role: str) -> dict | None:
        """Find the account of the selected role by username or email (FR-M1-09, FR-M1-25)."""
        row = conn.execute(
            """SELECT * FROM users
               WHERE role = ? AND (username = ? OR email = lower(?))
               ORDER BY user_id LIMIT 1""",
            (role, identifier, identifier),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get(conn: sqlite3.Connection, user_id: int) -> dict | None:
        """Full account row (only for its owner and for services)."""
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def public_profile(conn: sqlite3.Connection, user_id: int) -> dict | None:
        """Public fields of a Producer, never the email (NFR-SEC-20)."""
        row = conn.execute(
            """SELECT u.user_id, u.full_name, u.username, u.major, u.bio, u.role, u.created_at,
                      (SELECT COUNT(*) FROM follows f WHERE f.producer_id = u.user_id) AS followers
               FROM users u WHERE u.user_id = ?""",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def register_failure(conn: sqlite3.Connection, user_id: int, count: int,
                         locked_until: str | None) -> None:
        """Store the consecutive-failure counter and an optional lock end time."""
        conn.execute(
            "UPDATE users SET failed_login_count = ?, locked_until = ? WHERE user_id = ?",
            (count, locked_until, user_id),
        )

    @staticmethod
    def register_success(conn: sqlite3.Connection, user_id: int, now: str) -> None:
        """Reset the counter and record the last successful login (FR-M1-23)."""
        conn.execute(
            """UPDATE users SET failed_login_count = 0, locked_until = NULL, last_login_at = ?
               WHERE user_id = ?""",
            (now, user_id),
        )

    @staticmethod
    def update_profile(conn: sqlite3.Connection, user_id: int, full_name: str, major: str,
                       bio: str | None) -> None:
        """Update the editable profile fields (FR-M1-21)."""
        conn.execute(
            "UPDATE users SET full_name = ?, major = ?, bio = ? WHERE user_id = ?",
            (full_name, major, bio, user_id),
        )

    @staticmethod
    def update_password(conn: sqlite3.Connection, user_id: int, hash_hex: str, salt_hex: str,
                        iterations: int) -> None:
        """Replace the stored hash, salt and iteration count (FR-M1-22)."""
        conn.execute(
            """UPDATE users SET password_hash = ?, password_salt = ?, password_iterations = ?
               WHERE user_id = ?""",
            (hash_hex, salt_hex, iterations, user_id),
        )

    @staticmethod
    def producers(conn: sqlite3.Connection) -> list[dict]:
        """All Producers (ID and username), for the uploader filter."""
        rows = conn.execute(
            "SELECT user_id, username FROM users WHERE role = 'producer' ORDER BY username"
        ).fetchall()
        return [dict(r) for r in rows]
