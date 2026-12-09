"""SCR-03 Login and Role Selection (Guest) — UC-02, UC-24, FR-M1-09 to FR-M1-14, FR-M1-25, FR-M1-27."""

import streamlit as st

import config
from core.errors import AccountLocked, DomainError
from core.guards import guard_page, home_page
from core.session import ROLE_PRESET_KEY
from ui import components as ui
from ui import state

guard_page("SCR-03")
svc = state.services()
session = state.session()

st.title("Log in")

preset = st.session_state.pop(ROLE_PRESET_KEY, None)  # "Log in as ..." choice, cleared once applied
if preset in config.ROLES:
    st.session_state["login_role"] = preset
elif st.session_state.get("login_role") not in config.ROLES:
    st.session_state["login_role"] = config.ROLE_CONSUMER
with st.form("login_form"):
    role = st.radio("Log in as *", config.ROLES, format_func=config.ROLE_LABELS.get, horizontal=True,
                    key="login_role")
    identifier = st.text_input("Username or email *")
    password = st.text_input("Password *", type="password")
    submitted = st.form_submit_button("Log in", type="primary", icon=":material/login:")

if submitted:
    try:
        user = svc.auth.login(role, identifier, password)
    except AccountLocked as exc:
        st.warning(exc.message)
    except DomainError as exc:
        st.error(exc.message)
    else:
        ctx = session.start(user)
        ui.go(home_page(ctx))

if st.button("Create account", icon=":material/person_add:"):
    ui.go("SCR-02")
