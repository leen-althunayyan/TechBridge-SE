"""SCR-21 Logged-out Confirmation — UC-03, UC-24, FR-M1-19, FR-M1-26, FR-M1-27."""

import streamlit as st

import config
from core.guards import guard_page
from core.session import LOGGED_OUT_KEY
from ui import components as ui

guard_page("SCR-21")

st.title("Logged out")
st.success("You have been logged out")
st.write("Continue with another role, or create an account of the other role with the same email.")


def _leave(target: str, role: str | None = None) -> None:
    st.session_state.pop(LOGGED_OUT_KEY, None)
    if role:
        ui.preset_login_role(role)
    ui.go(target)


producer_col, consumer_col, create_col = st.columns(3)
if producer_col.button("Log in as Content Producer", icon=":material/login:", width="stretch"):
    _leave("SCR-03", config.ROLE_PRODUCER)
if consumer_col.button("Log in as Content Consumer", icon=":material/login:", width="stretch"):
    _leave("SCR-03", config.ROLE_CONSUMER)
if create_col.button("Create an account", icon=":material/person_add:", width="stretch"):
    _leave("SCR-02")
