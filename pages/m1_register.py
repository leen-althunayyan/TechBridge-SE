"""SCR-02 Registration (Guest) — UC-01, UC-24, FR-M1-01 to FR-M1-08, FR-M1-24."""

import streamlit as st

import config
from core.errors import DomainError
from core.guards import guard_page
from ui import components as ui
from ui import state

guard_page("SCR-02")
svc = state.services()

ERROR_KEY = "register_error"
PASSWORD_KEYS = ("reg_password", "reg_password_confirm")

st.title("Create an account")
st.caption("Fields marked * are required.")

if ERROR_KEY in st.session_state:
    ui.show_error(st.session_state.pop(ERROR_KEY))

with st.form("register_form"):
    full_name = st.text_input("Full name *", key="reg_full_name", help="2–100 characters")
    email = st.text_input("University email *", key="reg_email",
                          help="Your official IAU email (…@iau.edu.sa); unique within the selected role")
    username = st.text_input("Username *", key="reg_username",
                             help="3–30 letters, digits or underscores; unique across all accounts")
    password = st.text_input("Password *", type="password", key=PASSWORD_KEYS[0],
                             help="At least 8 characters with at least one letter and one digit")
    confirm = st.text_input("Confirm password *", type="password", key=PASSWORD_KEYS[1])
    major = st.selectbox("Academic major *", config.MAJORS, key="reg_major")
    role = st.radio("Role *", config.ROLES, format_func=config.ROLE_LABELS.get, key="reg_role",
                    help="You may also create an account of the other role later with the same email")
    submitted = st.form_submit_button("Register", type="primary")

if submitted:
    try:
        svc.auth.register({"full_name": full_name, "email": email, "username": username,
                           "password": password, "password_confirm": confirm, "major": major,
                           "role": role})
    except DomainError as exc:
        st.session_state[ERROR_KEY] = exc
        for key in PASSWORD_KEYS:           # keep entered values except passwords (UI-07)
            st.session_state.pop(key, None)
        st.rerun()
    else:
        ui.preset_login_role(role)
        state.session().flash("success", "Account created successfully. Please log in.")
        ui.go("SCR-03")

if st.button("Log in instead", icon=":material/login:"):
    ui.go("SCR-03")
