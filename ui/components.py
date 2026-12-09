"""Shared UI kit: header, sidebar menu, flash messages, paginator, confirmation dialog,
empty states, plain-text rendering and the PDF viewer (UI-01 to UI-15).

Streamlit components only — no custom HTML/CSS/JavaScript (C-02, UI-01).
"""

from __future__ import annotations

import logging
import re

import streamlit as st

from core import timeutil
from core.errors import DomainError
from core.session import LOGGED_OUT_KEY, ROLE_PRESET_KEY, SessionManager, UserContext
from ui import navigation as nav

log = logging.getLogger("techbridge.ui")
CONFIRMED_KEY = "confirmed_action"
_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$])")


# ------------------------------------------------------------------ navigation helpers
def go(page_id: str) -> None:
    """Switch to a screen."""
    st.switch_page(nav.page_path(page_id))


def open_item(item_type: str, item_id: int) -> None:
    """Open the detail screen of an item; a new opening counts one view (FR-M2-15, FR-M3-10)."""
    st.session_state[nav.SELECTED_KEYS[item_type]] = int(item_id)
    SessionManager().enter_view(item_type, int(item_id))
    go(nav.DETAIL_SCREENS[item_type])


def open_producer(producer_id: int) -> None:
    """Open a Producer's public profile (SCR-10)."""
    st.session_state[nav.SELECTED_KEYS["producer"]] = int(producer_id)
    go("SCR-10")


def start_edit(item_type: str, item_id: int) -> None:
    """Open the create/edit screen of an item in edit mode."""
    st.session_state[nav.EDIT_KEYS[item_type]] = int(item_id)
    go(nav.EDIT_SCREENS[item_type])


def start_create(item_type: str) -> None:
    """Open the create/edit screen of an item type in create mode."""
    st.session_state.pop(nav.EDIT_KEYS[item_type], None)
    go(nav.EDIT_SCREENS[item_type])


def selected_id(item_type: str) -> int | None:
    """ID of the item selected for a detail screen."""
    value = st.session_state.get(nav.SELECTED_KEYS[item_type])
    return int(value) if value is not None else None


# ------------------------------------------------------------------ layout
ROLE_BADGE = {"producer": ":green-badge[:material/edit_note: Content Producer]",
              "consumer": ":blue-badge[:material/local_library: Content Consumer]"}


def header(ctx: UserContext | None) -> None:
    """Page header with the TechBridge name, username and active role (UI-02, FR-M1-29)."""
    left, right = st.columns([3, 2], vertical_alignment="center")
    left.markdown("### :blue[:material/school:] TechBridge  \n:gray[Academic hub for technology students]")
    if ctx:
        right.markdown(f":material/account_circle: **{plain(ctx.username)}** &nbsp; {ROLE_BADGE[ctx.role]}")
    else:
        right.markdown(":gray-badge[Guest] :gray[Log in to use TechBridge]")
    st.divider()


def section(title: str, icon: str = "") -> None:
    """Section heading with a coloured divider (consistent look across screens)."""
    st.subheader(f"{icon} {title}".strip(), divider="blue")


def sidebar(ctx: UserContext | None, session: SessionManager) -> None:
    """Role menu with only the permitted pages, plus Log out (UI-03 to UI-05)."""
    with st.sidebar:
        st.markdown("**TechBridge**")
        for page_id, label in nav.menu_for(ctx.role if ctx else None):
            screen = nav.SCREENS[page_id]
            st.page_link(screen.file, label=label, icon=screen.icon)
        if ctx:
            st.divider()
            if st.button("Log out", icon=":material/logout:", width="stretch"):
                logout(session, ctx)


def logout(session: SessionManager, ctx: UserContext) -> None:
    """Clear every session key and show the logged-out screen (UC-03, FR-M1-26)."""
    log.info("Account %s logged out", ctx.user_id)
    session.destroy(keep_flash=False)
    session.state[LOGGED_OUT_KEY] = True
    go("SCR-21")


def preset_login_role(role: str) -> None:
    """Pre-select a role on the login form (FR-M1-27)."""
    st.session_state[ROLE_PRESET_KEY] = role


def show_flashes(session: SessionManager) -> None:
    """Display queued messages in their colours (UI-06)."""
    for level, text in session.pop_flashes():
        {"success": st.success, "warning": st.warning, "error": st.error}.get(level, st.info)(text)


