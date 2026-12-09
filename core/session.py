"""SessionManager: facade over ``st.session_state`` (SDD Table 16, Table 25).

The session holds only the user context, page selections, view tokens and flash messages;
business data is always read fresh from SQLite. It never holds passwords, hashes or secrets.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any, MutableMapping

import config
from core import timeutil

AUTH_KEY = "auth"
LAST_ACTIVITY_KEY = "last_activity_at"
FLASH_KEY = "flash"
LOGGED_OUT_KEY = "just_logged_out"
ROLE_PRESET_KEY = "login_role_preset"
COUNTED_VIEWS_KEY = "counted_views"
# Keys that survive a logout so the next page can show its message.
_PRESERVED_ON_DESTROY = {FLASH_KEY, LOGGED_OUT_KEY, ROLE_PRESET_KEY}


@dataclass(frozen=True)
class UserContext:
    """The logged-in account, as kept in the session (no password data)."""

    user_id: int
    username: str
    full_name: str
    role: str
    login_at: str

    @property
    def is_producer(self) -> bool:
        return self.role == config.ROLE_PRODUCER

    @property
    def is_consumer(self) -> bool:
        return self.role == config.ROLE_CONSUMER

    @property
    def role_label(self) -> str:
        return config.ROLE_LABELS.get(self.role, self.role)


class SessionManager:
    """Start, refresh, time out and destroy the session; carry flash messages."""

    def __init__(self, state: MutableMapping[str, Any] | None = None):
        if state is None:
            import streamlit as st

            state = st.session_state
        self.state = state

    # ------------------------------------------------------------------ lifecycle
    def start(self, user_row: dict) -> UserContext:
        """Destroy any previous session, then store the new user context (FR-M1-13, NFR-SEC-08)."""
        self.destroy(keep_flash=False)
        self.state.pop(LOGGED_OUT_KEY, None)
        self.state.pop(ROLE_PRESET_KEY, None)
        ctx = UserContext(
            user_id=int(user_row["user_id"]),
            username=user_row["username"],
            full_name=user_row["full_name"],
            role=user_row["role"],
            login_at=timeutil.now_db(),
        )
        self.state[AUTH_KEY] = asdict(ctx)
        self.state[LAST_ACTIVITY_KEY] = timeutil.now_db()
        return ctx

    def current_user(self) -> UserContext | None:
        """Return the logged-in user, or None for a Guest."""
        data = self.state.get(AUTH_KEY)
        return UserContext(**data) if data else None

    def touch(self) -> bool:
        """Refresh the idle timer; destroy the session after 30 idle minutes.

        Returns False when the session has just expired.
        """
        if not self.state.get(AUTH_KEY):
            return True
        last = timeutil.from_db(self.state.get(LAST_ACTIVITY_KEY))
        now = timeutil.now_riyadh()
        if last and now - last > timedelta(minutes=config.SESSION_IDLE_TIMEOUT_MIN):
            self.destroy()
            self.flash("warning", "Session expired. Please log in again.")
            return False
        self.state[LAST_ACTIVITY_KEY] = timeutil.to_db(now)
        return True

    def destroy(self, keep_flash: bool = True) -> None:
        """Delete every authentication, user and navigation key (FR-M1-19, FR-M1-26, NFR-SEC-09)."""
        keep = _PRESERVED_ON_DESTROY if keep_flash else set()
        for key in list(self.state.keys()):
            if key not in keep:
                del self.state[key]

    # ------------------------------------------------------------------ flash messages
    def flash(self, level: str, text: str) -> None:
        """Queue a message that survives a page switch (levels: success, info, warning, error)."""
        self.state.setdefault(FLASH_KEY, []).append((level, text))

    def pop_flashes(self) -> list[tuple[str, str]]:
        """Return and clear the queued messages."""
        return self.state.pop(FLASH_KEY, []) or []

    # ------------------------------------------------------------------ view counting
    def enter_view(self, item_type: str, item_id: int) -> str:
        """Start a new opening of a detail view and return its token."""
        from core.security import SecurityUtils

        token = SecurityUtils.new_token()
        self.state["current_view"] = (item_type, int(item_id), token)
        return token

    def view_token(self, item_type: str, item_id: int) -> str:
        """Token of the current opening; a direct visit starts a new opening."""
        current = self.state.get("current_view")
        if current and current[0] == item_type and current[1] == int(item_id):
            return current[2]
        return self.enter_view(item_type, item_id)

    def should_count_view(self, token: str) -> bool:
        """True only the first time ``token`` is seen, so reruns never inflate counts."""
        counted = self.state.setdefault(COUNTED_VIEWS_KEY, [])
        if token in counted:
            return False
        counted.append(token)
        return True
