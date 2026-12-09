"""SCR-04 My Profile (Producer, Consumer) — UC-04, FR-M1-20 to FR-M1-22."""

import streamlit as st

import config
from core import timeutil
from core.errors import DomainError
from core.guards import guard_page
from ui import components as ui
from ui import state

ctx = guard_page("SCR-04")
svc = state.services()

profile = svc.auth.get_profile(ctx)
st.title("My profile")

with st.container(border=True):
    st.markdown(f"**Full name:** {ui.plain(profile['full_name'])}")
    st.markdown(f"**Username:** {ui.plain(profile['username'])} *(read-only)*")
    st.markdown(f"**Email:** {ui.plain(profile['email'])}")
    st.markdown(f"**Major:** {ui.plain(profile['major'])}")
    st.markdown(f"**Role:** {config.ROLE_LABELS[profile['role']]} *(read-only)*")
    st.markdown(f"**Member since:** {timeutil.display(profile['created_at'])}")
    st.markdown("**Bio:**")
    ui.show_plain(profile["bio"] or "—")

edit_tab, password_tab = st.tabs([":material/edit: Edit profile", ":material/key: Change password"])

with edit_tab:
    with st.form("profile_form"):
        full_name = st.text_input("Full name *", value=profile["full_name"])
        major = st.selectbox("Academic major *", config.MAJORS,
                             index=config.MAJORS.index(profile["major"]) if profile["major"] in config.MAJORS else 0)
        bio = st.text_area("Short bio", value=profile["bio"] or "", max_chars=config.BIO_MAX,
                           help="Maximum 300 characters")
        save_col, cancel_col = st.columns(2)
        save = save_col.form_submit_button("Save", type="primary")
        cancel = cancel_col.form_submit_button("Cancel")
    if save:
        try:
            svc.auth.update_profile(ctx, full_name, major, bio)
        except DomainError as exc:
            ui.show_error(exc)
        else:
            state.session().flash("success", "Profile updated")
            st.rerun()
    elif cancel:
        st.rerun()

with password_tab:
    with st.form("password_form", clear_on_submit=True):
        current = st.text_input("Current password *", type="password")
        new = st.text_input("New password *", type="password",
                            help="At least 8 characters with at least one letter and one digit")
        confirm = st.text_input("Confirm new password *", type="password")
        change = st.form_submit_button("Change password", type="primary")
    if change:
        try:
            svc.auth.change_password(ctx, current, new, confirm)
        except DomainError as exc:
            ui.show_error(exc)
        else:
            st.success("Password changed")
