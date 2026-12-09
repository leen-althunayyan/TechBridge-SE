"""SCR-20 Access Denied — UC-23, FR-M1-16 to FR-M1-18."""

import streamlit as st

import config
from core.guards import DENIED_REASON_KEY, guard_page, home_page
from ui import components as ui

ctx = guard_page("SCR-20")
reason = st.session_state.pop(DENIED_REASON_KEY, None)

st.title("Access denied")
if ctx is None:
    st.error("Please log in to continue.")
    if st.button("Log in", type="primary", icon=":material/login:"):
        ui.go("SCR-03")
else:
    st.error("Access denied")
    if reason in config.ROLES:
        st.caption(f"This page is for {config.ROLE_LABELS[reason]}s. Log out and log in with an "
                   "account of that role to use it.")
    else:
        st.caption("You can only change content you created.")
    if st.button("Go to home", type="primary", icon=":material/home:"):
        ui.go(home_page(ctx))
