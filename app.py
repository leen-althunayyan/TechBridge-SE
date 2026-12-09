"""TechBridge v1.0 — router (SDD 4.2).

Each rerun: (1) refresh the session and its 30-minute idle timer, (2) draw the header and the
role menu, (3) run the selected page, whose first call is ``AccessGuard.guard_page``.
Run locally with ``streamlit run app.py``.
"""

from __future__ import annotations

import logging

import streamlit as st

st.set_page_config(page_title="TechBridge", page_icon=":material/school:", layout="wide")

from core.errors import DomainError  # noqa: E402  (set_page_config must run first)
from ui import components, navigation, state  # noqa: E402

log = logging.getLogger("techbridge.app")

state.services()                      # start-up self-check: folders, schema, file reconciliation
session = state.session()
session.touch()                       # idle timeout (NFR-SEC-08)
ctx = session.current_user()

pages = [
    st.Page(screen.file, title=screen.title, icon=screen.icon, url_path=screen.url_path,
            default=(screen.page_id == "SCR-01"))
    for screen in navigation.SCREENS.values()
]
router = st.navigation(pages, position="hidden")

components.header(ctx)
components.sidebar(ctx, session)
components.show_flashes(session)

try:
    router.run()
except DomainError as exc:
    components.show_error(exc)
except Exception as exc:  # noqa: BLE001 - friendly message instead of a stack trace (NFR-SEC-21)
    if type(exc).__name__ in {"RerunException", "StopException", "SwitchPageException"}:
        raise
    log.exception("Unhandled error on page %s", getattr(router, "title", "?"))
    st.error("Something went wrong. Please try again.")
