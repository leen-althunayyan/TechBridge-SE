"""AccessGuard: role-based access on every page load and before every action (UC-23).

``decide`` is a pure function (unit-tested); ``guard_page`` applies its decision with
``st.switch_page``. Services call ``require_role`` / ``require_owner`` before every write,
so hiding a button is never the only protection (NFR-SEC-06, NFR-SEC-07).
"""

from __future__ import annotations

from dataclasses import dataclass

import config
from core.errors import AccessDenied
from core.session import LOGGED_OUT_KEY, SessionManager, UserContext

GUEST_ONLY = "guest_only"        # SCR-01, SCR-02, SCR-03
AFTER_LOGOUT = "after_logout"    # SCR-21
ANY = "any"                      # SCR-20
SHARED = "shared"                # both roles
PRODUCER = config.ROLE_PRODUCER
CONSUMER = config.ROLE_CONSUMER

# Page access matrix (SDD Table 17).
PAGE_ACCESS: dict[str, str] = {
    "SCR-01": GUEST_ONLY, "SCR-02": GUEST_ONLY, "SCR-03": GUEST_ONLY,
    "SCR-04": SHARED, "SCR-05": SHARED, "SCR-06": SHARED, "SCR-08": SHARED, "SCR-09": SHARED,
    "SCR-10": SHARED, "SCR-12": SHARED, "SCR-13": SHARED, "SCR-15": SHARED, "SCR-16": SHARED,
    "SCR-07": PRODUCER, "SCR-11": PRODUCER, "SCR-14": PRODUCER, "SCR-17": PRODUCER,
    "SCR-18": PRODUCER, "SCR-19": CONSUMER,
    "SCR-20": ANY, "SCR-21": AFTER_LOGOUT,
    "OPS": ANY,  # maintenance page, protected by its own key
}

DENIED_REASON_KEY = "denied_reason"


@dataclass(frozen=True)
class Decision:
    """Outcome of an access check."""

    allowed: bool
    redirect: str | None = None
    message: str | None = None
    denied_reason: str | None = None


def home_page(ctx: UserContext | None) -> str:
    """Home screen of a role: Producer Dashboard, Consumer Dashboard or the Landing page."""
    if ctx is None:
        return "SCR-01"
    return "SCR-18" if ctx.is_producer else "SCR-19"


def decide(page_id: str, ctx: UserContext | None, just_logged_out: bool = False) -> Decision:
    """Apply the page access matrix to the current user (FR-M1-16 to FR-M1-18, BR-02)."""
    rule = PAGE_ACCESS.get(page_id)
    if rule is None:
        return Decision(False, home_page(ctx), "Page not found.")
    if rule == ANY:
        return Decision(True)
    if rule == GUEST_ONLY:
        return Decision(True) if ctx is None else Decision(False, home_page(ctx))
    if rule == AFTER_LOGOUT:
        if ctx is None and just_logged_out:
            return Decision(True)
        return Decision(False, home_page(ctx) if ctx else "SCR-03")
    if ctx is None:
        return Decision(False, "SCR-03", "Please log in to continue.")
    if rule == SHARED or rule == ctx.role:
        return Decision(True)
    return Decision(False, "SCR-20", "Access denied", denied_reason=rule)


def guard_page(page_id: str, session: SessionManager | None = None) -> UserContext | None:
    """First call of every page: allow it, or redirect to SCR-03 / SCR-20 / the role home page."""
    import streamlit as st

    from ui.navigation import page_path

    session = session or SessionManager()
    ctx = session.current_user()
    decision = decide(page_id, ctx, bool(session.state.get(LOGGED_OUT_KEY)))
    if decision.allowed:
        return ctx
    if decision.denied_reason:
        session.state[DENIED_REASON_KEY] = decision.denied_reason
    elif decision.message and decision.redirect == "SCR-03":
        session.flash("info", decision.message)
    st.switch_page(page_path(decision.redirect))
    return None  # pragma: no cover - switch_page stops the script


def require_login(ctx: UserContext | None) -> UserContext:
    """Raise AccessDenied for a Guest."""
    if ctx is None:
        raise AccessDenied("Please log in to continue.")
    return ctx


def require_role(ctx: UserContext | None, roles: set[str] | str) -> UserContext:
    """Raise AccessDenied unless the user's role is in ``roles`` (BR-08)."""
    ctx = require_login(ctx)
    allowed = {roles} if isinstance(roles, str) else set(roles)
    if ctx.role not in allowed:
        raise AccessDenied("Access denied")
    return ctx


def require_owner(ctx: UserContext | None, owner_id: int) -> UserContext:
    """Raise AccessDenied unless the user created the item (BR-03)."""
    ctx = require_login(ctx)
    if int(owner_id) != ctx.user_id:
        raise AccessDenied("You can only change content you created")
    return ctx