def show_error(exc: DomainError) -> None:
    """Show a domain error and its field messages; never a stack trace (NFR-SEC-21)."""
    st.error(exc.message)
    extra = [msg for msg in exc.field_errors.values() if msg != exc.message]
    for message in extra:
        st.caption(f":material/error: {message}")


def empty_state(message: str) -> None:
    """Explanatory message for a section without data (UI-10, FR-M6-13)."""
    st.info(message, icon=":material/info:")


def plain(text) -> str:
    """Escape Markdown so user text is shown literally, never as formatting or HTML (NFR-SEC-14)."""
    return _MD_SPECIAL.sub(r"\\\1", "" if text is None else str(text))


def show_plain(text) -> None:
    """Render user-entered text as plain text, keeping line breaks."""
    for line in str(text or "").splitlines() or [""]:
        st.markdown(plain(line) if line.strip() else "&nbsp;")


def when(value) -> str:
    """Date and time as ``12 Nov 2026 14:30`` (UI-15)."""
    return timeutil.display(value)


# ------------------------------------------------------------------ lists
def paginator(key: str, total_pages: int) -> int:
    """Previous / Page n of m / Next controls (UI-09); returns the current page."""
    state_key = f"page_{key}"
    current = min(max(1, int(st.session_state.get(state_key, 1))), max(1, total_pages))
    st.session_state[state_key] = current
    if total_pages <= 1:
        return current
    prev_col, label_col, next_col = st.columns([1, 2, 1], vertical_alignment="center")
    if prev_col.button("Previous", key=f"{key}_prev", disabled=current <= 1, icon=":material/chevron_left:"):
        st.session_state[state_key] = current - 1
        st.rerun()
    label_col.markdown(f"Page **{current}** of **{total_pages}**")
    if next_col.button("Next", key=f"{key}_next", disabled=current >= total_pages,
                       icon=":material/chevron_right:"):
        st.session_state[state_key] = current + 1
        st.rerun()
    return current


def reset_page(key: str) -> None:
    """Go back to page 1 (after a search or filter change)."""
    st.session_state[f"page_{key}"] = 1


# ------------------------------------------------------------------ confirmations (UI-08)
@st.dialog("Please confirm")
def _confirm_dialog(message: str, action: str) -> None:
    st.write(message)
    confirm_col, cancel_col = st.columns(2)
    if confirm_col.button("Confirm", type="primary", width="stretch"):
        st.session_state[CONFIRMED_KEY] = action
        st.rerun()
    if cancel_col.button("Cancel", width="stretch"):
        st.session_state.pop(CONFIRMED_KEY, None)
        st.rerun()


def ask_confirmation(message: str, action: str) -> None:
    """Open the confirmation dialog; the page checks :func:`confirmed` on the next run."""
    _confirm_dialog(message, action)


def confirmed(action: str) -> bool:
    """True once, right after the user confirmed ``action``."""
    if st.session_state.get(CONFIRMED_KEY) == action:
        del st.session_state[CONFIRMED_KEY]
        return True
    return False


# ------------------------------------------------------------------ media
def render_pdf(data: bytes, *, height: int = 720) -> None:
    """Show the original PDF pages visually in the browser (FR-M2-13).

    Uses ``st.pdf`` (installed with ``streamlit[pdf]``), which renders the unchanged file —
    nothing is converted to text. Without it, the user is told to download the file.
    """
    viewer = getattr(st, "pdf", None)
    if viewer is not None:
        try:
            viewer(data, height=height)
            return
        except Exception as exc:  # noqa: BLE001 - missing streamlit-pdf extra or viewer error
            log.warning("PDF viewer unavailable: %s", exc)
    st.warning("Preview not available for this file. You can still download it.")


def render_video(embed_url: str, original_url: str) -> None:
    """Embedded YouTube / Google Drive player with the original link as fallback (FR-M3-08, FR-M3-09)."""
    try:
        import streamlit.components.v1 as components

        components.iframe(embed_url, height=420, scrolling=False)
    except Exception as exc:  # noqa: BLE001
        log.warning("Embed failed: %s", exc)
        st.warning("This video cannot be played here")
    st.link_button("Open the original video link", original_url, icon=":material/open_in_new:")
    st.caption("If the video does not play here, it may be private or removed — open the original link.")
